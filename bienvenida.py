"""La primera pantalla: quién entra, y UNA cosa que hacer.

Axel, 28-12-2026: «así el sistema guía a un newbie y no lo bombardea con todas las opciones».
Hasta ahora la app abría con seis pestañas y una barra lateral llena, que es exactamente el
bombardeo. Esto se pone delante y no deja ver nada más hasta que se elige.

**El nombre puede no existir, y eso es lo normal.** El login de Google solo está en el VPS;
en el PC de Axel `st.user` no trae nada. Así que hay tres casos y los tres tienen que verse
bien, sin que falte un atributo reviente la pantalla.

**El correo entero no se enseña aquí.** Es un dato personal y esta es justo la pantalla que
se proyecta en una demo y que sale en las capturas. Si hay correo pero no nombre, se usa lo
que va antes de la arroba, que identifica sin publicar la dirección.
"""
from __future__ import annotations

import streamlit as st

#: Los dos modos. La clave es lo que se guarda; el resto es lo que se enseña.
MODOS = {
    "facil": ("Soy nuevo en esto",
              "Te guío paso a paso y te lo explico todo en palabras normales."),
    # Sin nombrar el motor de decisión: Axel pidió el 28-12-2026 que no se sepa qué
    # herramientas hay detrás. El repaso completo tiene su propio issue; aquí simplemente no
    # se estrena una mención nueva que luego habría que ir a quitar.
    "tecnico": ("Sé de trading",
                "Te enseño los indicadores, los umbrales y las respuestas crudas del "
                "motor de decisión, sin rodeos."),
}

POR_DEFECTO = "facil"

#: En la URL, para que un recargado de página no te vuelva a preguntar.
PARAM = "modo"


def nombre_de_quien_entra() -> str | None:
    """El nombre de pila de quien inició sesión, o `None` si no hay forma de saberlo.

    Nunca devuelve el correo entero: si solo hay correo, devuelve lo de antes de la arroba.
    Y nunca lanza: un atributo que falte no puede tumbar la primera pantalla de la app.
    """
    try:
        if not getattr(st.user, "is_logged_in", False):
            return None
        for campo in ("given_name", "name"):
            valor = (getattr(st.user, campo, "") or "").strip()
            if valor:
                return valor.split()[0]
        correo = (getattr(st.user, "email", "") or "").strip()
        if "@" in correo:
            # Lo de antes de la arroba, capitalizado. Identifica sin publicar la dirección.
            return correo.split("@")[0].split(".")[0].split("+")[0].capitalize() or None
    except Exception:  # noqa: BLE001 - a propósito: esto va antes que todo lo demás
        return None
    return None


def saludo(nombre: str | None = None) -> str:
    """«Bienvenido, Axel» o «Bienvenido» a secas. Nunca «Bienvenido, None»."""
    nombre = nombre if nombre is not None else nombre_de_quien_entra()
    return f"Bienvenido, {nombre}" if nombre else "Bienvenido"


def modo_actual(estado=None) -> str | None:
    """El modo elegido, de la sesión o de la URL. `None` si todavía no se eligió."""
    estado = st.session_state if estado is None else estado
    elegido = estado.get("modo")
    if elegido in MODOS:
        return elegido
    try:
        de_la_url = st.query_params.get(PARAM)
    except Exception:  # noqa: BLE001
        return None
    return de_la_url if de_la_url in MODOS else None


def elegir(modo: str) -> None:
    """Guarda el modo. Corre como callback, así que escribe antes de que se dibuje nada."""
    if modo not in MODOS:
        return
    st.session_state["modo"] = modo
    try:
        st.query_params[PARAM] = modo
    except Exception:  # noqa: BLE001 - que no se recuerde es peor, pero no es grave
        pass


def pantalla() -> None:
    """La bienvenida entera. Se dibuja sola, sin barra lateral ni pestañas detrás.

    Un solo paso: elegir cómo quieres que te hable. Nada de un menú con seis opciones, que
    es justo lo que Axel quería evitar para alguien que entra por primera vez.
    """
    # `key` y no un <div> suelto: en Streamlit un div abierto en un `st.markdown` NO envuelve
    # lo que venga después, porque cada elemento va en su propio bloque. Al intentarlo así,
    # la pantalla salió sin título y sin tarjetas. Con `key`, Streamlit pone la clase
    # `st-key-bienvenida` en el contenedor de verdad y el CSS ya tiene a qué agarrarse.
    with st.container(key="bienvenida"):
        st.markdown(f'<div class="jt-bienvenida">{saludo()}</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="jt-bienvenida-sub">Esto lee las velas del mercado y las noticias '
            'que le pases, y te dice si conviene comprar, a qué precio salir si sale mal y '
            'a qué precio salir si sale bien.</div>', unsafe_allow_html=True)

        st.write("")
        st.markdown("**¿Cómo quieres que te lo cuente?**")
        st.caption("Lo puedes cambiar cuando quieras, desde la barra de la izquierda.")

        columnas = st.columns(len(MODOS))
        for col, (clave, (titulo, descripcion)) in zip(columnas, MODOS.items()):
            with col, st.container(border=True):
                st.markdown(f"#### {titulo}")
                st.write(descripcion)
                st.button("Empezar así", key=f"modo_{clave}", on_click=elegir, args=(clave,),
                          type="primary" if clave == POR_DEFECTO else "secondary",
                          width="stretch")


def hace_falta_elegir() -> bool:
    """Si todavía no hay modo, la app no enseña nada más."""
    return modo_actual() is None


def interruptor() -> None:
    """Cambiar de modo sin salir ni perder el análisis que haya en pantalla.

    Va en la barra lateral porque Axel lo quiere para la demo: enseñar la versión fácil y
    pasar a la técnica delante de quien sabe de trading.

    Cambia QUÉ SE ENSEÑA y nada más. El veredicto, los números y lo que se guarda en la
    bitácora son los mismos en los dos modos: si el modo cambiara algo de eso dejaría de ser
    una vista y pasaría a ser otra aplicación.
    """
    actual = modo_actual() or POR_DEFECTO
    claves = list(MODOS)
    elegido = st.segmented_control(
        "Cómo te lo cuento", claves, default=actual, key="interruptor_modo",
        # «Newbie», no «Fácil»: Axel lo pidió así el 29-12-2026, y es mejor nombre. «Fácil»
        # suena a versión capada, y quien lo elige no quiere que le digan que necesita la
        # versión fácil. «Newbie» dice de quién es, no de qué le falta.
        #
        # La CLAVE interna sigue siendo `facil`: está en las URLs que ya se compartieron y
        # en las sesiones abiertas, y cambiarla rompería las dos sin ganar nada.
        format_func=lambda k: "Newbie" if k == "facil" else "Técnico",
        help="Solo cambia lo que se enseña. La decisión y los números son los mismos.")
    if elegido and elegido != actual:
        elegir(elegido)
        # Al volver al modo de pasos se recoloca el formulario: a la primera pregunta si no
        # hay análisis, y a su resultado si lo hay. Perder un análisis por haber cambiado
        # de modo sería peor que cualquier pantalla sucia.
        if elegido != "tecnico":
            st.session_state["paso"] = 3 if "res" in st.session_state else 1
        st.rerun()
