"""La revisión de secretos tiene que detectar de verdad, no solo decir que todo está bien.

Los "secretos" de estos tests son inventados.
"""
import importlib.util
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("revisar_secretos", RAIZ / "tools" / "revisar_secretos.py")
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)


def motivo(texto: str) -> str | None:
    for patron, descripcion in rs.PATRONES:
        if patron.search(texto):
            return descripcion
    return None


@pytest.mark.parametrize("texto", [
    "OPENROUTER_API_KEY=sk-or-v1-0123456789abcdef0123456789abcdef",
    "token = ghp_0123456789abcdefghijklmnopqrstuvwxyz",
    "-----BEGIN OPENSSH PRIVATE KEY-----",
    "aws = AKIAIOSFODNN7EXAMPLE",
    "clave = " + "A" * 60,
])
def test_detecta_lo_que_parece_una_clave(texto):
    assert motivo(texto) is not None


@pytest.mark.parametrize("texto", [
    "JEV_MODEL=jev-latest",
    "Se lee con config.get_secret('JEV_API_KEY')",
    "https://api.typesafe.ai/v1/systemone",
    "cantidad = capital * riesgo / (entrada - stop)",
])
def test_no_se_queja_de_lo_normal(texto):
    assert motivo(texto) is None


@pytest.mark.parametrize("ruta,esperado", [
    (".env", True),
    (".env.produccion", True),
    (".env.example", False),
    (".streamlit/secrets.toml", True),
    ("bitacora.db", True),
    ("vps.pem", True),
    ("_plantillas/clave.txt", True),
    ("jev_cache/abc123.json", True),
    ("markets/binance.py", False),
    ("docs/PRD-fase3.md", False),
])
def test_rutas_que_nunca_se_versionan(ruta, esperado):
    prohibida = any(p.search(ruta) for p, _ in rs.RUTAS_PROHIBIDAS)
    assert prohibida is esperado


def test_el_repo_actual_esta_limpio():
    """Lo mismo que corre la CI: si esto falla, hay algo que no debe subirse."""
    assert rs.main() == 0


def test_los_nombres_de_secretos_salen_de_config():
    import config
    assert rs.nombres_de_secretos() == tuple(config.SECRET_NAMES)
