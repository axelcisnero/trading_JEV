"""Los límites duros del Gestor de riesgo (RF10).

Un veto solo puede impedir una compra, nunca inventarla, así que equivocarse por este lado
cuesta una operación perdida y no dinero. Aun así se prueba cada regla por separado, porque
un veto que salta siempre es igual de inútil que uno que no salta nunca.
"""
from datetime import timedelta

import pandas as pd
import pytest

from agents import riesgo
from conftest import velas_sinteticas

COMPRA = {"accion": "COMPRAR", "entrada": 100.0, "stop": 97.0, "take_profit": 106.0,
          "cantidad": 2.0, "notional": 200.0, "notas": []}


def velas_hasta(hace: timedelta, tf_horas: int = 4) -> pd.DataFrame:
    """Velas cuya última cierra hace tanto tiempo."""
    df = velas_sinteticas(60)
    fin = pd.Timestamp.utcnow().tz_localize(None) - hace
    df.index = pd.date_range(end=fin, periods=len(df), freq=f"{tf_horas}h", name="time")
    return df


RECIENTES = velas_hasta(timedelta(minutes=5))


# ---------------- Cuándo no hay nada que vetar ----------------

@pytest.mark.parametrize("accion", ["NO OPERAR", "SEÑAL BAJISTA — NO COMPRAR", "REVISIÓN MANUAL"])
def test_si_no_hay_compra_no_hay_nada_que_detener(accion):
    d = {**COMPRA, "accion": accion}
    assert riesgo.revisar(d, df=velas_hasta(timedelta(days=30)), capital=10) == []


def test_una_compra_normal_pasa_sin_vetos():
    assert riesgo.revisar(COMPRA, df=RECIENTES, timeframe="4h", capital=1000.0) == []


# ---------------- Bolsa cerrada ----------------

def test_con_la_bolsa_cerrada_se_veta():
    vetos = riesgo.revisar(COMPRA, df=RECIENTES, timeframe="4h",
                           estado_mercado=(False, "cerrada"), capital=1000.0)
    assert len(vetos) == 1
    assert "cerrada" in vetos[0].regla.lower()


def test_si_no_se_sabe_si_esta_abierta_no_se_veta():
    """`None` es "no pude comprobarlo", no "está cerrada".

    Convertir un fallo de red en un veto le daría a Axel un motivo falso en la pantalla. La
    app ya avisa de que no se pudo comprobar, que es lo honesto.
    """
    assert riesgo.revisar(COMPRA, df=RECIENTES, timeframe="4h",
                          estado_mercado=(None, "No pude comprobar si la bolsa está abierta."),
                          capital=1000.0) == []


def test_con_la_bolsa_abierta_no_se_veta():
    assert riesgo.revisar(COMPRA, df=RECIENTES, timeframe="4h",
                          estado_mercado=(True, "abierta"), capital=1000.0) == []


def test_en_cripto_no_se_mira_el_horario():
    """`estado_mercado` es None en cripto: no cierra nunca."""
    assert riesgo.revisar(COMPRA, df=RECIENTES, timeframe="4h",
                          estado_mercado=None, capital=1000.0) == []


# ---------------- Datos viejos ----------------

def test_unas_velas_viejas_detienen_la_compra():
    vetos = riesgo.revisar(COMPRA, df=velas_hasta(timedelta(days=3)), timeframe="4h",
                           capital=1000.0)
    assert [v.regla for v in vetos] == ["Los datos están viejos"]


def test_el_limite_depende_de_la_temporalidad():
    """Una hora es normal en velas de 4 h y es un feed parado en velas de 15 m.

    El margen son tres velas: 12 horas con velas de 4 h, 45 minutos con velas de 15 m.
    """
    hace_una_hora = velas_hasta(timedelta(minutes=60), tf_horas=4)
    assert riesgo.revisar(COMPRA, df=hace_una_hora, timeframe="4h", capital=1000.0) == []
    assert riesgo.revisar(COMPRA, df=hace_una_hora, timeframe="15m", capital=1000.0) != []


def test_sin_velas_no_se_inventa_un_veto():
    """Si no hay con qué comprobar, no se detiene por esto: otra regla ya avisará."""
    assert riesgo.revisar(COMPRA, df=None, timeframe="4h", capital=1000.0) == []
    assert riesgo.revisar(COMPRA, df=pd.DataFrame(), timeframe="4h", capital=1000.0) == []


# ---------------- Los huecos del calendario de bolsa ----------------
#
# Estos casos son los que antes daban un veto con la bolsa abierta y los datos correctos.

MERCADO_ABIERTO = (True, "abierta")


@pytest.mark.parametrize("cuando,tf,edad", [
    ("el lunes, con la última vela diaria del viernes", "1d", timedelta(days=3, hours=9)),
    ("tras un puente, con la del jueves", "1d", timedelta(days=4, hours=9)),
    ("al abrir, con la última de 4 h de ayer", "4h", timedelta(hours=21)),
    ("al abrir, con la última de 15 m de ayer", "15m", timedelta(hours=18)),
    ("el lunes, con la última de 1 h del viernes", "1h", timedelta(days=3, hours=1)),
])
def test_los_huecos_normales_de_la_bolsa_no_son_datos_viejos(cuando, tf, edad):
    assert riesgo.revisar(COMPRA, df=velas_hasta(edad), timeframe=tf,
                          estado_mercado=MERCADO_ABIERTO, capital=1000.0) == [], (
        f"vetaría {cuando}, que es normal")


