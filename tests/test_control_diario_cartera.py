from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.modules.auth.dependencies import get_current_auth_context
from app.modules.auth.schemas import AuthContext, UsuarioTokenPayload
from app.modules.negocios.cartera_de_credito.control_diario_cartera.dependencies import get_control_diario_cartera_service
from app.modules.negocios.cartera_de_credito.control_diario_cartera.domain import CorteAsesor, CortesControlCartera
from app.modules.negocios.cartera_de_credito.control_diario_cartera.repositories.mongo_control_diario_cartera_repository import (
    MongoControlDiarioCarteraRepository, _fecha_actual,
)
from app.modules.negocios.cartera_de_credito.control_diario_cartera.router import router
from app.modules.negocios.cartera_de_credito.control_diario_cartera.schemas import ControlDiarioCarteraRequest
from app.modules.negocios.cartera_de_credito.control_diario_cartera.service import ControlDiarioCarteraService


class FakeRepository:
    def __init__(self, filas=(), fechas=()):
        self.cortes = CortesControlCartera(set(fechas) | {fila.fecha for fila in filas}, list(filas))
        self.calls = []

    def obtener_cortes(self, **kwargs):
        self.calls.append(kwargs)
        return self.cortes


def corte(fecha, saldo, *, asesor='A1', agencia='MATRIZ', cargo='ASESOR', provision='10', improductiva='20'):
    return CorteAsesor(date.fromisoformat(fecha), asesor, asesor, cargo, agencia,
                       Decimal(saldo), Decimal(improductiva), Decimal(provision))


def consultar(repository, inicio='2026-10-01', fin='2026-10-15', limite=date(2026, 10, 15), **kwargs):
    return ControlDiarioCarteraService(repository).obtener(
        ControlDiarioCarteraRequest(fecha_inicio=inicio, fecha_fin=fin, **kwargs), fecha_limite=limite,
    )


def test_calcula_deltas_con_dia_anterior_y_cierre_previo_sin_redondeo_binario():
    repo = FakeRepository([
        corte('2026-09-30', '100.10', provision='5', improductiva='10'),
        corte('2026-10-01', '120.20', provision='7', improductiva='8'),
        corte('2026-10-02', '110.30', provision='6', improductiva='15'),
    ])
    respuesta = consultar(repo)
    assert len(respuesta.dias) == 15
    assert respuesta.fecha_inicio == date(2026, 10, 1)
    assert respuesta.fecha_fin == date(2026, 10, 15)
    assert respuesta.dias[0].fecha_anterior == date(2026, 9, 30)
    assert respuesta.filas[0].variaciones[0].model_dump() == {
        'saldo_capital': 20.1, 'cartera_improductiva': -2, 'provisiones': 2,
    }
    assert respuesta.filas[0].variaciones[1].saldo_capital == -9.9
    assert repo.calls == [dict(
        desde=date(2026, 10, 1), hasta=date(2026, 10, 15), fechas_base={date(2026, 9, 30)},
        agencia=None, filtrar_diferidos=None,
    )]


def test_no_compara_con_ultimo_corte_disponible_si_falta_dia_intermedio():
    respuesta = consultar(FakeRepository([
        corte('2026-09-30', '100'), corte('2026-10-01', '120'), corte('2026-10-03', '150'),
        corte('2026-10-04', '155'),
    ]))
    valores = respuesta.filas[0].variaciones
    assert valores[1] is None
    assert valores[2] is None
    assert valores[3].saldo_capital == 5
    assert all(valor is None for valor in valores[4:])


def test_corte_existente_sin_asesor_equivale_a_cero_y_conserva_bajas_y_altas():
    respuesta = consultar(FakeRepository([
        corte('2026-09-30', '100', asesor='SALE'),
        corte('2026-10-01', '50', asesor='ENTRA'),
    ]))
    filas = {fila.codigo_asesor: fila for fila in respuesta.filas}
    assert filas['SALE'].variaciones[0].saldo_capital == -100
    assert filas['ENTRA'].variaciones[0].saldo_capital == 50


