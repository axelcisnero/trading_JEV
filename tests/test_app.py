"""La pantalla, de punta a punta, con respuestas simuladas (streamlit.testing.v1.AppTest).

No toca internet, ni Jev, ni la bitácora real: todo está reemplazado. Sirve para saber si
un cambio rompió la pantalla sin tener que abrirla a mano ni esperar una señal de compra.
"""
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from conftest import SecretosFalsos, UsuarioFalso, secretos_con_login, velas_sinteticas

APP = str(Path(__file__).resolve().parent.parent / "app.py")

ANSWERS = {
    "direccion": {"choice": "long", "confidence": 0.82,
                  "probabilities": {"long": 0.75, "short": 0.15, "no_operar": 0.10}},
    "fuerza_tendencia": {"score": 3.2},
    "noticia_negativa": {"noul": 0.10},
    "sentimiento_favorable": {"noul": 0.70},
    "sobreextendido": {"noul": 0.30},
}

DEBUG = {"desde_cache": False, "modelo_respuesta": "jev-1.14.0", "usage": {}, "request": {}}

REGLAS = {"symbols": [{"baseAsset": "BTC", "quoteAsset": "USDT", "filters": [
    {"filterType": "LOT_SIZE", "stepSize": "0.00001000", "minQty": "0.00001000"},
    {"filterType": "PRICE_FILTER", "tickSize": "0.01000000"},
    {"filterType": "NOTIONAL", "minNotional": "5.00000000"},
]}]}


