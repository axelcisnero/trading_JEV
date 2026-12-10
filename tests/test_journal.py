"""La bitácora (RF9), y en concreto lo que alimenta el veto de pérdidas del día.

`perdido_hoy()` es el número con el que el Gestor de riesgo decide si parar. Si cuenta de más,
detiene operaciones buenas; si cuenta de menos, deja pasar un mal día. Por eso se prueba qué
entra en esa suma y qué no.
"""
from datetime import datetime, timedelta

import pytest

import config
import journal

DECISION = {"accion": "COMPRAR", "puntaje": 4, "confianza": 0.8, "entrada": 100.0,
            "stop": 97.0, "take_profit": 106.0, "cantidad": 1.0}


@pytest.fixture
def bitacora(monkeypatch, tmp_path):
    """Una bitácora vacía por test, en un archivo de usar y tirar."""
    monkeypatch.setattr(config, "JOURNAL_DB", str(tmp_path / "bitacora.db"))
    return tmp_path


def anotar(simbolo="BTCUSDT", **cambios) -> int:
    return journal.guardar(simbolo, "4h", {**DECISION, **cambios}, {}, {})


# ---------------- Lo básico ----------------

def test_lo_guardado_se_puede_volver_a_leer(bitacora):
    anotar()
    fila = journal.listar().iloc[0]
    assert fila["simbolo"] == "BTCUSDT"
    assert fila["accion"] == "COMPRAR"
    assert fila["entrada"] == 100.0


def test_cada_decision_recibe_su_numero(bitacora):
    assert anotar() != anotar("ETHUSDT")


def test_una_bitacora_vacia_no_rompe_las_estadisticas(bitacora):
    s = journal.estadisticas()
    assert s["operaciones_cerradas"] == 0
    assert s["pnl_total"] == 0.0


# ---------------- Lo perdido hoy ----------------

def test_sin_nada_cerrado_no_se_ha_perdido_nada(bitacora):
    anotar()
    assert journal.perdido_hoy() == 0.0


def test_una_bitacora_vacia_tampoco(bitacora):
    assert journal.perdido_hoy() == 0.0


def test_solo_cuenta_lo_cerrado_en_perdida(bitacora):
    perdida, ganada = anotar(), anotar("ETHUSDT")
    anotar("SOLUSDT")                                   # sigue abierta
    journal.actualizar_resultado(perdida, "perdida", -12.5)
    journal.actualizar_resultado(ganada, "ganada", 30.0)

    assert journal.perdido_hoy() == 12.5, (
        "una ganancia no compensa una pérdida para decidir si parar, y lo que sigue abierto "
        "no se sabe cómo acabará")


def test_se_suman_varias_perdidas_del_mismo_dia(bitacora):
    for pnl in (-5.0, -7.25):
        journal.actualizar_resultado(anotar(), "perdida", pnl)
    assert journal.perdido_hoy() == 12.25


def test_se_devuelve_en_positivo(bitacora):
    """El límite con el que se compara también es positivo."""
    journal.actualizar_resultado(anotar(), "perdida", -8.0)
    assert journal.perdido_hoy() > 0


def test_lo_de_ayer_no_cuenta(bitacora):
    """Cada día empieza de cero: de eso se trata un límite diario."""
    id_ = anotar()
    ayer = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
    with journal._conn() as c:
        c.execute("UPDATE decisiones SET fecha=?, resultado=?, pnl=? WHERE id=?",
                  (ayer, "perdida", -50.0, id_))

    assert journal.perdido_hoy() == 0.0
    assert journal.estadisticas()["operaciones_cerradas"] == 1, "pero sigue en el historial"
