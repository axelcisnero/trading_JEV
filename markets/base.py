"""Interfaz común de las fuentes de datos de mercado y temporalidades canónicas.

Todo lo que está arriba de esta capa (`decision.py`, `jev.py`, la bitácora, la UI) no sabe
de qué API vienen los datos: solo los adaptadores conocen cada API.

Un adaptador implementa:
    get_candles(symbol, timeframe, limit) -> DataFrame OHLCV
    get_rules(symbol)                     -> dict con las claves de REGLAS_CLAVES
    get_price(symbol)                     -> float
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

#: Columnas que devuelve get_candles (índice: tiempo de apertura de la vela).
COLUMNAS_OHLCV = ["open", "high", "low", "close", "volume"]

#: Claves que devuelve get_rules. Los números van como texto para usarlos con Decimal
#: sin perder precisión: así `decision.py` calcula montos exactos.
REGLAS_CLAVES = ("base", "quote", "step_size", "tick_size", "min_qty", "min_notional")


@dataclass(frozen=True)
class Temporalidad:
    """Una temporalidad de las que puede elegir Axel."""
    clave: str       # canónica, la que usa el resto del programa: "15m", "1h", ...
    etiqueta: str    # lo que se ve en pantalla
    minutos: int     # duración de una vela, para el evaluador automático


#: Las seis temporalidades del PRD (RF3), en orden de más rápida a más lenta.
TEMPORALIDADES: dict[str, Temporalidad] = {
    t.clave: t for t in (
        Temporalidad("15m", "Velas de 15 minutos: muy rápido", 15),
        Temporalidad("1h", "Velas de 1 hora: recomendado", 60),
        Temporalidad("4h", "Velas de 4 horas: tranquilo", 240),
        Temporalidad("1d", "Velas de 1 día: muy tranquilo", 1440),
        Temporalidad("1w", "Velas de 1 semana: a largo plazo", 10080),
        Temporalidad("1M", "Velas de 1 mes: panorama general", 43200),
    )
}


def etiquetas(claves: tuple[str, ...] | None = None) -> dict[str, str]:
    """{etiqueta para la pantalla: clave canónica}, lista para un selectbox."""
    claves = claves or tuple(TEMPORALIDADES)
    return {TEMPORALIDADES[c].etiqueta: c for c in claves}


def minutos(clave: str) -> int:
    return TEMPORALIDADES[clave].minutos


class Market(ABC):
    """Fuente de velas y reglas de un activo."""

    nombre: str = ""            # "Binance", "Alpaca"
    tipo_activo: str = ""       # "cripto" | "accion"
    sugerencias: tuple[str, ...] = ()
    #: Temporalidad canónica -> formato de esta API. Solo estas se pueden pedir.
    mapa_temporalidades: dict[str, str] = {}

    # -- temporalidades --

    def temporalidades(self) -> tuple[str, ...]:
        """Claves canónicas que esta fuente admite, en el orden del PRD."""
        return tuple(c for c in TEMPORALIDADES if c in self.mapa_temporalidades)

    def tf_api(self, timeframe: str) -> str:
        """Traduce la temporalidad canónica al formato de esta API."""
        try:
            return self.mapa_temporalidades[timeframe]
        except KeyError:
            raise ValueError(
                f"{self.nombre} no admite la temporalidad «{timeframe}». "
                f"Disponibles: {', '.join(self.temporalidades())}."
            ) from None

    # -- datos --

    @abstractmethod
    def get_candles(self, symbol: str, timeframe: str = "4h", limit: int = 300) -> pd.DataFrame:
        """Velas OHLCV, la más reciente al final."""

    @abstractmethod
    def get_rules(self, symbol: str) -> dict:
        """Reglas del activo (incrementos y mínimos). Ver REGLAS_CLAVES."""

    @abstractmethod
    def get_price(self, symbol: str) -> float:
        """Último precio."""

    def listar_activos(self, limite: int = 200) -> tuple[str, ...]:
        """Los activos más líquidos de esta fuente, del más negociado al menos.

        Para el embudo: sin esto solo se puede mirar una lista escrita a mano, y un filtro
        estricto sobre catorce candidatos da cero casi siempre.

        Devuelve una tupla vacía si la fuente no sabe listar. Vacío significa «no puedo
        darte un universo», no «no hay nada que mirar»: quien llame tiene que notar la
        diferencia y no quedarse callado.
        """
        return ()

    def estado_mercado(self) -> tuple[bool | None, str] | None:
        """(abierto, aviso) para mercados con horario. None si opera siempre (cripto).

        `abierto` tiene tres valores a propósito, no dos: `True`, `False` y `None` cuando no
        se pudo averiguar. "No lo sé" no es lo mismo que "está cerrada", y confundirlos hace
        que un fallo de red se convierta en un motivo falso en la pantalla de Axel.
        """
        return None


def validar_reglas(reglas: dict) -> dict:
    """Comprueba que un adaptador devolvió todas las claves que espera decision.py."""
    faltan = [k for k in REGLAS_CLAVES if k not in reglas]
    if faltan:
        raise ValueError(f"Reglas incompletas, faltan: {', '.join(faltan)}")
    return reglas
