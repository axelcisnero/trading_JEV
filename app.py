"""Jev Trader — pantalla principal.

Arrancar con doble clic en «Jev Trader.bat», o:  streamlit run app.py

Esta pantalla solo pregunta y muestra. Quien decide es jev.py (las preguntas a Jev)
y decision.py (las reglas y el tamaño de la posición).
"""
import streamlit as st

import auth
import chart
import config
import decision as dec
import indicators
import jev
import journal
import llm
from markets import etiquetas, fuente

st.set_page_config(page_title="Jev Trader", page_icon="📈", layout="wide")

# El login va antes que todo lo demás: si la cuenta no está autorizada no se carga nada,
# ni el mercado, ni Jev, ni la bitácora (RF1). En el PC de Axel no hay login y esto no estorba.
if not auth.sesion_valida():
    st.stop()

ss = st.session_state

def moneda_de(mercado: str) -> str:
    """En qué se cuenta el dinero en ese mercado. Con acciones no son USDT, son dólares."""
    return "USD" if mercado == "Acciones de EE. UU." else "USDT"


#: Cómo se le describe el mercado a Jev dentro del state. No es decoración: Jev decide sobre
#: esto, y decirle "Binance spot" cuando se está mirando una acción es meterle un dato falso.
DESCRIPCION_MERCADO = {
    "binance": "Binance spot (solo compras, sin apalancamiento)",
    "alpaca": "Acciones de EE. UU. al contado, en horario de bolsa "
              "(solo compras, sin apalancamiento)",
}

#: Qué se puede mirar, por mercado. La clave de dentro es lo que ve Axel; el valor, el símbolo
#: tal cual lo pide la API. Quien quiera otro lo escribe: el selector acepta lo que no esté.
ACTIVOS = {
    "Cripto": ("binance", {
        "Bitcoin (BTC)": "BTCUSDT",
        "Ethereum (ETH)": "ETHUSDT",
        "Solana (SOL)": "SOLUSDT",
        "BNB": "BNBUSDT",
        "XRP": "XRPUSDT",
        "Cardano (ADA)": "ADAUSDT",
        "Dogecoin (DOGE)": "DOGEUSDT",
    }),
    "Acciones de EE. UU.": ("alpaca", {
        "Apple (AAPL)": "AAPL",
        "Nvidia (NVDA)": "NVDA",
        "Microsoft (MSFT)": "MSFT",
        "Tesla (TSLA)": "TSLA",
        "Amazon (AMZN)": "AMZN",
        "S&P 500 (SPY)": "SPY",
        "Nasdaq 100 (QQQ)": "QQQ",
    }),
}

# Las seis temporalidades del PRD (RF3). Las etiquetas viven en markets/base.py.
TEMPORALIDADES = etiquetas(("15m", "1h", "4h", "1d", "1w", "1M"))

HORIZONTES = {
    "Unas horas (intradía)": "horas (intradía)",
    "Unos días (swing)": "días (swing)",
    "Unas semanas": "semanas",
}

PERFILES = {
    "Prudente": dict(riesgo_pct=0.5, umbral_confianza=0.6, zona_gris=0.10, min_prob_long=0.65,
                     min_tendencia_long=3.0, max_noticia_negativa=0.3, max_sobreextendido=0.5,
                     atr_mult=2.0, rr=2.5),
    "Normal": dict(riesgo_pct=1.0, umbral_confianza=0.5, zona_gris=0.15, min_prob_long=0.60,
                   min_tendencia_long=2.5, max_noticia_negativa=0.4, max_sobreextendido=0.6,
                   atr_mult=1.5, rr=2.0),
    "Atrevido": dict(riesgo_pct=2.0, umbral_confianza=0.4, zona_gris=0.15, min_prob_long=0.55,
                     min_tendencia_long=2.0, max_noticia_negativa=0.5, max_sobreextendido=0.7,
                     atr_mult=1.25, rr=1.5),
}
PERFIL_AYUDA = ["Pocas señales, stop ancho, arriesgas poco.",
                "Lo habitual: 1 % del capital por operación.",
                "Más señales y más riesgo. Solo cuando ya midas tus resultados."]

