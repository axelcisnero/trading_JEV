"""El manual de uso que se enseña dentro de la app.

Lo que se prueba aquí no es el texto del manual, que puede cambiar cuando quiera, sino las dos
cosas que lo romperían sin que nadie se entere: que las capturas lleguen al iframe, y que una
instalación sin manual no tumbe la pantalla.
"""
import base64
import re

import pytest

import manual


# ---------------- Las capturas tienen que viajar dentro ----------------

def test_las_imagenes_se_incrustan_en_el_html(tmp_path):
    """Dentro del iframe de Streamlit, `img/foto.jpg` no apunta a ningún sitio.

    La página se sirve sin dirección propia, así que una ruta relativa deja un hueco. Si esto
    deja de funcionar, el manual sale con seis recuadros rotos y la pantalla no avisa.
    """
    (tmp_path / "img").mkdir()
    (tmp_path / "img" / "foto.jpg").write_bytes(b"\xff\xd8\xff\xe0 soy un jpeg")
    html = '<p><img src="img/foto.jpg" alt="x"></p>'

    salida = manual._incrustar(html, tmp_path)

    assert 'src="img/foto.jpg"' not in salida, "quedó una ruta relativa, que no carga"
    assert "data:image/jpeg;base64," in salida
    crudo = re.search(r'base64,([^"]+)"', salida).group(1)
    assert base64.b64decode(crudo) == b"\xff\xd8\xff\xe0 soy un jpeg", "los bytes no cuadran"


def test_una_imagen_que_no_existe_se_deja_como_estaba():
    """Mejor un hueco que una excepción: el manual se sigue leyendo."""
    html = '<img src="img/no-existe.jpg">'
    assert manual._incrustar(html, manual.RAIZ) == html


def test_no_toca_lo_que_ya_es_autosuficiente():
    html = '<img src="data:image/png;base64,AAAA"><img src="https://ejemplo.com/a.png">'
    assert manual._incrustar(html, manual.RAIZ) == html


def test_no_saca_archivos_de_fuera_de_la_carpeta_del_manual(tmp_path):
    """Un `../` en el HTML no puede convertirse en «mete aquí este archivo del disco».

    Hoy el HTML lo escribimos nosotros, así que no es una puerta abierta; es que el día que
    alguien genere esa página desde otro sitio, esta prueba ya está puesta.
    """
    secreto = tmp_path / "secreto.jpg"
    secreto.write_bytes(b"no deberia salir de aqui")
    manualito = tmp_path / "manual"
    manualito.mkdir()

    html = '<img src="../secreto.jpg">'
    salida = manual._incrustar(html, manualito)

    assert salida == html, "se coló un archivo de fuera de la carpeta"
    assert "base64" not in salida


# ---------------- Que falte no puede tumbar la pantalla ----------------

def test_sin_el_archivo_devuelve_none_en_vez_de_reventar(monkeypatch, tmp_path):
    monkeypatch.setattr(manual, "PAGINA", tmp_path / "no-esta.html")
    assert manual.html() is None


def test_cuantas_imagenes_no_falla_sin_carpeta(monkeypatch, tmp_path):
    monkeypatch.setattr(manual, "RAIZ", tmp_path / "ni-existe")
    assert manual.cuantas_imagenes() == 0


# ---------------- El manual de verdad, el que se publica ----------------

def test_el_manual_del_repo_se_lee_y_trae_sus_capturas():
    html = manual.html()
    assert html is not None, "falta docs/tutorial/index.html"
    assert manual.cuantas_imagenes() >= 6, "el manual se quedó sin capturas"
    assert 'src="img/' not in html, "quedó una ruta relativa sin incrustar"
    assert html.count('src="data:image') >= 6


def test_el_manual_no_sale_a_internet_a_buscar_nada():
    """Tiene que poder leerse sin conexión: en un salón la red falla justo cuando no debe."""
    html = manual.html()
    fuera = re.findall(r'(?:src|href)="(https?://[^"]+)"', html)
    assert not fuera, f"el manual carga cosas de internet: {fuera}"


@pytest.mark.parametrize("trozo", [
    "Cómo se usa",
    "Manual",
])
def test_el_manual_dice_lo_que_es(trozo):
    html = manual.html()
    assert trozo.lower() in html.lower()
