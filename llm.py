"""LLM generativo OPCIONAL (cualquier API compatible con OpenAI: OpenRouter, OpenAI, etc.).

Rol: ordenar noticias/redes en un contexto limpio para Jev y listar qué información falta.
Si no hay LLM configurado, el texto crudo se pasa directo a Jev (Jev también lee texto).
"""
import json
import re

import config

PROMPT = """Eres un analista que prepara contexto para un modelo de decisión de trading.
Activo: {symbol} (timeframe {tf}). Indicadores ya calculados: {ind}

Noticias pegadas por el usuario:
{news}

Comentarios / sentimiento en redes:
{social}

Devuelve SOLO un JSON con estas claves:
- "resumen_noticias": 2-4 frases, solo hechos relevantes para el precio.
- "eventos_clave": lista de eventos concretos (con fecha si se conoce).
- "riesgos": lista de riesgos que podrían mover el precio en contra.
- "resumen_redes": 1-2 frases sobre el sentimiento.
- "preguntas_para_el_usuario": hasta 4 preguntas sobre información que falta para decidir mejor
  (ej. horizonte, si ya tiene posición, eventos próximos que conozca).
No des recomendación de compra/venta: eso lo decide otro sistema."""


def available() -> bool:
    return bool(config.LLM_MODEL) and config.secret_available("OPENROUTER_API_KEY")


def _parse_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def preparar_contexto(symbol: str, tf: str, indicadores: dict, news: str, social: str) -> dict:
    from openai import OpenAI

    client = OpenAI(api_key=config.get_secret("OPENROUTER_API_KEY"), base_url=config.LLM_BASE_URL)
    ind = {k: v for k, v in indicadores.items() if k != "ultimas_velas"}
    msg = PROMPT.format(symbol=symbol, tf=tf, ind=json.dumps(ind, ensure_ascii=False),
                        news=news or "(sin noticias)", social=social or "(sin datos de redes)")
    resp = client.chat.completions.create(
        model=config.LLM_MODEL,
        messages=[{"role": "user", "content": msg}],
        temperature=0.2,
    )
    return _parse_json(resp.choices[0].message.content)
