"""El servidor MCP de datos de mercado (RF10).

La prueba que más importa no es que las tools respondan, sino que **no exista ninguna que
envíe órdenes**. Un modelo conectado a esto puede mirar el mercado y nada más, y eso tiene
que seguir siendo verdad cuando alguien añada tools el mes que viene.
"""
import asyncio
import json

import pytest

import mcp_trading
from conftest import velas_sinteticas

REGLAS = {"base": "BTC", "quote": "USDT", "step_size": "0.00001",
          "tick_size": "0.01", "min_qty": "0.00001", "min_notional": "5"}


class MercadoFalso:
    nombre = "Binance"
    tipo_activo = "cripto"

    def __init__(self, cierra=False, abierto=True):
        self._cierra, self._abierto = cierra, abierto

    def get_candles(self, symbol, timeframe="4h", limit=300):
        return velas_sinteticas(300)

    def get_rules(self, symbol):
        return REGLAS

    def estado_mercado(self):
        return (self._abierto, "aviso de prueba") if self._cierra else None


@pytest.fixture
def mercado(monkeypatch):
    falso = MercadoFalso()
    monkeypatch.setattr("mcp_trading.fuente", lambda nombre: falso)
    return falso


def llamar(nombre: str, **argumentos) -> dict:
    """Llama a una tool como lo haría un cliente MCP y devuelve su JSON."""
    res = asyncio.run(mcp_trading.servidor.call_tool(nombre, argumentos))
    assert not getattr(res, "isError", False), f"la tool {nombre} devolvió error: {res}"
    if getattr(res, "structuredContent", None):
        return res.structuredContent
    return json.loads(res.content[0].text)


def nombres_de_tools() -> list[str]:
    return [t.name for t in asyncio.run(mcp_trading.servidor.list_tools())]


# ---------------- Lo que el servidor NO puede hacer ----------------

def test_el_servidor_es_de_solo_lectura():
    """Si alguien añade una tool que opere, este test tiene que caerse."""
    prohibidas = ("order", "orden", "buy", "comprar", "sell", "vender", "place", "cancel",
                  "execute", "ejecutar", "withdraw", "retirar", "transfer", "trade")
    for nombre in nombres_de_tools():
        assert not any(p in nombre.lower() for p in prohibidas), (
            f"«{nombre}» suena a una tool que opera. Este servidor es de solo lectura: "
            f"las órdenes van por brokers/, con Axel confirmando.")


def test_la_lista_de_tools_es_exactamente_esta():
    """Cerrada a propósito: añadir una tool obliga a pasar por aquí y pensarlo."""
    assert sorted(nombres_de_tools()) == [
        "get_candles", "get_indicators", "get_market_rules", "get_market_status",
        "list_timeframes"]


def test_las_instrucciones_le_dicen_al_modelo_lo_que_no_puede_hacer():
    texto = mcp_trading.servidor.instructions.lower()
    assert "no puedes colocar" in texto
    assert "no tiene ninguna herramienta" in texto


def test_ninguna_tool_recibe_cantidades_ni_precios():
    """Un servidor de lectura no necesita saber cuánto quieres comprar."""
    sospechosas = ("qty", "quantity", "cantidad", "amount", "price", "precio", "capital")
    for tool in asyncio.run(mcp_trading.servidor.list_tools()):
        campos = (tool.input_schema or {}).get("properties", {})
        for campo in campos:
            assert not any(s in campo.lower() for s in sospechosas), (
                f"{tool.name} recibe «{campo}»")


# ---------------- Que respondan ----------------

def test_get_candles_devuelve_velas(mercado):
    r = llamar("get_candles", symbol="BTCUSDT", timeframe="4h", limit=5)
    assert r["activo"] == "BTCUSDT"
    assert len(r["velas"]) == 5
    assert set(r["velas"][0]) == {"tiempo", "apertura", "maximo", "minimo", "cierre", "volumen"}


def test_get_candles_tiene_un_tope(mercado):
    """Mandarle 300 velas a un modelo cuesta dinero y lo despista."""
    r = llamar("get_candles", symbol="BTCUSDT", limit=999)
    assert len(r["velas"]) == mcp_trading.MAXIMO_VELAS


def test_las_velas_vienen_en_orden(mercado):
    r = llamar("get_candles", symbol="BTCUSDT", limit=10)
    tiempos = [v["tiempo"] for v in r["velas"]]
    assert tiempos == sorted(tiempos)


def test_get_indicators_devuelve_los_mismos_numeros_que_la_decision(mercado):
    import indicators
    r = llamar("get_indicators", symbol="BTCUSDT", timeframe="4h")
    esperado = indicators.summarize(velas_sinteticas(300))
    assert r["indicadores"]["rsi14"] == esperado["rsi14"]
    assert r["indicadores"]["precio"] == esperado["precio"]


def test_get_market_rules_devuelve_las_reglas(mercado):
    r = llamar("get_market_rules", symbol="BTCUSDT")
    assert r["reglas"] == REGLAS


def test_get_market_status_en_cripto_dice_que_no_cierra(mercado):
    r = llamar("get_market_status", symbol="BTCUSDT")
    assert r["cierra_alguna_vez"] is False
    assert r["abierto"] is True


def test_get_market_status_en_acciones_dice_el_horario(monkeypatch):
    monkeypatch.setattr("mcp_trading.fuente",
                        lambda nombre: MercadoFalso(cierra=True, abierto=False))
    r = llamar("get_market_status", symbol="AAPL")
    assert r["cierra_alguna_vez"] is True
    assert r["abierto"] is False


def test_list_timeframes_da_las_seis():
    r = llamar("list_timeframes")
    assert [t["clave"] for t in r["temporalidades"]] == ["15m", "1h", "4h", "1d", "1w", "1M"]


# ---------------- A qué fuente va cada símbolo ----------------

@pytest.mark.parametrize("simbolo,esperada", [
    ("BTCUSDT", "binance"), ("ethusdt", "binance"), ("SOLUSDC", "binance"),
    ("AAPL", "alpaca"), ("NVDA", "alpaca"), ("SPY", "alpaca"),
])
def test_se_adivina_la_fuente_por_el_simbolo(simbolo, esperada):
    assert mcp_trading._fuente_de(simbolo) == esperada


def test_se_puede_decir_la_fuente_a_mano(monkeypatch):
    pedidas = []
    monkeypatch.setattr("mcp_trading.fuente",
                        lambda nombre: pedidas.append(nombre) or MercadoFalso())
    llamar("get_market_rules", symbol="AAPL", source="binance")
    assert pedidas == ["binance"], "lo que se dice a mano manda sobre la suposición"
