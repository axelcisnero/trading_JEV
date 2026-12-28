"""La criba barata: ordena cientos de activos sin gastar una llamada a Jev.

Existe por una razón concreta. El 16-12-2026 el sistema miró 16 activos y dijo NO OPERAR en
los dieciséis. Acertó, pero una lista de dieciséis rechazos no es una asesoría. El problema no
era el filtro sino el embudo: un filtro estricto sobre 14 candidatos da cero casi siempre, y el
mismo filtro sobre 200 da unos cuantos.

**Esto NO decide.** Ordena por presupuesto. Preguntarle a Jev por doscientos activos cuesta
doscientas llamadas, así que hay que elegir a cuáles preguntarle; esa elección es lo único que
hace este módulo. El corte es «los N primeros porque no hay dinero para más», nunca «este no
cumple tal criterio».

La diferencia importa: si la criba rechazara con criterios propios, habría dos sitios decidiendo
en el sistema y antes o después se contradirían. Las seis reglas de `decision.py` siguen siendo
el único sitio donde se decide, y se aplican después, intactas.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

import config
import indicators

#: Lo que aporta cada señal al puntaje. Suman 100 entre todas.
#:
#: Son las señales que se pueden leer con código puro, sin gastar una llamada. A propósito NO
#: están las que necesitan a Jev ni al asistente (dirección, claridad, noticias): si la criba
#: intentara adivinarlas, estaría haciendo el trabajo de quien decide.
PESOS = {
    "tendencia_corta": 25,     # ema20 por encima de ema50
    "tendencia_larga": 25,     # precio por encima de ema200
    "impulso": 20,             # macd por encima de su señal
    "no_sobrecomprado": 15,    # rsi por debajo de 70
    "no_estirado": 15,         # el precio no se fue lejos de la ema50 medido en ATR
}

#: Por encima de esto el RSI se considera sobrecomprado.
RSI_ALTO = 70.0
#: Distancia del precio a la ema50, en ATR, a partir de la cual se considera estirado.
ATR_ESTIRADO = 2.0


@dataclass(frozen=True)
class Candidato:
    """Un activo mirado por la criba, con su puntaje y por qué lo tiene."""
    simbolo: str
    fuente: str
    puntaje: float
    señales: dict[str, bool] = field(default_factory=dict)
    error: str = ""

    @property
    def mirado(self) -> bool:
        """False si no se pudieron leer sus velas. No es lo mismo que un puntaje bajo."""
        return not self.error

    @property
    def por_que(self) -> str:
        """Las señales que cumple, en español, para poder enseñar el motivo del orden."""
        if self.error:
            return self.error
        nombres = {"tendencia_corta": "tendencia corta al alza",
                   "tendencia_larga": "por encima de la media larga",
                   "impulso": "impulso al alza",
                   "no_sobrecomprado": "sin sobrecompra",
                   "no_estirado": "precio no estirado"}
        cumple = [nombres[k] for k, v in self.señales.items() if v]
        return ", ".join(cumple) if cumple else "ninguna señal de precio a favor"


def señales_de(resumen: dict) -> dict[str, bool]:
    """Lee el resumen de indicadores y dice qué señales de precio están a favor.

    Recibe lo que devuelve `indicators.summarize()`, así que no pide red ni conoce ninguna API.
    """
    rsi = resumen.get("rsi14")
    dist = resumen.get("distancia_ema50_en_atr")
    return {
        "tendencia_corta": bool(resumen.get("ema20_sobre_ema50")),
        "tendencia_larga": bool(resumen.get("precio_sobre_ema200")),
        "impulso": bool(resumen.get("macd_sobre_senal")),
        # Un RSI que no se pudo calcular NO cuenta como favorable. Ante la duda, no suma.
        "no_sobrecomprado": rsi is not None and rsi < RSI_ALTO,
        "no_estirado": dist is not None and abs(dist) < ATR_ESTIRADO,
    }


def puntuar(resumen: dict) -> tuple[float, dict[str, bool]]:
    """Puntaje de 0 a 100 de lo favorable que pinta el precio, y las señales que lo forman."""
    s = señales_de(resumen)
    return float(sum(PESOS[k] for k, v in s.items() if v)), s


def cribar(resumenes: dict[str, dict], fuentes: dict[str, str] | None = None,
           *, finalistas: int) -> tuple[list[Candidato], list[Candidato]]:
    """Ordena los activos por puntaje y parte la lista en finalistas y descartados.

    `resumenes` va de símbolo a lo que devolvió `indicators.summarize()`; si el valor es una
    cadena, se toma como el error por el que no se pudo mirar ese activo.

    Devuelve `(finalistas, descartados)`. El corte es **solo** `finalistas`: los descartados no
    están rechazados, están fuera de presupuesto, y por eso se devuelven en vez de tirarse.
    """
    if finalistas < 0:
        raise ValueError("«finalistas» no puede ser negativo.")
    fuentes = fuentes or {}
    mirados, fallados = [], []
    for simbolo, r in resumenes.items():
        fuente = fuentes.get(simbolo, "")
        if isinstance(r, str):
            fallados.append(Candidato(simbolo, fuente, -1.0, {}, error=r))
            continue
        p, s = puntuar(r)
        mirados.append(Candidato(simbolo, fuente, p, s))
    # Desempate por símbolo para que dos tandas iguales den el mismo orden: un backtest que
    # no se puede repetir no vale nada, y esto acaba alimentándolo.
    mirados.sort(key=lambda c: (-c.puntaje, c.simbolo))
    return mirados[:finalistas], mirados[finalistas:] + fallados


def resumir_velas(df) -> dict:
    """`indicators.summarize()` envuelto, para que el que llama no importe indicators."""
    return indicators.summarize(df)


#: Cuántas velas se piden a la vez al cribar. Es la etapa barata: solo pide velas, pero son
#: cientos de peticiones y hay que no tumbar la API de nadie.
A_LA_VEZ = 8


def barrer(fuente, simbolos, *, timeframe: str, finalistas: int,
           velas: int = 300, al_avanzar=None, traer=None) -> tuple[list, list]:
    """Mira los activos de una fuente y devuelve `(finalistas, descartados)`.

    Esta es la etapa barata del embudo: pide velas y calcula indicadores, que es código puro.
    **No llama a Jev ni al asistente**, y por eso se puede permitir mirar cientos.

    Un activo que falle al pedir velas se queda con su motivo y aparece en los descartados;
    no tumba la tanda ni se disfraza de puntaje bajo. Con cientos de peticiones, que una
    falle es lo normal, no la excepción.
    """
    traer = traer or (lambda s: fuente.get_candles(s, timeframe, velas))
    nombre = getattr(fuente, "nombre", "")
    resumenes: dict[str, dict | str] = {}
    hechos = 0
    if al_avanzar:
        al_avanzar(0, len(simbolos))

    def trabajo(simbolo: str):
        return simbolo, resumir_velas(traer(simbolo))

    with ThreadPoolExecutor(max_workers=max(1, min(A_LA_VEZ, len(simbolos) or 1))) as pool:
        futuros = {pool.submit(trabajo, s): s for s in simbolos}
        for f in as_completed(futuros):
            simbolo = futuros[f]
            try:
                _, resumen = f.result()
                resumenes[simbolo] = resumen
            except Exception as e:            # noqa: BLE001 - se reporta, no se traga
                resumenes[simbolo] = config.redact(str(e)) or "no se pudieron leer sus velas"
            hechos += 1
            if al_avanzar:
                al_avanzar(hechos, len(simbolos))

    return cribar(resumenes, {s: nombre for s in simbolos}, finalistas=finalistas)
