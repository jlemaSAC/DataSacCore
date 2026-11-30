from fastapi import Depends
from sqlalchemy.orm import Session

from app.db.redis import get_redis_cache_client
from app.db.session import get_db
from app.modules.negocios.ahorro_vista.depositos_y_retiros_diarios.repositories.redis_depositos_y_retiros_diarios_cache import (
    RedisDepositosYRetirosDiariosCache,
)
from app.modules.negocios.ahorro_vista.depositos_y_retiros_diarios.repositories.sql_depositos_y_retiros_diarios_repository import (
    SqlDepositosYRetirosDiariosRepository,
)
from app.modules.negocios.ahorro_vista.depositos_y_retiros_diarios.service import (
    DepositosYRetirosDiariosService,
)
from app.modules.negocios.cartera_de_credito.situacion_crediticia_asesores.repositories.sql_situacion_crediticia_asesores_repository import (
    SqlSituacionCrediticiaAsesoresRepository,
)


def get_depositos_y_retiros_diarios_service(
    db: Session = Depends(get_db),
) -> DepositosYRetirosDiariosService:
    client = get_redis_cache_client(decode_responses=False)
    return DepositosYRetirosDiariosService(
        SqlDepositosYRetirosDiariosRepository(db), SqlSituacionCrediticiaAsesoresRepository(db),
        cache=RedisDepositosYRetirosDiariosCache(client) if client is not None else None,
    )
