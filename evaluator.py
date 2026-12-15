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

#: Geometría con la que el sistema construye una operación (`decision.py`): el stop a
#: 1,5 ATR y el objetivo al doble de lo arriesgado. El contrafactual de un «no comprar»
#: usa ESTA misma, para medir con la misma vara que una compra de verdad.
ATR_MULT, RR = 1.5, 2.0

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
SIN_DESENLACE = "sin desenlace"      # ni objetivo ni stop en todo el horizonte
NO_DECIDIO = "no decidió"            # el sistema se apartó: no es ni acierto ni fallo suyo
SIN_DATOS = "sin datos"
#: Todavía no ha pasado el tiempo: no es un veredicto, es un «vuelve luego». Tiene estado
#: propio porque `para_evaluar` salta cualquier fila ya sellada, así que guardar esto como
#: «sin datos» congelaba para siempre una decisión cuyo único problema era ser reciente.
AUN_PRONTO = "aún pronto"

#: Acciones en las que el sistema NO emitió un juicio sobre el mercado. «REVISIÓN MANUAL» es
#: el sistema diciendo «esto lo miras tú», y «DETENIDO POR RIESGO» es un tope de riesgo que
#: salta pase lo que pase en el gráfico. Apuntarse esas como aciertos sería apuntarse los
#: aciertos de las veces que se calló.
SIN_JUICIO = ("REVISIÓN MANUAL", "DETENIDO POR RIESGO")

#: Los que cuentan para el win rate. El resto no es ni acierto ni fallo, y mezclarlos sería
#: justo la clase de cuenta que hace parecer bueno a un sistema que no lo es.
RESUELTOS = (GANO, PERDIO, BIEN_FUERA, SE_ESCAPO)
ACIERTOS = (GANO, BIEN_FUERA)


def a_utc(cuando: datetime) -> pd.Timestamp:
    """La fecha de la bitácora, en UTC.

    `journal.py` guarda `datetime.now()` SIN zona, o sea hora local del PC de Axel, que va
    5 horas por detrás de UTC; las velas de Binance vienen en UTC, también sin zona.
    Compararlas a pelo mete en la ventana velas ANTERIORES a la decisión —en 15m, cinco
    horas de ellas— justo donde se decide si la entrada se llenó y si saltó el stop. El
    proyecto ya resuelve esto igual en `agents/riesgo.py` y en `chart.py`.
    """
    if cuando.tzinfo is None:
        cuando = cuando.astimezone()          # naive = hora local de esta máquina
    return pd.Timestamp(cuando).tz_convert("UTC").tz_localize(None)


def _en_utc(velas):
    """El índice de las velas en UTC sin zona, venga como venga."""
    if velas is None or velas.empty:
        return velas
    idx = velas.index
    if getattr(idx, "tz", None) is not None:
        velas = velas.set_axis(idx.tz_convert("UTC").tz_localize(None))
    return velas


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
                      velas: pd.DataFrame, limite: int,
                      entrada_inmediata: bool = False) -> Veredicto:
    """Una compra con entrada límite: ¿se llenó? y después, ¿qué tocó primero?

    Recorre vela a vela en vez de mirar máximos y mínimos del tramo entero, porque el ORDEN
    importa: tocar el stop el martes y el objetivo el viernes es una pérdida, aunque el
    máximo del tramo esté por encima del objetivo.
    """
    if velas is None or velas.empty:
        return Veredicto(AUN_PRONTO, detalle="No hay velas posteriores a la decisión todavía.")

    velas = _en_utc(velas)
    dentro = velas.iloc[:limite]
    lleno = entrada_inmediata
    for n, (_, v) in enumerate(dentro.iterrows(), start=1):
        recien = False
        if not lleno:
            # Orden límite de compra: se llena si el precio baja hasta ella.
            if v["low"] <= entrada:
                lleno = recien = True
            else:
                continue
        toca_tp = v["high"] >= take_profit
        toca_sl = v["low"] <= stop
        if recien and toca_tp:
            # La vela que llena Y toca el objetivo es el MISMO caso ambiguo de siempre, y yo
            # lo estaba regalando como ganada. Dentro de esa vela no se sabe si el precio bajó
            # hasta la entrada y LUEGO subió al objetivo, o si venía de arriba y la entrada se
            # llenó al final. Como `decision.py` pone la entrada en el precio del momento, el
            # llenado cae casi siempre en la primera vela: era el camino más transitado.
            return Veredicto(
                AMBIGUO, velas=n,
                detalle="En la misma vela se llenó la entrada y se tocó el objetivo. No se "
                        "sabe en qué orden pasó dentro de esa vela, así que no cuenta ni "
                        "como acierto ni como fallo.")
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
    abierta = (cierre - entrada) * cantidad
    if len(dentro) >= limite:
        # El plazo se acabó sin que pasara nada. NO es «es pronto»: ese texto era falso para
        # estas filas, y además nunca salían de ahí, así que se volvían a pedir a la API en
        # cada pasada para siempre.
        return Veredicto(SIN_DESENLACE, velas=len(dentro), pnl=abierta,
                         detalle=f"Se acabó el horizonte de {limite} velas sin tocar ni el "
                                 f"objetivo ni el stop. Ni acierto ni fallo: no pasó nada.")
    return Veredicto(SIN_RESOLVER, velas=len(dentro), pnl=abierta,
                     detalle=f"Después de {len(dentro)} velas sigue abierta, sin tocar "
                             f"objetivo ni stop. Todavía no cuenta.")


