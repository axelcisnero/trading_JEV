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

#: Margen de centavos al comparar la compra con el capital, para que los redondeos del par
#: no disparen un veto.
HOLGURA = 0.01


@dataclass(frozen=True)
class Veto:
    """Por qué se detiene, dicho como se le enseña a Axel."""
    regla: str
    motivo: str

    def como_dict(self) -> dict:
        return {"regla": self.regla, "motivo": self.motivo}


def _ultima_vela_es_vieja(df: pd.DataFrame, timeframe: str) -> timedelta | None:
    """Devuelve cuánto hace de la última vela si pasó de la cuenta, o None si va al día."""
    if df is None or df.empty or not isinstance(df.index, pd.DatetimeIndex):
        return None
    ultima = df.index[-1]
    if ultima.tzinfo is None:
        ultima = ultima.tz_localize("UTC")
    antiguedad = datetime.now(timezone.utc) - ultima.to_pydatetime()
    limite = timedelta(minutes=minutos(timeframe) * VELAS_DE_RETRASO)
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

    if estado_mercado is not None and not estado_mercado[0]:
        vetos.append(Veto(
            "La bolsa está cerrada",
            "Una orden puesta fuera de horario se llena a la apertura, al precio que haya "
            "entonces, que puede no tener nada que ver con el de ahora. El stop se calculó "
            "con este precio."))

    vieja = _ultima_vela_es_vieja(df, timeframe)
    if vieja is not None:
        horas = vieja.total_seconds() / 3600
        cuanto = f"{horas:.0f} horas" if horas >= 1 else f"{vieja.total_seconds() / 60:.0f} minutos"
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
            f"Llevas {perdido_hoy:.2f} perdidos hoy, y el límite que te pusiste es "
            f"{riesgo_maximo_diario:.2f}. Mañana sigue habiendo mercado."))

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
