"""Reglas y tamaño de posición. Lo que nunca debe romperse: el monto y la pérdida máxima.

El monto no lo decide ningún modelo: sale de
    cantidad = capital × riesgo% / (entrada − stop)
"""
from decimal import Decimal

import pytest

import decision as dec


def perfil(**kw) -> dec.Perfil:
    return dec.Perfil(**kw)


def es_multiplo(valor: float, paso: str) -> bool:
    return Decimal(str(valor)) % Decimal(paso) == 0


# ---------------- Caso feliz: COMPRAR ----------------

def test_compra_cuando_todo_se_cumple(answers_compra, indicadores, filtros):
    d = dec.decidir(answers_compra, indicadores, filtros, perfil(), "BTCUSDT")

    assert d["accion"] == "COMPRAR"
    assert all(ok for _, ok, _ in d["checks"])
    # entrada = precio, stop = entrada - 1.5 x ATR, objetivo = entrada + 2 x riesgo
    assert d["entrada"] == 100.0
    assert d["stop"] == 97.0
    assert d["take_profit"] == 106.0
    assert d["stop_limite"] < d["stop"] < d["entrada"] < d["take_profit"]
    assert d["pasos"], "una compra sin pasos no sirve de nada en pantalla"


def test_niveles_y_cantidad_respetan_los_pasos_del_par(answers_compra, indicadores, filtros):
    d = dec.decidir(answers_compra, indicadores, filtros, perfil(), "BTCUSDT")
    for clave in ("entrada", "stop", "stop_limite", "take_profit"):
        assert es_multiplo(d[clave], filtros["tick_size"]), clave
    assert es_multiplo(d["cantidad"], filtros["step_size"])


def test_relacion_riesgo_beneficio(answers_compra, indicadores, filtros):
    p = perfil(rr=3.0)
    d = dec.decidir(answers_compra, indicadores, filtros, p, "BTCUSDT")
    riesgo = d["entrada"] - d["stop"]
    assert d["take_profit"] - d["entrada"] == pytest.approx(p.rr * riesgo, abs=1e-6)
    assert d["ganancia_obj"] == pytest.approx(p.rr * d["perdida_max"], rel=1e-6)


@pytest.mark.parametrize("capital", [50.0, 100.0, 500.0, 2500.0, 10_000.0])
@pytest.mark.parametrize("riesgo_pct", [0.5, 1.0, 2.0])
def test_la_perdida_maxima_nunca_supera_el_riesgo_configurado(
        answers_compra, indicadores, filtros, capital, riesgo_pct):
    d = dec.decidir(answers_compra, indicadores, filtros,
                    perfil(capital=capital, riesgo_pct=riesgo_pct), "BTCUSDT")
    assert d["accion"] == "COMPRAR"
    tope = capital * riesgo_pct / 100
    assert d["perdida_max"] <= tope + 1e-9
    assert d["perdida_max"] > tope * 0.9, "redondeo demasiado grosero para este par"


def test_la_orden_nunca_supera_el_capital(answers_compra, indicadores, filtros):
    # Stop muy cerca (ATR pequeño) y riesgo alto: la regla pediría mucho más que el capital.
    ind = {**indicadores, "atr14": 0.05}
    d = dec.decidir(answers_compra, ind, filtros, perfil(capital=100.0, riesgo_pct=5.0), "BTCUSDT")
    assert d["accion"] == "COMPRAR"
    assert d["notional"] <= 100.0 + 1e-9
    assert any("limitada por tu capital" in n for n in d["notas"])


def test_cambiar_el_capital_no_mueve_los_niveles(answers_compra, indicadores, filtros):
    a = dec.decidir(answers_compra, indicadores, filtros, perfil(capital=100.0), "BTCUSDT")
    b = dec.decidir(answers_compra, indicadores, filtros, perfil(capital=1000.0), "BTCUSDT")
    assert (a["entrada"], a["stop"], a["take_profit"]) == (b["entrada"], b["stop"], b["take_profit"])
    assert b["cantidad"] > a["cantidad"]


# ---------------- Casos en los que no se compra ----------------