VEREDICTOS = {
    "COMPRAR": ("✅ Señal de compra", "green",
                "Se cumplen todas tus condiciones. Abajo tienes el precio, el stop y la cantidad exacta."),
    "REVISIÓN MANUAL": ("🟡 Dudoso — míralo tú", "orange",
                        "Casi todo apunta a comprar, pero Jev no lo ve claro. "
                        "Mira el gráfico o espera a la siguiente vela."),
    "SEÑAL BAJISTA — NO COMPRAR": ("🔻 El mercado apunta hacia abajo", "red",
                                   "No es momento de comprar. En spot no puedes ponerte corto."),
    "NO OPERAR": ("⛔ No operar ahora", "gray",
                  "Falta alguna condición. Quedarse fuera también es operar bien."),
}

ETIQUETAS_JEV = {
    "noticia_negativa": "Riesgo por noticias",
    "sentimiento_favorable": "Ánimo del mercado",
    "sobreextendido": "Precio estirado",
    "grafico_alcista": "Tu captura es alcista",
}


# ---------------- Ayudas ----------------

def nivel(p: float) -> str:
    return "bajo" if p < 0.34 else ("medio" if p < 0.67 else "alto")


def mensaje_error(e: Exception, simbolo: str = "") -> str:
    t = config.redact(str(e))
    if "No se pudo consultar Binance" in t:
        return (f"No pude leer el mercado. Puede que el par **{simbolo}** no exista en Binance spot "
                "(se escribe junto y en mayúsculas, por ejemplo BTCUSDT) o que no haya internet.")
    if "ALPACA_API" in t:
        return ("Faltan las claves de Alpaca en este PC, así que no puedo leer acciones. "
                "Mira la pestaña **Ayuda**. Cripto sigue funcionando sin claves.")
    if "Alpaca" in t:
        return (f"No pude leer **{simbolo}** en Alpaca. Comprueba que el símbolo existe y que "
                f"cotiza en una bolsa de EE. UU. (se escribe en mayúsculas, por ejemplo AAPL). "
                f"Detalle: {t}")
    if "JEV_API_KEY" in t:
        return "Falta la clave de Jev en este PC. Mira la pestaña **Ayuda**."
    return "Algo falló: " + t


@st.cache_data(ttl=120, show_spinner=False)
def cargar_mercado(simbolo: str, tf: str, nombre_fuente: str = "binance"):
    """Velas, resumen de indicadores y reglas del activo, vengan de donde vengan.

    Lo de arriba no sabe si es Binance o Alpaca: eso lo resuelve `markets/`.
    """
    m = fuente(nombre_fuente)
    df = m.get_candles(simbolo, tf)
    return df, indicators.summarize(df), m.get_rules(simbolo)


@st.cache_data(ttl=60, show_spinner=False)
def estado_del_mercado(nombre_fuente: str):
    """(abierto, aviso) o None si ese mercado no cierra nunca. Cacheado: es una llamada más."""
    return fuente(nombre_fuente).estado_mercado()


def aviso_mercado(nombre_fuente: str):
    """Dice si la bolsa está cerrada y si los datos llegan con retraso.

    Cripto no cierra, así que no se avisa de nada. Con acciones sí: operar sobre velas de una
    sesión que terminó, o sobre un precio de hace quince minutos, cambia lo que vale la decisión.
    """
    try:
        estado = estado_del_mercado(nombre_fuente)
    except Exception as e:
        st.warning(mensaje_error(e, ""))
        return
    if estado is None:
        return
    abierto, texto = estado
    (st.caption if abierto else st.warning)(texto)


