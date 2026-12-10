"""Adaptador de Alpaca: acciones de EE. UU., con respuestas simuladas (RF3).

No se llama a la API real ni se leen claves: se reemplaza `markets.alpaca._get`. Lo que se
comprueba es lo que distingue una acción de una cripto y puede hacer daño si se hace mal:

- que la bolsa cierra, y que se dice cuándo;
- que los datos del plan gratis llegan con retraso, y que eso se avisa;
- que una acción que no admite fracciones se compra entera, porque `decision.py` calcula
  la cantidad con ese paso.
"""
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from markets import base
from markets.alpaca import AVISO_RETRASO, AlpacaMarket

AHORA = datetime.now(timezone.utc)


def barra(t: datetime, c: float) -> dict:
    return {"t": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "o": c - 1, "h": c + 2, "l": c - 2,
            "c": c, "v": 1000, "n": 10, "vw": c}


def respuestas(**rutas):
    """Un `_get` falso: devuelve lo que diga la primera ruta que encaje."""
    def _fake(base_url, path, params=None):
        for trozo, valor in rutas.items():
            if trozo.replace("_", "/") in path or trozo in path:
                return valor(params) if callable(valor) else valor
        raise AssertionError(f"ruta no simulada: {path}")
    return _fake


@pytest.fixture
def mercado(monkeypatch):
    m = AlpacaMarket()
    return m


# ---------------- Temporalidades ----------------

def test_admite_las_seis_del_prd(mercado):
    assert mercado.temporalidades() == ("15m", "1h", "4h", "1d", "1w", "1M")


@pytest.mark.parametrize("canonica,alpaca", [
    ("15m", "15Min"), ("1h", "1Hour"), ("4h", "4Hour"),
    ("1d", "1Day"), ("1w", "1Week"), ("1M", "1Month"),
])
def test_traduce_cada_temporalidad_al_formato_de_alpaca(mercado, canonica, alpaca):
    """Alpaca no las escribe como Binance: "1M" es un mes en los dos, pero "15m" es "15Min"."""
    assert mercado.tf_api(canonica) == alpaca


def test_una_temporalidad_que_no_existe_se_explica(mercado):
    with pytest.raises(ValueError) as e:
        mercado.tf_api("3m")
    assert "3m" in str(e.value) and "Alpaca" in str(e.value)


# ---------------- Velas ----------------

def test_las_velas_salen_en_orden_y_con_las_columnas_de_siempre(mercado, monkeypatch):
    """Se piden descendentes (lo más reciente primero) y se devuelven ascendentes."""
    bars = [barra(AHORA - timedelta(hours=4 * i), 100 + i) for i in range(5)]
    monkeypatch.setattr("markets.alpaca._get", respuestas(bars={"bars": bars}))

    df = mercado.get_candles("AAPL", "4h")
    assert list(df.columns) == base.COLUMNAS_OHLCV
    assert df.index.is_monotonic_increasing
    assert df["close"].iloc[-1] == 100        # la más reciente, al final
    assert isinstance(df.index, pd.DatetimeIndex) and df.index.tz is None


def test_se_pide_el_feed_gratuito_y_un_rango(mercado, monkeypatch):
    """Sin `start`, Alpaca devuelve solo el día de hoy: una vela y ninguna EMA."""
    visto = {}

    def _fake(base_url, path, params=None):
        visto.update(params or {})
        return {"bars": [barra(AHORA, 100)]}

    monkeypatch.setattr("markets.alpaca._get", _fake)
    mercado.get_candles("AAPL", "1d")
    assert visto["feed"] == "iex"
    assert visto["sort"] == "desc"
    assert "start" in visto and visto["start"].endswith("Z")


def test_un_simbolo_sin_velas_se_dice_con_claridad(mercado, monkeypatch):
    monkeypatch.setattr("markets.alpaca._get", respuestas(bars={"bars": []}))
    with pytest.raises(RuntimeError) as e:
        mercado.get_candles("NOEXISTE", "1d")
    assert "NOEXISTE" in str(e.value)


