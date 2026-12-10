"""check_jev.py tiene que funcionar en cualquier consola.

Reventaba con UnicodeEncodeError en consolas cp1252, y lo peor es que reventaba *después* de
encontrar la clave: el traceback hacía pensar que la clave no estaba cuando sí estaba.
"""
import sys

import check_jev


class SalidaFalsa:
    def __init__(self, encoding):
        self.encoding = encoding


def test_con_una_consola_moderna_se_usa_el_simbolo(monkeypatch):
    monkeypatch.setattr(sys, "stdout", SalidaFalsa("utf-8"))
    assert check_jev.simbolo("✅", "OK:") == "✅"


def test_con_una_consola_antigua_se_usa_el_texto(monkeypatch):
    monkeypatch.setattr(sys, "stdout", SalidaFalsa("cp1252"))
    assert check_jev.simbolo("✅", "OK:") == "OK:"
    assert check_jev.simbolo("❌", "ERROR:") == "ERROR:"


def test_sin_encoding_declarado_no_revienta(monkeypatch):
    monkeypatch.setattr(sys, "stdout", SalidaFalsa(None))
    assert check_jev.simbolo("✅", "OK:") == "OK:"


def test_una_codificacion_inventada_tampoco_revienta(monkeypatch):
    monkeypatch.setattr(sys, "stdout", SalidaFalsa("no-existe-esta-codificacion"))
    assert check_jev.simbolo("✅", "OK:") == "OK:"


def test_el_texto_llano_es_ascii():
    """Si el repuesto tampoco fuera imprimible, no habría arreglado nada."""
    for llano in ("OK:", "ERROR:"):
        llano.encode("ascii")
