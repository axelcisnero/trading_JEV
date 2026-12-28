"""Reproducir un día pasado sin dejarle ver nada posterior."""
from datetime import date, datetime
from unittest.mock import patch

import pytest

import decision as dec
import journal
import reproducir


def _crear(tmp_path, nombres):
    for n in nombres:
        (tmp_path / n).write_bytes(b"\xff\xd8\xff falso")
    return tmp_path


# ------------------------------------------------- de qué día es cada captura

def test_el_dia_sale_del_nombre_no_de_la_carpeta(tmp_path):
    """Las carpetas de Axel se llaman «Lunes» y «Martes», y eso no dice de qué semana son.

    Esto no es teórico: sus carpetas tenían capturas de ocho fechas distintas repartidas en
    cinco carpetas. Fiarse del nombre de la carpeta habría perdido tres días.
    """
    lunes = tmp_path / "Lunes"
    lunes.mkdir()
    _crear(lunes, ["WhatsApp Image 2026-12-14 at 6.31.05 AM.jpeg",
                   "WhatsApp Image 2026-12-21 at 7.14.00 AM.jpeg"])
    dias = reproducir.dias_de(tmp_path)
    assert [d.fecha for d in dias] == [date(2026, 12, 14), date(2026, 12, 21)]


def test_el_momento_es_el_de_la_ultima_noticia_del_dia(tmp_path):
    """Antes de esa hora Axel todavía no las tenía todas; fingir que sí le adelanta datos."""
    _crear(tmp_path, ["WhatsApp Image 2026-12-14 at 6.31.05 AM.jpeg",
                      "WhatsApp Image 2026-12-14 at 7.20.40 AM.jpeg",
                      "WhatsApp Image 2026-12-14 at 6.45.00 AM.jpeg"])
    assert reproducir.dias_de(tmp_path)[0].momento == datetime(2026, 12, 14, 7, 20, 40)


def test_la_tarde_se_entiende_como_tarde(tmp_path):
    _crear(tmp_path, ["WhatsApp Image 2026-12-14 at 3.05.00 PM.jpeg"])
    assert reproducir.dias_de(tmp_path)[0].momento.hour == 15


def test_las_doce_de_la_noche_no_se_vuelven_mediodia(tmp_path):
    _crear(tmp_path, ["WhatsApp Image 2026-12-14 at 12.30.00 AM.jpeg"])
    assert reproducir.dias_de(tmp_path)[0].momento.hour == 0


def test_un_archivo_sin_fecha_en_el_nombre_se_ignora_sin_romper(tmp_path):
    _crear(tmp_path, ["captura.png", "WhatsApp Image 2026-12-14 at 6.31.05 AM.jpeg"])
    assert len(reproducir.dias_de(tmp_path)) == 1


# ------------------------------------------------- no mirar el futuro

def test_las_velas_se_piden_cortadas_en_el_momento_del_dia(tmp_path):
    """La prueba que sostiene todo lo demás: si el corte no viaja, se mira el futuro."""
    _crear(tmp_path, ["WhatsApp Image 2026-12-14 at 7.20.40 AM.jpeg"])
    dia = reproducir.dias_de(tmp_path)[0]
    visto = {}

    class FuenteFalsa:
        def get_candles(self, s, tf, limit=300, hasta=None):
            visto["hasta"] = hasta
            raise RuntimeError("basta, ya vi lo que quería")

        def get_rules(self, s):
            return {}

    with patch("reproducir.fuente", return_value=FuenteFalsa()):
        with pytest.raises(RuntimeError):
            reproducir._cargar_cortado("BTCUSDT", "4h", "binance", hasta=dia.momento)
    assert visto["hasta"] == datetime(2026, 12, 14, 7, 20, 40)


def test_el_reproductor_le_pasa_su_cargador_al_analisis(tmp_path):
    """Si `explorar` se llamara sin `analizar`, usaría el cargador normal: sin corte."""
    _crear(tmp_path, ["WhatsApp Image 2026-12-14 at 7.20.40 AM.jpeg"])
    dia = reproducir.dias_de(tmp_path)[0]
    visto = {}

    def explorar_falso(material, **kw):
        visto.update(kw)
        return explorador_vacio()

    def explorador_vacio():
        import explorador
        return explorador.Exploracion(candidatos=[])

    reproducir.reproducir(dia, perfil=dec.Perfil(), explorar=explorar_falso)
    assert callable(visto.get("analizar")), "el análisis iría sin corte"


