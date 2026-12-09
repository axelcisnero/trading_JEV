"""Login con Google (RF1).

Lo que importa: que se cierre, no que se abra. Con el login configurado, cualquier duda
(lista vacía, correo sin verificar, cuenta ajena) termina en acceso denegado.
"""
import pytest

import auth
from conftest import SecretosFalsos, UsuarioFalso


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
    monkeypatch.setattr(auth.st, "secrets", SecretosFalsos({"auth": {"google": {}}}))
    assert auth.configurado() is True


def test_se_detecta_el_nombre_del_proveedor(monkeypatch):
    monkeypatch.setattr(auth.st, "secrets", SecretosFalsos(
        {"auth": {"redirect_uri": "https://axelicisnero.com/trade/oauth2callback",
                  "cookie_secret": "no-es-real",  # secreto-de-prueba
                  "google": {"client_id": "x"}}}))
    assert auth.proveedor() == "google"


def test_sin_proveedor_no_se_inventa(monkeypatch):
    monkeypatch.setattr(auth.st, "secrets", SecretosFalsos({"auth": {"redirect_uri": "x"}}))
    assert auth.proveedor() is None


# ---------------- sesion_valida() de punta a punta ----------------

@pytest.fixture
def login_configurado(monkeypatch):
    monkeypatch.setattr(auth.st, "secrets", SecretosFalsos({"auth": {"google": {}}}))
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
