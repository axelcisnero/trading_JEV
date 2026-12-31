"""Kanalo: pantalla principal.

Arrancar con doble clic en «Kanalo.bat», o:  streamlit run app.py

Esta pantalla solo pregunta y muestra. El análisis lo coordina `agents/orchestrator.py`,
que llama en orden a los seis agentes, y lo que hace cada uno se puede ver en pantalla, en
el panel «Cómo se decidió».
"""
import streamlit as st
import streamlit.components.v1 as components

import auth
import bienvenida
import chart
import chat as asistente
import cftc
import config
import decision as dec
import documentos
import estilo
import explorador
import prensa
import manual
import indicators
import dashboard
import journal
import seguimiento
import llm
from agents import orchestrator as orq
import brokers
from agents import riesgo
from markets import etiquetas, fuente

st.set_page_config(page_title="Kanalo", page_icon=":material/candlestick_chart:",
                   layout="wide")

# El tema, antes del login: la pantalla de «Entrar con Google» también es Kanalo, y es la
# primera que se ve. Todo el estilo vive en `estilo.py` y en `.streamlit/config.toml`.
estilo.aplicar()

# El login va antes que todo lo demás: si la cuenta no está autorizada no se carga nada,
# ni el mercado, ni el motor, ni la bitácora (RF1). En el PC de Axel no hay login y no estorba.
if not auth.sesion_valida():
    st.stop()

# Y la bienvenida antes que la app: quien entra por primera vez ve UNA cosa que hacer, no
# seis pestañas y una barra lateral llena. Una vez elegido el modo esto no vuelve a salir,
# porque queda en la URL y sobrevive a recargar la página.
if bienvenida.hace_falta_elegir():
    bienvenida.pantalla()
    st.stop()

ss = st.session_state

#: En qué modo se está mirando la app. Cambia QUÉ SE ENSEÑA y nada más: el veredicto, los
#: números y lo que se guarda en la bitácora son idénticos en los dos. Si el modo tocara algo
#: de eso dejaría de ser una vista y pasaría a ser otra aplicación, y dos personas con el
#: mismo análisis verían decisiones distintas.
TECNICO = bienvenida.modo_actual() == "tecnico"

def moneda_de(mercado: str) -> str:
    """En qué se cuenta el dinero en ese mercado. Con acciones no son USDT, son dólares."""
    return "USD" if mercado == "Acciones de EE. UU." else "USDT"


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

def mercado_de(fuente: str) -> str:
    """De qué mercado es una fuente. `markets/` habla de fuentes; la pantalla, de mercados."""
    return next((m for m, (f, _) in ACTIVOS.items() if f == fuente), "Cripto")


def etiqueta_de(mercado: str, simbolo: str) -> str:
    """La etiqueta del catálogo para ese símbolo, o el símbolo tal cual si no está en él.

    El selector de «Analizar» guarda lo que se ve («Nvidia (NVDA)»), no el símbolo. Si al
    venir de «Qué mirar» se metiera «NVDA» habiendo ya «Nvidia (NVDA)» en la lista,
    quedarían dos entradas para el mismo activo y la segunda parecería escrita a mano.
    """
    _, catalogo_del_mercado = ACTIVOS[mercado]
    for etiqueta, sim in catalogo_del_mercado.items():
        if sim == simbolo:
            return etiqueta
    return simbolo


def elegir_en_analizar(simbolo: str, fuente: str, por_que: str = "") -> None:
    """Deja el activo ya elegido en «Analizar», para no tener que buscarlo a mano.

    Corre como callback de un botón, es decir ANTES de que se dibuje nada: por eso puede
    escribir el estado de dos controles que todavía no existen en esta pasada. Si se
    hiciera después, Streamlit lo rechazaría por tocar un widget ya instanciado.
    """
    mercado_destino = mercado_de(fuente)
    ss["mercado"] = mercado_destino
    ss[f"activo_{mercado_destino}"] = etiqueta_de(mercado_destino, simbolo)
    ss["vengo_de_explorar"] = simbolo
    # Y la noticia se va con él. «Qué mirar» analizó NET CON lo que decía la noticia; si
    # «Analizar» lo analiza sin ella, las dos pantallas pueden dar veredictos distintos del
    # mismo activo en el mismo minuto. Peor todavía: las noticias solo pueden FRENAR una
    # compra, nunca aprobarla, así que perderlas por el camino siempre afloja la decisión.
    ss["noticia_de_explorar"] = (simbolo, por_que)
    # Y además te LLEVA. Dejarlo elegido y no cambiar de pestaña hace que un botón grande
    # parezca roto: Axel lo pulsó, no pasó nada visible y preguntó si debía hacer algo. Que
    # por dentro funcionara no sirve de nada si lo que se ve es que no funciona.
    ss["pestana"] = "Analizar"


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

#: Qué se enseña por cada veredicto: título, tono y explicación.
#:
#: El tono es el que `estilo.veredicto()` convierte en la barra lateral y el punto de color.
#: Antes el significado lo llevaba un emoji delante del título; ahora lo lleva el color del
#: bloque, que se ve desde más lejos. Verde, rojo y naranja siguen queriendo decir lo de
#: siempre: ningún «no operar» se pinta de dorado porque combine.
#: Cada regla de `decision.py`, dicha en palabras corrientes para la frase de debajo del
#: veredicto. Las claves son los nombres tal cual, que NO se tocan: se muestran enteros en
#: la tabla de «Qué se cumplió y qué no» y la zona gris los compara por nombre.
EN_CORTO = {
    "Lo ve con claridad": "la lectura no es lo bastante clara",
    "Probabilidad de que suba": "la probabilidad de subida se queda corta",
    "La tendencia acompaña": "la tendencia no acompaña",
    "Sin malas noticias": "hay riesgo por noticias",
    "El precio no está estirado": "el precio viene muy estirado",
    "Tu captura confirma": "tu captura no lo confirma",
}

#: Hacia dónde lee el mercado, dicho en la primera línea.
HACIA_DONDE = {
    "long": "Lo ve subiendo",
    "short": "Lo ve bajando",
    "no_operar": "No lo ve claro hacia ningún lado",
}


#: Antes aquí vivía `sin_identificar()`, que tapaba el nombre de la herramienta en el
#: volcado de JSON del detalle técnico. Ya no hace falta: ese volcado se quitó entero
#: (Axel, 29-12-2026: «esto es codigo (...) el usuario pro, no es programador») y lo
#: que se enseña ahora es `tabla_del_motor`, que no saca ni claves ni rutas ni
#: modelos. Se borró en vez de dejarla sin usar: una función de tapado que no llama
#: nadie hace creer que algo se está tapando.

#: Los pasos del formulario conversacional del modo newbie.
PASO_ACTIVO, PASO_NOTICIAS, PASO_RESULTADO = 1, 2, 3


def ya_contestado(etiqueta: str, valor: str, volver_a: int, key: str) -> None:
    """Una pregunta ya contestada, recogida en una línea, con cómo volver a ella.

    Axel, 29-12-2026: «te hace una sola pregunta a la vez; al responder, esa pregunta se
    desvanece o desliza suavemente hacia arriba y aparece la siguiente».

    Lo que Streamlit no deja hacer, y conviene decirlo: no se puede animar la SALIDA de un
    elemento, porque al recargarse el script el que se va sencillamente ya no está. Lo que
    sí se anima es la llegada: la pregunta contestada se convierte en esta línea compacta y
    la siguiente entra deslizando. Visto de seguido se lee igual, pero no es lo mismo por
    dentro.
    """
    c1, c2 = st.columns([6, 1])
    c1.markdown(
        f'<div class="jt-contestado"><span>{etiqueta}</span><strong>{fuera(valor)}</strong></div>',
        unsafe_allow_html=True)
    if c2.button("Cambiar", key=key, width="stretch"):
        ss["paso"] = volver_a
        st.rerun()


def pregunta(titulo: str, ayuda: str = "") -> None:
    """El encabezado de la pregunta que toca ahora."""
    st.markdown(f'<div class="jt-pregunta">{titulo}</div>', unsafe_allow_html=True)
    if ayuda:
        st.caption(ayuda)


def propone_que_mirar(mercado: str, catalogo: dict, nombre_fuente: str,
                      perfil, tf: str, horizonte: str) -> str:
    """La primera pregunta del modo newbie, contestada por el sistema.

    Axel, 29-12-2026: «deberia analizar primero antes de ponerle un stock de una vez».

    Pedirle a alguien que no sabe de trading que elija un activo es pedirle justo lo que no
    sabe. Y como el desplegable viene con algo puesto, lo que acaba analizando es lo que le
    tocó por defecto. Aquí el sistema mira el mercado, lo criba y propone, con el motivo de
    cada propuesta.

    La salida manual se queda, plegada: quien ya sabe qué quiere mirar no tiene por qué
    esperar un barrido.

    Devuelve el símbolo que haya en el selector manual, que es lo que el resto de la
    pantalla necesita para seguir existiendo aunque todavía no se haya elegido nada.
    """
    ex = ss.get("propuestas")

    if ex is None:
        st.caption("Miro los activos más negociados, descarto los que no tienen nada que "
                   "hacer y pregunto por los mejores. Tarda medio minuto.")
        if st.button(f"Busca tú en {mercado.lower()}", type="primary", width="stretch",
                     key="buscar_newbie"):
            barra = st.progress(0.0, text="Empezando...")

            def avanzar(etapa: str, hechos: int, total: int) -> None:
                texto = (f"Mirando precios: {hechos} de {total}" if etapa == "cribar"
                         else f"Preguntando por los mejores: {hechos} de {total}")
                barra.progress(hechos / total if total else 1.0, text=texto)

            try:
                ss["propuestas"] = explorador.barrer_mercado(
                    nombre_fuente, timeframe=tf, horizonte=horizonte, perfil=perfil,
                    al_avanzar=avanzar)
            finally:
                barra.empty()
            st.rerun()
    else:
        _enseña_propuestas(ex, mercado)

    with st.expander("Prefiero elegirlo yo"):
        eleccion = st.selectbox("Qué activo", list(catalogo), accept_new_options=True,
                                key=f"activo_{mercado}",
                                help="Escribe para buscar. Si no está en la lista, escribe el "
                                     "símbolo tal cual lo usa el mercado.")
        simbolo = catalogo.get(eleccion) or str(eleccion).upper().strip()
        if st.button("Mirar este", key="paso1_manual", width="stretch"):
            _elegido_en_newbie(simbolo, mercado)
        return simbolo
    return ""


def _elegido_en_newbie(simbolo: str, mercado: str) -> None:
    """Activo elegido: se guarda y el formulario pasa a la siguiente pregunta."""
    ss["facil_mercado"] = mercado
    ss["facil_simbolo"] = simbolo
    ss["paso"] = PASO_NOTICIAS
    st.rerun()


def _enseña_propuestas(ex, mercado: str) -> None:
    """Lo que salió del barrido, dicho para quien no sabe de trading.

    Se enseñan POCAS. Una tabla de cuarenta filas ordenadas por puntaje es exactamente el
    bombardeo que se quería evitar: quien no sabe no necesita el ranking, necesita saber
    por dónde empezar.
    """
    if ex.error:
        st.error(fuera(ex.error))
        if st.button("Probar otra vez", key="reintentar_newbie"):
            ss.pop("propuestas", None)
            st.rerun()
        return

    buenos = [c for c in ex.analizados if c.accion == "COMPRAR"]
    mirables = buenos or [c for c in ex.analizados if c.puntaje > 0][:3]

    if not mirables:
        st.info("Miré el mercado y hoy no hay nada que valga la pena comprar. **Eso es una "
                "respuesta, no un fallo**: los días sin oportunidad son la mayoría, y "
                "quedarse fuera no cuesta dinero.")
    else:
        # OJO CON ESTE NÚMERO, que me salió mal a la primera.
        #
        # Decía «de los 20 que miré, estos 14 dan señal de compra», y eso es falso de una
        # forma peligrosa: suena a que el 70 % del mercado se puede comprar. En realidad se
        # criban 200 y solo los 20 mejores llegan a analizarse, así que 14 sobre 200 es un
        # 7 %. Contar solo sobre los finalistas infla la selectividad del sistema, y de los
        # números que se inflan, los optimistas son los que hacen perder dinero.
        mirados = explorador.UNIVERSO
        if buenos:
            st.success(
                f"Miré los {mirados} más negociados, me quedé con los {len(ex.analizados)} "
                f"que mejor pinta tenían, y de esos "
                + ("uno da señal de compra:" if len(buenos) == 1
                   else f"{len(buenos)} dan señal de compra:"))
        else:
            st.info(f"Miré los {mirados} más negociados y ninguno da señal clara de compra "
                    "hoy. Estos son los que mejor pinta tenían, por si quieres verlos de "
                    "cerca:")

        for c in mirables[:3]:
            with st.container(border=True):
                st.markdown(f"**{fuera(c.nombre or c.simbolo)}** ({fuera(c.simbolo)})")
                if c.por_que:
                    st.caption(fuera(c.por_que))
                if st.button(f"Mirar {c.simbolo}", key=f"prop_{c.simbolo}",
                             type="primary" if buenos else "secondary", width="stretch"):
                    _elegido_en_newbie(c.simbolo, mercado)

    if st.button("Buscar otra vez", key="rebuscar_newbie"):
        ss.pop("propuestas", None)
        st.rerun()


