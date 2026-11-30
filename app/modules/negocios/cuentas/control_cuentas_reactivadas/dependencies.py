from fastapi import Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.auth.repositories.sql_auth_repository import SqlAuthRepository

from .repositories.sql_control_cuentas_reactivadas_repository import SqlControlCuentasReactivadasRepository
from .service import ControlCuentasReactivadasService


def get_control_cuentas_reactivadas_service(
    db: Session = Depends(get_db),
) -> ControlCuentasReactivadasService:
    return ControlCuentasReactivadasService(
        SqlControlCuentasReactivadasRepository(db), SqlAuthRepository(db),
    )