def dibujar_grafico(contenedor, simbolo: str, tf: str, decision: dict | None = None,
                    nombre_fuente: str = "binance"):
    """Dibuja el gráfico de velas, con las líneas de la decisión si las hay.

    Se llama en cada rerun, pero las velas salen de `cargar_mercado`, que está cacheada, así
    que cambiar de temporalidad no vuelve a pedirle nada a Binance si ya se pidió hace poco.
    """
    with contenedor:
        try:
            df = cargar_mercado(simbolo, tf, nombre_fuente)[0]
        except Exception as e:
            st.info(f"Todavía no puedo dibujar **{simbolo}**: {mensaje_error(e, simbolo)}")
            return
        es_accion = fuente(nombre_fuente).tipo_activo == "accion"
        st.plotly_chart(chart.figura(df, decision, sin_fines_de_semana=es_accion), width="stretch",
                        config={"displayModeBar": False, "scrollZoom": False})


# ---------------- Barra lateral: dinero y estilo ----------------

with st.sidebar:
    st.header("Tu dinero")
    divisa = moneda_de(ss.get("mercado", "Cripto"))
    # `key` fijo: sin él, cambiar la divisa cambia la etiqueta, Streamlit lo toma por otro
    # widget y el capital vuelve a 100 sin avisar, recalculando un análisis ya guardado.
    capital = st.number_input(f"¿Cuánto puedes poner en esta operación? ({divisa})",
                              key="capital",
                              min_value=10.0, value=100.0, step=50.0)
    estilo = st.radio("Tu estilo", list(PERFILES), index=1, captions=PERFIL_AYUDA)
    cfg = dict(PERFILES[estilo])
    usar_cache = True

    with st.expander("Ajustes avanzados"):
        st.caption("Si no sabes qué tocar, no toques nada: el estilo de arriba ya los fija.")
        cfg["riesgo_pct"] = st.slider("Riesgo por operación (% del capital)", 0.25, 5.0,
                                      float(cfg["riesgo_pct"]), 0.25)
        cfg["rr"] = st.slider("Por cada 1 que arriesgo, quiero ganar", 1.0, 4.0, float(cfg["rr"]), 0.5)
        cfg["atr_mult"] = st.slider(
            "Distancia del stop (× volatilidad)", 0.5, 3.0, float(cfg["atr_mult"]), 0.25,
            help="Más alto = stop más lejos, cantidad menor y menos probable que te saquen por ruido.")
        cfg["umbral_confianza"] = st.slider("Claridad mínima de Jev", 0.0, 1.0,
                                            float(cfg["umbral_confianza"]), 0.05)
        cfg["min_prob_long"] = st.slider("Probabilidad mínima de que suba", 0.0, 1.0,
                                         float(cfg["min_prob_long"]), 0.05)
        cfg["min_tendencia_long"] = st.slider("Fuerza mínima de la tendencia (0-4)", 0.0, 4.0,
                                              float(cfg["min_tendencia_long"]), 0.25)
        cfg["max_noticia_negativa"] = st.slider("Riesgo máximo por noticias", 0.0, 1.0,
                                                float(cfg["max_noticia_negativa"]), 0.05)
        cfg["max_sobreextendido"] = st.slider("Precio estirado: máximo tolerado", 0.0, 1.0,
                                              float(cfg["max_sobreextendido"]), 0.05)
        usar_cache = st.checkbox(
            "Reutilizar análisis idénticos", value=True,
            help="Si vuelves a pedir exactamente lo mismo, se reutiliza la respuesta guardada.")

    perfil = dec.Perfil(capital=capital, **cfg)
    st.info(f"Si salta el stop pierdes como mucho "
            f"**{capital * cfg['riesgo_pct'] / 100:.2f} {divisa}**.")

    st.divider()
    jev_ok = config.jev_key_available()
    st.caption(("✅ Jev conectado" if jev_ok else "❌ Falta la clave de Jev — mira la pestaña Ayuda")
               + " · " + ("✅ Resumen con IA activo" if llm.available()
                          else "Resumen con IA: no configurado (opcional)"))

    auth.barra_de_sesion()

