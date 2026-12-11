"""¿Acertó? Mira las velas posteriores a cada decisión y dice qué pasó de verdad (RF9).

Esto es lo que convierte la bitácora en algo útil: sin ello, Axel tiene una lista de
decisiones y ninguna forma de saber si el sistema sirve. Con ello puede operar poco e ir
aprendiendo con los números delante, que es exactamente para lo que quiere la herramienta.

**Tres decisiones de honestidad, porque es muy fácil escribir un evaluador que miente.**

1. **Si una vela toca el take profit Y el stop, no se sabe cuál llegó primero.** Una vela
   OHLC no guarda el orden dentro de la vela. Inventarlo —suponer que ganó, que es la
   tentación— infla el win rate con lo que no se sabe. Aquí eso se llama `ambiguo` y se
   cuenta aparte.
2. **Una decisión cuyo horizonte todavía no ha pasado no es una pérdida: está sin resolver.**
   Contarla como fallo haría parecer malo al sistema por ir lento, y contarla como acierto
   haría lo contrario. No se cuenta.
3. **La entrada es una orden límite y puede no llenarse nunca.** Si el precio no bajó hasta
   ahí, no hubo operación: ni ganó ni perdió.

Y la mayoría de las decisiones de Axel son «no comprar», así que eso también se evalúa: un
«no» es acierto si el precio no se fue hacia arriba, y la vara de medir es el ATR del
momento, no una cifra inventada.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

import config
import journal
from markets import fuente
from markets.base import TEMPORALIDADES

#: Cuánto dura cada horizonte, en minutos. Son los tres de la pantalla.
MINUTOS_POR_HORIZONTE = {
    "horas (intradía)": 12 * 60,
    "días (swing)": 5 * 24 * 60,
    "semanas": 3 * 7 * 24 * 60,
}
#: Ni una vela (no se puede ver nada) ni mil (la decisión ya no tiene nada que ver).
VELAS_MINIMAS, VELAS_MAXIMAS = 3, 240

#: Cuánto se tiene que mover el precio para que un «no comprar» haya costado algo, medido en
#: ATR del momento. Medio ATR es ruido; uno es un movimiento de verdad para ese activo.
UMBRAL_ATR = 1.0

GANO, PERDIO = "ganó", "perdió"
AMBIGUO = "ambiguo"
NO_SE_LLENO = "no se llenó"
SIN_RESOLVER = "sin resolver"
BIEN_FUERA, SE_ESCAPO = "bien fuera", "se escapó"
SIN_DATOS = "sin datos"

#: Los que cuentan para el win rate. El resto no es ni acierto ni fallo, y mezclarlos sería
#: justo la clase de cuenta que hace parecer bueno a un sistema que no lo es.
RESUELTOS = (GANO, PERDIO, BIEN_FUERA, SE_ESCAPO)
ACIERTOS = (GANO, BIEN_FUERA)


@dataclass(frozen=True)
class Veredicto:
    """Qué pasó después de una decisión."""
    estado: str
    velas: int = 0                 # cuántas tardó en resolverse
    pnl: float = 0.0               # en la moneda de la cotización, solo si operó
    subida_max: float = 0.0        # en %, desde el precio de la decisión
    bajada_max: float = 0.0
    detalle: str = ""

    @property
    def resuelto(self) -> bool:
        return self.estado in RESUELTOS

    @property
    def acerto(self) -> bool:
        return self.estado in ACIERTOS

    def como_dict(self) -> dict:
        return {"estado": self.estado, "velas": self.velas, "pnl": round(self.pnl, 8),
                "subida_max": round(self.subida_max, 3),
                "bajada_max": round(self.bajada_max, 3), "detalle": self.detalle}


def cuantas_velas(horizonte: str, timeframe: str) -> int:
    """Cuántas velas abarca el horizonte que eligió Axel, en esa temporalidad."""
    minutos = MINUTOS_POR_HORIZONTE.get(horizonte, MINUTOS_POR_HORIZONTE["días (swing)"])
    por_vela = TEMPORALIDADES[timeframe].minutos if timeframe in TEMPORALIDADES else 240
    return max(VELAS_MINIMAS, min(VELAS_MAXIMAS, round(minutos / por_vela)))


def evaluar_operacion(entrada: float, stop: float, take_profit: float, cantidad: float,
                      velas: pd.DataFrame, limite: int) -> Veredicto:
    """Una compra con entrada límite: ¿se llenó? y después, ¿qué tocó primero?

    Recorre vela a vela en vez de mirar máximos y mínimos del tramo entero, porque el ORDEN
    importa: tocar el stop el martes y el objetivo el viernes es una pérdida, aunque el
    máximo del tramo esté por encima del objetivo.
    """
    if velas is None or velas.empty:
        return Veredicto(SIN_DATOS, detalle="No hay velas posteriores a la decisión.")

    dentro = velas.iloc[:limite]
    lleno = False
    for n, (_, v) in enumerate(dentro.iterrows(), start=1):
        if not lleno:
            # Orden límite de compra: se llena si el precio baja hasta ella.
            if v["low"] <= entrada:
                lleno = True
            else:
                continue
        toca_tp = v["high"] >= take_profit
        toca_sl = v["low"] <= stop
        if toca_tp and toca_sl:
            return Veredicto(
                AMBIGUO, velas=n,
                detalle="En la misma vela se tocaron el objetivo y el stop. Una vela no "
                        "guarda el orden de lo que pasó dentro, así que no se sabe cuál "
                        "llegó primero y no se cuenta ni como acierto ni como fallo.")
        if toca_tp:
            return Veredicto(GANO, velas=n, pnl=(take_profit - entrada) * cantidad,
                             detalle=f"Tocó el objetivo ({take_profit:g}) en {n} velas.")
        if toca_sl:
            return Veredicto(PERDIO, velas=n, pnl=(stop - entrada) * cantidad,
                             detalle=f"Tocó el stop ({stop:g}) en {n} velas.")

    if not lleno:
        return Veredicto(NO_SE_LLENO, velas=len(dentro),
                         detalle=f"El precio nunca bajó hasta {entrada:g}, así que la orden "
                                 f"no llegó a ejecutarse. Ni ganó ni perdió.")
    cierre = float(dentro.iloc[-1]["close"])
    return Veredicto(SIN_RESOLVER, velas=len(dentro), pnl=(cierre - entrada) * cantidad,
                     detalle=f"Después de {len(dentro)} velas sigue abierta, sin tocar "
                             f"objetivo ni stop. Todavía no cuenta.")


def evaluar_espera(precio: float, atr: float, velas: pd.DataFrame, limite: int) -> Veredicto:
    """Una decisión de NO comprar: ¿fue buena idea quedarse fuera?

    La vara de medir es el ATR del momento, no un porcentaje inventado: un 2% es muchísimo en
    un índice y ruido en una cripto pequeña. Si el precio no subió al menos un ATR, quedarse
    fuera no costó nada, aunque haya subido un poco.
    """
    if velas is None or velas.empty:
        return Veredicto(SIN_DATOS, detalle="No hay velas posteriores a la decisión.")
    if not precio or precio <= 0:
        return Veredicto(SIN_DATOS, detalle="No guardé el precio de aquel momento.")

    dentro = velas.iloc[:limite]
    subida = (float(dentro["high"].max()) - precio) / precio * 100
    bajada = (float(dentro["low"].min()) - precio) / precio * 100     # negativa o cero
    margen = (atr / precio * 100 * UMBRAL_ATR) if atr else 2.0

    comun = dict(velas=len(dentro), subida_max=subida, bajada_max=bajada)
    if subida >= margen and subida > abs(bajada):
        return Veredicto(SE_ESCAPO, **comun,
                         detalle=f"Subió un {subida:.1f}% (más de lo que se movía entonces, "
                                 f"{margen:.1f}%) antes de caer un {abs(bajada):.1f}%. "
                                 f"Quedarse fuera costó esa subida.")
    return Veredicto(BIEN_FUERA, **comun,
                     detalle=f"Subió como mucho un {subida:.1f}% y cayó un {abs(bajada):.1f}%. "
                             f"No entrar salió bien.")


def evaluar(fila: dict, velas: pd.DataFrame) -> Veredicto:
    """Despacha según lo que decidió el sistema aquel día."""
    limite = cuantas_velas(fila.get("horizonte") or "", fila.get("timeframe") or "4h")
    if velas is not None and not velas.empty and len(velas) < limite:
        return Veredicto(SIN_RESOLVER, velas=len(velas),
                         detalle=f"El horizonte era de {limite} velas y solo han pasado "
                                 f"{len(velas)}. Aún es pronto para juzgarla.")

    entrada, stop, tp = fila.get("entrada"), fila.get("stop"), fila.get("take_profit")
    if entrada and stop and tp:
        return evaluar_operacion(float(entrada), float(stop), float(tp),
                                 float(fila.get("cantidad") or 0), velas, limite)
    return evaluar_espera(float(fila.get("precio") or 0), float(fila.get("atr") or 0),
                          velas, limite)


# ------------------------------------------------------------------ resumen

@dataclass
class Resumen:
    """Las cuentas que se enseñan. Solo con lo resuelto."""
    total: int = 0
    resueltos: int = 0
    aciertos: int = 0
    pnl: float = 0.0
    por_estado: dict = field(default_factory=dict)

    @property
    def win_rate(self) -> float | None:
        """`None`, no cero, cuando no hay nada resuelto: son cosas distintas."""
        return (self.aciertos / self.resueltos * 100) if self.resueltos else None


def resumir(veredictos) -> Resumen:
    r = Resumen()
    for v in veredictos:
        r.total += 1
        r.por_estado[v.estado] = r.por_estado.get(v.estado, 0) + 1
        r.pnl += v.pnl
        if v.resuelto:
            r.resueltos += 1
            r.aciertos += int(v.acerto)
    return r


# ------------------------------------------------------------------ la pasada

#: De qué fuente se piden las velas según lo que guardó el state.
FUENTE_POR_TIPO = {"cripto": "binance", "accion": "alpaca"}
#: Tope de velas por petición. Binance y Alpaca aceptan 1000.
MAXIMO_POR_PETICION = 1000


def velas_desde(simbolo: str, timeframe: str, desde: datetime, tipo: str = "cripto"):
    """Las velas posteriores a una decisión.

    Las APIs devuelven las ÚLTIMAS n velas, no «las de después de tal fecha», así que se pide
    con margen y se corta aquí. Si la decisión es tan vieja que no cabe en una petición, se
    devuelve lo que haya: es mejor evaluar con menos que no evaluar.
    """
    por_vela = TEMPORALIDADES[timeframe].minutos if timeframe in TEMPORALIDADES else 240
    pasados = (datetime.now() - desde).total_seconds() / 60
    cuantas = min(MAXIMO_POR_PETICION, max(VELAS_MINIMAS, int(pasados / por_vela) + 5))
    velas = fuente(FUENTE_POR_TIPO.get(tipo, "binance")).get_candles(
        simbolo, timeframe, limit=cuantas)
    return velas[velas.index > desde]


def evaluar_pendientes(traer_velas=velas_desde) -> list[tuple[int, Veredicto]]:
    """Evalúa lo que falta y lo escribe en la bitácora. Devuelve lo que hizo.

    Reevalúa lo que quedó `sin resolver`, porque una operación que seguía viva la semana
    pasada puede haber terminado ya. Lo demás no se vuelve a tocar.
    """
    hechos = []
    for fila in journal.para_evaluar(estados_vivos=(SIN_RESOLVER, SIN_DATOS)):
        try:
            velas = traer_velas(fila["simbolo"], fila["timeframe"] or "4h",
                                datetime.fromisoformat(fila["fecha"]),
                                fila.get("tipo_de_activo") or "cripto")
        except Exception as e:                       # una fuente caída no para la pasada
            hechos.append((fila["id"], Veredicto(
                SIN_DATOS, detalle=f"No pude traer las velas: {config.redact(str(e))[:200]}")))
            continue
        v = evaluar(fila, velas)
        journal.anotar_veredicto(fila["id"], v)
        hechos.append((fila["id"], v))
    return hechos
