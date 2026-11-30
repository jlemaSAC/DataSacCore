from fastapi import APIRouter
from app.modules.negocios.ahorro_restringido.control_diario_cancelacion.router import (
    router as cancelacion_restringidos_router,
)
from app.modules.negocios.ahorro_restringido.control_vencimiento_restringido.router import (
    router as control_vencimiento_restringido_router,
)
from app.modules.negocios.ahorro_vista.depositos_y_retiros_diarios.router import router as depositos_y_retiros_diarios_router
from app.modules.negocios.ahorro_vista.evaluacion_cuentas_ahorro_vista.router import router as evaluacion_cuentas_ahorro_vista_router
from app.modules.negocios.ahorro_vista.resumen_ahorro_vista.router import router as resumen_ahorro_vista_router
from app.modules.negocios.cuentas.control_cuentas_reactivadas.router import router as control_cuentas_reactivadas_router
from app.modules.negocios.cuentas.control_cuentas_inactivas.router import router as control_cuentas_inactivas_router
from app.modules.negocios.cuentas.control_cuentas_por_inactivarse.router import (
    router as control_cuentas_por_inactivarse_router,
)
from app.modules.negocios.cuentas.indicadores_inactividad.router import router as indicadores_inactividad_router
from app.modules.negocios.depositos_a_plazos.control_diario_cancelacion.router import router as control_diario_cancelacion_router
from app.modules.negocios.depositos_a_plazos.control_diario_captaciones.router import router as control_diario_captaciones_router
from app.modules.negocios.depositos_a_plazos.control_vencimiento.router import router as control_vencimiento_router
from app.modules.negocios.depositos_a_plazos.evaluacion_captadores.router import router as evaluacion_captadores_router
from app.modules.negocios.depositos_a_plazos.resumen_depositos_a_plazo.router import (
    router as resumen_depositos_a_plazo_router,
)
from app.modules.negocios.inversiones.depositos_a_plazo.router import router as depositos_router

from app.modules.negocios.colocacion.resumen.router import router as colocacion_resumen_router
from app.modules.negocios.cartera_de_credito.resumen_actual.router import (
    router as cartera_resumen_actual_router,
)
from app.modules.negocios.cartera_de_credito.resumen_diario_asesores.router import (
    router as cartera_resumen_diario_asesores_router,
)
from app.modules.negocios.cartera_de_credito.cartera_improductiva.router import (
    router as cartera_improductiva_router,
)
from app.modules.negocios.cartera_de_credito.situacion_crediticia_asesores.router import (
    router as situacion_crediticia_asesores_router,
)
from app.modules.negocios.cartera_de_credito.matriz_transicion.router import (
    router as matriz_transicion_router,
)
from app.modules.negocios.recuperacion.evaluacion_recuperacion.router import (
    router as evaluacion_recuperacion_router,
)
from app.modules.negocios.recuperacion.recaudacion_acumulada.router import (
    router as recaudacion_acumulada_router,
)
from app.modules.negocios.recuperacion.resumen_recuperacion.router import (
    router as resumen_recuperacion_router,
)
from app.modules.negocios.recuperacion.castigo.router import router as castigo_router
from app.modules.negocios.colocacion.diaria_asesores.router import (
    router as colocacion_diaria_asesores_router,
)
from app.modules.negocios.inicio.router import router as negocio_inicio_router
from app.modules.negocios.cartera_de_credito.control_diario_cartera.router import (
    router as control_diario_cartera_router,
)


router = APIRouter(prefix="/negocios")
router.include_router(control_cuentas_reactivadas_router)
router.include_router(control_cuentas_inactivas_router)
router.include_router(control_cuentas_por_inactivarse_router)
router.include_router(indicadores_inactividad_router)
router.include_router(control_vencimiento_restringido_router)
router.include_router(cancelacion_restringidos_router)
router.include_router(depositos_y_retiros_diarios_router)
router.include_router(evaluacion_cuentas_ahorro_vista_router)
router.include_router(resumen_ahorro_vista_router)
router.include_router(control_diario_captaciones_router)
router.include_router(control_diario_cancelacion_router)
router.include_router(control_vencimiento_router)
router.include_router(evaluacion_captadores_router)
router.include_router(depositos_router)
router.include_router(resumen_depositos_a_plazo_router)
router.include_router(control_diario_cartera_router)
router.include_router(cartera_resumen_actual_router)
router.include_router(cartera_resumen_diario_asesores_router)
router.include_router(cartera_improductiva_router)
router.include_router(situacion_crediticia_asesores_router)
router.include_router(matriz_transicion_router)
router.include_router(colocacion_resumen_router)
router.include_router(evaluacion_recuperacion_router)
router.include_router(recaudacion_acumulada_router)
router.include_router(resumen_recuperacion_router)
router.include_router(castigo_router)
router.include_router(colocacion_diaria_asesores_router)
router.include_router(negocio_inicio_router)
