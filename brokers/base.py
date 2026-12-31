"""Interfaz común de los brókeres y las protecciones que ninguno puede saltarse.

Arriba de esta capa nadie sabe si la orden va a Binance o a Alpaca. Pero, a diferencia de
`markets/`, aquí un error cuesta dinero, así que esta capa hace algo más que traducir:

**Las protecciones viven en `Broker.place_entry`, no en la pantalla.** `place_entry` es
concreto y no se sobrescribe; lo que cada bróker implementa es `_enviar_entrada`. Así no hay
ningún camino (ni una pantalla con un fallo, ni un bróker nuevo, ni un test) por el que una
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


class NoPudePreguntar(Exception):
    """No se pudo averiguar si la orden anterior existe.

    Es distinto de «no existe», y la diferencia vale dinero: si el bróker dice que el
    identificador está repetido y no se puede comprobar por qué, mandar otra con un id nuevo
    puede dejar dos compras. Ante la duda, no se manda nada y se le dice a Axel que mire.
    """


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
        Entorno("binance_testnet", "Binance Testnet: dinero de mentira", False,
                "https://testnet.binance.vision/api",
                ("BINANCE_TESTNET_API_KEY", "BINANCE_TESTNET_API_SECRET")),
        Entorno("alpaca_paper", "Alpaca Paper: dinero de mentira", False,
                "https://paper-api.alpaca.markets",
                ("ALPACA_API_KEY", "ALPACA_API_SECRET")),
        Entorno("binance_real", "Binance REAL: dinero de verdad", True,
                "https://api.binance.com/api",
                ("BINANCE_API_KEY", "BINANCE_API_SECRET")),
    )
}


#: Monedas en las que `notional` ya es, a efectos prácticos, dólares. Si el par cotiza en
#: otra cosa (ETHBTC cotiza en BTC), el número no se puede comparar con un tope en USD.
QUOTES_EN_DOLARES = {"USDT", "USDC", "BUSD", "FDUSD", "TUSD", "DAI", "USD"}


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
    #: Lo que se puede VENDER después de comprar. En cripto es un pelo menos que `cantidad`,
    #: porque la comisión se cobra en el activo comprado: vender `cantidad` entera deja la
    #: OCO en «insufficient balance» y la posición sin proteger.
    cantidad_venta: float = 0.0
    #: En qué cotiza el par. Vacío a propósito: un valor por defecto aquí sería un defecto
    #: que ABRE (con `ETHBTC` sin filtros, «USDT» dejaría pasar el tope). Si no se sabe, no
    #: se opera.
    quote: str = ""
    cliente_id: str = ""         # idempotencia: el mismo id no se ejecuta dos veces

    @classmethod
    def desde_decision(cls, simbolo: str, d: dict, filtros: dict | None = None,
                       cliente_id: str = "") -> "Orden":
        filtros = filtros or {}
        return cls(simbolo=simbolo, lado="COMPRAR", cantidad=d["cantidad"],
                   precio=d["entrada"], stop=d["stop"],
                   stop_limite=d.get("stop_limite", d["stop"]),
                   take_profit=d["take_profit"], notional=d["notional"],
                   cantidad_venta=d.get("cantidad_venta") or d["cantidad"],
                   quote=str(filtros.get("quote") or d.get("quote") or "").upper(),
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
        self.max_order_usd = (config._tope_por_orden() if max_order_usd is None
                              else float(max_order_usd))
        self.trading_enabled = (config.trading_real_habilitado() if trading_enabled is None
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

    def cancel_open(self, simbolo: str) -> Resultado:
        """Cancela las ordenes abiertas del simbolo. Tambien es una puerta.

        No mueve dinero nuevo, asi que parecia inofensivo y se quedo fuera. No lo es: en una
        posicion viva, las ordenes abiertas SON el stop y el objetivo, y cancelarlas deja la
        posicion desnuda. Con el dinero real apagado hay que negarse igual que al colocar.

        Hacia falta porque el entorno no sale del selector sino de la ORDEN guardada en la
        bitacora (`app.py`), asi que una fila vieja con `entorno = binance_real` abria este
        camino aunque hoy la pantalla ya no deje elegir el entorno real.
        """
        if self.entorno.es_real and not self.trading_enabled:
            raise OrdenRechazada(
                "El dinero real está apagado, así que no cancelo nada en esa cuenta. "
                "Cancelar las órdenes abiertas de una posición viva le quita el stop y el "
                "objetivo, y eso es justo lo que no se puede hacer a ciegas. Si de verdad "
                "quieres, hazlo tú desde el bróker.")
        return self._cancelar_abiertas(simbolo)

    def _comprobar(self, orden: Orden) -> None:
        e = self.entorno
        if e.es_real and not self.trading_enabled:
            raise OrdenRechazada(
                "Las órdenes con dinero real están apagadas. Se encienden poniendo "
                "TRADING_ENABLED=true, y solo después de que testnet funcione.")
        if not e.disponible:
            faltan = [n for n in e.claves if not config.secret_available(n)]
            raise OrdenRechazada(
                f"Faltan las claves de {e.etiqueta.split(':')[0].strip()}: "
                f"{', '.join(faltan)}. Están explicadas en la pestaña de Ayuda.")
        if orden.cantidad <= 0 or orden.precio <= 0:
            raise OrdenRechazada("La cantidad y el precio tienen que ser mayores que cero.")
        if orden.lado == "COMPRAR" and orden.stop >= orden.precio:
            raise OrdenRechazada(
                f"El stop ({orden.stop}) no puede estar en o por encima de la entrada "
                f"({orden.precio}) en una compra: no protegería nada.")
        if orden.take_profit <= orden.precio:
            raise OrdenRechazada(
                f"El objetivo ({orden.take_profit}) tiene que estar por encima de la entrada "
                f"({orden.precio}): si no, la operación nace perdiendo.")
        if orden.stop_limite > orden.stop:
            raise OrdenRechazada(
                f"El precio límite del stop ({orden.stop_limite}) no puede estar por encima "
                f"del precio de activación ({orden.stop}): la venta no se ejecutaría.")
        if not orden.quote:
            raise OrdenRechazada(
                "No sé en qué moneda cotiza este par, así que no puedo comprobar el tope "
                "por orden. Vuelve a analizar.")
        if orden.quote not in QUOTES_EN_DOLARES:
            # El tope está en dólares y `notional` está en la moneda del par. Con ETHBTC,
            # «0.001 BTC» comparado con «50 USD» deja el tope inoperante por un factor de
            # cien mil. Antes que aplicar mal una protección, no operar.
            raise OrdenRechazada(
                f"Este par cotiza en {orden.quote}, no en dólares, así que el tope por orden "
                f"no se puede aplicar bien. Elige un par contra USDT o uno de sus hermanos.")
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
    def _cancelar_abiertas(self, simbolo: str) -> Resultado: ...

    #: ¿El take profit y el stop loss van DENTRO de la orden de compra?
    #:
    #: En Binance no: primero se compra y después se pone la OCO, y entre las dos cosas hay
    #: un hueco en el que la posición está sin proteger. En Alpaca sí (bracket), así que no
    #: hay un segundo paso que pedirle a Axel ni un hueco que vigilar.
    salidas_van_con_la_entrada = False

    @abstractmethod
    def get_order(self, simbolo: str, id_broker: str) -> Resultado: ...

    def get_order_list(self, simbolo: str, id_lista: str) -> Resultado:
        """El estado de la pareja de salidas (OCO en Binance, bracket en Alpaca).

        Por defecto dice que no sabe, en vez de inventarse que está viva o muerta: un bróker
        que no sepa contestar esto NO puede hacer que el seguimiento dé una operación por
        cerrada.
        """
        raise NoPudePreguntar(
            f"{self.entorno.etiqueta} no sabe consultar el estado de unas salidas.")

    def get_fills(self, simbolo: str, id_broker: str) -> list[dict]:
        """Las ejecuciones de una orden: cantidad, precio y COMISIÓN de cada una.

        Hace falta para el dinero de verdad. El `cummulativeQuoteQty` de la orden es bruto,
        así que usarlo tal cual deja la pérdida más pequeña de lo que fue, y ese número
        alimenta el tope de pérdida diaria, donde equivocarse por optimismo es justo el lado
        peligroso.
        """
        raise NoPudePreguntar(
            f"{self.entorno.etiqueta} no sabe consultar las ejecuciones de una orden.")