tab_analizar, tab_ops, tab_ayuda = st.tabs(["Analizar", "Mis operaciones", "Ayuda"])


# ================= ANALIZAR =================

with tab_analizar:
    st.title("Jev Trader")
    st.caption("Elige el activo, pega lo que esté pasando y pulsa Analizar. Te digo si hay compra, "
               "a qué precio, cuánto comprar y dónde poner el stop. Las órdenes las pones tú.")

    mercado = st.segmented_control("¿Qué quieres mirar?", list(ACTIVOS), default="Cripto",
                                   key="mercado") or "Cripto"
    nombre_fuente, catalogo = ACTIVOS[mercado]

    c1, c2, c3 = st.columns(3)
    # Un solo control: la lista se escribe para buscar, y lo que no esté se escribe entero.
    eleccion = c1.selectbox("Qué activo", list(catalogo), accept_new_options=True, key=f"activo_{mercado}",
                            help="Escribe para buscar. Si no está en la lista, escribe el símbolo "
                                 "tal cual lo usa el mercado: LINKUSDT en cripto, AMD en acciones.")
    simbolo = catalogo.get(eleccion) or str(eleccion).upper().strip()
    tf = TEMPORALIDADES[c2.selectbox("Temporalidad", list(TEMPORALIDADES), index=2)]
    horizonte = HORIZONTES[c3.selectbox("¿Cuánto aguantarías la operación?", list(HORIZONTES), index=1)]

    aviso_mercado(nombre_fuente)

    # El gráfico se dibuja aquí, pero se rellena al final del script: para entonces ya se sabe si
    # hay una decisión cuyas líneas pintar encima.
    contenedor_grafico = st.container()

    with st.expander("¿Está pasando algo? Noticias, redes y captura (opcional, pero mejora la decisión)"):
        n1, n2 = st.columns(2)
        noticias = n1.text_area("Noticias que has leído", height=150,
                                placeholder="Pega titulares o resúmenes, en español o inglés.")
        redes = n2.text_area("Qué se dice en redes", height=150,
                             placeholder="X, Reddit, Telegram, grupos...")
        captura = st.file_uploader("Captura de tu gráfico", type=["png", "jpg", "jpeg"],
                                   help="Opcional. Si la subes, Jev también mira el dibujo de las velas.")
        usar_llm = llm.available() and st.checkbox("Ordenar el texto con IA antes de enviarlo", value=True)

    if not jev_ok:
        st.error("No encuentro la clave de Jev en este PC, así que no puedo analizar. "
                 "En la pestaña **Ayuda** te explico cómo dejarla puesta.")

    if st.button("🔎 Analizar ahora", type="primary", width="stretch", disabled=not jev_ok):
        datos = None
        try:
            with st.spinner(f"Leyendo el mercado en {fuente(nombre_fuente).nombre}..."):
                datos = cargar_mercado(simbolo, tf, nombre_fuente)
        except Exception as e:
            st.error(mensaje_error(e, simbolo))

        if datos:
            df, ind, filtros = datos
            ctx = None
            if usar_llm and (noticias or redes):
                try:
                    with st.spinner("Ordenando tus noticias..."):
                        ctx = llm.preparar_contexto(simbolo, tf, ind, noticias, redes)
                except Exception as e:
                    st.warning("No pude usar la IA de texto, sigo sin ella. " + config.redact(str(e)))

            state = {
                "activo": simbolo,
                "mercado": DESCRIPCION_MERCADO[nombre_fuente],
                "timeframe": tf,
                "horizonte": horizonte,
                "indicadores": ind,
            }
            estado = estado_del_mercado(nombre_fuente)
            if estado is not None:
                abierto, texto = estado
                state["bolsa_abierta"] = abierto
                state["aviso_del_mercado"] = texto
            if ctx:
                state["contexto"] = {k: v for k, v in ctx.items() if k != "preguntas_para_el_usuario"}
            else:
                state["noticias"] = noticias or "(sin noticias)"
                state["redes_sociales"] = redes or "(sin datos)"

            img = captura.getvalue() if captura else None
            fmt = captura.name.rsplit(".", 1)[-1] if captura else "png"
            answers = None
            try:
                with st.spinner("Jev está decidiendo..."):
                    answers, debug = jev.ask(state, img, fmt, use_cache=usar_cache)
            except Exception as e:
                st.error(mensaje_error(e))

            if answers:
                tipo = fuente(nombre_fuente).tipo_activo
                d = dec.decidir(answers, ind, filtros, perfil, simbolo, tipo)
                # Las velas no se guardan: el gráfico las pide por su cuenta y cacheadas.
                ss.res = {"simbolo": simbolo, "tf": tf, "ind": ind, "filtros": filtros,
                          "fuente": nombre_fuente, "tipo_activo": tipo,
                          "answers": answers, "debug": debug, "ctx": ctx,
                          "journal_id": journal.guardar(simbolo, tf, d, answers, state)}

    # ---- Resultado (se recalcula si cambias el dinero o el estilo) ----
    if "res" in ss:
        r = ss.res
        a = r["answers"]
        d = dec.decidir(a, r["ind"], r["filtros"], perfil, r["simbolo"],
                        r.get("tipo_activo", "cripto"))
        titulo, color, explica = VEREDICTOS.get(d["accion"], (d["accion"], "gray", ""))

        st.divider()
        st.markdown(f"## :{color}[{titulo}]")
        st.write(f"**{r['simbolo']}** · {r['tf']} · {explica}")

        if d["accion"] == "COMPRAR":
            m = st.columns(4)
            m[0].metric("Compra a", f"{d['entrada']:g}")
            quote = r["filtros"]["quote"]
            m[1].metric("Stop loss", f"{d['stop']:g}", delta=f"-{d['perdida_max']:.2f} {quote}",
                        delta_color="inverse")
            m[2].metric("Objetivo", f"{d['take_profit']:g}",
                        delta=f"+{d['ganancia_obj']:.2f} {quote}")
            m[3].metric("Cantidad", f"{d['cantidad']:g}", help="Cuánto comprar del activo")
            st.caption(f"Son unos {d['notional']:.2f} {quote} de los {capital:.2f} que tienes.")

            with st.container(border=True):
                donde = "en Binance" if r.get("tipo_activo", "cripto") == "cripto" else "en tu bróker"
                st.markdown(f"#### Cómo poner la orden {donde}")
                for i, p in enumerate(d["pasos"], 1):
                    st.markdown(f"{i}. {p}")

        with st.container(border=True):
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Qué se cumplió y qué no**")
                for nombre, ok, detalle in d["checks"]:
                    st.markdown(f"{'✅' if ok else '❌'} **{nombre}** · {detalle}")
                for n in d["notas"]:
                    st.caption(n)
            with c2:
                st.markdown("**Cómo lo ve Jev**")
                dirn = a["direccion"]
                p_long = dirn["probabilities"].get("long", 0)
                st.markdown(f"Jev dice que **{dec.TRADUCCION.get(dirn['choice'], dirn['choice'])}**, "
                            f"y lo ve con una claridad del {dirn.get('confidence', 0):.0%}.")
                st.progress(p_long, text=f"Probabilidad de que suba: {p_long:.0%}")
                st.progress(a["fuerza_tendencia"]["score"] / 4,
                            text=f"Fuerza de la tendencia: {a['fuerza_tendencia']['score']:.1f} de 4")
                for k, et in ETIQUETAS_JEV.items():
                    if k in a:
                        v = a[k]["noul"]
                        st.progress(v, text=f"{et}: {v:.0%} ({nivel(v)})")
                st.caption("La claridad dice qué tan nítidos son los datos, no si vas a ganar.")

        if r.get("ctx"):
            with st.expander("Resumen de tus noticias (hecho con IA)"):
                st.write(r["ctx"].get("resumen_noticias", ""))
                if r["ctx"].get("riesgos"):
                    st.warning("Riesgos: " + " · ".join(r["ctx"]["riesgos"]))

        with st.expander("El mercado ahora", expanded=d["accion"] == "COMPRAR"):
            ind = r["ind"]
            m = st.columns(4)
            m[0].metric("Precio", f"{ind['precio']:g}")
            m[1].metric("RSI 14", ind["rsi14"],
                        help="Menos de 30 = muy vendido. Más de 70 = muy comprado.")
            m[2].metric("Volatilidad (ATR)", f"{ind['atr_pct']} %")
            m[3].metric("Últimas 24 velas", f"{ind['variacion_ultimas_24_velas_pct']} %")

        with st.expander("Detalle técnico"):
            st.caption(f"Respuesta de Jev desde "
                       f"{'la copia guardada' if r['debug']['desde_cache'] else 'la API'}"
                       f" · modelo {r['debug']['modelo_respuesta']}"
                       f" · guardada en Mis operaciones con el número {r['journal_id']}.")
            st.json(a)
            st.json(r["debug"])

    # ---- El gráfico, ya sabiendo si hay líneas que pintar ----
    #
    # Las líneas solo se dibujan si la decisión guardada es de ESTE símbolo y ESTA temporalidad.
    # Si cambias de moneda después de analizar, el gráfico nuevo sale limpio en vez de enseñar
    # los niveles de otra cosa.
    mismo = ("res" in ss and ss.res["simbolo"] == simbolo and ss.res["tf"] == tf
             and ss.res.get("fuente", "binance") == nombre_fuente)
    dibujar_grafico(contenedor_grafico, simbolo, tf, d if mismo else None, nombre_fuente)


