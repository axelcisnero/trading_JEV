"""Login con Google (RF1).

Lo que importa: que se cierre, no que se abra. Con el login configurado, cualquier duda
(lista vacía, correo sin verificar, cuenta ajena) termina en acceso denegado.
"""
from collections.abc import Mapping

import pytest

import auth
from conftest import SecretosFalsos, UsuarioFalso, secretos_con_login


# ---------------- La lista de correos ----------------

@pytest.mark.parametrize("crudo,esperado", [
    ("axel@gmail.com", ["axel@gmail.com"]),
    ("  Axel@Gmail.COM  ", ["axel@gmail.com"]),
    ("a@x.com,b@y.com", ["a@x.com", "b@y.com"]),
    ("a@x.com; b@y.com", ["a@x.com", "b@y.com"]),
    ("a@x.com,\nb@y.com", ["a@x.com", "b@y.com"]),
    ("a@x.com,,  ,b@y.com", ["a@x.com", "b@y.com"]),
    ("", []),
    ("   ", []),
])
def test_normalizar_la_lista(crudo, esperado):
    assert auth.normalizar(crudo) == esperado


def test_la_lista_sale_de_la_variable_de_entorno(monkeypatch):
    monkeypatch.setenv("ALLOWED_EMAILS", "Axel@Gmail.com, otro@dominio.com")
    assert auth.correos_permitidos() == ["axel@gmail.com", "otro@dominio.com"]


def test_sin_variable_la_lista_queda_vacia(monkeypatch):
    monkeypatch.setattr(auth.config, "get_setting", lambda nombre, default="": default)
    assert auth.correos_permitidos() == []


# ---------------- La decisión ----------------

PERMITIDOS = ["axel@gmail.com"]


def test_sin_sesion_se_pide_login():
    assert auth.decidir(False, "", True, PERMITIDOS) == auth.PEDIR_LOGIN


def test_el_correo_autorizado_entra():
    assert auth.decidir(True, "axel@gmail.com", True, PERMITIDOS) == auth.ENTRAR


def test_no_importan_mayusculas_ni_espacios():
    assert auth.decidir(True, "  Axel@Gmail.COM ", True, PERMITIDOS) == auth.ENTRAR


def test_otro_correo_de_google_no_entra():
    """Criterio de aceptación del PRD: con un correo que no está en la lista, acceso denegado."""
    assert auth.decidir(True, "cualquiera@gmail.com", True, PERMITIDOS) == auth.DENEGAR


def test_un_correo_parecido_no_cuela():
    for parecido in ["axel@gmail.com.attacker.com", "axel@gmail.co", "xaxel@gmail.com",
                     "axel@gmai1.com"]:
        assert auth.decidir(True, parecido, True, PERMITIDOS) == auth.DENEGAR, parecido


def test_sin_lista_no_entra_nadie():
    """Si ALLOWED_EMAILS falta o está mal escrita, se cierra en vez de abrirse."""
    assert auth.decidir(True, "axel@gmail.com", True, []) == auth.DENEGAR


def test_un_correo_sin_verificar_no_entra():
    assert auth.decidir(True, "axel@gmail.com", False, PERMITIDOS) == auth.DENEGAR


def test_sin_correo_no_entra():
    assert auth.decidir(True, "", True, PERMITIDOS) == auth.DENEGAR


# ---------------- Detectar si hay login configurado ----------------

def test_sin_secrets_no_hay_login(monkeypatch):
    """En el PC de Axel no existe secrets.toml: la app tiene que correr igual que siempre."""
    monkeypatch.setattr(auth.st, "secrets", SecretosFalsos(falla=True))
    assert auth.configurado() is False
    assert auth.sesion_valida() is True


def test_con_secrets_hay_login(monkeypatch):
    monkeypatch.setattr(auth.st, "secrets", secretos_con_login())
    assert auth.configurado() is True


def test_se_detecta_el_nombre_del_proveedor(monkeypatch):
    """El fallo que solo apareció en el servidor.

    st.secrets devuelve `AttrDict`, que es un `Mapping` pero no un `dict`. El código preguntaba
    por `dict`, no encontraba nunca el proveedor, llamaba al proveedor por defecto y el login
    reventaba. Los tests pasaban porque usaban diccionarios normales.
    """
    monkeypatch.setattr(auth.st, "secrets", secretos_con_login())
    seccion = auth.st.secrets["auth"]
    assert not isinstance(seccion["google"], dict), "el fake tiene que imitar a st.secrets"
    assert isinstance(seccion["google"], Mapping)
    assert auth.proveedor() == "google"


def test_sin_proveedor_no_se_inventa(monkeypatch):
    monkeypatch.setattr(auth.st, "secrets", SecretosFalsos({"auth": {"redirect_uri": "x"}}))
    assert auth.proveedor() is None


def test_un_proveedor_a_medias_no_vale(monkeypatch):
    """Con client_id pero sin client_secret, st.login() revienta: mejor decir que no hay login."""
    monkeypatch.setattr(auth.st, "secrets", SecretosFalsos(
        {"auth": {"redirect_uri": "x", "google": {"client_id": "y"}}}))
    assert auth.proveedor() is None
    assert auth.configurado() is False


def test_el_proveedor_unico_tambien_vale(monkeypatch):
    """Streamlit permite las claves directamente en [auth], sin subsección."""
    monkeypatch.setattr(auth.st, "secrets", SecretosFalsos(
        {"auth": {"redirect_uri": "x", "cookie_secret": "y",  # secreto-de-prueba
                  "client_id": "a", "client_secret": "b",     # secreto-de-prueba
                  "server_metadata_url": "https://accounts.google.com/.well-known/openid-configuration"}}))
    assert auth.proveedor() is None
    assert auth.configurado() is True


