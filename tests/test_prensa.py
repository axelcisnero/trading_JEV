"""Las fuentes de noticias.

Lo que se prueba aquí es sobre todo una cosa: que nadie decida de qué activo habla una
noticia salvo quien ya sabe hacerlo. El issue #72 nació de que pedirle a Alpaca noticias de
`BTC` devuelve una minera de oro, y eso habría entrado en una decisión sobre Bitcoin sin dar
un solo error.
"""
import io
import urllib.error
from unittest.mock import patch

import pytest

import prensa.alpaca as na
import prensa.base as nb
import prensa.cripto as nc

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <item>
    <title>Dogecoin sube un 5&#37; tras los flujos del contado</title>
    <description>&lt;p&gt;El &lt;b&gt;precio&lt;/b&gt; reaccion&#243;.&lt;/p&gt;</description>
    <link>https://ejemplo/1</link>
    <pubDate>Mon, 28 Dec 2026 14:17:03 +0000</pubDate>
  </item>
  <item>
    <title>Sin fecha ni resumen</title>
    <link>https://ejemplo/2</link>
  </item>
  <item><title></title></item>
</channel></rss>"""


def _responder(contenido: bytes):
    class R:
        def read(self): return contenido
        def __enter__(self): return self
        def __exit__(self, *a): return False
    return R()


# ---------------------------------------------------------------- la colisión peligrosa

@pytest.mark.parametrize("simbolo", ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BTC", "ETH", "SOL"])
def test_un_simbolo_de_cripto_nunca_se_le_pide_a_alpaca(simbolo):
    """La prueba que impide meter una minera de oro en una decisión sobre Bitcoin.

    `BTC` en Alpaca es London BTC Company Limited (oro y plata), `ETH` es Eurotech y `SOL`
    es una gasística italiana. Comprobado contra la API real el 28-12-2026. Traducir
    `BTCUSDT` a `BTC` para pedir noticias es el fallo que esto fija, y sería silencioso.
    """
    assert na.es_cripto(simbolo)


@pytest.mark.parametrize("simbolo", ["AAPL", "NVDA", "SPY", "QQQ", "BRK.B"])
def test_una_accion_de_verdad_si_se_le_pide(simbolo):
    assert not na.es_cripto(simbolo)


def test_pedirle_solo_cripto_a_alpaca_se_dice_claro_y_no_sale_a_la_red():
    with patch("markets.alpaca._get") as falso:
        t = na.AlpacaNoticias().traer(simbolos=("BTCUSDT", "ETHUSDT"))
    falso.assert_not_called()
    assert t.error and "acciones" in t.error


# ---------------------------------------------------------------- quién pone los símbolos

def test_la_fuente_de_cripto_no_pone_ningun_simbolo():
    """A propósito: traducir «Dogecoin» a DOGEUSDT es trabajo de `explorador`, que ya lo hace.

    Si esto pusiera símbolos habría dos sitios decidiendo de qué activo habla cada noticia, y
    antes o después se contradirían.
    """
    with patch("urllib.request.urlopen", return_value=_responder(RSS)):
        t = nc.CriptoRSS("Prueba", "https://ejemplo/rss").traer()
    assert t.noticias
    assert all(n.simbolos == () for n in t.noticias)


def test_alpaca_conserva_los_simbolos_que_puso_el_proveedor():
    """Estos sí valen: los pone quien publica la noticia, no una traducción nuestra."""
    with patch("markets.alpaca._get", return_value={"news": [
            {"headline": "Nvidia presenta resultados", "summary": "x",
             "symbols": ["NVDA"], "created_at": "2026-12-28T14:35:00Z"}]}):
        t = na.AlpacaNoticias().traer()
    assert t.noticias[0].simbolos == ("NVDA",)


# ---------------------------------------------------------------- fallar sin mentir

def test_no_poder_preguntar_no_es_lo_mismo_que_no_hay_noticias():
    """La misma regla que ya tiene `seguimiento.py`, y por el mismo motivo."""
    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("sin red")):
        caida = nc.CriptoRSS("Prueba", "https://ejemplo/rss").traer()
    with patch("urllib.request.urlopen", return_value=_responder(
            b"<rss><channel></channel></rss>")):
        vacia = nc.CriptoRSS("Prueba", "https://ejemplo/rss").traer()

    assert caida.error and not caida.hubo_respuesta
    assert not vacia.error and vacia.hubo_respuesta
    _, avisos_caida = nb.juntar([caida])
    _, avisos_vacia = nb.juntar([vacia])
    assert "No pude leer" in avisos_caida[0]
    assert "no traía nada" in avisos_vacia[0]


def test_una_fuente_caida_no_se_lleva_por_delante_las_demas():
    buena = nb.Tanda(fuente="Buena", noticias=[nb.Noticia(titular="algo pasó")])
    rota = nb.Tanda(fuente="Rota", error="sin red")
    texto, avisos = nb.juntar([rota, buena])
    assert "algo pasó" in texto
    assert any("Rota" in a for a in avisos)


def test_una_respuesta_que_no_es_rss_se_cuenta_como_fallo():
    with patch("urllib.request.urlopen", return_value=_responder(b"<html>no soy rss")):
        t = nc.CriptoRSS("Prueba", "https://ejemplo/rss").traer()
    assert t.error and not t.noticias


# ---------------------------------------------------------------- la limpieza del texto

def test_el_rss_llega_sin_html_y_sin_entidades():
    with patch("urllib.request.urlopen", return_value=_responder(RSS)):
        t = nc.CriptoRSS("Prueba", "https://ejemplo/rss").traer()
    primera = t.noticias[0]
    assert "<b>" not in primera.resumen and "&lt;" not in primera.resumen
    assert "reaccionó" in primera.resumen
    assert "5%" in primera.titular


def test_una_noticia_sin_titular_no_entra():
    with patch("urllib.request.urlopen", return_value=_responder(RSS)):
        t = nc.CriptoRSS("Prueba", "https://ejemplo/rss").traer()
    assert len(t.noticias) == 2, "la del titular vacío tenía que caerse"
    assert t.noticias[1].cuando is None, "sin pubDate no se inventa una fecha"


def test_el_texto_dice_de_que_fuente_y_de_que_hora_sale():
    with patch("urllib.request.urlopen", return_value=_responder(RSS)):
        t = nc.CriptoRSS("Cointelegraph", "https://ejemplo/rss").traer()
    texto = t.como_texto()
    assert "Cointelegraph" in texto and "28-12 14:17" in texto


# ---------------------------------------------------------------- el reparto

def test_las_noticias_no_saben_nada_de_decidir():
    """Producen texto y se apartan. Si esto importara `decision`, habría dos sitios decidiendo."""
    import pathlib
    for f in pathlib.Path("prensa").glob("*.py"):
        fuente = f.read_text(encoding="utf-8")
        assert "import decision" not in fuente, f"{f.name} no puede decidir"
        assert "import jev" not in fuente, f"{f.name} no puede preguntarle a Jev"


def test_la_carpeta_privada_de_noticias_sigue_fuera_de_git():
    """`noticias/` es donde Axel guarda las suyas, y este repo es PÚBLICO desde el 16-12.

    El paquete se llama `prensa/` precisamente por esto. Al escribirlo se creó dentro de
    `noticias/`, que ya tenía sus carpetas (Lunes, Martes, Viernes, Sabado), y `git status`
    no enseñaba los archivos nuevos. La salida fácil habría sido quitar la regla del
    .gitignore para poder subir el código: eso habría subido también sus noticias.

    Si alguien vuelve a necesitar que `noticias/` se suba, que mueva antes lo de Axel.
    """
    import pathlib
    lineas = pathlib.Path(".gitignore").read_text(encoding="utf-8").splitlines()
    assert any(l.strip() == "noticias/" for l in lineas), (
        "se quitó `noticias/` del .gitignore: ahí viven las noticias privadas de Axel")