def niveles_contrafactuales(precio: float, atr: float) -> tuple[float, float]:
    """El stop y el objetivo que el sistema HABRÍA puesto, con la geometría de `decision.py`."""
    stop = precio - ATR_MULT * atr
    return stop, precio + RR * (precio - stop)


def evaluar_espera(precio: float, atr: float, velas: pd.DataFrame, limite: int) -> Veredicto:
    """Una decisión de NO comprar: ¿fue buena idea quedarse fuera?

    **Esto estaba mal y lo medí.** Antes comparaba la subida máxima con la bajada máxima del
    tramo contra un ATR: con eso, un «no comprar» echado a cara o cruz sacaba 56 % en BTCUSDT
    y 53 % en ETHUSDT sobre 400 momentos al azar. O sea que el número medía que los mercados
    suben, no que el sistema acertara. Para lo que Axel quiere —saber si fiarse— eso no vale.

    Ahora se mide con la MISMA vara que una compra de verdad: se construye la operación que
    el sistema habría puesto (entrada al precio del momento, stop a 1,5 ATR, objetivo al
    doble de lo arriesgado) y se mira qué habría tocado primero.

        habría ganado  -> «se escapó»: no entrar costó esa operación
        habría perdido -> «bien fuera»: no entrar ahorró esa pérdida

    Y si no habría tocado ninguno de los dos, es «sin desenlace» y NO cuenta como acierto:
    antes la rama por defecto era el acierto, que es como se fabrica un win rate bonito.
    """
    if velas is None or velas.empty:
        return Veredicto(AUN_PRONTO, detalle="No hay velas posteriores a la decisión todavía.")
    if not precio or precio <= 0:
        return Veredicto(SIN_DATOS, detalle="No guardé el precio de aquel momento.")
    if not atr or atr <= 0:
        return Veredicto(SIN_DATOS,
                         detalle="No guardé el ATR de aquel momento, y sin él no sé dónde "
                                 "habría puesto el stop.")

    stop, objetivo = niveles_contrafactuales(precio, atr)
    r = evaluar_operacion(precio, stop, objetivo, 0.0, velas, limite, entrada_inmediata=True)
    comun = dict(velas=r.velas, pnl=0.0)       # no hubo operación: no hay dinero que contar
    if r.estado == GANO:
        return Veredicto(SE_ESCAPO, **comun,
                         detalle=f"Si hubieras comprado, habrías llegado al objetivo "
                                 f"({objetivo:.4g}) en {r.velas} velas. No entrar costó esa.")
    if r.estado == PERDIO:
        return Veredicto(BIEN_FUERA, **comun,
                         detalle=f"Si hubieras comprado, habrías saltado por el stop "
                                 f"({stop:.4g}) en {r.velas} velas. No entrar la ahorró.")
    if r.estado == AMBIGUO:
        return Veredicto(AMBIGUO, **comun,
                         detalle="Si hubieras comprado, objetivo y stop caían en la misma "
                                 "vela y no se sabe cuál primero. No cuenta.")
    return Veredicto(SIN_DESENLACE, **comun,
                     detalle=f"Si hubieras comprado, en {r.velas} velas no habrías tocado "
                             f"ni el objetivo ({objetivo:.4g}) ni el stop ({stop:.4g}). "
                             f"No entrar no costó nada, pero tampoco demuestra nada.")


