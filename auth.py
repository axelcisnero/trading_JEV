"""Login con Google (RF1). Solo entran los correos de `ALLOWED_EMAILS`.

En el PC de Axel no hay nada que configurar: si no existe la sección `[auth]` en
`.streamlit/secrets.toml`, la app corre sin login, igual que siempre. El login existe para el
VPS, donde la app está publicada en internet.

Tres decisiones a propósito:

- **Se cierra, no se abre.** Si el login está configurado y `ALLOWED_EMAILS` está vacía o mal
  escrita, no entra nadie. Es preferible quedarse fuera uno mismo a dejar entrar a cualquiera.
- **Nada se carga antes de la sesión.** `app.py` llama a `sesion_valida()` antes de leer el
  mercado o llamar a una API, así que un correo no autorizado no dispara ni una petición.
- **Donde el login es obligatorio, su ausencia es un error, no un permiso.** El contenedor trae
  `REQUIRE_LOGIN=1`: si ahí no se puede leer el login, la app se niega a arrancar en vez de
  publicarse abierta. Sin esto, un `secrets.toml` ausente o ilegible dejaba la app en internet
  sin puerta y en silencio.
"""
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

import config

#: Qué hacer con quien está al otro lado.
ENTRAR, PEDIR_LOGIN, DENEGAR = "entrar", "login", "denegado"


# ---------------- Decisión (sin Streamlit, para poder probarla) ----------------

def normalizar(correos: str) -> list[str]:
    """"a@x.com, B@y.com; c@z.com" -> ["a@x.com", "b@y.com", "c@z.com"]"""
    crudo = correos.replace(";", ",").replace("\n", ",")
    return [c.strip().lower() for c in crudo.split(",") if c.strip()]


def decidir(sesion_iniciada: bool, correo: str, correo_verificado: bool,
            permitidos: list[str]) -> str:
    """Qué corresponde hacer, sin tocar la pantalla."""
    if not sesion_iniciada:
        return PEDIR_LOGIN
    if not permitidos:
        return DENEGAR          # sin lista no entra nadie
    if not correo or not correo_verificado:
        return DENEGAR
    return ENTRAR if correo.strip().lower() in permitidos else DENEGAR


# ---------------- Lectura del entorno ----------------

def correos_permitidos() -> list[str]:
    return normalizar(config.get_setting("ALLOWED_EMAILS"))


def login_obligatorio() -> bool:
    """¿Esta instalación tiene que exigir login? En el contenedor sí (REQUIRE_LOGIN=1)."""
    return config.get_setting("REQUIRE_LOGIN", "0").strip().lower() in ("1", "true", "si", "sí", "yes")


def configurado() -> bool:
    """¿Hay login de Google configurado? En el PC de Axel, no.

    Solo "no existe el archivo" cuenta como "no hay login". Un secrets.toml sin permisos de
    lectura o con el TOML roto NO se traga: esa excepción sube y rompe la app a propósito,
    porque es un error de despliegue, no una invitación a abrirse.
    """
    try:
        return "auth" in st.secrets
    except (StreamlitSecretNotFoundError, FileNotFoundError):
        return False


def proveedor() -> str | None:
    """Nombre del proveedor de `[auth.<nombre>]`, p. ej. "google"."""
    try:
        seccion = st.secrets["auth"]
    except Exception:
        return None
    for nombre in seccion:
        if isinstance(seccion[nombre], dict):
            return nombre
    return None


def _datos_de_la_sesion() -> tuple[bool, str, bool]:
    iniciada = bool(getattr(st.user, "is_logged_in", False))
    correo = (getattr(st.user, "email", "") or "").strip().lower()
    # Google siempre manda email_verified. Si no viene, se deniega: un atributo de seguridad
    # que falta no puede valer por "sí". Si eso dejara fuera a todos, se ve al probar, no en
    # producción con la puerta abierta.
    verificado = bool(getattr(st.user, "email_verified", False))
    return iniciada, correo, verificado


# ---------------- Pantallas ----------------

def _entrar():
    p = proveedor()
    st.login(p) if p else st.login()


def pantalla_de_login():
    st.title("Jev Trader")
    st.write("Esta aplicación es privada. Inicia sesión con tu cuenta de Google para entrar.")
    st.button("Entrar con Google", type="primary", on_click=_entrar)
    st.caption("Solo pueden entrar las cuentas autorizadas por Axel.")


def pantalla_sin_login_configurado():
    st.title("Jev Trader")
    st.error("Esta instalación exige login y no encuentro la configuración de Google.")
    st.write("La app no se abre sin puerta. Revisa `secrets.toml` en el servidor: la sección "
             "`[auth]`, el archivo montado y que el contenedor pueda leerlo. Los pasos están en "
             "`deploy.md`.")


def pantalla_de_acceso_denegado(correo: str):
    st.title("Acceso denegado")
    st.error(f"La cuenta **{correo or 'que usaste'}** no tiene acceso a esta aplicación.")
    st.write("Si crees que es un error, habla con Axel. Puedes cerrar la sesión y probar con "
             "otra cuenta.")
    st.button("Cerrar sesión", on_click=st.logout)


# ---------------- Lo que usa app.py ----------------

def sesion_valida() -> bool:
    """True si se puede seguir. Si no, deja la pantalla que toca y hay que parar la app."""
    if not configurado():
        if login_obligatorio():
            # Falta el login donde es obligatorio: se cierra, nunca se abre.
            pantalla_sin_login_configurado()
            return False
        return True                      # PC de Axel: sin login

    qué_hacer = decidir(*_datos_de_la_sesion(), correos_permitidos())
    if qué_hacer == ENTRAR:
        return True
    if qué_hacer == PEDIR_LOGIN:
        pantalla_de_login()
    else:
        pantalla_de_acceso_denegado(_datos_de_la_sesion()[1])
    return False


def barra_de_sesion():
    """Quién está dentro y el botón de salir. Va en la barra lateral."""
    if not configurado():
        return
    correo = _datos_de_la_sesion()[1]
    st.caption(f"Sesión de **{correo}**")
    st.button("Cerrar sesión", on_click=st.logout, width="stretch")
