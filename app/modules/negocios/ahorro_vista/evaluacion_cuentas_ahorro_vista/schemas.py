from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, model_validator

from app.modules.negocios.cartera_de_credito.situacion_crediticia_asesores.schemas import (
    SituacionCrediticiaAgenciaGerenteItem,
)


class EvaluacionCuentasAhorroVistaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fecha_inicio: date
    fecha_fin: date
    id_agencia: int = Field(default=0, ge=0, description="0 para consolidado.")
    es_programado: bool = Field(
        default=False, description="true para cuentas restringidas; false para Ahorro Vista.",
    )

    @model_validator(mode="after")
    def validar_rango(self) -> "EvaluacionCuentasAhorroVistaRequest":
        if self.fecha_inicio > self.fecha_fin:
            raise ValueError("fecha_inicio no puede ser posterior a fecha_fin.")
        if self.fecha_inicio.replace(day=1) != self.fecha_fin.replace(day=1):
            raise ValueError("fecha_inicio y fecha_fin deben pertenecer al mismo mes.")
        return self


class CuentaAhorroVistaVariacion(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    saldo: float = Field(alias="Saldo")
    cuentas: int = Field(alias="Cuentas")
    tasa_promedio: float | None = Field(alias="TasaPromedio")


class CuentaAhorroVistaValores(CuentaAhorroVistaVariacion):
    cuentas: int = Field(alias="Cuentas", ge=0)
    suma_tasas: float = Field(
        alias="SumaTasas",
        description="Sumar y dividir por Cuentas para reagrupar la tasa sin promediar promedios.",
    )


class CuentaAhorroVistaFila(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    codigo_usuario: str = Field(alias="CodigoUsuario")
    cargo_asesor: str = Field(alias="CargoAsesor", description="Cargo del usuario en la nómina actual.")
    id_agencia: int = Field(alias="IdAgencia")
    codigo_producto: str = Field(alias="CodigoProducto", description="TIPO_CUENTA.CODIGO.")
    producto_ahorro: str = Field(alias="ProductoAhorro")
    nombre_asesor_actual: str | None = Field(alias="NombreAsesorActual")
    nombre_asesor_cierre_mes_anterior: str | None = Field(alias="NombreAsesorCierreMesAnterior")
    agencia_actual: str | None = Field(alias="AgenciaActual")
    agencia_cierre_mes_anterior: str | None = Field(alias="AgenciaCierreMesAnterior")
    valores_actual: CuentaAhorroVistaValores | None = Field(alias="ValoresActual")
    valores_cierre_mes_anterior: CuentaAhorroVistaValores | None = Field(alias="ValoresCierreMesAnterior")


class CuentaAhorroVistaComparacion(CuentaAhorroVistaFila):
    clave: str = Field(alias="Clave", description="Usuario::agencia::tipo de cuenta.")
    diferencias_cierre_mes_anterior: CuentaAhorroVistaVariacion = Field(alias="DiferenciasCierreMesAnterior")


class EvaluacionCuentasAhorroVistaCortes(BaseModel):
    fecha_inicio: date
    fecha_fin: date
    fecha_corte_actual: date
    fecha_corte_cierre_mes_anterior: date
    agencias_gerentes_oficina: list[SituacionCrediticiaAgenciaGerenteItem]


class EvaluacionCuentasAhorroVistaCompactaResponse(EvaluacionCuentasAhorroVistaCortes):
    comparacion: list[CuentaAhorroVistaFila]


class EvaluacionCuentasAhorroVistaResponse(EvaluacionCuentasAhorroVistaCortes):
    comparacion: list[CuentaAhorroVistaComparacion]
    faltantes_en_cierre_mes_anterior: list[str]
    faltantes_en_actual: list[str]


def _formato_de_respuesta(respuesta: object) -> str:
    if isinstance(respuesta, EvaluacionCuentasAhorroVistaResponse):
        return "completa"
    if isinstance(respuesta, dict) and "faltantes_en_actual" in respuesta:
        return "completa"
    return "compacta"


EvaluacionCuentasAhorroVistaRespuesta = Annotated[
    Annotated[EvaluacionCuentasAhorroVistaResponse, Tag("completa")]
    | Annotated[EvaluacionCuentasAhorroVistaCompactaResponse, Tag("compacta")],
    Discriminator(_formato_de_respuesta),
]