def test_en_bolsa_una_semana_entera_sin_velas_si_es_un_feed_roto():
    vetos = riesgo.revisar(COMPRA, df=velas_hasta(timedelta(days=9)), timeframe="1d",
                           estado_mercado=MERCADO_ABIERTO, capital=1000.0)
    assert [v.regla for v in vetos] == ["Los datos están viejos"]


def test_en_cripto_el_margen_sigue_siendo_estrecho():
    """Cripto no cierra, así que ahí el reloj de pared sí mide algo."""
    assert riesgo.revisar(COMPRA, df=velas_hasta(timedelta(hours=21)), timeframe="4h",
                          estado_mercado=None, capital=1000.0) != []


def test_el_aviso_de_datos_viejos_dice_dias_cuando_son_dias():
    vetos = riesgo.revisar(COMPRA, df=velas_hasta(timedelta(days=9)), timeframe="1d",
                           estado_mercado=MERCADO_ABIERTO, capital=1000.0)
    assert "días" in vetos[0].motivo


# ---------------- Exposición ----------------

def test_gastarse_casi_todo_el_dinero_es_normal_en_spot():
    """`decision.py` topa la cantidad al capital a proposito: no es un riesgo, es el tope."""
    assert riesgo.revisar({**COMPRA, "notional": 999.99}, df=RECIENTES, capital=1000.0) == []


def test_una_orden_mas_grande_que_el_capital_se_detiene():
    """No deberia poder pasar. Si pasa, es un error de calculo y salta aqui."""
    vetos = riesgo.revisar({**COMPRA, "notional": 1500.0}, df=RECIENTES, capital=1000.0)
    assert [v.regla for v in vetos] == ["La compra no cabe en tu dinero"]


def test_los_redondeos_del_par_no_disparan_el_veto():
    assert riesgo.revisar({**COMPRA, "notional": 1000.005}, df=RECIENTES, capital=1000.0) == []


def test_sin_capital_declarado_no_se_mira_la_exposicion():
    assert riesgo.revisar({**COMPRA, "notional": 1e9}, df=RECIENTES, capital=0) == []


# ---------------- Pérdidas del día ----------------

def test_despues_de_perder_lo_del_dia_se_para():
    vetos = riesgo.revisar(COMPRA, df=RECIENTES, capital=1000.0,
                           perdido_hoy=10.0, riesgo_maximo_diario=10.0)
    assert [v.regla for v in vetos] == ["Ya perdiste bastante hoy"]


def test_perdiendo_menos_del_limite_se_sigue():
    assert riesgo.revisar(COMPRA, df=RECIENTES, capital=1000.0,
                          perdido_hoy=4.0, riesgo_maximo_diario=10.0) == []


# ---------------- El límite del día ----------------

def test_el_limite_del_dia_son_tres_stops_no_uno():
    """Perder justo lo que arriesgaste es el plan, no una señal de parar."""
    import decision as dec

    p = dec.Perfil(capital=1000.0, riesgo_pct=1.0)
    una_operacion = 1000.0 * 1.0 / 100
    assert riesgo.limite_diario(p) == una_operacion * riesgo.STOPS_POR_DIA
    assert riesgo.limite_diario(p) > una_operacion


def test_con_un_solo_stop_perdido_se_sigue_operando():
    import decision as dec

    p = dec.Perfil(capital=1000.0, riesgo_pct=1.0)
    assert riesgo.revisar(COMPRA, df=RECIENTES, capital=1000.0,
                          perdido_hoy=10.0, riesgo_maximo_diario=riesgo.limite_diario(p)) == []


# ---------------- Cómo queda la decisión ----------------

def test_aplicar_sin_vetos_no_toca_nada():
    assert riesgo.aplicar(COMPRA, []) is COMPRA


def test_aplicar_cambia_la_accion_y_explica():
    vetos = [riesgo.Veto("La bolsa está cerrada", "se llenaría a la apertura")]
    d = riesgo.aplicar(COMPRA, vetos)
    assert d["accion"] == "DETENIDO POR RIESGO"
    assert d["vetos"][0]["regla"] == "La bolsa está cerrada"
    assert any("Jev veía compra" in n for n in d["notas"])


def test_aplicar_no_modifica_la_decision_original():
    riesgo.aplicar(COMPRA, [riesgo.Veto("x", "y")])
    assert COMPRA["accion"] == "COMPRAR"
    assert COMPRA["notas"] == []


def test_se_acumulan_varios_vetos():
    vetos = riesgo.revisar({**COMPRA, "notional": 1500.0},
                           df=velas_hasta(timedelta(days=10)), timeframe="4h",
                           estado_mercado=(False, "cerrada"), capital=1000.0)
    assert len(vetos) == 3
