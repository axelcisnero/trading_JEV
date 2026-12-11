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

#: Columnas añadidas después de las primeras bitácoras (E5). Se agregan con ALTER TABLE para
#: no perder lo que Axel ya tenía registrado.
COLUMNAS_NUEVAS = {
    "entorno": "TEXT",          # binance_testnet | alpaca_paper | binance_real
    "orden_id": "TEXT",         # lo que devolvió el bróker, para poder seguirla
    "orden_estado": "TEXT",
    "orden_cliente_id": "TEXT",  # el id que impide duplicar
    "orden_crudo": "TEXT",
    # Las salidas van en columnas propias: escribirlas encima de las de la entrada perdía el
    # identificador de la compra, y con él la protección contra comprar dos veces.
    "salidas_id": "TEXT",
    "salidas_estado": "TEXT",
    "salidas_crudo": "TEXT",
    # Los números EXACTOS que se mandaron. Las salidas se calculan desde aquí, no desde la
    # decisión de la pantalla, que se recalcula en cada rerun: proteger una cantidad distinta
    # de la que se compró deja parte de la posición al aire.
    "orden_enviada": "TEXT",
}


def _conn():
    c = sqlite3.connect(config.JOURNAL_DB)
    c.execute(SCHEMA)
    tiene = {f[1] for f in c.execute("PRAGMA table_info(decisiones)")}
    for col, tipo in COLUMNAS_NUEVAS.items():
        if col not in tiene:
            c.execute(f"ALTER TABLE decisiones ADD COLUMN {col} {tipo}")
    return c


def anotar_orden(id_: int, entorno: str, resultado, cliente_id: str = "",
                 enviada: dict | None = None) -> None:
    """Deja la orden colgada de la decisión que la produjo.

    Se guarda también la respuesta cruda del bróker: si algo sale raro, lo que cuenta es lo
    que contestó el bróker, no lo que la pantalla enseñó.
    """
    with _conn() as c:
        c.execute("UPDATE decisiones SET entorno=?, orden_id=?, orden_estado=?,"
                  " orden_cliente_id=?, orden_crudo=? WHERE id=?",
                  (entorno, resultado.id_broker, resultado.estado, cliente_id,
                   json.dumps(resultado.crudo, ensure_ascii=False, default=str), id_))
        if enviada is not None:
            c.execute("UPDATE decisiones SET orden_enviada=? WHERE id=?",
                      (json.dumps(enviada, ensure_ascii=False, default=str), id_))


def anotar_salidas(id_: int, resultado) -> None:
    """La OCO o el bracket, en sus propias columnas.

    Antes compartía columnas con la entrada, así que anotar las salidas borraba el `orderId`
    de la compra: el panel dejaba de saber que había una orden puesta y volvía a ofrecer
    mandarla.
    """
    with _conn() as c:
        c.execute("UPDATE decisiones SET salidas_id=?, salidas_estado=?, salidas_crudo=?"
                  " WHERE id=?",
                  (resultado.id_broker, resultado.estado,
                   json.dumps(resultado.crudo, ensure_ascii=False, default=str), id_))


def salidas_de(id_: int) -> dict | None:
    """Si esta operación ya tiene puestas sus salidas."""
    with _conn() as c:
        fila = c.execute("SELECT salidas_id, salidas_estado FROM decisiones WHERE id=?",
                         (id_,)).fetchone()
    if not fila or not fila[0]:
        return None
    return dict(zip(("salidas_id", "salidas_estado"), fila))


def orden_de(id_: int) -> dict | None:
    """Lo que se mandó por una decisión, si se mandó algo. Para no duplicar tras recargar."""
    with _conn() as c:
        fila = c.execute("SELECT entorno, orden_id, orden_estado, orden_cliente_id,"
                         " orden_enviada, orden_crudo FROM decisiones WHERE id=?",
                         (id_,)).fetchone()
    if not fila or not fila[1]:
        return None
    d = dict(zip(("entorno", "orden_id", "orden_estado", "orden_cliente_id", "orden_enviada",
                  "orden_crudo"), fila))
    d["enviada"] = json.loads(d.pop("orden_enviada") or "null")
    d["crudo"] = json.loads(d.pop("orden_crudo") or "null") or {}
    return d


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
