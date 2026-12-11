"""Configuración.

La API key de Jev NO se guarda en ningún archivo del proyecto: se lee de la variable de
entorno de usuario de Windows JEV_API_KEY. Nunca se imprime ni se registra.
"""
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

# --- Bitácora ---
JOURNAL_DB = os.getenv("JOURNAL_DB", "bitacora.db")


#: Todos los secretos del proyecto. Al agregar uno nuevo hay que ponerlo aquí
#: para que redact() lo oculte en cualquier error que se muestre en pantalla.
#: Tope duro por orden, en USD (RF7). Ninguna orden lo supera, calcule lo que calcule la
#: regla de riesgo. Se comprueba dentro del bróker, no en la pantalla, para que no haya
#: ningún camino que se lo salte.
MAX_ORDER_USD = float(os.getenv("MAX_ORDER_USD", "50"))

#: Interruptor general del dinero de verdad (RF8). Apagado por defecto: testnet primero.
TRADING_ENABLED = os.getenv("TRADING_ENABLED", "").strip().lower() in ("1", "true", "si", "sí")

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
