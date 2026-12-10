"""Bitácora en SQLite: cada decisión y su resultado real, para medir si el sistema funciona."""
import json
import sqlite3
from datetime import datetime

import pandas as pd

import config

SCHEMA = """CREATE TABLE IF NOT EXISTS decisiones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT, simbolo TEXT, timeframe TEXT, accion TEXT,
    puntaje REAL, confianza REAL,
    entrada REAL, stop REAL, take_profit REAL, cantidad REAL,
    answers TEXT, state TEXT,
    resultado TEXT, pnl REAL, notas TEXT
)"""


def _conn():
    c = sqlite3.connect(config.JOURNAL_DB)
    c.execute(SCHEMA)
    return c


def guardar(simbolo: str, tf: str, decision: dict, answers: dict, state: dict) -> int:
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO decisiones (fecha, simbolo, timeframe, accion, puntaje, confianza, entrada, stop,"
            " take_profit, cantidad, answers, state) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (datetime.now().isoformat(timespec="seconds"), simbolo, tf, decision["accion"],
             decision.get("puntaje"), decision.get("confianza"), decision.get("entrada"),
             decision.get("stop"), decision.get("take_profit"), decision.get("cantidad"),
             json.dumps(answers, ensure_ascii=False), json.dumps(state, ensure_ascii=False)),
        )
        return cur.lastrowid


def listar() -> pd.DataFrame:
    with _conn() as c:
        return pd.read_sql_query(
            "SELECT id, fecha, simbolo, timeframe, accion, puntaje, confianza, entrada, stop,"
            " take_profit, cantidad, resultado, pnl, notas FROM decisiones ORDER BY id DESC", c)


def actualizar_resultado(id_: int, resultado: str, pnl: float, notas: str = ""):
    with _conn() as c:
        c.execute("UPDATE decisiones SET resultado=?, pnl=?, notas=? WHERE id=?",
                  (resultado, pnl, notas, id_))


def perdido_hoy() -> float:
    """Cuánto se lleva perdido hoy, en positivo. 0.0 si no hay nada cerrado en pérdida.

    Solo cuenta lo que Axel ya cerró y anotó en «Mis operaciones»: una operación abierta que
    va perdiendo no se sabe cómo acabará. Eso hace que la cuenta sea baja de más, y es la
    dirección segura para equivocarse, porque este número solo sirve para detener compras.
    """
    df = listar()
    if df.empty:
        return 0.0
    hoy = datetime.now().date().isoformat()
    de_hoy = df[df.fecha.astype(str).str.startswith(hoy) & df.pnl.notna()]
    perdidas = de_hoy.pnl[de_hoy.pnl < 0].sum()
    return round(abs(float(perdidas)), 2)


def estadisticas() -> dict:
    df = listar()
    cerradas = df[df.resultado.isin(["ganada", "perdida", "breakeven"])]
    n = len(cerradas)
    return {
        "operaciones_cerradas": n,
        "win_rate_pct": round((cerradas.resultado == "ganada").mean() * 100, 1) if n else None,
        "pnl_total": round(cerradas.pnl.sum(), 2) if n else 0.0,
    }
