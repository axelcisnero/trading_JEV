"""Interfaz común de los brókeres y las protecciones que ninguno puede saltarse.

Arriba de esta capa nadie sabe si la orden va a Binance o a Alpaca. Pero, a diferencia de
`markets/`, aquí un error cuesta dinero, así que esta capa hace algo más que traducir:

**Las protecciones viven en `Broker.place_entry`, no en la pantalla.** `place_entry` es
concreto y no se sobrescribe; lo que cada bróker implementa es `_enviar_entrada`. Así no hay
ningún camino —ni una pantalla con un fallo, ni un bróker nuevo, ni un test— por el que una
orden llegue a una API sin haber pasado por `_comprobar`.

Lo que se comprueba, en orden:

1. Que el entorno real esté habilitado (`TRADING_ENABLED`), que por defecto es `false`.
2. Que la orden no supere `MAX_ORDER_USD` (RF7).
3. Que los números sean coherentes: cantidad y precio positivos, y el stop por debajo de la
   entrada en una compra. Un stop por encima convierte la "pérdida máxima" en otra cosa.

Ninguno de estos números lo decide un modelo: salen de `decision.py`.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import config


class OrdenRechazada(Exception):
    """La orden no se envía. El mensaje se le enseña a Axel tal cual."""


@dataclass(frozen=True)
class Entorno:
    """Dónde van las órdenes. El de verdad se pinta en rojo en toda la pantalla."""
    clave: str
    etiqueta: str
    es_real: bool
    base_url: str
    claves: tuple[str, str]      # nombres de los secretos, nunca sus valores

    @property
    def disponible(self) -> bool:
        return all(config.secret_available(n) for n in self.claves)


ENTORNOS: dict[str, Entorno] = {
    e.clave: e for e in (
        Entorno("binance_testnet", "Binance Testnet — dinero de mentira", False,
                "https://testnet.binance.vision/api",
                ("BINANCE_TESTNET_API_KEY", "BINANCE_TESTNET_API_SECRET")),
        Entorno("alpaca_paper", "Alpaca Paper — dinero de mentira", False,
                "https://paper-api.alpaca.markets",
                ("ALPACA_API_KEY", "ALPACA_API_SECRET")),
        Entorno("binance_real", "Binance REAL — dinero de verdad", True,
                "https://api.binance.com/api",
                ("BINANCE_API_KEY", "BINANCE_API_SECRET")),
    )
}


@dataclass(frozen=True)
class Orden:
    """Lo que se manda. Sale entero de `decision.py`."""
    simbolo: str
    lado: str                    # "COMPRAR" | "VENDER"
    cantidad: float
    precio: float                # límite de entrada
    stop: float
    stop_limite: float
    take_profit: float
    notional: float
    cliente_id: str = ""         # idempotencia: el mismo id no se ejecuta dos veces

    @classmethod
    def desde_decision(cls, simbolo: str, d: dict, cliente_id: str = "") -> "Orden":
        return cls(simbolo=simbolo, lado="COMPRAR", cantidad=d["cantidad"],
                   precio=d["entrada"], stop=d["stop"],
                   stop_limite=d.get("stop_limite", d["stop"]),
                   take_profit=d["take_profit"], notional=d["notional"],
                   cliente_id=cliente_id)


@dataclass
class Resultado:
    """Qué contestó el bróker. `crudo` se guarda en la bitácora para poder auditar."""
    ok: bool
    id_broker: str = ""
    estado: str = ""
    mensaje: str = ""
    crudo: dict[str, Any] = field(default_factory=dict)


class Broker(ABC):
    """Un sitio donde colocar órdenes.

    `place_entry` NO se sobrescribe: es la puerta donde se comprueban los topes.
    """

    def __init__(self, entorno: Entorno, *, max_order_usd: float | None = None,
                 trading_enabled: bool | None = None):
        self.entorno = entorno
        self.max_order_usd = (config.MAX_ORDER_USD if max_order_usd is None
                              else float(max_order_usd))
        self.trading_enabled = (config.TRADING_ENABLED if trading_enabled is None
                                else bool(trading_enabled))

    # ---- la puerta ----

    def place_entry(self, orden: Orden) -> Resultado:
        """Coloca la entrada. Pasa SIEMPRE por `_comprobar`."""
        self._comprobar(orden)
        return self._enviar_entrada(orden)

    def place_exits(self, orden: Orden) -> Resultado:
        """Coloca las dos salidas (OCO o bracket). También se comprueba.

        Vender lo que ya se tiene no arriesga dinero nuevo, pero una cantidad absurda aquí
        deja la posición sin proteger, así que se revisa igual.
        """
        self._comprobar(orden)
        return self._enviar_salidas(orden)

    def _comprobar(self, orden: Orden) -> None:
        e = self.entorno
        if e.es_real and not self.trading_enabled:
            raise OrdenRechazada(
                "Las órdenes con dinero real están apagadas. Se encienden poniendo "
                "TRADING_ENABLED=true, y solo después de que testnet funcione.")
        if not e.disponible:
            faltan = [n for n in e.claves if not config.secret_available(n)]
            raise OrdenRechazada(
                f"Faltan las claves de {e.etiqueta.split('—')[0].strip()}: "
                f"{', '.join(faltan)}. Están explicadas en la pestaña de Ayuda.")
        if orden.cantidad <= 0 or orden.precio <= 0:
            raise OrdenRechazada("La cantidad y el precio tienen que ser mayores que cero.")
        if orden.lado == "COMPRAR" and orden.stop >= orden.precio:
            raise OrdenRechazada(
                f"El stop ({orden.stop}) no puede estar en o por encima de la entrada "
                f"({orden.precio}) en una compra: no protegería nada.")
        if orden.notional > self.max_order_usd:
            raise OrdenRechazada(
                f"La orden son {orden.notional:.2f} USD y el tope por orden está en "
                f"{self.max_order_usd:.2f} USD. Baja el dinero o sube el tope "
                f"(MAX_ORDER_USD) si sabes lo que haces.")
        self._comprobar_propio(orden)

    def _comprobar_propio(self, orden: Orden) -> None:
        """Lo que solo sabe un bróker concreto. Por defecto, nada."""

    def revisar(self, orden: Orden) -> str | None:
        """Por qué no se podría mandar, sin mandar nada.

        Existe para que la pantalla pueda decirlo ANTES de ofrecer el botón: enterarse de
        que la orden no se puede poner después de confirmarla es la peor forma de enterarse.
        """
        try:
            self._comprobar(orden)
        except OrdenRechazada as e:
            return str(e)
        return None

    # ---- lo que implementa cada bróker ----

    @abstractmethod
    def _enviar_entrada(self, orden: Orden) -> Resultado: ...

    @abstractmethod
    def _enviar_salidas(self, orden: Orden) -> Resultado: ...

    @abstractmethod
    def cancel_open(self, simbolo: str) -> Resultado: ...

    @abstractmethod
    def get_order(self, simbolo: str, id_broker: str) -> Resultado: ...
