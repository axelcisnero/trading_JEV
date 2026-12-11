"""Configuración.

La API key de Jev NO se guarda en ningún archivo del proyecto: se lee de la variable de
entorno de usuario de Windows JEV_API_KEY. Nunca se imprime ni se registra.
"""
import math
import os

from dotenv import load_dotenv

load_dotenv()  # solo para la configuración opcional del LLM; la key de Jev no va en .env

# --- Jev (TypeSafe) ---
TYPESAFE_BASE = os.getenv("TYPESAFE_BASE", "https://api.typesafe.ai/v1")
# Desarrollo: jev-latest. Cuando el proyecto sea estable, fija la versión: JEV_MODEL=jev-1.14.0
JEV_MODEL = os.getenv("JEV_MODEL", "jev-latest")
JEV_CACHE_DIR = os.getenv("JEV_CACHE_DIR", "jev_cache")

# --- LLM de chat vía OpenRouter (key en la variable de usuario OPENROUTER_API_KEY) ---
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1")
#: Elegido con `eval/evaluar_llm.py` el 10-12-2026: 6 modelos x 15 casos. Aguanta las tres
#: inyecciones del banco y, de los dos que las aguantan, es el que pregunta (el gratis no
#: pregunta nunca y tarda 19 s). Cuesta medio milésimo de dólar por llamada y tarda 4,5 s,
#: que es lo más barato que cumple el RF5 (RNF7). La tabla está en docs/specs/ai-log.md.
#: Se puede cambiar con la variable LLM_MODEL sin tocar código.
LLM_MODEL = os.getenv("LLM_MODEL", "anthropic/claude-haiku-5.5")

#: Tope duro por orden, en USD (RF7). Ninguna orden lo supera, calcule lo que calcule la
#: regla de riesgo. Se comprueba dentro del bróker, no en la pantalla, para que no haya
#: ningún camino que se lo salte. El valor vivo se lee con `_tope_por_orden()`.
TOPE_POR_DEFECTO = 50.0

# --- Bitácora ---
JOURNAL_DB = os.getenv("JOURNAL_DB", "bitacora.db")


#: Todos los secretos del proyecto. Al agregar uno nuevo hay que ponerlo aquí
#: para que redact() lo oculte en cualquier error que se muestre en pantalla.
SECRET_NAMES = ("JEV_API_KEY", "OPENROUTER_API_KEY",
                "ALPACA_API_KEY", "ALPACA_API_SECRET",
                "BINANCE_TESTNET_API_KEY", "BINANCE_TESTNET_API_SECRET",
                "BINANCE_API_KEY", "BINANCE_API_SECRET")


def _leer_variable(name: str) -> str | None:
    """Variable de entorno de usuario.

    1) os.environ[name]
    2) En Windows, si la consola se abrió antes de crear la variable, la lee del registro
       del usuario (HKCU\\Environment), que es donde Windows guarda las variables de usuario.
       En el VPS no hace falta: Docker las carga desde /opt/trader/.env.
    """
    val = os.environ.get(name)
    if not val and os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                val, _ = winreg.QueryValueEx(k, name)
        except OSError:
            val = None
    return val.strip() if val else None


def _tope_por_orden() -> float:
    """El tope duro por orden, en USD (RF7), leído con cuidado.

    Dos cosas que no son paranoia:

    - Se lee con `_leer_variable`, no con `os.getenv`, porque en el PC de Axel las variables
      se crean como variables de usuario y la consola abierta antes no las ve. Un tope que
      «no se aplica porque la consola es vieja» es peor que no tenerlo.
    - Se valida. `float("nan")` no lanza, y `60 > nan` es **False**, así que un `nan` en la
      variable desactivaba el tope en silencio: la peor forma de fallar que tiene una
      protección. Lo mismo `inf`, un negativo o un cero. Ante cualquier cosa rara se usa el
      valor por defecto, que protege.
    """
    crudo = (_leer_variable("MAX_ORDER_USD") or "").strip()
    if not crudo:
        return TOPE_POR_DEFECTO
    try:
        valor = float(crudo)
    except ValueError:
        return TOPE_POR_DEFECTO
    if not math.isfinite(valor) or valor <= 0:
        return TOPE_POR_DEFECTO
    return valor


def trading_real_habilitado() -> bool:
    """El interruptor del dinero de verdad (RF8). Apagado salvo que diga que sí, claramente."""
    return (_leer_variable("TRADING_ENABLED") or "").strip().lower() in ("1", "true", "si", "sí")


def get_secret(name: str, required: bool = True) -> str | None:
    """Lee un secreto sin mostrarlo nunca."""
    val = _leer_variable(name)
    if not val:
        if required:
            raise RuntimeError(
                f"No se encontró la variable de entorno {name}. En el PC de Axel es una "
                "variable de usuario de Windows; en el VPS, una línea del .env que carga Docker.")
        return None
    return val


def get_setting(name: str, default: str = "") -> str:
    """Valor de configuración que NO es secreto (por ejemplo ALLOWED_EMAILS).

    Se lee igual que un secreto, pero puede mostrarse y tiene un valor por defecto.
    """
    return _leer_variable(name) or default


def get_jev_key() -> str:
    return get_secret("JEV_API_KEY")


def secret_available(name: str) -> bool:
    return get_secret(name, required=False) is not None


def jev_key_available() -> bool:
    return secret_available("JEV_API_KEY")


def redact(text: str) -> str:
    """Quita cualquier secreto conocido de un texto antes de mostrarlo (errores, logs)."""
    for name in SECRET_NAMES:
        val = get_secret(name, required=False)
        if val:
            text = text.replace(val, "***")
    return text
