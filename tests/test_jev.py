"""Cliente de Jev: preguntas, caché y que nunca se escriba un secreto ni una imagen en disco.

No se llama a la API real: se reemplaza requests.post. La key es inventada.
"""
import json

import pytest

import jev

KEY_FALSA = "clave-de-prueba-no-real"

RESPUESTA = {
    "model": "jev-1.14.0",
    "usage": {"tokens": 123},
    "answers": {
        "direccion": {"choice": "long", "confidence": 0.8, "probabilities": {"long": 0.7}},
        "fuerza_tendencia": {"score": 3.0},
        "noticia_negativa": {"noul": 0.1},
        "sentimiento_favorable": {"noul": 0.6},
        "sobreextendido": {"noul": 0.3},
    },
}


class RespuestaFalsa:
    def __init__(self, status=200, data=None, text=""):
        self.status_code = status
        self._data = data if data is not None else RESPUESTA
        self.text = text or json.dumps(self._data)

    def json(self):
        return self._data


@pytest.fixture
def api(monkeypatch, tmp_path):
    """Caché en una carpeta temporal, key falsa y un contador de llamadas HTTP."""
    monkeypatch.setattr("config.JEV_CACHE_DIR", str(tmp_path / "jev_cache"))
    monkeypatch.setattr("config.get_jev_key", lambda: KEY_FALSA)

    llamadas = []

    def falso_post(url, json=None, headers=None, timeout=None):
        llamadas.append({"url": url, "payload": json, "headers": headers})
        return RespuestaFalsa()

    monkeypatch.setattr("jev.requests.post", falso_post)
    return llamadas


STATE = {"activo": "BTCUSDT", "timeframe": "4h", "indicadores": {"precio": 100.0, "atr14": 2.0}}


# ---------------- Preguntas ----------------

def test_las_preguntas_tienen_los_tipos_que_pide_la_api():
    q = jev.build_questions()
    assert set(q) == {"direccion", "fuerza_tendencia", "noticia_negativa",
                      "sentimiento_favorable", "sobreextendido"}
    assert q["direccion"]["type"] == "choice"
    # choice: las opciones son las claves de criteria (objeto)
    assert set(q["direccion"]["criteria"]) == {"long", "short", "no_operar"}
    # score: criteria es una lista ordenada, de menor a mayor
    assert q["fuerza_tendencia"]["type"] == "score"
    assert isinstance(q["fuerza_tendencia"]["criteria"], list)
    assert len(q["fuerza_tendencia"]["criteria"]) == 5
    assert all(q[k]["instructions"] for k in q)


def test_la_pregunta_del_grafico_solo_existe_si_hay_captura():
    assert "grafico_alcista" not in jev.build_questions()
    q = jev.build_questions("img-abc123")
    assert q["grafico_alcista"]["type"] == "noul"
    assert "img-abc123" in q["grafico_alcista"]["instructions"]


# ---------------- Caché ----------------

def test_la_primera_llamada_va_a_la_api_y_la_segunda_a_la_cache(api):
    answers, info = jev.ask(STATE)
    assert answers == RESPUESTA["answers"]
    assert info["desde_cache"] is False
    assert info["modelo_respuesta"] == "jev-1.14.0"
    assert len(api) == 1

    answers2, info2 = jev.ask(dict(STATE))
    assert answers2 == answers
    assert info2["desde_cache"] is True
    assert len(api) == 1, "un request idéntico no debe volver a llamar a la API"


def test_un_state_distinto_si_llama_otra_vez(api):
    jev.ask(STATE)
    jev.ask({**STATE, "timeframe": "1h"})
    assert len(api) == 2


def test_se_puede_pedir_sin_usar_la_cache(api):
    jev.ask(STATE)
    _, info = jev.ask(STATE, use_cache=False)
    assert len(api) == 2
    assert info["desde_cache"] is False


def test_el_archivo_de_cache_no_guarda_la_key_ni_la_imagen(api, tmp_path):
    imagen = b"\x89PNG\r\n\x1a\n" + b"0" * 500
    _, info = jev.ask(STATE, imagen, "png")

    texto = open(info["archivo_cache"], encoding="utf-8").read()
    guardado = json.loads(texto)
    assert KEY_FALSA not in texto
    assert "data_base64" in str(guardado["request"]["assets"])
    assert "omitido" in str(guardado["request"]["assets"])
    assert len(texto) < 4000, "la imagen no debe quedar guardada en la caché"
    assert guardado["segundos"] >= 0
    assert guardado["response"]["answers"]


def test_la_misma_captura_reutiliza_la_cache(api):
    imagen = b"captura-identica"
    jev.ask(STATE, imagen, "png")
    _, info = jev.ask(STATE, imagen, "png")
    assert info["desde_cache"] is True
    assert len(api) == 1


def test_una_captura_distinta_no_reutiliza_la_cache(api):
    jev.ask(STATE, b"captura-1", "png")
    jev.ask(STATE, b"captura-2", "png")
    assert len(api) == 2


# ---------------- Imágenes y cabeceras ----------------

def test_con_captura_se_manda_el_asset_y_la_cabecera(api):
    jev.ask(STATE, b"una-imagen", "jpeg")
    enviado = api[0]
    payload, headers = enviado["payload"], enviado["headers"]

    assert headers["TypeSafe-Danger-Zone-Images"] == "true"
    assert headers["Authorization"] == f"Bearer {KEY_FALSA}"
    placeholder = payload["state"]["grafico_de_velas"]
    assert placeholder.startswith("img-")
    assert payload["assets"][placeholder]["format"] == "jpg", "jpeg se normaliza a jpg"
    assert payload["assets"][placeholder]["data_base64"]
    assert "grafico_alcista" in payload["questions"]


def test_sin_captura_no_se_manda_la_cabecera_de_imagenes(api):
    jev.ask(STATE)
    assert "TypeSafe-Danger-Zone-Images" not in api[0]["headers"]
    assert "assets" not in api[0]["payload"]


def test_no_se_modifica_el_state_que_recibe(api):
    state = dict(STATE)
    jev.ask(state, b"imagen", "png")
    assert "grafico_de_velas" not in state


# ---------------- Errores ----------------

def test_un_error_de_la_api_se_muestra_sin_secretos(monkeypatch, tmp_path):
    monkeypatch.setattr("config.JEV_CACHE_DIR", str(tmp_path / "c"))
    monkeypatch.setattr("config.get_jev_key", lambda: KEY_FALSA)
    monkeypatch.setattr("config.redact", lambda t: t.replace(KEY_FALSA, "***"))
    monkeypatch.setattr("jev.requests.post", lambda *a, **k: RespuestaFalsa(
        status=401, data={}, text=f"no autorizado con {KEY_FALSA}"))

    with pytest.raises(RuntimeError) as e:
        jev.ask(STATE)
    assert "401" in str(e.value)
    assert KEY_FALSA not in str(e.value)


def test_un_error_no_deja_basura_en_la_cache(monkeypatch, tmp_path):
    carpeta = tmp_path / "c"
    monkeypatch.setattr("config.JEV_CACHE_DIR", str(carpeta))
    monkeypatch.setattr("config.get_jev_key", lambda: KEY_FALSA)
    monkeypatch.setattr("jev.requests.post", lambda *a, **k: RespuestaFalsa(status=500, data={},
                                                                           text="boom"))
    with pytest.raises(RuntimeError):
        jev.ask(STATE)
    assert list(carpeta.glob("*.json")) == []