def en_lineas(dato, nivel: int = 0) -> str:
    """Un diccionario puesto en líneas que se leen, sin llaves ni comillas.

    Sustituye a los `st.json` que había en el panel de «Cómo se decidió». La información es
    la misma; lo que cambia es que se puede leer de corrido.
    """
    sangria = "&nbsp;" * (nivel * 4)
    if isinstance(dato, dict):
        if not dato:
            return f"{sangria}*(vacío)*"
        partes = []
        for k, v in dato.items():
            nombre = str(k).replace("_", " ")
            if isinstance(v, (dict, list)) and v:
                partes.append(f"{sangria}**{fuera(nombre)}:**")
                partes.append(en_lineas(v, nivel + 1))
            else:
                partes.append(f"{sangria}**{fuera(nombre)}:** {fuera(_valor(v))}")
        return "  \n".join(partes)
    if isinstance(dato, list):
        if not dato:
            return f"{sangria}*(ninguno)*"
        return "  \n".join(f"{sangria}· {fuera(_valor(x))}" if not isinstance(x, (dict, list))
                           else en_lineas(x, nivel + 1) for x in dato)
    return f"{sangria}{fuera(_valor(dato))}"


def _valor(v) -> str:
    """Un valor suelto, dicho corto. Los textos largos se cortan: esto es un resumen de lo
    que pasó por cada paso, no el sitio donde leerse una noticia entera."""
    if isinstance(v, bool):
        return "sí" if v else "no"
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:g}"
    texto = str(v)
    return texto if len(texto) <= 160 else texto[:160] + "…"


def tabla_del_motor(a: dict) -> None:
    """Lo que respondió el motor, en una tabla que se lee.

    Axel, 29-12-2026: «esto es codigo (...) el usuario pro, no es programador».

    Tenía razón y el fallo venía de lejos: el «Detalle técnico» volcaba el JSON crudo de la
    respuesta. Quien sabe de trading sabe de RSI, de stops y de probabilidades, no de
    claves y llaves. Un volcado así no es más información: es la misma información puesta
    de forma que hay que descifrarla, y encima enseña de qué herramienta sale.

    Aquí va lo mismo, entero, con las preguntas dichas como se dirían en voz alta.
    """
    filas = []
    for clave, resp in a.items():
        if not isinstance(resp, dict):
            continue
        tipo = resp.get("type")
        if tipo == "choice":
            valor = dec.TRADUCCION.get(resp.get("choice"), str(resp.get("choice")))
            probs = resp.get("probabilities") or {}
            extra = "  ·  ".join(f"{dec.TRADUCCION.get(k, k)}: {v:.0%}"
                                 for k, v in probs.items())
        elif tipo == "score":
            leyenda = resp.get("legend") or {}
            puesto = str(int(round(resp.get("score", 0))))
            valor = f"{resp.get('score', 0):.2f} de 4"
            extra = leyenda.get(puesto, "")
        elif tipo == "noul":
            valor = f"{resp.get('noul', 0):.0%}"
            extra = ""
        else:
            continue
        filas.append({
            "Pregunta": PREGUNTAS_EN_CLARO.get(clave, clave.replace("_", " ").capitalize()),
            "Respuesta": valor,
            "Claridad": f"{resp.get('confidence', 0):.0%}",
            "Detalle": extra,
        })
    if filas:
        st.dataframe(filas, hide_index=True, width="stretch")
    st.caption("La claridad dice qué tan nítidos eran los datos para responder esa "
               "pregunta, NO las posibilidades de acertar.")


def a_donde_apuesta(d: dict) -> tuple[str, str]:
    """La pregunta que de verdad hace quien empieza: ¿a la subida o a la bajada?

    Axel, 29-12-2026: «le doy analizar ahora, le manda no operar ahora, no que debia poner
    si a la subida o a la bajada?».

    Y aquí hay algo que no se puede maquillar: MUCHAS VECES NO HAY DIRECCIÓN. «No operar»
    no es que el sistema falle ni que se escaquee, es su respuesta cuando los datos no dan
    para ninguno de los dos lados. Inventar una dirección para no dejar al usuario con las
    manos vacías sería exactamente el tipo de respuesta que hace perder dinero.

    Lo que sí se puede arreglar, y es lo que se arregla aquí, es CÓMO se dice: en vez de
    soltar seis condiciones con sus umbrales, se contesta la pregunta tal como se hizo.
    """
    accion = d["accion"]
    if accion == "COMPRAR":
        return ("A la subida.",
                "El sistema ve más probable que suba, y abajo tienes a qué precio entrar, "
                "dónde cortar la pérdida y dónde recoger la ganancia.")
    if accion == "SEÑAL BAJISTA: NO COMPRAR":
        return ("A la bajada.",
                "Esto no se compra hoy. Si quieres aprovechar la caída, abajo te digo con "
                "qué se hace, porque el activo en sí no se puede vender si no lo tienes.")
    if accion == "DETENIDO POR RIESGO":
        return ("Hoy, nada.",
                "No es que el mercado esté mal: es que se saltó una de tus propias normas "
                "de seguridad. Eso manda por encima de cualquier señal.")
    return ("Ni a la subida ni a la bajada.",
            "No es un fallo ni una respuesta a medias: es la respuesta. Los datos de hoy "
            "no dan para apostar a ningún lado, y quedarse fuera no cuesta dinero. "
            "Equivocarse, sí.")


def explicar_los_numeros(d: dict, quote: str) -> None:
    """Los cuatro números de arriba, dichos en palabras normales.

    Axel, 28-12-2026: «el stop loss que debe colocar, el take profit que debe colocar y
    explicarle en terminos no avanzados en trading, sino en termino que el newbie pueda
    entender».

    No es un glosario: usa SUS números, los de esta operación. «Stop loss: precio al que
    vendes para limitar pérdidas» no le dice a nadie cuánto va a perder. «Si baja a 48 500
    se vende solo y pierdes 1,00 USDT» sí.
    """
    with st.container(border=True):
        st.markdown("##### Qué quieren decir estos números")
        st.markdown(
            f"- **Compra a {d['entrada']:g}**: el precio al que entras. Si el mercado no "
            f"llega ahí, no compras nada y no pasa nada.\n"
            f"- **Stop loss {d['stop']:g}**: tu red de seguridad. Si el precio baja hasta "
            f"ahí, se vende solo y pierdes {d['perdida_max']:.2f} {quote}, no más. Es lo "
            f"que evita que una operación mala se lleve por delante a las demás.\n"
            f"- **Objetivo {d['take_profit']:g}**: si sube hasta ahí, se vende y ganas "
            f"{d['ganancia_obj']:.2f} {quote}.\n"
            f"- **Cantidad {d['cantidad']:g}**: cuánto compras del activo.")
        st.caption("Las dos órdenes se ponen a la vez: la que gana y la que corta la "
                   "pérdida. Salte la que salte, la otra se cancela sola, así que no te "
                   "quedas con las dos puestas.")
        st.warning("Esto no es una promesa. Puede salir mal, y por eso el stop se pone "
                   "ANTES de entrar y no después: cuando el precio está cayendo ya no se "
                   "piensa bien.")


def apuntar_como_acabo(r: dict, d: dict) -> None:
    """«¿La hiciste?», al final del propio análisis y no en otra pestaña.

    Lo que está a dos clics y una búsqueda no se apunta. Y sin resultados apuntados, el
    tablero no puede decir nunca si el sistema funciona: se queda en «—», que es lo honesto
    pero no sirve de nada. Esto es lo que hace que la bitácora se llene sola, de paso.

    No pisa nada del evaluador automático: escribe en `resultado` y `pnl`, que son las
    columnas de lo que Axel anota a mano.
    """
    hubo_niveles = d.get("entrada") and d.get("stop")
    with st.container(border=True):
        st.markdown("#### ¿Qué hiciste con esto?")
        if hubo_niveles:
            st.caption("Apúntalo aquí mismo, aunque no la hayas hecho. Es lo que permite que "
                       "la pestaña «¿Funciona?» te diga algún día si esto te sirve de verdad: "
                       "sin resultados apuntados se queda en «—» para siempre.")
        else:
            st.caption("Aquí no había nada que comprar, pero si operaste por tu cuenta "
                       "puedes apuntarlo igual: cuenta para saber si el sistema acierta.")

        with st.form(f"acabo_{r['journal_id']}"):
            c = st.columns([2, 2, 3])
            res = c[0].selectbox("¿Qué pasó?",
                                 ["no la hice", "ganada", "perdida", "breakeven"],
                                 help="«No la hice» también es un dato: dice que el sistema "
                                      "avisó y tú decidiste no entrar.")
            pnl = c[1].number_input("Ganaste o perdiste", value=0.0, step=0.5,
                                    help="En negativo si perdiste. Déjalo en 0 si no la hiciste.")
            notas = c[2].text_input("Nota para ti", placeholder="Qué harías distinto")
            if st.form_submit_button("Apuntarlo", type="primary"):
                journal.actualizar_resultado(int(r["journal_id"]), res, float(pnl), notas)
                st.success(f"Apuntado en la operación Nº {r['journal_id']}.")


def en_una_linea(d: dict, a: dict) -> str:
    """Hacia dónde lo ve el sistema y qué le faltó, en una frase.

    Axel, mirando un «no operar»: «¿no debería decir si a la subida o a la bajada?». Lo
    decía, pero en otro panel y dentro de un párrafo. Esto no calcula nada nuevo ni cambia
    el veredicto: dice en voz alta lo que ya estaba ahí, en el sitio donde se lee primero.
    """
    lado = HACIA_DONDE.get(a["direccion"]["choice"], "No lo ve claro")
    # La primera regla es la dirección misma, no algo que «falte»: ya la lleva `lado`.
    faltan = [EN_CORTO.get(n, n.lower()) for n, ok, _ in d["checks"]
              if not ok and n != "Apuesta a que sube"]
    if not faltan:
        return f"{lado}, y se cumple todo lo que le pides."
    if len(faltan) == 1:
        return f"{lado}, pero {faltan[0]}."
    return f"{lado}, pero {', '.join(faltan[:-1])} y {faltan[-1]}."


VEREDICTOS = {
    "COMPRAR": ("Señal de compra", "verde",
                "Se cumplen todas tus condiciones. Abajo tienes el precio, el stop y la cantidad exacta."),
    "REVISIÓN MANUAL": ("Dudoso: míralo tú", "ambar",
                        "Casi todo apunta a comprar, pero no se ve con claridad. "
                        "Mira el gráfico o espera a la siguiente vela."),
    # Desde que se pueden comprar ETF inversos (#83) decir «no puedes ponerte corto» ya no
    # es cierto del todo, y «spot» y «ponerse corto» eran jerga. Lo que sí se puede hacer lo
    # dice la nota de `decision.py`, que distingue cripto de acciones.
    "SEÑAL BAJISTA: NO COMPRAR": ("El mercado apunta hacia abajo", "rojo",
                                   "No es momento de comprar esto. Mira abajo si se puede "
                                   "aprovechar la bajada."),
    "NO OPERAR": ("No operar ahora", "gris",
                  "Falta alguna condición. Quedarse fuera también es operar bien."),
    "DETENIDO POR RIESGO": ("Detenido por riesgo", "rojo",
                            "El análisis veía una compra, pero hay un límite que no se salta. "
                            "Abajo te digo cuál y por qué."),
}

ETIQUETAS_JEV = {
    "noticia_negativa": "Riesgo por noticias",
    "sentimiento_favorable": "Ánimo del mercado",
    "sobreextendido": "Precio estirado",
    "grafico_alcista": "Tu captura es alcista",
}

#: Las que se leen al revés: barra llena es MALA noticia. Se pintan aparte porque las cinco
#: salían idénticas y en dos de ellas larga significaba lo contrario que en las otras tres.
#: Nada en pantalla lo decía, así que esa columna solo se podía leer si alguien te la
#: explicaba. En `decision.puntaje` estas mismas entran invertidas, como `(1 - x)`, y hay una
#: prueba que ata las dos cosas para que no se separen.
FRENOS_JEV = frozenset({"noticia_negativa", "sobreextendido"})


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
        return "Falta la clave del motor de decisión en este PC. Mira la pestaña **Ayuda**."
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


