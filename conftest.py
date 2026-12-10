"""Fixtures compartidas de los tests.

Estar en la raíz hace que pytest pueda importar los módulos del proyecto
(`decision`, `indicators`, `markets`) sin instalar nada.
"""
import numpy as np
import pandas as pd
import pytest
from streamlit.errors import StreamlitSecretNotFoundError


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
                     semilla: int = 7) -> pd.DataFrame:
    """DataFrame OHLCV con una tendencia alcista y algo de ruido, como el de get_candles."""
    rng = np.random.default_rng(semilla)
    close = inicio + np.arange(n) * paso + rng.normal(0, 0.3, n)
    open_ = np.concatenate([[inicio], close[:-1]])
    high = np.maximum(open_, close) + rng.uniform(0.1, 0.8, n)
    low = np.minimum(open_, close) - rng.uniform(0.1, 0.8, n)
    idx = pd.date_range("2026-01-01", periods=n, freq="4h", name="time")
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
    """

    def __init__(self, datos=None, falla=False):
        super().__init__(datos or {})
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
