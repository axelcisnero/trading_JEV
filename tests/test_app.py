"""La pantalla, de punta a punta, con respuestas simuladas (streamlit.testing.v1.AppTest).

No toca internet, ni Jev, ni la bitácora real: todo está reemplazado. Sirve para saber si
un cambio rompió la pantalla sin tener que abrirla a mano ni esperar una señal de compra.
"""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from conftest import velas_sinteticas

APP = str(Path(__file__).resolve().parent.parent / "app.py")

ANSWERS = {
    "direccion": {"choice": "long", "confidence": 0.82,
                  "probabilities": {"long": 0.75, "short": 0.15, "no_operar": 0.10}},
    "fuerza_tendencia": {"score": 3.2},
    "noticia_negativa": {"noul": 0.10},
    "sentimiento_favorable": {"noul": 0.70},
    "sobreextendido": {"noul": 0.30},
}

DEBUG = {"desde_cache": False, "modelo_respuesta": "jev-1.14.0", "usage": {}, "request": {}}

REGLAS = {"symbols": [{"baseAsset": "BTC", "quoteAsset": "USDT", "filters": [
    {"filterType": "LOT_SIZE", "stepSize": "0.00001000", "minQty": "0.00001000"},
    {"filterType": "PRICE_FILTER", "tickSize": "0.01000000"},
    {"filterType": "NOTIONAL", "minNotional": "5.00000000"},
]}]}


def _klines_falsas():
    df = velas_sinteticas(n=300, inicio=50_000.0, paso=20.0)
    filas = []
    for ts, v in zip(df.index, df.itertuples()):
        ms = int(ts.value // 10 ** 6)
        filas.append([ms, str(v.open), str(v.high), str(v.low), str(v.close), str(v.volume),
                      ms + 1, "0", 1, "0", "0", "0"])
    return filas


@pytest.fixture
def app(monkeypatch, tmp_path):
    """La app con el mercado, Jev y la bitácora simulados. Devuelve (AppTest, llamadas a Jev)."""
    import streamlit as st

    monkeypatch.setattr("config.JOURNAL_DB", str(tmp_path / "bitacora.db"))
    monkeypatch.setattr("config.jev_key_available", lambda: True)
    monkeypatch.setattr("markets.binance._get",
                        lambda path, params: _klines_falsas() if path.endswith("klines") else REGLAS)

    llamadas = []

    def falso_ask(state, *a, **k):
        llamadas.append(state)
        return ANSWERS, DEBUG

    monkeypatch.setattr("jev.ask", falso_ask)
    st.cache_data.clear()
    return AppTest.from_file(APP, default_timeout=60).run(), llamadas


def texto(at) -> str:
    """Todo lo escrito en la pantalla, para buscar frases."""
    partes = [e.value for e in at.markdown] + [e.value for e in at.caption]
    partes += [e.value for e in at.title] + [e.value for e in at.error] + [e.value for e in at.info]
    return "\n".join(str(p) for p in partes)


# ---------------- Arranque ----------------

def test_la_app_arranca_sin_errores(app):
    at, _ = app
    assert not at.exception
    assert any("Jev Trader" in str(t.value) for t in at.title)
    assert not at.error, [e.value for e in at.error]


def test_la_barra_lateral_pide_solo_dinero_y_estilo(app):
    at, _ = app
    assert at.sidebar.number_input[0].label.startswith("¿Cuánto puedes poner")
    assert at.sidebar.radio[0].options == ["Prudente", "Normal", "Atrevido"]
    assert at.sidebar.radio[0].value == "Normal"


def test_se_ofrecen_las_cuatro_temporalidades_de_siempre(app):
    at, _ = app
    opciones = [o for s in at.selectbox for o in s.options if "Velas de" in o]
    assert opciones == ["Velas de 15 minutos — muy rápido",
                        "Velas de 1 hora — rápido",
                        "Velas de 4 horas — recomendado",
                        "Velas de 1 día — tranquilo"]


def test_el_boton_de_analizar_es_uno_solo(app):
    at, _ = app
    botones = [b.label for b in at.button]
    assert any("Analizar" in b for b in botones)
    assert not any("velas" in b.lower() for b in botones), "nada de cargar velas como paso aparte"


# ---------------- Flujo completo hasta COMPRAR ----------------

def test_analizar_muestra_la_senal_de_compra_con_sus_numeros(app):
    at, llamadas = app
    at.button[0].click().run()

    assert not at.exception
    assert len(llamadas) == 1
    state = llamadas[0]
    assert state["activo"] == "BTCUSDT"
    assert state["timeframe"] == "4h"
    assert "indicadores" in state

    pantalla = texto(at)
    assert "Señal de compra" in pantalla
    assert "Cómo poner la orden en Binance" in pantalla

    etiquetas = {m.label for m in at.metric}
    assert {"Compra a", "Stop loss", "Objetivo", "Cantidad"} <= etiquetas


def test_cambiar_el_dinero_recalcula_sin_volver_a_llamar_a_jev(app):
    at, llamadas = app
    at.button[0].click().run()
    cantidad_1 = next(m.value for m in at.metric if m.label == "Cantidad")

    at.sidebar.number_input[0].set_value(1000.0).run()

    assert not at.exception
    assert len(llamadas) == 1, "cambiar el dinero no debe volver a llamar a Jev"
    cantidad_2 = next(m.value for m in at.metric if m.label == "Cantidad")
    assert float(cantidad_2) > float(cantidad_1)


def test_la_decision_queda_en_la_bitacora(app):
    at, _ = app
    at.button[0].click().run()

    import journal
    filas = journal.listar()
    assert len(filas) == 1
    assert filas.iloc[0]["simbolo"] == "BTCUSDT"
    assert filas.iloc[0]["accion"] == "COMPRAR"
    assert filas.iloc[0]["entrada"] > 0


# ---------------- Sin clave de Jev ----------------

def test_sin_clave_de_jev_avisa_y_no_deja_analizar(monkeypatch, tmp_path):
    import streamlit as st
    monkeypatch.setattr("config.JOURNAL_DB", str(tmp_path / "bitacora.db"))
    monkeypatch.setattr("config.jev_key_available", lambda: False)
    st.cache_data.clear()

    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert any("clave de Jev" in str(e.value) for e in at.error)
    assert at.button[0].disabled
