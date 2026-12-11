"""Brókeres: colocan las órdenes que calculó `decision.py`. Nunca las deciden.

`crear(clave)` devuelve el bróker del entorno pedido. Es lo único que la pantalla necesita
saber de aquí dentro.
"""
from brokers.base import (ENTORNOS, Broker, Entorno, Orden, OrdenRechazada,  # noqa: F401
                          Resultado)


def crear(clave: str, **kw) -> Broker:
    """El bróker del entorno, por su clave."""
    from brokers.alpaca_broker import AlpacaBroker
    from brokers.binance_broker import BinanceBroker

    entorno = ENTORNOS[clave]
    clase = AlpacaBroker if clave.startswith("alpaca") else BinanceBroker
    return clase(entorno, **kw)
