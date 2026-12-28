"""Gráfico de velas con indicadores (RF4).

Tres paneles compartiendo el eje del tiempo: velas con las EMAs arriba, volumen en medio y
RSI abajo. Si hay una señal de compra, se dibujan encima las líneas de entrada, stop y objetivo,
que salen de `decision.py` y no se recalculan aquí: el gráfico enseña la decisión, no la toma.

No sabe de Streamlit a propósito, así que se puede probar sin levantar la app.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import indicators

#: Cuántas velas se ven. Las EMAs se calculan sobre todo el histórico y luego se recorta,
#: porque una EMA 200 calculada sobre 150 velas no es una EMA 200.
VELAS_VISIBLES = 150

#: **Las velas no cambian de color.** Verde para la subida, rojo para la bajada: es la única
#: excepción al tema negro y azul, y es a propósito. Axel lee el gráfico de un vistazo y un
#: gráfico de un solo color se lee mal. El azul de la marca se usa para la línea de entrada y
#: para nada más de aquí dentro.
SUBE = "#26a69a"
BAJA = "#ef5350"

#: El tema oscuro del gráfico (los mismos valores que `estilo.PALETA`, sin importarlo: este
#: módulo no sabe de Streamlit a propósito, para poder probarlo sin levantar la app).
FONDO = "rgba(0,0,0,0)"        # transparente: hereda el negro de la página
REJILLA = "#2A2A31"
TEXTO = "#EDEDEF"
TEXTO_SUAVE = "#9A9AA3"
ACENTO = "#38BDF8"

#: Las tres EMAs del PRD: columna, periodo, etiqueta, color y grosor.
#:
#: El periodo importa para dibujar. `indicators.ema()` usa `ewm` sin `min_periods`, así que
#: devuelve un número desde la primera vela: con 60 velas, "EMA 200" saldría dibujada y sería
#: mentira. Ahí se calla. No se toca el indicador, que alimenta la decisión y el state de Jev;
#: esto es una decisión de lo que se enseña.
#: La EMA 20 sigue en amarillo aunque la marca ya sea azul: aquí ese color no era la marca,
#: era lo que la distingue de la entrada (azul), del stop (rojo) y del objetivo (verde).
#: Pintarla de azul la confundiría justo con la línea de entrada.
EMAS = (("ema20", 20, "EMA 20", "#E3C254", 1.2),
        ("ema50", 50, "EMA 50", "#9A9AA3", 1.4),
        ("ema200", 200, "EMA 200", "#6B6B78", 1.8))

#: Las líneas de la decisión: clave, etiqueta, color y estilo.
#:
#: La entrada va en azul, que es el acento de la marca. El stop se queda rojo y el objetivo
#: verde: ahí el color significa «aquí pierdes» y «aquí ganas», y eso no se cambia por estética.
NIVELES = (("entrada", "Entrada", ACENTO, "solid"),
           ("stop", "Stop", BAJA, "dash"),
           ("take_profit", "Objetivo", SUBE, "dash"))

RSI_ALTO, RSI_BAJO = 70, 30

#: Las velas llegan en UTC. Para una acción eso confunde: el aviso dice que la bolsa cierra a
#: las 16:00 de Nueva York y el eje marcaba las 21:00. Solo se cambia para dibujar; los cálculos
#: y la decisión siguen con el índice que vino de la API.
ZONA_BOLSA = "America/New_York"


def _con_indicadores(df: pd.DataFrame) -> pd.DataFrame:
    """Las columnas que el gráfico necesita, calculadas sobre el histórico completo."""
    return indicators.add_indicators(df)


def _hay_columna(df: pd.DataFrame, nombre: str) -> bool:
    return nombre in df.columns and df[nombre].notna().any()


def emas_dibujables(velas_disponibles: int):
    """Las EMAs que se pueden dibujar honestamente con esas velas."""
    return tuple(e for e in EMAS if velas_disponibles >= e[1])


def figura(df: pd.DataFrame, decision: dict | None = None,
           velas: int = VELAS_VISIBLES, titulo: str = "",
           horario_de_bolsa: bool = False) -> go.Figure:
    """El gráfico completo.

    `decision` es el resultado de `decision.decidir()`. Si trae niveles, se dibujan; si no,
    el gráfico se muestra igual. Nunca se inventa un nivel que la decisión no dio.

    `horario_de_bolsa` es para acciones, y hace dos cosas que van juntas:

    - Dibuja el eje en **hora de Nueva York**. En UTC, una sesión que cierra a las 16:00 salía
      marcada a las 21:00, justo debajo de un aviso que decía 16:00.
    - Esconde sábados y domingos, que ocupan un tercio del ancho sin enseñar nada. Las noches
      no se esconden: dónde empieza la sesión depende del horario de verano, y tapar una vela
      real sería peor que dejar un hueco.

    El orden importa: primero se pasa a hora local y después se mira el fin de semana, porque
    el after-hours del viernes cae de madrugada el sábado si se mira en UTC.
    """
    completo = _con_indicadores(df)
    d = completo.tail(velas)
    if horario_de_bolsa:
        d = _en_hora_de_bolsa(d)

    # Sin `subplot_titles`: plotly los pone encima de cada fila y se montan sobre el panel de
    # arriba. El nombre de cada panel va en su eje, que no se solapa con nada.
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.04,
                        row_heights=[0.62, 0.13, 0.25])

    # --- Velas ---
    fig.add_trace(go.Candlestick(
        x=d.index, open=d["open"], high=d["high"], low=d["low"], close=d["close"],
        name="Precio", increasing_line_color=SUBE, decreasing_line_color=BAJA,
        increasing_fillcolor=SUBE, decreasing_fillcolor=BAJA), row=1, col=1)

    for col, _periodo, etiqueta, color, grosor in emas_dibujables(len(completo)):
        if _hay_columna(d, col):
            fig.add_trace(go.Scatter(x=d.index, y=d[col], name=etiqueta, mode="lines",
                                     line=dict(color=color, width=grosor),
                                     hovertemplate=etiqueta + ": %{y:,.8g}<extra></extra>"),
                          row=1, col=1)

    # --- Volumen ---
    if "volume" in d.columns:
        colores = [SUBE if c >= o else BAJA for o, c in zip(d["open"], d["close"])]
        fig.add_trace(go.Bar(x=d.index, y=d["volume"], name="Volumen", marker_color=colores,
                             opacity=0.55, hovertemplate="Volumen: %{y:,.4g}<extra></extra>"),
                      row=2, col=1)

    # --- RSI ---
    if _hay_columna(d, "rsi14"):
        fig.add_trace(go.Scatter(x=d.index, y=d["rsi14"], name="RSI 14", mode="lines",
                                 line=dict(color="#B9B9C6", width=1.4),
                                 hovertemplate="RSI: %{y:.1f}<extra></extra>"), row=3, col=1)
        for nivel, texto in ((RSI_ALTO, "muy comprado"), (RSI_BAJO, "muy vendido")):
            fig.add_hline(y=nivel, row=3, col=1,
                          line=dict(color=TEXTO_SUAVE, width=1, dash="dot"),
                          annotation_text=texto, annotation_position="top right",
                          annotation_font_size=10, annotation_font_color=TEXTO_SUAVE)
        fig.update_yaxes(range=[0, 100], row=3, col=1)

    # --- Las líneas de la decisión ---
    for clave, etiqueta, color, estilo in NIVELES:
        valor = (decision or {}).get(clave)
        if valor is None:
            continue
        fig.add_hline(y=float(valor), row=1, col=1,
                      line=dict(color=color, width=1.5, dash=estilo),
                      annotation_text=f"{etiqueta} {valor:,.8g}",
                      annotation_position="top left", annotation_font_size=11,
                      annotation_font_color=color)

    fig.update_layout(
        title=titulo or None,
        height=620,
        margin=dict(l=10, r=10, t=40 if titulo else 20, b=10),
        hovermode="x unified",
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0,
                    font=dict(color=TEXTO_SUAVE, size=11)),
        xaxis_rangeslider_visible=False,
        bargap=0,
        yaxis2_title="Volumen",
        yaxis3_title="RSI 14",
        # El tema oscuro del gráfico se escribe aquí y no se deja al tema de Streamlit: para
        # una figura grande, Streamlit puede recortar el `template` antes de mandarla al
        # navegador, y entonces el gráfico saldría con el fondo claro de plotly.
        paper_bgcolor=FONDO,
        plot_bgcolor=FONDO,
        font=dict(color=TEXTO_SUAVE, size=12),
        hoverlabel=dict(bgcolor="#141418", bordercolor=REJILLA,
                        font=dict(color=TEXTO, size=12)),
    )
    fig.update_yaxes(title_font_size=11, row=2, col=1)
    fig.update_yaxes(title_font_size=11, row=3, col=1)
    # Rejilla discreta: se ve lo justo para situar un precio y no compite con las velas.
    fig.update_yaxes(gridcolor=REJILLA, zeroline=False, showline=False,
                     tickfont=dict(color=TEXTO_SUAVE, size=11))
    fig.update_xaxes(gridcolor=REJILLA, zeroline=False, showline=False,
                     tickfont=dict(color=TEXTO_SUAVE, size=11),
                     showspikes=True, spikemode="across", spikethickness=1,
                     spikecolor=TEXTO_SUAVE)
    if horario_de_bolsa and not _hay_velas_en_fin_de_semana(d):
        fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    return fig


def _en_hora_de_bolsa(d: pd.DataFrame) -> pd.DataFrame:
    """El índice, de UTC a hora de Nueva York, y sin zona para que el eje salga limpio."""
    if not isinstance(d.index, pd.DatetimeIndex):
        return d
    idx = d.index if d.index.tz is not None else d.index.tz_localize("UTC")
    return d.set_axis(idx.tz_convert(ZONA_BOLSA).tz_localize(None))


def _hay_velas_en_fin_de_semana(d: pd.DataFrame) -> bool:
    """¿Alguna vela cae en sábado o domingo?

    El corte sábado-lunes también taparía lo que se negocie el viernes por la noche, porque
    el after-hours de Nueva York llega a la madrugada del sábado en UTC. Antes de esconder
    nada se mira si hay algo que esconder: si lo hay, se deja el hueco.
    """
    if not isinstance(d.index, pd.DatetimeIndex) or d.empty:
        return False
    return bool((d.index.day_of_week >= 5).any())
