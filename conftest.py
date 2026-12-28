"""Fixtures compartidas de los tests.

Estar en la raíz hace que pytest pueda importar los módulos del proyecto
(`decision`, `indicators`, `markets`) sin instalar nada.
"""
import socket
import urllib.request

import numpy as np
import pandas as pd
import pytest
import requests
from streamlit.errors import StreamlitSecretNotFoundError
from streamlit.runtime.secrets import AttrDict


class RedProhibida(BaseException):
    """Hereda de BaseException a propósito.

    La app envuelve las llamadas al mercado en `except Exception` para enseñar un mensaje
    amable, así que un aviso normal se lo tragaba y el test pasaba igual: el guardia existía
    y no guardaba nada. De BaseException no lo salva nadie.
    """


@pytest.fixture(autouse=True)
def sin_asistente(monkeypatch):
    """El asistente de texto, apagado salvo que un test lo encienda a propósito.

    Hace falta desde que `LLM_MODEL` tiene un valor por defecto: en el PC de Axel hay clave de
    OpenRouter, así que sin esto media suite cambiaría de camino según la máquina, y en la CI
    (sin clave) pasaría por otro sitio distinto. Un test que pasa por un motivo en un sitio y
    por otro en otro no prueba nada.

    `sin_red` ya impide que salga una llamada de verdad, pero eso es la red de seguridad; esto
    es que los tests digan qué están probando.
    """
    import llm

    monkeypatch.setattr(llm, "available", lambda: False)


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    """Ningún test sale a internet. Se corta aquí, para toda la suite.

    Antes esto era solo una promesa escrita en la cabecera de los archivos, y se incumplía sin
    que nadie se enterara: en el PC de Axel las llamadas reales funcionaban, y en la CI pasaban
    por el camino del error, verdes por el motivo equivocado. Una prueba suelta tampoco bastaba,
    porque solo vigila el camino que ella misma recorre.

    Si un test necesita una API, se simula su `_get`. Las llamadas de verdad van en una
    comprobación aparte, no en la suite.
    """
    def bloquear(*args, **kwargs):
        destino = args[0] if args else kwargs.get("url", "")
        raise RedProhibida(
            f"Un test intentó salir a internet: {destino}\n"
            f"Simula el `_get` de esa fuente (mira la fixture `app` en tests/test_app.py).")

    for objetivo, nombre in ((requests, "get"), (requests, "post"),
                             (requests.Session, "request"),
                             (urllib.request, "urlopen")):
        monkeypatch.setattr(objetivo, nombre, bloquear)

    # Y por debajo, en el socket: asi queda cubierta cualquier librería, no solo `requests`.
    # El cliente de OpenRouter que llega en E4 usa httpx, que no pasa por nada de lo de arriba.
    real_getaddrinfo = socket.getaddrinfo

    def resolver(host, *args, **kwargs):
        if host in ("localhost", "127.0.0.1", "::1", None):
            return real_getaddrinfo(host, *args, **kwargs)
        raise RedProhibida(f"Un test intentó resolver un host de internet: {host}")

    monkeypatch.setattr(socket, "getaddrinfo", resolver)


@pytest.fixture(autouse=True)
def sin_cftc(monkeypatch):
    """Ninguna prueba consulta la CFTC de verdad, igual que con el mercado y Jev.

    Por defecto responde «este activo no tiene informe», que es el caso de la mayoría. La
    prueba que quiera un dato concreto parchea `cftc._pedir` ella misma.
    """
    import cftc
    cftc.limpiar_cache()
    monkeypatch.setattr(cftc, "_pedir", lambda contrato: None)
    yield
    cftc.limpiar_cache()


@pytest.fixture
def answers_compra() -> dict:
    """Respuestas de Jev que cumplen todas las reglas del perfil Normal."""
    return {
        "direccion": {"choice": "long", "confidence": 0.82,
                      "probabilities": {"long": 0.75, "short": 0.15, "no_operar": 0.10}},
        "fuerza_tendencia": {"score": 3.2},
        "noticia_negativa": {"noul": 0.10},
        "sentimiento_favorable": {"noul": 0.70},
        "sobreextendido": {"noul": 0.30},
    }


