"""El tablero: ¿funciona esto? (RF9)

Lo mira Axel para decidir si se fía del sistema, así que la regla de toda esta pantalla es
**no aparentar saber más de lo que se sabe**. Con la bitácora casi vacía, la tentación es
enseñar un 0 % o una curva plana, y las dos cosas mienten: dicen «falla» donde la verdad es
«todavía no se sabe». Aquí eso se dice con palabras.

Los números salen de `evaluator`, que es quien mira las velas posteriores. Esta pantalla solo
cuenta y dibuja.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import estilo
import evaluator as ev
import journal

#: Tramos de confianza de Jev. La confianza mide lo clara que fue la lectura del state, NO la
#: probabilidad de ganar; si estos tramos no se parecen al acierto real, es justo el dato que
#: hay que ver.
TRAMOS = [(0.0, 0.4, "baja (0–0,4)"), (0.4, 0.7, "media (0,4–0,7)"), (0.7, 1.01, "alta (0,7–1)")]

#: Cómo se pinta cada estado, para que se lea de un vistazo.
#:
#: Antes era un emoji por estado. Ahora es el color del texto de la celda, que dice lo mismo
#: sin emoji: lo que pasó ya está escrito en la celda («ganó», «perdió», «sin resolver»), así
#: que el color solo acelera la lectura y no es lo único que lleva la información. Verde y
#: rojo siguen queriendo decir lo de siempre.
COLORES = {ev.GANO: estilo.SEMANTICOS["verde"], ev.BIEN_FUERA: estilo.SEMANTICOS["verde"],
           ev.PERDIO: estilo.SEMANTICOS["rojo"], ev.SE_ESCAPO: estilo.SEMANTICOS["rojo"],
           ev.AMBIGUO: estilo.PALETA["texto_suave"], ev.SIN_RESOLVER: estilo.PALETA["texto_suave"],
           ev.NO_SE_LLENO: estilo.PALETA["texto_suave"], ev.SIN_DATOS: estilo.PALETA["texto_suave"],
           ev.AUN_PRONTO: estilo.PALETA["texto_suave"],
           ev.SIN_DESENLACE: estilo.PALETA["texto_suave"],
           ev.NO_DECIDIO: estilo.PALETA["texto_suave"]}


def color_de(estado: str) -> str:
    """El color con que se escribe un estado en la tabla «Una por una»."""
    return f"color: {COLORES.get(estado, estilo.PALETA['texto'])}"


def fuera_de(texto: str) -> str:
    """Lo que venga de un error, sin markdown que pueda cambiar lo que se lee."""
    return str(texto).replace("*", "").replace("_", "").replace("`", "")[:300]


@st.cache_data(ttl=3600, show_spinner=False)
def _linea_base(simbolo: str, timeframe: str, horizonte: str, tipo: str) -> float | None:
    """Cacheada: una petición de velas por activo y hora, no una por rerun."""
    try:
        return ev.linea_base(simbolo, timeframe, horizonte, tipo)
    except Exception:
        return None


def _veredictos(df: pd.DataFrame) -> list[ev.Veredicto]:
    return [ev.Veredicto(r.auto_estado, int(r.auto_velas or 0), float(r.auto_pnl or 0.0))
            for r in df.itertuples()]


#: Qué entornos son dinero de mentira. `binance_real` no está, y no puede estarlo.
PRACTICA = ("binance_testnet", "alpaca_paper")


def _grupo_de(entorno) -> str:
    """En qué cubo cae una decisión: práctica, dinero de verdad, o nunca enviada."""
    if not entorno or (isinstance(entorno, float) and pd.isna(entorno)):
        return "Solo analizadas (no se envió ninguna orden)"
    return "Práctica (dinero de mentira)" if entorno in PRACTICA else "Dinero de verdad"


def _filtrar_por_entorno(df: pd.DataFrame) -> pd.DataFrame:
    """Deja elegir qué se cuenta, y dice en voz alta qué se está contando.

    El valor por defecto NO es «todo»: es el grupo con más decisiones, porque mezclar
    práctica con dinero de verdad en un mismo porcentaje no informa de nada. Cuando alguien
    elige mezclarlos a propósito, se avisa.
    """
    grupos = df["entorno"].map(_grupo_de)
    presentes = [g for g in ("Dinero de verdad", "Práctica (dinero de mentira)",
                             "Solo analizadas (no se envió ninguna orden)")
                 if (grupos == g).any()]
    if len(presentes) <= 1:
        if presentes:
            st.caption(f"Contando: {presentes[0].lower()}.")
        return df

    mayor = max(presentes, key=lambda g: int((grupos == g).sum()))
    opciones = presentes + ["Todo junto"]
    elegido = st.selectbox("Qué cuentan estos números", opciones,
                           index=opciones.index(mayor))
    if elegido == "Todo junto":
        st.warning("Estás juntando dinero de verdad con práctica. El porcentaje de abajo "
                   "mezcla las dos cosas, así que no es tu historial real.")
        return df
    return df[grupos == elegido]


def resumen_de(df: pd.DataFrame) -> ev.Resumen:
    return ev.resumir(_veredictos(df))


def por_grupo(df: pd.DataFrame, columna: str) -> pd.DataFrame:
    """Win rate y PnL por activo, por entorno o por lo que sea.

    Los grupos sin nada resuelto salen con «—», no con 0 %.
    """
    filas = []
    for valor, trozo in df.groupby(df[columna].fillna("(sin dato)")):
        r = resumen_de(trozo)
        filas.append({columna: valor, "decisiones": r.total, "resueltas": r.resueltos,
                      "aciertos": r.aciertos,
                      "win rate": "—" if r.win_rate is None else f"{r.win_rate:.0f}%",
                      "PnL": round(r.pnl, 2)})
    return pd.DataFrame(filas)


def por_confianza(df: pd.DataFrame) -> pd.DataFrame:
    """Acierto por tramo de confianza de Jev. Es la pregunta que calibra el sistema."""
    filas = []
    for bajo, alto, nombre in TRAMOS:
        trozo = df[(df.confianza >= bajo) & (df.confianza < alto)]
        r = resumen_de(trozo)
        filas.append({"confianza de Jev": nombre, "decisiones": r.total,
                      "resueltas": r.resueltos,
                      "acierto": "—" if r.win_rate is None else f"{r.win_rate:.0f}%"})
    return pd.DataFrame(filas)


def curva_pnl(df: pd.DataFrame) -> pd.DataFrame:
    """PnL acumulado por fecha, solo con lo resuelto."""
    hecho = df[df.auto_estado.isin(ev.RESUELTOS)].copy()
    if hecho.empty:
        return pd.DataFrame()
    hecho["fecha"] = pd.to_datetime(hecho.fecha)
    hecho = hecho.sort_values("fecha")
    hecho["PnL acumulado"] = hecho.auto_pnl.fillna(0.0).cumsum()
    return hecho.set_index("fecha")[["PnL acumulado"]]


# ------------------------------------------------------------------ pantalla

def _vara(trozo) -> tuple[str, str, str] | None:
    """Con qué temporalidad, horizonte y tipo comparar, o None si no hay una sola.

    Mezclar decisiones de 1h con otras de 4h y compararlas todas contra una única línea base
    da un número que no significa nada. Antes que enseñar ese número, no se enseña ninguno:
    es la misma regla de siempre, «el tablero nunca enseña un número que no sabe».
    """
    def _unico(columna, por_defecto=None):
        if columna not in trozo:
            return por_defecto
        valores = {str(v) for v in trozo[columna].dropna() if str(v).strip()}
        if len(valores) == 1:
            return valores.pop()
        return None if valores else por_defecto

    tf = _unico("timeframe")
    horizonte = _unico("horizonte")
    tipo = _unico("tipo_de_activo", "cripto")
    if not tf or not horizonte or not tipo:
        return None
    return tf, horizonte, tipo


#: Cómo se lee cada veredicto automático en pantalla. La bitácora sigue guardando la palabra
#: corta de `evaluator.py`: esto es solo cómo se enseña, para que el desplegable se entienda
#: sin que nadie lo explique al lado.
COMO_SE_LEE = {
    "ganó": "ganó: tocó tu objetivo",
    "perdió": "perdió: saltó el stop",
    "bien fuera": "bien fuera: acertó al no comprar",
    "se escapó": "se escapó: subió sin ti",
    "no se llenó": "no se llenó: nunca llegó a tu precio de entrada",
    "sin resolver": "sin resolver: todavía es pronto para juzgarla",
    "sin desenlace": "sin desenlace: no tocó ni objetivo ni stop",
    "no decidió": "no decidió: el sistema se apartó, no cuenta como acierto ni fallo",
    "ambiguo": "ambiguo: tocó objetivo y stop, y no se sabe en qué orden",
    "sin datos": "sin datos: faltaba algo para poder juzgarla",
}


def _como_se_lee(estado) -> str:
    return COMO_SE_LEE.get(estado, str(estado))


def pintar() -> None:
    """La pestaña entera."""
    st.subheader("¿Está funcionando esto?")
    st.caption("Lo calcula el programa solo, mirando qué hizo el precio DESPUÉS de cada "
               "decisión. No es lo que tú anotas a mano en «Mis operaciones».")

    if st.button("Revisar qué pasó después de cada decisión", type="primary"):
        with st.spinner("Comparando cada decisión con lo que hizo el precio…"):
            hechos, fallos = ev.evaluar_pendientes()
        st.success(f"Revisadas {len(hechos)} decisiones.")
        if fallos:
            # Antes estas se contaban como «revisadas» aunque no se hubiera guardado nada.
            st.warning(f"De {len(fallos)} no pude traer las velas; se reintentan la próxima "
                       f"vez. " + fuera_de(fallos[0][1].detalle))

    df = journal.evaluadas()
    if df.empty:
        st.info("Todavía no hay ninguna decisión revisada. Dale al botón de arriba: miro "
                "qué hizo el precio después de cada una y te digo si acertó.")
        return

    # Qué cuenta en los números de arriba. Antes contaba TODO junto, y eso convertía un
    # win rate de práctica en «tu historial»: con cincuenta operaciones de mentira y dos de
    # verdad, el porcentaje grande era el de mentira. Decir «aciertas el 64 %» cuando ese 64
    # sale de dinero que no existía es la clase de número que hace que alguien opere en
    # serio por una razón falsa.
    df = _filtrar_por_entorno(df)
    if df.empty:
        st.info("No hay decisiones revisadas de ese tipo todavía.")
        return

    r = resumen_de(df)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Decisiones", r.total)
    c2.metric("Ya se sabe", r.resueltos)
    c3.metric("Acertadas", "—" if r.win_rate is None else f"{r.win_rate:.0f}%")
    c4.metric("PnL (solo lo cerrado)", f"{r.pnl:+.2f}",
              help=("Solo el dinero de operaciones que ya terminaron. Lo que llevan las que "
                    f"siguen vivas va aparte: {r.pnl_abierto:+.2f}.") if r.pnl_abierto else None)

    # La referencia, que es lo que hace legible el porcentaje de arriba. Sin ella, «aciertas
    # el 74 %» puede ser bueno o puede ser exactamente lo que sale tirando una moneda.
    if r.win_rate is not None:
        activos = [a for a in df.simbolo.dropna().unique()][:2]
        for simbolo in activos:
            trozo = df[df.simbolo == simbolo]
            rs = resumen_de(trozo)
            if rs.win_rate is None:
                continue
            # La vara tiene que ser la MISMA con que se tomó la decisión. Antes el horizonte
            # y el tipo estaban escritos a mano («días (swing)», «cripto») y la temporalidad
            # salía de la fila más vieja. Mientras todo arrancaba en 4h+swing coincidía de
            # casualidad; desde que arranca en 1h+intradía, no. Medido en BTCUSDT: al azar
            # sale 85 % con 12 velas de 1h y 77 % con 30 de 4h. Ocho puntos de diferencia, y
            # hacia el lado que halaga: enseñaría «le saca 5 puntos al azar» cuando la cuenta
            # buena dice «3 por debajo».
            vara = _vara(trozo)
            if vara is None:
                st.info(f"**{simbolo}: {rs.win_rate:.0f}%.** No se enseña la comparación con "
                        f"el azar porque estas decisiones se tomaron con temporalidades u "
                        f"horizontes distintos, y entonces no hay una sola referencia que "
                        f"valga. Filtra por una temporalidad para verla.")
                continue
            tf, horizonte, tipo = vara
            base = _linea_base(simbolo, tf, horizonte, tipo)
            if base is None:
                continue
            margen = rs.win_rate - base
            if margen >= 5:
                st.success(f"**{simbolo}: {rs.win_rate:.0f}%**, y decidiendo al azar saldría "
                           f"{base:.0f}%. Le saca {margen:.0f} puntos al azar.")
            elif margen <= -5:
                st.error(f"**{simbolo}: {rs.win_rate:.0f}%**, y decidiendo al azar saldría "
                         f"{base:.0f}%. Está por DEBAJO del azar.")
            else:
                st.warning(f"**{simbolo}: {rs.win_rate:.0f}%**, y al azar saldría "
                           f"{base:.0f}%: prácticamente lo mismo. Con estos datos el sistema "
                           f"no está demostrando que aporte nada.")

    if r.resueltos == 0:
        st.warning(
            f"**Ninguna de las {r.total} se puede juzgar todavía.** No significa que vayan "
            f"mal: significa que aún no ha pasado el tiempo que tú mismo elegiste como "
            f"horizonte. Un «no comprar» a días necesita días para saber si acertó.")
    elif r.resueltos < 10:
        st.warning(
            f"Solo hay **{r.resueltos}** decisiones resueltas. Con tan pocas, el porcentaje "
            f"sube y baja muchísimo con cada una y no dice casi nada. A partir de unas 30 "
            f"empieza a significar algo.")

    curva = curva_pnl(df)
    if not curva.empty:
        st.markdown("**Cómo va el dinero**")
        st.line_chart(curva)

    st.markdown("**Por activo**")
    st.dataframe(por_grupo(df, "simbolo"), hide_index=True, width="stretch")

    if df.entorno.notna().any():
        st.markdown("**Por dónde se operó**")
        st.dataframe(por_grupo(df, "entorno"), hide_index=True, width="stretch")

    st.markdown("**¿Acierta más cuando Jev lo ve claro?**")
    st.caption("La confianza de Jev mide lo clara que fue la lectura, no la probabilidad de "
               "ganar. Si el acierto no sube con la confianza, es que hay que recalibrar.")
    st.dataframe(por_confianza(df), hide_index=True, width="stretch")

    st.markdown("**Una por una**")
    estados = sorted(df.auto_estado.dropna().unique())
    elegidos = st.multiselect("Enseñar solo", estados, default=estados,
                              format_func=_como_se_lee)
    activos = sorted(df.simbolo.dropna().unique())
    cual = st.multiselect("Activo", activos, default=activos)

    vista = df[df.auto_estado.isin(elegidos) & df.simbolo.isin(cual)].copy()
    vista["qué pasó"] = vista.auto_estado
    tabla = vista[["id", "fecha", "simbolo", "accion", "confianza", "qué pasó", "auto_velas",
                   "auto_pnl", "auto_detalle"]].rename(
        columns={"auto_velas": "velas", "auto_pnl": "PnL", "auto_detalle": "detalle"}
    ).sort_values("id", ascending=False)
    # Una celda de tabla no admite insignias ni CSS propio, así que el color va con el
    # estilizador de pandas, que es lo único que Streamlit sabe leer aquí.
    st.dataframe(tabla.style.map(color_de, subset=["qué pasó"]),
                 hide_index=True, width="stretch")
