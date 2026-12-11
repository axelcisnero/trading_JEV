"""Pruebas del evaluador (RF9).

Lo que de verdad se prueba aquí es que **no infle los resultados**. Un evaluador optimista
es peor que ninguno: le diría a Axel que el sistema funciona cuando no, y él va a decidir
con esos números si opera con dinero de verdad.
"""
import pandas as pd
import pytest

import evaluator as ev


def velas(filas):
    """Velas a partir de (high, low). El `close` solo importa para las sin resolver."""
    return pd.DataFrame(
        [{"open": h, "high": h, "low": l, "close": (h + l) / 2, "volume": 1.0}
         for h, l in filas],
        index=pd.date_range("2026-12-01", periods=len(filas), freq="4h"))


# entrada 100, stop 90, objetivo 120, cantidad 2
COMPRA = dict(entrada=100.0, stop=90.0, take_profit=120.0, cantidad=2.0)


def test_toca_el_objetivo():
    v = velas([(101, 99), (105, 100), (121, 110)])     # se llena en la 1ª, objetivo en la 3ª
    r = ev.evaluar_operacion(**COMPRA, velas=v, limite=30)
    assert r.estado == ev.GANO and r.velas == 3
    assert r.pnl == pytest.approx(40.0)                 # (120-100) * 2
    assert r.acerto and r.resuelto


def test_toca_el_stop():
    v = velas([(101, 99), (102, 89)])
    r = ev.evaluar_operacion(**COMPRA, velas=v, limite=30)
    assert r.estado == ev.PERDIO and r.velas == 2
    assert r.pnl == pytest.approx(-20.0)                # (90-100) * 2
    assert r.resuelto and not r.acerto


def test_no_toca_ninguno():
    r = ev.evaluar_operacion(**COMPRA, velas=velas([(101, 99), (105, 95), (108, 97)]),
                             limite=30)
    assert r.estado == ev.SIN_RESOLVER
    assert not r.resuelto, "sin resolver no es ni acierto ni fallo"


def test_si_el_precio_nunca_baja_hasta_la_entrada_no_hubo_operacion():
    """La entrada es una orden límite. Si el precio se va para arriba sin pasar por ahí,
    Axel nunca compró: contarlo como ganada sería contar dinero que no ganó."""
    r = ev.evaluar_operacion(**COMPRA, velas=velas([(130, 101), (140, 125)]), limite=30)
    assert r.estado == ev.NO_SE_LLENO
    assert r.pnl == 0.0 and not r.resuelto


def test_una_vela_que_toca_los_dos_es_ambigua_y_no_cuenta():
    """El caso que tienta a hacer trampa.

    Una vela OHLC no guarda el orden de lo que pasó dentro. Si tocó 121 y 89 en la misma
    vela de 4 horas, NO SE SABE cuál llegó primero. Suponer que ganó es justo lo que infla
    un win rate hasta que deja de significar nada.
    """
    r = ev.evaluar_operacion(**COMPRA, velas=velas([(121, 89)]), limite=30)
    assert r.estado == ev.AMBIGUO
    assert not r.resuelto and not r.acerto
    assert r.pnl == 0.0


def test_el_orden_importa_no_vale_mirar_el_maximo_del_tramo():
    """Stop el martes y objetivo el viernes es una PÉRDIDA.

    Si se mirase el máximo y el mínimo de todo el tramo, este caso saldría ambiguo o ganado.
    Por eso se recorre vela a vela.
    """
    v = velas([(101, 99), (102, 89), (125, 120)])      # stop en la 2ª, objetivo en la 3ª
    r = ev.evaluar_operacion(**COMPRA, velas=v, limite=30)
    assert r.estado == ev.PERDIO and r.velas == 2


def test_el_limite_de_velas_se_respeta():
    v = velas([(101, 99)] + [(105, 95)] * 10 + [(121, 110)])   # objetivo fuera del horizonte
    assert ev.evaluar_operacion(**COMPRA, velas=v, limite=5).estado == ev.SIN_RESOLVER
    assert ev.evaluar_operacion(**COMPRA, velas=v, limite=30).estado == ev.GANO


# ----------------------------------------------------------------- no comprar

def test_no_comprar_y_el_precio_cae_es_un_acierto():
    r = ev.evaluar_espera(100.0, 2.0, velas([(101, 95), (99, 90)]), limite=30)
    assert r.estado == ev.BIEN_FUERA and r.acerto
    assert r.bajada_max == pytest.approx(-10.0)


