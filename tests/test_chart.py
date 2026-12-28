"""El gráfico de velas (RF4).

Lo que importa aquí no es que se vea bonito, sino que **no mienta**: que no dibuje una media
que no se puede calcular con las velas que hay, y que las líneas coincidan con los números que
dio la decisión, al céntimo.
"""
import pandas as pd
import plotly.graph_objects as go
import pytest

import chart
from conftest import velas_sinteticas


def nombres(fig) -> list[str]:
    return [t.name for t in fig.data]


def tipos(fig) -> list[str]:
    return [t.type for t in fig.data]


def lineas_horizontales(fig) -> list[float]:
    """Las `hline` son formas, no trazas."""
    return [f["y0"] for f in fig.layout.shapes if f["type"] == "line"]


# ---------------- Lo que se dibuja ----------------

def test_dibuja_velas_volumen_y_rsi(velas):
    fig = chart.figura(velas)
    assert isinstance(fig, go.Figure)
    assert "candlestick" in tipos(fig)
    assert "Volumen" in nombres(fig)
    assert "RSI 14" in nombres(fig)


def test_dibuja_las_tres_emas_cuando_hay_velas_de_sobra(velas):
    fig = chart.figura(velas)          # 300 velas
    for etiqueta in ("EMA 20", "EMA 50", "EMA 200"):
        assert etiqueta in nombres(fig)


def test_solo_se_ven_las_ultimas_velas(velas):
    fig = chart.figura(velas, velas=50)
    candle = [t for t in fig.data if t.type == "candlestick"][0]
    assert len(candle.x) == 50
    assert candle.close[-1] == pytest.approx(velas["close"].iloc[-1])


def test_el_rsi_se_dibuja_en_su_escala(velas):
    fig = chart.figura(velas)
    assert fig.layout.yaxis3.range == (0, 100)


# ---------------- La parte que puede mentir ----------------

@pytest.mark.parametrize("n,esperadas", [
    (300, ["EMA 20", "EMA 50", "EMA 200"]),
    (120, ["EMA 20", "EMA 50"]),
    (30, ["EMA 20"]),
    (10, []),
])
def test_no_se_dibuja_una_ema_que_no_se_puede_calcular(n, esperadas):
    """`ewm` devuelve un número desde la primera vela: una "EMA 200" con 30 velas sería mentira."""
    fig = chart.figura(velas_sinteticas(n))
    dibujadas = [x for x in nombres(fig) if x.startswith("EMA")]
    assert dibujadas == esperadas


def test_con_pocas_velas_el_grafico_sigue_saliendo():
    fig = chart.figura(velas_sinteticas(5))
    assert "candlestick" in tipos(fig)


# ---------------- El tema oscuro, sin tocar las velas ----------------

def test_las_velas_siguen_verdes_y_rojas(velas):
    """Lo único que NO se pasa al negro y azul del tema, y es a propósito.

    Axel lee el gráfico de un vistazo: en verde y rojo sabe de qué lado está cada vela sin
    leer nada. Un cuerpo de vela del color de la marca se lee mal, así que el acento se queda
    para las líneas de la decisión.
    """
    import estilo

    candle = [t for t in chart.figura(velas).data if t.type == "candlestick"][0]
    for color in (candle.increasing.line.color, candle.increasing.fillcolor):
        assert color == chart.SUBE
    for color in (candle.decreasing.line.color, candle.decreasing.fillcolor):
        assert color == chart.BAJA
    assert chart.SUBE != chart.BAJA
    for acento in estilo.PALETA["acento"], estilo.PALETA["acento_claro"]:
        assert acento.lower() not in (chart.SUBE.lower(), chart.BAJA.lower())


def test_el_grafico_no_lleva_el_fondo_claro_de_plotly(velas):
    """Si el fondo se dejara al tema de Streamlit, una figura grande podría salir en blanco.

    Streamlit recorta el `template` de las figuras grandes antes de mandarlas al navegador,
    así que los colores del gráfico se escriben en el propio layout.
    """
    fig = chart.figura(velas)
    assert fig.layout.paper_bgcolor == chart.FONDO
    assert fig.layout.plot_bgcolor == chart.FONDO
    assert fig.layout.yaxis.gridcolor == chart.REJILLA


def test_la_entrada_se_dibuja_con_el_acento_y_el_stop_sigue_rojo(velas):
    """El acento sí vale para las líneas; el stop no, porque ahí el rojo significa algo."""
    niveles = dict((clave, color) for clave, _et, color, _e in chart.NIVELES)
    assert niveles["entrada"] == chart.ACENTO
    assert niveles["stop"] == chart.BAJA
    assert niveles["take_profit"] == chart.SUBE


# ---------------- Las líneas de la decisión ----------------

DECISION = {"accion": "COMPRAR", "entrada": 123.45, "stop": 120.0, "take_profit": 130.35}


def test_las_lineas_coinciden_con_los_numeros_de_la_decision(velas):
    """Criterio de aceptación del PRD, al céntimo."""
    fig = chart.figura(velas, DECISION)
    dibujadas = lineas_horizontales(fig)
    for valor in (123.45, 120.0, 130.35):
        assert valor in dibujadas, f"falta la línea {valor}"