# ================= MIS OPERACIONES =================

with tab_ops:
    st.title("Mis operaciones")
    s = journal.estadisticas()
    c = st.columns(3)
    c[0].metric("Operaciones cerradas", s["operaciones_cerradas"])
    c[1].metric("Acierto", f"{s['win_rate_pct']} %" if s["win_rate_pct"] is not None else "—")
    c[2].metric("Resultado total (USDT)", s["pnl_total"])

    df_ops = journal.listar()
    if not len(df_ops):
        st.info("Todavía no hay nada. Cada vez que pulses **Analizar** se guarda aquí la decisión, "
                "la hayas operado o no.")
    else:
        vista = df_ops.copy()
        vista["fecha"] = vista["fecha"].astype(str).str.replace("T", " ").str[:16]
        vista = vista.rename(columns={"id": "Nº", "fecha": "Fecha", "simbolo": "Par",
                                       "timeframe": "Velas", "accion": "Decisión", "puntaje": "Puntaje",
                                       "confianza": "Claridad", "entrada": "Entrada", "stop": "Stop",
                                       "take_profit": "Objetivo", "cantidad": "Cantidad",
                                       "resultado": "Resultado", "pnl": "USDT", "notas": "Notas"})
        st.dataframe(vista, width="stretch", hide_index=True)

        st.subheader("Apunta cómo terminó")

        def etiqueta_op(i: int) -> str:
            fila = df_ops[df_ops.id == i].iloc[0]
            return f"Nº {i} · {fila.simbolo} · {fila.accion} · {str(fila.fecha)[:16].replace('T', ' ')}"

        with st.form("resultado"):
            c = st.columns([3, 2, 2, 3])
            id_ = c[0].selectbox("¿Cuál?", df_ops.id.tolist(), format_func=etiqueta_op)
            res = c[1].selectbox("¿Cómo terminó?", ["ganada", "perdida", "breakeven", "no ejecutada"])
            pnl = c[2].number_input("Ganaste o perdiste (USDT)", value=0.0, step=0.5)
            notas = c[3].text_input("Nota para ti", placeholder="Qué harías distinto")
            if st.form_submit_button("Guardar", type="primary"):
                journal.actualizar_resultado(int(id_), res, pnl, notas)
                st.rerun()
        st.caption("Con unas 30 operaciones apuntadas ya se ve si el sistema te funciona. "
                   "Hasta entonces, montos mínimos.")


