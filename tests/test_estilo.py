"""El tema negro y azul (issue #34, azul desde el #87).

Aquí no se comprueba que algo «se vea bonito», que es cosa de mirarlo. Se comprueba lo que un
cambio de estilo puede romper en silencio:

- que la paleta sea la que pidió Axel y esté escrita en un solo sitio;
- que los TRES sitios donde Streamlit necesita los colores digan lo mismo (`estilo.py`,
  `.streamlit/config.toml` y las banderas del `Dockerfile`), porque en el VPS el `config.toml`
  del repo queda tapado por un montaje y es fácil arreglar uno y olvidar los otros;
- que cada veredicto siga teniendo una marca de color, que es lo que sustituyó a los emojis:
  un veredicto sin marca no se lee desde el fondo de un salón;
- que no hayan vuelto los emojis a la pantalla.
"""
import pathlib
import re
import tomllib

import pytest

import estilo

RAIZ = pathlib.Path(__file__).resolve().parent.parent
CONFIG = RAIZ / ".streamlit" / "config.toml"
DOCKERFILE = (RAIZ / "Dockerfile").read_text(encoding="utf-8")

#: Los bloques donde viven los emojis. Las flechas (→) quedan fuera a propósito: no son
#: emojis y los pasos de la orden las usan («Binance → Trade → Spot»).
EMOJI = re.compile("[\U0001f000-\U0001faff⌀-⏿☀-➿⬀-⯿️]")

#: Lo que se ve en pantalla. `check_jev.py` no está: es una herramienta de consola, no la app.
PANTALLA = ["app.py", "estilo.py", "chart.py", "dashboard.py", "chat.py", "auth.py", "GUIA.md"]

#: Cómo se llama cada color de la paleta en el tema de Streamlit.
EQUIVALENCIAS = {
    "backgroundColor": "fondo",
    "secondaryBackgroundColor": "superficie",
    "borderColor": "borde",
    "textColor": "texto",
    "primaryColor": "acento",
    "linkColor": "acento_claro",
}


@pytest.fixture(scope="module")
def tema() -> dict:
    return tomllib.loads(CONFIG.read_text(encoding="utf-8"))["theme"]


def banderas_del_dockerfile() -> dict[str, str]:
    """Las banderas `--theme.*` del CMD, que son el tema que de verdad llega al VPS."""
    return dict(re.findall(r'"--theme\.([A-Za-z]+)=([^"]+)"', DOCKERFILE))


# ---------------- La paleta ----------------

def test_la_paleta_es_la_que_pidio_axel():
    """Si alguien «mejora» un color, que al menos sea a propósito."""
    assert estilo.PALETA == {
        "fondo": "#0B0B0D", "superficie": "#141418", "borde": "#2A2A31",
        "texto": "#EDEDEF", "texto_suave": "#9A9AA3",
        "acento": "#38BDF8", "acento_claro": "#93D5FF"}


def test_el_css_sale_con_la_paleta_sustituida():
    css = estilo.css()
    assert "%(" not in css, "quedó un marcador sin sustituir"
    for color in list(estilo.PALETA.values()) + list(estilo.SEMANTICOS.values()):
        assert color in css


# ---------------- Los tres sitios que tienen que decir lo mismo ----------------

def test_el_tema_de_streamlit_usa_la_paleta(tema):
    for opcion, nombre in EQUIVALENCIAS.items():
        assert tema[opcion].upper() == estilo.PALETA[nombre].upper(), opcion
    assert tema["base"] == "dark"


def test_la_tipografia_no_sale_a_internet_a_buscarse(tema):
    """Una fuente descargada es una dependencia de red el día de la presentación."""
    assert tema["font"] == estilo.TIPOGRAFIA
    assert "http" not in tema["font"], "eso descargaría la fuente al abrir la app"
    assert tema["font"].endswith("sans-serif"), "si no hay ninguna, que caiga en una sans"


