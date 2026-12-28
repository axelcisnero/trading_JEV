"""Bitácora en SQLite: cada decisión y su resultado real, para medir si el sistema funciona."""
import json
import contextlib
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
    # El veredicto AUTOMÁTICO (E6) va en columnas propias y no toca `resultado` ni `pnl`,
    # que son lo que Axel escribe a mano en «Mis operaciones». Si el evaluador pisara eso,
    # una pasada automática borraría lo que él anotó, y es el mismo error que ya cometí una
    # vez con `orden_id`.
    "auto_estado": "TEXT",       # ganó | perdió | ambiguo | bien fuera | se escapó | ...
    "auto_velas": "INTEGER",     # cuántas velas tardó en resolverse
    "auto_pnl": "REAL",
    "auto_detalle": "TEXT",      # la frase que se le enseña a Axel
    "auto_fecha": "TEXT",        # cuándo se evaluó, para poder reevaluar lo que seguía vivo
    # El seguimiento contra el bróker (paso 6). Va aparte de `auto_*`, que es el evaluador
    # mirando velas: esto es lo que dice el bróker que PASÓ DE VERDAD con el dinero.
    "sig_estado": "TEXT",        # ganada | perdida | comprado, esperando salida | ...
    "sig_detalle": "TEXT",
    "sig_crudo": "TEXT",
    "sig_fecha": "TEXT",
}


#: A dónde escribe ahora mismo la bitácora. `None` = la de verdad, la de Axel.
#: Se cambia solo con `en_otra_bitacora`, nunca a mano.
_ruta: str | None = None


@contextlib.contextmanager
def en_otra_bitacora(ruta):
    """Escribe en otro archivo mientras dure el bloque.

    Existe para que reproducir días pasados no deje sus decisiones mezcladas con las que
    Axel tomó de verdad. Una reproducción no es una decisión suya: nadie la confirmó, nadie
    arriesgó nada, y contarla en su historial sería inflarlo con operaciones que no hizo.
    """
    global _ruta
    anterior = _ruta
    _ruta = str(ruta)
    try:
        yield
    finally:
        _ruta = anterior


def _conn():
    c = sqlite3.connect(_ruta or config.JOURNAL_DB)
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


def guardar(simbolo: str, tf: str, decision: dict, answers: dict, state: dict,
            fecha: "datetime | None" = None) -> int:
    """Anota una decisión. `fecha` solo para reproducir días pasados.

    Sin `fecha` se usa ahora, que es lo correcto para una decisión de verdad. Al reproducir
    un día pasado hay que pasar la suya, porque el evaluador mira las velas POSTERIORES a la
    fecha anotada: con la de hoy buscaría velas que todavía no existen y ninguna decisión se
    podría resolver nunca. Fallaba en silencio, que es lo peor: 78 decisiones guardadas y
    cero evaluables, sin un solo error por ninguna parte.
    """
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO decisiones (fecha, simbolo, timeframe, accion, puntaje, confianza, entrada, stop,"
            " take_profit, cantidad, answers, state) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            ((fecha or datetime.now()).isoformat(timespec="seconds"), simbolo, tf, decision["accion"],
             decision.get("puntaje"), decision.get("confianza"), decision.get("entrada"),
             decision.get("stop"), decision.get("take_profit"), decision.get("cantidad"),
             json.dumps(answers, ensure_ascii=False), json.dumps(state, ensure_ascii=False)),
        )
        return cur.lastrowid


def anotar_veredicto(id_: int, v) -> None:
    """Guarda lo que dijo el evaluador. Nunca toca `resultado` ni `pnl`."""
    with _conn() as c:
        c.execute("UPDATE decisiones SET auto_estado=?, auto_velas=?, auto_pnl=?,"
                  " auto_detalle=?, auto_fecha=? WHERE id=?",
                  (v.estado, v.velas, v.pnl, v.detalle,
                   datetime.now().isoformat(timespec="seconds"), id_))


