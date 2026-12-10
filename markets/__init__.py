"""Fuentes de datos de mercado.

Se pide una fuente por su nombre, no se importa el adaptador directamente:

    from markets import fuente
    m = fuente("binance")
    df = m.get_candles("BTCUSDT", "4h")
"""
from functools import lru_cache

from markets.base import (COLUMNAS_OHLCV, REGLAS_CLAVES, TEMPORALIDADES, Market, Temporalidad,
                          etiquetas, minutos, validar_reglas)
from markets.alpaca import AlpacaMarket
from markets.binance import BinanceMarket

#: nombre corto -> clase del adaptador.
FUENTES: dict[str, type[Market]] = {"binance": BinanceMarket, "alpaca": AlpacaMarket}


@lru_cache(maxsize=None)
def _crear(nombre: str) -> Market:
    try:
        return FUENTES[nombre]()
    except KeyError:
        raise ValueError(f"Fuente de mercado desconocida: «{nombre}». "
                         f"Disponibles: {', '.join(FUENTES)}.") from None


def fuente(nombre: str = "binance") -> Market:
    """Devuelve el adaptador (siempre el mismo objeto, para no recrearlo en cada rerun)."""
    return _crear(nombre.strip().lower())


__all__ = ["COLUMNAS_OHLCV", "REGLAS_CLAVES", "TEMPORALIDADES", "FUENTES", "Market",
           "Temporalidad", "BinanceMarket", "AlpacaMarket", "fuente", "etiquetas", "minutos", "validar_reglas"]
