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
    df = velas_sinteticas(n=300, inicio=50_000.0, paso=20.0)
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
    inicio = pd.Timestamp("2026-11-03 14:30", tz="UTC")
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


@pytest.fixture
def app(monkeypatch, tmp_path):
    """La app con el mercado, Jev y la bitácora simulados. Devuelve (AppTest, llamadas a Jev)."""
    import streamlit as st

    monkeypatch.setattr("config.JOURNAL_DB", str(tmp_path / "bitacora.db"))
    monkeypatch.setattr("config.jev_key_available", lambda: True)
    monkeypatch.setattr("markets.binance._get",
                        lambda path, params: _klines_falsas() if path.endswith("klines") else REGLAS)
    # Alpaca también, o los tests de acciones llamarían a la API de verdad con las claves de
    # la máquina: en el PC de Axel pasarían de verdad, y en la CI (sin claves) pasarían por el
    # camino del error, verdes por el motivo equivocado. Lo dice la primera línea de este archivo.
    monkeypatch.setattr("markets.alpaca._get", _alpaca_falsa)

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
    return AppTest.from_file(APP, default_timeout=60).run(), llamadas


def texto(at) -> str:
    """Todo lo escrito en la pantalla, para buscar frases."""
    partes = [e.value for e in at.markdown] + [e.value for e in at.caption]
    partes += [e.value for e in at.title] + [e.value for e in at.error] + [e.value for e in at.info]
    return "\n".join(str(p) for p in partes)


# ---------------- Arranque ----------------

def test_la_app_arranca_sin_errores(app):
    at, _ = app
    assert not at.exception
    assert any("Jev Trader" in str(t.value) for t in at.title)
    assert not at.error, [e.value for e in at.error]


def test_la_barra_lateral_pide_solo_dinero_y_estilo(app):
    at, _ = app
    assert at.sidebar.number_input[0].label.startswith("¿Cuánto puedes poner")
    assert at.sidebar.radio[0].options == ["Prudente", "Normal", "Atrevido"]
    assert at.sidebar.radio[0].value == "Normal"


def test_se_ofrecen_las_seis_temporalidades_del_prd(app):
    """RF3: las seis, en orden de más rápida a más lenta."""
    at, _ = app
    opciones = [o for s in at.selectbox for o in s.options if "Velas de" in o]
    assert opciones == ["Velas de 15 minutos — muy rápido",
                        "Velas de 1 hora — rápido",
                        "Velas de 4 horas — recomendado",
                        "Velas de 1 día — tranquilo",
                        "Velas de 1 semana — muy tranquilo",
                        "Velas de 1 mes — panorama general"]


def test_la_temporalidad_por_defecto_sigue_siendo_4h(app):
    """Abrir más opciones no cambia con qué arranca la pantalla."""
    at, _ = app
    tf = [s for s in at.selectbox if s.label == "Temporalidad"][0]
    assert tf.value == "Velas de 4 horas — recomendado"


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
    at.button[0].click().run()

    assert not at.exception
    assert len(llamadas) == 1
    state = llamadas[0]
    assert state["activo"] == "BTCUSDT"
    assert state["timeframe"] == "4h"
    assert "indicadores" in state

    pantalla = texto(at)
    assert "Señal de compra" in pantalla
    assert "Cómo poner la orden en Binance" in pantalla

    etiquetas = {m.label for m in at.metric}
    assert {"Compra a", "Stop loss", "Objetivo", "Cantidad"} <= etiquetas


def test_cambiar_el_dinero_recalcula_sin_volver_a_llamar_a_jev(app):
    at, llamadas = app
    at.button[0].click().run()
    cantidad_1 = next(m.value for m in at.metric if m.label == "Cantidad")

    at.sidebar.number_input[0].set_value(1000.0).run()

    assert not at.exception
    assert len(llamadas) == 1, "cambiar el dinero no debe volver a llamar a Jev"
    cantidad_2 = next(m.value for m in at.metric if m.label == "Cantidad")
    assert float(cantidad_2) > float(cantidad_1)


def test_la_decision_queda_en_la_bitacora(app):
    at, _ = app
    at.button[0].click().run()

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
    st.cache_data.clear()

    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert any("clave de Jev" in str(e.value) for e in at.error)
    assert at.button[0].disabled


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
        return AppTest.from_file(APP, default_timeout=60).run()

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
    assert any("Jev Trader" in str(t.value) for t in at.title)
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
    at = AppTest.from_file(APP, default_timeout=60).run()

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


def test_ningun_test_de_la_app_sale_a_la_red(app, monkeypatch):
    """La primera línea de este archivo promete que los tests no tocan internet.

    Sin esta prueba la promesa era solo un comentario: los tests de acciones llamaban a Alpaca
    de verdad, y nadie se enteraba porque en el PC de Axel hay claves y respondían bien.
    """
    import requests

    llamadas = []

    def bloquear(url, *a, **k):
        llamadas.append(str(url))
        raise AssertionError("un test salió a la red")

    monkeypatch.setattr(requests, "get", bloquear)
    monkeypatch.setattr(requests.Session, "request", bloquear)

    at, _ = app
    at.segmented_control[0].set_value("Acciones de EE. UU.").run()
    at.segmented_control[0].set_value("Cripto").run()
    assert not llamadas, "salió a la red: " + " | ".join(llamadas)
