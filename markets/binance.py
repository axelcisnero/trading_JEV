"""Binance spot: velas y reglas del par desde los endpoints públicos (sin API key).

Solo lectura. Las órdenes las coloca `brokers/binance_broker.py`, que sí usa claves.
"""
from decimal import Decimal

import pandas as pd
import requests

from markets.base import Market, recortar_hasta, validar_reglas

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


#: Monedas estables. Un par de estable contra estable no se mueve: ocupar con él un hueco del
#: presupuesto de Jev es tirarlo. Y hace falta decirlo, porque USDCUSDT es el par de MÁS volumen
#: de Binance: ordenar por volumen sin filtrar pone la basura en el primer puesto.
ESTABLES = frozenset({"USDC", "FDUSD", "TUSD", "BUSD", "DAI", "USDP", "USD1",
                      "EURI", "AEUR", "XUSD", "USDS", "RLUSD", "PYUSD", "USDE"})

#: Sufijos de los tokens apalancados de Binance (ETHDOWN, ADAUP...).
SUFIJOS_APALANCADOS = ("UP", "DOWN", "BULL", "BEAR")


def _parece_estable(precio: float, cambio_pct: float) -> bool:
    """Red de seguridad para las estables que no estén en la lista.

    La lista de arriba hay que mantenerla a mano y siempre va por detrás: RLUSD, la estable de
    Ripple, se coló en el puesto 6 por volumen la primera vez que se probó esto. Una estable se
    delata sola por cómo se comporta, así que se exigen las dos cosas a la vez: cotizar pegada
    a un dólar y no haberse movido en 24 horas. Una moneda de verdad que cumpla ambas el mismo
    día pierde un hueco del presupuesto ese día, y nada más.
    """
    return 0.95 <= precio <= 1.05 and abs(cambio_pct) < 0.5


def _es_apalancado(base: str, bases: frozenset[str]) -> bool:
    """ETHDOWN sí; JUP y SYRUP no.

    Mirar solo el sufijo marca JUP (Jupiter) y SYRUP como apalancados y los borra en silencio,
    que es el peor tipo de fallo porque nadie lo ve. Un token apalancado se llama como su
    subyacente más el sufijo, así que se exige además que el subyacente exista: ETHDOWN quita
    DOWN y deja ETH, que cotiza; SYRUP quita UP y deja SYR, que no.
    """
    for suf in SUFIJOS_APALANCADOS:
        if base.endswith(suf) and base[: -len(suf)] in bases:
            return True
    return False


class BinanceMarket(Market):
    nombre = "Binance"
    tipo_activo = "cripto"
    sugerencias = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT")
    # Binance usa estos mismos códigos, así que el mapeo es directo.
    mapa_temporalidades = {"15m": "15m", "1h": "1h", "4h": "4h", "1d": "1d", "1w": "1w", "1M": "1M"}

    def get_candles(self, symbol: str, timeframe: str = "4h", limit: int = 300,
                    hasta=None) -> pd.DataFrame:
        params = {"symbol": symbol.upper(), "interval": self.tf_api(timeframe), "limit": limit}
        if hasta is not None:
            # Se le pide a Binance que no mande nada posterior, y AUN ASÍ se recorta abajo:
            # `endTime` incluye la vela que contiene ese instante, que es justo la que está a
            # medio formar. Fiarse solo del parámetro dejaría entrar el futuro por la puerta
            # de atrás, sin que nada se queje.
            corte = pd.Timestamp(hasta)
            corte = corte.tz_convert("UTC").tz_localize(None) if corte.tzinfo else corte
            params["endTime"] = int(corte.timestamp() * 1000)
        raw = _get("/api/v3/klines", params)
        df = pd.DataFrame(raw, columns=_COLS_KLINES)
        for c in ["open", "high", "low", "close", "volume"]:
            df[c] = df[c].astype(float)
        df["time"] = pd.to_datetime(df["open_time"], unit="ms")
        df = df[["time", "open", "high", "low", "close", "volume"]].set_index("time")
        return recortar_hasta(df, hasta, timeframe)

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

    def listar_activos(self, limite: int = 200) -> tuple[str, ...]:
        """Los pares USDT más negociados de las últimas 24 horas, del mayor al menor.

        Una sola llamada para todo el mercado. Ojo: `api.binance.com` responde 451 a este
        endpoint desde algunos países, y por eso `_get` prueba también el espejo público.
        """
        datos = _get("/api/v3/ticker/24hr", {})
        if not isinstance(datos, list):
            raise RuntimeError("Binance no devolvió la lista de precios de 24 horas.")
        pares = [d for d in datos if d.get("symbol", "").endswith("USDT")]
        bases = frozenset(d["symbol"][:-4] for d in pares)
        buenos = []
        for d in pares:
            base = d["symbol"][:-4]
            if base in ESTABLES or _es_apalancado(base, bases):
                continue
            try:
                volumen = float(d["quoteVolume"])
                if _parece_estable(float(d["lastPrice"]), float(d["priceChangePercent"])):
                    continue
            except (KeyError, TypeError, ValueError):
                continue
            buenos.append((volumen, d["symbol"]))
        # Desempate por símbolo: dos tandas iguales tienen que dar el mismo universo, porque
        # esto acaba alimentando un backtest y uno que no se puede repetir no vale nada.
        buenos.sort(key=lambda x: (-x[0], x[1]))
        return tuple(sim for _, sim in buenos[:limite])