def test_noticia_negativa_bloquea_la_compra(answers_compra, indicadores, filtros):
    a = {**answers_compra, "noticia_negativa": {"noul": 0.85}}
    d = dec.decidir(a, indicadores, filtros, perfil(), "BTCUSDT")
    assert d["accion"] == "NO OPERAR"
    reglas = {n: ok for n, ok, _ in d["checks"]}
    assert reglas["Sin malas noticias"] is False
    assert "entrada" not in d


def test_senal_bajista_avisa_que_no_se_puede_ir_corto(answers_compra, indicadores, filtros):
    a = {**answers_compra,
         "direccion": {"choice": "short", "confidence": 0.8,
                       "probabilities": {"long": 0.10, "short": 0.80, "no_operar": 0.10}},
         "fuerza_tendencia": {"score": 0.5}}
    d = dec.decidir(a, indicadores, filtros, perfil(), "BTCUSDT")
    assert d["accion"] == "SEÑAL BAJISTA: NO COMPRAR"
    # Se comprueba el significado, no la palabra: la nota decía «spot», que es jerga, y
    # ahora dice «al contado». Lo que no puede faltar es que en cripto NO hay forma de
    # operar la bajada y que sí se puede subir el stop si ya tienes el activo.
    notas = " ".join(d["notas"])
    assert "al contado" in notas
    assert "stop" in notas
    assert "inverso" not in d, "en cripto no hay ningún instrumento que proponer"


def test_zona_gris_pide_revision_manual(answers_compra, indicadores, filtros):
    # Solo falla la claridad, y por poco: 0.42 esta dentro de [0.50 - 0.15, 0.50).
    a = {**answers_compra, "direccion": {**answers_compra["direccion"], "confidence": 0.42}}
    d = dec.decidir(a, indicadores, filtros, perfil(), "BTCUSDT")
    assert d["accion"] == "REVISIÓN MANUAL"
    assert "entrada" not in d


def test_claridad_muy_baja_no_entra_en_la_zona_gris(answers_compra, indicadores, filtros):
    a = {**answers_compra, "direccion": {**answers_compra["direccion"], "confidence": 0.20}}
    d = dec.decidir(a, indicadores, filtros, perfil(), "BTCUSDT")
    assert d["accion"] == "NO OPERAR"


def test_la_zona_gris_compara_por_nombre_de_regla(answers_compra, indicadores, filtros):
    """Si se renombra esta regla hay que actualizar la zona gris de decision.py (ver CLAUDE.md).

    Pasó de verdad al quitar el nombre de la herramienta (#92): la regla se llamaba «Jev lo
    ve con claridad» y la comparación de la zona gris tuvo que cambiar en el mismo commit.
    """
    d = dec.decidir(answers_compra, indicadores, filtros, perfil(), "BTCUSDT")
    assert "Lo ve con claridad" in [n for n, _, _ in d["checks"]]


def test_capital_bajo_no_llega_al_minimo_del_par(answers_compra, indicadores, filtros):
    d = dec.decidir(answers_compra, indicadores, filtros,
                    perfil(capital=10.0, riesgo_pct=1.0), "BTCUSDT")
    assert d["accion"] == "NO OPERAR"
    assert any("Capital insuficiente" in n for n in d["notas"])


def test_stop_invalido_si_el_atr_se_come_el_precio(answers_compra, indicadores, filtros):
    d = dec.decidir(answers_compra, {**indicadores, "atr14": 100.0}, filtros, perfil(), "BTCUSDT")
    assert d["accion"] == "NO OPERAR"
    assert any("Stop inválido" in n for n in d["notas"])


@pytest.mark.parametrize("campo,valor,regla", [
    ("fuerza_tendencia", {"score": 1.0}, "La tendencia acompaña"),
    ("sobreextendido", {"noul": 0.95}, "El precio no está estirado"),
])
def test_cada_regla_puede_bloquear_sola(answers_compra, indicadores, filtros, campo, valor, regla):
    a = {**answers_compra, campo: valor}
    d = dec.decidir(a, indicadores, filtros, perfil(), "BTCUSDT")
    assert d["accion"] == "NO OPERAR"
    assert regla in [n for n, ok, _ in d["checks"] if not ok]