def test_mismo_asesor_en_dos_agencias_no_se_mezcla_y_cargo_es_ultimo_del_rango():
    respuesta = consultar(FakeRepository([
        corte('2026-09-30', '100', cargo='ANTERIOR'),
        corte('2026-10-01', '130', cargo='NUEVO'),
        corte('2026-09-30', '40', agencia='SUR'),
        corte('2026-10-01', '30', agencia='SUR'),
    ]))
    assert len(respuesta.filas) == 2
    assert respuesta.filas[0].cargo == 'NUEVO'
    assert [fila.variaciones[0].saldo_capital for fila in respuesta.filas] == [30, -10]


@pytest.mark.parametrize('mes,dias,base,hasta', [
    ('2024-02', 29, date(2024, 1, 31), date(2024, 2, 29)),
    ('2025-02', 28, date(2025, 1, 31), date(2025, 2, 28)),
    ('2026-01', 31, date(2025, 12, 31), date(2026, 1, 31)),
])
def test_limites_calendario_y_consulta_unica(mes, dias, base, hasta):
    repo = FakeRepository()
    respuesta = consultar(repo, f'{mes}-01', hasta, agencia=' MATRIZ ', filtrar_diferidos=False)
    assert len(respuesta.dias) == dias
    assert respuesta.filas == []
    assert repo.calls == [dict(
        desde=date.fromisoformat(f'{mes}-01'), hasta=hasta, fechas_base={base},
        agencia='MATRIZ', filtrar_diferidos=False,
    )]


@pytest.mark.parametrize('inicio,fin', [
    ('2026-11-01', '2026-11-02'),
    ('2026-10-05', '2026-10-16'),
    ('2026-10-10', '2026-10-05'),
])
def test_rango_invalido_rechazado_antes_de_consultar_mongo(inicio, fin):
    repo = FakeRepository()
    with pytest.raises(HTTPException) as exc:
        consultar(repo, inicio, fin)
    assert exc.value.status_code == 400
    assert repo.calls == []


@pytest.mark.parametrize('tipo,esperados,fechas_base', [
    ('diaria', [20.1, -9.9], {date(2026, 9, 30)}),
    ('cierre_mes_anterior', [20.1, 10.2], {date(2026, 9, 30)}),
    ('mismo_dia_mes_anterior', [40.2, 20.3], {date(2026, 9, dia) for dia in range(1, 16)}),
])
def test_tres_variaciones_con_los_mismos_filtros(tipo, esperados, fechas_base):
    repo = FakeRepository([
        corte('2026-09-01', '80', provision='4', improductiva='5'),
        corte('2026-09-02', '90', provision='5', improductiva='10'),
        corte('2026-09-30', '100.10', provision='5', improductiva='10'),
        corte('2026-10-01', '120.20', provision='7', improductiva='8'),
        corte('2026-10-02', '110.30', provision='6', improductiva='15'),
    ])
    respuesta = consultar(repo, tipo_variacion=tipo, agencia=' MATRIZ ', filtrar_diferidos=True)
    assert respuesta.tipo_variacion == tipo
    assert [v.saldo_capital for v in respuesta.filas[0].variaciones[:2]] == esperados
    if tipo == 'mismo_dia_mes_anterior':
        assert respuesta.filas[0].variaciones[0].model_dump() == {
            'saldo_capital': 40.2, 'cartera_improductiva': 3, 'provisiones': 3,
        }
    assert repo.calls == [dict(
        desde=date(2026, 10, 1), hasta=date(2026, 10, 15), fechas_base=fechas_base,
        agencia='MATRIZ', filtrar_diferidos=True,
    )]


@pytest.mark.parametrize('mes,limite,dia_anterior', [
    ('2024-03', date(2024, 3, 31), date(2024, 2, 29)),
    ('2025-03', date(2025, 3, 31), date(2025, 2, 28)),
    ('2026-10', date(2026, 10, 31), date(2026, 9, 30)),
    ('2026-01', date(2026, 1, 31), date(2025, 12, 31)),
])
def test_mismo_dia_ajusta_mes_corto_bisiesto_y_cambio_de_anio(mes, limite, dia_anterior):
    respuesta = consultar(
        FakeRepository([corte(dia_anterior.isoformat(), '100'), corte(limite.isoformat(), '150')]),
        f'{mes}-01', limite, limite=limite, tipo_variacion='mismo_dia_mes_anterior',
    )
    assert respuesta.dias[-1].fecha_anterior == dia_anterior
    assert respuesta.filas[0].variaciones[-1].saldo_capital == 50


