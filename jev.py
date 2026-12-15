"""Cliente de Jev (TypeSafe System One).

- POST {base}/systemone  y  GET {base}/models, con Authorization: Bearer <JEV_API_KEY>.
- La key se lee en cada llamada con config.get_jev_key(); nunca se imprime ni se guarda.
- Las respuestas crudas se guardan en jev_cache/ (una por request). Si se repite exactamente
  el mismo request (modelo + state + preguntas + imagen), se devuelve la caché sin llamar a la API.
"""
import base64
import hashlib
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

import requests

import config


# ---------------- Preguntas ----------------

def build_questions(image_placeholder: str | None = None) -> dict:
    q = {
        "direccion": {
            "type": "choice",
            "instructions": "Con los indicadores, el precio reciente, las noticias y el sentimiento del state, "
                            "¿qué operación favorecen los datos para el horizonte indicado?",
            "criteria": {
                "long": "Los datos favorecen que el precio suba: tendencia alcista o rebote confirmado y contexto no adverso.",
                "short": "Los datos favorecen que el precio baje: tendencia bajista o rechazo claro y contexto adverso.",
                "no_operar": "Señales mixtas, rango sin dirección o riesgo de evento: es mejor esperar.",
            },
        },
        "fuerza_tendencia": {
            "type": "score",
            "instructions": "¿Qué tan fuerte y clara es la tendencia actual según EMAs, MACD y estructura de velas?",
            "criteria": ["Bajista fuerte", "Bajista débil", "Lateral / sin tendencia",
                         "Alcista débil", "Alcista fuerte"],
        },
        "noticia_negativa": {
            "type": "noul",
            "instructions": "¿Hay alguna noticia o evento reciente en el state que pueda afectar negativamente al precio de este activo?",
            "criteria": {
                "true": "Hay hackeos, regulación adversa, ventas masivas, problemas del proyecto o eventos macro de riesgo.",
                "false": "No hay noticias relevantes negativas o son neutrales/positivas.",
            },
        },
        "sentimiento_favorable": {
            "type": "noul",
            "instructions": "¿El sentimiento en noticias y redes sociales es favorable para el activo?",
        },
        "sobreextendido": {
            "type": "noul",
            "instructions": "¿El precio está sobreextendido (RSI extremo, muy alejado de la EMA50 en ATRs, "
                            "subida o caída vertical) con riesgo alto de corrección inmediata?",
        },
    }
    if image_placeholder:
        q["grafico_alcista"] = {
            "type": "noul",
            "instructions": f"En la imagen del gráfico {image_placeholder}, ¿la estructura de velas es alcista "
                            "(máximos y mínimos crecientes, rompiendo resistencias)?",
        }
    return q


# ---------------- HTTP ----------------

def _headers(images: bool = False) -> dict:
    h = {"Authorization": f"Bearer {config.get_jev_key()}", "Content-Type": "application/json"}
    if images:
        h["TypeSafe-Danger-Zone-Images"] = "true"
    return h


def _raise_for(r: requests.Response):
    if r.status_code >= 400:
        raise RuntimeError(config.redact(f"Jev respondió {r.status_code}: {r.text[:500]}"))


def list_models() -> list[dict]:
    """Formato real de la API (Lab 15): {"models": [{"name", "description", "release_date"}]}"""
    r = requests.get(f"{config.TYPESAFE_BASE}/models", headers=_headers(), timeout=30)
    _raise_for(r)
    return r.json().get("models", [])


# ---------------- Caché ----------------

def _cache_key(payload: dict) -> str:
    canon = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canon.encode()).hexdigest()


def _cache_path(key: str) -> Path:
    p = Path(config.JEV_CACHE_DIR)
    p.mkdir(exist_ok=True)
    return p / f"{key}.json"


def _payload_sin_imagen(payload: dict) -> dict:
    out = {k: v for k, v in payload.items() if k != "assets"}
    if "assets" in payload:
        out["assets"] = {ph: {**a, "data_base64": f"<omitido, sha256 {ph[4:]}>"}
                         for ph, a in payload["assets"].items()}
    return out


# ---------------- Llamada principal ----------------

def ask(state: dict, image_bytes: bytes | None = None, image_format: str = "png",
        use_cache: bool = True) -> tuple[dict, dict]:
    """Devuelve (answers, info). info incluye el request (sin imagen ni key), el modelo
    resuelto, usage, si vino de caché y la ruta del archivo de caché."""
    state = dict(state)
    assets = None
    placeholder = None

    if image_bytes:
        # Placeholder derivado del contenido: la misma captura produce el mismo request (caché).
        placeholder = "img-" + hashlib.sha256(image_bytes).hexdigest()[:16]
        state["grafico_de_velas"] = placeholder
        fmt = "jpg" if image_format.lower() in ("jpg", "jpeg") else "png"
        assets = {placeholder: {"type": "image", "format": fmt,
                                "data_base64": base64.b64encode(image_bytes).decode()}}

    payload = {"model": config.JEV_MODEL, "state": state, "questions": build_questions(placeholder)}
    if assets:
        payload["assets"] = assets

    key = _cache_key(payload)
    path = _cache_path(key)

    if use_cache and path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))["response"]
        from_cache = True
    else:
        t0 = time.perf_counter()
        r = requests.post(f"{config.TYPESAFE_BASE}/systemone", json=payload,
                          headers=_headers(images=bool(assets)), timeout=60)
        segundos = round(time.perf_counter() - t0, 2)
        _raise_for(r)
        raw = r.json()
        from_cache = False
        # Se escribe aparte y se renombra. El renombrado es atómico, así que nadie puede
        # leer un archivo a medio escribir: desde que se exploran varios activos a la vez,
        # hay varios hilos escribiendo en esta carpeta.
        tmp = path.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps({
            "fecha": datetime.now().isoformat(timespec="seconds"),
            "segundos": segundos,
            "request": _payload_sin_imagen(payload),
            "response": raw,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    info = {
        "request": _payload_sin_imagen(payload),
        "modelo_respuesta": raw.get("model"),
        "usage": raw.get("usage"),
        "desde_cache": from_cache,
        "archivo_cache": str(path),
    }
    return raw["answers"], info
