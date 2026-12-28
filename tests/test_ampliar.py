"""Ampliar las capturas pequeñas antes de mandarlas.

El fallo que esto arregla: una página entera del Wall Street Journal le llega a Axel por
WhatsApp a 473x1024 píxeles, un periódico de formato sábana aplastado en 473 píxeles de
ancho. A ese tamaño el modelo devuelve lista vacía, que en pantalla se lee igual que «hoy no
hay nada que operar». Medido con esa página real: sin ampliar 0 activos, a 2400 de lado
largo 6 (Icahn Enterprises, CVR Energy, Caesars, Netflix, Xerox y Microsoft).
"""
import io

import pytest
from PIL import Image

import llm


def _jpeg(ancho: int, alto: int) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (ancho, alto), "white").save(buf, "JPEG")
    return buf.getvalue()


def _medir(datos: bytes) -> tuple[int, int]:
    with Image.open(io.BytesIO(datos)) as im:
        return im.width, im.height


def test_una_captura_pequena_se_amplia():
    ancho, alto = _medir(llm.ampliar_si_hace_falta(_jpeg(473, 1024)))
    assert max(ancho, alto) == llm.LADO_LARGO_OBJETIVO
    assert abs(ancho / alto - 473 / 1024) < 0.01, "la proporción se deforma"


def test_una_captura_que_ya_es_grande_no_se_toca():
    """Reducirla perdería justo lo que hace falta. Esto solo amplía."""
    grande = _jpeg(3000, 2000)
    assert llm.ampliar_si_hace_falta(grande) is grande


def test_justo_en_el_objetivo_no_se_toca():
    exacta = _jpeg(llm.LADO_LARGO_OBJETIVO, 800)
    assert llm.ampliar_si_hace_falta(exacta) is exacta


@pytest.mark.parametrize("basura", [b"", b"no soy una imagen", b"\xff\xd8\xff roto"])
def test_una_imagen_rota_se_devuelve_tal_cual_y_no_revienta(basura):
    """Que una captura no se lea bien es malo; que tumbe el análisis entero es peor."""
    assert llm.ampliar_si_hace_falta(basura) is basura


def test_ampliar_no_se_salta_el_tope_de_peso(monkeypatch):
    """El tope protege la llamada. Ampliar no puede ser la puerta de atrás."""
    monkeypatch.setattr(llm, "MAXIMO_POR_IMAGEN", 1024)   # 1 KB: nada ampliado cabe
    pequena = _jpeg(400, 900)
    assert llm.ampliar_si_hace_falta(pequena) is pequena


def test_el_camino_real_de_la_app_amplia(monkeypatch):
    """No basta con que la función exista: tiene que estar enchufada donde se manda."""
    listas, _ = llm.preparar_imagenes([_jpeg(473, 1024)])
    assert max(_medir(listas[0])) == llm.LADO_LARGO_OBJETIVO


def test_la_pagina_del_wsj_de_axel_se_amplia():
    """La imagen real que destapó el fallo, si está en el PC de Axel."""
    import pathlib
    p = pathlib.Path(r"C:\Users\Axel Cisnero\Downloads\Paquetes\Noticias\Lunes"
                     r"\WhatsApp Image 2026-12-14 at 6.37.53 AM (3).jpeg")
    if not p.exists():
        pytest.skip("las noticias de Axel no están en esta máquina (ni en la CI)")
    antes = p.read_bytes()
    assert _medir(antes) == (473, 1024), "la imagen de referencia cambió"
    listas, _ = llm.preparar_imagenes([antes])
    assert max(_medir(listas[0])) == llm.LADO_LARGO_OBJETIVO


def test_una_miniatura_no_se_amplia():
    """Un icono de 4x4 no esconde ninguna página de periódico.

    Sin este suelo, un PNG de 76 bytes se convertía en una imagen de 2400x2400: tokens
    gastados en píxeles inventados. Lo destapó la suite del chat, no yo.
    """
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "white").save(buf, "PNG")
    diminuta = buf.getvalue()
    assert llm.ampliar_si_hace_falta(diminuta) is diminuta


def test_el_formato_de_lo_que_no_se_toca_se_conserva():
    """Un PNG que no se amplía sigue siendo PNG: el chat declara el tipo al mandarlo."""
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "white").save(buf, "PNG")
    assert llm.formato_de(llm.ampliar_si_hace_falta(buf.getvalue())) == "png"


def test_las_veinticinco_capturas_de_una_manana_siguen_cabiendo():
    """Regresión cara: ampliar con calidad 92 pasaba del tope total y tiraba una captura.

    Arreglar que se lean los periódicos no puede traer de vuelta el problema de perder
    capturas. Con calidad 80 caben las 25 con margen.
    """
    lote = [_jpeg(473, 1024) for _ in range(llm.MAXIMO_IMAGENES)]
    listas, aviso = llm.preparar_imagenes(lote)
    assert len(listas) == llm.MAXIMO_IMAGENES, f"se perdió alguna: {aviso}"
    assert sum(len(b) for b in listas) <= llm.MAXIMO_TOTAL
