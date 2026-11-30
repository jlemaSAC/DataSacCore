from fastapi import HTTPException

from app.modules.auth.repositories.sql_auth_repository import SqlAuthRepository
from app.modules.auth.schemas import AuthContext

from ..resumen import fecha_de_sistema, ids_agencia
from .repositories.sql_control_cuentas_reactivadas_repository import SqlControlCuentasReactivadasRepository
from .schemas import (
    ConsultaCuentasReactivadas,
    ConsultaCuentasReactivadasResponse,
    DesgloseReactivaciones,
    DetalleCuentasReactivadasRequest,
    DetalleCuentasReactivadasResponse,
    JefeAgenciaReactivaciones,
    ReactivacionDetalle,
)


class ControlCuentasReactivadasService:
    def __init__(
        self, repositorio: SqlControlCuentasReactivadasRepository, oficinas: SqlAuthRepository,
    ) -> None:
        self.repositorio = repositorio
        self.oficinas = oficinas

    def consultar(
        self, body: ConsultaCuentasReactivadas, auth: AuthContext,
    ) -> ConsultaCuentasReactivadasResponse:
        agencias = self._validar_consulta(body, auth)
        desglose = [
            DesgloseReactivaciones.model_validate(fila)
            for fila in self.repositorio.obtener_resumen(agencias, body.fecha_inicio, body.fecha_fin)
        ]
        ids_con_resultados = sorted({fila.id_agencia for fila in desglose})
        return ConsultaCuentasReactivadasResponse(
            jefes_agencia=[
                JefeAgenciaReactivaciones.model_validate(fila)
                for fila in self.repositorio.obtener_jefes_agencia(ids_con_resultados)
            ],
            desglose=desglose,
        )

    def detalle(
        self, body: DetalleCuentasReactivadasRequest, auth: AuthContext,
    ) -> DetalleCuentasReactivadasResponse:
        agencias = self._validar_consulta(body, auth)
        filas = self.repositorio.obtener_detalle(
            agencias, body.fecha_inicio, body.fecha_fin,
            cargos=body.cargos, asesores=body.asesores,
            codigo_tipo_cuenta=body.codigo_tipo_cuenta,
            desplazamiento=body.desplazamiento, tamano_pagina=body.tamano_pagina,
            sin_paginacion=body.sin_paginacion,
        )
        return DetalleCuentasReactivadasResponse(
            filas=[ReactivacionDetalle.model_validate(fila) for fila in filas],
        )

    def _validar_consulta(self, body: ConsultaCuentasReactivadas, auth: AuthContext) -> list[int]:
        if body.fecha_fin > fecha_de_sistema(auth):
            raise HTTPException(400, "La fecha final no puede superar la fecha del sistema.")

        agencias = ids_agencia(body)
        habilitadas = {oficina.id for oficina in self.oficinas.get_oficinas_consulta(auth.usuario.sub)}
        if not habilitadas.issuperset(agencias):
            raise HTTPException(403, "La consulta incluye agencias que no tienes habilitadas.")
        return agencias