# ================= AYUDA =================

with tab_ayuda:
    st.title("Ayuda")
    st.markdown("""
### Qué hace esta app
1. Lee las velas reales de Binance y calcula los indicadores (RSI, medias, ATR, MACD).
2. Le pasa todo eso a **Jev**, que responde preguntas concretas: ¿sube o baja?, ¿qué tan fuerte es la
   tendencia?, ¿hay malas noticias?, ¿el precio está estirado?
3. Las **reglas del programa** deciden y calculan la cantidad con tu dinero y tu riesgo.
   El monto nunca lo inventa un modelo: sale de `cantidad = dinero × riesgo% ÷ (entrada − stop)`.
4. Guarda la decisión en **Mis operaciones** para que luego midas si te funciona.

**La app no pone órdenes.** Te da los números y tú los escribes en Binance (cripto) o en tu
bróker (acciones).

### Cómo se usa
1. En la barra de la izquierda pon cuánto dinero vas a usar y elige tu estilo.
2. Elige la moneda y la temporalidad.
3. Si hay noticias o movimiento en redes, pégalo. Si tienes una captura del gráfico, súbela.
4. Pulsa **Analizar ahora** y lee el veredicto.
5. Si operas, vuelve luego a **Mis operaciones** y apunta cómo terminó.

### Qué significa cada veredicto
- **✅ Señal de compra**: se cumple todo. Tienes precio de entrada, stop, objetivo y cantidad.
- **🟡 Dudoso**: casi todo encaja pero Jev no lo ve claro. Decides tú.
- **🔻 Hacia abajo**: no compres. En spot no se gana con la bajada.
- **⛔ No operar**: falta alguna condición.

### Cosas que conviene tener claras
- La **claridad** de Jev mide qué tan nítidos están los datos, **no** la probabilidad de ganar.
- Con poco dinero y un stop ajustado a veces no se llega al mínimo de Binance (5 USDT). La app avisa.
- En **acciones**, si la acción no admite fracciones hay que comprar al menos una entera: con
  poco dinero puede que no entre ninguna, y entonces la app dice que no.
- Los datos de acciones son del plan gratis de Alpaca y pueden ir **hasta 15 minutos por detrás**.
  La app lo avisa encima del gráfico, y también te dice si la bolsa está cerrada.
- Nunca muevas el stop hacia abajo después de entrar.

### Si falta la clave de Jev
Abre PowerShell y pega esto. Te la pedirá sin que quede escrita en ningún archivo:

```powershell
$k = Read-Host "Clave de Jev"; [Environment]::SetEnvironmentVariable("JEV_API_KEY", $k, "User"); Remove-Variable k
```

Luego cierra la app y vuelve a abrirla.

### Si quieres mirar acciones
Hace falta una cuenta gratuita de Alpaca (vale la de *paper trading*) y sus dos claves:

```powershell
$k = Read-Host "Alpaca API key"; [Environment]::SetEnvironmentVariable("ALPACA_API_KEY", $k, "User"); Remove-Variable k
```

```powershell
$s = Read-Host "Alpaca secret"; [Environment]::SetEnvironmentVariable("ALPACA_API_SECRET", $s, "User"); Remove-Variable s
```

Para **cripto no hace falta ninguna clave**: Binance deja leer las velas sin cuenta.

### Resumen con IA (opcional)
Sirve para que tus noticias lleguen ordenadas a Jev. Necesita una clave de OpenRouter y elegir modelo.
Sin eso la app funciona igual: el texto va tal cual.
""")