def test_no_comprar_y_el_precio_se_dispara_es_un_fallo():
    r = ev.evaluar_espera(100.0, 2.0, velas([(108, 99), (115, 107)]), limite=30)
    assert r.estado == ev.SE_ESCAPO and r.resuelto and not r.acerto
    assert r.subida_max == pytest.approx(15.0)


def test_la_vara_de_medir_es_el_atr_no_un_porcentaje_fijo():
    """La misma subida del 3% es ruido en un activo movido y un movimiento real en uno quieto.

    Sin esto, un activo volátil saldría siempre como «se escapó» y pareceria que el sistema
    falla cuando lo que pasa es que ese activo se mueve así todo el rato.
    """
    subio = velas([(103, 99)])
    quieto = ev.evaluar_espera(100.0, 0.5, subio, limite=30)    # ATR 0,5% -> 3% es mucho
    movido = ev.evaluar_espera(100.0, 8.0, subio, limite=30)    # ATR 8%   -> 3% es ruido
    assert quieto.estado == ev.SE_ESCAPO
    assert movido.estado == ev.BIEN_FUERA


def test_sin_precio_guardado_no_se_inventa_nada():
    assert ev.evaluar_espera(0.0, 2.0, velas([(110, 90)]), limite=30).estado == ev.SIN_DATOS


def test_sin_velas_no_se_inventa_nada():
    assert ev.evaluar_operacion(**COMPRA, velas=velas([]), limite=30).estado == ev.SIN_DATOS
    assert ev.evaluar_espera(100.0, 2.0, None, limite=30).estado == ev.SIN_DATOS


# ----------------------------------------------------------------- despacho y cuentas

def test_una_decision_joven_esta_sin_resolver_no_fallada():
    """Contar como fallo una operación que aún no ha terminado haría parecer malo al sistema
    solo por ir despacio."""
    fila = {"horizonte": "días (swing)", "timeframe": "4h", **COMPRA}
    r = ev.evaluar(fila, velas([(101, 99), (102, 98)]))         # 2 velas de 30
    assert r.estado == ev.SIN_RESOLVER
    assert "pronto" in r.detalle


def test_despacha_a_espera_cuando_no_hubo_niveles():
    fila = {"horizonte": "días (swing)", "timeframe": "4h", "precio": 100.0, "atr": 2.0}
    r = ev.evaluar(fila, velas([(101, 90)] * 30))
    assert r.estado == ev.BIEN_FUERA


@pytest.mark.parametrize("horizonte,tf,esperado", [
    ("horas (intradía)", "15m", 48),
    ("días (swing)", "4h", 30),
    ("semanas", "1d", 21),
    ("semanas", "15m", ev.VELAS_MAXIMAS),      # se corta arriba
    ("horas (intradía)", "1w", ev.VELAS_MINIMAS),   # y abajo
])
def test_cuantas_velas_por_horizonte(horizonte, tf, esperado):
    assert ev.cuantas_velas(horizonte, tf) == esperado


def test_el_win_rate_solo_cuenta_lo_resuelto():
    r = ev.resumir([
        ev.Veredicto(ev.GANO, pnl=40), ev.Veredicto(ev.PERDIO, pnl=-20),
        ev.Veredicto(ev.BIEN_FUERA),
        ev.Veredicto(ev.AMBIGUO), ev.Veredicto(ev.SIN_RESOLVER),
        ev.Veredicto(ev.NO_SE_LLENO), ev.Veredicto(ev.SIN_DATOS),
    ])
    assert r.total == 7
    assert r.resueltos == 3, "ambiguo, sin resolver, no llenada y sin datos no cuentan"
    assert r.aciertos == 2
    assert r.win_rate == pytest.approx(200 / 3)
    assert r.pnl == pytest.approx(20.0)


def test_sin_nada_resuelto_el_win_rate_es_none_y_no_cero():
    """Cero por ciento dice «falla siempre»; `None` dice «todavía no se sabe». No es lo
    mismo, y con la bitácora casi vacía de Axel es la diferencia que importa."""
    r = ev.resumir([ev.Veredicto(ev.SIN_RESOLVER), ev.Veredicto(ev.AMBIGUO)])
    assert r.win_rate is None
    assert ev.resumir([]).win_rate is None
