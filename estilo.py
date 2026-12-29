"""Cómo se ve Kanalo: el tema negro y azul, en un solo sitio.

Axel pidió el 11-12-2026 una pantalla moderna, minimalista y futurista, en negro y dorado y
sin emojis, y el 28-12-2026 cambió el acento a azul, en toda la app y no solo en la pantalla
de bienvenida: dos acentos distintos se ven como dos aplicaciones pegadas. Se proyecta en un
salón, así que esto está pensado para una pantalla grande y lavada por un proyector, no para
un monitor a 40 cm: letra base algo mayor, texto claro sobre fondo oscuro y el azul base
reservado para rellenos y bordes, nunca para texto pequeño sobre negro (para eso está el azul
claro, que sí contrasta).

Los dos azules se eligieron midiendo el contraste, no a ojo, y los dos MEJORAN al color al que
sustituyen: 9,8 contra 8,7 el base sobre negro, y 12,4 contra 11,3 el claro sobre el fondo. Si
algún día se vuelven a cambiar, se vuelve a medir: el botón principal lleva texto negro encima,
y un azul más oscuro lo dejaría ilegible.

**Dónde vive cada cosa.** Lo que Streamlit sabe hacer por tema va en `.streamlit/config.toml`
(colores, bordes, radios, tipografía, tamaños de los títulos), porque así lo aplica él mismo a
todos sus widgets, incluidos los que el CSS no alcanza. Aquí queda solo lo que el tema no
cubre: el banner del veredicto, las tarjetas de las métricas y un poco de aire. Cuanto menos
CSS, menos se rompe al subir de versión.

**Con qué límites de Streamlit 1.67 se chocó** (anotado para que no se intente a ciegas):

- `st.container(border=True)` ya no expone `data-testid="stVerticalBlockBorderWrapper"`, así
  que las tarjetas con borde se quedan con el borde del tema (`borderColor`) y no llevan
  fondo propio. Darles fondo exigiría adivinar la clase que genera Emotion, que cambia con
  cada versión.
- Los avisos (`st.error`, `st.warning`, `st.success`, `st.info`) se tiñen por tema
  (`redColor`, `orangeColor`, `greenColor`, `blueColor`) y no por CSS: cada tipo usa una clase
  distinta y acertarlas a ciegas es justo el CSS que se rompe solo.
- En el VPS, `/opt/trader/conf` se monta encima de `/app/.streamlit`, así que el `config.toml`
  del repo NO llega al contenedor. El tema va además en las banderas `--theme.*` del
  `Dockerfile`, y `tests/test_estilo.py` comprueba que los tres sitios dicen lo mismo.

Los colores de las velas NO están aquí: viven en `chart.py`, verde para la subida y rojo para
la bajada, y ahí se quedan. El azul es el acento de la marca, no el color de «todo va bien».
"""
from __future__ import annotations

import html

import streamlit as st

#: La paleta, y el único sitio donde se escriben estos códigos.
#:
#: `config.toml` y las banderas del `Dockerfile` repiten los valores porque Streamlit los
#: necesita antes de importar nada de Python; el test se encarga de que no se desincronicen.
PALETA = {
    "fondo": "#0B0B0D",            # negro casi puro
    "superficie": "#141418",       # tarjetas y barra lateral
    "borde": "#2A2A31",            # bordes y separadores
    "texto": "#EDEDEF",            # texto principal
    "texto_suave": "#9A9AA3",      # texto secundario
    # Las claves se llaman «acento» y no «azul» por lo mismo que antes no se llamaban
    # «amarillo»: ya cambiaron de color una vez, el 28-12-2026, y una clave con el nombre del
    # color dentro es una mentira esperando al siguiente que la lea.
    "acento": "#38BDF8",           # acento: rellenos, bordes, botón principal
    "acento_claro": "#93D5FF",     # hover, realces y cualquier texto del acento
}

#: Los colores con significado. Rojo y verde siguen queriendo decir lo de siempre: un veto,
#: una pérdida o un «no operar» no se pintan del color de la marca porque combine.
SEMANTICOS = {
    "verde": "#2EBE82",
    "rojo": "#E5484D",
    "ambar": "#F08A3C",            # el «dudoso»: naranja de verdad, que con el azul ya no se confunde
    "gris": "#9A9AA3",
}