def _niveles_sanos(fila: dict) -> tuple[float, float, float] | None:
    """Los tres niveles de una compra, solo si forman una operación con sentido.

    Antes bastaba con que los tres tuvieran algún valor, y eso abría tres agujeros: una
    COMPRAR con un nivel vacío se evaluaba como «no comprar» y salía ACIERTO; con el objetivo
    por debajo de la entrada salía «ganó» con PnL negativo; y con el stop por encima salía
    «perdió» con PnL positivo, que encima sumaba a la curva del dinero. `decision.py` hoy
    garantiza el orden, pero el evaluador no puede dar por hecho lo que hizo otro módulo.
    """
    try:
        entrada = float(fila.get("entrada") or 0)
        stop = float(fila.get("stop") or 0)
        tp = float(fila.get("take_profit") or 0)
    except (TypeError, ValueError):
        return None
    if min(entrada, stop, tp) <= 0:
        return None
    if not (stop < entrada < tp):
        return None
    return entrada, stop, tp


def evaluar(fila: dict, velas: pd.DataFrame) -> Veredicto:
    """Despacha según lo que decidió el sistema aquel día."""
    # Lo primero, porque esperar no cambia nada aquí: decir «aún es pronto» de algo que no se
    # va a juzgar NUNCA es mentira, y además lo dejaba pidiéndose a la API en cada pasada.
    accion = str(fila.get("accion") or "").strip().upper()
    if any(accion.startswith(x) for x in SIN_JUICIO):
        return Veredicto(NO_DECIDIO, detalle=(
            "Aquí el sistema no se mojó: o te mandó mirarlo a ti, o saltó un tope de riesgo. "
            "No es un acierto ni un fallo suyo, así que no entra en las cuentas."))

    limite = cuantas_velas(fila.get("horizonte") or "", fila.get("timeframe") or "4h")
    velas = _en_utc(velas)
    if velas is not None and not velas.empty and len(velas) < limite:
        return Veredicto(SIN_RESOLVER, velas=len(velas),
                         detalle=f"El horizonte era de {limite} velas y solo han pasado "
                                 f"{len(velas)}. Aún es pronto para juzgarla.")

    # Se despacha por lo que DECIDIÓ el sistema, no por si hay números guardados.
    compro = accion.startswith("COMPRAR")
    niveles = _niveles_sanos(fila)
    if compro and niveles is None:
        return Veredicto(SIN_DATOS,
                         detalle="Decía COMPRAR pero los niveles guardados no forman una "
                                 "operación con sentido (entrada, stop y objetivo en orden). "
                                 "No la juzgo en vez de inventarme un resultado.")
    if niveles is not None and compro:
        return evaluar_operacion(*niveles, float(fila.get("cantidad") or 0), velas, limite)
    return evaluar_espera(float(fila.get("precio") or 0), float(fila.get("atr") or 0),
                          velas, limite)


# ------------------------------------------------------------------ resumen

@dataclass
class Resumen:
    """Las cuentas que se enseñan. Solo con lo resuelto."""
    total: int = 0
    resueltos: int = 0
    aciertos: int = 0
    pnl: float = 0.0            # SOLO lo resuelto; es lo que se enseña y lo que dibuja la curva
    pnl_abierto: float = 0.0    # lo que llevan las que siguen vivas, aparte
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
        if v.resuelto:
            # El PnL de las vivas es dinero que AÚN NO EXISTE. Sumarlo aquí hacía que la
            # métrica grande dijera +105 mientras la curva de al lado acababa en +6, en la
            # misma pantalla.
            r.pnl += v.pnl
            r.resueltos += 1
            r.aciertos += int(v.acerto)
        else:
            r.pnl_abierto += v.pnl
    return r


# ------------------------------------------------------------------ la pasada

#: De qué fuente se piden las velas según lo que guardó el state.
FUENTE_POR_TIPO = {"cripto": "binance", "accion": "alpaca"}
#: Tope de velas por petición. Binance y Alpaca aceptan 1000.
MAXIMO_POR_PETICION = 1000