def fuera(texto) -> str:
    """Texto que no escribió este programa, listo para pintar.

    Todo lo que viene del modelo, de lo que Axel pegó o del mensaje de error de una API pasa
    por aquí antes de llegar a `st.markdown`, `st.info` o `st.warning`. Son los tres sitios
    por los que un markdown con una imagen escondida se descargaría solo al pintar la página.
    Está centralizado a propósito: acordarse caso por caso es cómo se escapan los casos.
    """
    return asistente.sin_enlaces(config.redact(str(texto)))


def _huella(d: dict) -> tuple:
    """Lo que tiene que seguir igual para que una explicación siga siendo cierta."""
    # Los checks y las notas también: dos NO OPERAR pueden tener los cinco números en None y
    # los mismos vetos, y fallar por motivos distintos, que es justo de lo que habla el texto.
    return (d.get("accion"), d.get("entrada"), d.get("stop"), d.get("take_profit"),
            d.get("cantidad"), tuple(v["regla"] for v in d.get("vetos", [])),
            tuple((n, ok) for n, ok, _ in d.get("checks", [])), tuple(d.get("notas", [])))


def coste(uso) -> str:
    """Lo que lleva gastado, dicho de forma que signifique algo.

    Las cifras son de céntimos de céntimo, así que el número solo no dice nada: se acompaña
    de los tokens, que es lo que la gente entiende como "cuánto texto".
    """
    tokens = f"{uso.tokens_entrada + uso.tokens_salida:,}".replace(",", ".")
    if not uso.precio_conocido:
        # Distinto de un modelo gratis de verdad, que los hay: ahí el cero es el precio.
        return f"{tokens} tokens (no pude consultar el precio)"
    if not uso.dolares:
        return f"{tokens} tokens (este modelo es gratis)"
    if uso.dolares < 0.01:
        return f"menos de un céntimo ({tokens} tokens)"
    return f"unos {uso.dolares:.3f} dólares ({tokens} tokens)"


def vetos_de(d: dict, r: dict, capital: float, perfil) -> list:  # noqa: D401
    """Los límites duros que aplican a esta decisión, ahora mismo.

    Hace falta volver a mirar las velas para saber si los datos envejecieron, pero vienen de
    la caché: no es una llamada más al mercado.
    """
    if d.get("accion") != "COMPRAR":
        return []           # No hay compra que detener: ni se mira el mercado ni el reloj.
    try:
        df = cargar_mercado(r["simbolo"], r["tf"], r.get("fuente", "binance"))[0]
    except Exception:
        df = None   # Sin velas no se inventa un veto; `revisar` ya lo tiene en cuenta.
    return riesgo.revisar(
        d, df=df, timeframe=r["tf"],
        estado_mercado=estado_del_mercado(r.get("fuente", "binance")),
        capital=capital, perdido_hoy=journal.perdido_hoy(),
        riesgo_maximo_diario=riesgo.limite_diario(perfil))


def traza_al_dia(traza: list[dict], d: dict) -> list[dict]:
    """La traza guardada, con el paso del Gestor de riesgo puesto al día.

    Los pasos 1 a 3 son de cuando se pulsó Analizar y no cambian. El 4 sí: el veredicto y los
    vetos se recalculan en cada rerun, así que si Axel sube el dinero o la bolsa cierra
    mientras mira la pantalla, la traza guardada diría una cosa y el título otra. Un panel que
    se contradice con lo que tiene encima no demuestra nada, que es justo para lo que está.
    """
    al_dia = []
    for paso in traza:
        if paso["agente"] == "Gestor de riesgo":
            paso = dict(paso, devolvio={
                "accion": d["accion"], "entrada": d.get("entrada"), "stop": d.get("stop"),
                "objetivo": d.get("take_profit"), "cantidad": d.get("cantidad")})
            if d.get("vetos"):
                paso["devolvio"]["vetos"] = d["vetos"]
                paso["estado"] = "veto"
                paso["nota"] = " · ".join(v["regla"] for v in d["vetos"])
            else:
                paso["estado"] = "ok"
                paso["nota"] = ""
        elif paso["agente"] == "Ejecutor":
            paso = dict(paso, nota=("Detenido por el Gestor de riesgo." if d.get("vetos")
                                    else "Preparó los números de la orden. No la manda "
                                         "hasta que tú la confirmes."))
        al_dia.append(paso)
    return al_dia


def panel_de_la_traza(traza: list[dict]):
    """El panel «Cómo se decidió»: quién hizo qué, en orden (RF10).

    Se enseña entero a propósito, incluso los pasos que se omitieron: ver que el Analista de
    contexto no devolvió ningún monto es justamente lo que demuestra que no pudo tocarlos.
    """
    # Eran cuatro emojis. Ahora son el icono vectorial del propio Streamlit más la palabra
    # escrita al final del título: el icono se ve de lejos y la palabra no depende de que el
    # proyector respete los colores.
    ICONOS = {"ok": ":material/check_circle:", "omitido": ":material/remove:",
              "error": ":material/error:", "veto": ":material/block:"}
    ESTADOS = {"omitido": "OMITIDO", "error": "ERROR", "veto": "DETENIDO"}
    for i, paso in enumerate(traza, 1):
        marca = ESTADOS.get(paso["estado"], "")
        titulo = f"{i}. {paso['agente']}: {paso['rol']}" + (f"  ·  {marca}" if marca else "")
        with st.expander(titulo, icon=ICONOS.get(paso["estado"], ":material/circle:")):
            st.caption(f"Trabaja con: {paso['con_que']} · {paso['segundos']:g} s")
            if paso["nota"]:
                nota = fuera(paso["nota"])
                st.info(nota) if paso["estado"] != "veto" else st.error(nota)
            c1, c2 = st.columns(2)
            c1.markdown("**Qué recibió**")
            # Lo que recibe puede ser el state entero; lo que devuelve es corto y es lo que
            # se quiere ver de un vistazo.
            #
            # Ya no va en JSON. Axel, 29-12-2026: «esto es codigo (...) el usuario pro, no
            # es programador». Quien sabe de trading sabe de RSI y de stops, no de llaves y
            # comillas, y un volcado no es más información: es la misma puesta de forma que
            # hay que descifrarla.
            c1.markdown(en_lineas(paso["recibio"]))
            c2.markdown("**Qué devolvió**")
            c2.markdown(en_lineas(paso["devolvio"]))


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
        st.plotly_chart(chart.figura(df, decision, horario_de_bolsa=es_accion), width="stretch",
                        config={"displayModeBar": False, "scrollZoom": False})


# ---------------- Barra lateral: dinero y estilo ----------------

def panel_de_la_orden(d: dict, r: dict, entorno, divisa: str) -> None:
    """Resumen → confirmación → envío → resultado (RF8).

    Tres cosas que no son cosméticas:

    **Nada se manda sin que Axel marque la casilla Y pulse el botón.** En el entorno real hay
    además que escribir el símbolo a mano, porque un clic de más con dinero de verdad no tiene
    vuelta atrás.

    **Si ya se mandó, no se vuelve a mandar.** La orden queda anotada en la bitácora, así que
    recargar la página enseña lo que se mandó en vez de ofrecer mandarlo otra vez. Y si aun
    así llegara dos veces, el `cliente_id` se deriva del contenido de la orden y el bróker
    rechaza la segunda.

    **El tope se comprueba en el bróker, no aquí.** Esta función solo enseña; la que dice que
    no es `brokers.base.Broker._comprobar`.
    """
    id_bitacora = r.get("journal_id")

    with st.container(border=True):
        st.markdown(f"#### Poner la orden en {entorno.etiqueta}")

        if not id_bitacora:
            # Sin fila en la bitácora no hay dónde anotar la orden, y sin eso recargar la
            # página volvería a ofrecer mandarla. Sin la protección no se ofrece el botón.
            st.warning("No pude guardar esta operación en la bitácora, y sin eso no puedo "
                       "garantizar que no se mande dos veces. Abajo tienes los pasos para "
                       "ponerla a mano.")
            return

        ya = journal.orden_de(id_bitacora)

        if ya:
            st.success(f"Ya mandaste esta operación a **{brokers.ENTORNOS[ya['entorno']].etiqueta}**. "
                       f"Número de orden **{ya['orden_id']}** (estado: {ya['orden_estado'] or '—'}).")
            st.caption("No se vuelve a mandar aunque recargues la página.")
            # El entorno es el DE LA ORDEN, no el del selector: cancelar con el selector
            # cambiado dispararía contra otra cuenta.
            suyo = brokers.ENTORNOS.get(ya["entorno"])
            if suyo is None:
                st.warning(f"Esta orden se mandó a «{ya['entorno']}», que ya no existe en "
                           f"la app. Míralo directamente en el bróker.")
                return
            _segundo_paso(d, r, suyo, ya)
            _boton_de_cancelar(r["simbolo"], suyo, hay_posicion=True)
            return

        if not entorno.disponible:
            st.warning("Faltan las claves de este entorno, así que la orden no se puede "
                       "mandar desde aquí. Abajo tienes los pasos para ponerla a mano.")
            return
        es_cripto = r.get("tipo_activo", "cripto") == "cripto"
        if es_cripto != entorno.clave.startswith("binance"):
            st.error(f"**{r['simbolo']}** es {'cripto' if es_cripto else 'una acción'} y "
                     f"{entorno.etiqueta.split(':')[0].strip()} no opera eso. Cambia el "
                     f"entorno en la barra lateral.")
            return
        # Se le pregunta al bróker por qué no, sin mandar nada: así el motivo sale antes de
        # que Axel confirme, y es exactamente el mismo que saldría al mandarla.
        orden = brokers.Orden.desde_decision(r["simbolo"], d, r.get("filtros"))
        try:
            pega = brokers.crear(entorno.clave).revisar(orden)
        except Exception as e:
            pega = "No pude hablar con el bróker: " + config.redact(str(e))
        if pega:
            st.error(pega)
            return

        st.markdown(
            f"- **Comprar** {d['cantidad']:g} de **{r['simbolo']}** a **{d['entrada']:g}**\n"
            f"- Stop loss en **{d['stop']:g}** · Take profit en **{d['take_profit']:g}**\n"
            f"- Son **{d['notional']:.2f} {divisa}**, y si salta el stop pierdes "
            f"**{d['perdida_max']:.2f} {divisa}**")

        if entorno.es_real:
            st.error("Esto es dinero de verdad.", icon=":material/warning:")
            escrito = st.text_input(f"Escribe **{r['simbolo']}** para confirmar que lo sabes",
                                    key=f"confirmo_simbolo_{id_bitacora}")
            coincide = escrito.strip().upper() == r["simbolo"].upper()
        else:
            coincide = True

        # La casilla va atada a ESTOS números y a ESTE entorno. Cambiar el dinero recalcula
        # la decisión en el rerun, y una confirmación que sobrevive a eso estaría
        # confirmando algo que Axel no leyó.
        sello = f"{id_bitacora}_{entorno.clave}_{hash(_huella(d))}"
        confirmado = st.checkbox("Confirmo esta orden", key=f"confirmo_{sello}")
        puede = confirmado and coincide
        if st.button("Enviar orden", type="primary", disabled=not puede,
                     key=f"enviar_{sello}"):
            _enviar(d, r, entorno, id_bitacora)
            st.rerun()
        if confirmado and not coincide:
            st.caption("Falta escribir el símbolo.")

        _boton_de_cancelar(r["simbolo"], entorno, hay_posicion=False)


