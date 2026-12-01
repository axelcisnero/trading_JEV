"""Adaptadores de mercado: temporalidades y lectura de Binance con respuestas simuladas.

No se llama a la API real: se reemplaza markets.binance._get por una función de prueba.
Así los tests pasan sin internet y siempre dan lo mismo.
"""
import pandas as pd
import pytest

import markets
from markets import base
from markets.binance import BinanceMarket


# ---------------- Temporalidades ----------------

def test_las_seis_temporalidades_del_prd():
    assert list(base.TEMPORALIDADES) == ["15m", "1h", "4h", "1d", "1w", "1M"]


def test_etiquetas_para_el_selector():
    todas = base.etiquetas()
    assert len(todas) == 6
    assert all(isinstance(e, str) and e for e in todas)
    # La UI puede pedir solo algunas, en el orden que las pide.
    cuatro = base.etiquetas(("15m", "1h", "4h", "1d"))
    assert list(cuatro.values()) == ["15m", "1h", "4h", "1d"]


def test_minutos_de_cada_vela():
    assert base.minutos("15m") == 15
    assert base.minutos("1h") == 60
    assert base.minutos("1d") == 1440


def test_binance_admite_las_seis_y_traduce_directo():
    m = BinanceMarket()
    assert m.temporalidades() == ("15m", "1h", "4h", "1d", "1w", "1M")
    for clave in m.temporalidades():
        assert m.tf_api(clave) == clave


def test_temporalidad_desconocida_avisa_con_claridad():
    with pytest.raises(ValueError) as e:
        BinanceMarket().tf_api("3m")
    assert "3m" in str(e.value) and "4h" in str(e.value)


# ---------------- Registro de fuentes ----------------

def test_fuente_devuelve_siempre_el_mismo_adaptador():
    a, b = markets.fuente("binance"), markets.fuente("BINANCE")
    assert isinstance(a, BinanceMarket)
    assert a is b


def test_fuente_desconocida_falla():
    with pytest.raises(ValueError):
        markets.fuente("mercadito")


# ---------------- Velas ----------------

KLINE = [1735689600000, "100.0", "110.0", "95.0", "105.0", "1234.5",
         1735703999999, "0", 10, "0", "0", "0"]


@pytest.fixture
def espia(monkeypatch):
    """Reemplaza la llamada HTTP y guarda con qué parámetros se pidió."""
    llamadas = []

    def falso_get(path, params):
        llamadas.append((path, params))
        if path.endswith("klines"):
            segunda = [1735703700000, "105.0", "120.0", "104.0", "118.0", *KLINE[5:]]
            return [KLINE, segunda]
        if path.endswith("ticker/price"):
            return {"symbol": params["symbol"], "price": "118.25"}
        if path.endswith("exchangeInfo"):
            return {"symbols": [{
                "baseAsset": "BTC", "quoteAsset": "USDT",
                "filters": [
                    {"filterType": "LOT_SIZE", "stepSize": "0.00001000", "minQty": "0.00001000"},
                    {"filterType": "PRICE_FILTER", "tickSize": "0.01000000"},
                    {"filterType": "NOTIONAL", "minNotional": "5.00000000"},
                ],
            }]}
        raise AssertionError(f"ruta inesperada: {path}")

    monkeypatch.setattr("markets.binance._get", falso_get)
    return llamadas


def test_get_candles_devuelve_ohlcv_ordenado(espia):
    df = BinanceMarket().get_candles("btcusdt", "1h", limit=2)

    assert list(df.columns) == base.COLUMNAS_OHLCV
    assert isinstance(df.index, pd.DatetimeIndex)
    assert df.index.name == "time"
    assert len(df) == 2
    assert all(df[c].dtype == "float64" for c in df.columns)
    assert df.iloc[0]["high"] == 110.0
    assert df.iloc[-1]["close"] == 118.0


def test_get_candles_manda_el_simbolo_en_mayusculas_y_la_temporalidad_traducida(espia):
    BinanceMarket().get_candles("btcusdt", "4h", limit=7)
    path, params = espia[0]
    assert path == "/api/v3/klines"
    assert params == {"symbol": "BTCUSDT", "interval": "4h", "limit": 7}


def test_get_candles_rechaza_una_temporalidad_que_no_existe(espia):
    with pytest.raises(ValueError):
        BinanceMarket().get_candles("BTCUSDT", "7m")
    assert espia == [], "no debe llamar a la API si la temporalidad es inválida"


def test_get_price(espia):
    assert BinanceMarket().get_price("btcusdt") == 118.25


# ---------------- Reglas del par ----------------

def test_get_rules_normaliza_los_numeros(espia):
    reglas = BinanceMarket().get_rules("btcusdt")
    assert reglas == {"base": "BTC", "quote": "USDT", "step_size": "0.00001",
                      "tick_size": "0.01", "min_qty": "0.00001", "min_notional": "5"}
    assert set(base.REGLAS_CLAVES) <= set(reglas)


def test_get_rules_acepta_el_filtro_viejo_min_notional(monkeypatch):
    monkeypatch.setattr("markets.binance._get", lambda path, params: {"symbols": [{
        "baseAsset": "ETH", "quoteAsset": "USDT",
        "filters": [{"filterType": "MIN_NOTIONAL", "minNotional": "10.00000000"}],
    }]})
    reglas = BinanceMarket().get_rules("ETHUSDT")
    assert reglas["min_notional"] == "10"
    # Sin LOT_SIZE ni PRICE_FILTER quedan los valores por defecto, no se cae.
    assert reglas["step_size"] == "0.00000001"


def test_reglas_incompletas_se_detectan():
    with pytest.raises(ValueError) as e:
        base.validar_reglas({"base": "BTC", "quote": "USDT"})
    assert "step_size" in str(e.value)


# ---------------- Respaldo entre hosts ----------------

def test_si_el_primer_host_falla_usa_el_espejo(monkeypatch):
    intentos = []

    class RespuestaOK:
        def raise_for_status(self):
            pass

        def json(self):
            return {"price": "1.0"}

    def falso_requests_get(url, params=None, timeout=None):
        intentos.append(url)
        if url.startswith("https://api.binance.com"):
            raise OSError("sin red")
        return RespuestaOK()

    monkeypatch.setattr("markets.binance.requests.get", falso_requests_get)
    from markets import binance
    assert binance._get("/api/v3/ticker/price", {"symbol": "BTCUSDT"}) == {"price": "1.0"}
    assert len(intentos) == 2


def test_si_fallan_todos_los_hosts_el_error_es_entendible(monkeypatch):
    monkeypatch.setattr("markets.binance.requests.get",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("sin red")))
    from markets import binance
    with pytest.raises(RuntimeError) as e:
        binance._get("/api/v3/klines", {})
    assert "No se pudo consultar Binance" in str(e.value)