def para_evaluar(estados_vivos=()) -> list[dict]:
    """Las decisiones que hay que evaluar: las que nunca se evaluaron y las que quedaron
    sin resolver, porque esas pueden haberse resuelto desde entonces."""
    with _conn() as c:
        c.row_factory = sqlite3.Row
        filas = c.execute(
            "SELECT id, fecha, simbolo, timeframe, accion, entrada, stop, take_profit,"
            " cantidad, state, auto_estado FROM decisiones ORDER BY id").fetchall()
    pendientes = []
    for f in filas:
        if f["auto_estado"] and f["auto_estado"] not in estados_vivos:
            continue
        st = json.loads(f["state"]) if f["state"] else {}
        ind = st.get("indicadores") or {}
        pendientes.append({
            "id": f["id"], "fecha": f["fecha"], "simbolo": f["simbolo"],
            "timeframe": f["timeframe"], "accion": f["accion"],
            "entrada": f["entrada"], "stop": f["stop"], "take_profit": f["take_profit"],
            "cantidad": f["cantidad"], "horizonte": st.get("horizonte") or "",
            "precio": ind.get("precio"), "atr": ind.get("atr14"),
            # 'cripto' o 'accion': dice de qué fuente hay que pedir las velas.
            "tipo_de_activo": st.get("tipo_de_activo") or "cripto",
        })
    return pendientes


def anotar_seguimiento(id_: int, estado: str, detalle: str, crudo: dict | None = None) -> None:
    """Lo que dijo el bróker. No toca `resultado` ni `pnl`: de eso se encarga quien decida
    cerrarla, y solo si Axel no lo había anotado ya a mano."""
    with _conn() as c:
        c.execute("UPDATE decisiones SET sig_estado=?, sig_detalle=?, sig_crudo=?,"
                  " sig_fecha=? WHERE id=?",
                  (estado, detalle, json.dumps(crudo or {}, ensure_ascii=False, default=str),
                   datetime.now().isoformat(timespec="seconds"), id_))


#: Lo que el seguimiento considera terminado. Lo demás se sigue mirando.
CERRADAS = ("ganada", "perdida", "cancelada")


def abiertas() -> list[dict]:
    """Las operaciones con orden mandada que todavía pueden cambiar.

    Una operación sale de aquí cuando el bróker dice que acabó **y además quedó anotada** con
    su resultado. Antes bastaba lo primero, y eso abría un agujero feo: si el bróker decía
    «ganada» pero no se podían leer las ejecuciones, la fila se retiraba SIN cerrarse (sin
    resultado, sin PnL, fuera de las estadísticas, fuera de `perdido_hoy()` y sin que nadie
    volviera a preguntar por ella nunca). El dinero se perdía de vista en silencio.
    """
    with _conn() as c:
        c.row_factory = sqlite3.Row
        filas = c.execute(
            "SELECT id, simbolo, entorno, orden_id, orden_estado, salidas_id, salidas_estado,"
            " salidas_crudo, orden_enviada, resultado, sig_estado FROM decisiones"
            " WHERE orden_id IS NOT NULL AND orden_id != '' ORDER BY id").fetchall()
    abiertas_ = []
    for f in filas:
        acabada = str(f["sig_estado"] or "") in CERRADAS
        anotada = bool(str(f["resultado"] or "").strip())
        if acabada and anotada:
            continue
        d = dict(f)
        enviada = json.loads(f["orden_enviada"]) if f["orden_enviada"] else {}
        d["quote"] = enviada.get("quote") or "USDT"
        d["salidas_crudo"] = json.loads(f["salidas_crudo"]) if f["salidas_crudo"] else {}
        abiertas_.append(d)
    return abiertas_


def evaluadas() -> pd.DataFrame:
    """Todo lo evaluado, para el dashboard.

    Trae tambien `horizonte` y `tipo_de_activo`, que no son columnas sino que viven dentro
    del JSON de `state`. El tablero los necesita para medir la linea base del azar con la
    MISMA vara con que se tomo cada decision: 12 velas de 1h y 30 de 4h no dan el mismo
    porcentaje al azar, ni de lejos.
    """
    with _conn() as c:
        df = pd.read_sql_query(
            "SELECT id, fecha, simbolo, timeframe, accion, confianza, entorno, entrada, stop,"
            " take_profit, cantidad, auto_estado, auto_velas, auto_pnl, auto_detalle,"
            " resultado, pnl, state FROM decisiones WHERE auto_estado IS NOT NULL"
            " ORDER BY id", c)

    def _del_state(crudo, clave, por_defecto=""):
        if not crudo:
            return por_defecto
        try:
            return json.loads(crudo).get(clave) or por_defecto
        except (ValueError, TypeError):
            return por_defecto

    df["horizonte"] = df["state"].map(lambda s: _del_state(s, "horizonte"))
    df["tipo_de_activo"] = df["state"].map(lambda s: _del_state(s, "tipo_de_activo", "cripto"))
    return df.drop(columns=["state"])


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