def test_se_pide_mas_historia_para_las_velas_intradia(mercado, monkeypatch):
    """La bolsa abre 6,5 h al día: juntar 300 velas de 15 m lleva más días que 300 x 15 min."""
    from markets.alpaca import _desde

    desde_15m = datetime.strptime(_desde("15m", 300), "%Y-%m-%dT%H:%M:%SZ")
    sin_holgura = AHORA.replace(tzinfo=None) - timedelta(minutes=15 * 300)
    assert desde_15m < sin_holgura


def test_no_se_piden_fechas_anteriores_a_los_datos_de_alpaca():
    from markets.alpaca import _desde

    assert _desde("1M", 300).startswith("2016")


# ---------------- Reglas del activo ----------------

ACCION_FRACCIONABLE = {"symbol": "AAPL", "tradable": True, "fractionable": True,
                       "min_order_size": "0.001", "price_increment": "0.01"}
ACCION_ENTERA = {"symbol": "BRK.A", "tradable": True, "fractionable": False,
                 "price_increment": "0.01"}


def test_una_accion_fraccionable_se_compra_a_milesimas(mercado, monkeypatch):
    monkeypatch.setattr("markets.alpaca._get", respuestas(assets=ACCION_FRACCIONABLE))
    r = mercado.get_rules("AAPL")
    assert r["step_size"] == "0.001"
    assert r["quote"] == "USD"
    assert r["tick_size"] == "0.01"


def test_una_accion_no_fraccionable_se_compra_entera(mercado, monkeypatch):
    """Importa de verdad: con el paso mal, se le diría a Axel que compre 0,4 acciones."""
    monkeypatch.setattr("markets.alpaca._get", respuestas(assets=ACCION_ENTERA))
    r = mercado.get_rules("BRK.A")
    assert r["step_size"] == "1"
    assert r["min_qty"] == "1"


def test_las_reglas_traen_todo_lo_que_pide_decision_py(mercado, monkeypatch):
    monkeypatch.setattr("markets.alpaca._get", respuestas(assets=ACCION_FRACCIONABLE))
    r = mercado.get_rules("AAPL")
    assert all(k in r for k in base.REGLAS_CLAVES)


def test_un_activo_que_no_se_puede_operar_se_avisa(mercado, monkeypatch):
    monkeypatch.setattr("markets.alpaca._get",
                        respuestas(assets={"symbol": "XYZ", "tradable": False}))
    with pytest.raises(RuntimeError) as e:
        mercado.get_rules("XYZ")
    assert "XYZ" in str(e.value)


# ---------------- Horario y retraso ----------------

