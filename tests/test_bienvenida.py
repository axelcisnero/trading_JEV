"""La primera pantalla: quién entra y UNA cosa que hacer.

Lo que más se vigila aquí es el nombre, porque es la parte que puede no existir. El login de
Google solo está en el VPS: en el PC de Axel `st.user` no trae nada, y una pantalla que
reviente por un atributo que falta sería lo primero que se ve de la app.

Y el correo entero no sale de aquí. Esta es justo la pantalla que se proyecta en una demo y
la que acaba en las capturas.
"""
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

import bienvenida

APP = str(Path(__file__).resolve().parent.parent / "app.py")


class _Usuario(SimpleNamespace):
    """Un `st.user` de mentira. Lo que no se le pone, no existe, como en la vida real."""


def _usuario(monkeypatch, **campos):
    monkeypatch.setattr("streamlit.user", _Usuario(**campos), raising=False)


# ------------------------------------------------- el nombre

def test_sin_login_no_hay_nombre_y_no_pasa_nada(monkeypatch):
    """El caso del PC de Axel. No es un error: es lo normal en desarrollo."""
    _usuario(monkeypatch)
    assert bienvenida.nombre_de_quien_entra() is None
    assert bienvenida.saludo() == "Bienvenido"


def test_con_nombre_de_google_saluda_por_el_nombre(monkeypatch):
    _usuario(monkeypatch, is_logged_in=True, given_name="Axel", name="Axel Cisnero",
             email="axel@ejemplo.com")
    assert bienvenida.nombre_de_quien_entra() == "Axel"
    assert bienvenida.saludo() == "Bienvenido, Axel"


def test_si_solo_viene_el_nombre_completo_usa_el_de_pila(monkeypatch):
    _usuario(monkeypatch, is_logged_in=True, name="Axel Cisnero", email="a@b.com")
    assert bienvenida.nombre_de_quien_entra() == "Axel"


def test_el_correo_entero_nunca_se_enseña(monkeypatch):
    """Si solo hay correo, se usa lo de antes de la arroba: identifica sin publicar la
    dirección. Esta pantalla se proyecta y se captura."""
    _usuario(monkeypatch, is_logged_in=True, email="axel.cisnero+trading@ejemplo.com")
    nombre = bienvenida.nombre_de_quien_entra()
    assert nombre == "Axel"
    assert "@" not in bienvenida.saludo()
    assert "ejemplo.com" not in bienvenida.saludo()


def test_una_sesion_sin_ningun_dato_no_revienta(monkeypatch):
    """Lo peor que puede pasar es que falte todo. Aun así tiene que verse bien."""
    _usuario(monkeypatch, is_logged_in=True)
    assert bienvenida.nombre_de_quien_entra() is None
    assert bienvenida.saludo() == "Bienvenido"
    assert "None" not in bienvenida.saludo()


def test_si_st_user_lanza_tampoco_revienta(monkeypatch):
    """Va antes que todo lo demás: si esto peta, la app no arranca."""
    class Explota:
        def __getattr__(self, _):
            raise RuntimeError("sin contexto")
    monkeypatch.setattr("streamlit.user", Explota(), raising=False)
    assert bienvenida.nombre_de_quien_entra() is None
    assert bienvenida.saludo() == "Bienvenido"


# ------------------------------------------------- el portón

def test_al_entrar_no_se_ve_la_app_hasta_elegir():
    """«Así el sistema guía a un newbie y no lo bombardea con todas las opciones»."""
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert not at.tabs, "la app no puede enseñarse antes de elegir modo"
    etiquetas = [b.label for b in at.button]
    assert etiquetas.count("Empezar así") == 2, etiquetas


def test_hay_un_solo_paso_no_un_menu():
    at = AppTest.from_file(APP, default_timeout=60).run()
    # Dos tarjetas, un botón cada una. Nada más que pulsar.
    assert len(at.button) == 2, [b.label for b in at.button]


def test_al_elegir_se_abre_la_app(monkeypatch):
    from test_app import simular_mercados
    simular_mercados(monkeypatch)
    at = AppTest.from_file(APP, default_timeout=60).run()
    at = next(b for b in at.button if b.label == "Empezar así").click().run()
    assert not at.exception, at.exception
    assert at.tabs, "después de elegir tiene que verse la app"


@pytest.mark.parametrize("modo", ["facil", "tecnico"])
def test_con_el_modo_ya_elegido_no_vuelve_a_preguntar(modo, monkeypatch):
    # Con el mercado simulado: pasado el portón, la app carga velas de verdad, y la red
    # está (bien) cerrada en las pruebas.
    from test_app import simular_mercados
    simular_mercados(monkeypatch)
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["modo"] = modo
    at = at.run()
    assert at.tabs
    assert "Empezar así" not in [b.label for b in at.button]


def test_un_modo_inventado_no_abre_la_app():
    """Viene de la URL, así que lo puede escribir cualquiera.

    Aquí no hace falta simular el mercado: la gracia es que NO se llega a cargar nada.
    """
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["modo"] = "superusuario"
    at = at.run()
    assert not at.tabs, "un modo que no existe tiene que volver a preguntar"


def test_elegir_no_acepta_cualquier_cosa():
    """El modo viene de la URL, así que lo puede escribir cualquiera.

    Sin limpiar el `session_state` global: hacerlo borra claves internas de Streamlit y
    rompe las pruebas siguientes, que fue justo lo que me pasó al escribir esto.
    """
    import streamlit as st
    antes = st.session_state.get("modo", "__nada__")
    bienvenida.elegir("loquesea")
    assert st.session_state.get("modo", "__nada__") == antes