def _klines_falsas():
    df = velas_sinteticas(n=300, inicio=50_000.0, paso=20.0, recientes=True)
    filas = []
    for ts, v in zip(df.index, df.itertuples()):
        ms = int(ts.value // 10 ** 6)
        filas.append([ms, str(v.open), str(v.high), str(v.low), str(v.close), str(v.volume),
                      ms + 1, "0", 1, "0", "0", "0"])
    return filas


#: Lo que devuelve Alpaca, recortado a lo que usa la app.
RELOJ_FALSO = {"is_open": True, "next_close": "2026-12-10T16:00:00-05:00",
               "next_open": "2026-12-11T09:30:00-05:00"}
ACTIVO_FALSO = {"symbol": "AAPL", "tradable": True, "fractionable": True,
                "min_order_size": "0.001", "price_increment": "0.01"}


def _barras_falsas(n: int = 300) -> dict:
    # Termina ahora, como las de Alpaca: el Gestor de riesgo veta los datos viejos.
    inicio = pd.Timestamp.utcnow().floor("h") - pd.Timedelta(hours=4 * (n - 1))
    return {"bars": [{"t": (inicio + pd.Timedelta(hours=4 * i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "o": 100 + i * 0.1, "h": 101 + i * 0.1, "l": 99 + i * 0.1,
                      "c": 100.5 + i * 0.1, "v": 1000 + i}
                     for i in range(n)]}


def _alpaca_falsa(base_url, path, params=None):
    if path.endswith("/clock"):
        return RELOJ_FALSO
    if "/assets/" in path:
        return ACTIVO_FALSO
    if path.endswith("/bars"):
        return _barras_falsas()
    raise AssertionError(f"ruta de Alpaca no simulada: {path}")


def simular_mercados(monkeypatch):
    """Binance y Alpaca simulados.

    Va en una función y no dentro de la fixture `app` porque hay tests que montan su propio
    `AppTest`: sin esto, esos salen a internet. Desde que el gráfico se dibuja en cada rerun,
    cualquier pantalla pide velas, no solo la que pulsa Analizar.
    """
    monkeypatch.setattr("markets.binance._get",
                        lambda path, params: _klines_falsas() if path.endswith("klines") else REGLAS)
    monkeypatch.setattr("markets.alpaca._get", _alpaca_falsa)


@pytest.fixture
def app(monkeypatch, tmp_path):
    """La app con el mercado, Jev y la bitácora simulados. Devuelve (AppTest, llamadas a Jev)."""
    import streamlit as st

    monkeypatch.setattr("config.JOURNAL_DB", str(tmp_path / "bitacora.db"))
    monkeypatch.setattr("config.jev_key_available", lambda: True)
    simular_mercados(monkeypatch)

    llamadas = []

    def falso_ask(state, *a, **k):
        llamadas.append(state)
        return ANSWERS, DEBUG

    monkeypatch.setattr("jev.ask", falso_ask)

    # El PC de Axel no tiene secrets.toml. Se simula a propósito en vez de confiar en que la
    # máquina donde corren los tests tampoco lo tenga: si alguien crea uno, estos tests
    # cambiarían de significado sin avisar.
    monkeypatch.setattr(st, "secrets", SecretosFalsos(falla=True))
    monkeypatch.setattr("auth.login_obligatorio", lambda: False)

    st.cache_data.clear()
    at = AppTest.from_file(APP, default_timeout=60)
    # Con el modo ya elegido: estas pruebas son de la app, no de la bienvenida, y sin esto
    # la bienvenida las pararía a todas antes de dibujar nada. El portón tiene las suyas en
    # `tests/test_bienvenida.py`.
    at.session_state["modo"] = "tecnico"
    return at.run(), llamadas



def _con_modo(at, modo: str = "tecnico"):
    """La app con el modo ya elegido.

    Sin esto la bienvenida para la app antes de dibujar nada, y estas pruebas no son de la
    bienvenida: esa tiene las suyas en `tests/test_bienvenida.py`.
    """
    at.session_state["modo"] = modo
    return at


def texto(at) -> str:
    """Todo lo escrito en la pantalla, para buscar frases."""
    partes = [e.value for e in at.markdown] + [e.value for e in at.caption]
    partes += [e.value for e in at.title] + [e.value for e in at.error] + [e.value for e in at.info]
    # Las barras de progreso también son texto en pantalla, y llevan los números de Jev.
    # Se quedaban fuera, así que nada comprobaba lo que de verdad se lee en ellas.
    partes += [e.text for e in at.progress]
    # Y los avisos: son texto en pantalla, y es donde se dice qué fuente falló.
    partes += [e.value for e in at.warning]
    return "\n".join(str(p) for p in partes)


# ---------------- Arranque ----------------

def _analizar_ahora(at):
    """El botón de analizar, buscado por su nombre y no por su índice.

    Antes doce pruebas lo pulsaban por posición, y funcionaba de casualidad: «Qué mirar» es la
    PRIMERA pestaña, pero su único botón vivía detrás del gate del asistente, que en las
    pruebas está apagado, así que no se pintaba. En cuanto esa pestaña tuvo un botón que no
    depende del asistente, el primero dejó de ser este y las doce se cayeron a la vez.
    """
    return next(b for b in at.button if (b.label or "").startswith("Analizar ahora"))


def test_la_app_arranca_sin_errores(app):
    at, _ = app
    assert not at.exception
    assert any("Kanalo" in str(t.value) for t in at.title)
    assert not at.error, [e.value for e in at.error]


def test_la_barra_lateral_pide_solo_dinero_y_estilo(app):
    at, _ = app
    assert at.sidebar.number_input[0].label.startswith("¿Cuánto puedes poner")
    assert at.sidebar.radio[0].options == ["Prudente", "Normal", "Atrevido"]
    assert at.sidebar.radio[0].value == "Normal"


def test_se_ofrecen_las_seis_temporalidades_del_prd(app):
    """RF3: las seis, en orden de más rápida a más lenta.

    Se comprueba CADA selector de temporalidad por separado, no la suma de todos. Desde que
    el barrido de mercado tiene el suyo hay más de uno, y lo que hay que garantizar es que
    cada uno ofrezca las seis en orden, no que entre todos sumen seis.
    """
    at, _ = app
    selectores = [s for s in at.selectbox if any("Velas de" in o for o in s.options)]
    assert selectores, "ningún selector ofrece temporalidades"
    for sel in selectores:
        assert sel.options == ["Velas de 15 minutos: muy rápido",
                               "Velas de 1 hora: recomendado",
                               "Velas de 4 horas: tranquilo",
                               "Velas de 1 día: muy tranquilo",
                               "Velas de 1 semana: a largo plazo",
                               "Velas de 1 mes: panorama general"]


def test_arranca_en_intradia_con_velas_de_una_hora(app):
    """Decisión de Axel, 11-12-2026, con un motivo que conviene no olvidar.

    Antes arrancaba en 4h + swing. Con ese par, una decisión tarda CINCO DÍAS en resolverse,
    así que la pestaña «¿Funciona?» no podía decir nada antes de la presentación del 16-12.
    Con 1h + intradía el horizonte son 12 velas, o sea medio día, y da tiempo a juntar unas
    diez decisiones ya juzgadas.

    Si alguien devuelve el valor por defecto a swing, la demo se queda sin números que enseñar.
    """
    at, _ = app
    tf = [s for s in at.selectbox if s.label == "Temporalidad"][0]
    assert tf.value == "Velas de 1 hora: recomendado"

    h = [s for s in at.selectbox if s.label.startswith("¿Cuánto aguantarías")][0]
    assert h.value == "Unas horas (intradía)"

    import evaluator
    assert evaluator.cuantas_velas("horas (intradía)", "1h") == 12, \
        "el horizonte tiene que caber en medio día para que dé tiempo a medirlo"


def test_el_simbolo_se_puede_escribir_sin_estar_en_la_lista(app):
    """Antes hacía falta elegir "Otra" y aparecía un segundo control; ahora es uno solo."""
    at, _ = app
    moneda = [s for s in at.selectbox if s.label == "Qué activo"][0]
    assert moneda.accept_new_options is True
    assert "Otra (la escribo yo)" not in moneda.options
    assert moneda.options[0] == "Bitcoin (BTC)"


def test_se_puede_elegir_entre_cripto_y_acciones(app):
    """RF3: las acciones se eligen en la misma pantalla, no en otra."""
    at, _ = app
    mercado = at.segmented_control[0]
    assert mercado.options == ["Cripto", "Acciones de EE. UU."]
    assert mercado.value == "Cripto"


def test_al_pasar_a_acciones_cambian_las_sugerencias(app):
    at, _ = app
    at.segmented_control[0].set_value("Acciones de EE. UU.").run()
    activo = [s for s in at.selectbox if s.label == "Qué activo"][0]
    assert activo.options[0] == "Apple (AAPL)"
    assert "Bitcoin (BTC)" not in activo.options


def test_el_boton_de_analizar_es_uno_solo(app):
    at, _ = app
    botones = [b.label for b in at.button]
    assert any("Analizar" in b for b in botones)
    assert not any("velas" in b.lower() for b in botones), "nada de cargar velas como paso aparte"


# ---------------- Flujo completo hasta COMPRAR ----------------

def test_analizar_muestra_la_senal_de_compra_con_sus_numeros(app):
    at, llamadas = app
    _analizar_ahora(at).click().run()

    assert not at.exception
    assert len(llamadas) == 1
    state = llamadas[0]
    assert state["activo"] == "BTCUSDT"
    assert state["timeframe"] == "1h"
    assert "indicadores" in state

    pantalla = texto(at)
    assert "Señal de compra" in pantalla
    assert "Poner la orden en" in pantalla, "el panel de la orden"
    assert "Trade → Spot" in pantalla, "y los pasos para ponerla a mano"

    etiquetas = {m.label for m in at.metric}
    assert {"Compra a", "Stop loss", "Objetivo", "Cantidad"} <= etiquetas


def test_cambiar_el_dinero_recalcula_sin_volver_a_llamar_a_jev(app):
    at, llamadas = app
    _analizar_ahora(at).click().run()
    cantidad_1 = next(m.value for m in at.metric if m.label == "Cantidad")

    at.sidebar.number_input[0].set_value(1000.0).run()

    assert not at.exception
    assert len(llamadas) == 1, "cambiar el dinero no debe volver a llamar a Jev"
    cantidad_2 = next(m.value for m in at.metric if m.label == "Cantidad")
    assert float(cantidad_2) > float(cantidad_1)


def test_la_decision_queda_en_la_bitacora(app):
    at, _ = app
    _analizar_ahora(at).click().run()

    import journal
    filas = journal.listar()
    assert len(filas) == 1
    assert filas.iloc[0]["simbolo"] == "BTCUSDT"
    assert filas.iloc[0]["accion"] == "COMPRAR"
    assert filas.iloc[0]["entrada"] > 0


# ---------------- Sin clave de Jev ----------------

def test_sin_clave_de_jev_avisa_y_no_deja_analizar(monkeypatch, tmp_path):
    import streamlit as st
    monkeypatch.setattr("config.JOURNAL_DB", str(tmp_path / "bitacora.db"))
    monkeypatch.setattr("config.jev_key_available", lambda: False)
    simular_mercados(monkeypatch)
    st.cache_data.clear()

    at = _con_modo(AppTest.from_file(APP, default_timeout=60)).run()
    assert not at.exception
    assert any("clave del motor de decisión" in str(e.value) for e in at.error)
    assert _analizar_ahora(at).disabled


# ================= Login (RF1) =================

@pytest.fixture
def app_con_login(monkeypatch, tmp_path):
    """La app con login configurado y todo lo caro vigilado: devuelve (lanzar, llamadas)."""
    import streamlit as st

    monkeypatch.setattr("config.JOURNAL_DB", str(tmp_path / "bitacora.db"))
    monkeypatch.setattr("config.jev_key_available", lambda: True)
    monkeypatch.setattr(st, "secrets", secretos_con_login())
    monkeypatch.setattr("auth.correos_permitidos", lambda: ["axel@gmail.com"])

    llamadas = []

    def prohibido(nombre):
        def espia(*a, **k):
            llamadas.append(nombre)
            raise AssertionError(f"no debería llamarse a {nombre} en esta pantalla")
        return espia

    monkeypatch.setattr("markets.binance._get", prohibido("mercado"))
    monkeypatch.setattr("jev.ask", prohibido("jev"))

    # La bitácora sí se lee cuando se entra: se anota la llamada y se deja pasar.
    import journal
    listar_real = journal.listar

    def listar_espiada():
        llamadas.append("bitacora")
        return listar_real()

    monkeypatch.setattr("journal.listar", listar_espiada)

    def lanzar(usuario):
        monkeypatch.setattr(st, "user", usuario)
        st.cache_data.clear()
        return _con_modo(AppTest.from_file(APP, default_timeout=60)).run()

    return lanzar, llamadas


def test_sin_sesion_solo_se_ve_la_pantalla_de_login(app_con_login):
    lanzar, llamadas = app_con_login
    at = lanzar(UsuarioFalso(is_logged_in=False))

    assert not at.exception
    pantalla = texto(at)
    assert "Inicia sesión con tu cuenta de Google" in pantalla
    assert "Analizar" not in pantalla, "no debe verse la app detrás del login"
    assert llamadas == [], "sin sesión no se llama a nada"


def test_una_cuenta_ajena_ve_acceso_denegado_y_no_carga_nada(app_con_login):
    """Criterio de aceptación del PRD: ni datos ni llamadas a APIs."""
    lanzar, llamadas = app_con_login
    at = lanzar(UsuarioFalso(is_logged_in=True, email="otro@gmail.com", email_verified=True))

    assert not at.exception
    assert any("Acceso denegado" in str(t.value) for t in at.title)
    assert any("no tiene acceso" in str(e.value) for e in at.error)
    assert llamadas == [], "una cuenta no autorizada no puede disparar ni una petición"
    assert not at.tabs, "no debe cargarse ninguna pestaña de la app"


def test_la_cuenta_autorizada_entra_y_puede_cerrar_sesion(app_con_login):
    lanzar, _ = app_con_login
    at = lanzar(UsuarioFalso(is_logged_in=True, email="Axel@Gmail.com", email_verified=True))

    assert not at.exception
    assert any("Kanalo" in str(t.value) for t in at.title)
    assert any("Analizar" in b.label for b in at.button)
    assert any("Cerrar sesión" in b.label for b in at.sidebar.button)


def test_sin_login_configurado_la_app_corre_igual_que_siempre(app):
    """En el PC de Axel no hay secrets.toml y no debe aparecer nada de sesión."""
    at, _ = app
    pantalla = texto(at)
    assert "Inicia sesión" not in pantalla
    assert "Acceso denegado" not in pantalla
    assert not any("Cerrar sesión" in b.label for b in at.button)


def test_sin_login_configurado_pero_obligatorio_la_app_se_cierra(monkeypatch, tmp_path):
    """En el contenedor (REQUIRE_LOGIN=1) la falta de login es un error, no un permiso."""
    import streamlit as st

    monkeypatch.setattr("config.JOURNAL_DB", str(tmp_path / "bitacora.db"))
    monkeypatch.setattr("config.jev_key_available", lambda: True)
    monkeypatch.setattr(st, "secrets", SecretosFalsos(falla=True))
    monkeypatch.setenv("REQUIRE_LOGIN", "1")

    llamadas = []
    monkeypatch.setattr("markets.binance._get",
                        lambda *a, **k: llamadas.append("mercado"))

    st.cache_data.clear()
    at = _con_modo(AppTest.from_file(APP, default_timeout=60)).run()

    assert not at.exception
    assert any("exige login" in str(e.value) for e in at.error)
    assert not at.tabs, "no debe cargarse la app"
    assert llamadas == []


def test_con_acciones_el_dinero_deja_de_contarse_en_usdt(app):
    """Pedirle "¿cuánto puedes poner? (USDT)" para comprar Apple no tiene sentido."""
    at, _ = app
    assert "(USDT)" in at.sidebar.number_input[0].label

    at.segmented_control[0].set_value("Acciones de EE. UU.").run()
    assert "(USD)" in at.sidebar.number_input[0].label
    assert "USDT" not in at.sidebar.number_input[0].label


def test_la_pantalla_de_acciones_se_dibuja_con_datos_simulados(app):
    """Que el cambio de mercado funcione entero sin tocar internet.

    Quien impide de verdad las llamadas es la fixture `sin_red` de `conftest.py`, que corta
    la suite entera: si esto saliera a la red, reventaría ahí.
    """
    at, _ = app
    at.segmented_control[0].set_value("Acciones de EE. UU.").run()
    assert not at.exception
    textos = [str(c.value) for c in at.caption] + [str(w.value) for w in at.warning]
    assert any("Alpaca" in t for t in textos), textos


# ---------------- El panel «Cómo se decidió» (RF10) ----------------

def test_despues_de_analizar_se_puede_ver_quien_hizo_que(app):
    at, _ = app
    _analizar_ahora(at).click().run()

    titulos = [e.label for e in at.expander]
    assert any("Cómo se decidió" in t for t in [e.value for e in at.markdown])
    for agente in ("Analista de mercado", "Analista de contexto", "Decisor",
                   "Gestor de riesgo", "Ejecutor", "Auditor"):
        assert any(agente in t for t in titulos), f"falta el paso de {agente}"


def test_el_panel_dice_cuanto_tardo_cada_paso(app):
    at, _ = app
    _analizar_ahora(at).click().run()
    assert any(" s" in str(c.value) and "Trabaja con:" in str(c.value) for c in at.caption)


def test_sin_analizar_todavia_no_hay_panel(app):
    at, _ = app
    assert not any("Cómo se decidió" in str(m.value) for m in at.markdown)


def test_la_traza_guardada_es_dato_plano_y_sin_la_captura(app):
    """Lo que el panel dibuja es lo que Axel podría compartir en una captura de pantalla.

    Tiene que ser JSON de verdad (nada de objetos sueltos) y no puede traer los bytes de la
    imagen que subió. La limpieza está probada en test_orchestrator; aquí se comprueba que lo
    que llega a la pantalla pasó por ella.
    """
    import json

    at, _ = app
    _analizar_ahora(at).click().run()

    traza = at.session_state["res"]["traza"]
    assert len(traza) == 6
    volcado = json.dumps(traza, ensure_ascii=False)   # revienta si no es dato plano
    assert "base64" not in volcado
    assert "bytes" not in volcado.lower() or "no se guardan" in volcado


# ---------------- El veto, en pantalla ----------------

def test_con_la_bolsa_cerrada_la_compra_se_detiene(app, monkeypatch):
    """Criterio del PRD, visto desde la pantalla: Jev dice long y aun así no se compra."""
    at, llamadas = app
    monkeypatch.setitem(RELOJ_FALSO, "is_open", False)

    at.segmented_control[0].set_value("Acciones de EE. UU.").run()
    _analizar_ahora(at).click().run()

    assert not at.exception
    assert llamadas, "a Jev se le pregunta igual: el veto es posterior"
    assert llamadas[-1]["bolsa_abierta"] is False

    pantalla = texto(at)
    assert "Detenido por riesgo" in pantalla
    assert "La bolsa está cerrada" in pantalla
    assert "No pongas la orden" in pantalla


def test_con_la_bolsa_abierta_la_compra_sigue_en_pie(app):
    at, _ = app
    at.segmented_control[0].set_value("Acciones de EE. UU.").run()
    _analizar_ahora(at).click().run()

    assert not at.exception
    assert "Señal de compra" in texto(at)


def test_la_traza_se_pone_al_dia_al_cambiar_el_dinero(app):
    """El panel y las métricas tienen que decir lo mismo.

    Los pasos 1 a 3 son de cuando se pulsó Analizar y no cambian, pero el del Gestor de riesgo
    se recalcula en cada rerun. Si el panel siguiera enseñando la cantidad vieja, estaría
    contradiciendo a las métricas que tiene justo encima, que es lo contrario de lo que el
    panel existe para hacer.
    """
    at, llamadas = app
    _analizar_ahora(at).click().run()
    antes = at.session_state["res"]["traza"]

    at.sidebar.number_input[0].set_value(9000.0).run()

    assert len(llamadas) == 1, "cambiar el dinero no vuelve a preguntarle a Jev"
    cantidad = next(m.value for m in at.metric if m.label == "Cantidad")
    paso = next(p for p in at.session_state["res"]["traza"] if p["agente"] == "Gestor de riesgo")
    assert paso is not None

    # La traza guardada sigue siendo la del análisis; la que se dibuja va al día.
    import app as modulo
    d_ahora = {"accion": "COMPRAR", "cantidad": float(cantidad), "entrada": 1.0, "stop": 0.5,
               "take_profit": 2.0}
    al_dia = modulo.traza_al_dia(antes, d_ahora)
    gestor = next(p for p in al_dia if p["agente"] == "Gestor de riesgo")
    assert gestor["devolvio"]["cantidad"] == float(cantidad)


def test_con_veto_la_traza_dice_veto_y_el_ejecutor_tambien(app, monkeypatch):
    at, _ = app
    monkeypatch.setitem(RELOJ_FALSO, "is_open", False)
    at.segmented_control[0].set_value("Acciones de EE. UU.").run()
    _analizar_ahora(at).click().run()

    import app as modulo
    traza = modulo.traza_al_dia(at.session_state["res"]["traza"],
                                {"accion": "DETENIDO POR RIESGO",
                                 "vetos": [{"regla": "La bolsa está cerrada", "motivo": "x"}]})
    gestor = next(p for p in traza if p["agente"] == "Gestor de riesgo")
    ejecutor = next(p for p in traza if p["agente"] == "Ejecutor")
    assert gestor["estado"] == "veto"
    assert "Gestor de riesgo" in ejecutor["nota"]


def test_con_un_veto_la_pantalla_no_invita_a_operar(app, monkeypatch):
    """Una pantalla que dice «no pongas la orden» no debe enseñar los botones de hacerlo."""
    at, _ = app
    monkeypatch.setitem(RELOJ_FALSO, "is_open", False)
    at.segmented_control[0].set_value("Acciones de EE. UU.").run()
    _analizar_ahora(at).click().run()

    pantalla = texto(at)
    assert "Detenido por riesgo" in pantalla
    assert "Cómo poner la orden" not in pantalla, "los pasos para operar no salen con un veto"
    assert "Compra a" not in {m.label for m in at.metric}


def test_sin_decision_el_grafico_no_pinta_niveles():
    """Lo que recibe el gráfico cuando hay veto: `None`, o sea ninguna línea de operación."""
    import chart

    etiquetas = {"Entrada", "Stop", "Objetivo"}
    con = chart.figura(velas_sinteticas(300, recientes=True),
                       decision={"accion": "COMPRAR", "entrada": 120.0, "stop": 118.0,
                                 "take_profit": 126.0})
    sin = chart.figura(velas_sinteticas(300, recientes=True), decision=None)

    # Las etiquetas llevan el precio pegado ("Entrada 120.00"), así que se busca el prefijo.
    def niveles(fig):
        return {e for e in etiquetas
                for a in fig.layout.annotations if str(a.text).startswith(e)}

    assert niveles(con) == etiquetas
    assert niveles(sin) == set()


# ---------------- El chat con el asistente (RF5) ----------------

def analizar(at):
    """Pulsa Analizar por su etiqueta.

    Con el asistente encendido aparece antes el botón de limpiar el chat, así que `button[0]`
    deja de ser el de analizar.
    """
    return next(b for b in at.button if "Analizar" in b.label).click().run()


CONTEXTO_FALSO = {"resumen_noticias": "La Fed no movió los tipos.",
                  "eventos_clave": ["decisión de tipos"], "riesgos": ["que esperaran recorte"],
                  "resumen_redes": "tranquilo", "sentimiento": 0,
                  "preguntas_para_el_usuario": ["¿Ya tienes posición?"],
                  "mensaje": "Entendí que la Fed no movió los tipos."}


@pytest.fixture
def app_con_asistente(app, monkeypatch):
    """La misma app, pero con el asistente de texto encendido y simulado."""
    import chat as asistente
    import llm

    monkeypatch.setattr(llm, "available", lambda: True)

    def responder_falso(conv, simbolo, tf, ind, **kw):
        conv.contexto = {k: v for k, v in CONTEXTO_FALSO.items() if k != "mensaje"}
        conv.uso = conv.uso + llm.Uso(modelo="falso", tokens_entrada=100, tokens_salida=50,
                                      dolares=0.0004)
        conv.decir("asistente", asistente._en_palabras(CONTEXTO_FALSO))
        return conv

    monkeypatch.setattr(asistente, "responder", responder_falso)
    monkeypatch.setattr(asistente, "explicar",
                        lambda *a, **k: ("Te lo explico: no hay señal clara.", llm.Uso()))
    at, llamadas = app
    return at.run(), llamadas


def test_con_asistente_hay_chat_en_vez_de_cuadros_de_texto(app_con_asistente):
    at, _ = app_con_asistente
    assert at.chat_input, "falta el chat"
    assert not [t for t in at.text_area if "Noticias" in t.label]


def test_sin_asistente_queda_el_cuadro_de_texto(app):
    """Sin clave, la app sigue sirviendo: se pega el texto y va tal cual a Jev."""
    at, _ = app
    assert not at.chat_input
    assert [t for t in at.text_area if "Noticias" in t.label]
    assert any("asistente de texto está apagado" in str(i.value) for i in at.info)


def test_lo_que_pega_axel_se_responde_y_se_ve(app_con_asistente):
    at, _ = app_con_asistente
    at.chat_input[0].set_value("La Fed dejó los tipos igual.").run()

    pantalla = texto(at)
    assert "Entendí que la Fed no movió los tipos." in pantalla
    assert "¿Ya tienes posición?" in pantalla


def test_se_ve_lo_que_lleva_costado(app_con_asistente):
    """Criterio del RF5: se muestra el costo aproximado por conversación."""
    at, _ = app_con_asistente
    at.chat_input[0].set_value("algo").run()
    assert any("Esta conversación lleva" in str(c.value) for c in at.caption)


def test_el_chat_no_vuelve_a_pagar_por_el_mismo_texto(app_con_asistente):
    """Lo que ya resumió el chat no se vuelve a resumir al analizar."""
    at, _ = app_con_asistente
    at.chat_input[0].set_value("La Fed dejó los tipos igual.").run()
    analizar(at)

    paso = next(p for p in at.session_state["res"]["traza"]
                if p["agente"] == "Analista de contexto")
    assert "no se volvió a preguntar" in paso["nota"]
    assert paso["devolvio"]["resumen_noticias"] == "La Fed no movió los tipos."


def test_lo_que_entendio_el_chat_llega_a_jev(app_con_asistente):
    at, llamadas = app_con_asistente
    at.chat_input[0].set_value("La Fed dejó los tipos igual.").run()
    analizar(at)

    state = llamadas[-1]
    assert state["contexto"]["resumen_noticias"] == "La Fed no movió los tipos."
    assert "preguntas_para_el_usuario" not in state["contexto"], "las preguntas no son contexto"
    for suelto in ("cantidad", "entrada", "stop", "mensaje"):
        assert suelto not in state


def test_despues_de_decidir_el_asistente_lo_explica(app_con_asistente):
    at, _ = app_con_asistente
    at.chat_input[0].set_value("algo").run()
    analizar(at)
    assert "Te lo explico: no hay señal clara." in texto(at)


def test_la_explicacion_dice_de_donde_salen_los_numeros(app_con_asistente):
    at, _ = app_con_asistente
    at.chat_input[0].set_value("algo").run()
    analizar(at)
    assert any("no de él" in str(c.value) for c in at.caption)


def test_se_puede_empezar_la_conversacion_de_nuevo(app_con_asistente):
    at, _ = app_con_asistente
    at.chat_input[0].set_value("algo").run()
    assert at.session_state["conv"].mensajes

    boton = next(b for b in at.button if "Empezar de nuevo" in b.label)
    boton.click().run()
    assert not at.session_state["conv"].mensajes


def test_si_no_se_sabe_el_precio_no_se_dice_que_fue_barato(app_con_asistente, monkeypatch):
    """Cero dólares puede ser "no pude leer el precio". Decir "menos de un céntimo" ahí miente."""
    import chat as asistente
    import llm

    def responder_sin_precio(conv, *a, **k):
        conv.uso = conv.uso + llm.Uso(modelo="falso", tokens_entrada=800, tokens_salida=200,
                                      precio_conocido=False)
        conv.decir("asistente", "vale")
        conv.contexto = {k2: v for k2, v in CONTEXTO_FALSO.items() if k2 != "mensaje"}
        return conv

    monkeypatch.setattr(asistente, "responder", responder_sin_precio)
    at, _ = app_con_asistente
    at.chat_input[0].set_value("algo").run()

    captions = " ".join(str(c.value) for c in at.caption)
    assert "no pude consultar el precio" in captions
    assert "menos de un céntimo" not in captions
    assert "gratis" not in captions, "no saberlo no es que sea gratis"


# ================= Órdenes (E5) =================
#
# Lo que se prueba aquí no es que la orden salga: es que NO salga cuando no debe.

import brokers  # noqa: E402
from brokers.base import Resultado  # noqa: E402


@pytest.fixture
def app_con_broker(app, monkeypatch):
    """La app con un bróker simulado que apunta todo lo que se le manda."""
    import config

    monkeypatch.setattr(config, "secret_available", lambda n: True)
    monkeypatch.setattr(config, "get_secret", lambda n, **kw: f"falsa-{n}")
    # El tope de verdad (50) bloquea el escenario de estos tests, que son 99.64 USDT.
    # Eso lo prueba `test_una_orden_por_encima_del_tope_no_ofrece_el_boton`; aquí estorba.
    monkeypatch.setattr(config, "_tope_por_orden", lambda: 500.0)
    enviadas = []

    class BrokerFalso(brokers.Broker):
        """Hereda del Broker de verdad: así `revisar` y el tope son los reales, no una copia.

        Lo único simulado es lo que habla con la API.
        """

        def _enviar_entrada(self, orden):
            enviadas.append(orden)
            return Resultado(ok=True, id_broker="12345", estado="NEW",
                             mensaje="Orden de compra puesta. Id 12345.",
                             crudo={"orderId": 12345})

        def _enviar_salidas(self, orden):
            return Resultado(ok=True, mensaje="salidas puestas")

        def _cancelar_abiertas(self, simbolo):
            # Se implementa el metodo de dentro, no `cancel_open`: asi el doble pasa por la
            # misma puerta que los brokers de verdad en vez de saltarsela.
            return Resultado(ok=True, mensaje=f"Canceladas 0 órdenes de {simbolo}.")

        def get_order(self, simbolo, id_broker):
            return Resultado(ok=True, id_broker=id_broker, estado="NEW")

    monkeypatch.setattr(brokers, "crear",
                        lambda clave, **kw: BrokerFalso(brokers.ENTORNOS[clave], **kw))
    at, llamadas = app
    return at, enviadas


def test_sin_confirmar_no_se_manda_nada(app_con_broker):
    at, enviadas = app_con_broker
    at = analizar(at.run())

    botones = [b for b in at.button if "Enviar orden" in b.label]
    assert botones, "el botón está, pero…"
    assert botones[0].disabled, "…no se puede pulsar sin marcar la casilla"
    assert enviadas == []


def test_confirmando_se_manda_una_sola_orden(app_con_broker):
    at, enviadas = app_con_broker
    at = analizar(at.run())

    casilla = next(c for c in at.checkbox if "Confirmo esta orden" in c.label)
    at = casilla.check().run()
    at = next(b for b in at.button if "Enviar orden" in b.label).click().run()

    assert len(enviadas) == 1
    o = enviadas[0]
    assert o.simbolo == "BTCUSDT" and o.lado == "COMPRAR"
    assert o.cliente_id, "lleva el id que impide duplicarla"
    assert "Orden de compra puesta" in " ".join(str(e.value) for e in at.success)


def test_despues_de_mandarla_no_se_puede_volver_a_mandar(app_con_broker):
    """La protección de verdad: recargar la página no ofrece mandarla otra vez."""
    at, enviadas = app_con_broker
    at = analizar(at.run())
    at = next(c for c in at.checkbox if "Confirmo esta orden" in c.label).check().run()
    at = next(b for b in at.button if "Enviar orden" in b.label).click().run()
    assert len(enviadas) == 1

    at = at.run()      # como si Axel recargara

    assert not [b for b in at.button if "Enviar orden" in b.label], "ya no hay botón"
    pantalla = " ".join(str(e.value) for e in at.success)
    assert "Ya mandaste esta operación" in pantalla
    assert "12345" in pantalla
    assert len(enviadas) == 1, "y no salió una segunda"


def test_el_entorno_real_no_aparece_si_esta_apagado(app_con_broker, monkeypatch):
    import config

    monkeypatch.setattr(config, "trading_real_habilitado", lambda: False)
    at, _ = app_con_broker
    at = at.run()

    opciones = next(r for r in at.radio if r.key == "entorno").options
    assert not any("REAL" in o for o in opciones)


def test_con_el_real_encendido_si_aparece_y_avisa(app_con_broker, monkeypatch):
    import config

    monkeypatch.setattr(config, "trading_real_habilitado", lambda: True)
    at, _ = app_con_broker
    at = at.run()

    radio = next(r for r in at.radio if r.key == "entorno")
    assert any("REAL" in o for o in radio.options)

    at = radio.set_value("binance_real").run()
    assert any("DINERO DE VERDAD" in str(e.value) for e in at.error)


def test_en_real_hace_falta_escribir_el_simbolo(app_con_broker, monkeypatch):
    import config

    monkeypatch.setattr(config, "trading_real_habilitado", lambda: True)
    at, enviadas = app_con_broker
    at = at.run()
    at = next(r for r in at.radio if r.key == "entorno").set_value("binance_real").run()
    at = analizar(at)

    at = next(c for c in at.checkbox if "Confirmo esta orden" in c.label).check().run()
    boton = next(b for b in at.button if "Enviar orden" in b.label)
    assert boton.disabled, "marcar la casilla no basta con dinero de verdad"

    escribir = next(t for t in at.text_input if "para confirmar" in t.label)
    at = escribir.set_value("BTCUSDT").run()
    assert not next(b for b in at.button if "Enviar orden" in b.label).disabled
    assert enviadas == [], "todavía no se pulsó"


def test_una_orden_por_encima_del_tope_no_ofrece_el_boton(app_con_broker, monkeypatch):
    import config

    monkeypatch.setattr(config, "_tope_por_orden", lambda: 1.0)
    at, enviadas = app_con_broker
    at = analizar(at.run())

    assert not [b for b in at.button if "Enviar orden" in b.label]
    assert any("tope" in str(e.value) for e in at.error)
    assert enviadas == []



def test_sin_numero_de_bitacora_no_se_ofrece_mandar(app_con_broker, monkeypatch):
    """Sin fila en la bitácora no hay dónde anotar la orden, y sin eso se podría duplicar."""
    import journal

    monkeypatch.setattr(journal, "guardar", lambda *a, **k: None)
    at, enviadas = app_con_broker
    at = analizar(at.run())

    assert not [b for b in at.button if "Enviar orden" in b.label]
    assert any("bitácora" in str(w.value) for w in at.warning)
    assert enviadas == []


def test_cambiar_el_dinero_despues_de_confirmar_desmarca_la_casilla(app_con_broker):
    """La confirmación va atada a estos números: si cambian, Axel no los ha leído."""
    at, enviadas = app_con_broker
    at = analizar(at.run())
    at = next(c for c in at.checkbox if "Confirmo esta orden" in c.label).check().run()
    assert not next(b for b in at.button if "Enviar orden" in b.label).disabled

    at = next(n for n in at.number_input if n.key == "capital").set_value(250.0).run()

    casilla = next(c for c in at.checkbox if "Confirmo esta orden" in c.label)
    assert not casilla.value, "la confirmación anterior ya no vale"
    assert next(b for b in at.button if "Enviar orden" in b.label).disabled
    assert enviadas == []


def test_una_consulta_fallida_no_borra_la_orden_de_la_bitacora(app_con_broker, monkeypatch):
    """Si la borrara, el panel volvería a ofrecer comprar: dos compras."""
    import journal
    from brokers.base import Resultado

    at, enviadas = app_con_broker
    at = analizar(at.run())
    at = next(c for c in at.checkbox if "Confirmo esta orden" in c.label).check().run()
    at = next(b for b in at.button if "Enviar orden" in b.label).click().run()
    assert len(enviadas) == 1

    import brokers
    monkeypatch.setattr(brokers, "crear", lambda clave, **kw: type("B", (), {
        "get_order": lambda self, s, i: Resultado(ok=False, mensaje="no pude preguntar"),
        "cancel_open": lambda self, s: Resultado(ok=True, mensaje=""),
    })())
    at = next(b for b in at.button if "ya se llenó" in b.label).click().run()

    assert journal.orden_de(1)["orden_id"] == "12345", "el id sigue ahí"
    assert not [b for b in at.button if "Enviar orden" in b.label], "y no se ofrece otra"


def test_cancelar_avisa_de_que_quita_la_proteccion(app_con_broker):
    at, _ = app_con_broker
    at = analizar(at.run())

    boton = next(b for b in at.button if "Cancelar órdenes abiertas" in b.label)
    assert boton.disabled, "hace falta marcar que se sabe lo que hace"
    assert any("sin protección" in str(c.value) for c in at.caption)


def test_una_accion_no_se_manda_a_binance(app_con_broker):
    at, enviadas = app_con_broker
    at = at.run()
    at = next(s for s in at.segmented_control if "Cripto" in str(s.options)) \
        .set_value("Acciones de EE. UU.").run()
    at = analizar(at)

    assert not [b for b in at.button if "Enviar orden" in b.label]
    assert any("no opera eso" in str(e.value) for e in at.error)


def test_el_aviso_de_una_captura_ilegible_sobrevive_al_refresco(app_con_asistente):
    """El fallo que encontró la revisión: `st.error` justo antes de `st.rerun()` no se ve.

    Axel subía una captura que no se podía leer y se quedaba sin enterarse: ni la imagen
    entraba ni él sabía por qué. Con 25 capturas de golpe pasa mucho más. El aviso se guarda
    antes del refresco y se pinta después.
    """
    at, _ = app_con_asistente
    at.session_state["capturas_rechazadas"] = ["**rota.png**: no la pude leer"]
    at.run()

    pintados = [e.value for e in at.error]
    assert any("rota.png" in p for p in pintados), "el aviso tiene que verse tras el refresco"
    assert "capturas_rechazadas" not in at.session_state, "y no repetirse en cada refresco"


def test_los_avisos_del_seguimiento_sobreviven_al_refresco(app):
    """El mismo fallo del `st.error` antes de `st.rerun()`, cometido por segunda vez.

    Aquí duele más: entre estos avisos está «compraste y ya no hay salidas», o sea una
    posición abierta sin stop. Perderlo en el refresco es perder justo el que importa.
    """
    at, _ = app
    at.session_state["avisos_seguimiento"] = [
        ("warning", "Nº 3: compraste y ya no hay salidas"),
    ]
    at.run()

    assert any("ya no hay salidas" in w.value for w in at.warning)
    assert "avisos_seguimiento" not in at.session_state, "y no se repiten en cada refresco"


# ---------------- El dinero real no se puede elegir desde la pantalla ----------------

def _opciones_de_entorno(at):
    """Las etiquetas del selector de entorno, tal y como se leen en pantalla.

    AppTest ya aplica el `format_func` del radio, asi que `options` trae las etiquetas y no
    las claves (`binance_testnet`...). El radio esta en la barra lateral y su etiqueta esta
    oculta con `label_visibility="collapsed"`, pero `label` sigue siendo "Entorno".
    """
    for r in at.sidebar.radio:
        if r.label == "Entorno":
            return [str(o) for o in r.options]
    return []


def _app_con_interruptor(monkeypatch, tmp_path, encendido: bool):
    """La app levantada con TRADING_ENABLED fijado, no el de la maquina.

    Tiene que fijarse ANTES de correr la app, asi que no sirve el fixture `app`: cuando
    llega al cuerpo del test, la pantalla ya se pinto. Sin esto la prueba leia el
    interruptor del PC y se ponia roja en una maquina con el real encendido, sin que nada
    estuviera mal. Y la GUIA le explica a Axel justo como encenderlo.
    """
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr("config.JOURNAL_DB", str(tmp_path / "bitacora.db"))
    monkeypatch.setattr("config.jev_key_available", lambda: True)
    monkeypatch.setattr("config.trading_real_habilitado", lambda: encendido)
    simular_mercados(monkeypatch)
    monkeypatch.setattr("jev.ask", lambda state, *a, **k: (ANSWERS, DEBUG))
    monkeypatch.setattr(st, "secrets", SecretosFalsos(falla=True))
    monkeypatch.setattr("auth.login_obligatorio", lambda: False)
    st.cache_data.clear()
    return _con_modo(AppTest.from_file(APP, default_timeout=60)).run()


def test_con_el_dinero_real_apagado_no_aparece_en_la_pantalla(monkeypatch, tmp_path):
    """Axel pidió el 11-12-2026 que la app opere SOLO con dinero de mentira por ahora.

    El bróker ya rechaza una orden real con el interruptor apagado, pero eso es la segunda
    barrera. Esta prueba fija la primera: que el entorno real ni siquiera se pueda elegir, para
    que nadie lo seleccione por error delante de un salón lleno de gente.
    """
    at = _app_con_interruptor(monkeypatch, tmp_path, encendido=False)
    etiquetas = _opciones_de_entorno(at)

    assert etiquetas, "no se encontró el selector de entorno"
    assert not any("REAL" in e for e in etiquetas), f"el real no debería estar: {etiquetas}"
    assert any("Testnet" in e for e in etiquetas), f"falta testnet: {etiquetas}"


def test_el_real_vuelve_a_aparecer_solo_si_se_enciende_el_interruptor(monkeypatch, tmp_path):
    """La otra mitad: que la prueba de arriba no pase por un motivo equivocado.

    Sin esto, borrar el filtro de la pantalla dejaria la primera verde igualmente si el real
    hubiese desaparecido por cualquier otra razon.
    """
    at = _app_con_interruptor(monkeypatch, tmp_path, encendido=True)

    assert any("REAL" in e for e in _opciones_de_entorno(at)), \
        "con TRADING_ENABLED encendido el real sí debe poder elegirse"


# ---------------- La pestaña «Qué mirar» ----------------

def _pulsar_explorar(at):
    return next(b for b in at.button if "Dime qué mirar" in b.label).click().run()


def test_pulsar_dime_que_mirar_no_revienta(app, monkeypatch):
    """Esta prueba existe por un fallo que las demás no podían ver.

    El cuerpo de un botón solo se ejecuta cuando alguien lo pulsa, así que la pestaña se
    pintaba perfecta en las 700 pruebas mientras el botón lanzaba un NameError: usaba la
    temporalidad de la pestaña «Analizar», que se define MÁS ABAJO en el archivo. Se vio
    pulsándolo en el navegador, no corriendo la suite.
    """
    import explorador

    llamadas = []

    def explorar_falso(material, **kw):
        llamadas.append(kw)
        e = explorador.Exploracion(resumen="un resumen de prueba")
        c = explorador.Candidato(nombre="Nvidia", simbolo="NVDA")

        class R:
            error = ""
            decision = {"accion": "COMPRAR", "puntaje": 70.0}
        c.resultado = R()
        e.candidatos.append(c)
        return e

    monkeypatch.setattr(explorador, "explorar", explorar_falso)
    monkeypatch.setattr("llm.available", lambda: True)

    at, _ = app
    at.run()
    caja = next(t for t in at.text_area if "Lo que te llegó" in (t.label or ""))
    at = caja.set_value("Nvidia sube con fuerza tras sus resultados").run()
    at = _pulsar_explorar(at)

    assert not at.exception, f"la pestaña reventó: {at.exception}"
    assert llamadas, "no se llegó a explorar"
    assert llamadas[0]["timeframe"], "hay que pasarle una temporalidad propia"
    assert llamadas[0]["horizonte"], "hay que pasarle un horizonte propio"


def test_la_pestaña_que_mirar_existe_y_va_primera(app):
    at, _ = app
    etiquetas = [t.label for t in at.tabs]
    assert "Qué mirar" in etiquetas
    assert etiquetas.index("Qué mirar") < etiquetas.index("Analizar"), \
        "explorar es el paso previo a analizar, así que va antes"


def _falsear_exploracion(monkeypatch, candidatos, resumen="un resumen de prueba"):
    """Hace que la pestaña devuelva los candidatos dados, sin salir a ninguna API."""
    import explorador

    def explorar_falso(material, **kw):
        e = explorador.Exploracion(resumen=resumen)
        e.candidatos.extend(candidatos)
        return e

    monkeypatch.setattr(explorador, "explorar", explorar_falso)
    monkeypatch.setattr("llm.available", lambda: True)


def _candidato(nombre, simbolo, fuente, accion, puntaje, por_que=""):
    import explorador

    c = explorador.Candidato(nombre=nombre, simbolo=simbolo, fuente=fuente, por_que=por_que)

    class R:
        error = ""
        decision = {"accion": accion, "puntaje": puntaje}

    c.resultado = R()
    return c


def _explorar_con(app, monkeypatch, candidatos):
    _falsear_exploracion(monkeypatch, candidatos)
    at, _ = app
    at.run()
    caja = next(t for t in at.text_area if "Lo que te llegó" in (t.label or ""))
    return _pulsar_explorar(caja.set_value("lo que me mandaron al grupo").run())


def test_el_boton_deja_el_activo_elegido_en_analizar(app, monkeypatch):
    """Antes la pantalla decía «hoy miraría MRVL» y te dejaba buscarlo tú.

    Eran tres pasos a mano (cambiar de pestaña, cambiar de mercado y escribir el símbolo) y
    «Analizar» siempre abría en Bitcoin. En una demo de cuatro minutos ese es justo el
    momento en el que hay que acordarse de algo de memoria.
    """
    at = _explorar_con(app, monkeypatch, [
        _candidato("Marvell Technology", "MRVL", "alpaca", "COMPRAR", 79.8,
                   por_que="BofA mejoró su calificación de Neutral a Compra")])

    boton = next((b for b in at.button if b.label == "Analizar MRVL"), None)
    assert boton is not None, f"falta el botón: {[b.label for b in at.button]}"

    at = boton.click().run()

    assert not at.exception, f"pulsar el botón reventó: {at.exception}"
    assert at.session_state["mercado"] == "Acciones de EE. UU.", \
        "MRVL es una acción: el mercado tiene que cambiar solo"
    assert at.session_state["activo_Acciones de EE. UU."] == "MRVL"
    # Y que se vea en el control, no solo en el estado: el símbolo no está en el catálogo,
    # así que esto comprueba además que el selector acepta uno escrito desde fuera.
    selector = next(s for s in at.selectbox if s.label == "Qué activo")
    assert selector.value == "MRVL"
    # Y que «Analizar» diga de dónde viene: el activo lo eligió la otra pestaña, y sin
    # avisarlo parecería que la pantalla cambió sola.
    assert any("Qué mirar" in m.value for m in at.success),         f"falta el aviso de procedencia: {[m.value for m in at.success]}"


def test_si_el_activo_ya_esta_en_la_lista_se_elige_el_de_la_lista(app, monkeypatch):
    """Nvidia está en el catálogo como «Nvidia (NVDA)».

    Meter «NVDA» a pelo dejaría dos entradas para el mismo activo, una de ellas con pinta de
    escrita a mano. Lo que guarda el selector es la etiqueta, no el símbolo.
    """
    at = _explorar_con(app, monkeypatch, [
        _candidato("Nvidia", "NVDA", "alpaca", "COMPRAR", 71.0)])

    at = next(b for b in at.button if b.label == "Analizar NVDA").click().run()

    assert at.session_state["activo_Acciones de EE. UU."] == "Nvidia (NVDA)"
    assert not at.exception


def test_un_candidato_de_cripto_no_manda_la_pantalla_a_acciones(app, monkeypatch):
    """La otra mitad: sin esto, dejar el mercado fijo en acciones pasaría la prueba de MRVL."""
    at = _explorar_con(app, monkeypatch, [
        _candidato("Solana", "SOLUSDT", "binance", "COMPRAR", 68.0)])

    at = next(b for b in at.button if b.label == "Analizar SOLUSDT").click().run()

    assert at.session_state["mercado"] == "Cripto"
    assert at.session_state["activo_Cripto"] == "Solana (SOL)"


def test_la_zona_gris_tambien_tiene_su_boton(app, monkeypatch):
    """El texto ya mandaba a mirarlo a «Analizar». Ahora lleva."""
    at = _explorar_con(app, monkeypatch, [
        _candidato("Coherent", "COHR", "alpaca", "REVISIÓN MANUAL", 55.0)])

    assert any(b.label == "Analizar COHR" for b in at.button), \
        f"falta el botón de la zona gris: {[b.label for b in at.button]}"


def test_la_tabla_enseña_lo_que_dice_la_noticia_y_no_el_nombre(app, monkeypatch):
    """La columna se titulaba «Qué dice la noticia» y enseñaba «Marvell Technology».

    Mientras tanto la frase que el asistente sí había extraído no se veía en ninguna parte:
    estaba calculada y se tiraba. Prometer una cosa y enseñar otra es peor que no ponerla.
    """
    at = _explorar_con(app, monkeypatch, [
        _candidato("Marvell Technology", "MRVL", "alpaca", "COMPRAR", 79.8,
                   por_que="BofA mejoró su calificación de Neutral a Compra")])

    tabla = next((d.value for d in at.dataframe
                  if "Qué dice la noticia" in list(d.value.columns)), None)
    assert tabla is not None, "no se encontró la tabla de candidatos"
    fila = tabla.iloc[0]
    assert fila["Qué dice la noticia"] == "BofA mejoró su calificación de Neutral a Compra"
    assert fila["Empresa o moneda"] == "Marvell Technology", \
        "el nombre no se pierde, solo deja de ocupar la columna de la noticia"


def test_la_pantalla_corre_el_explorador_de_verdad_con_varias_tandas(app, monkeypatch):
    """Esta prueba NO falsea `explorar`, solo lo que sale a la red.

    Las otras le ponen un doble a `explorador.explorar`, y un doble acepta cualquier
    argumento: el día que la pantalla y el motor dejen de encajar, seguirían verdes. Aquí
    corre el motor entero (troceado, paralelo, barra de progreso) y lo único de mentira es
    OpenRouter y el análisis.
    """
    import explorador
    import llm as llm_mod
    from agents import orchestrator as orq

    tandas = []

    def extraer(material, imagenes=None):
        tandas.append(len(imagenes or []))
        return llm_mod.Respuesta(
            datos={"activos": [{"nombre": "Marvell", "simbolo": "MRVL", "tipo": "accion",
                                "por_que": "BofA la mejora", "tono": 1}],
                   "resumen": f"resumen {len(tandas)}", "riesgos": []},
            uso=llm_mod.Uso())

    def analizar(p, **kw):
        r = orq.Resultado(traza=orq.Traza())
        r.decision = {"accion": "COMPRAR", "puntaje": 77.0}
        return r

    monkeypatch.setattr(llm_mod, "extraer_activos", extraer)
    monkeypatch.setattr(orq, "analizar", analizar)
    monkeypatch.setattr("llm.available", lambda: True)

    at, _ = app
    at.run()
    caja = next(t for t in at.text_area if "Lo que te llegó" in (t.label or ""))
    at = _pulsar_explorar(caja.set_value("Marvell sube tras la mejora de BofA").run())

    assert not at.exception, f"la pantalla y el motor no encajan: {at.exception}"
    assert tandas == [0], "sin capturas es una sola llamada, con el texto"
    assert any(b.label == "Analizar MRVL" for b in at.button)


def test_ya_no_se_pregunta_cuantos_activos_analizar(app):
    """Era un tope que el usuario tenía que entender para que el programa funcionara bien.

    Axel lo dijo claro: eso vale para uso propio, no para enseñarle el programa a alguien que
    va a soltar todo lo que tiene y esperar la respuesta. El freno sigue existiendo, pero
    dentro, como freno y no como pregunta.
    """
    at, _ = app
    etiquetas = [s.label for s in at.slider]
    assert not any("activos analizo" in (e or "") for e in etiquetas), etiquetas


def test_el_boton_ademas_de_elegir_te_lleva_a_la_pestaña(app, monkeypatch):
    """Dejarlo elegido no bastaba.

    Axel pulsó «Analizar NET», no vio pasar nada y preguntó si el botón debía hacer algo.
    Hacía: elegía el activo en la otra pestaña. Pero un botón grande que al pulsarlo no
    enseña nada es un botón roto, por mucho que por dentro haya funcionado.
    """
    at = _explorar_con(app, monkeypatch, [
        _candidato("Cloudflare", "NET", "alpaca", "COMPRAR", 72.9)])

    at = next(b for b in at.button if b.label == "Analizar NET").click().run()

    assert not at.exception
    assert at.session_state["pestana"] == "Analizar", \
        "elegir el activo y quedarse en la otra pestaña es el fallo que esto arregla"


def _analizar_desde_explorar(app, monkeypatch, por_que):
    """Pulsa «Analizar NVDA» desde «Qué mirar» y devuelve lo que llega al orquestador.

    Se usa Nvidia, que SÍ está en el catálogo, por un límite de `AppTest`: al preparar la
    siguiente pasada hace `options.index(valor)` y revienta con un símbolo escrito desde
    fuera, aunque el `selectbox` de verdad lo acepta (`accept_new_options=True`). Es la
    herramienta de pruebas, no la app: el caso de un símbolo de fuera se comprobó a mano en
    el navegador.
    """
    import chat
    import llm as llm_mod
    from agents import orchestrator as orq

    peticiones = []
    real = orq.analizar

    def espiado(p, **kw):
        peticiones.append(p)
        return real(p, **kw)

    # La explicación, apagada. «Qué mirar» obliga a encender el asistente, y con él encendido
    # la pantalla pide la clave de OpenRouter para explicar el resultado: en el PC de Axel
    # existe (la lee del registro) y en la CI no, así que el test pasaba en un sitio y fallaba
    # en el otro. Lo que se prueba aquí es que la noticia llegue a Jev, no la explicación.
    monkeypatch.setattr(chat, "explicar", lambda *a, **k: ("", llm_mod.Uso()))

    at = _explorar_con(app, monkeypatch, [
        _candidato("Nvidia", "NVDA", "alpaca", "COMPRAR", 72.9, por_que=por_que)])
    at = next(b for b in at.button if b.label == "Analizar NVDA").click().run()
    monkeypatch.setattr(orq, "analizar", espiado)
    at = next(b for b in at.button if "Analizar ahora" in b.label).click().run()
    return at, peticiones


def test_la_noticia_viaja_con_el_activo_a_analizar(app, monkeypatch):
    """Este es el fallo de verdad, no el botón que parecía no hacer nada.

    «Qué mirar» analiza el activo CON lo que decía la noticia y dice COMPRAR. Si al pulsar el
    botón «Analizar» lo analizaba SIN ella, las dos pantallas podían dar veredictos distintos
    del mismo activo en el mismo minuto. Y como las noticias solo pueden FRENAR una compra,
    nunca aprobarla, perderlas por el camino aflojaba la decisión siempre hacia el mismo lado.
    """
    at, peticiones = _analizar_desde_explorar(
        app, monkeypatch, "BofA mejoró su calificación de Neutral a Compra")

    assert not at.exception, at.exception
    assert peticiones, "no se llegó a analizar"
    assert "BofA" in peticiones[0].noticias, \
        f"la noticia no llegó a Jev: {peticiones[0].noticias!r}"


def test_cambiar_de_activo_tira_la_noticia_heredada(app, monkeypatch):
    """Una noticia pegada al activo equivocado es peor que no tener ninguna."""
    at = _explorar_con(app, monkeypatch, [
        _candidato("Nvidia", "NVDA", "alpaca", "COMPRAR", 72.9, por_que="algo de Nvidia")])
    at = next(b for b in at.button if b.label == "Analizar NVDA").click().run()

    selector = next(s for s in at.selectbox if s.label == "Qué activo")
    at = selector.set_value("Apple (AAPL)").run()

    assert not any("algo de Nvidia" in (c.value or "") for c in at.caption), \
        "la noticia de Nvidia no puede quedarse pegada a Apple"


# ------------------------------------------------- el botón que barre el mercado entero

def _falsear_barrido(monkeypatch, candidatos):
    import explorador

    def barrer_falso(fuente_clave, **kw):
        e = explorador.Exploracion(de_mercado=True)
        e.candidatos.extend(candidatos)
        e.avisos.append("Miré 200 activos de Binance con indicadores y pregunté por 20.")
        return e

    monkeypatch.setattr(explorador, "barrer_mercado", barrer_falso)


def _pulsar_barrer(at):
    return next(b for b in at.button if "Busca tú en" in (b.label or "")).click().run()


def test_pulsar_busca_en_el_mercado_no_revienta(app, monkeypatch):
    """El mismo fallo que ya mordió una vez: el cuerpo de un botón solo corre cuando alguien
    lo pulsa, así que un NameError ahí dentro no lo ve ninguna otra prueba."""
    _falsear_barrido(monkeypatch, [_candidato("BTCUSDT", "BTCUSDT", "binance", "NO OPERAR", 40.0)])
    at, _ = app
    at.run()
    at = _pulsar_barrer(at)
    assert not at.exception


def test_el_barrido_no_necesita_que_pegues_nada(app, monkeypatch):
    """Es su razón de ser: la otra entrada espera a que alguien nombre un activo."""
    _falsear_barrido(monkeypatch, [_candidato("ETHUSDT", "ETHUSDT", "binance", "COMPRAR", 72.0)])
    at, _ = app
    at.run()
    boton = next(b for b in at.button if "Busca tú en" in (b.label or ""))
    assert boton.disabled is False       # sin material, sin capturas, y aun así se puede pulsar
    at = _pulsar_barrer(at)
    assert not at.exception
    assert any("ETHUSDT" in str(d.value) for d in at.dataframe)


def test_la_columna_del_motivo_no_habla_de_noticias_si_no_las_hubo(app, monkeypatch):
    """«Qué dice la noticia» sobre un barrido de mercado sería mentira: no hubo ninguna."""
    _falsear_barrido(monkeypatch, [_candidato("SOLUSDT", "SOLUSDT", "binance", "NO OPERAR", 55.0,
                                              por_que="tendencia corta al alza")])
    at, _ = app
    at.run()
    at = _pulsar_barrer(at)
    tabla = str(at.dataframe[0].value)
    assert "Por qué lo miré" in tabla and "Qué dice la noticia" not in tabla


def test_del_barrido_no_viaja_ninguna_noticia_a_analizar(app, monkeypatch):
    """El `por_que` de la criba es una señal de precio, no una noticia.

    Si viajara al campo de noticias de «Analizar», la misma señal se contaría dos veces y
    encima como contexto positivo. Las noticias solo deben FRENAR una compra, así que
    equivocarse por ahí afloja la decisión, que es el lado caro.
    """
    _falsear_barrido(monkeypatch, [_candidato("ADAUSDT", "ADAUSDT", "binance", "COMPRAR", 80.0,
                                              por_que="tendencia corta al alza")])
    at, _ = app
    at.run()
    at = _pulsar_barrer(at)
    at = next(b for b in at.button if b.label == "Analizar ADAUSDT").click().run()
    assert not at.exception
    assert at.session_state["noticia_de_explorar"] == ("ADAUSDT", "")


def test_leyendo_noticias_la_noticia_si_viaja(app, monkeypatch):
    """El otro lado de la misma moneda: ahí sí hay noticia y perderla aflojaría la decisión."""
    _falsear_exploracion(monkeypatch, [_candidato("Cardano", "ADAUSDT", "binance", "COMPRAR",
                                                  80.0, por_que="aprueban su ETF")])
    at, _ = app
    at.run()
    caja = next(t for t in at.text_area if "Lo que te llegó" in (t.label or ""))
    at = _pulsar_explorar(caja.set_value("noticias de hoy").run())
    at = next(b for b in at.button if b.label == "Analizar ADAUSDT").click().run()
    assert at.session_state["noticia_de_explorar"] == ("ADAUSDT", "aprueban su ETF")


# ------------------------------------------- para qué lado se lee cada barra de Jev

def test_las_barras_que_frenan_son_las_que_bajan_el_puntaje():
    """Ata el rótulo de la pantalla al cálculo, para que no se separen nunca.

    En «Cómo lo ve el motor» hay dos grupos: «mejor cuanto más llena» y «mejor cuanto más vacía».
    Si alguien añade una pregunta a Jev y olvida clasificarla, su barra cae en el grupo de las
    que suman y se leerá justo al revés de lo que significa. Esto lo caza sin mirar textos:
    sube cada una, baja cada una, y comprueba si el puntaje la trata como freno.
    """
    import app
    import decision as dec

    base = {
        "direccion": {"probabilities": {"long": 0.5}},
        "fuerza_tendencia": {"score": 2.0},
        "noticia_negativa": {"noul": 0.5},
        "sentimiento_favorable": {"noul": 0.5},
        "sobreextendido": {"noul": 0.5},
    }
    comprobadas = 0
    for k, etiqueta in app.ETIQUETAS_JEV.items():
        if k not in base:
            continue                      # `grafico_alcista` no entra en el puntaje
        sube = dec.puntaje({**base, k: {"noul": 0.9}})
        baja = dec.puntaje({**base, k: {"noul": 0.1}})
        frena = sube < baja
        assert frena == (k in app.FRENOS_JEV), (
            f"«{etiqueta}» se pinta en el grupo equivocado: en el puntaje "
            f"{'resta' if frena else 'suma'} y en pantalla está entre las que "
            f"{'suman' if k not in app.FRENOS_JEV else 'restan'}")
        comprobadas += 1
    assert comprobadas == 3, "se dejaron de comprobar barras que sí entran en el puntaje"


def _analizar_ahora(at):
    """Por nombre, no por posición: la pestaña «Qué mirar» va primera y sus botones cambian."""
    return next(b for b in at.button if (b.label or "").startswith("Analizar ahora"))


def test_la_pantalla_dice_para_que_lado_se_lee_cada_barra(app):
    """Sin esto las cinco barras salían idénticas y en dos la barra llena era mala noticia."""
    at, _ = app
    at.run()
    at = _analizar_ahora(at).click().run()
    assert not at.exception
    t = texto(at)
    assert "Mejor cuanto más llena la barra" in t
    assert "Mejor cuanto más vacía la barra" in t


def test_decirlo_mas_claro_no_lo_deja_mas_optimista(app):
    """La regla madre del `explicador`, atada a un número concreto.

    El arreglo fácil era darles la vuelta a las dos raras, "Sin malas noticias: 90%", para
    que las cinco subieran igual. Se lee mejor y mueve la lectura al lado optimista, que es el
    caro. Jev devuelve 0,10 de riesgo por noticias y en pantalla tiene que verse 10%, no 90%.
    """
    at, _ = app
    at.run()
    at = _analizar_ahora(at).click().run()
    t = texto(at)
    assert "Riesgo por noticias: 10%" in t, "el riesgo se está enseñando al revés"
    assert "Riesgo por noticias: 90%" not in t


# ------------------------------------------------- el botón que trae las noticias solo

def test_el_boton_de_noticias_automaticas_no_revienta(app, monkeypatch):
    """El cuerpo de un botón solo corre cuando alguien lo pulsa: ninguna otra prueba lo ve."""
    import prensa.base as nb

    monkeypatch.setattr("prensa.de_hoy", lambda **kw: [
        nb.Tanda(fuente="Cointelegraph", noticias=[nb.Noticia(titular="Dogecoin sube")])])
    _falsear_exploracion(monkeypatch, [
        _candidato("Dogecoin", "DOGEUSDT", "binance", "NO OPERAR", 40.0)])
    at, _ = app
    at.run()
    at = next(b for b in at.button if "Trae las noticias" in (b.label or "")).click().run()
    assert not at.exception
    assert any("DOGEUSDT" in str(d.value) for d in at.dataframe)


def test_si_ninguna_fuente_responde_no_se_dice_que_no_hay_noticias(app, monkeypatch):
    """«No pude preguntar» presentado como «hoy no pasa nada» es la mentira cara."""
    import prensa.base as nb

    monkeypatch.setattr("prensa.de_hoy", lambda **kw: [
        nb.Tanda(fuente="Cointelegraph", error="sin red"),
        nb.Tanda(fuente="Alpaca (acciones de EE. UU.)", error="403")])
    monkeypatch.setattr("llm.available", lambda: True)
    at, _ = app
    at.run()
    at = next(b for b in at.button if "Trae las noticias" in (b.label or "")).click().run()
    assert not at.exception
    t = texto(at)
    assert "No pude leer Cointelegraph" in t
    assert "sin red" in t


def test_la_pantalla_dice_cuantas_noticias_trajo_cada_fuente(app, monkeypatch):
    """Para que el análisis no parezca salido de la nada."""
    import prensa.base as nb

    monkeypatch.setattr("prensa.de_hoy", lambda **kw: [
        nb.Tanda(fuente="Cointelegraph",
                 noticias=[nb.Noticia(titular=f"titular {i}") for i in range(7)])])
    _falsear_exploracion(monkeypatch, [
        _candidato("Dogecoin", "DOGEUSDT", "binance", "NO OPERAR", 40.0)])
    at, _ = app
    at.run()
    at = next(b for b in at.button if "Trae las noticias" in (b.label or "")).click().run()
    assert "Cointelegraph: 7 noticias." in texto(at)


def test_lo_que_pego_axel_se_suma_a_las_noticias_automaticas(app, monkeypatch):
    """El fallo que esto impide: pegar las noticias del grupo y pulsar el botón automático
    las tiraba sin decir nada, y son justo las que las fuentes genéricas no tienen.

    Lo suyo va PRIMERO y se suma, no sustituye ni es sustituido.
    """
    import prensa.base as nb

    visto = {}

    import explorador as expl

    def espiar(material, **kw):
        visto["material"] = material
        return expl.Exploracion(candidatos=[])

    monkeypatch.setattr("prensa.de_hoy", lambda **kw: [
        nb.Tanda(fuente="Cointelegraph", noticias=[nb.Noticia(titular="Bitcoin sube")])])
    monkeypatch.setattr("explorador.explorar", espiar)
    monkeypatch.setattr("llm.available", lambda: True)
    at, _ = app
    at.run()
    pegado = "En el grupo dicen que el banco central sube las tasas el martes"
    next(a for a in at.text_area if "Lo que te llegó" in (a.label or "")).set_value(pegado)
    at = next(b for b in at.button if "Trae las noticias" in (b.label or "")).click().run()
    assert not at.exception
    assert pegado in visto["material"], "lo que pegó Axel se perdió"
    assert "Bitcoin sube" in visto["material"], "las noticias traídas se perdieron"
    assert visto["material"].index(pegado) < visto["material"].index("Bitcoin sube")


def test_la_pantalla_dice_que_tambien_miro_lo_que_pegaste(app, monkeypatch):
    """Si se suma en silencio, Axel no sabe si lo suyo entró."""
    import prensa.base as nb

    monkeypatch.setattr("prensa.de_hoy", lambda **kw: [
        nb.Tanda(fuente="Cointelegraph", noticias=[nb.Noticia(titular="Bitcoin sube")])])
    _falsear_exploracion(monkeypatch, [
        _candidato("Bitcoin", "BTCUSDT", "binance", "NO OPERAR", 40.0)])
    monkeypatch.setattr("llm.available", lambda: True)
    at, _ = app
    at.run()
    next(a for a in at.text_area if "Lo que te llegó" in (a.label or "")).set_value("lo del grupo")
    at = next(b for b in at.button if "Trae las noticias" in (b.label or "")).click().run()
    assert not at.exception
    assert "lo que pegaste" in texto(at)


def test_una_bajada_en_un_indice_ofrece_comprar_su_inverso(app, monkeypatch):
    """La mitad que faltaba: ver una caída y poder hacer algo con ella.

    Antes el sistema decía «señal bajista» y ahí se acababa todo, con una información que
    Axel no podía usar. Ahora, si la caída es de un índice, hay un botón.
    """
    bajista = {**ANSWERS,
               "direccion": {"choice": "short", "confidence": 0.85,
                             "probabilities": {"long": 0.10, "short": 0.80, "no_operar": 0.10}},
               "fuerza_tendencia": {"score": 0.5}}
    monkeypatch.setattr("jev.ask", lambda state, *a, **k: (bajista, DEBUG))

    at, _ = app
    at.session_state["mercado"] = "Acciones de EE. UU."
    at.session_state["activo_Acciones de EE. UU."] = "S&P 500 (SPY)"
    at = _analizar_ahora(at.run()).click().run()

    # Se comprueba el BOTÓN y no el texto del veredicto: la tarjeta del veredicto se pinta
    # como componente HTML y `texto()` no la recoge. Buscarla ahí daría un fallo que parece
    # del código cuando es de la prueba, y ya me pasó al escribir esta.
    assert not at.exception, at.exception
    etiquetas = [b.label for b in at.button]
    assert "Analizar SH" in etiquetas, f"falta el botón del inverso: {etiquetas}"


def test_una_bajada_en_una_accion_suelta_no_ofrece_nada_y_dice_por_que():
    """Un inverso plausible pero equivocado es peor que ninguno: NVDA no tiene contrario.

    Esto se comprueba en la decisión y no en la pantalla porque es ahí donde está la regla;
    la pantalla solo enseña lo que la decisión diga.
    """
    import decision as dec
    import inversos
    assert inversos.para("NVDA") is None
    assert "no para una acción suelta" in inversos.por_que_no("NVDA")
