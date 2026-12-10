"""Gestor de riesgo: los límites duros que están por encima de todo (RF10).

`decision.py` ya decide si se compra y cuánto. Esto es otra capa, y existe porque una decisión
puede ser correcta según las reglas y aun así ser mala idea: la bolsa está cerrada, las velas
son viejas, o hoy ya se perdió bastante.

Un **veto detiene el análisis aunque Jev diga comprar**. Son reglas en código, con números que
se pueden leer: ningún modelo participa en esto. Un veto nunca inventa una compra, solo la
impide, así que equivocarse por este lado cuesta una operación perdida, no dinero.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pandas as pd

from markets.base import minutos

#: Cuántas veces la duración de una vela puede pasar sin vela nueva antes de desconfiar.
#: Dos es poco para un feed con retraso de 15 minutos; tres deja margen y sigue cazando
#: un feed parado de verdad.
VELAS_DE_RETRASO = 3

#: Margen extra en bolsa: el plan gratis de Alpaca (feed IEX) puede ir 15 minutos por detrás.
RETRASO_DEL_FEED = timedelta(minutes=20)

#: En bolsa el reloj de pared no sirve para medir si un feed está parado, porque el calendario
#: tiene huecos más grandes que cualquier temporalidad: entre el cierre y la apertura siguiente
#: hay 17 horas, y un puente deja cinco días. El martes a las 9:35 la última vela de 4 h es la
#: de ayer al mediodía, y eso es correcto. Sin el calendario de sesiones lo único que se puede
#: afirmar sin equivocarse es que una semana entera sin una sola vela está roto.
#:
#: Es una comprobación floja, y a propósito: un veto que salta cada mañana con datos buenos se
#: acaba ignorando, y este existe para detener una compra de verdad. La versión fina necesita
#: saber cuándo abrió la última sesión, que es trabajo de E5 (el PRD ya pide que decision.py
#: conozca el horario).
HUECO_DE_CALENDARIO = timedelta(days=6)

#: Cuántos stops seguidos caben en un día antes de parar. Uno no: perder la operación que
#: arriesgaste es el plan, no una señal de que hoy no es tu día.
STOPS_POR_DIA = 3

#: Margen de centavos al comparar la compra con el capital, para que los redondeos del par
#: no disparen un veto.
HOLGURA = 0.01


def limite_diario(perfil) -> float:
    """Cuánto se puede perder en un día antes de parar.

    No es el riesgo de una operación: perder justo lo que arriesgaste es el plan, no una señal
    de que hoy no es tu día, y poner ahí el límite cerraría el día con el primer stop. Son
    tres stops seguidos, que ya es un patrón y no mala suerte.
    """
    return perfil.capital * perfil.riesgo_pct / 100 * STOPS_POR_DIA


@dataclass(frozen=True)
class Veto:
    """Por qué se detiene, dicho como se le enseña a Axel."""
    regla: str
    motivo: str

    def como_dict(self) -> dict:
        return {"regla": self.regla, "motivo": self.motivo}


def _margen(timeframe: str, es_bolsa: bool) -> timedelta:
    """Cuánto puede tardar en aparecer una vela nueva sin que sea señal de nada."""
    limite = timedelta(minutes=minutos(timeframe) * VELAS_DE_RETRASO)
    if not es_bolsa:
        return limite                      # cripto no para: tres velas es de sobra
    return max(limite + RETRASO_DEL_FEED, HUECO_DE_CALENDARIO)


def _ultima_vela_es_vieja(df: pd.DataFrame, timeframe: str,
                          es_bolsa: bool = False) -> timedelta | None:
    """Devuelve cuánto hace de la última vela si pasó de la cuenta, o None si va al día."""
    if df is None or df.empty or not isinstance(df.index, pd.DatetimeIndex):
        return None
    ultima = df.index[-1]
    if ultima.tzinfo is None:
        ultima = ultima.tz_localize("UTC")
    antiguedad = datetime.now(timezone.utc) - ultima.to_pydatetime()
    limite = _margen(timeframe, es_bolsa)
    return antiguedad if antiguedad > limite else None


def revisar(decision: dict, *, df: pd.DataFrame | None = None, timeframe: str = "4h",
            estado_mercado: tuple[bool, str] | None = None,
            capital: float = 0.0, perdido_hoy: float = 0.0,
            riesgo_maximo_diario: float = 0.0) -> list[Veto]:
    """Los vetos que apliquen. Lista vacía = adelante.

    Solo se revisa lo que de verdad va a terminar en una orden: si la decisión no es comprar,
    no hay nada que detener.
    """
    if decision.get("accion") != "COMPRAR":
        return []

    vetos: list[Veto] = []

    es_bolsa = estado_mercado is not None
    abierto = estado_mercado[0] if es_bolsa else None

    # Solo se detiene si SE SABE que está cerrada. Con `None` (el reloj no respondió) la
    # pantalla ya avisa de que no se pudo comprobar; convertir un fallo de red en un veto le
    # daría a Axel un motivo falso.
    if abierto is False:
        vetos.append(Veto(
            "La bolsa está cerrada",
            "Una orden puesta fuera de horario se llena a la apertura, al precio que haya "
            "entonces, que puede no tener nada que ver con el de ahora. El stop se calculó "
            "con este precio."))

    vieja = _ultima_vela_es_vieja(df, timeframe, es_bolsa)
    if vieja is not None:
        horas = vieja.total_seconds() / 3600
        cuanto = (f"{horas / 24:.0f} días" if horas >= 48 else
                  f"{horas:.0f} horas" if horas >= 1 else
                  f"{vieja.total_seconds() / 60:.0f} minutos")
        vetos.append(Veto(
            "Los datos están viejos",
            f"La última vela es de hace {cuanto}, demasiado para una temporalidad de "
            f"{timeframe}. Decidir sobre un precio que ya no existe es decidir a ciegas."))

    # Esto no es una política, es una red: `decision.py` ya topa la cantidad al capital, así
    # que gastarse casi todo es normal y correcto en spot (el stop es lo que limita la pérdida,
    # no el tamaño). Lo que nunca puede pasar es comprar con dinero que no está, y si algún día
    # pasa por un error de cálculo, mejor que salte aquí que en el bróker.
    notional = float(decision.get("notional") or 0)
    if capital > 0 and notional > capital + HOLGURA:
        vetos.append(Veto(
            "La compra no cabe en tu dinero",
            f"La orden son {notional:.2f} y solo tienes {capital:.2f}. Esto no debería poder "
            f"pasar: es spot, sin apalancamiento. No pongas la orden y avisa."))

    if riesgo_maximo_diario > 0 and perdido_hoy >= riesgo_maximo_diario:
        vetos.append(Veto(
            "Ya perdiste bastante hoy",
            f"Llevas {perdido_hoy:.2f} perdidos hoy en operaciones cerradas, y el límite son "
            f"{riesgo_maximo_diario:.2f}, que es {STOPS_POR_DIA} stops. Mañana sigue habiendo "
            f"mercado."))

    return vetos


def aplicar(decision: dict, vetos: list[Veto]) -> dict:
    """La decisión con el veto puesto: deja de ser COMPRAR y dice por qué.

    No se borran los números (entrada, stop, cantidad): sirven para entender qué se detuvo, y
    el gráfico sigue pudiendo dibujar lo que se habría hecho. Lo que cambia es la acción.
    """
    if not vetos:
        return decision

    d = dict(decision)
    d["accion"] = "DETENIDO POR RIESGO"
    d["vetos"] = [v.como_dict() for v in vetos]
    d["notas"] = list(d.get("notas", [])) + [
        f"Jev veía compra, pero {v.regla.lower()}: {v.motivo}" for v in vetos]
    return d
