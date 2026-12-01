"""Indicadores técnicos y resumen numérico del mercado.

Se calculan aquí, en código, porque los modelos se equivocan con números.
No dependen de la fuente de los datos: reciben un DataFrame OHLCV con índice de tiempo,
venga de Binance, de Alpaca o de un archivo de prueba.
"""
import numpy as np
import pandas as pd


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    gain = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(100)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    prev = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"],
                    (df["high"] - prev).abs(),
                    (df["low"] - prev).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def macd(close: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Devuelve (línea MACD, señal)."""
    linea = ema(close, 12) - ema(close, 26)
    return linea, ema(linea, 9)


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["ema20"], df["ema50"], df["ema200"] = ema(df.close, 20), ema(df.close, 50), ema(df.close, 200)
    df["rsi14"] = rsi(df.close)
    df["atr14"] = atr(df)
    df["macd"], df["macd_signal"] = macd(df.close)
    return df


def summarize(df: pd.DataFrame) -> dict:
    """Resumen numérico que se envía a Jev como parte del state."""
    d = add_indicators(df)
    last = d.iloc[-1]
    look = d.tail(50)
    r = lambda x, k=4: float(round(x, k))
    return {
        "precio": r(last.close, 8),
        "ema20": r(last.ema20, 8), "ema50": r(last.ema50, 8), "ema200": r(last.ema200, 8),
        "ema20_sobre_ema50": bool(last.ema20 > last.ema50),
        "precio_sobre_ema200": bool(last.close > last.ema200),
        "rsi14": r(last.rsi14, 1),
        "atr14": r(last.atr14, 8),
        "atr_pct": r(last.atr14 / last.close * 100, 2),
        "macd_sobre_senal": bool(last.macd > last.macd_signal),
        "distancia_ema50_en_atr": r((last.close - last.ema50) / last.atr14, 2),
        "variacion_ultimas_24_velas_pct": r((last.close / d.close.iloc[-25] - 1) * 100, 2),
        "volumen_vs_media20": r(last.volume / d.volume.tail(20).mean(), 2),
        "maximo_50_velas": r(look.high.max(), 8),
        "minimo_50_velas": r(look.low.min(), 8),
        "ultimas_velas": [
            {"o": r(x.open, 8), "h": r(x.high, 8), "l": r(x.low, 8), "c": r(x.close, 8)}
            for x in d.tail(12).itertuples()
        ],
    }
