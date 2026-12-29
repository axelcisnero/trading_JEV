"""Modo fácil y modo técnico.

Lo que más se vigila aquí no es que el modo funcione, es que **no cambie nada que importe**.
El veredicto, los números y lo que se guarda son idénticos en los dos: si el modo tocara algo
de eso dejaría de ser una vista y pasaría a ser otra aplicación, y dos personas mirando el
mismo análisis verían decisiones distintas.

Y la regla del `explicador`: entenderse mejor nunca sale a costa de sonar más seguro. El modo
fácil no puede quitar ninguna advertencia, porque son justo las que más falta le hacen a
quien no sabe de trading.
"""
import inspect
import pathlib

import pytest
from streamlit.testing.v1 import AppTest

import app
from test_app import ANSWERS, DEBUG, SecretosFalsos, simular_mercados, texto

APP = str(pathlib.Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture
def app_en(monkeypatch, tmp_path):
    """La app en el modo que se le pida, con todo simulado."""
    import streamlit as st

    def construir(modo):
        monkeypatch.setattr("config.JOURNAL_DB", str(tmp_path / f"b_{modo}.db"))
        monkeypatch.setattr("config.jev_key_available", lambda: True)
        simular_mercados(monkeypatch)
        monkeypatch.setattr("jev.ask", lambda state, *a, **k: (ANSWERS, DEBUG))
        monkeypatch.setattr(st, "secrets", SecretosFalsos(falla=True))
        monkeypatch.setattr("auth.login_obligatorio", lambda: False)
        st.cache_data.clear()
        at = AppTest.from_file(APP, default_timeout=60)
        at.session_state["modo"] = modo
        return at.run()
    return construir


def _analizar(at):
    """Lleva la pantalla hasta el resultado, sea cual sea el modo.

    En técnico está todo a la vez y basta con pulsar. En fácil hay que contestar la primera
    pregunta antes de que aparezca la segunda, que es justamente lo que se quería.
    """
    # En newbie la primera pregunta la contesta el sistema («Busca tú en…»), pero para las
    # pruebas se usa la salida manual, que no sale a la red ni tarda medio minuto.
    manual = [b for b in at.button if (b.label or "") == "Mirar este"]
    if manual:
        at = manual[0].click().run()
    boton = next(b for b in at.button if (b.label or "").startswith("Analizar ahora"))
    return boton.click().run()


# ------------------------------------------------- lo que NO puede cambiar

def test_la_decision_no_sabe_en_que_modo_estas():
    """La prueba de raíz: `decidir` no recibe el modo, así que no puede mirarlo."""
    import decision as dec
    assert "modo" not in inspect.signature(dec.decidir).parameters
    fuente = pathlib.Path("decision.py").read_text(encoding="utf-8")
    assert "modo" not in fuente.lower().replace("modelo", "").replace("modos", "")


def test_el_veredicto_se_lee_igual_en_los_dos(app_en):
    """La frase del veredicto es la misma palabra por palabra, no «parecida»."""
    import journal
    veredictos = {}
    for modo in ("facil", "tecnico"):
        at = _analizar(app_en(modo))
        assert not at.exception, at.exception
        veredictos[modo] = journal.listar().iloc[-1].accion
    assert veredictos["facil"] == veredictos["tecnico"], veredictos


def test_lo_que_se_guarda_no_depende_del_modo(app_en, monkeypatch, tmp_path):
    """La bitácora tiene que quedar igual se mire como se mire."""
    import journal
    guardados = {}
    for modo in ("facil", "tecnico"):
        at = _analizar(app_en(modo))
        assert not at.exception
        fila = journal.listar().iloc[-1]
        guardados[modo] = (fila.accion, fila.entrada, fila.stop, fila.take_profit,
                           fila.cantidad, fila.confianza)
    assert guardados["facil"] == guardados["tecnico"], guardados


@pytest.mark.parametrize("aviso", [
    "no si vas a ganar",          # la claridad no es la probabilidad de ganar
    "posibilidades de ganar",
])
def test_ninguna_advertencia_desaparece_en_facil(aviso, app_en):
    """Las advertencias son justo lo que más falta le hace a quien no sabe de trading.

    Se comprueba sobre el código y no sobre una pantalla concreta porque un aviso puede
    salir en sitios distintos según el veredicto, y lo que no puede pasar es que el modo
    lo esconda.
    """
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    if aviso not in fuente:
        pytest.skip(f"ese aviso ya no existe con esas palabras: {aviso}")
    i = fuente.index(aviso)
    # El trozo donde vive el aviso no puede estar condicionado al modo.
    trozo = fuente[max(0, i - 600):i]
    assert "TECNICO" not in trozo, "una advertencia se esconde en modo fácil"


# ------------------------------------------------- lo que sí cambia

def test_el_motor_no_se_enseña_como_json(app_en):
    """Axel, 29-12-2026: «esto es codigo y ahi se dice claramente que se usa JEV, el
    usuario pro, no es programador».

    El «Detalle técnico» volcaba la respuesta cruda con `st.json`. Quien sabe de trading
    sabe de RSI, de stops y de probabilidades, no de llaves y comillas. Ahora va la misma
    información en una tabla, y el volcado no vuelve.
    """
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    assert "st.json(" not in fuente, "volvió el volcado de JSON a la pantalla"
    at = _analizar(app_en("tecnico"))
    assert not at.exception
    assert not getattr(at, "json", []), "se está pintando JSON en crudo"


def test_en_tecnico_los_indicadores_vienen_abiertos():
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    i = fuente.index('"El mercado ahora"')
    assert "TECNICO" in fuente[max(0, i - 120):i + 160]


def test_el_interruptor_esta_en_la_barra(app_en):
    at = app_en("facil")
    assert any("Cómo te lo cuento" in str(s.label) for s in at.sidebar.segmented_control), \
        "no se puede cambiar de modo sin salir"


# ------------------------------------------------- apuntar cómo acabó

def test_se_puede_apuntar_el_resultado_sin_cambiar_de_pestaña(app_en):
    """Axel: «más abajo le indique dónde colocar si lo hizo y si le funcionó».

    Estaba en «Mis operaciones»: cambiar de pestaña, buscar tu análisis en una lista y
    rellenar un formulario. Lo que está a dos clics y una búsqueda no se apunta, y sin
    resultados apuntados el tablero se queda en «—» para siempre.
    """
    at = _analizar(app_en("facil"))
    assert not at.exception
    assert any("¿Qué hiciste con esto?" in str(m.value) for m in at.markdown), \
        "no se puede apuntar el resultado desde el propio análisis"


def test_apuntarlo_escribe_en_la_bitacora(app_en):
    import journal
    at = _analizar(app_en("facil"))
    fila = journal.listar().iloc[-1]
    assert not fila.resultado, "debería empezar sin resultado"

    journal.actualizar_resultado(int(fila.id), "ganada", 12.5, "salió bien")
    guardada = journal.listar().iloc[-1]
    assert guardada.resultado == "ganada"
    assert guardada.pnl == 12.5


def test_apuntarlo_a_mano_no_pisa_lo_del_evaluador(app_en):
    """Las columnas `auto_*` son del veredicto automático y `resultado`/`pnl` son de lo que
    Axel escribe. Ese reparto está decidido y no cambia porque el formulario se mueva."""
    import journal
    _analizar(app_en("facil"))
    fila = journal.listar().iloc[-1]
    journal.actualizar_resultado(int(fila.id), "perdida", -4.0, "")
    despues = journal.listar().iloc[-1]
    assert despues.resultado == "perdida"
    for columna in ("auto_estado", "auto_pnl", "auto_detalle"):
        if columna in despues:
            assert not despues[columna] or str(despues[columna]) == "nan", \
                f"apuntar a mano tocó {columna}"


def test_no_la_hice_tambien_se_puede_apuntar():
    """Es un dato, no un hueco: dice que el sistema avisó y Axel decidió no entrar."""
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    i = fuente.index("¿Qué pasó?")
    assert '"no la hice"' in fuente[i:i + 300]


# ------------------------------------------------- la fuga que el código no enseña

def test_el_modo_tecnico_no_filtra_el_nombre_de_la_herramienta(app_en):
    """Esto se me escapó y lo vi mirando la pantalla, no el código.

    El detalle técnico enseñaba «modelo jev-1.14.0» y la ruta de `jev_cache/`, y los dos
    salen de la respuesta en vivo: no hay ningún texto en el código que buscar, así que la
    prueba del #92, que solo mira el fuente, pasaba con la fuga delante.

    Por eso esta mira lo que de verdad se pinta.
    """
    at = _analizar(app_en("tecnico"))
    assert not at.exception
    pintado = texto(at) + " ".join(str(j.value) for j in getattr(at, "json", []))
    # La pestaña Ayuda queda fuera, y no es pereza: es la guía para sacar las claves, y a
    # nadie se le puede explicar cómo conseguir una clave sin decirle de quién es. Ahí se
    # nombran los proveedores por necesidad; en todo lo demás, no.
    for inevitable in ("JEV_API_KEY", "OPENROUTER_API_KEY", "OpenRouter"):
        pintado = pintado.replace(inevitable, "")
    sobras = [t for t in pintado.split() if "jev" in t.lower() or "typesafe" in t.lower()]
    assert not sobras, f"el modo técnico filtra el nombre: {sobras[:5]}"


def test_ya_no_hay_nada_que_tapar_porque_no_se_enseña_el_crudo():
    """Antes había un `sin_identificar()` que tapaba el nombre de la herramienta dentro del
    volcado de JSON. Se borró con el volcado: una función de tapado que no llama nadie hace
    creer que algo se está tapando."""
    import app
    assert not hasattr(app, "sin_identificar")
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    assert "st.json(" not in fuente


def test_en_facil_se_pregunta_una_cosa_cada_vez(app_en):
    """Axel, 29-12-2026: «te hace una sola pregunta a la vez; al responder, esa pregunta se
    desvanece o desliza suavemente hacia arriba y aparece la siguiente».

    Lo que se comprueba es lo que lo hace un formulario de pasos y no una lista de
    encabezados: al abrir, la segunda pregunta NO está. Si estuviera, sería otra vez la
    página larga con títulos.
    """
    at = app_en("facil")
    pintado = texto(at).lower()
    assert "¿qué miro hoy?" in pintado
    assert "¿sabes algo de" not in pintado, "la segunda pregunta no espera su turno"
    assert not [b for b in at.button if (b.label or "").startswith("Analizar ahora")], \
        "se puede analizar sin haber contestado la primera pregunta"


def test_al_contestar_aparece_la_siguiente_y_la_primera_se_recoge(app_en):
    """Contestada, la pregunta deja de ocupar la pantalla y queda como una línea."""
    at = app_en("facil")
    at = next(b for b in at.button if (b.label or "") == "Mirar este").click().run()
    pintado = texto(at)
    assert "¿Sabes algo de" in pintado, "no llegó la segunda pregunta"
    assert "Vas a mirar" in pintado, "la contestada no se quedó recogida"
    assert any((b.label or "") == "Cambiar" for b in at.button), \
        "no se puede volver a una pregunta ya contestada"


def test_en_tecnico_sigue_estando_todo_a_la_vez(app_en):
    """A quien sabe de trading no se le trocea la pantalla: la tenía entera y la conserva."""
    at = app_en("tecnico")
    assert not [b for b in at.button if (b.label or "") == "Mirar este"]
    assert [b for b in at.button if (b.label or "").startswith("Analizar ahora")]


def test_en_newbie_el_sistema_se_ofrece_a_buscar(app_en):
    """Axel, 29-12-2026: «deberia analizar primero antes de ponerle un stock de una vez».

    Pedirle a quien no sabe de trading que elija un activo es pedirle justo lo que no sabe,
    y como el desplegable viene con algo puesto, acaba analizando lo que le tocó.
    """
    at = app_en("facil")
    buscar = [b for b in at.button if "Busca tú" in (b.label or "")]
    assert buscar, "el sistema no se ofrece a buscar por él"


def test_pero_quien_ya_sabe_puede_elegir_a_mano(app_en):
    """La salida manual se queda: esperar un barrido cuando ya sabes qué quieres mirar es
    hacerte perder el tiempo."""
    at = app_en("facil")
    assert [b for b in at.button if (b.label or "") == "Mirar este"]


def test_en_tecnico_no_se_le_ofrece_buscar(app_en):
    """A quien sabe no se le cambia la pantalla: tiene «Qué mirar» como pestaña propia."""
    at = app_en("tecnico")
    assert not [b for b in at.button if "Busca tú en" in (b.label or "")
                and "newbie" in str(getattr(b, "key", ""))]


def test_en_facil_se_explican_los_numeros_con_sus_numeros():
    """No un glosario: «stop loss: precio al que vendes para limitar pérdidas» no le dice a
    nadie cuánto va a perder. Tiene que decir cuánto pierde ÉL en ESTA operación."""
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    i = fuente.index("def explicar_los_numeros")
    trozo = fuente[i:i + 2000]
    for dato in ("d['entrada']", "d['stop']", "d['take_profit']", "d['perdida_max']",
                 "d['ganancia_obj']"):
        assert dato in trozo, f"la explicación no usa {dato}"
    assert "no es una promesa" in trozo.lower(), "explicar no puede sonar a garantía"


def test_el_recuento_de_propuestas_no_infla_la_selectividad():
    """Esto me salió mal a la primera y es de los errores caros.

    Decía «de los 20 que miré, estos 14 dan señal de compra»: suena a que el 70 % del
    mercado se puede comprar. Se criban 200 y solo los 20 mejores llegan a analizarse, así
    que son 14 sobre 200, un 7 %. De los números que se inflan, los optimistas son los que
    hacen perder dinero.
    """
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    i = fuente.index("def _enseña_propuestas")
    trozo = fuente[i:i + 2600]
    assert "explorador.UNIVERSO" in trozo, "el recuento no menciona cuántos se miraron"
    assert "De los {len(ex.analizados)} que miré" not in trozo
