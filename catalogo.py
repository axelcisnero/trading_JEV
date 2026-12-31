"""El catálogo de nombres del mercado: de «Nvidia» a NVDA, preguntándoselo al bróker.

Antes esto lo resolvía una tabla de 33 alias escrita a mano en `explorador.py`. Medido el
29-12-2026 contra las 100 acciones más negociadas de verdad, esa tabla acertaba el **6 %**:
de cada cien empresas que una noticia podía nombrar, noventa y dos se descartaban con «no sé
con qué símbolo cotiza» y el trabajo de leerlas se tiraba.

El bróker ya tiene esa lista. Son 13 500 acciones con su nombre, y se puede preguntar. Así
que esto no adivina: busca.

**La regla que manda aquí es no resolver mal.** Un símbolo equivocado hace que el sistema
analice otra empresa y lo enseñe como si fuera la de la noticia, y eso no se detecta mirando
la pantalla. Por eso:

- Solo se acepta una coincidencia EXACTA del nombre normalizado. Nada de parecidos.
- Si dos empresas distintas comparten nombre normalizado, no se resuelve ninguna. Un empate
  es una señal de que no se sabe, no una invitación a elegir.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from pathlib import Path

import config

#: Cuánto vale el catálogo antes de volver a pedirlo. Las empresas no cambian de símbolo
#: todas las semanas, y bajar esto solo añade llamadas sin añadir aciertos.
DIAS_DE_VIDA = 7

#: Las colas societarias que una noticia no escribe: «Nvidia Corporation» se lee «Nvidia».
#: Se quitan para indexar, de modo que el catálogo responda a las dos formas.
_COLA = re.compile(
    r"[,.]?\s+(incorporated|inc|corporation|corp|company|co|limited|ltd|plc|sa|nv|ag|"
    r"holdings|holding|group|common\s+stock|ordinary\s+shares?|american\s+depositary\s+"
    r"shares?|class\s+[a-z]|series\s+\d+|the)\b.*$", re.I)

_NO_PALABRA = re.compile(r"[^a-z0-9& ]+")


def normalizar(nombre: str) -> str:
    """El nombre como lo escribiría una noticia, en minúsculas y sin adornos."""
    t = unicodedata.normalize("NFKD", nombre or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower().strip()
    t = _NO_PALABRA.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip()
    anterior = None
    while t and t != anterior:          # «Inc.» y «Common Stock» pueden venir las dos
        anterior = t
        t = _COLA.sub("", t).strip()
    return t


def _ruta() -> Path:
    p = Path(config.JEV_CACHE_DIR)
    p.mkdir(exist_ok=True)
    return p / "catalogo_acciones.json"


def _fresco(d: dict) -> bool:
    return (time.time() - float(d.get("generado", 0))) < DIAS_DE_VIDA * 86400


#: Lo que NO es la acción de la empresa aunque lleve su nombre: bonos, warrants,
#: preferentes, depositary shares. «Ford Motor Company 6.500% Notes due 2062» es deuda de
#: Ford, no Ford.
_SECUNDARIO = re.compile(
    r"\b(preferred|notes?\s+due|warrants?|depositary|debenture|rights?|units?|"
    r"subordinated|cumulative|perpetual|fixed[\- ]to[\- ]floating|redeemable)\b", re.I)


def _construir(activos: list[dict]) -> dict[str, str]:
    """De la lista del bróker a un índice nombre → símbolo.

    **Los empates se resuelven o se tiran, nunca se eligen a ojo.**

    Casi todos los empates no son ambiguos de verdad: la acción normal choca con sus
    PROPIOS bonos, warrants y preferentes, que llevan el mismo nombre de empresa delante.
    Medido el 31-12-2026, eso se llevaba por delante a Ford, Strategy, Trump Media y AGNC,
    entre otros. Cuando una noticia dice «Ford» no habla del bono al 6,5 % que vence en
    2062, así que se prefiere la acción y se descartan los papeles derivados.

    Si tras ese filtro siguen quedando dos empresas DISTINTAS con el mismo nombre, no se
    resuelve ninguna. Un empate de verdad es una señal de que no se sabe, no una invitación
    a elegir: prefiero descartar un candidato (se ve en pantalla) a analizar la empresa
    equivocada (no se ve nunca).
    """
    por_nombre: dict[str, list[tuple[str, str]]] = {}
    for a in activos:
        simbolo = (a.get("symbol") or "").strip().upper()
        nombre = a.get("name") or ""
        if not simbolo or not nombre:
            continue
        clave = normalizar(nombre)
        if not clave or len(clave) < 2:
            continue
        por_nombre.setdefault(clave, []).append((simbolo, nombre))

    indice: dict[str, str] = {}
    for clave, candidatos in por_nombre.items():
        principales = [s for s, n in candidatos if not _SECUNDARIO.search(n)]
        distintos = set(principales)
        if len(distintos) == 1:
            indice[clave] = principales[0]
    return indice


def _descargar() -> list[dict]:
    import markets.alpaca as alpaca
    datos = alpaca._get(alpaca.TRADING, "/v2/assets",
                        {"status": "active", "asset_class": "us_equity"})
    return [a for a in datos if a.get("tradable")]


def indice(refrescar: bool = False) -> dict[str, str]:
    """El índice nombre → símbolo, del disco si está fresco y del bróker si no.

    Si el bróker no contesta se devuelve lo último que se guardó, aunque esté viejo: un
    catálogo de la semana pasada resuelve casi lo mismo, y quedarse sin ninguno convierte
    todas las noticias en «no sé con qué símbolo cotiza».
    """
    ruta = _ruta()
    guardado = None
    if ruta.exists():
        try:
            guardado = json.loads(ruta.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            guardado = None
    if guardado and not refrescar and _fresco(guardado):
        return guardado.get("indice", {})

    try:
        nuevo = _construir(_descargar())
    except Exception:                               # noqa: BLE001 - se cae al disco
        return (guardado or {}).get("indice", {})
    if not nuevo:
        return (guardado or {}).get("indice", {})
    try:
        ruta.write_text(json.dumps({"generado": time.time(), "indice": nuevo},
                                   ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass                                        # sin disco se trabaja igual, solo más lento
    return nuevo


def simbolo_de(nombre: str) -> str:
    """El símbolo de esa empresa, o `""` si el catálogo no lo dice sin ambigüedad."""
    clave = normalizar(nombre)
    if not clave or len(clave) < 2:
        return ""
    return indice().get(clave, "")