# ------------------------------------------------- lo que el modo NO puede tocar

def test_el_modo_no_cambia_la_decision():
    """Si el modo cambiara el veredicto o los números dejaría de ser una vista y pasaría a
    ser otra aplicación. Dos personas con el mismo análisis ven la misma decisión."""
    import decision as dec
    a = {"direccion": {"choice": "long", "confidence": 0.9, "probabilities": {"long": 0.8}},
         "fuerza_tendencia": {"score": 3.5}, "noticia_negativa": {"noul": 0.1},
         "sentimiento_favorable": {"noul": 0.8}, "sobreextendido": {"noul": 0.2}}
    ind = {"precio": 100.0, "atr": 2.0, "atr14": 2.0, "atr_pct": 2.0, "rsi14": 50,
           "ema20": 99.0, "ema50": 98.0, "variacion_ultimas_24_velas_pct": 1}
    f = {"tick_size": "0.01", "step_size": "0.01", "min_qty": "0", "min_notional": "0",
         "base": "AAPL", "quote": "USD"}
    # `decidir` no recibe el modo por ningún lado, y es la prueba de que no puede mirarlo.
    import inspect
    assert "modo" not in inspect.signature(dec.decidir).parameters
    d = dec.decidir(a, ind, f, dec.Perfil(), "AAPL", "accion")
    assert d["accion"] == "COMPRAR"


def test_la_animacion_se_apaga_para_quien_reduce_el_movimiento():
    """No es un extra: hay gente a la que el movimiento le marea."""
    import estilo
    css = estilo.css()
    assert "prefers-reduced-motion" in css
    i = css.index("prefers-reduced-motion")
    assert "animation: none" in css[i:i + 400]


def test_nada_aparece_con_retraso_largo():
    """Una animación que te hace esperar delante de quien le estás enseñando la app es peor
    que no tener ninguna.

    Antes esto exigía que NINGÚN número pasara de 300 ms, y estaba mal medido: lo que
    importa no es cada número suelto, es cuándo termina de aparecer la cosa, que es
    retraso + duración. Con el límite viejo, además, no se podía hacer nada suave, y Axel
    lo dijo el 29-12-2026: «las transiciones no son suaves ni como futuristas».

    Así que ahora se mide lo que de verdad hace esperar, y el tope es más honesto: 600 ms
    hasta que algo acaba de aparecer, y ningún retraso de más de 200 ms por su cuenta.
    """
    import re

    import estilo
    css = estilo.css()
    for bruto in re.findall(r"animation:[^;]+;", css):
        tiempos = [float(v) for v in re.findall(r"(\d*\.?\d+)s", bruto)]
        if not tiempos:
            continue
        duracion = tiempos[0]
        retraso = tiempos[1] if len(tiempos) > 1 else 0.0
        assert retraso <= 0.2, f"empieza demasiado tarde: {bruto.strip()}"
        assert duracion + retraso <= 0.6, f"tarda demasiado en aparecer: {bruto.strip()}"


def test_las_dos_tarjetas_miden_lo_mismo():
    """Axel, 29-12-2026: «diferencias en los cuadros uno mas grande que otro».

    La causa era tonta: la descripción de la izquierda ocupa una línea y la de la derecha
    dos, así que la caja crecía con el texto. Dos opciones que valen lo mismo no pueden
    verse como si una fuera más que la otra; el tamaño comunica aunque nadie lo lea.
    """
    import estilo
    css = estilo.css()
    assert ".st-key-bienvenida [data-testid=\"stColumn\"] { display: flex; }" in css
    # El botón al fondo: es lo que los deja alineados aunque el texto de arriba mida distinto.
    assert "margin-top: auto" in css
    # Y la caja que se estira es `stVerticalBlock`. El primer intento apuntaba a
    # `stVerticalBlockBorderWrapper`, que no existe en esta versión: el CSS cargaba y no
    # hacía nada. Con `data-testid` hay que medir en el navegador, no suponer.
    assert '[data-testid="stVerticalBlockBorderWrapper"]' not in css, \
        "ese selector no existe en esta versión: el CSS cargaría y no haría nada"


def test_el_movimiento_no_se_queda_solo_en_la_bienvenida():
    """Axel: «las transiciones no son suaves ni como futuristas».

    Tenía razón: solo estaba animada la bienvenida, así que cambiar de pestaña, cambiar de
    modo o que apareciera el resultado daba un salto seco.
    """
    import estilo
    css = estilo.css()
    assert 'stTabs [data-baseweb="tab-panel"]' in css, "cambiar de pestaña no se mueve"
    assert ".stButton > button {" in css and "transition:" in css, "los botones no responden"
    assert ".jt-aparece" in css, "el resultado aparece de golpe"


def test_quien_pide_menos_movimiento_no_ve_ninguno():
    """No es un extra: hay gente a la que el movimiento le marea, y eso pesa más que el
    efecto. Ahora que hay movimiento en toda la app, esto cubre también lo nuevo."""
    import estilo
    css = estilo.css()
    i = css.index("prefers-reduced-motion")
    bloque = css[i:i + 900]
    for lo_nuevo in ('stTabs [data-baseweb="tab-panel"]', ".jt-aparece", ".stButton > button"):
        assert lo_nuevo in bloque, f"se sigue moviendo: {lo_nuevo}"
