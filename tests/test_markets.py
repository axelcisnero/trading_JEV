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


# ---------------------------------------------------------------- listar_activos (embudo)

def _ticker(simbolo, volumen, precio="100", cambio="3.0"):
    return {"symbol": simbolo, "quoteVolume": str(volumen),
            "lastPrice": str(precio), "priceChangePercent": str(cambio)}


def test_listar_activos_esta_definido_en_cada_adaptador():
    """Regresión de un fallo real: el método se pegó al final de `alpaca.py`, que no termina
    en la clase, y quedó como función anidada dentro de otra función. Python lo aceptó sin
    una queja, el adaptador heredó el de la interfaz, que devuelve vacío, y el embudo se
    quedó sin acciones en silencio."""
    from markets.alpaca import AlpacaMarket
    from markets.binance import BinanceMarket
    assert BinanceMarket.listar_activos.__qualname__ == "BinanceMarket.listar_activos"
    assert AlpacaMarket.listar_activos.__qualname__ == "AlpacaMarket.listar_activos"


def test_las_estables_no_ocupan_presupuesto(monkeypatch):
    """USDCUSDT es el par de más volumen de Binance y no se mueve: sería el primer
    candidato del sistema y sería basura."""
    datos = [_ticker("USDCUSDT", 9e9, "1.0", "0.01"), _ticker("RLUSDUSDT", 8e9, "1.0", "0.02"),
             _ticker("BTCUSDT", 1e9)]
    monkeypatch.setattr("markets.binance._get", lambda path, params: datos)
    assert markets.BinanceMarket().listar_activos(10) == ("BTCUSDT",)


def test_una_estable_nueva_cae_igual_por_como_se_comporta(monkeypatch):
    """La lista a mano siempre va por detrás, así que hay una red: pegada a un dólar y sin
    moverse en 24 horas."""
    datos = [_ticker("NUEVAUSDT", 9e9, "1.0003", "0.01"), _ticker("BTCUSDT", 1e9)]
    monkeypatch.setattr("markets.binance._get", lambda path, params: datos)
    assert markets.BinanceMarket().listar_activos(10) == ("BTCUSDT",)


def test_los_apalancados_caen_pero_jupiter_no(monkeypatch):
    """Mirar solo el sufijo borraría JUP y SYRUP, que son monedas normales. El peor tipo de
    fallo, porque nadie lo ve."""
    datos = [_ticker("ETHDOWNUSDT", 9e9), _ticker("ADAUPUSDT", 8e9), _ticker("JUPUSDT", 7e9),
             _ticker("SYRUPUSDT", 6e9), _ticker("ETHUSDT", 5e9), _ticker("ADAUSDT", 4e9)]
    monkeypatch.setattr("markets.binance._get", lambda path, params: datos)
    out = markets.BinanceMarket().listar_activos(10)
    assert "ETHDOWNUSDT" not in out and "ADAUPUSDT" not in out
    assert "JUPUSDT" in out and "SYRUPUSDT" in out


def test_el_universo_sale_ordenado_y_es_repetible(monkeypatch):
    datos = [_ticker("CCC", 5e8), _ticker("AAAUSDT", 1e9), _ticker("BBBUSDT", 1e9)]
    monkeypatch.setattr("markets.binance._get", lambda path, params: datos)
    assert markets.BinanceMarket().listar_activos(2) == ("AAAUSDT", "BBBUSDT")


def test_alpaca_ordena_por_dinero_no_por_numero_de_acciones(monkeypatch):
    """Medido el 28-12-2026: FBLG movió 4,3 millones de acciones a 0,03 dólares y salía por
    delante de NVDA, que movió 338 millones de dólares."""
    from markets import alpaca

    def falso(base, path, params=None):
        if "most-actives" in path:
            return {"most_actives": [{"symbol": "FBLG"}, {"symbol": "NVDA"}]}
        return {"FBLG": {"dailyBar": {"c": 0.032, "v": 4285655}},
                "NVDA": {"dailyBar": {"c": 141.85, "v": 2380960}}}

    monkeypatch.setattr("markets.alpaca._get", falso)
    assert alpaca.AlpacaMarket().listar_activos(5) == ("NVDA", "FBLG")


def test_un_trozo_que_falla_no_tumba_el_universo(monkeypatch):
    from markets import alpaca

    def falso(base, path, params=None):
        if "most-actives" in path:
            return {"most_actives": [{"symbol": "AAPL"}]}
        raise RuntimeError("Alpaca respondió 500")

    monkeypatch.setattr("markets.alpaca._get", falso)
    assert alpaca.AlpacaMarket().listar_activos(5) == ()


def test_una_fuente_que_no_sabe_listar_devuelve_vacio():
    """Vacío quiere decir «no puedo darte un universo», no «no hay nada que mirar»."""
    from markets.base import Market
    assert Market.listar_activos(object(), 50) == ()