@pytest.mark.parametrize('tipo', ['cierre_mes_anterior', 'mismo_dia_mes_anterior'])
def test_variacion_mensual_no_sustituye_cortes_ausentes_ni_incluye_dias_fuera_del_rango(tipo):
    respuesta = consultar(FakeRepository([
        corte('2026-09-01', '80'), corte('2026-09-30', '100'),
        corte('2026-10-01', '120'), corte('2026-10-03', '150'),
    ]), fin='2026-10-02', limite=date(2026, 10, 2), tipo_variacion=tipo)
    assert respuesta.dias[0].disponible
    assert not respuesta.dias[1].disponible
    assert len(respuesta.dias) == 2
    assert respuesta.filas[0].variaciones[1:] == [None]
    sin_base = consultar(FakeRepository([corte('2026-10-01', '120')]), tipo_variacion=tipo)
    assert not sin_base.dias[0].disponible
    assert sin_base.filas[0].variaciones[0] is None


def test_mismo_dia_usa_cero_solo_para_asesores_ausentes_en_cortes_existentes():
    respuesta = consultar(FakeRepository([
        corte('2026-09-01', '100', asesor='SALE'),
        corte('2026-10-01', '50', asesor='ENTRA'),
    ]), tipo_variacion='mismo_dia_mes_anterior')
    filas = {fila.codigo_asesor: fila for fila in respuesta.filas}
    assert filas['SALE'].variaciones[0].saldo_capital == -100
    assert filas['ENTRA'].variaciones[0].saldo_capital == 50


def test_mismo_dia_no_incluye_asesores_de_fechas_que_no_participan_en_la_comparacion():
    respuesta = consultar(FakeRepository([
        corte('2026-09-01', '100'), corte('2026-10-01', '150'),
        corte('2026-09-30', '500', asesor='NO_COMPARADO'),
    ]), fin='2026-10-01', limite=date(2026, 10, 1), tipo_variacion='mismo_dia_mes_anterior')
    assert [fila.codigo_asesor for fila in respuesta.filas] == ['A1']
    assert respuesta.filas[0].variaciones[0].saldo_capital == 50


@pytest.mark.parametrize('campo', ['fecha_inicio', 'fecha_fin'])
@pytest.mark.parametrize('fecha', ['2026-13-01', '2026-02-30', '26-01-01', '1899-12-31', '9999-12-01'])
def test_contrato_valida_fechas(campo, fecha):
    with pytest.raises(ValidationError):
        ControlDiarioCarteraRequest(**{'fecha_inicio': '2026-10-01', 'fecha_fin': '2026-10-08', campo: fecha})


def test_endpoint_valida_bearer_y_usa_fecha_del_sistema():
    app = FastAPI()
    app.include_router(router, prefix='/negocios')
    repo = FakeRepository()
    app.dependency_overrides[get_control_diario_cartera_service] = lambda: ControlDiarioCarteraService(repo)
    client = TestClient(app)
    ruta = '/negocios/cartera-de-credito/control-diario-cartera/mensual'
    body = {'fecha_inicio': '2026-10-05', 'fecha_fin': '2026-10-08'}
    assert client.post(ruta, json=body).status_code == 401
    app.dependency_overrides[get_current_auth_context] = lambda: AuthContext(
        token='test', usuario=UsuarioTokenPayload(
            sub='1', usuario='TEST', id_agencia=1, fecha_sistema=date(2026, 10, 8),
        ),
    )
    response = client.post(ruta, json={**body, 'agencia': 'MATRIZ', 'filtrar_diferidos': True})
    assert response.status_code == 200
    assert repo.calls[0]['hasta'] == date(2026, 10, 8)
    assert response.json()['filtrar_diferidos'] is True
    assert response.json()['tipo_variacion'] == 'diaria'
    assert response.json()['fecha_inicio'] == '2026-10-05'
    assert response.json()['fecha_fin'] == '2026-10-08'
    assert len(response.json()['dias']) == 4
    assert repo.calls[0]['desde'] == date(2026, 10, 5)
    assert repo.calls[0]['fechas_base'] == {date(2026, 10, 4)}
    for tipo in ['cierre_mes_anterior', 'mismo_dia_mes_anterior']:
        response = client.post(ruta, json={**body, 'tipo_variacion': tipo})
        assert response.status_code == 200
        assert response.json()['tipo_variacion'] == tipo
    assert client.post(ruta, json={**body, 'tipo_variacion': 'invalida'}).status_code == 422
    assert client.post(ruta, json={**body, 'fecha_fin': '2026-10-09'}).status_code == 400
    assert client.post(ruta, json={**body, 'fecha_inicio': '2026-10-10'}).status_code == 400
    assert client.post(ruta, json={**body, 'fecha_fin': '2026-02-30'}).status_code == 422
    assert client.post(ruta, json={'mes': '2026-10'}).status_code == 422


