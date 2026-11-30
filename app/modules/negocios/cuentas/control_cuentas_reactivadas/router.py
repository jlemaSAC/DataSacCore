from fastapi import APIRouter, Depends

from app.modules.auth.dependencies import get_current_auth_context
from app.modules.auth.schemas import AuthContext

from .dependencies import get_control_cuentas_reactivadas_service
from .schemas import (
    ConsultaCuentasReactivadas,
    ConsultaCuentasReactivadasResponse,
    DetalleCuentasReactivadasRequest,
    DetalleCuentasReactivadasResponse,
)
from .service import ControlCuentasReactivadasService


router = APIRouter(prefix="/cuentas", tags=["Negocios - Cuentas reactivadas"])


@router.post("/control-de-cuentas-activas", include_in_schema=False)
@router.post("/control-de-cuentas-reactivadas", response_model=ConsultaCuentasReactivadasResponse)
def consultar_cuentas_reactivadas(
    body: ConsultaCuentasReactivadas,
    auth: AuthContext = Depends(get_current_auth_context),
    servicio: ControlCuentasReactivadasService = Depends(get_control_cuentas_reactivadas_service),
) -> ConsultaCuentasReactivadasResponse:
    return servicio.consultar(body, auth)


@router.post("/control-de-cuentas-activas/detalle", include_in_schema=False)
@router.post("/control-de-cuentas-reactivadas/detalle", response_model=DetalleCuentasReactivadasResponse)
def consultar_detalle_cuentas_reactivadas(
    body: DetalleCuentasReactivadasRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    servicio: ControlCuentasReactivadasService = Depends(get_control_cuentas_reactivadas_service),
) -> DetalleCuentasReactivadasResponse:
    return servicio.detalle(body, auth)