def velas_desde(simbolo: str, timeframe: str, desde: datetime, tipo: str = "cripto"):
    """Las velas posteriores a una decisión.

    Las APIs devuelven las ÚLTIMAS n velas, no «las de después de tal fecha», así que se pide
    con margen y se corta aquí. Devuelve `(velas, completa)`: `completa` es False cuando la
    ventana no llega hasta la decisión, y entonces NO se puede juzgar, porque las velas que
    vuelven son de un tramo posterior y el veredicto parecería normal midiendo otra cosa.
    """
    por_vela = TEMPORALIDADES[timeframe].minutos if timeframe in TEMPORALIDADES else 240
    desde_utc = a_utc(desde)
    pasados = (pd.Timestamp.utcnow().tz_localize(None) - desde_utc).total_seconds() / 60
    cuantas = min(MAXIMO_POR_PETICION, max(VELAS_MINIMAS, int(pasados / por_vela) + 5))
    velas = _en_utc(fuente(FUENTE_POR_TIPO.get(tipo, "binance")).get_candles(
        simbolo, timeframe, limit=cuantas))
    if velas is None or velas.empty:
        return velas, False
    # ¿La ventana llega de verdad hasta la decisión? Si la decisión es tan vieja que no cabe
    # en una petición, lo que vuelve son velas de DESPUÉS del tramo que importa, y el
    # veredicto saldría con cara de normal («tocó el objetivo en 3 velas») midiendo otra cosa.
    completa = bool(velas.index[0] <= desde_utc)
    return velas[velas.index > desde_utc], completa


def evaluar_pendientes(traer_velas=velas_desde):
    """Evalúa lo que falta y lo escribe en la bitácora.

    Devuelve `(guardados, fallos)`. Los fallos son las que NO se pudieron mirar porque la
    fuente no respondió: no se guardan y se reintentan la próxima vez, y van aparte para que
    la pantalla no diga «revisadas 7» cuando tres se cayeron.

    Reevalúa lo que quedó `sin resolver`, porque una operación que seguía viva la semana
    pasada puede haber terminado ya, y lo que quedó `aún pronto`, que es una decisión recién
    tomada sobre la que todavía no ha pasado nada. Lo demás no se vuelve a tocar.
    """
    hechos, fallos = [], []
    for fila in journal.para_evaluar(estados_vivos=(SIN_RESOLVER, AUN_PRONTO)):
        try:
            velas, completa = traer_velas(fila["simbolo"], fila["timeframe"] or "4h",
                                          datetime.fromisoformat(fila["fecha"]),
                                          fila.get("tipo_de_activo") or "cripto")
        except Exception as e:                       # una fuente caída no para la pasada
            fallos.append((fila["id"], Veredicto(
                SIN_DATOS, detalle=f"No pude traer las velas: {config.redact(str(e))[:200]}")))
            continue
        if not completa:
            v = Veredicto(SIN_DATOS, detalle=(
                "Esta decisión es tan vieja que las velas de entonces ya no caben en una "
                "petición. Prefiero no juzgarla a juzgarla con el tramo equivocado."))
        else:
            v = evaluar(fila, velas)
        journal.anotar_veredicto(fila["id"], v)
        hechos.append((fila["id"], v))
    return hechos, fallos


# ------------------------------------------------------- ¿y esto es bueno o malo?

#: Cuántos momentos al azar se miran para la referencia. 300 da un número estable sin que la
#: pantalla se quede pensando.
MUESTRAS_BASE = 300


def linea_base(simbolo: str, timeframe: str, horizonte: str, tipo: str = "cripto",
               muestras: int = MUESTRAS_BASE) -> float | None:
    """Qué saca decir «no compres» AL AZAR en este activo, en porcentaje.

    Sin esto, un «aciertas el 70 %» no se puede interpretar: puede ser bueno, o puede ser lo
    que sale tirando una moneda. Con la medida anterior salía 56 % al azar en BTCUSDT, que es
    justo cómo un sistema inútil parece decente. Aquí la referencia se mide, no se supone.
    """
    import random
    limite = cuantas_velas(horizonte, timeframe)
    hist = _en_utc(fuente(FUENTE_POR_TIPO.get(tipo, "binance")).get_candles(
        simbolo, timeframe, limit=MAXIMO_POR_PETICION))
    if hist is None or len(hist) < limite + 30:
        return None
    aciertos = resueltas = 0
    for _ in range(muestras):
        i = random.randint(14, len(hist) - limite - 1)
        precio = float(hist.iloc[i]["close"])
        ventana = hist.iloc[i - 14:i]
        atr = float((ventana["high"] - ventana["low"]).mean())
        v = evaluar_espera(precio, atr, hist.iloc[i + 1:i + 1 + limite], limite)
        if v.resuelto:
            resueltas += 1
            aciertos += int(v.acerto)
    return (aciertos / resueltas * 100) if resueltas else None
