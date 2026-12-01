from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
import gzip
from io import BytesIO
import logging
from typing import Any
import zlib

from pydantic import TypeAdapter, ValidationError
from pydantic_core import PydanticSerializationError
from redis import Redis
from redis.exceptions import RedisError
from typing_extensions import TypedDict


logger = logging.getLogger(__name__)

_TTL_SEGUNDOS = 6 * 60 * 60
_LIMITE_JSON = 4 * 1024 * 1024
_LIMITE_COMPRIMIDO = 512 * 1024


class _FilaDiaria(TypedDict):
    fecha: date
    id_agencia: int
    agencia: str
    codigo_usuario: str
    nombre_asesor: str
    codigo_producto: str
    producto_ahorro: str
    id_transaccion: int
    tipo_transaccion: str
    depositos: Decimal
    retiros: Decimal


_FILAS_DIARIAS = TypeAdapter(list[_FilaDiaria])


class RedisDepositosYRetirosDiariosCache:
    def __init__(self, client: Redis) -> None:
        self.client = client

    @staticmethod
    def _clave(dia: date, id_agencia: int, corte: date, cierre: datetime) -> str:
        return f"ahorro-vista:diario:v2:{id_agencia}:{dia:%Y%m%d}:{corte:%Y%m%d}:{cierre.isoformat()}"

    def obtener(
        self, dias: Sequence[date], id_agencia: int, corte: date, cierre: datetime,
    ) -> dict[date, Sequence[Mapping[str, Any]]] | None:
        try:
            entradas = self.client.mget([self._clave(dia, id_agencia, corte, cierre) for dia in dias])
        except RedisError:
            logger.warning("No se pudo leer la caché diaria de Ahorro Vista", exc_info=True)
            return None

        resultado: dict[date, Sequence[Mapping[str, Any]]] = {}
        for dia, entrada in zip(dias, entradas, strict=True):
            if not isinstance(entrada, bytes) or len(entrada) > _LIMITE_COMPRIMIDO:
                continue
            try:
                with gzip.GzipFile(fileobj=BytesIO(entrada)) as archivo:
                    datos = archivo.read(_LIMITE_JSON + 1)
                if len(datos) > _LIMITE_JSON:
                    continue
                filas = _FILAS_DIARIAS.validate_json(datos)
            except (EOFError, OSError, zlib.error, ValidationError):
                logger.warning("Entrada inválida en la caché diaria de Ahorro Vista. Fecha: %s", dia)
                continue
            if all(
                fila["fecha"] == dia and (not id_agencia or fila["id_agencia"] == id_agencia)
                for fila in filas
            ):
                resultado[dia] = filas
        return resultado

    def guardar(
        self, filas_por_dia: Mapping[date, Sequence[Mapping[str, Any]]],
        id_agencia: int, corte: date, cierre: datetime,
    ) -> None:
        try:
            with self.client.pipeline(transaction=False) as pipeline:
                for dia, filas in filas_por_dia.items():
                    try:
                        datos = _FILAS_DIARIAS.dump_json([dict(fila) for fila in filas])
                    except PydanticSerializationError:
                        logger.warning("No se pudo serializar la caché diaria de Ahorro Vista. Fecha: %s", dia)
                        continue
                    if len(datos) > _LIMITE_JSON:
                        continue
                    comprimido = gzip.compress(datos, compresslevel=6, mtime=0)
                    if len(comprimido) <= _LIMITE_COMPRIMIDO:
                        pipeline.set(self._clave(dia, id_agencia, corte, cierre), comprimido, ex=_TTL_SEGUNDOS)
                pipeline.execute()
        except RedisError:
            logger.warning("No se pudo guardar la caché diaria de Ahorro Vista", exc_info=True)