def test_con_la_bolsa_abierta_se_avisa_del_retraso_igual(mercado, monkeypatch):
    cierre = (AHORA + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S-05:00")
    monkeypatch.setattr("markets.alpaca._get",
                        respuestas(clock={"is_open": True, "next_close": cierre}))
    abierto, aviso = mercado.estado_mercado()
    assert abierto is True
    assert AVISO_RETRASO in aviso


def test_con_la_bolsa_cerrada_se_dice_y_se_dice_cuando_abre(mercado, monkeypatch):
    apertura = (AHORA + timedelta(days=1)).strftime("%Y-%m-%dT09:30:00-05:00")
    monkeypatch.setattr("markets.alpaca._get",
                        respuestas(clock={"is_open": False, "next_open": apertura}))
    abierto, aviso = mercado.estado_mercado()
    assert abierto is False
    assert "cerrada" in aviso.lower()
    assert "09:30" in aviso


def test_el_dia_de_apertura_se_dice_en_hora_de_nueva_york(mercado, monkeypatch):
    """A las 20:00 de Nueva York ya es el día siguiente en UTC.

    Comparando contra UTC, un aviso de apertura "mañana" se anunciaba como "hoy" cada tarde.
    """
    from markets.alpaca import _fecha_y_hora

    # Una apertura el mismo día de Nueva York en que estamos, vista desde una hora en que en
    # UTC ya cambió la fecha.
    ahora_ny = datetime.now(timezone(timedelta(hours=-5)))
    misma_fecha = ahora_ny.strftime("%Y-%m-%dT09:30:00-05:00")
    assert "hoy" in _fecha_y_hora(misma_fecha)

    otro_dia = (ahora_ny + timedelta(days=2)).strftime("%Y-%m-%dT09:30:00-05:00")
    assert "hoy" not in _fecha_y_hora(otro_dia)


def test_si_no_se_puede_preguntar_el_horario_se_dice_que_no_se_sabe(mercado, monkeypatch):
    """Ni abierta ni cerrada: None.

    Antes esto devolvía False, que parecía la opción prudente. No lo es: "cerrada" es una
    afirmación, y con ella el Gestor de riesgo detiene la compra diciéndole a Axel un motivo
    que no es verdad. Un fallo de red se dice como lo que es.
    """
    def _falla(*a, **k):
        raise RuntimeError("Alpaca respondió 500")

    monkeypatch.setattr("markets.alpaca._get", _falla)
    abierto, aviso = mercado.estado_mercado()
    assert abierto is None
    assert "no pude comprobar" in aviso.lower()


def test_cripto_no_tiene_horario():
    """El aviso de bolsa cerrada no debe salir nunca con Bitcoin."""
    from markets.binance import BinanceMarket
    assert BinanceMarket().estado_mercado() is None


# ---------------- Las claves ----------------

def test_sin_claves_se_explica_que_hacer_y_no_se_filtra_nada(monkeypatch):
    """Se simula lo que de verdad pasa: la variable no existe en la máquina."""
    monkeypatch.setattr("config._leer_variable", lambda n: None)
    from markets.alpaca import _claves
    with pytest.raises(RuntimeError) as e:
        _claves()
    texto = str(e.value)
    assert "ALPACA_API_KEY" in texto and "Ayuda" in texto


def test_las_claves_van_en_las_cabeceras_que_pide_alpaca(monkeypatch):
    monkeypatch.setattr("config._leer_variable",
                        lambda n: "k-falsa" if n.endswith("KEY") else "s-falsa")
    from markets.alpaca import _claves
    assert _claves() == {"APCA-API-KEY-ID": "k-falsa", "APCA-API-SECRET-KEY": "s-falsa"}


# ---------------- El símbolo lo escribe Axel y va dentro de la URL ----------------

@pytest.mark.parametrize("bueno", ["AAPL", "aapl", " nvda ", "SPY", "BRK.B", "RDS-A", "F",
                                   "FAKEPACA"])
def test_los_simbolos_normales_pasan(bueno):
    from markets.alpaca import _simbolo
    assert _simbolo(bueno) == bueno.upper().strip()


@pytest.mark.parametrize("malo", [
    "../../v2/account",          # salirse de la ruta prevista
    "AAPL/../../v2/account",
    "AAPL?feed=sip",             # colar un parámetro
    "AAPL bars",
    "",
    "DEMASIADOLARGOPARASERUNSIMBOLO",
])
def test_un_simbolo_raro_no_llega_a_construir_la_url(malo):
    """Va dentro de la ruta de una petición firmada con las claves: se comprueba antes."""
    from markets.alpaca import _simbolo
    with pytest.raises(RuntimeError) as e:
        _simbolo(malo)
    assert "símbolo" in str(e.value)
    assert "Alpaca" in str(e.value), "sin esto, en pantalla sale como «Algo falló:»"


def test_el_simbolo_se_valida_antes_de_pedir_nada(mercado, monkeypatch):
    def no_deberia_llamarse(*a, **k):
        raise AssertionError("se llamó a Alpaca con un símbolo que no se había comprobado")

    monkeypatch.setattr("markets.alpaca._get", no_deberia_llamarse)
    with pytest.raises(RuntimeError):
        mercado.get_candles("../../v2/account", "1d")
