from __future__ import annotations

from datetime import date, timedelta
from typing import NamedTuple

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.colocacion.prestamo_model import Prestamo
from app.models.general.agencia_model import Agencia
from app.models.nomina.empleado_model import Empleado
from app.models.nomina.empleado_usuario_model import EmpleadoUsuario
from app.models.seguridad.usuario_model import Usuario


class ColocacionAsesorDia(NamedTuple):
    codigo_usuario: str
    asesor: str
    operaciones_hoy: int
    monto_colocado_hoy: float
    operaciones_ayer: int
    monto_colocado_ayer: float


class ColocacionDiariaData(NamedTuple):
    id_agencia: int
    agencia: str
    asesores: list[ColocacionAsesorDia]


class SqlColocacionDiariaAsesoresRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def obtener_colocaciones(
        self,
        *,
        id_agencia: int,
        fecha: date,
    ) -> ColocacionDiariaData | None:
        empleado_activo = (
            select(1)
            .select_from(EmpleadoUsuario)
            .join(Empleado, Empleado.id == EmpleadoUsuario.id_empleado)
            .where(
                EmpleadoUsuario.codigo_usuario == Usuario.usuario,
                Empleado.codigo_estado_empleado == "A",
            )
            .exists()
        )
        fecha_ayer = fecha - timedelta(days=1)
        operaciones_hoy = func.sum(
            case((Prestamo.fecha_adjudicacion >= fecha, 1), else_=0)
        )
        monto_hoy = func.sum(
            case((Prestamo.fecha_adjudicacion >= fecha, Prestamo.deuda_inicial), else_=0)
        )
        operaciones_ayer = func.sum(
            case((Prestamo.fecha_adjudicacion < fecha, 1), else_=0)
        )
        monto_ayer = func.sum(
            case((Prestamo.fecha_adjudicacion < fecha, Prestamo.deuda_inicial), else_=0)
        )
        colocaciones = (
            select(
                Prestamo.id_agencia,
                Usuario.usuario.label("codigo_usuario"),
                Usuario.nombre.label("asesor"),
                operaciones_hoy.label("operaciones_hoy"),
                monto_hoy.label("monto_colocado_hoy"),
                operaciones_ayer.label("operaciones_ayer"),
                monto_ayer.label("monto_colocado_ayer"),
            )
            .select_from(Prestamo)
            .join(Usuario, Prestamo.codigo_usuario == Usuario.usuario)
            .where(
                Prestamo.id_agencia == id_agencia,
                Usuario.id_agencia == id_agencia,
                Usuario.activo,
                Usuario.puede_ingresar_sistema,
                empleado_activo,
                Prestamo.fecha_adjudicacion >= fecha_ayer,
                Prestamo.fecha_adjudicacion < fecha + timedelta(days=1),
            )
            .group_by(Prestamo.id_agencia, Usuario.usuario, Usuario.nombre)
            .subquery()
        )
        filas = self.db.execute(
            select(Agencia.nombre.label("agencia"), colocaciones)
            .outerjoin(colocaciones, colocaciones.c.id_agencia == Agencia.id)
            .where(Agencia.id == id_agencia)
            .order_by(colocaciones.c.monto_colocado_hoy.desc(), colocaciones.c.asesor.asc())
        ).all()
        if not filas or not filas[0].agencia:
            return None

        return ColocacionDiariaData(
            id_agencia=int(id_agencia),
            agencia=str(filas[0].agencia).strip(),
            asesores=[
                ColocacionAsesorDia(
                    codigo_usuario=str(fila.codigo_usuario),
                    asesor=str(fila.asesor),
                    operaciones_hoy=int(fila.operaciones_hoy or 0),
                    monto_colocado_hoy=float(fila.monto_colocado_hoy or 0),
                    operaciones_ayer=int(fila.operaciones_ayer or 0),
                    monto_colocado_ayer=float(fila.monto_colocado_ayer or 0),
                )
                for fila in filas
                if fila.codigo_usuario is not None
            ],
        )