#: La tipografía. Se aplica por tema (`theme.font`), no por CSS, así que aquí está escrita
#: para que el test compruebe que `config.toml` y el `Dockerfile` dicen exactamente esto.
#:
#: Es una lista con alternativas en vez de una fuente descargada: la app corre en un VPS
#: detrás de un proxy y el día de la presentación no puede depender de que Google Fonts
#: responda. En el PC de Axel (Windows 11) la primera que existe es Segoe UI Variable, que es
#: la sans geométrica que se buscaba.
TIPOGRAFIA = ("Inter, 'Segoe UI Variable Text', 'Segoe UI', 'Helvetica Neue', "
              "Arial, system-ui, sans-serif")

_CSS = """
<style>
/* Este bloque de estilos es un elemento más de la página y dejaría un hueco en blanco arriba.
   Si el navegador no entendiera `:has()`, lo único que pasa es que el hueco se queda. */
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] style) { display: none; }

/* ---------- Aire. Lo que hace que algo se vea caro es el espacio, no los adornos. ---------- */
[data-testid="stMainBlockContainer"] { padding-bottom: 4rem; }
[data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding-top: .5rem; }
[data-testid="stHeader"] { background: transparent; }

/* El botón «Deploy» de Streamlit no dice nada a Axel y sale en la proyección. */
[data-testid="stAppDeployButton"] { display: none; }

/* ---------- Títulos: la jerarquía es de tamaño y peso, no de color. ---------- */
h1, h2, h3, h4 { letter-spacing: -.015em; }
h1 { font-weight: 650; }

/* ---------- El botón principal: azul de relleno y texto negro encima. ---------- */
/* Dorado sobre negro como TEXTO se lava en un proyector; como fondo, con el texto oscuro,
   aguanta. */
[data-testid^="stBaseButton-primary"] {
    background: %(acento)s;
    border-color: %(acento)s;
    color: %(fondo)s;
    font-weight: 600;
    letter-spacing: .01em;
}
[data-testid^="stBaseButton-primary"]:hover:not(:disabled) {
    background: %(acento_claro)s;
    border-color: %(acento_claro)s;
    color: %(fondo)s;
}

/* ---------- Métricas: cada número en su tarjeta, para que se lean de lejos. ---------- */
[data-testid="stMetric"] {
    background: %(superficie)s;
    border: 1px solid %(borde)s;
    border-radius: .5rem;
    padding: .9rem 1rem;
}
[data-testid="stMetricLabel"] p {
    color: %(texto_suave)s;
    font-size: .85rem;
    letter-spacing: .04em;
    text-transform: uppercase;
}

/* Las cuatro tarjetas del resultado, TODAS IGUAL DE ALTAS.
 *
 * Axel, 29-12-2026: «ves los cuadros estan disparejos».
 *
 * Stop loss y Objetivo llevan debajo la etiqueta de cuánto pierdes o ganas; Compra a y
 * Cantidad no. Sin esto, dos tarjetas quedan más altas que las otras dos y la fila parece
 * rota. La columna ya ocupa todo el alto (la fila es flex), lo que faltaba era que la
 * tarjeta de dentro se estirara hasta llenarla.
 *
 * Es el mismo arreglo que el de las tarjetas de la bienvenida, y por el mismo motivo. */
[data-testid="stColumn"]:has([data-testid="stMetric"]) { display: flex; flex-direction: column; }
[data-testid="stColumn"]:has([data-testid="stMetric"]) > div,
[data-testid="stColumn"]:has([data-testid="stMetric"]) [data-testid="stVerticalBlock"],
[data-testid="stColumn"]:has([data-testid="stElementContainer"]) > div > [data-testid="stElementContainer"]:has([data-testid="stMetric"]) {
    flex: 1; display: flex; flex-direction: column;
}
[data-testid="stMetric"] { flex: 1; }

/* ---------- Pestañas: la activa ya la subraya el color principal; solo se agranda. ---------- */
[data-testid="stTabs"] button[role="tab"] p { font-size: 1.05rem; }

/* ---------- El veredicto ---------- */
/* Lo que antes marcaba un emoji: barra lateral de color, punto y título grande. En una
   pantalla proyectada esto es lo que se lee desde el fondo del salón. */
.jt-veredicto {
    display: flex;
    gap: .9rem;
    align-items: flex-start;
    background: %(superficie)s;
    border: 1px solid %(borde)s;
    border-left: 6px solid var(--jt-tono);
    border-radius: .6rem;
    padding: 1.1rem 1.4rem;
    margin: .2rem 0 1.2rem 0;
}
.jt-veredicto .jt-punto {
    flex: 0 0 auto;
    width: .8rem;
    height: .8rem;
    margin-top: .65rem;
    border-radius: 50%%;
    background: var(--jt-tono);
}
.jt-veredicto .jt-titulo {
    color: %(texto)s;
    font-size: 2.1rem;
    font-weight: 650;
    line-height: 1.15;
    letter-spacing: -.02em;
}
.jt-veredicto .jt-detalle {
    color: %(texto_suave)s;
    font-size: 1.02rem;
    line-height: 1.5;
    margin-top: .35rem;
}
/* ---------- La marca, arriba de la barra lateral ---------- */
.jt-marca {
    font-size: 1.15rem;
    font-weight: 600;
    letter-spacing: .28em;
    text-transform: uppercase;
    color: %(acento_claro)s;
    padding-bottom: .55rem;
    border-bottom: 1px solid %(borde)s;
    margin-bottom: .2rem;
}

/* ---------- La bienvenida y cómo aparecen las cosas. ----------
   Axel pidió el 28-12-2026 que «las ventanas aparezcan de una forma suave, estilizada y
   moderna». Con un límite que no se negocia: NADA puede retrasar poder leer ni poder
   pulsar. Una animación que te hace esperar medio segundo delante de alguien a quien le
   estás enseñando la app es peor que no tener ninguna.

   Por eso son 280 ms, el escalonado de las tarjetas son 60 ms y nada empieza con retraso
   sobre el contenido principal. Y quien tenga activado «reducir movimiento» en su sistema
   no ve ninguna: eso no es un extra, hay gente a la que el movimiento le marea. */
@keyframes jt-entrar {
    from { opacity: 0; transform: translateY(8px); }
    to   { opacity: 1; transform: none; }
}

/* `.st-key-bienvenida` es la clase que pone Streamlit al contenedor creado con
   `st.container(key="bienvenida")`. Es la forma de agarrar un bloque entero desde el CSS:
   un <div> abierto a mano en un `st.markdown` no envuelve lo que viene después. */
.st-key-bienvenida { animation: jt-entrar .42s cubic-bezier(.2,.7,.3,1) both; }
.st-key-bienvenida [data-testid="stColumn"]:nth-child(1) { animation: jt-entrar .42s .08s cubic-bezier(.2,.7,.3,1) both; }
.st-key-bienvenida [data-testid="stColumn"]:nth-child(2) { animation: jt-entrar .42s .16s cubic-bezier(.2,.7,.3,1) both; }

/* LAS DOS TARJETAS, DEL MISMO TAMAÑO.
   Axel, 29-12-2026: «diferencias en los cuadros uno mas grande que otro».
   Tenía razón y la causa es tonta: la descripción de la izquierda ocupa una línea y la de
   la derecha dos, así que la caja crecía con el texto y los botones quedaban a distinta
   altura. Dos opciones que valen lo mismo no pueden verse como si una fuera más que la
   otra; el tamaño comunica, aunque nadie lo lea.
   Se arregla estirando la columna y empujando el botón al fondo, no recortando el texto. */
/* OJO con los selectores: la caja con borde que se ve es `stVerticalBlock`, NO
   `stVerticalBlockBorderWrapper`, que es lo que puse primero y no existe en esta versión
   de Streamlit. El CSS cargaba y no hacía nada. Se vio midiendo las alturas en el
   navegador, no leyendo el archivo: con `data-testid` hay que comprobar, no suponer. */
.st-key-bienvenida [data-testid="stColumn"] { display: flex; }
.st-key-bienvenida [data-testid="stColumn"] > div,
.st-key-bienvenida [data-testid="stLayoutWrapper"] {
    flex: 1;
    display: flex;
    flex-direction: column;
}
.st-key-bienvenida [data-testid="stColumn"] [data-testid="stVerticalBlock"] {
    flex: 1;
    display: flex;
    flex-direction: column;
    border-radius: 14px;
    transition: border-color .25s ease, transform .25s cubic-bezier(.2,.7,.3,1),
                box-shadow .25s ease;
}
.st-key-bienvenida [data-testid="stColumn"] [data-testid="stVerticalBlock"]:hover {
    border-color: %(acento)s;
    transform: translateY(-3px);
    box-shadow: 0 10px 30px -12px rgba(56,189,248,.45);
}
/* El botón al fondo de su tarjeta: así los dos quedan alineados aunque el texto de arriba
   mida distinto. `margin-top: auto` se come el hueco sobrante, sea el que sea. */
/* El `margin-top: auto` va en el ENVOLTORIO del botón, no en el botón: el botón vive
   dentro de un `stElementContainer` y es ese el que reparte el hueco sobrante. Puesto en el
   botón no hacía nada, y las tarjetas medían lo mismo con los botones a distinta altura,
   que se nota igual. */
.st-key-bienvenida [data-testid="stColumn"] [data-testid="stVerticalBlock"]
    > [data-testid="stElementContainer"]:last-child { margin-top: auto; padding-top: .6rem; }

/* MOVIMIENTO EN EL RESTO DE LA APP.
   Axel, 29-12-2026: «las transiciones no son suaves ni como futuristas». También tenía
   razón: yo solo había animado la bienvenida, así que todo lo demás (cambiar de pestaña,
   cambiar de modo, que aparezca el resultado) saltaba de golpe.
   Nada de esto retrasa poder leer: son transiciones de estado, no esperas. */
.stTabs [data-baseweb="tab"] {
    transition: color .22s ease, border-color .22s ease, background-color .22s ease;
}
.stTabs [data-baseweb="tab-panel"] { animation: jt-entrar .34s cubic-bezier(.2,.7,.3,1) both; }
.stButton > button {
    transition: transform .18s cubic-bezier(.2,.7,.3,1), box-shadow .22s ease,
                background-color .22s ease, border-color .22s ease, color .22s ease;
}
.stButton > button:hover { transform: translateY(-1px); }
.stButton > button:active { transform: translateY(0); }
[data-testid="stMetric"], [data-testid="stExpander"] {
    transition: border-color .25s ease, background-color .25s ease;
}

.jt-bienvenida {
    font-size: 2.6rem;
    font-weight: 600;
    letter-spacing: -.01em;
    color: %(texto)s;
    margin: 1.2rem 0 .4rem;
}

.jt-bienvenida-sub {
    font-size: 1.05rem;
    color: %(texto_suave)s;
    max-width: 48rem;
    line-height: 1.55;
}

@media (prefers-reduced-motion: reduce) {
    .st-key-bienvenida,
    .st-key-bienvenida [data-testid="stColumn"]:nth-child(1),
    .st-key-bienvenida [data-testid="stColumn"]:nth-child(2),
    .stTabs [data-baseweb="tab-panel"],
    .jt-aparece,
    .jt-pregunta,
    .jt-pregunta ~ div,
    .jt-contestado { animation: none; }
    /* Y tampoco se mueve nada al pasar el ratón: hay gente a la que el movimiento marea,
       y eso pesa más que el efecto. */
    .st-key-bienvenida [data-testid="stColumn"] [data-testid="stVerticalBlock"],
    .st-key-bienvenida [data-testid="stColumn"] [data-testid="stVerticalBlock"]:hover,
    .stButton > button, .stButton > button:hover {
        transition: none;
        transform: none;
    }
}

/* Para el resultado del análisis: aparece en vez de dar un salto. */
.jt-aparece { animation: jt-entrar .38s cubic-bezier(.2,.7,.3,1) both; }

/* ---- EL FORMULARIO DE UNA PREGUNTA A LA VEZ ----
   Axel, 29-12-2026: «al responder, esa pregunta se desvanece o desliza suavemente hacia
   arriba y aparece la siguiente», y «un diseño futurista y suavizado con animaciones de
   desaparicion y aparicion modernas».

   Lo que hay que saber de esto, porque condiciona el resultado: en Streamlit NO se puede
   animar la salida de un elemento. Cuando se recarga el script, el que se va sencillamente
   ya no está, y no hay nada a lo que agarrar una animación.

   Así que la desaparición se cuenta desde el otro lado. La pregunta contestada no se borra:
   se convierte en esta línea compacta, que ENTRA subiendo desde donde estaba la pregunta
   (translateY positivo, o sea desde abajo) y se asienta. La siguiente llega después,
   desenfocándose de menos a más. El ojo lo lee como «la de arriba se recogió y entró la
   otra», que es el efecto que se buscaba, aunque por dentro no sea un borrado animado.

   El desenfoque es lo que da el aire moderno: un movimiento limpio sin blur parece una
   diapositiva, y con blur parece que la interfaz está enfocando. */
@keyframes jt-llega {
    from { opacity: 0; transform: translateY(16px) scale(.99); filter: blur(5px); }
    to   { opacity: 1; transform: none; filter: blur(0); }
}

@keyframes jt-sube {
    from { opacity: 0; transform: translateY(22px); filter: blur(3px); }
    to   { opacity: 1; transform: none; filter: blur(0); }
}

.jt-pregunta {
    font-size: 1.55rem;
    font-weight: 600;
    letter-spacing: -.01em;
    color: %(texto)s;
    margin: .6rem 0 .1rem;
    animation: jt-llega .44s .06s cubic-bezier(.2,.75,.25,1) both;
}

/* La pregunta contestada: una línea, con la barra del acento a la izquierda para que se
   vea que es algo ya resuelto y no un campo más que rellenar. */
.jt-contestado {
    display: flex;
    gap: .55rem;
    align-items: baseline;
    padding: .5rem .8rem;
    border: 1px solid %(borde)s;
    border-left: 2px solid %(acento)s;
    border-radius: 10px;
    background: %(superficie)s;
    color: %(texto_suave)s;
    font-size: .95rem;
    animation: jt-sube .4s cubic-bezier(.2,.75,.25,1) both;
}
.jt-contestado strong { color: %(texto)s; font-weight: 600; }

/* Lo que viene DESPUÉS de la pregunta (los campos, el botón) entra detrás de ella, no a la
   vez: si todo aparece junto no se lee como una secuencia, se lee como un parpadeo. */
.jt-pregunta ~ div { animation: jt-llega .42s .12s cubic-bezier(.2,.75,.25,1) both; }


.jt-tono-verde { --jt-tono: %(verde)s; }
.jt-tono-rojo  { --jt-tono: %(rojo)s; }
.jt-tono-ambar { --jt-tono: %(ambar)s; }
.jt-tono-gris  { --jt-tono: %(gris)s; }
</style>
"""


