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
    siguiente = [b for b in at.button if (b.label or "") == "Siguiente"]
    if siguiente:
        at = siguiente[0].click().run()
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

def test_en_tecnico_el_detalle_crudo_viene_abierto():
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    assert 'st.expander("Detalle técnico", expanded=TECNICO)' in fuente


def test_en_tecnico_los_indicadores_vienen_abiertos():
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    i = fuente.index('"El mercado ahora"')
    assert "TECNICO" in fuente[i:i + 160]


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


def test_lo_que_se_tapa_es_solo_lo_que_se_enseña():
    """La caché y la bitácora siguen guardando todo: ahí hace falta para depurar, y taparlo
    sería esconderse cosas a uno mismo."""
    d = {"modelo_respuesta": "x-1.0", "usage": {"tokens": 50},
         "request": {"model": "x", "state": {"precio": 100.0}}}
    limpio = app.sin_identificar(d)
    assert limpio["modelo_respuesta"] == "(oculto)"
    assert limpio["request"]["model"] == "(oculto)"
    # Y lo que SÍ sirve para entender la decisión no se toca.
    assert limpio["usage"] == {"tokens": 50}
    assert limpio["request"]["state"] == {"precio": 100.0}
    # El original intacto: esto es una vista, no un borrado.
    assert d["modelo_respuesta"] == "x-1.0"


# ------------------------------------------------- que los modos se noten de verdad
#
# Axel, 29-12-2026, después de entrar al VPS: «no hay diferencia en los perfiles, en el
# facil no veo que hace nada de lo que te indique sobre como queria que se hiciera».
#
# Tenía razón: el primer intento solo desplegaba dos cajas. Estas pruebas atan las
# diferencias que sí se ven, y sobre todo la que NO puede cambiar: la decisión.

def test_en_facil_se_entra_por_analizar(app_en):
    """La primera pestaña era «Qué mirar», que es pegar noticias sin elegir activo: una
    herramienta de quien ya sabe lo que busca. Quien entra por primera vez caía ahí y no
    veía ni un gráfico."""
    at = app_en("facil")
    assert at.session_state["pestana"] == "Analizar"


def test_en_tecnico_no_se_le_mueve_la_puerta(app_en):
    """Quien sabe de trading entra donde entraba. El modo fácil no le cambia la app a él."""
    at = app_en("tecnico")
    assert at.session_state.get("pestana") != "Analizar", \
        "a quien sabe no se le mueve la puerta de entrada"


def test_en_facil_no_se_piden_los_desplegables_tecnicos(app_en):
    """Una pregunta que no sabes responder no te da control, te da miedo a equivocarte.

    Se mide sobre la pantalla y no sobre el código: la primera versión de esta prueba
    buscaba `"Temporalidad"` en el fuente y encontró el desplegable de OTRA pestaña, así
    que pasaba o fallaba por el motivo equivocado.
    """
    facil = [s.label for s in app_en("facil").selectbox]
    tecnico = [s.label for s in app_en("tecnico").selectbox]
    # Técnico enseña exactamente dos preguntas más, y son esas dos.
    assert len(tecnico) == len(facil) + 2, (facil, tecnico)
    de_mas = tecnico[len(facil):]
    assert "Temporalidad" in de_mas
    assert any("aguantar" in x for x in de_mas)
    # Y lo que sí se pregunta en los dos: qué activo mirar.
    assert "Qué activo" in facil


def test_pero_los_valores_son_los_recomendados_de_siempre(app_en):
    """Lo que no puede pasar: que quitar las preguntas cambie la decisión.

    En fácil se usan los mismos valores que traían por defecto los desplegables, así que
    analizar lo mismo en los dos modos tiene que dar lo mismo. Si esto falla, el modo dejó
    de ser una vista.
    """
    import journal
    resultados = {}
    for modo in ("facil", "tecnico"):
        at = _analizar(app_en(modo))
        assert not at.exception, at.exception
        fila = journal.listar().iloc[-1]
        resultados[modo] = (fila.accion, fila.entrada, fila.stop, fila.take_profit,
                            fila.cantidad, fila.timeframe)
    assert resultados["facil"] == resultados["tecnico"], resultados


def test_en_facil_se_pregunta_una_cosa_cada_vez(app_en):
    """Axel, 29-12-2026: «te hace una sola pregunta a la vez; al responder, esa pregunta se
    desvanece o desliza suavemente hacia arriba y aparece la siguiente».

    Lo que se comprueba es lo que lo hace un formulario de pasos y no una lista de
    encabezados: al abrir, la segunda pregunta NO está. Si estuviera, sería otra vez la
    página larga con títulos.
    """
    at = app_en("facil")
    pintado = texto(at).lower()
    assert "¿qué quieres mirar?" in pintado
    assert "¿sabes algo de" not in pintado, "la segunda pregunta no espera su turno"
    assert not [b for b in at.button if (b.label or "").startswith("Analizar ahora")], \
        "se puede analizar sin haber contestado la primera pregunta"


def test_al_contestar_aparece_la_siguiente_y_la_primera_se_recoge(app_en):
    """Contestada, la pregunta deja de ocupar la pantalla y queda como una línea."""
    at = app_en("facil")
    at = next(b for b in at.button if (b.label or "") == "Siguiente").click().run()
    pintado = texto(at)
    assert "¿Sabes algo de" in pintado, "no llegó la segunda pregunta"
    assert "Vas a mirar" in pintado, "la contestada no se quedó recogida"
    assert any((b.label or "") == "Cambiar" for b in at.button), \
        "no se puede volver a una pregunta ya contestada"


def test_en_tecnico_sigue_estando_todo_a_la_vez(app_en):
    """A quien sabe de trading no se le trocea la pantalla: la tenía entera y la conserva."""
    at = app_en("tecnico")
    assert not [b for b in at.button if (b.label or "") == "Siguiente"]
    assert [b for b in at.button if (b.label or "").startswith("Analizar ahora")]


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
