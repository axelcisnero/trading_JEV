"""Indicadores y resumen que se le manda a Jev.

Aquí no se mide "que el RSI acierte", sino que los números sean sanos y que el resumen
tenga siempre la misma forma: Jev y decision.py dependen de esas claves.
"""
import json

import pandas as pd
import pytest

import indicators as ind
from conftest import velas_sinteticas


def test_ema_sigue_al_precio(velas):
    e = ind.ema(velas.close, 20)
    assert len(e) == len(velas)
    assert not e.isna().any()
    # En una serie que sube, la EMA va por detrás del precio.
    assert e.iloc[-1] < velas.close.iloc[-1]


def test_rsi_entre_0_y_100(velas):
    r = ind.rsi(velas.close)
    assert r.between(0, 100).all()


def test_rsi_alto_si_todo_sube_y_bajo_si_todo_baja():
    sube = pd.Series(range(1, 60), dtype=float)
    baja = sube.iloc[::-1].reset_index(drop=True)
    assert ind.rsi(sube).iloc[-1] > 95
    assert ind.rsi(baja).iloc[-1] < 5


def test_atr_positivo_y_crece_con_la_volatilidad():
    tranquilo = velas_sinteticas(n=200, paso=0.1, semilla=1)
    agitado = tranquilo.copy()
    agitado["high"] = agitado["high"] + 5
    agitado["low"] = agitado["low"] - 5
    a1, a2 = ind.atr(tranquilo).iloc[-1], ind.atr(agitado).iloc[-1]
    assert a1 > 0
    assert a2 > a1


def test_add_indicators_agrega_las_columnas_sin_tocar_el_original(velas):
    antes = list(velas.columns)
    d = ind.add_indicators(velas)
    assert list(velas.columns) == antes, "add_indicators no debe modificar el DataFrame recibido"
    for c in ("ema20", "ema50", "ema200", "rsi14", "atr14", "macd", "macd_signal"):
        assert c in d.columns
    assert len(d) == len(velas)


def test_summarize_tiene_las_claves_que_espera_jev(velas):
    s = ind.summarize(velas)
    esperadas = {"precio", "ema20", "ema50", "ema200", "ema20_sobre_ema50", "precio_sobre_ema200",
                 "rsi14", "atr14", "atr_pct", "macd_sobre_senal", "distancia_ema50_en_atr",
                 "variacion_ultimas_24_velas_pct", "volumen_vs_media20", "maximo_50_velas",
                 "minimo_50_velas", "ultimas_velas"}
    assert esperadas == set(s)
    # decision.py solo usa estas dos; si cambian de nombre, se rompe el cálculo del monto.
    assert isinstance(s["precio"], float) and isinstance(s["atr14"], float)


def test_summarize_se_puede_serializar_a_json(velas):
    """El resumen viaja dentro del state de Jev, así que tiene que ser JSON puro."""
    texto = json.dumps(ind.summarize(velas), ensure_ascii=False)
    assert json.loads(texto)["precio"] > 0


def test_summarize_describe_el_mercado_que_recibe(velas):
    s = ind.summarize(velas)
    assert s["precio"] == pytest.approx(round(velas.close.iloc[-1], 8), abs=1e-6)
    assert len(s["ultimas_velas"]) == 12
    assert set(s["ultimas_velas"][0]) == {"o", "h", "l", "c"}
    assert s["maximo_50_velas"] >= s["minimo_50_velas"]
    assert s["atr_pct"] > 0
    # Serie alcista: el precio por encima de la EMA200 y la EMA20 por encima de la EMA50.
    assert s["precio_sobre_ema200"] is True
    assert s["ema20_sobre_ema50"] is True


def test_summarize_en_tendencia_bajista():
    bajan = velas_sinteticas(n=300, inicio=200.0, paso=-0.4, semilla=3)
    s = ind.summarize(bajan)
    assert s["precio_sobre_ema200"] is False
    assert s["variacion_ultimas_24_velas_pct"] < 0