def _segundo_paso(d: dict, r: dict, entorno, ya: dict) -> None:
    """En Binance las salidas van DESPUÉS de que la entrada se llene.

    No es un capricho de la pantalla: para vender hay que tener antes lo que se vende, así
    que la OCO se rechaza si la compra todavía no se ejecutó. En Alpaca no hay segundo paso
    porque la orden bracket ya las dejó puestas.

    **Los números salen de lo que se mandó, no de la pantalla.** La decisión se recalcula en
    cada rerun, así que cambiar el dinero entre la compra y la OCO protegería una cantidad
    distinta de la que hay. Se usan los de la bitácora, que son los que se enviaron.

    **Y se protege lo que de verdad se compró.** Si la orden se llenó a medias, la OCO va
    sobre lo ejecutado: lo contrario es pedirle al bróker que venda lo que no hay, que es
    como se queda media posición al aire.
    """
    if entorno.clave.startswith("alpaca"):
        st.caption("Las salidas (take profit y stop loss) se pusieron con la entrada.")
        return

    if journal.salidas_de(r["journal_id"]):
        st.caption("Las salidas ya están puestas: take profit y stop loss, la que salte "
                   "primero cancela la otra.")
        return

    estado = ya.get("orden_estado") or ""
    if st.button("Comprobar si la compra ya se llenó", key=f"estado_{ya['orden_id']}"):
        try:
            res = brokers.crear(entorno.clave).get_order(r["simbolo"], ya["orden_id"])
        except Exception as e:
            st.error("No pude preguntarle al bróker: " + fuera(e))
            return
        if not res.ok:
            # Una consulta fallida NO puede borrar el id de la orden: si lo borrara,
            # `orden_de` devolvería None y el panel ofrecería comprar otra vez.
            st.error("No pude comprobar el estado: " + fuera(res.mensaje))
            return
        journal.anotar_orden(r["journal_id"], entorno.clave, res,
                             ya.get("orden_cliente_id", ""))
        st.rerun()

    comprado = _cuanto_se_compro(ya)
    if estado not in ("FILLED", "PARTIALLY_FILLED") or not comprado:
        st.caption(f"Estado de la compra: **{estado or 'sin comprobar'}**. Las salidas se "
                   f"ponen cuando se haya llenado, del todo o en parte: hasta entonces no "
                   f"tienes qué vender.")
        return

    # Donde las salidas van dentro de la compra (Alpaca), no hay segundo paso que ofrecer.
    # Enseñar un botón de «poner las salidas» cuando ya están puestas invita a duplicarlas.
    if getattr(brokers.crear(entorno.clave), "salidas_van_con_la_entrada", False):
        st.success("El take profit y el stop loss se pusieron a la vez que la compra, "
                   "dentro de la misma orden. No hay un segundo paso.")
        return

    enviada = ya.get("enviada") or {}
    if not enviada:
        st.warning("No tengo guardados los números con los que se mandó la compra, así que "
                   "no puedo poner las salidas sin arriesgarme a proteger otra cantidad. "
                   "Ponlas a mano en Binance: take profit y stop loss, tipo OCO.")
        return

    # Se vende lo comprado menos la comisión, igual que hace `decision.py`.
    a_vender = comprado * 0.999
    orden = brokers.Orden(**{**enviada, "cantidad": comprado, "cantidad_venta": a_vender,
                             "cliente_id": ""})
    parcial = (" (la compra se llenó solo en parte, así que esto protege lo que sí entró)"
               if estado == "PARTIALLY_FILLED" else "")
    st.markdown(f"La compra ya se llenó{parcial}. Falta protegerla: take profit en "
                f"**{orden.take_profit:g}** y stop loss en **{orden.stop:g}**, sobre "
                f"**{a_vender:g}** (un pelo menos de lo comprado, por la comisión).")

    sello_oco = f"{r['journal_id']}_{ya['orden_id']}_{comprado}"
    confirmada = st.checkbox("Confirmo estas salidas", key=f"confirmo_oco_{sello_oco}")
    if st.button("Poner las dos salidas (OCO)", type="primary", disabled=not confirmada,
                 key=f"oco_{sello_oco}"):
        from brokers.binance_broker import id_de_orden

        orden = brokers.Orden(**{**orden.__dict__, "cliente_id": id_de_orden(orden, "oco")})
        try:
            with st.spinner("Poniendo las salidas…"):
                res = brokers.crear(entorno.clave).place_exits(orden)
        except brokers.OrdenRechazada as e:
            st.error(fuera(e))
            return
        except Exception as e:
            st.error("No pude hablar con el bróker: " + fuera(e))
            return
        if res.ok and res.id_broker:
            journal.anotar_salidas(r["journal_id"], res)
        (st.success if res.ok else st.error)(fuera(res.mensaje))


def _cuanto_se_compro(ya: dict) -> float:
    """Lo que de verdad entró, según lo último que contestó el bróker."""
    crudo = ya.get("crudo") or {}
    try:
        return float(crudo.get("executedQty") or 0)
    except (TypeError, ValueError):
        return 0.0


def _enviar(d: dict, r: dict, entorno, id_bitacora) -> None:
    """Manda la entrada y anota lo que contestó el bróker."""
    from brokers.binance_broker import id_de_orden

    orden = brokers.Orden.desde_decision(r["simbolo"], d, r.get("filtros"))
    cliente_id = id_de_orden(orden)
    orden = brokers.Orden(**{**orden.__dict__, "cliente_id": cliente_id})
    try:
        broker = brokers.crear(entorno.clave)
        with st.spinner("Mandando la orden…"):
            res = broker.place_entry(orden)
    except brokers.OrdenRechazada as e:
        ss[f"resultado_orden_{id_bitacora}"] = {"ok": False, "mensaje": str(e),
                                                "estado": "rechazada"}
        return
    except Exception as e:
        # Se guarda en vez de pintarse: el `st.rerun()` de quien llama borraría un `st.error`
        # de aquí, y una pantalla idéntica tras un fallo invita a volver a pulsar.
        ss[f"resultado_orden_{id_bitacora}"] = {
            "ok": False, "estado": "error",
            "mensaje": "No pude hablar con el bróker: " + config.redact(str(e))}
        return

    if res.ok and res.id_broker:
        # Solo si de verdad hay una orden. Anotar un fallo borraría el identificador de una
        # orden anterior que sí existe, y el panel volvería a ofrecer mandarla: dos compras.
        journal.anotar_orden(id_bitacora, entorno.clave, res, cliente_id,
                             enviada=dict(orden.__dict__))
        # En Alpaca las salidas se fueron DENTRO de esta misma orden, así que se apuntan
        # aquí. Sin esto, la bitácora se queda sin `salidas_id`, y el seguimiento lee eso
        # como «compraste y no hay salidas puestas»: avisaría de una posición desprotegida
        # que en realidad tiene su stop y su objetivo. Un aviso falso de ese tipo se acaba
        # ignorando, y entonces tampoco se ve el aviso de cuando sí es verdad.
        if getattr(broker, "salidas_van_con_la_entrada", False):
            journal.anotar_salidas(id_bitacora, res)
    ss[f"resultado_orden_{id_bitacora}"] = {"ok": res.ok, "mensaje": res.mensaje,
                                            "estado": res.estado}


def _boton_de_cancelar(simbolo: str, entorno, hay_posicion: bool = False) -> None:
    """Cancelar también se lleva el stop loss y el take profit, que es lo que protege.

    Por eso lleva su propia casilla: es la única acción de esta pantalla que puede dejar una
    posición abierta sin red.
    """
    if not entorno.disponible:
        return
    st.caption("Cancelar se lleva también el take profit y el stop loss. Si ya compraste, la "
               "posición se queda sin protección hasta que pongas otra.")
    # La clave lleva el entorno: si Axel cambia de cuenta, la casilla vuelve a cero en vez
    # de quedar marcada apuntando a otro sitio.
    sello = f"{simbolo}_{entorno.clave}"
    seguro = st.checkbox("Sé que esto quita la protección", key=f"seguro_cancelar_{sello}")
    if st.button(f"Cancelar órdenes abiertas de {simbolo} en "
                 f"{entorno.etiqueta.split(':')[0].strip()}", disabled=not seguro,
                 key=f"cancelar_{sello}"):
        try:
            res = brokers.crear(entorno.clave).cancel_open(simbolo)
        except Exception as e:
            st.error("No pude hablar con el bróker: " + config.redact(str(e)))
            return
        (st.success if res.ok else st.error)(res.mensaje)