@pytest.mark.parametrize('tipo,base,fechas_base,esperados', [
    ('diaria', '2026-10-04', {date(2026, 10, 4)}, [20, 10]),
    ('cierre_mes_anterior', '2026-09-30', {date(2026, 9, 30)}, [20, 30]),
    ('mismo_dia_mes_anterior', '2026-09-05', {date(2026, 9, 5), date(2026, 9, 6)}, [20, 40]),
])
def test_rango_parcial_usa_cortes_de_comparacion_fuera_del_rango(tipo, base, fechas_base, esperados):
    repo = FakeRepository([
        corte(base, '100'), corte('2026-09-06', '90'),
        corte('2026-10-05', '120'), corte('2026-10-06', '130'),
        corte('2026-10-07', '999', asesor='FUERA'),
    ])
    respuesta = consultar(repo, '2026-10-05', '2026-10-06', tipo_variacion=tipo)
    assert [dia.fecha for dia in respuesta.dias] == [date(2026, 10, 5), date(2026, 10, 6)]
    assert [v.saldo_capital for v in respuesta.filas[0].variaciones] == esperados
    assert [fila.codigo_asesor for fila in respuesta.filas] == ['A1']
    assert repo.calls[0]['desde'] == date(2026, 10, 5)
    assert repo.calls[0]['hasta'] == date(2026, 10, 6)
    assert repo.calls[0]['fechas_base'] == fechas_base


@pytest.mark.parametrize('tipo,bases,esperados', [
    ('diaria', ['2026-10-30', '2026-10-31'], [30, 70]),
    ('cierre_mes_anterior', ['2026-09-30', '2026-10-31'], [100, 70]),
    ('mismo_dia_mes_anterior', ['2026-09-30', '2026-10-01'], [100, 120]),
])
def test_rango_cruza_mes_y_cambia_base_segun_cada_dia(tipo, bases, esperados):
    repo = FakeRepository([
        corte('2026-09-30', '100'), corte('2026-10-01', '150'),
        corte('2026-10-30', '170'), corte('2026-10-31', '200'), corte('2026-11-01', '270'),
    ])
    respuesta = consultar(repo, '2026-10-31', '2026-11-01', limite=date(2026, 11, 1), tipo_variacion=tipo)
    assert [dia.fecha_anterior.isoformat() for dia in respuesta.dias] == bases
    assert [v.saldo_capital for v in respuesta.filas[0].variaciones] == esperados
    assert all(dia.disponible for dia in respuesta.dias)


@pytest.mark.parametrize('tipo,bases', [
    ('diaria', ['2025-12-30', '2025-12-31']),
    ('cierre_mes_anterior', ['2025-11-30', '2025-12-31']),
    ('mismo_dia_mes_anterior', ['2025-11-30', '2025-12-01']),
])
def test_rango_cruza_anio(tipo, bases):
    respuesta = consultar(FakeRepository(), '2025-12-31', '2026-01-01', tipo_variacion=tipo)
    assert [dia.fecha_anterior.isoformat() for dia in respuesta.dias] == bases


def test_rango_de_un_solo_dia_es_inclusivo():
    repo = FakeRepository([corte('2026-10-04', '100'), corte('2026-10-05', '120')])
    respuesta = consultar(repo, '2026-10-05', '2026-10-05')
    assert len(respuesta.dias) == 1
    assert respuesta.dias[0].fecha == date(2026, 10, 5)
    assert respuesta.filas[0].variaciones[0].saldo_capital == 20


class FakeCollection:
    def __init__(self, fechas=(), rows=(), ultimo=None):
        self.fechas = fechas
        self.rows = rows
        self.ultimo = ultimo
        self.calls = []

    def distinct(self, campo, filtro, **options):
        self.calls.append(('distinct', campo, filtro, options))
        return self.fechas

    def aggregate(self, pipeline, **options):
        self.calls.append(('aggregate', pipeline, options))
        return self.rows

    def find_one(self, *args, **kwargs):
        return self.ultimo