def test_sin_velas_anteriores_se_dice_en_vez_de_inventar(tmp_path):
    import pandas as pd

    class SinHistoria:
        def get_candles(self, s, tf, limit=300, hasta=None):
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

        def get_rules(self, s):
            return {}

    with patch("reproducir.fuente", return_value=SinHistoria()):
        with pytest.raises(RuntimeError, match="No hay velas"):
            reproducir._cargar_cortado("X", "4h", "binance", hasta=datetime(2020, 1, 1))


# ------------------------------------------------- dónde se guarda

def test_lo_reproducido_va_a_otra_bitacora(tmp_path, monkeypatch):
    """Una reproducción no es una decisión de Axel: nadie la confirmó ni arriesgó nada."""
    import config
    monkeypatch.setattr(config, "JOURNAL_DB", str(tmp_path / "de_verdad.db"))

    class ResultadoFalso:
        decision = {"accion": "COMPRAR", "puntaje": 60, "confianza": 0.7,
                    "entrada": 10.0, "stop": 9.0, "take_profit": 12.0, "cantidad": 1.0}
        answers = {}

    class CandidatoFalso:
        simbolo, descartado, resultado = "AAPL", "", ResultadoFalso()

    rep = reproducir.Reproduccion(
        dia=reproducir.Dia(date(2026, 12, 14), datetime(2026, 12, 14, 7, 20)),
        candidatos=[CandidatoFalso()])
    reproducir.guardar(rep, tmp_path / "repro.db")

    assert len(rep.guardados) == 1
    assert journal.listar().empty, "una reproducción se coló en la bitácora de Axel"
    with journal.en_otra_bitacora(tmp_path / "repro.db"):
        assert set(journal.listar().simbolo) == {"AAPL"}


def test_lo_reproducido_se_fecha_en_su_dia_no_hoy(tmp_path, monkeypatch):
    """Dos fallos mudos que dejaron 78 decisiones guardadas y CERO evaluables.

    El evaluador mira las velas POSTERIORES a la fecha anotada. Con la de hoy buscaría
    velas que aún no existen, y no da ningún error: solo deja de resolver, para siempre.
    """
    import config
    monkeypatch.setattr(config, "JOURNAL_DB", str(tmp_path / "v.db"))

    class R:
        decision = {"accion": "COMPRAR", "puntaje": 60, "confianza": 0.7,
                    "entrada": 10.0, "stop": 9.0, "take_profit": 12.0, "cantidad": 1.0}
        answers, tipo_activo = {}, "accion"

    class C:
        simbolo, descartado, resultado = "AAPL", "", R()

    rep = reproducir.Reproduccion(
        dia=reproducir.Dia(date(2026, 12, 14), datetime(2026, 12, 14, 7, 20)),
        candidatos=[C()])
    reproducir.guardar(rep, tmp_path / "r.db")
    with journal.en_otra_bitacora(tmp_path / "r.db"):
        fila = journal.listar().iloc[0]
    assert fila.fecha.startswith("2026-12-14"), "se fechó hoy en vez de su día"


def test_lo_reproducido_dice_de_que_bolsa_es(tmp_path, monkeypatch):
    """El otro fallo mudo: sin esto, el evaluador le pide NVDA a Binance.

    Y la clave se llama `tipo_de_activo`, no `tipo_activo`. Un guion bajo de diferencia
    entre evaluar 78 decisiones y evaluar cero.
    """
    import config
    monkeypatch.setattr(config, "JOURNAL_DB", str(tmp_path / "v.db"))

    class R:
        decision = {"accion": "COMPRAR", "puntaje": 60, "confianza": 0.7,
                    "entrada": 10.0, "stop": 9.0, "take_profit": 12.0, "cantidad": 1.0}
        answers, tipo_activo = {}, "accion"

    class C:
        simbolo, descartado, resultado = "NVDA", "", R()

    rep = reproducir.Reproduccion(
        dia=reproducir.Dia(date(2026, 12, 14), datetime(2026, 12, 14, 7, 20)),
        candidatos=[C()])
    reproducir.guardar(rep, tmp_path / "r.db")
    with journal.en_otra_bitacora(tmp_path / "r.db"):
        assert journal.para_evaluar()[0]["tipo_de_activo"] == "accion"