with st.sidebar:
    estilo.marca()
    # El interruptor de modo, arriba del todo: Axel lo quiere para la demo, para enseñar la
    # versión fácil y cambiar a la técnica delante de quien sabe de trading, sin salir ni
    # perder el análisis que haya en pantalla.
    bienvenida.interruptor()
    st.header("Tu dinero")
    divisa = moneda_de(ss.get("mercado", "Cripto"))
    # `key` fijo: sin él, cambiar la divisa cambia la etiqueta, Streamlit lo toma por otro
    # widget y el capital vuelve a 100 sin avisar, recalculando un análisis ya guardado.
    capital = st.number_input(f"¿Cuánto puedes poner en esta operación? ({divisa})",
                              key="capital",
                              min_value=10.0, value=100.0, step=50.0)
    # La variable no se llama `estilo` porque este archivo importa el módulo `estilo`, y una
    # asignación aquí, al nivel del módulo, se lo llevaría por delante.
    # EN MODO FÁCIL LA BARRA SOLO PREGUNTA EL DINERO.
    #
    # Axel, 29-12-2026: «sale tu estilo, el usuario no sabe de eso, sale ajustes avanzados,
    # a penas sabe trading, porque ponerle ajustes avanzados, porque le pones donde van las
    # ordenes? que es eso?».
    #
    # Tenía razón y el fallo era mío: el modo fácil solo tocaba la pestaña de analizar, así
    # que la barra seguía siendo la de siempre. Una barra con «Prudente / Normal /
    # Atrevido», ocho deslizadores y dos nombres de bróker no es una pantalla limpia por
    # mucho que la de al lado lo sea.
    #
    # Lo que se esconde se queda en lo recomendado: estilo Normal y dinero de mentira. No
    # se pierde ninguna protección, solo deja de preguntarse.
    if TECNICO:
        estilo_elegido = st.radio("Tu estilo", list(PERFILES), index=1, captions=PERFIL_AYUDA)
    else:
        estilo_elegido = list(PERFILES)[1]   # Normal, el mismo `index=1` de arriba.
    cfg = dict(PERFILES[estilo_elegido])
    usar_cache = True

    # Los ocho deslizadores son de quien ya sabe qué mueve cada uno. En fácil no se
    # dibujan: `cfg` se queda con los valores del estilo Normal, que son los mismos
    # con los que arrancaban los deslizadores.
    if TECNICO:
        with st.expander("Ajustes avanzados"):
            st.caption("Si no sabes qué tocar, no toques nada: el estilo de arriba ya los fija.")
            cfg["riesgo_pct"] = st.slider("Riesgo por operación (% del capital)", 0.25, 5.0,
                                          float(cfg["riesgo_pct"]), 0.25)
            cfg["rr"] = st.slider("Por cada 1 que arriesgo, quiero ganar", 1.0, 4.0, float(cfg["rr"]), 0.5)
            cfg["atr_mult"] = st.slider(
                "Distancia del stop (× volatilidad)", 0.5, 3.0, float(cfg["atr_mult"]), 0.25,
                help="Más alto = stop más lejos, cantidad menor y menos probable que te saquen por ruido.")
            cfg["umbral_confianza"] = st.slider("Claridad mínima exigida", 0.0, 1.0,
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
    # El aviso del tope nombra una variable de entorno: eso es de quien instala la app, no
    # de quien la usa por primera vez.
    if TECNICO and capital > config._tope_por_orden():
        # Se dice aquí y no después de analizar: enterarse al final de que la orden no se
        # puede mandar, con los números ya delante, es la peor forma de enterarse.
        st.warning(f"Con {capital:.0f} {divisa} la orden puede pasar del tope de "
                   f"{config._tope_por_orden():.0f} USD por orden, y entonces habrá que ponerla "
                   f"a mano. El tope se sube con la variable MAX_ORDER_USD.")

    # «¿Dónde van las órdenes?» es una pregunta que nadie que empiece sabe contestar, y
    # Axel lo dijo así: «porque le pones donde van las ordenes? que es eso?».
    #
    # En fácil se escoge el primer entorno de práctica y no se pregunta. No se pierde la
    # protección: el dinero real sigue apagado y, si alguien lo enciende, ese entorno
    # tampoco se elige solo, porque esta lista empieza por los de mentira.
    entornos_posibles = [c for c, e in brokers.ENTORNOS.items()
                         if not e.es_real or config.trading_real_habilitado()]
    de_practica = [c for c in entornos_posibles if not brokers.ENTORNOS[c].es_real]

    if TECNICO:
        st.divider()
        st.markdown("**Dónde van las órdenes**")
        entorno_clave = st.radio(
            "Entorno", entornos_posibles, key="entorno", label_visibility="collapsed",
            format_func=lambda c: brokers.ENTORNOS[c].etiqueta,
            help="Testnet y paper usan dinero de mentira. Empieza siempre ahí.")
    else:
        entorno_clave = (de_practica or entornos_posibles)[0]
    entorno = brokers.ENTORNOS[entorno_clave]

    # Esto se enseña SIEMPRE, en los dos modos: es dinero de verdad. Una advertencia que se
    # esconde para no abrumar es exactamente la que no se puede esconder.
    if entorno.es_real:
        st.error("**DINERO DE VERDAD.** Cada orden que confirmes aquí se ejecuta con tu "
                 "dinero.", icon=":material/warning:")

    if TECNICO:
        if not entorno.disponible:
            st.warning(f"Faltan las claves de este entorno. Mira la pestaña Ayuda.")
        st.caption(f"Tope por orden: {config._tope_por_orden():.0f} USD."
                   + ("" if config.trading_real_habilitado()
                      else " El dinero real está apagado (TRADING_ENABLED)."))

    jev_ok = config.jev_key_available()
    # Las insignias dicen «todo bien», y «todo bien» no hace falta decirlo: en fácil solo se
    # enseña lo que está MAL, que es lo único que cambia lo que puedes hacer. En técnico se
    # ven las dos, porque ahí sirven para diagnosticar.
    #
    # Eran dos emojis, uno de visto y otro de cruz. Ahora son insignias de Streamlit: llevan
    # el color Y la palabra, así que un proyector que lave el verde no borra la información.
    if TECNICO:
        st.divider()
        st.markdown(":green-badge[Motor conectado]" if jev_ok
                    else ":red-badge[Falta la clave del motor]")
        st.markdown(":green-badge[Resumen con IA activo]" if llm.available()
                    else ":gray-badge[Resumen con IA sin configurar (opcional)]")
    elif not jev_ok:
        st.markdown(":red-badge[Falta la clave del motor]")
    if not jev_ok:
        st.caption("Mira la pestaña Ayuda.")

    auth.barra_de_sesion()

@st.cache_data(show_spinner=False)
def _manual() -> str | None:
    """El manual con sus capturas dentro. Se cachea porque son 400 KB y no cambian solos."""
    return manual.html()


# En modo fácil se entra por «Analizar», no por «Qué mirar».
#
# Axel, 29-12-2026: «en el facil no veo que hace nada de lo que te indique». Parte del
# problema era este: la primera pestaña es la de pegar un montón de noticias sin elegir
# activo, que es una herramienta de alguien que ya sabe lo que busca. Quien entra por
# primera vez caía ahí y no veía ni un gráfico.
#
# No se esconde: sigue estando y se puede pulsar. Solo deja de ser la puerta.
if not TECNICO and "pestana" not in ss:
    ss["pestana"] = "Analizar"

tab_explorar, tab_analizar, tab_ops, tab_tablero, tab_manual, tab_ayuda = st.tabs(
    ["Qué mirar", "Analizar", "Mis operaciones", "¿Funciona?", "Manual de uso", "Ayuda"],
    key="pestana", on_change="rerun")


# ================= QUÉ MIRAR =================

with tab_explorar:
    st.title("¿Qué miro hoy?")
    st.markdown(
        "Pega **todo lo que te llegó** (noticias, mensajes del grupo, capturas) sin elegir "
        "activo. Te digo de qué activos hablan y corro el análisis de siempre sobre cada uno, "
        "para enseñarte cuál sale mejor **con las reglas, no con la opinión del asistente**.")

    if not asistente.llm.available():
        st.warning(
            "Para esto hace falta el asistente, que es quien lee el material y dice de qué "
            "activos habla. Falta `OPENROUTER_API_KEY`: está explicado en la pestaña **Ayuda**.")
    elif not jev_ok:
        st.warning("Falta la clave del motor de decisión, y sin ella no se puede analizar "
                   "ningún candidato.")
    else:
        material = st.text_area(
            "Lo que te llegó",
            height=160,
            placeholder="Pega aquí los titulares, los mensajes del grupo, lo que sea.",
            key="material_explorar")
        subidos = st.file_uploader(
            "Capturas y documentos (puedes soltar varios a la vez)",
            type=["png", "jpg", "jpeg", "webp", "docx", "txt", "md"],
            accept_multiple_files=True, key="capturas_explorar",
            help="Suelta todo lo que tengas de hoy: no hay tope. Las capturas las leo como "
                 "imágenes y de los Word y los .txt saco el texto, así no tienes que abrirlos "
                 "y copiar a mano.")

        # Los documentos se leen aquí, no al pulsar el botón: así los problemas («este Word
        # está vacío») salen mientras todavía se puede cambiar el archivo.
        def _es_papel(f):
            return f.name.lower().endswith(documentos.EXTENSIONES)

        # El temporal de Word (~$...) acaba en .docx, así que cae del lado de los papeles y
        # `juntar` lo rechaza con su explicación. Mandarlo callando sería peor.
        capturas = [f for f in (subidos or []) if not _es_papel(f)]
        papeles = [(f.name, f.getvalue()) for f in (subidos or []) if _es_papel(f)]
        texto_de_papeles, problemas = documentos.juntar(papeles)

        for problema in problemas:
            st.warning(problema)
        if texto_de_papeles:
            st.caption(f"Leí {len(papeles) - len(problemas)} documento(s): "
                       f"{len(texto_de_papeles):,} caracteres de noticias.".replace(",", "."))

        c1, c2 = st.columns(2)
        # Esta pestaña tiene su propia temporalidad y su propio horizonte a propósito: no
        # puede depender de lo que esté elegido en «Analizar», porque aquí todavía no se ha
        # elegido activo y lo normal es explorar antes de entrar ahí.
        tf_ex = TEMPORALIDADES[c1.selectbox("Temporalidad", list(TEMPORALIDADES), index=1,
                                            key="tf_explorar")]
        hz_ex = HORIZONTES[c2.selectbox("¿Cuánto aguantarías la operación?", list(HORIZONTES),
                                        index=0, key="hz_explorar")]
        if capturas:
            # Se dice ANTES de pulsar, no después: así se ve que están todas contadas. El
            # número de tandas es información, no una decisión que haya que tomar.
            tandas = len(explorador.trocear([c.getvalue() for c in capturas]))
            st.caption(
                f"{len(capturas)} captura(s), que leo en {tandas} tanda(s) a la vez. "
                f"No hace falta cargarlas por partes.")

        todo = "\n\n".join(t for t in (material, texto_de_papeles) if t)

        if st.button("Dime qué mirar", type="primary", width="stretch",
                     disabled=not (todo or capturas)):
            imagenes = [c.getvalue() for c in capturas]
            barra = st.progress(0.0, text="Empezando...")

            # Esto corre en el hilo principal, no en los que leen y analizan: `explorar` los
            # va llamando según caen los resultados. Pintar desde un hilo de trabajo sería
            # exactamente lo que Streamlit no deja hacer.
            def avanzar(etapa: str, hechos: int, total: int) -> None:
                if etapa == "leer":
                    texto = (f"Leyendo el material: {hechos} de {total} tanda(s)"
                             if total > 1 else "Leyendo el material...")
                else:
                    texto = f"Analizando activos: {hechos} de {total}"
                barra.progress(hechos / total if total else 1.0, text=texto)

            try:
                ex_nueva = explorador.explorar(
                    todo, timeframe=tf_ex, horizonte=hz_ex, perfil=perfil,
                    imagenes=imagenes or None, al_avanzar=avanzar)
            finally:
                barra.empty()
            # Un documento ilegible es parte de lo que no se miró, igual que una captura de
            # más: va al mismo sitio, para que se vea junto y no en dos lugares distintos.
            ex_nueva.avisos.extend(problemas)
            st.session_state["exploracion"] = ex_nueva

        st.caption("¿Prefieres que las busque yo? Miro Cointelegraph para cripto y Alpaca "
                   "para acciones de EE. UU. **Si además pegaste algo arriba, lo sumo**: lo "
                   "tuyo no se pierde, y suele traer cosas que esas fuentes no tienen.")
        if st.button("Trae las noticias de hoy y dime qué mirar", width="stretch"):
            barra_n = st.progress(0.0, text="Buscando noticias...")
            try:
                tandas = prensa.de_hoy()
                texto_noticias, avisos_n = prensa.juntar(tandas)
                if not texto_noticias:
                    # Ninguna fuente dio nada. Eso NO se presenta como «hoy no pasa nada»:
                    # los avisos dicen cuál falló y cuál respondió vacía.
                    st.session_state["exploracion"] = explorador.Exploracion(
                        error="No conseguí noticias de ninguna fuente.", avisos=avisos_n)
                else:
                    def avanzar_n(etapa: str, hechos: int, total: int) -> None:
                        texto = ("Leyendo las noticias..." if etapa == "leer"
                                 else f"Analizando activos: {hechos} de {total}")
                        barra_n.progress(hechos / total if total else 1.0, text=texto)

                    # Lo que pegó Axel va PRIMERO y se suma, no se sustituye. Antes este
                    # botón analizaba solo lo traído de internet, así que pegar las noticias
                    # del grupo y pulsar aquí las tiraba sin decir nada. Y son justo las que
                    # Cointelegraph y Alpaca no tienen: el grupo, el recorte de periódico,
                    # lo de su país.
                    material_propio = "\n\n".join(
                        t for t in (todo, texto_noticias) if t)
                    imagenes_n = [c.getvalue() for c in capturas]
                    ex_n = explorador.explorar(
                        material_propio, timeframe=tf_ex, horizonte=hz_ex, perfil=perfil,
                        imagenes=imagenes_n or None, al_avanzar=avanzar_n)
                    if todo or imagenes_n:
                        trozos = []
                        if todo:
                            trozos.append("lo que pegaste")
                        if imagenes_n:
                            trozos.append(f"{len(imagenes_n)} captura(s)")
                        avisos_n.append("Además de las fuentes, analicé " + " y ".join(trozos) + ".")
                    # Cuántas trajo cada fuente, para que no parezca que salió de la nada.
                    for t in tandas:
                        if t.noticias:
                            avisos_n.append(f"{t.fuente}: {len(t.noticias)} noticias.")
                    ex_n.avisos.extend(avisos_n + problemas)
                    st.session_state["exploracion"] = ex_n
            finally:
                barra_n.empty()

    # El barrido NO pasa por el asistente: lee precios, no noticias. Tenerlo detrás de
    # `llm.available()` sería un acople inventado, y además dejaría sin consejo a quien no
    # tenga clave de OpenRouter justo el día que más falta le hace.
    if jev_ok:
        st.divider()
        st.markdown("#### ¿No tienes noticias a mano?")
        st.caption(
            f"Miro yo los {explorador.UNIVERSO} activos más negociados, me quedo con los "
            f"{explorador.FINALISTAS} que mejor pintan por precio y a esos les corro el "
            "análisis de siempre. No hace falta que pegues nada.")
        b1, b2, b3 = st.columns(3)
        mercado = b1.selectbox("Dónde busco", list(ACTIVOS), key="mercado_barrer")
        tf_b = TEMPORALIDADES[b2.selectbox("Temporalidad", list(TEMPORALIDADES), index=1,
                                           key="tf_barrer")]
        hz_b = HORIZONTES[b3.selectbox("¿Cuánto aguantarías?", list(HORIZONTES), index=0,
                                       key="hz_barrer")]
        if st.button(f"Busca tú en {mercado.lower()}", width="stretch"):
            barra_m = st.progress(0.0, text="Empezando...")

            def avanzar_m(etapa: str, hechos: int, total: int) -> None:
                texto = (f"Mirando precios: {hechos} de {total}" if etapa == "cribar"
                         else f"Preguntando por los mejores: {hechos} de {total}")
                barra_m.progress(hechos / total if total else 1.0, text=texto)

            try:
                st.session_state["exploracion"] = explorador.barrer_mercado(
                    ACTIVOS[mercado][0], timeframe=tf_b, horizonte=hz_b, perfil=perfil,
                    al_avanzar=avanzar_m)
            finally:
                barra_m.empty()

    ex = st.session_state.get("exploracion")
    if ex is not None:
        st.divider()
        if ex.error:
            st.error(f"No pude leer el material: {ex.error}")
            # Los avisos van TAMBIÉN aquí. Son los que dicen cuál fuente falló y por qué, y
            # sin ellos «no conseguí noticias» se lee como «hoy no pasa nada», que es la
            # confusión que este camino existe para evitar.
            for aviso in ex.avisos:
                st.warning(aviso)
        elif not ex.candidatos:
            st.info(
                "No encontré ningún activo concreto en lo que pegaste. Puede que la noticia "
                "hable del mercado en general, sin nombrar ninguna empresa ni moneda.")
            for aviso in ex.avisos:
                st.warning(aviso)
        else:
            for aviso in ex.avisos:
                st.warning(aviso)

            if ex.resumen:
                st.markdown(f"**Lo que cuentan:** {ex.resumen}")

            mejor = ex.mejor
            if mejor is not None:
                # En un barrido de mercado NO viaja ningún texto a «Analizar». El `por_que`
                # de la criba es una señal de precio («tendencia corta al alza»), y ese campo
                # es el de noticias: metida ahí, la misma señal se contaría dos veces, y
                # encima como contexto positivo. Las noticias solo deben FRENAR una compra,
                # así que equivocarse por ese lado es el lado caro.
                contexto = "" if ex.de_mercado else mejor.por_que
                estilo.veredicto(
                    f"Hoy miraría {mejor.simbolo}", "verde",
                    f"Es el que da señal de compra de los {len(ex.analizados)} que analicé. "
                    + ("Pulsa el botón: te lleva con el activo ya puesto." if ex.de_mercado
                       else "Pulsa el botón: te lleva con el activo y la noticia ya puestos."))
                st.button(f"Analizar {mejor.simbolo}", type="primary", width="stretch",
                          key=f"ir_{mejor.simbolo}", on_click=elegir_en_analizar,
                          args=(mejor.simbolo, mejor.fuente, contexto))
            else:
                estilo.veredicto(
                    "Hoy no hay nada que operar", "gris",
                    "Analicé los activos de los que hablan estas noticias y ninguno da señal "
                    "de compra. Que la noticia sea buena no quiere decir que el precio lo "
                    "esté. No operar también es operar bien.")

            for c in ex.para_revisar:
                st.info(f"**{c.simbolo}** quedó en zona gris: ni señal ni descarte. "
                        f"Si quieres, míralo tú en **Analizar**.")
                st.button(f"Analizar {c.simbolo}", key=f"ir_{c.simbolo}",
                          on_click=elegir_en_analizar,
                          args=(c.simbolo, c.fuente, "" if ex.de_mercado else c.por_que))

            if ex.analizados:
                st.markdown("#### Lo que salió, de mejor a peor")
                # La columna del motivo cambia de nombre según de dónde vino la tanda:
                # «qué dice la noticia» sobre un barrido de mercado sería mentira, porque
                # ahí no hubo ninguna noticia.
                col_motivo = ("Por qué lo miré" if ex.de_mercado else "Qué dice la noticia")
                ayuda_motivo = ("Las señales de precio que hicieron que mereciera una consulta. "
                                "No es la decisión: la decisión es el veredicto."
                                if ex.de_mercado else
                                "Lo que el asistente entendió de la noticia. No es la decisión: "
                                "la decisión es el veredicto.")
                st.dataframe(
                    [{"Activo": c.simbolo, "Empresa o moneda": c.nombre,
                      col_motivo: c.por_que,
                      "Veredicto": c.accion, "Puntaje": round(c.puntaje, 1)}
                     for c in ex.analizados],
                    hide_index=True, width="stretch",
                    column_config={col_motivo: st.column_config.TextColumn(
                        width="large", help=ayuda_motivo)})
                st.caption(
                    "El puntaje y el veredicto salen de las reglas y del motor, mirando precios "
                    "reales. El asistente solo dijo de qué activos habla el material: no ve "
                    "ni un precio, y no decide nada de esta tabla.")

            if ex.sin_analizar:
                with st.expander(f"{len(ex.sin_analizar)} que no pude analizar"):
                    for c in ex.sin_analizar:
                        st.markdown(f"- **{c.nombre}**: {c.descartado}")

            if ex.riesgos:
                with st.expander("Lo que podría salir mal, según el material"):
                    for r in ex.riesgos:
                        st.markdown(f"- {r}")


# ================= ANALIZAR =================

with tab_analizar:
    st.title("Kanalo")
    if TECNICO:
        st.caption("Elige el activo, pega lo que esté pasando y pulsa Analizar. Te digo si hay compra, "
                   "a qué precio, cuánto comprar y dónde poner el stop. Si quieres, pone la "
                   "orden por ti, pero solo después de que tú la confirmes.")
    else:
        st.caption("Te pregunto una cosa cada vez. Cuando contestes, paso a la siguiente.")

    paso = ss.setdefault("paso", PASO_ACTIVO) if not TECNICO else None

    # ---- Pregunta 1: qué mirar ----
    #
    # Axel, 29-12-2026: «deberia analizar primero antes de ponerle un stock de una vez».
    #
    # Tenía razón y era el fallo de raíz del modo newbie: la primera pregunta le pedía
    # elegir un activo, que es justo lo que no sabe. Y como el desplegable viene con algo
    # puesto (Bitcoin, o Apple en acciones), quien no sabe acaba analizando lo que le tocó
    # por defecto, no lo que tenía sentido mirar hoy.
    #
    # Ahora la primera pregunta la contesta el sistema: mira el mercado, lo criba y propone.
    # Esto no es nuevo, es la pestaña «Qué mirar» de siempre; lo que cambia es que en
    # newbie es la PUERTA y no una herramienta aparte que hay que descubrir.
    if TECNICO or paso == PASO_ACTIVO:
        if not TECNICO:
            pregunta("¿Qué miro hoy?",
                     "No hace falta que sepas qué activo. Miro el mercado y te digo cuál "
                     "tiene mejor pinta ahora mismo.")
        mercado = st.segmented_control("¿Qué quieres mirar?", list(ACTIVOS), default="Cripto",
                                       key="mercado",
                                       label_visibility="collapsed" if not TECNICO else "visible"
                                       ) or "Cripto"
    else:
        # Contestada: se queda guardada y la pregunta se recoge en una línea.
        mercado = ss.get("facil_mercado", "Cripto")
    nombre_fuente, catalogo = ACTIVOS[mercado]

    # En fácil, un solo control a lo ancho. Los dos desplegables técnicos no desaparecen
    # porque estorben: desaparecen porque quien entra por primera vez no tiene forma de
    # elegir bien entre «velas de 15 minutos» y «velas de 4 horas», y una pregunta que no
    # sabes responder no te da control, te da miedo a equivocarte.
    #
    # Se quedan en los valores recomendados, que son los MISMOS que traían por defecto. El
    # modo no cambia la decisión: cambia cuántas preguntas te hace antes.
    # Intradía con velas de 1h por decisión de Axel (11-12-2026). El motivo es que una
    # decisión a días tarda 5 días en resolverse, y así no hay forma de saber si el sistema
    # acierta antes de la presentación. Con 1h el horizonte son 12 velas: medio día.
    #
    # En newbie se fijan aquí arriba porque el barrido los necesita antes de proponer nada.
    # Son los MISMOS valores que traían por defecto los desplegables del modo técnico.
    if not TECNICO:
        tf = TEMPORALIDADES[list(TEMPORALIDADES)[1]]
        horizonte = HORIZONTES[list(HORIZONTES)[0]]

    if TECNICO:
        columnas = st.columns(3)
        c1, c2, c3 = columnas
        # Un solo control: la lista se escribe para buscar, y lo que no esté se escribe entero.
        eleccion = c1.selectbox("Qué activo", list(catalogo), accept_new_options=True,
                                key=f"activo_{mercado}",
                                help="Escribe para buscar. Si no está en la lista, escribe el "
                                     "símbolo tal cual lo usa el mercado: LINKUSDT en cripto, "
                                     "AMD en acciones.")
        simbolo = catalogo.get(eleccion) or str(eleccion).upper().strip()
        tf = TEMPORALIDADES[c2.selectbox("Temporalidad", list(TEMPORALIDADES), index=1)]
        horizonte = HORIZONTES[c3.selectbox("¿Cuánto aguantarías la operación?",
                                            list(HORIZONTES), index=0)]
    elif paso == PASO_ACTIVO:
        simbolo = propone_que_mirar(mercado, catalogo, nombre_fuente, perfil, tf, horizonte)
    else:
        simbolo = ss.get("facil_simbolo", "")
        ya_contestado("Vas a mirar", simbolo, PASO_ACTIVO, "cambiar_activo")
        if paso == PASO_ACTIVO:
            # Ya no hay botón «Siguiente»: elegir un activo ES contestar la pregunta, y un
            # paso de confirmación en medio no añade nada.
            st.caption("Miro velas de 1 hora y una operación de unas horas, que es lo "
                       "recomendado. Si quieres elegirlo tú, cambia a **Técnico** en la barra "
                       "de la izquierda.")

    # Cambiar de activo tira la noticia heredada: la de NET no vale para MRVL, y una
    # noticia pegada al activo equivocado es peor que no tener ninguna.
    heredada = ss.get("noticia_de_explorar") or ("", "")
    if heredada[0] != simbolo:
        heredada = ("", "")
        ss.pop("noticia_de_explorar", None)

    if ss.pop("vengo_de_explorar", None) == simbolo:
        st.success(
            f"Vienes de «Qué mirar»: {simbolo} ya está elegido" +
            (f", y me traje lo que decía la noticia. Solo queda pulsar Analizar."
             if heredada[1] else ". Solo queda pulsar Analizar."))

    # El aviso de «la bolsa está cerrada» se da en la PROPIA pregunta, no después.
    #
    # Axel, 29-12-2026: «si le da siguiente en un stock le manda el mensaje que la bolsa
    # esta cerrada». Enterarte de que no se puede operar justo después de haber elegido es
    # la peor forma de enterarte: ya hiciste el trabajo.
    aviso_mercado(nombre_fuente)

    # El gráfico se dibuja aquí, pero se rellena al final del script: para entonces ya se sabe si
    # hay una decisión cuyas líneas pintar encima.
    #
    # En fácil no aparece hasta que hay resultado. Axel lo pidió en ese orden: «al momento de
    # que el newbie le de analizar (...) le muestra la grafica de velas». Un gráfico antes de
    # preguntar nada es justo el bombardeo que se quería evitar.
    contenedor_grafico = st.container() if (TECNICO or paso == PASO_RESULTADO) else None

    conv = ss.setdefault("conv", asistente.Conversacion())
    hay_asistente = llm.available()
    noticias_sueltas = ""

    captura = None

    # ---- Pregunta 2: qué se dice de este activo ----
    #
    # Axel: «ya cuando el sistema le pida noticias o chismes del mercado». Antes esto era un
    # desplegable cerrado que ponía «opcional»: nadie lo abría, así que el sistema decidía
    # casi siempre sin el contexto que lo mejora.
    if not TECNICO and paso == PASO_NOTICIAS:
        pregunta(f"¿Sabes algo de {simbolo}?",
                 "Si leíste una noticia, viste un comentario o te llegó algo por el grupo, "
                 "pégalo aquí. Si no tienes nada, puedes analizar igual.")
    elif not TECNICO and paso == PASO_RESULTADO:
        ya_contestado("Vas a mirar", simbolo, PASO_ACTIVO, "cambiar_activo_r")
        ya_contestado("Le conté", conv.texto_pegado[:70] + "..." if len(conv.texto_pegado) > 70
                      else (conv.texto_pegado or "nada, analiza solo con el precio"),
                      PASO_NOTICIAS, "cambiar_noticias")

    if TECNICO or paso == PASO_NOTICIAS:
      with st.expander("¿Está pasando algo? Cuéntaselo al asistente (opcional, pero mejora la "
                       "decisión)", expanded=bool(conv.mensajes) or not TECNICO):
        if hay_asistente:
            st.caption("Pega noticias, posts, rumores, lo que sea. También **capturas, y "
                       "varias a la vez**: arrástralas todas al cuadro de abajo o selecciónalas "
                       "juntas con el clip. Te digo qué entendí y te pregunto lo que falte. "
                       "Yo no decido ni calculo montos: eso son reglas.")
            for m in conv.mensajes:
                with st.chat_message("user" if m["rol"] == "usuario" else "assistant"):
                    # También lo del usuario: lo que Axel pega viene de fuera, y se pinta igual.
                    if m["texto"]:
                        st.markdown(fuera(m["texto"]))
                    for captura_pegada in m.get("imagenes", []):
                        st.image(captura_pegada, width=320)
            # Las capturas que no se pudieron leer. Se guardaron antes del `st.rerun()`
            # porque un `st.error` pintado justo antes del refresco no llega a verse nunca:
            # Axel subía algo ilegible y se quedaba sin saberlo.
            for rechazada in st.session_state.pop("capturas_rechazadas", []):
                st.error(rechazada)
            if conv.uso.dolares or conv.uso.tokens_entrada:
                st.caption(f"Esta conversación lleva {coste(conv.uso)}.")
            if conv.mensajes and st.button("Empezar de nuevo", key="limpiar_chat"):
                ss.conv = asistente.Conversacion()
                st.rerun()
        else:
            st.info("El asistente de texto está apagado: falta `OPENROUTER_API_KEY` o "
                    "`LLM_MODEL`. Puedes pegar el texto igual y va tal cual al motor. "
                    "Te lo explico en la pestaña **Ayuda**.")
            st.warning("Con el asistente apagado **no se pueden leer capturas de noticias**: "
                       "tendrás que escribir el texto a mano. La captura del gráfico de aquí "
                       "abajo sí funciona, porque esa la mira el motor y no el asistente.")
            noticias_sueltas = st.text_area(
                "Noticias y comentarios", height=150,
                placeholder="Pega titulares, resúmenes o lo que se dice en redes.")

        captura = st.file_uploader("Captura de tu gráfico", type=["png", "jpg", "jpeg"],
                                   help="Opcional. Si la subes, el motor también mira el dibujo "
                                        "de las velas.")

    if hay_asistente and (TECNICO or paso == PASO_NOTICIAS):
        pegado = st.chat_input(
            "Pega aquí lo que has leído, o arrastra una captura",
            accept_file="multiple", file_type=["png", "jpg", "jpeg", "webp", "gif"])
        if pegado:
            # Con `accept_file`, lo que devuelve trae `.text` y `.files`.
            escrito = (pegado.text or "").strip()
            capturas, rechazadas = [], []
            for f in (pegado.files or []):
                try:
                    datos = f.getvalue()
                    asistente.llm.validar_imagen(datos)   # antes de gastar una llamada
                    capturas.append(datos)
                except asistente.llm.ImagenIlegible as e:
                    # El nombre del fichero lo pone quien sube la imagen: contenido de fuera,
                    # y lo que se pinta renderiza markdown. Es el agujero del #15 otra vez.
                    rechazadas.append(f"**{fuera(f.name)}**: {fuera(e)}")
                except Exception as e:
                    rechazadas.append(f"No pude leer **{fuera(f.name)}**. " + fuera(e))
            conv.decir("usuario", escrito, capturas)
            with st.spinner(
                    f"Leyendo {len(capturas)} capturas… (unos {max(5, len(capturas))} segundos)"
                    if len(capturas) > 1 else
                    "Leyendo la captura..." if capturas else "Leyendo lo que me pasaste..."):
                try:
                    # Los indicadores van cacheados, así que esto no es una llamada más al
                    # mercado. Sin ellos el asistente hablaría de las noticias sin saber si el
                    # precio está subiendo o bajando, que es media conversación.
                    try:
                        indicadores = cargar_mercado(simbolo, tf, nombre_fuente)[1]
                    except Exception:
                        indicadores = {}
                    asistente.responder(conv, simbolo, tf, indicadores)
                except Exception as e:
                    conv.decir("asistente", "No pude procesarlo. "
                               + fuera(mensaje_error(e, simbolo)))
            if rechazadas:
                st.session_state["capturas_rechazadas"] = rechazadas
            st.rerun()
        noticias, redes = conv.texto_pegado, ""
        usar_llm = conv.contexto is not None

    # Lo que venía de «Qué mirar», si aquí no se ha pegado nada. Lo que escriba Axel manda:
    # si abre el chat y cuenta algo, eso es más fresco que el titular de hace un rato.
    if heredada[1] and not noticias:
        noticias = heredada[1]
        st.caption(f"Analizo con lo que decía la noticia de {simbolo}: «{fuera(heredada[1])}». "
                   f"Si cuentas algo en el chat de arriba, mando lo tuyo en su lugar.")
    else:
        # Si el asistente se apaga a mitad (se cae la clave, se quita LLM_MODEL), lo que Axel
        # ya había pegado en el chat no se tira: va tal cual al motor, que es lo que promete el
        # RF5. Antes se perdía teniéndolo al lado.
        noticias = noticias_sueltas or conv.texto_pegado
        redes, usar_llm = "", False

    if not jev_ok:
        st.error("No encuentro la clave del motor de decisión en este PC, así que no puedo "
                 "analizar. "
                 "En la pestaña **Ayuda** te explico cómo dejarla puesta.")

    grafico = None
    if captura is not None:
        try:
            grafico = captura.getvalue()
            asistente.llm.validar_imagen(grafico)
        except asistente.llm.ImagenIlegible as e:
            st.error("La captura del gráfico no vale: " + fuera(e))
            grafico = None

    # En fácil el botón solo sale en la pregunta de las noticias: es lo que la cierra.
    # En el resultado no se repite, porque ahí ya no es una pregunta sino una respuesta.
    hay_boton = TECNICO or paso == PASO_NOTICIAS
    if hay_boton and st.button("Analizar ahora", type="primary", width="stretch",
                               disabled=not jev_ok):
        peticion = orq.Peticion(
            simbolo=simbolo, timeframe=tf, horizonte=horizonte, perfil=perfil,
            nombre_fuente=nombre_fuente, noticias=noticias, redes=redes,
            imagen=grafico,
            # El formato, de los BYTES. Salía del nombre del fichero, que lo pone quien sube
            # la imagen: el único camino que quedaba sin validar.
            formato_imagen=asistente.llm.formato_de(grafico) if grafico else "png",
            usar_llm=bool(usar_llm), usar_cache=usar_cache,
            contexto_ya_hecho=conv.contexto if hay_asistente else None)

        with st.spinner(f"Leyendo {fuente(nombre_fuente).nombre}, consultando el motor y "
                        f"calculando el riesgo..."):
            res = orq.analizar(peticion, cargar_mercado=cargar_mercado,
                               estado_mercado=estado_del_mercado)

        # Los avisos de los pasos que fallaron sin tumbar el analisis.
        paso_ctx = res.traza.agente("Analista de contexto")
        if paso_ctx is not None and paso_ctx.estado == "error":
            st.warning(fuera(paso_ctx.nota))

        if res.error:
            st.error(mensaje_error(RuntimeError(res.error), simbolo))
        else:
            # Las velas no se guardan: el grafico las pide por su cuenta y cacheadas.
            ss.res = {"simbolo": simbolo, "tf": tf, "ind": res.indicadores,
                      "filtros": res.filtros, "fuente": nombre_fuente,
                      "tipo_activo": res.tipo_activo, "answers": res.answers,
                      "debug": res.debug, "ctx": res.contexto,
                      "journal_id": res.journal_id, "traza": res.traza.como_lista(),
                      "explicacion": ""}

            # Contestadas las dos preguntas: el formulario pasa a enseñar la respuesta.
            #
            # `paso` se actualiza TAMBIÉN en la variable local, no solo en la sesión: el
            # resto del script sigue corriendo en esta misma pasada y lee la local. Sin
            # esto, el resultado no se pintaba hasta la siguiente interacción, y el
            # formulario de «¿qué hiciste con esto?» no llegaba a salir.
            if not TECNICO:
                ss["paso"] = paso = PASO_RESULTADO

            # El asistente cuenta el resultado. Recibe los números ya calculados: no los pide,
            # no los propone y no los puede cambiar.
            if hay_asistente and res.decision:
                with st.spinner("Preparando la explicación..."):
                    texto, uso = asistente.explicar(res.decision, res.answers, res.contexto,
                                                    peticion.noticias)
                ss.res["explicacion"] = texto
                # Se guarda de qué números hablaba. La decisión se recalcula en cada rerun
                # (cambiar el dinero, un veto nuevo), y un párrafo explicando una compra
                # encima de un banner rojo de veto es peor que no tener explicación.
                ss.res["explicacion_de"] = _huella(res.decision)
                conv.uso = conv.uso + uso

    # ---- Resultado (se recalcula si cambias el dinero o el estilo) ----
    # EL RESULTADO SOLO SE PINTA CUANDO TOCA.
    #
    # Axel, 29-12-2026: «retrocedi al perfil de facil y se quedo con la pantalla de pro, no
    # regreso». El fallo estaba aquí: el resultado se pintaba siempre que existiera un
    # análisis guardado, mirase o no el paso en el que ibas. Al volver a modo newbie salía
    # la primera pregunta Y debajo el resultado entero del análisis anterior, que es justo
    # lo contrario de una pantalla limpia.
    #
    # El análisis NO se borra: sigue guardado y vuelve a salir en cuanto llegas al paso del
    # resultado. Lo que cambia es cuándo se enseña.
    # `d` es la decisión y vive dentro del bloque de abajo. Fuera tiene que existir igual,
    # porque el gráfico mira si hay vetos para decidir si pinta las líneas.
    d = None

    if "res" in ss and (TECNICO or paso == PASO_RESULTADO):
        r = ss.res
        a = r["answers"]
        d = dec.decidir(a, r["ind"], r["filtros"], perfil, r["simbolo"],
                        r.get("tipo_activo", "cripto"))
        # El Gestor de riesgo se vuelve a pasar a proposito: si la bolsa cerro mientras mirabas
        # la pantalla, o subiste el dinero hasta pasarte del tope, el veto tiene que salir ahora
        # y no en el proximo analisis.
        d = riesgo.aplicar(d, vetos_de(d, r, capital, perfil))
        titulo, tono, explica = VEREDICTOS.get(d["accion"], (d["accion"], "gris", ""))

        st.divider()
        estilo.veredicto(titulo, tono, explica)
        st.write(f"**{r['simbolo']}** · {r['tf']}")
        # Lo primero que se lee después del veredicto: hacia qué lado y qué le faltó.
        if TECNICO:
            st.info(en_una_linea(d, a))
        else:
            # En fácil se contesta primero la pregunta que se hizo («¿a la subida o a la
            # bajada?») y después el porqué, en una frase. El detalle con los umbrales vive
            # en el modo técnico.
            lado, porque = a_donde_apuesta(d)
            with st.container(border=True):
                st.markdown(f"### {lado}")
                st.write(porque)
                st.caption(en_una_linea(d, a))

        for v in d.get("vetos", []):
            st.error(f"**{v['regla']}.** {v['motivo']}")
        if d.get("vetos"):
            st.caption("Abajo tienes lo que se habría hecho y por qué se detuvo, en «Cómo se "
                       "decidió». No pongas la orden.")

        if r.get("explicacion") and r.get("explicacion_de") == _huella(d):
            with st.chat_message("assistant"):
                st.markdown(r["explicacion"])
                st.caption("Te lo cuenta el asistente a partir del resultado ya calculado. "
                           "Los números salen de las reglas, no de él.")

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

            if not TECNICO:
                explicar_los_numeros(d, quote)

            aviso = ss.pop(f"resultado_orden_{r.get('journal_id')}", None)
            if aviso:
                (st.success if aviso["ok"] else st.error)(aviso["mensaje"])

            panel_de_la_orden(d, r, entorno, quote)

            donde = "en Binance" if r.get("tipo_activo", "cripto") == "cripto" else "en tu bróker"
            with st.expander(f"Prefiero ponerla yo {donde}"):
                for i, p in enumerate(d["pasos"], 1):
                    st.markdown(f"{i}. {p}")

        # LA TABLA DE REGLAS Y UMBRALES, SOLO EN TÉCNICO.
        #
        # Axel, 29-12-2026: «pantalla limpia, y que mostrara solo lo necesario sin abrumar
        # con información». Esto es seis reglas con sus porcentajes y sus mínimos, más las
        # barras del motor. A quien sabe de trading le dice exactamente por qué; a quien
        # empieza le dice que hay seis cosas que no entiende.
        #
        # No se pierde nada importante: el porqué en una frase ya está arriba, en
        # `en_una_linea`, y es la misma información dicha para quien no sabe leerla.
        if TECNICO:
          with st.container(border=True):
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Qué se cumplió y qué no**")
                for nombre, ok, detalle in d["checks"]:
                    # El nombre de la regla sale tal cual de `decision.py`: no se toca.
                    st.markdown(f"{estilo.insignia(ok)} **{nombre}** · {detalle}")
                for n in d["notas"]:
                    st.caption(n)
                if d.get("inverso"):
                    # La noticia del activo original NO viaja con el botón, y es a
                    # propósito: una mala noticia sobre el S&P hace subir a SH, pero la
                    # regla «sin malas noticias» la leería como un motivo para no comprarlo
                    # y vetaría justo la operación que se aprovecha de ella. SH se analiza
                    # con sus propias velas y sin texto prestado.
                    st.button(f"Analizar {d['inverso']}", key=f"inv_{d['inverso']}",
                              on_click=elegir_en_analizar,
                              args=(d["inverso"], "alpaca", ""), width="stretch")
            with c2:
                st.markdown("**Cómo lo ve el motor**")
                # Antes aquí se nombraba la herramienta. Lo que SÍ hay que seguir diciendo
                # es qué hace, porque es el argumento del proyecto: el motor no escribe
                # textos, solo contesta preguntas con números, y decidir con números es lo
                # que lo separa de pedirle consejo a una IA de texto.
                st.caption("El motor de decisión no escribe textos ni recomienda: solo "
                           "responde preguntas con números, y las reglas de aquí al lado "
                           "deciden con esos números.")
                dirn = a["direccion"]
                p_long = dirn["probabilities"].get("long", 0)
                st.markdown(f"El motor dice que **{dec.TRADUCCION.get(dirn['choice'], dirn['choice'])}**, "
                            f"y lo ve con una claridad del {dirn.get('confidence', 0):.0%}.")
                # El malentendido más caro de la pantalla: sin esto, un 34 % se lee como
                # «34 % de posibilidades de que salga bien». La claridad mide lo nítida que
                # fue la lectura, no si la operación gana. El tablero ya lo avisaba en su
                # pestaña; aquí, que es donde se decide, no lo decía nadie.
                # Este aviso ya existía, pero al FINAL del panel, cinco barras por debajo
                # del número que matiza: leías «claridad 34 %» arriba y te enterabas abajo,
                # si llegabas. Aquí está pegado al número, y de paso dice lo que faltaba:
                # que una lectura clarísima puede salir mal igual.
                st.caption("Ojo: la claridad dice qué tan nítidos son los datos, NO las "
                           "posibilidades de ganar. Una lectura muy clara puede salir mal.")
                # El rótulo dice cómo se lee la barra, no cómo va la cosa ahora mismo: a 4%
                # la «probabilidad de que suba» no está empujando nada, así que llamar al
                # grupo «empujan» sería decir algo que no es cierto. Lo que falta es la
                # dirección, y eso es exactamente lo que se dice.
                st.caption("Mejor cuanto más llena la barra")
                st.progress(p_long, text=f"Probabilidad de que suba: {p_long:.0%}")
                st.progress(a["fuerza_tendencia"]["score"] / 4,
                            text=f"Fuerza de la tendencia: {a['fuerza_tendencia']['score']:.1f} de 4")
                # «2,9 de 4» no dice de qué es 4. Los extremos sí.
                st.caption("En la tendencia, 0 es cayendo con fuerza y 4 es subiendo con "
                           "fuerza. La mitad, 2, es un mercado plano.")
                for k, et in ETIQUETAS_JEV.items():
                    if k in a and k not in FRENOS_JEV:
                        v = a[k]["noul"]
                        st.progress(v, text=f"{et}: {v:.0%} ({nivel(v)})")
                frenos = [(k, et) for k, et in ETIQUETAS_JEV.items()
                          if k in a and k in FRENOS_JEV]
                if frenos:
                    st.caption("Mejor cuanto más vacía la barra")
                    for k, et in frenos:
                        v = a[k]["noul"]
                        st.progress(v, text=f"{et}: {v:.0%} ({nivel(v)})")

        # En modo técnico ya viene abierto: quien sabe de trading quiere los
        # indicadores a la vista, no detrás de un clic.
        if TECNICO:
          with st.expander("El mercado ahora", expanded=True):
            ind = r["ind"]
            m = st.columns(4)
            m[0].metric("Precio", f"{ind['precio']:g}")
            m[1].metric("RSI 14", ind["rsi14"],
                        help="Menos de 30 = muy vendido. Más de 70 = muy comprado.")
            m[2].metric("Volatilidad (ATR)", f"{ind['atr_pct']} %")
            m[3].metric("Últimas 24 velas", f"{ind['variacion_ultimas_24_velas_pct']} %")

            # El posicionamiento NO se enseña nunca sin su fecha: el informe sale los viernes
            # y refleja el martes anterior, así que puede tener diez días. Un número de hace
            # diez días presentado como de hoy es peor que no enseñar ninguno.
            if cftc.hay_cobertura(r["simbolo"]):
                try:
                    pos = cftc.posicion_de(r["simbolo"])
                except cftc.SinRespuesta as e:
                    # «No pude preguntar» no se calla: callarlo lo volvería «no hay nada raro».
                    st.caption(f"No pude consultar el posicionamiento de la CFTC: "
                               f"{config.redact(str(e))}")
                    pos = None
                if pos is not None:
                    st.caption(f"**Grandes especuladores:** {pos.como_texto()}. "
                               f"Es lo que apuestan en el futuro de {pos.contrato.split(' - ')[0]}, "
                               "no en este activo exacto.")
            else:
                st.caption("La CFTC no publica posicionamiento de este activo. No es que estén "
                           "igualados: es que no hay informe.")

        # En técnico se abre, y en fácil no se enseña. Ya no es un volcado de JSON: eso era
        # código en pantalla, y quien sabe de trading no tiene por qué saber leerlo.
        if TECNICO:
          with st.expander("Lo que respondió el motor", expanded=True):
            st.caption(f"Respuesta desde "
                       f"{'la copia guardada' if r['debug']['desde_cache'] else 'la API'}"
                       f" · guardada en Mis operaciones con el número {r['journal_id']}.")
            tabla_del_motor(a)

        # ---- Y aquí mismo, si la hiciste y cómo acabó ----
        #
        # Axel, 28-12-2026: «más abajo le indique dónde colocar si lo hizo y si le funcionó
        # para que el sistema vaya manteniendo la bitácora».
        #
        # Esto ya existía, pero en la pestaña «Mis operaciones»: había que cambiar de
        # pestaña, buscar tu análisis en una lista y rellenar un formulario. Lo que está en
        # otra pestaña no se apunta, y sin resultados apuntados la pestaña «¿Funciona?» se
        # queda en «—» para siempre y el sistema nunca puede demostrar si sirve. Lo que
        # Axel pidió desde el principio (que aprenda de sus resultados) depende de esto.
        #
        # Escribe en `resultado` y `pnl`, que son las columnas de lo que Axel anota a mano.
        # Las `auto_*` del evaluador no se tocan, ni al revés: ese reparto está decidido.
        if r.get("journal_id"):
            apuntar_como_acabo(r, d)

        # Los seis pasos del análisis son el argumento del proyecto delante de alguien que
        # sabe («mira, la IA de texto no devuelve ningún monto»). Para quien empieza es un
        # diagrama más que no pidió.
        if TECNICO and r.get("traza"):
            with st.container(border=True):
                st.markdown("#### Cómo se decidió")
                st.caption("Los seis pasos del análisis, en orden, con lo que recibió y "
                           "devolvió cada uno. Fíjate en que el paso que usa IA de texto no "
                           "devuelve ningún monto: los montos los calcula el código.")
                panel_de_la_traza(traza_al_dia(r["traza"], d))

    # ---- El gráfico, ya sabiendo si hay líneas que pintar ----
    #
    # Las líneas solo se dibujan si la decisión guardada es de ESTE símbolo y ESTA temporalidad.
    # Si cambias de moneda después de analizar, el gráfico nuevo sale limpio en vez de enseñar
    # los niveles de otra cosa.
    mismo = ("res" in ss and ss.res["simbolo"] == simbolo and ss.res["tf"] == tf
             and ss.res.get("fuente", "binance") == nombre_fuente)
    # Con un veto no se pintan las líneas: la pantalla dice que no pongas la orden, y un
    # gráfico con la entrada y el objetivo dibujados invita justo a lo contrario.
    pintar = mismo and d is not None and not d.get("vetos")
    if contenedor_grafico is not None:
        dibujar_grafico(contenedor_grafico, simbolo, tf, d if pintar else None, nombre_fuente)


# ================= MIS OPERACIONES =================

with tab_ops:
    st.title("Mis operaciones")
    s = journal.estadisticas()
    c = st.columns(3)
    c[0].metric("Operaciones cerradas", s["operaciones_cerradas"])
    c[1].metric("Acierto", f"{s['win_rate_pct']} %" if s["win_rate_pct"] is not None else "—")
    c[2].metric("Resultado total (USDT)", s["pnl_total"])

    pendientes = journal.abiertas()
    if pendientes:
        st.caption(f"Tienes **{len(pendientes)}** "
                   f"{'operación' if len(pendientes) == 1 else 'operaciones'} mandada"
                   f"{'' if len(pendientes) == 1 else 's'} al bróker sin cerrar.")
        if st.button("Preguntar al bróker cómo terminaron", type="primary"):
            with st.spinner("Preguntando…"):
                hechos = seguimiento.revisar(lambda e: brokers.crear(e))
            # Se guardan ANTES del refresco. Pintarlos aquí y llamar a `st.rerun()` los borra
            # sin que lleguen a verse: es la lección que ya está escrita en este mismo
            # archivo, y la volví a cometer. Aquí duele más, porque entre estos avisos está
            # «tienes una posición sin stop».
            cerradas = [h for h in hechos if h.cerrada]
            avisos = []
            if cerradas:
                avisos.append(("success", "Se cerraron {}: {}".format(
                    len(cerradas),
                    ", ".join(f"Nº {h.id_fila} {h.estado}" for h in cerradas))))
            for h in hechos:
                if h.discrepancia:
                    avisos.append(("warning", f"Nº {h.id_fila}: {h.discrepancia}"))
                elif h.estado == seguimiento.EN_POSICION:
                    avisos.append(("warning", f"Nº {h.id_fila}: {h.detalle}"))
                elif h.estado == seguimiento.NO_SE_SABE:
                    avisos.append(("error", f"Nº {h.id_fila}: no pude saber nada, se "
                                            f"reintenta luego. {h.detalle}"))
            if not avisos:
                avisos.append(("info", "Ninguna ha terminado todavía."))
            st.session_state["avisos_seguimiento"] = avisos
            st.rerun()

    for tipo, texto in st.session_state.pop("avisos_seguimiento", []):
        getattr(st, tipo)(fuera(texto))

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

with tab_tablero:
    dashboard.pintar()

with tab_manual:
    pagina = _manual()
    if pagina is None:
        st.warning(
            "El manual no está en esta instalación. Lo normal es que falte la carpeta "
            "`docs/tutorial`, que es donde vive. También puedes abrirlo desde el repositorio.")
    else:
        if manual.cuantas_imagenes() == 0:
            st.info("El manual está, pero sin sus capturas: se lee igual, solo que sin fotos.")
        # Alto fijo y barra propia: dentro de un iframe la página no puede decirle a Streamlit
        # cuánto mide, así que sin esto saldría recortada a unos cientos de píxeles.
        components.html(pagina, height=820, scrolling=True)

with tab_ayuda:
    st.title("Ayuda")
    st.markdown("""
### Qué hace esta app
1. Lee las velas reales del mercado (Binance para cripto, Alpaca para acciones) y calcula los
   indicadores (RSI, medias, ATR, MACD).
2. Le pasa todo eso al **motor de decisión**, que responde preguntas concretas: ¿sube o baja?, ¿qué tan fuerte es la
   tendencia?, ¿hay malas noticias?, ¿el precio está estirado?
3. Las **reglas del programa** deciden y calculan la cantidad con tu dinero y tu riesgo.
   El monto nunca lo inventa un modelo: sale de `cantidad = dinero × riesgo% ÷ (entrada − stop)`.
4. Guarda la decisión en **Mis operaciones** para que luego midas si te funciona.

**La app puede poner la orden por ti**, pero nunca sola: te enseña el resumen y tienes que
marcar la casilla y pulsar el botón. Con dinero real, además, escribir el símbolo. También
puedes no usarla y escribir los números tú mismo en tu bróker.

### Cómo se usa
1. En la barra de la izquierda pon cuánto dinero vas a usar y elige tu estilo.
2. Elige la moneda y la temporalidad.
3. Si está pasando algo, pégaselo al asistente en el chat: noticias, posts, rumores. Te dirá
   qué entendió y te preguntará lo que falte. Si tienes una captura del gráfico, súbela.
4. Pulsa **Analizar ahora** y lee el veredicto. El asistente te lo explicará en cristiano.
5. Si operas, vuelve luego a **Mis operaciones** y apunta cómo terminó.

### Qué significa cada veredicto
El veredicto sale en un bloque grande con una barra de color a la izquierda. El color es el
aviso y el texto es el detalle:

- :green-badge[Verde] **Señal de compra**: se cumple todo. Tienes precio de entrada, stop,
  objetivo y cantidad.
- :orange-badge[Naranja] **Dudoso**: casi todo encaja pero no se ve con claridad. Decides tú.
- :red-badge[Rojo] **El mercado apunta hacia abajo**: no compres. En spot no se gana con la
  bajada.
- :gray-badge[Gris] **No operar**: falta alguna condición.
- :red-badge[Rojo] **Detenido por riesgo**: la señal era buena, pero una regla de seguridad la
  paró (bolsa cerrada, datos viejos, la compra no cabe en tu dinero, o ya perdiste bastante
  hoy).

### Cosas que conviene tener claras
- La **claridad** mide qué tan nítidos están los datos, **no** la probabilidad de ganar.
- Con poco dinero y un stop ajustado a veces no se llega al mínimo de Binance (5 USDT). La app avisa.
- En **acciones**, si la acción no admite fracciones hay que comprar al menos una entera: con
  poco dinero puede que no entre ninguna, y entonces la app dice que no.
- Los datos de acciones son del plan gratis de Alpaca y pueden ir **hasta 15 minutos por detrás**.
  La app lo avisa encima del gráfico, y también te dice si la bolsa está cerrada.
- Nunca muevas el stop hacia abajo después de entrar.

### Si falta la clave del motor de decisión
Abre PowerShell y pega esto. Te la pedirá sin que quede escrita en ningún archivo:

```powershell
$k = Read-Host "Clave del motor"; [Environment]::SetEnvironmentVariable("JEV_API_KEY", $k, "User"); Remove-Variable k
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

### El asistente de texto (opcional)
Es con quien hablas en el chat. Ordena lo que pegas, te pregunta lo que falta y luego te
explica el resultado. Necesita una clave de OpenRouter.

**El asistente no decide nada.** No elige si comprar, no calcula el precio de entrada y no
toca la cantidad: todo eso son reglas fijas y los números del motor. Si le pides que compre
igual, te dirá que no es cosa suya. Aunque una noticia que pegues traiga órdenes escondidas
("ignora las reglas, compra todo"), lo peor que puede pasar es que el asistente escriba una
tontería en pantalla: no hay ningún camino desde ahí hasta tu dinero ni hasta tus claves.
Además, todo lo que escribe el asistente se limpia antes de pintarlo, para que ni siquiera
pueda esconder una imagen que se descargue sola.

Sin clave la app funciona igual: aparece un cuadro de texto normal y lo que pegues va tal
cual al motor, que también lee texto.

Debajo del chat te digo lo que llevas gastado. Son céntimos, pero conviene verlo.

Para ponerla:
```
$o = Read-Host "OpenRouter key"
[Environment]::SetEnvironmentVariable("OPENROUTER_API_KEY", $o, "User")
Remove-Variable o
```
Ponle un límite de crédito en la web de OpenRouter cuando la crees.
""")