def test_el_tema_del_dockerfile_dice_lo_mismo_que_el_config(tema):
    """En el VPS, /opt/trader/conf se monta encima de /app/.streamlit.

    O sea: el `config.toml` del repo NO llega al contenedor. El tema viaja en las banderas del
    CMD, y si alguien cambia un color en un sitio y no en el otro, la presentación sale con un
    tema distinto al que se probó en el PC.
    """
    banderas = banderas_del_dockerfile()
    assert banderas, "el Dockerfile se quedó sin tema: el VPS saldría con el tema claro"
    for opcion, valor in banderas.items():
        assert opcion in tema, f"--theme.{opcion} no está en config.toml"
        assert str(tema[opcion]).upper() == valor.upper(), opcion


@pytest.mark.parametrize("opcion", ["base", "primaryColor", "backgroundColor",
                                    "secondaryBackgroundColor", "textColor", "borderColor"])
def test_al_dockerfile_no_le_falta_ningun_color_esencial(opcion):
    assert opcion in banderas_del_dockerfile()


# ---------------- El veredicto, que es lo que sustituyó a los emojis ----------------

def test_cada_tono_del_veredicto_tiene_su_color_en_el_css():
    css = estilo.css()
    for tono, color in estilo.SEMANTICOS.items():
        assert f".jt-tono-{tono}" in css
        assert color in css


def test_los_tonos_que_usa_la_pantalla_existen():
    """Un veredicto con un tono inventado se quedaría sin barra de color, o sea sin marca."""
    fuente = (RAIZ / "app.py").read_text(encoding="utf-8")
    bloque = fuente.split("VEREDICTOS = {", 1)[1].split("\n}", 1)[0]
    tonos = set(re.findall(r'", "([a-z]+)",', bloque))
    assert tonos, "no encontré los tonos de los veredictos"
    assert tonos <= set(estilo.SEMANTICOS)


def test_un_tono_desconocido_no_deja_el_veredicto_sin_marca(monkeypatch):
    pintado = []
    monkeypatch.setattr(estilo.st, "markdown", lambda t, **k: pintado.append(t))
    estilo.veredicto("Algo pasó", "turquesa")
    assert "jt-tono-gris" in pintado[0], "sin color conocido, al menos el gris"


def test_el_veredicto_escapa_lo_que_pinta(monkeypatch):
    """Hoy solo recibe textos del programa, pero esto se pinta con HTML de verdad."""
    pintado = []
    monkeypatch.setattr(estilo.st, "markdown", lambda t, **k: pintado.append(t))
    estilo.veredicto("<script>alert(1)</script>", "verde", "<img src=x>")
    assert "<script>" not in pintado[0]
    assert "&lt;script&gt;" in pintado[0]
    assert "<img" not in pintado[0]


def test_el_veredicto_lleva_titulo_punto_y_barra(monkeypatch):
    pintado = []
    monkeypatch.setattr(estilo.st, "markdown", lambda t, **k: pintado.append(t))
    estilo.veredicto("Señal de compra", "verde", "porque sí")
    html = pintado[0]
    assert "Señal de compra" in html and "porque sí" in html
    assert "jt-punto" in html and "jt-tono-verde" in html


def test_la_insignia_dice_el_resultado_con_palabras_y_con_color():
    """Un proyector puede lavar el verde; la palabra escrita no se lava."""
    assert estilo.insignia(True) == ":green-badge[Cumple]"
    assert estilo.insignia(False) == ":red-badge[Falta]"


# ---------------- Sin emojis ----------------

@pytest.mark.parametrize("nombre", PANTALLA)
def test_no_hay_emojis_en_la_pantalla(nombre):
    """Axel los quiere fuera (11-12-2026). Lo que marcaban ahora lo marca el color."""
    texto = (RAIZ / nombre).read_text(encoding="utf-8")
    sobran = sorted({c for c in texto if EMOJI.match(c)})
    assert not sobran, f"{nombre} todavía lleva {sobran}"
