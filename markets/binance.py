"""Binance spot: velas y reglas del par desde los endpoints públicos (sin API key).

Solo lectura. Las órdenes las coloca `brokers/binance_broker.py`, que sí usa claves.
"""
from decimal import Decimal

import pandas as pd
import requests

from markets.base import Market, validar_reglas

# Si api.binance.com falla, se usa el espejo público de datos de mercado.
BASES = ["https://api.binance.com", "https://data-api.binance.vision"]

_COLS_KLINES = ["open_time", "open", "high", "low", "close", "volume", "close_time",
                "qv", "trades", "tbb", "tbq", "ignore"]


def _num(texto: str) -> str:
    """Quita los ceros de sobra ("0.00100000" -> "0.001") sin dejar notación exponencial.

    Decimal.normalize() devolvería "1E+1" o "1E-8", y esos números se le muestran a Axel.
    """
    return format(Decimal(texto).normalize(), "f")


def _get(path: str, params: dict) -> dict | list:
    last_err = None
    for base in BASES:
        try:
            r = requests.get(base + path, params=params, timeout=15)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # probar el siguiente host
            last_err = e
    raise RuntimeError(f"No se pudo consultar Binance: {last_err}")


class BinanceMarket(Market):
    nombre = "Binance"
    tipo_activo = "cripto"
    sugerencias = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT")
    # Binance usa estos mismos códigos, así que el mapeo es directo.
    mapa_temporalidades = {"15m": "15m", "1h": "1h", "4h": "4h", "1d": "1d", "1w": "1w", "1M": "1M"}

    def get_candles(self, symbol: str, timeframe: str = "4h", limit: int = 300) -> pd.DataFrame:
        raw = _get("/api/v3/klines", {"symbol": symbol.upper(),
                                      "interval": self.tf_api(timeframe),
                                      "limit": limit})
        df = pd.DataFrame(raw, columns=_COLS_KLINES)
        for c in ["open", "high", "low", "close", "volume"]:
            df[c] = df[c].astype(float)
        df["time"] = pd.to_datetime(df["open_time"], unit="ms")
        return df[["time", "open", "high", "low", "close", "volume"]].set_index("time")

    def get_price(self, symbol: str) -> float:
        return float(_get("/api/v3/ticker/price", {"symbol": symbol.upper()})["price"])

    def get_rules(self, symbol: str) -> dict:
        """Reglas del par: cantidad mínima, incremento de cantidad y de precio, notional mínimo."""
        info = _get("/api/v3/exchangeInfo", {"symbol": symbol.upper()})
        s = info["symbols"][0]
        out = {"base": s["baseAsset"], "quote": s["quoteAsset"],
               "step_size": "0.00000001", "tick_size": "0.00000001",
               "min_qty": "0", "min_notional": "0"}
        for f in s["filters"]:
            if f["filterType"] == "LOT_SIZE":
                out["step_size"], out["min_qty"] = f["stepSize"], f["minQty"]
            elif f["filterType"] == "PRICE_FILTER":
                out["tick_size"] = f["tickSize"]
            elif f["filterType"] in ("NOTIONAL", "MIN_NOTIONAL"):
                out["min_notional"] = f.get("minNotional", "0")
        for k in ("step_size", "tick_size", "min_qty", "min_notional"):
            out[k] = _num(out[k])
        return validar_reglas(out)