def row(fecha, saldo):
    return {'_id': {'fecha': fecha, 'codigo': 'A', 'agencia': 'MATRIZ'}, 'nombre': 'Asesor', 'cargo': 'ASESOR',
            'saldo_capital': saldo, 'cartera_improductiva': 10, 'provisiones': 5}


def test_repositorio_agrupa_mes_en_mongo_con_indice_y_completa_solo_fecha_actual():
    historico = FakeCollection(['20260930', '20261001'], [row('20261001', 100)])
    actual = FakeCollection(rows=[row('20261002', 120)], ultimo={'as_of': datetime(2026, 10, 2, 15)})
    repo = MongoControlDiarioCarteraRepository({'SituacionCrediticia': historico, 'SituacionCrediticiaActual': actual})
    cortes = repo.obtener_cortes(
        desde=date(2026, 10, 1), hasta=date(2026, 10, 2), fechas_base={date(2026, 9, 30)},
        agencia='MATRIZ', filtrar_diferidos=False,
    )
    assert cortes.fechas == {date(2026, 9, 30), date(2026, 10, 1), date(2026, 10, 2)}
    assert len(cortes.asesores) == 2
    llamada = historico.calls[1]
    assert llamada[2]['hint'] == 'fecha_corte_1_estado_prestamo_1'
    assert llamada[1][0]['$match']['Agencia'] == 'MATRIZ'
    assert llamada[1][0]['$match']['fecha_corte'] == {'$gte': '20260930', '$lte': '20261002'}
    assert '$group' in llamada[1][-1]
    assert len(actual.calls) == 1


@pytest.mark.parametrize('ultimo', [datetime(2026, 10, 1, 15), datetime(2026, 11, 1, 15), None])
def test_no_duplica_actual_historico_ni_usa_corte_fuera_de_mes(ultimo):
    historico = FakeCollection(['20261001'])
    actual = FakeCollection(ultimo={'as_of': ultimo} if ultimo else None)
    repo = MongoControlDiarioCarteraRepository({'SituacionCrediticia': historico, 'SituacionCrediticiaActual': actual})
    repo.obtener_cortes(
        desde=date(2026, 10, 1), hasta=date(2026, 10, 31), fechas_base={date(2026, 9, 30)},
        agencia=None, filtrar_diferidos=None,
    )
    assert actual.calls == []


@pytest.mark.parametrize('fecha_actual,espera_actual', [
    ('20261001', True),
    ('20261010', False),
])
def test_rango_con_huecos_solo_lee_cortes_de_referencia_y_dias_consultados(fecha_actual, espera_actual):
    historico = FakeCollection(['20261002', '20261101'], [row('20261101', 100)])
    actual = FakeCollection(rows=[row(fecha_actual, 120)], ultimo={'as_of': fecha_actual})
    repo = MongoControlDiarioCarteraRepository({'SituacionCrediticia': historico, 'SituacionCrediticiaActual': actual})
    cortes = repo.obtener_cortes(
        desde=date(2026, 11, 1), hasta=date(2026, 11, 2),
        fechas_base={date(2026, 10, 1), date(2026, 10, 2)},
        agencia='MATRIZ', filtrar_diferidos=True,
    )
    filtro_esperado = {"$or": [
        {"fecha_corte": {"$gte": "20261101", "$lte": "20261102"}},
        {"fecha_corte": {"$in": ["20261001", "20261002"]}},
    ]}
    assert historico.calls[0][2] == filtro_esperado
    assert historico.calls[1][1][0]['$match'] == {
        **filtro_esperado, "EstadoPrestamo": {"$ne": "CANCELADO"}, "Agencia": "MATRIZ",
    }
    assert bool(actual.calls) == espera_actual
    assert (date(2026, 10, 1) in cortes.fechas) == espera_actual


def test_fecha_actual_convierte_timestamp_utc_a_fecha_local():
    assert _fecha_actual(datetime(2026, 10, 2, 2)) == date(2026, 10, 1)
    assert _fecha_actual('20261002') == date(2026, 10, 2)
    assert _fecha_actual('invalida') is None