def css() -> str:
    """El bloque de estilos, con la paleta ya sustituida. Separado para poder probarlo."""
    return _CSS % {**PALETA, **SEMANTICOS}


def aplicar() -> None:
    """Pone el tema. Se llama una sola vez, al principio de `app.py`.

    Va antes del login a propósito: la pantalla de «Entrar con Google» también es Kanalo,
    y es la primera que se ve el día de la presentación.
    """
    st.markdown(css(), unsafe_allow_html=True)


def marca() -> None:
    """El nombre de la app, arriba de la barra lateral.

    En el azul claro y no en el base: es texto, y el azul base sobre negro es lo primero que
    se lava en un proyector.
    """
    st.markdown('<div class="jt-marca">Kanalo</div>', unsafe_allow_html=True)


def veredicto(titulo: str, tono: str, detalle: str = "") -> None:
    """El bloque grande que dice en qué quedó el análisis.

    Sustituye al emoji que llevaba delante cada veredicto: la barra lateral y el punto cargan
    el significado (verde, rojo, naranja o gris), y el título carga la legibilidad. Quitar el
    emoji y dejar el hueco habría sido peor.

    Solo recibe textos del programa. Aun así se escapan: esto se pinta con HTML, y un día
    alguien pasará por aquí algo que escribió Axel.
    """
    clase = f"jt-tono-{tono if tono in SEMANTICOS else 'gris'}"
    detalle_html = (f'<div class="jt-detalle">{html.escape(detalle)}</div>' if detalle else "")
    st.markdown(
        f'<div class="jt-veredicto {clase}"><span class="jt-punto"></span>'
        f'<div><div class="jt-titulo">{html.escape(titulo)}</div>{detalle_html}</div></div>',
        unsafe_allow_html=True)


def insignia(ok: bool) -> str:
    """La marca de «se cumple» o «no se cumple», para una línea de markdown.

    Eran un emoji de visto y otro de cruz. Ahora son insignias de Streamlit: llevan la palabra
    escrita además del color, así que siguen diciendo lo mismo aunque el proyector lave el verde.
    """
    return ":green-badge[Cumple]" if ok else ":red-badge[Falta]"