def test_probabilidad_baja_bloquea(answers_compra, indicadores, filtros):
    a = {**answers_compra,
         "direccion": {**answers_compra["direccion"],
                       "probabilities": {"long": 0.40, "short": 0.30, "no_operar": 0.30}}}
    d = dec.decidir(a, indicadores, filtros, perfil(), "BTCUSDT")
    assert d["accion"] == "NO OPERAR"


# ---------------- Captura del gráfico ----------------

def test_la_captura_agrega_un_check_y_puede_bloquear(answers_compra, indicadores, filtros):
    alcista = {**answers_compra, "grafico_alcista": {"noul": 0.80}}
    bajista = {**answers_compra, "grafico_alcista": {"noul": 0.20}}
    d_ok = dec.decidir(alcista, indicadores, filtros, perfil(), "BTCUSDT")
    d_no = dec.decidir(bajista, indicadores, filtros, perfil(), "BTCUSDT")
    assert "Tu captura confirma" in [n for n, _, _ in d_ok["checks"]]
    assert d_ok["accion"] == "COMPRAR"
    assert d_no["accion"] == "NO OPERAR"


# ---------------- Puntaje (solo informativo) ----------------

def test_puntaje_entre_0_y_100(answers_compra):
    assert 0 <= dec.puntaje(answers_compra) <= 100


def test_perfil_prudente_pone_el_stop_mas_lejos(answers_compra, indicadores, filtros):
    prudente = perfil(riesgo_pct=0.5, umbral_confianza=0.6, min_prob_long=0.65,
                      min_tendencia_long=3.0, atr_mult=2.0, rr=2.5)
    normal = perfil()
    d_p = dec.decidir(answers_compra, indicadores, filtros, prudente, "BTCUSDT")
    d_n = dec.decidir(answers_compra, indicadores, filtros, normal, "BTCUSDT")
    assert d_p["accion"] == d_n["accion"] == "COMPRAR"
    assert d_p["stop"] < d_n["stop"]
    assert d_p["perdida_max"] < d_n["perdida_max"]


# ---------------- Los pasos cambian con el mercado ----------------

def test_los_pasos_de_cripto_son_los_de_binance(answers_compra, indicadores, filtros):
    d = dec.decidir(answers_compra, indicadores, filtros, perfil(), "BTCUSDT")
    assert d["accion"] == "COMPRAR"
    texto = " ".join(d["pasos"])
    assert "Binance" in texto and "OCO" in texto


def test_los_pasos_de_una_accion_no_nombran_binance(answers_compra, indicadores, filtros):
    """Decirle a Axel que compre AAPL en la pestaña Spot de Binance sería mentira."""
    d = dec.decidir(answers_compra, indicadores, filtros, perfil(), "AAPL", "accion")
    assert d["accion"] == "COMPRAR"
    texto = " ".join(d["pasos"])
    assert "Binance" not in texto
    assert "Spot" not in texto


def test_los_pasos_de_una_accion_avisan_de_la_bolsa_cerrada(answers_compra, indicadores, filtros):
    d = dec.decidir(answers_compra, indicadores, filtros, perfil(), "AAPL", "accion")
    assert any("cerrada" in p for p in d["pasos"])


def test_los_numeros_son_los_mismos_sea_cripto_o_accion(answers_compra, indicadores, filtros):
    """Cambia cómo se pone la orden, no cuánto se compra ni dónde va el stop."""
    cripto = dec.decidir(answers_compra, indicadores, filtros, perfil(), "BTCUSDT")
    accion = dec.decidir(answers_compra, indicadores, filtros, perfil(), "AAPL", "accion")
    for k in ("entrada", "stop", "take_profit", "cantidad", "notional"):
        assert cripto[k] == accion[k]


def test_por_defecto_sigue_siendo_cripto(answers_compra, indicadores, filtros):
    """Nada de lo que ya existía cambia de comportamiento por el parámetro nuevo."""
    sin = dec.decidir(answers_compra, indicadores, filtros, perfil(), "BTCUSDT")
    con = dec.decidir(answers_compra, indicadores, filtros, perfil(), "BTCUSDT", "cripto")
    assert sin["pasos"] == con["pasos"]
