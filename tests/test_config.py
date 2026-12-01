"""Secretos: que se lean bien, que nunca se filtren y que el aviso sea claro si faltan.

Estos tests usan nombres de variables inventados. Nunca leen ni imprimen una clave real.
"""
import pytest

import config

FICTICIA = "SECRETO_DE_PRUEBA_JEV_TRADER"


def test_todos_los_secretos_del_proyecto_estan_declarados():
    """Si se agrega una clave nueva y no está aquí, redact() no la ocultaría."""
    esperados = {"JEV_API_KEY", "OPENROUTER_API_KEY", "ALPACA_API_KEY", "ALPACA_API_SECRET",
                 "BINANCE_TESTNET_API_KEY", "BINANCE_TESTNET_API_SECRET",
                 "BINANCE_API_KEY", "BINANCE_API_SECRET"}
    assert esperados == set(config.SECRET_NAMES)


def test_lee_la_variable_de_entorno_y_le_quita_los_espacios(monkeypatch):
    monkeypatch.setenv(FICTICIA, "  valor-con-espacios  ")
    assert config.get_secret(FICTICIA) == "valor-con-espacios"


def test_si_falta_y_es_obligatorio_avisa_con_el_nombre(monkeypatch):
    monkeypatch.delenv(FICTICIA, raising=False)
    with pytest.raises(RuntimeError) as e:
        config.get_secret(FICTICIA)
    assert FICTICIA in str(e.value)


def test_si_falta_y_es_opcional_devuelve_none(monkeypatch):
    monkeypatch.delenv(FICTICIA, raising=False)
    assert config.get_secret(FICTICIA, required=False) is None
    assert config.secret_available(FICTICIA) is False


def test_redact_tapa_el_secreto_en_un_mensaje_de_error(monkeypatch):
    monkeypatch.setattr(config, "SECRET_NAMES", (FICTICIA,))
    monkeypatch.setenv(FICTICIA, "abc123-super-secreto")
    texto = config.redact("La API respondió 401 con la clave abc123-super-secreto")
    assert "abc123-super-secreto" not in texto
    assert "***" in texto


def test_redact_no_se_cae_si_no_hay_ningun_secreto(monkeypatch):
    monkeypatch.setattr(config, "SECRET_NAMES", (FICTICIA,))
    monkeypatch.delenv(FICTICIA, raising=False)
    assert config.redact("mensaje limpio") == "mensaje limpio"
