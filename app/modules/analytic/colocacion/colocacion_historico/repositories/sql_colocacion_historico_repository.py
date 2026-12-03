from datetime import date, datetime

from sqlalchemy import String, case, exists, func, literal_column, or_, select
from sqlalchemy.orm import Session

from app.models.clientes.cliente_model import Cliente
from app.models.colocacion.estado_prestamo_model import EstadoPrestamo
from app.models.colocacion.prestamo_cliente_model import PrestamoCliente
from app.models.colocacion.prestamo_garantiahipotecaria_model import PrestamoGarantiaHipotecaria
from app.models.colocacion.prestamo_garantiainversion_model import PrestamoGarantiaInversion
from app.models.colocacion.prestamo_garantiapersonal_model import PrestamoGarantiaPersonal
from app.models.colocacion.prestamo_garantiaprendaria_model import PrestamoGarantiaPrendaria
from app.models.colocacion.prestamo_model import Prestamo
from app.models.colocacion.prestamo_solicitud_model import PrestamoSolicitud
from app.models.credito.calificacion_contable_model import CalificacionContable
from app.models.credito.solicitud_prestamo_tipoemision_model import SolicitudPrestamoTipoEmision
from app.models.credito.subcalificacion_contable_model import SubcalificacionContable
from app.models.credito.tipo_emision_model import TipoEmision
from app.models.credito.tipo_prestamo_model import TipoPrestamo
from app.models.general.agencia_model import Agencia
from app.models.general.views.division_politica_consolidado import DivisionPoliticaConsolidado
from app.models.seguridad.usuario_model import Usuario
from app.models.sujeto.educacion_model import Educacion
from app.models.sujeto.persona_model import Persona
from app.models.sujeto.persona_natural_model import PersonaNatural
from app.modules.analytic.colocacion.colocacion_historico.domain import (
    ColocacionAgrupada,
    DetalleColocacion,
    DimensionFiltroColocacion,
    DimensionesColocacion,
    PrestamoAdjudicado,
    ResultadoDetalleColocacion,
    TotalesResumenColocacion,
)


def _normalizar(valor: object) -> str:
    return str(valor or "SIN DATOS").strip().upper() or "SIN DATOS"


def _calcular_edad(fecha_nacimiento: datetime | date | None, fecha_referencia: date) -> str:
    if fecha_nacimiento is None:
        return "SIN DATOS"
    nacimiento = fecha_nacimiento.date() if isinstance(fecha_nacimiento, datetime) else fecha_nacimiento
    edad = fecha_referencia.year - nacimiento.year - (
        (fecha_referencia.month, fecha_referencia.day) < (nacimiento.month, nacimiento.day)
    )
    if edad < 0:
        return "SIN DATOS"
    for limite in range(20, 101, 10):
        if edad <= limite:
            return f"HASTA {limite}"
    return "MAS DE 100"


def _rango_sql(columna, rangos: tuple[tuple[float, str], ...], etiqueta_superior=None):
    condiciones = [(columna <= limite, etiqueta) for limite, etiqueta in rangos]
    return case(
        (columna.is_(None), "SIN DATOS"),
        (columna < 0, "SIN DATOS"),
        *condiciones,
        else_=etiqueta_superior or "SIN DATOS",
    )


def _texto_sql(columna):
    return func.upper(func.ltrim(func.rtrim(func.coalesce(columna, "SIN DATOS"))))


def _condicion_evaluacion_sql(id_prestamo, tipo_emision):
    """Replica la condición del ETL y normaliza sólo la presentación de NUEVO."""
    tipo_condicion = _texto_sql(
        func.COLOCACION.RETORNA_TIPOCONDICION_POR_IDPRESTAMO(id_prestamo)
    )
    emision = _texto_sql(tipo_emision)
    return case(
        (
            tipo_condicion == "NUEVO",
            case(
                (emision == "NORMAL", "NORMAL"),
                (emision == "SIN DATOS", "N/A"),
                else_="NUEVO",
            ),
        ),
        else_=tipo_condicion,
    )


class SqlColocacionHistoricoRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def obtener_colocaciones_resumen_agrupadas(
        self,
        fecha_inicio: datetime,
        fecha_fin: datetime,
        agencias: list[str] | None = None,
    ) -> list[ColocacionAgrupada]:
        """Consulta reducida para Negocios, sin los joins dimensionales no usados."""
        tasa_valor = case(
            (Prestamo.tasa.is_(None), None),
            (Prestamo.tasa < 0, None),
            else_=Prestamo.tasa,
        )
        tasa_real_valor = case(
            (Prestamo.tea.is_(None), None),
            (Prestamo.tea < 0, None),
            else_=Prestamo.tea,
        )
        filtros_agencia = []
        if agencias:
            filtros_agencia.append(
                func.upper(func.ltrim(func.rtrim(Agencia.nombre))).in_(
                    [agencia.strip().upper() for agencia in agencias]
                )
            )
        condicion = _condicion_evaluacion_sql(Prestamo.id, TipoEmision.nombre)

        base = (
            select(
                Prestamo.id.label("id_prestamo"),
                Prestamo.deuda_inicial.label("deuda_inicial"),
                Agencia.nombre.label("agencia"),
                condicion.label("condicion"),
                TipoPrestamo.nombre.label("tipo_prestamo"),
                CalificacionContable.nombre.label("producto"),
                SubcalificacionContable.nombre.label("segmento"),
                func.coalesce(Usuario.nombre, Prestamo.codigo_usuario).label("asesor"),
                tasa_valor.label("tasa_valor"),
                tasa_real_valor.label("tasa_real_valor"),
            )
            .select_from(Prestamo)
            .join(PrestamoCliente, PrestamoCliente.id_prestamo == Prestamo.id)
            .join(EstadoPrestamo, EstadoPrestamo.codigo == Prestamo.codigo_estado)
            .join(Agencia, Agencia.id == Prestamo.id_agencia)
            .outerjoin(Usuario, Usuario.usuario == Prestamo.codigo_usuario)
            .outerjoin(
                SubcalificacionContable,
                SubcalificacionContable.codigo == Prestamo.codigo_subcalificacion_contable,
            )
            .outerjoin(
                CalificacionContable,
                CalificacionContable.codigo == SubcalificacionContable.codigo_calificacion_contable,
            )
            .outerjoin(PrestamoSolicitud, PrestamoSolicitud.id_prestamo == Prestamo.id)
            .outerjoin(
                SolicitudPrestamoTipoEmision,
                SolicitudPrestamoTipoEmision.id_solicitud == PrestamoSolicitud.id_solicitud,
            )
            .outerjoin(
                TipoEmision,
                TipoEmision.codigo == SolicitudPrestamoTipoEmision.codigo_tipo_emision,
            )
            .outerjoin(TipoPrestamo, TipoPrestamo.codigo == Prestamo.codigo_tipo_prestamo)
            .where(PrestamoCliente.activo == 1)
            .where(PrestamoCliente.es_principal == 1)
            .where(EstadoPrestamo.nombre != "CANCELADO")
            .where(Prestamo.fecha_adjudicacion >= fecha_inicio)
            .where(Prestamo.fecha_adjudicacion <= fecha_fin)
            .where(*filtros_agencia)
            .distinct()
            .subquery()
        )
        columnas_grupo = (
            base.c.agencia,
            base.c.condicion,
            base.c.tipo_prestamo,
            base.c.producto,
            base.c.segmento,
            base.c.asesor,
            base.c.tasa_valor,
            base.c.tasa_real_valor,
        )
        statement = select(
            *columnas_grupo,
            func.count(func.distinct(base.c.id_prestamo)).label("operaciones"),
            func.sum(base.c.deuda_inicial).label("saldo_inicial"),
        ).group_by(*columnas_grupo)

        resultado: list[ColocacionAgrupada] = []
        for row in self.db.execute(statement):
            dimensiones = DimensionesColocacion(
                periodo=fecha_inicio.strftime("%Y-%m"),
                anio=fecha_inicio.year,
                mes=fecha_inicio.month,
                agencia=_normalizar(row[0]),
                condicion=_normalizar(row[1]),
                tipo_prestamo=_normalizar(row[2]),
                producto=_normalizar(row[3]),
                segmento=_normalizar(row[4]),
                asesor=_normalizar(row[5]),
                provincia="SIN DATOS",
                canton="SIN DATOS",
                parroquia="SIN DATOS",
                educacion="SIN DATOS",
                edad="SIN DATOS",
                garantia="SIN DATOS",
                monto="SIN DATOS",
                tasa="SIN DATOS",
                tasa_valor=float(row[6]) if row[6] is not None else None,
                tasa_real="SIN DATOS",
                tasa_real_valor=float(row[7]) if row[7] is not None else None,
                plazo="SIN DATOS",
                plazo_valor=None,
            )
            resultado.append(
                ColocacionAgrupada(
                    dimensiones=dimensiones,
                    operaciones=int(row[8] or 0),
                    saldo_inicial=float(row[9] or 0.0),
                )
            )
        return resultado

    def obtener_totales_resumen(
        self,
        fecha_inicio: datetime,
        fecha_fin: datetime,
        agencias: list[str] | None = None,
    ) -> TotalesResumenColocacion:
        """Calcula los indicadores de Negocios sin agrupar por dimensiones."""
        tasa_valor = case(
            (Prestamo.tasa.is_(None), None),
            (Prestamo.tasa < 0, None),
            else_=Prestamo.tasa,
        )
        tasa_real_valor = case(
            (Prestamo.tea.is_(None), None),
            (Prestamo.tea < 0, None),
            else_=Prestamo.tea,
        )
        filtros_agencia = []
        if agencias:
            filtros_agencia.append(
                func.upper(func.ltrim(func.rtrim(Agencia.nombre))).in_(
                    [agencia.strip().upper() for agencia in agencias]
                )
            )

        base = (
            select(
                Prestamo.id.label("id_prestamo"),
                Prestamo.deuda_inicial.label("deuda_inicial"),
                tasa_valor.label("tasa_valor"),
                tasa_real_valor.label("tasa_real_valor"),
            )
            .select_from(Prestamo)
            .join(PrestamoCliente, PrestamoCliente.id_prestamo == Prestamo.id)
            .join(EstadoPrestamo, EstadoPrestamo.codigo == Prestamo.codigo_estado)
            .join(Agencia, Agencia.id == Prestamo.id_agencia)
            .where(PrestamoCliente.activo == 1)
            .where(PrestamoCliente.es_principal == 1)
            .where(EstadoPrestamo.nombre != "CANCELADO")
            .where(Prestamo.fecha_adjudicacion >= fecha_inicio)
            .where(Prestamo.fecha_adjudicacion <= fecha_fin)
            .where(*filtros_agencia)
            .distinct()
            .subquery()
        )
        resultado = self.db.execute(
            select(
                func.count(base.c.id_prestamo).label("operaciones"),
                func.coalesce(func.sum(base.c.deuda_inicial), 0).label("saldo_inicial"),
                func.coalesce(func.sum(base.c.tasa_valor), 0).label("suma_tasa_nominal"),
                func.sum(case((base.c.tasa_valor.is_not(None), 1), else_=0)).label(
                    "operaciones_tasa_nominal"
                ),
                func.coalesce(func.sum(base.c.tasa_real_valor), 0).label("suma_tasa_real"),
                func.sum(case((base.c.tasa_real_valor.is_not(None), 1), else_=0)).label(
                    "operaciones_tasa_real"
                ),
            )
        ).one()
        return TotalesResumenColocacion(
            operaciones=int(resultado.operaciones or 0),
            saldo_inicial=float(resultado.saldo_inicial or 0.0),
            suma_tasa_nominal=float(resultado.suma_tasa_nominal or 0.0),
            operaciones_tasa_nominal=int(resultado.operaciones_tasa_nominal or 0),
            suma_tasa_real=float(resultado.suma_tasa_real or 0.0),
            operaciones_tasa_real=int(resultado.operaciones_tasa_real or 0),
        )

    def obtener_prestamos_adjudicados_resumen(
        self,
        fecha_inicio: datetime,
        fecha_fin: datetime,
        agencias: list[str] | None = None,
    ) -> list[PrestamoAdjudicado]:
        """Devuelve las operaciones adjudicadas para el detalle de Negocios."""
        filtros_agencia = []
        if agencias:
            filtros_agencia.append(
                func.upper(func.ltrim(func.rtrim(Agencia.nombre))).in_(
                    [agencia.strip().upper() for agencia in agencias]
                )
            )

        statement = (
            select(
                Prestamo.numero.label("numero_operacion"),
                CalificacionContable.nombre.label("producto"),
                Prestamo.deuda_inicial.label("valor"),
                Agencia.nombre.label("agencia"),
                TipoPrestamo.nombre.label("tipo_prestamo"),
                func.coalesce(Usuario.nombre, Prestamo.codigo_usuario).label("asesor"),
                Prestamo.fecha_adjudicacion.label("fecha_adjudicacion"),
                Prestamo.tasa.label("tasa_nominal"),
                Prestamo.tea.label("tasa_real"),
            )
            .select_from(Prestamo)
            .join(PrestamoCliente, PrestamoCliente.id_prestamo == Prestamo.id)
            .join(EstadoPrestamo, EstadoPrestamo.codigo == Prestamo.codigo_estado)
            .join(Agencia, Agencia.id == Prestamo.id_agencia)
            .outerjoin(Usuario, Usuario.usuario == Prestamo.codigo_usuario)
            .outerjoin(
                SubcalificacionContable,
                SubcalificacionContable.codigo == Prestamo.codigo_subcalificacion_contable,
            )
            .outerjoin(
                CalificacionContable,
                CalificacionContable.codigo == SubcalificacionContable.codigo_calificacion_contable,
            )
            .outerjoin(TipoPrestamo, TipoPrestamo.codigo == Prestamo.codigo_tipo_prestamo)
            .where(PrestamoCliente.activo == 1)
            .where(PrestamoCliente.es_principal == 1)
            .where(EstadoPrestamo.nombre != "CANCELADO")
            .where(Prestamo.fecha_adjudicacion >= fecha_inicio)
            .where(Prestamo.fecha_adjudicacion <= fecha_fin)
            .where(*filtros_agencia)
            .distinct()
            .order_by(Agencia.nombre, Prestamo.fecha_adjudicacion, Prestamo.numero)
        )
        return [
            PrestamoAdjudicado(
                numero_operacion=_normalizar(row.numero_operacion),
                producto=_normalizar(row.producto),
                valor=float(row.valor or 0.0),
                agencia=_normalizar(row.agencia),
                tipo_prestamo=_normalizar(row.tipo_prestamo),
                asesor=_normalizar(row.asesor),
                fecha_adjudicacion=row.fecha_adjudicacion.date()
                if isinstance(row.fecha_adjudicacion, datetime)
                else row.fecha_adjudicacion,
                tasa_nominal=float(row.tasa_nominal) if row.tasa_nominal is not None else None,
                tasa_real=float(row.tasa_real) if row.tasa_real is not None else None,
            )
            for row in self.db.execute(statement)
        ]

    def obtener_detalles_resumen(
        self,
        fecha_inicio: datetime,
        fecha_fin: datetime,
        agencias: list[str],
        dimension: DimensionFiltroColocacion,
        valor_dimension: str,
        asesores: list[str] | None = None,
        condiciones: list[str] | None = None,
        tasa_desde: float | None = None,
        tasa_hasta_exclusiva: float | None = None,
        limite: int = 500,
    ) -> ResultadoDetalleColocacion:
        """Devuelve un prefijo ordenado y sus totales sin materializar todo el detalle."""
        agencia = _texto_sql(Agencia.nombre)
        condicion = _condicion_evaluacion_sql(Prestamo.id, TipoEmision.nombre)
        tipo_prestamo = _texto_sql(TipoPrestamo.nombre)
        producto = _texto_sql(CalificacionContable.nombre)
        segmento = _texto_sql(SubcalificacionContable.nombre)
        asesor = _texto_sql(func.coalesce(Usuario.nombre, Prestamo.codigo_usuario))
        numero_operacion = _texto_sql(Prestamo.numero).label("numero_operacion")
        dimensiones = {
            "agencia": agencia,
            "condicion": condicion,
            "tipo_prestamo": tipo_prestamo,
            "producto": producto,
            "segmento": segmento,
            "asesor": asesor,
            "tasa_normal": Prestamo.tasa,
            "tasa_real": Prestamo.tea,
        }

        valor_dimension_normalizado: str | float | None = valor_dimension.strip().upper()
        usa_rango_tasa_real = (
            dimension == "tasa_real" and tasa_desde is not None and tasa_hasta_exclusiva is not None
        )
        if dimension in {"tasa_normal", "tasa_real"} and not usa_rango_tasa_real:
            valor_dimension_normalizado = (
                None if valor_dimension.strip().upper() == "SIN DATOS" else float(valor_dimension)
            )

        filtro_dimension = dimensiones[dimension] == valor_dimension_normalizado
        if usa_rango_tasa_real:
            filtro_dimension = (Prestamo.tea >= tasa_desde) & (Prestamo.tea < tasa_hasta_exclusiva)
        if dimension in {"tasa_normal", "tasa_real"} and valor_dimension_normalizado is None:
            filtro_dimension = or_(dimensiones[dimension].is_(None), dimensiones[dimension] < 0)

        filtros = [
            agencia.in_([valor.strip().upper() for valor in agencias]),
            filtro_dimension,
        ]
        if asesores:
            filtros.append(asesor.in_([valor.strip().upper() for valor in asesores]))
        if condiciones:
            filtros.append(
                condicion.in_([valor.strip().upper() for valor in condiciones])
            )

        base = (
            select(
                _texto_sql(func.cast(Cliente.numero, String)).label("numero_cliente"),
                _texto_sql(Persona.nombre).label("nombre_cliente"),
                numero_operacion,
                agencia.label("agencia"),
                asesor.label("asesor"),
                condicion.label("tipo_condicion"),
                producto.label("producto"),
                tipo_prestamo.label("tipo_prestamo"),
                segmento.label("segmento"),
                Prestamo.tasa.label("tasa_nominal"),
                Prestamo.tea.label("tasa_real"),
                Prestamo.deuda_inicial.label("monto_colocado"),
            )
            .select_from(Prestamo)
            .join(PrestamoCliente, PrestamoCliente.id_prestamo == Prestamo.id)
            .join(EstadoPrestamo, EstadoPrestamo.codigo == Prestamo.codigo_estado)
            .join(Agencia, Agencia.id == Prestamo.id_agencia)
            .outerjoin(Cliente, Cliente.id == PrestamoCliente.id_cliente)
            .outerjoin(Persona, Persona.id == Cliente.id_persona)
            .outerjoin(Usuario, Usuario.usuario == Prestamo.codigo_usuario)
            .outerjoin(
                SubcalificacionContable,
                SubcalificacionContable.codigo == Prestamo.codigo_subcalificacion_contable,
            )
            .outerjoin(
                CalificacionContable,
                CalificacionContable.codigo == SubcalificacionContable.codigo_calificacion_contable,
            )
            .outerjoin(PrestamoSolicitud, PrestamoSolicitud.id_prestamo == Prestamo.id)
            .outerjoin(
                SolicitudPrestamoTipoEmision,
                SolicitudPrestamoTipoEmision.id_solicitud == PrestamoSolicitud.id_solicitud,
            )
            .outerjoin(
                TipoEmision,
                TipoEmision.codigo == SolicitudPrestamoTipoEmision.codigo_tipo_emision,
            )
            .outerjoin(TipoPrestamo, TipoPrestamo.codigo == Prestamo.codigo_tipo_prestamo)
            .where(PrestamoCliente.activo == 1)
            .where(PrestamoCliente.es_principal == 1)
            .where(EstadoPrestamo.nombre != "CANCELADO")
            .where(Prestamo.fecha_adjudicacion >= fecha_inicio)
            .where(Prestamo.fecha_adjudicacion <= fecha_fin)
            .where(*filtros)
            .distinct()
            .subquery()
        )
        # Un prefijo vacío aún necesita una fila para leer los totales.
        filas = self.db.execute(
            select(
                base,
                func.count().over().label("total_registros"),
                func.coalesce(func.sum(base.c.monto_colocado).over(), 0).label("total_monto_colocado"),
            )
            .order_by(base.c.numero_operacion, base.c.numero_cliente)
            .limit(limite or 1)
        ).all()
        totales = filas[0] if filas else None
        return ResultadoDetalleColocacion(
            items=[
                DetalleColocacion(
                    numero_cliente=str(row.numero_cliente or "SIN DATOS"),
                    nombre_cliente=str(row.nombre_cliente or "SIN DATOS"),
                    numero_operacion=str(row.numero_operacion or "SIN DATOS"),
                    agencia=str(row.agencia or "SIN DATOS"),
                    asesor=str(row.asesor or "SIN DATOS"),
                    tipo_condicion=str(row.tipo_condicion or "SIN DATOS"),
                    producto=str(row.producto or "SIN DATOS"),
                    tipo_prestamo=str(row.tipo_prestamo or "SIN DATOS"),
                    segmento=str(row.segmento or "SIN DATOS"),
                    tasa_nominal=float(row.tasa_nominal) if row.tasa_nominal is not None else None,
                    tasa_real=float(row.tasa_real) if row.tasa_real is not None else None,
                    monto_colocado=float(row.monto_colocado or 0.0),
                )
                for row in filas[:limite]
            ],
            total_registros=int(totales.total_registros) if totales else 0,
            total_monto_colocado=float(totales.total_monto_colocado) if totales else 0.0,
        )

    def obtener_colocaciones_agrupadas(
        self,
        fecha_inicio: datetime,
        fecha_fin: datetime,
        agencias: list[str] | None = None,
    ) -> list[ColocacionAgrupada]:
        monto = _rango_sql(
            Prestamo.deuda_inicial,
            (
                (3000,   "Hasta 3.000"),
                (5000,   "Hasta 5.000"),
                (8000,   "Hasta 8.000"),
                (10000,  "Hasta 10.000"),
                (20000,  "Hasta 20.000"),
                (30000,  "Hasta 30.000"),
                (40000,  "Hasta 40.000"),
                (50000,  "Hasta 50.000"),
                (60000,  "Hasta 60.000"),
                (70000,  "Hasta 70.000"),
                (80000,  "Hasta 80.000"),
                (90000,  "Hasta 90.000"),
                (100000, "Hasta 100.000"),
            ),
            "Mas de 100.000",
        )
        tasa = _rango_sql(
            Prestamo.tasa,
            (
                (13, "Hasta 13"),
                (14, "Hasta 14"),
                (16, "Hasta 16"),
                (17, "Hasta 17"),
                (18, "Hasta 18"),
                (19, "Hasta 19"),
                (20, "Hasta 20"),
                (21, "Hasta 21"),
            ),
                     "Mas de 22",
        )
        tasa_valor = case(
            (Prestamo.tasa.is_(None), None),
            (Prestamo.tasa < 0, None),
            else_=Prestamo.tasa,
        )
        tasa_real = _rango_sql(
            Prestamo.tea,
            (
                (13, "Hasta 13"),
                (14, "Hasta 14"),
                (16, "Hasta 16"),
                (17, "Hasta 17"),
                (18, "Hasta 18"),
                (19, "Hasta 19"),
                (20, "Hasta 20"),
                (21, "Hasta 21"),
            ),
            "Mas de 22",
        )
        tasa_real_valor = case(
            (Prestamo.tea.is_(None), None),
            (Prestamo.tea < 0, None),
            else_=Prestamo.tea,
        )
        fechas_plazo_validas = Prestamo.fecha_vencimiento >= Prestamo.fecha_adjudicacion
        plazo = case(
            *(
                (
                    fechas_plazo_validas
                    & (
                        Prestamo.fecha_vencimiento
                        <= func.dateadd(
                            literal_column("year"),
                            anios,
                            Prestamo.fecha_adjudicacion,
                        )
                    ),
                    etiqueta,
                )
                for anios, etiqueta in (
                    (1,  "Hasta 1 AÑO"),
                    (2,  "Hasta 2 AÑOS"),
                    (3,  "Hasta 3 AÑOS"),
                    (4,  "Hasta 4 AÑOS"),
                    (5,  "Hasta 5 AÑOS"),
                    (6,  "Hasta 6 AÑOS"),
                    (7,  "Hasta 7 AÑOS"),
                    (8,  "Hasta 8 AÑOS"),
                    (10, "Hasta 10 AÑOS")
                )
            ),
            else_=case(
                (fechas_plazo_validas, "Mas de 10 AÑOS"),
                else_="SIN DATOS",
            ),
        )
        plazo_valor = case(
            (fechas_plazo_validas, func.datediff(literal_column("day"), Prestamo.fecha_adjudicacion, Prestamo.fecha_vencimiento)),
            else_=None,
        )
        garantia = case(
            (
                exists(
                    select(1).where(
                        PrestamoGarantiaPersonal.id_prestamo == Prestamo.id,
                        PrestamoGarantiaPersonal.activo == 1,
                    )
                ),
                "PERSONAL",
            ),
            (
                exists(
                    select(1).where(
                        PrestamoGarantiaHipotecaria.id_prestamo == Prestamo.id,
                        PrestamoGarantiaHipotecaria.activo == 1,
                    )
                ),
                "HIPOTECARIA",
            ),
            (
                exists(
                    select(1).where(
                        PrestamoGarantiaInversion.id_prestamo == Prestamo.id,
                        PrestamoGarantiaInversion.activo == 1,
                    )
                ),
                "LIQUIDA",
            ),
            (
                exists(
                    select(1).where(
                        PrestamoGarantiaPrendaria.id_prestamo == Prestamo.id,
                        PrestamoGarantiaPrendaria.activo == 1,
                    )
                ),
                "PRENDARIA",
            ),
            else_="SIN GARANTIA",
        )
        filtros_agencia = []
        if agencias:
            filtros_agencia.append(
                func.upper(func.ltrim(func.rtrim(Agencia.nombre))).in_(
                    [agencia.strip().upper() for agencia in agencias]
                )
            )

        base = (
            select(
                Prestamo.id.label("id_prestamo"),
                Prestamo.deuda_inicial.label("deuda_inicial"),
                Agencia.nombre.label("agencia"),
                TipoEmision.nombre.label("condicion"),
                TipoPrestamo.nombre.label("tipo_prestamo"),
                CalificacionContable.nombre.label("producto"),
                SubcalificacionContable.nombre.label("segmento"),
                func.coalesce(Usuario.nombre, Prestamo.codigo_usuario).label("asesor"),
                DivisionPoliticaConsolidado.provincia.label("provincia"),
                DivisionPoliticaConsolidado.canton.label("canton"),
                DivisionPoliticaConsolidado.parroquia.label("parroquia"),
                Educacion.nombre.label("educacion"),
                PersonaNatural.fecha_nacimiento.label("fecha_nacimiento"),
                garantia.label("garantia"),
                monto.label("monto"),
                tasa.label("tasa"),
                tasa_valor.label("tasa_valor"),
                tasa_real.label("tasa_real"),
                tasa_real_valor.label("tasa_real_valor"),
                plazo.label("plazo"),
                plazo_valor.label("plazo_valor"),
            )
            .select_from(Prestamo)
            .join(PrestamoCliente, PrestamoCliente.id_prestamo == Prestamo.id)
            .join(EstadoPrestamo, EstadoPrestamo.codigo == Prestamo.codigo_estado)
            .join(Agencia, Agencia.id == Prestamo.id_agencia)
            .join(Cliente, Cliente.id == PrestamoCliente.id_cliente)
            .join(Persona, Persona.id == Cliente.id_persona)
            .outerjoin(PersonaNatural, PersonaNatural.id_persona == Persona.id)
            .outerjoin(Educacion, Educacion.codigo == PersonaNatural.codigo_educacion)
            .outerjoin(
                DivisionPoliticaConsolidado,
                DivisionPoliticaConsolidado.id_division_nivel_bajo == Persona.id_residencia,
            )
            .outerjoin(Usuario, Usuario.usuario == Prestamo.codigo_usuario)
            .outerjoin(
                SubcalificacionContable,
                SubcalificacionContable.codigo == Prestamo.codigo_subcalificacion_contable,
            )
            .outerjoin(
                CalificacionContable,
                CalificacionContable.codigo
                == SubcalificacionContable.codigo_calificacion_contable,
            )
            .outerjoin(PrestamoSolicitud, PrestamoSolicitud.id_prestamo == Prestamo.id)
            .outerjoin(
                SolicitudPrestamoTipoEmision,
                SolicitudPrestamoTipoEmision.id_solicitud == PrestamoSolicitud.id_solicitud,
            )
            .outerjoin(
                TipoEmision,
                TipoEmision.codigo == SolicitudPrestamoTipoEmision.codigo_tipo_emision,
            )
            .outerjoin(TipoPrestamo, TipoPrestamo.codigo == Prestamo.codigo_tipo_prestamo)
            .where(PrestamoCliente.activo == 1)
            .where(PrestamoCliente.es_principal == 1)
            .where(EstadoPrestamo.nombre != "CANCELADO")
            .where(Prestamo.fecha_adjudicacion >= fecha_inicio)
            .where(Prestamo.fecha_adjudicacion <= fecha_fin)
            .where(*filtros_agencia)
            .distinct()
            .subquery()
        )
        columnas_grupo = (
            base.c.agencia,
            base.c.condicion,
            base.c.tipo_prestamo,
            base.c.producto,
            base.c.segmento,
            base.c.asesor,
            base.c.provincia,
            base.c.canton,
            base.c.parroquia,
            base.c.educacion,
            base.c.fecha_nacimiento,
            base.c.garantia,
            base.c.monto,
            base.c.tasa,
            base.c.tasa_valor,
            base.c.tasa_real,
            base.c.tasa_real_valor,
            base.c.plazo,
            base.c.plazo_valor,
        )
        statement = (
            select(
                *columnas_grupo,
                func.count(func.distinct(base.c.id_prestamo)).label("operaciones"),
                func.sum(base.c.deuda_inicial).label("saldo_inicial"),
            )
            .group_by(*columnas_grupo)
        )

        resultado: dict[DimensionesColocacion, ColocacionAgrupada] = {}
        for row in self.db.execute(statement):
            dimensiones = DimensionesColocacion(
                periodo=fecha_inicio.strftime("%Y-%m"),
                anio=fecha_inicio.year,
                mes=fecha_inicio.month,
                agencia=_normalizar(row[0]),
                condicion=_normalizar(row[1]),
                tipo_prestamo=_normalizar(row[2]),
                producto=_normalizar(row[3]),
                segmento=_normalizar(row[4]),
                asesor=_normalizar(row[5]),
                provincia=_normalizar(row[6]),
                canton=_normalizar(row[7]),
                parroquia=_normalizar(row[8]),
                educacion=_normalizar(row[9]),
                edad=_calcular_edad(row[10], fecha_fin.date()),
                garantia=_normalizar(row[11]),
                monto=str(row[12] or "SIN DATOS").strip() or "SIN DATOS",
                tasa=str(row[13] or "SIN DATOS").strip() or "SIN DATOS",
                tasa_valor=float(row[14]) if row[14] is not None else None,
                tasa_real=str(row[15] or "SIN DATOS").strip() or "SIN DATOS",
                tasa_real_valor=float(row[16]) if row[16] is not None else None,
                plazo=str(row[17] or "SIN DATOS").strip() or "SIN DATOS",
                plazo_valor=int(row[18]) if row[18] is not None else None,
            )
            actual = resultado.setdefault(
                dimensiones,
                ColocacionAgrupada(dimensiones=dimensiones, operaciones=0, saldo_inicial=0.0),
            )
            actual.operaciones += int(row[19] or 0)
            actual.saldo_inicial += float(row[20] or 0.0)
        return list(resultado.values())