def test_las_lineas_se_etiquetan_con_su_nombre(velas):
    fig = chart.figura(velas, DECISION)
    textos = " ".join(str(a.text) for a in fig.layout.annotations)
    for etiqueta in ("Entrada", "Stop", "Objetivo"):
        assert etiqueta in textos


def test_sin_decision_no_hay_lineas_de_niveles(velas):
    """Las del RSI (30 y 70) sí, pero ninguna del precio."""
    fig = chart.figura(velas, None)
    assert sorted(lineas_horizontales(fig)) == [30, 70]


def test_una_decision_sin_niveles_no_inventa_lineas(velas):
    """Cuando no hay compra, `decidir()` no devuelve entrada ni stop: no se dibuja nada."""
    fig = chart.figura(velas, {"accion": "NO OPERAR", "checks": [], "notas": []})
    assert sorted(lineas_horizontales(fig)) == [30, 70]


def test_una_decision_a_medias_dibuja_solo_lo_que_hay(velas):
    fig = chart.figura(velas, {"accion": "COMPRAR", "entrada": 101.0})
    assert 101.0 in lineas_horizontales(fig)


# ---------------- Que encaje con la decisión de verdad ----------------

def test_las_lineas_salen_de_decision_py_sin_tocarlas(velas, answers_compra, indicadores, filtros):
    """No se recalcula nada en el gráfico: se dibuja lo que decidió `decision.py`."""
    import decision as dec

    d = dec.decidir(answers_compra, indicadores, filtros, dec.Perfil(), "BTCUSDT")
    if d["accion"] != "COMPRAR":
        pytest.skip("esta combinación no da compra")

    fig = chart.figura(velas, d)
    dibujadas = lineas_horizontales(fig)
    assert d["entrada"] in dibujadas
    assert d["stop"] in dibujadas
    assert d["take_profit"] in dibujadas


# ---------------- Huecos de fin de semana (acciones) ----------------

def test_en_cripto_no_se_esconde_ningun_hueco(velas):
    """Bitcoin cotiza sábados y domingos: esconderlos borraría velas de verdad."""
    fig = chart.figura(velas)
    assert not fig.layout.xaxis.rangebreaks


def solo_dias_de_bolsa(velas):
    """Velas sin sábados ni domingos **en hora de Nueva York**, que es como las mira el gráfico.

    Filtrar en UTC no vale: el lunes a las 00:00 UTC es domingo por la tarde en Nueva York.
    """
    ny = velas.index.tz_localize("UTC").tz_convert(chart.ZONA_BOLSA)
    return velas[ny.day_of_week < 5]


def test_en_acciones_se_esconden_los_fines_de_semana(velas):
    cortes = chart.figura(solo_dias_de_bolsa(velas),
                          horario_de_bolsa=True).layout.xaxis.rangebreaks
    assert len(cortes) == 1
    assert tuple(cortes[0].bounds) == ("sat", "mon")


def test_si_hay_velas_en_sabado_no_se_esconde_el_fin_de_semana(velas):
    """El corte sábado-lunes taparía el after-hours del viernes, que en UTC cae en sábado.

    `velas` es una serie continua de 4 h, así que tiene velas en fin de semana: el corte
    no debe aplicarse, porque esconderlas sería borrar datos de verdad.
    """
    fig = chart.figura(velas, horario_de_bolsa=True)
    assert not fig.layout.xaxis.rangebreaks


def test_sin_velas_en_sabado_si_se_esconde(velas):
    fig = chart.figura(solo_dias_de_bolsa(velas), horario_de_bolsa=True)
    assert tuple(fig.layout.xaxis.rangebreaks[0].bounds) == ("sat", "mon")


def test_no_se_esconden_las_noches(velas):
    """Dónde empieza la sesión cambia con el horario de verano: esconderla borraría velas."""
    fig = chart.figura(solo_dias_de_bolsa(velas), horario_de_bolsa=True)
    assert all(c.pattern != "hour" for c in fig.layout.xaxis.rangebreaks)


def test_en_acciones_el_eje_se_dibuja_en_hora_de_nueva_york(velas):
    """El aviso dice que la bolsa cierra a las 16:00 de Nueva York; el eje debe hablar igual."""
    utc = chart.figura(velas)
    ny = chart.figura(velas, horario_de_bolsa=True)
    hora_utc = [t for t in utc.data if t.type == "candlestick"][0].x[-1]
    hora_ny = [t for t in ny.data if t.type == "candlestick"][0].x[-1]
    assert hora_ny < hora_utc, "Nueva York va por detrás de UTC"
    assert (hora_utc - hora_ny) in (pd.Timedelta(hours=4), pd.Timedelta(hours=5))


def test_en_cripto_el_eje_no_se_toca(velas):
    """Bitcoin no es de ninguna bolsa: no hay una hora local que tenga más sentido."""
    fig = chart.figura(velas)
    assert [t for t in fig.data if t.type == "candlestick"][0].x[-1] == velas.index[-1]