@pytest.fixture
def indicadores() -> dict:
    """Lo mínimo que decision.py mira del resumen de mercado."""
    return {"precio": 100.0, "atr14": 2.0, "rsi14": 55.0}


@pytest.fixture
def filtros() -> dict:
    """Reglas tipo BTCUSDT, con las claves de markets.base.REGLAS_CLAVES."""
    return {"base": "BTC", "quote": "USDT", "step_size": "0.00001",
            "tick_size": "0.01", "min_qty": "0.00001", "min_notional": "5"}


def velas_sinteticas(n: int = 300, inicio: float = 100.0, paso: float = 0.5,
                     semilla: int = 7, freq: str = "4h", recientes: bool = False) -> pd.DataFrame:
    """DataFrame OHLCV con una tendencia alcista y algo de ruido, como el de get_candles.

    Por defecto el eje es una fecha fija, para que los tests den siempre lo mismo. Con
    `recientes=True` la última vela cierra ahora, que es lo que devuelve un mercado de verdad:
    hace falta en cuanto algo mira la antigüedad de los datos, como el Gestor de riesgo.
    """
    rng = np.random.default_rng(semilla)
    close = inicio + np.arange(n) * paso + rng.normal(0, 0.3, n)
    open_ = np.concatenate([[inicio], close[:-1]])
    high = np.maximum(open_, close) + rng.uniform(0.1, 0.8, n)
    low = np.minimum(open_, close) - rng.uniform(0.1, 0.8, n)
    fin = pd.Timestamp.utcnow().tz_localize(None) if recientes else None
    idx = (pd.date_range(end=fin, periods=n, freq=freq, name="time") if fin is not None
           else pd.date_range("2026-01-01", periods=n, freq=freq, name="time"))
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close,
                         "volume": rng.uniform(50, 150, n)}, index=idx)


@pytest.fixture
def velas() -> pd.DataFrame:
    return velas_sinteticas()


class SecretosFalsos(dict):
    """st.secrets de mentira.

    Con falla=True imita el PC de Axel: lanza la MISMA excepción que Streamlit cuando no hay
    secrets.toml. Importa que sea esa y no otra: `auth.configurado()` solo se traga "no existe
    el archivo"; cualquier otro error (permisos, TOML roto) tiene que subir y romper la app.

    Las secciones se envuelven en `AttrDict`, que es lo que st.secrets devuelve de verdad. No es
    un detalle: `AttrDict` es un `Mapping` pero **no** un `dict`, y por usar diccionarios normales
    aquí, unos tests en verde taparon un fallo que solo apareció en el servidor.
    """

    def __init__(self, datos=None, falla=False):
        super().__init__({k: AttrDict(v) if isinstance(v, dict) else v
                          for k, v in (datos or {}).items()})
        self.falla = falla

    def __contains__(self, clave):
        if self.falla:
            raise StreamlitSecretNotFoundError("No secrets found")
        return super().__contains__(clave)

    def __getitem__(self, clave):
        if self.falla:
            raise StreamlitSecretNotFoundError("No secrets found")
        return super().__getitem__(clave)


class UsuarioFalso:
    """st.user de mentira: is_logged_in, email, email_verified."""

    def __init__(self, **campos):
        self.__dict__.update(campos)


#: Un secrets.toml como el del VPS: con todo lo que Streamlit exige para poder hablar con Google.
LOGIN_COMPLETO = {"auth": {
    "redirect_uri": "https://axelicisnero.com/trade/oauth2callback",
    "cookie_secret": "una-cadena-cualquiera",  # secreto-de-prueba
    "google": {"client_id": "123.apps.googleusercontent.com",   # secreto-de-prueba
               "client_secret": "no-es-real",                   # secreto-de-prueba
               "server_metadata_url":
                   "https://accounts.google.com/.well-known/openid-configuration"}}}


def secretos_con_login():
    """st.secrets de un servidor con el login bien puesto."""
    return SecretosFalsos(LOGIN_COMPLETO)