def test_un_auth_incompleto_con_login_obligatorio_cierra(monkeypatch):
    """Lo que pasó en el VPS: antes se veía un error sin explicación; ahora se cierra y lo dice."""
    monkeypatch.setattr(auth.st, "secrets", SecretosFalsos({"auth": {"redirect_uri": "x"}}))
    monkeypatch.setenv("REQUIRE_LOGIN", "1")
    vistas = []
    monkeypatch.setattr(auth, "pantalla_sin_login_configurado", lambda: vistas.append("cerrado"))

    assert auth.sesion_valida() is False
    assert vistas == ["cerrado"]


# ---------------- sesion_valida() de punta a punta ----------------

@pytest.fixture
def login_configurado(monkeypatch):
    monkeypatch.setattr(auth.st, "secrets", secretos_con_login())
    monkeypatch.setattr(auth, "correos_permitidos", lambda: PERMITIDOS)
    pantallas = []
    monkeypatch.setattr(auth, "pantalla_de_login", lambda: pantallas.append("login"))
    monkeypatch.setattr(auth, "pantalla_de_acceso_denegado", lambda c: pantallas.append("denegado"))
    return pantallas


def test_sin_sesion_se_ve_la_pantalla_de_login(login_configurado, monkeypatch):
    monkeypatch.setattr(auth.st, "user", UsuarioFalso(is_logged_in=False))
    assert auth.sesion_valida() is False
    assert login_configurado == ["login"]


def test_cuenta_ajena_ve_acceso_denegado(login_configurado, monkeypatch):
    monkeypatch.setattr(auth.st, "user", UsuarioFalso(
        is_logged_in=True, email="otro@gmail.com", email_verified=True))
    assert auth.sesion_valida() is False
    assert login_configurado == ["denegado"]


def test_la_cuenta_de_axel_pasa(login_configurado, monkeypatch):
    monkeypatch.setattr(auth.st, "user", UsuarioFalso(
        is_logged_in=True, email="axel@gmail.com", email_verified=True))
    assert auth.sesion_valida() is True
    assert login_configurado == []


# ---------- Los huecos que encontró la revisión del PR #10 ----------

def test_un_secrets_ilegible_no_cuenta_como_sin_login(monkeypatch):
    """Permisos mal puestos o TOML roto son un error de despliegue, no permiso para abrirse."""
    class SecretosRotos(dict):
        def __contains__(self, clave):
            raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(auth.st, "secrets", SecretosRotos())
    with pytest.raises(PermissionError):
        auth.configurado()


def test_sin_secrets_pero_obligatorio_no_se_abre(monkeypatch):
    monkeypatch.setattr(auth.st, "secrets", SecretosFalsos(falla=True))
    monkeypatch.setenv("REQUIRE_LOGIN", "1")
    vistas = []
    monkeypatch.setattr(auth, "pantalla_sin_login_configurado", lambda: vistas.append("cerrado"))

    assert auth.sesion_valida() is False
    assert vistas == ["cerrado"]


@pytest.mark.parametrize("valor,esperado", [
    ("1", True), ("true", True), ("TRUE", True), ("sí", True), ("si", True), ("yes", True),
    ("0", False), ("", False), ("no", False), ("false", False),
])
def test_require_login_se_lee_bien(monkeypatch, valor, esperado):
    monkeypatch.setenv("REQUIRE_LOGIN", valor)
    assert auth.login_obligatorio() is esperado


def test_sin_require_login_la_app_local_sigue_abierta(monkeypatch):
    monkeypatch.delenv("REQUIRE_LOGIN", raising=False)
    monkeypatch.setattr(auth.config, "get_setting", lambda n, default="": default)
    monkeypatch.setattr(auth.st, "secrets", SecretosFalsos(falla=True))
    assert auth.login_obligatorio() is False
    assert auth.sesion_valida() is True


def test_sin_email_verified_se_deniega():
    """Un atributo de seguridad que falta no puede valer por "sí"."""
    assert auth.decidir(True, "axel@gmail.com", False, PERMITIDOS) == auth.DENEGAR


def test_un_usuario_sin_atributos_no_entra(monkeypatch):
    """st.user puede no traer lo que se espera: eso tampoco puede abrir la puerta."""
    monkeypatch.setattr(auth.st, "secrets", secretos_con_login())
    monkeypatch.setattr(auth, "correos_permitidos", lambda: PERMITIDOS)
    vistas = []
    monkeypatch.setattr(auth, "pantalla_de_login", lambda: vistas.append("login"))
    monkeypatch.setattr(auth, "pantalla_de_acceso_denegado", lambda c: vistas.append("denegado"))

    monkeypatch.setattr(auth.st, "user", UsuarioFalso())          # ni is_logged_in
    assert auth.sesion_valida() is False
    assert vistas == ["login"]

    vistas.clear()
    monkeypatch.setattr(auth.st, "user", UsuarioFalso(is_logged_in=True))   # sin correo
    assert auth.sesion_valida() is False
    assert vistas == ["denegado"]

    vistas.clear()
    # correo None, que es lo que manda un proveedor que no lo entrega
    monkeypatch.setattr(auth.st, "user",
                        UsuarioFalso(is_logged_in=True, email=None, email_verified=True))
    assert auth.sesion_valida() is False
    assert vistas == ["denegado"]
