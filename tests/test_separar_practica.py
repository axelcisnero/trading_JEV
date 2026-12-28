"""Que la práctica no se cuele en el historial de verdad.

Dos sitios distintos por donde se colaba:

- El tablero sumaba todo en un mismo win rate, así que cincuenta operaciones de mentira y
  dos de verdad daban un porcentaje de mentira presentado como «lo que aciertas».
- La bitácora tenía una sola ruta, así que reproducir días pasados habría dejado decisiones
  que nadie tomó entre las que Axel sí tomó.

Las dos cosas son el mismo error: un número que parece lo que no es.
"""
import pandas as pd
import pytest

import dashboard
import journal


# ------------------------------------------------------------ el tablero

@pytest.mark.parametrize("entorno,espera", [
    ("binance_real", "Dinero de verdad"),
    ("alpaca_paper", "Práctica (dinero de mentira)"),
    ("binance_testnet", "Práctica (dinero de mentira)"),
    (None, "Solo analizadas (no se envió ninguna orden)"),
    (float("nan"), "Solo analizadas (no se envió ninguna orden)"),
    ("", "Solo analizadas (no se envió ninguna orden)"),
])
def test_cada_entorno_cae_donde_toca(entorno, espera):
    assert dashboard._grupo_de(entorno) == espera


def test_el_dinero_de_verdad_nunca_cuenta_como_practica():
    """La prueba que de verdad importa: si alguien añade un entorno nuevo y se olvida de
    esto, un entorno REAL no puede acabar en el cubo de la práctica."""
    assert "binance_real" not in dashboard.PRACTICA
    for p in dashboard.PRACTICA:
        assert "real" not in p, f"«{p}» suena a dinero de verdad y está en práctica"


# ------------------------------------------------------------ la bitácora

def test_reproducir_no_escribe_en_la_bitacora_de_axel(tmp_path):
    aparte = tmp_path / "reproduccion.db"
    assert journal._ruta is None, "la ruta tiene que empezar en la de verdad"
    with journal.en_otra_bitacora(aparte):
        assert journal._ruta == str(aparte)
    assert journal._ruta is None, "al salir se vuelve a la de verdad"


def test_la_ruta_vuelve_aunque_algo_reviente(tmp_path):
    """Si una reproducción falla a medias, lo siguiente que se escriba NO puede acabar en
    el archivo de pruebas, ni al revés."""
    with pytest.raises(RuntimeError):
        with journal.en_otra_bitacora(tmp_path / "x.db"):
            raise RuntimeError("se cayó a medias")
    assert journal._ruta is None


def test_lo_escrito_aparte_no_aparece_en_la_de_verdad(tmp_path, monkeypatch):
    import config
    de_verdad = tmp_path / "bitacora.db"
    monkeypatch.setattr(config, "JOURNAL_DB", str(de_verdad))

    def guardar(simbolo):
        journal.guardar(simbolo, "4h",
                        {"accion": "COMPRAR", "puntaje": 50, "confianza": 0.5,
                         "entrada": 1.0, "stop": 0.9, "take_profit": 1.2, "cantidad": 1.0},
                        {}, {})

    guardar("REAL1")
    with journal.en_otra_bitacora(tmp_path / "repro.db"):
        guardar("REPRO1")
        assert "REPRO1" in set(journal.listar().simbolo)
        assert "REAL1" not in set(journal.listar().simbolo)

    simbolos = set(journal.listar().simbolo)
    assert "REAL1" in simbolos
    assert "REPRO1" not in simbolos, "una reproducción se coló en la bitácora de Axel"
