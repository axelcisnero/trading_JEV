"""Servidor MCP de **solo lectura** con datos de mercado (RF10).

Lo usa el Analista de contexto para mirar el mercado por su cuenta, en vez de recibir los
números pegados dentro del prompt. La diferencia importa: si los números van en el texto, el
modelo puede "recordarlos" mal o confundirlos con lo que pegó Axel. Pidiéndolos a una tool,
vienen del mismo código que usa la decisión.

**Aquí no hay ninguna tool que envíe órdenes, y no la va a haber.** No es un olvido que luego
se completa: es el límite del servidor. Un modelo conectado a esto puede mirar el mercado y
nada más. Las órdenes las coloca `brokers/`, que no pasa por aquí, y siempre con Axel
confirmando (RF8).

Tampoco lee claves ni toca la bitácora: solo velas, indicadores y reglas del activo.

Para arrancarlo:

    python mcp_trading.py
"""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

import indicators
from markets import TEMPORALIDADES, fuente

#: Cuántas velas devuelve como mucho una llamada. Un modelo no necesita 300 velas en el
#: contexto, y mandárselas cuesta dinero y lo despista.
MAXIMO_VELAS = 60

servidor = MCPServer(
    name="jev-trading-datos",
    title="Datos de mercado de Jev Trader",
    instructions=(
        "Datos de mercado de solo lectura para analizar un activo. Puedes mirar velas, "
        "indicadores y las reglas del activo. NO puedes colocar, modificar ni cancelar "
        "órdenes: este servidor no tiene ninguna herramienta para eso. Los montos y los "
        "niveles de una operación los calcula el código de la aplicación, no tú."),
)


def _fuente_de(symbol: str) -> str:
    """Cripto o acción, por cómo se escribe el símbolo.

    Es una suposición, no un dato: los pares de Binance terminan en la moneda de cotización.
    Quien sepa cuál es puede decirlo con `source`.
    """
    s = symbol.upper().strip()
    return "binance" if s.endswith(("USDT", "USDC", "BTC", "ETH", "BUSD")) else "alpaca"


def _mercado(symbol: str, source: str | None):
    return fuente(source or _fuente_de(symbol))


@servidor.tool(
    description="Velas OHLCV recientes de un activo. La más reciente va al final.")
def get_candles(symbol: str, timeframe: str = "4h", limit: int = 30,
                source: str | None = None) -> dict[str, Any]:
    """Velas de `symbol`.

    `timeframe` es una de: 15m, 1h, 4h, 1d, 1w, 1M.
    `source` es "binance" o "alpaca"; si no se dice, se deduce del símbolo.
    """
    m = _mercado(symbol, source)
    df = m.get_candles(symbol, timeframe).tail(max(1, min(limit, MAXIMO_VELAS)))
    return {
        "activo": symbol.upper(),
        "fuente": m.nombre,
        "temporalidad": timeframe,
        "velas": [
            {"tiempo": t.isoformat(), "apertura": float(f.open), "maximo": float(f.high),
             "minimo": float(f.low), "cierre": float(f.close), "volumen": float(f.volume)}
            for t, f in df.iterrows()
        ],
    }


@servidor.tool(
    description="Indicadores técnicos ya calculados: RSI, EMAs, ATR, MACD y la variación "
                "reciente. Son los mismos números que usa la decisión.")
def get_indicators(symbol: str, timeframe: str = "4h",
                   source: str | None = None) -> dict[str, Any]:
    m = _mercado(symbol, source)
    resumen = indicators.summarize(m.get_candles(symbol, timeframe))
    return {"activo": symbol.upper(), "fuente": m.nombre, "temporalidad": timeframe,
            "indicadores": resumen}


@servidor.tool(
    description="Reglas del activo: incremento de precio y de cantidad, mínimos. Sirven para "
                "entender por qué una cantidad se redondea, no para calcularla.")
def get_market_rules(symbol: str, source: str | None = None) -> dict[str, Any]:
    m = _mercado(symbol, source)
    return {"activo": symbol.upper(), "fuente": m.nombre, "reglas": m.get_rules(symbol)}


@servidor.tool(
    description="Si el mercado del activo está abierto ahora, y desde cuándo son los datos. "
                "Cripto no cierra; las acciones sí.")
def get_market_status(symbol: str, source: str | None = None) -> dict[str, Any]:
    m = _mercado(symbol, source)
    estado = m.estado_mercado()
    if estado is None:
        return {"activo": symbol.upper(), "fuente": m.nombre, "cierra_alguna_vez": False,
                "abierto": True, "aviso": "Este mercado opera todos los días, a toda hora."}
    abierto, aviso = estado
    return {"activo": symbol.upper(), "fuente": m.nombre, "cierra_alguna_vez": True,
            "abierto": abierto, "aviso": aviso}


@servidor.tool(
    description="Las temporalidades que se pueden pedir, con su nombre en español.")
def list_timeframes() -> dict[str, Any]:
    return {"temporalidades": [{"clave": t.clave, "nombre": t.etiqueta, "minutos": t.minutos}
                               for t in TEMPORALIDADES.values()]}


if __name__ == "__main__":
    servidor.run()
