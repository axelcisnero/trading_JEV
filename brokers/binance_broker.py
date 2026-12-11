"""Binance spot: entrada límite y OCO de salida, firmadas con HMAC-SHA256.

Documentación: https://developers.binance.com/docs/binance-spot-api-docs

Tres cosas que no son obvias y que están así a propósito:

**La firma.** Binance firma «the query string concatenated without separator to the HTTP
body». Aquí todo va en la query string y se firma exactamente la cadena que se envía, en el
mismo orden, porque firmar un diccionario y mandar otro es el error clásico: la API responde
«Signature for this request is not valid» y no dice por qué.

**La OCO vigente es `POST /api/v3/orderList/oco`.** La vieja (`/api/v3/order/oco`) está
marcada como deprecated. Para vender con take profit arriba y stop abajo, la forma es
`aboveType=LIMIT_MAKER` con `abovePrice`, y `belowType=STOP_LOSS_LIMIT` con `belowStopPrice`,
`belowPrice` y `belowTimeInForce`. Binance exige además que el precio de mercado esté ENTRE
los dos: `abovePrice > último precio > belowStopPrice`. Si no, rechaza la lista entera, y ese
error se traduce abajo a algo que se entienda.

**Un id repetido no significa «ya está puesta».** En Alpaca se comprobó que un
`client_order_id` usado no se libera ni cancelando la orden, así que un id derivado del
contenido bloqueaba para siempre esa misma orden. Binance documenta otra cosa —el id se libera
cuando la orden se llena— pero no dice qué pasa al cancelarla, y suponerlo es justo el error
que se cometió con Alpaca. Así que aquí se hace lo mismo: ante un id repetido se PREGUNTA por
la orden anterior y se decide con la respuesta. Probado contra el testnet real el 11-12-2026.

**La idempotencia NO sale gratis, y creerlo costó dos compras.** La documentación dice que
`newClientOrderId` es único entre las órdenes abiertas: «Orders with the same newClientOrderID
can be accepted only when the previous one is filled, otherwise the order will be rejected».
Leyendo esa frase con cuidado se ve el agujero: **en cuanto la orden anterior se LLENA, el id
vuelve a aceptarse**. Probándolo contra el testnet salieron dos compras donde debía haber una.

Por eso el id derivado del contenido es solo la primera barrera, y la que de verdad protege es
**preguntarle al bróker ANTES de mandar** si esa orden ya existe. Si no se puede preguntar, no
se manda: no saberlo no es «no existe».
"""
import hashlib
import hmac
import time
import urllib.parse

import requests

import config
from brokers.base import (Broker, Entorno, NoPudePreguntar, Orden,
                          OrdenRechazada, Resultado)

TIEMPO_LIMITE = 15
RECV_WINDOW = 5000

#: Binance acepta ids alfanuméricos; se deja corto y sin rarezas a propósito.
LARGO_ID = 24

#: «Duplicate order sent.» / «The clOrdId is already in use.»
#:
#: Se mira el TEXTO y no el codigo -2010 a proposito. -2010 es NEW_ORDER_REJECTED, que
#: Binance tambien devuelve por saldo insuficiente; meterlo aqui haria que una orden
#: rechazada por falta de saldo saliera como `ok=True, "ya estaba puesta"`, o sea diciendole
#: a Axel que su orden entro cuando no entro. Que esta lista no reconozca un duplicado es
#: seguro: la orden se reporta como rechazada y no se manda otra. Lo que de verdad protege de
#: comprar dos veces es la consulta al broker ANTES de mandar, no esta comparacion.
DUPLICADA = ("duplicate order", "clordid is already in use")

#: Cuántas veces se reintenta con un id nuevo cuando el anterior quedó quemado.
MAXIMO_REINTENTOS = 2

#: Estados en los que la orden anterior sigue contando.
VIVAS = {"NEW", "PARTIALLY_FILLED", "FILLED", "PENDING_NEW", "PENDING_CANCEL"}


def id_de_orden(orden: Orden, sufijo: str = "") -> str:
    """Un id estable derivado del contenido: la misma orden da el mismo id.

    Es lo que impide que un doble clic o una recarga coloquen dos veces lo mismo.
    """
    semilla = (f"{orden.simbolo}|{orden.lado}|{orden.cantidad}|{orden.precio}|"
               f"{orden.stop}|{orden.take_profit}|{sufijo}")
    return ("jev" + hashlib.sha256(semilla.encode()).hexdigest())[:LARGO_ID]


class BinanceBroker(Broker):
    def __init__(self, entorno: Entorno, **kw):
        super().__init__(entorno, **kw)
        self._sesion = requests.Session()

    # ---- firma y transporte ----

    def _claves(self) -> tuple[str, str]:
        nombre_key, nombre_secret = self.entorno.claves
        return config.get_secret(nombre_key), config.get_secret(nombre_secret)

    def _pedir(self, metodo: str, ruta: str, params: dict) -> dict:
        api_key, secret = self._claves()
        params = {k: v for k, v in params.items() if v is not None}
        params["timestamp"] = int(time.time() * 1000)
        params["recvWindow"] = RECV_WINDOW

        # Se firma EXACTAMENTE la cadena que se manda, en este mismo orden.
        cadena = urllib.parse.urlencode(params)
        firma = hmac.new(secret.encode(), cadena.encode(), hashlib.sha256).hexdigest()
        url = f"{self.entorno.base_url}{ruta}?{cadena}&signature={firma}"

        r = self._sesion.request(metodo, url, headers={"X-MBX-APIKEY": api_key},
                                 timeout=TIEMPO_LIMITE)
        try:
            cuerpo = r.json()
        except ValueError:
            cuerpo = {"msg": r.text[:300]}
        if r.status_code >= 400:
            cuerpo.setdefault("codigo_http", r.status_code)
            raise _ErrorDeBinance(cuerpo)
        return cuerpo

    # ---- lo que pide la interfaz ----

    def _enviar_entrada(self, orden: Orden) -> Resultado:
        """Comprar, una sola vez.

        **Se pregunta ANTES de mandar.** La documentación de Binance dice que un
        `newClientOrderId` repetido se acepta «solo cuando el anterior ya se llenó», y eso se
        lee como una protección hasta que se prueba: una vez que la compra se ejecuta, el
        identificador queda LIBRE y la misma orden entra otra vez sin una sola queja. Lo
        verifiqué contra testnet el 11-12-2026 y me salieron dos compras de 0,00104 BTC
        donde debía haber una.

        Así que el identificador no basta como candado. Antes de mandar nada se pregunta si
        ese id ya se usó, y si existe —viva, llena o a medias— no se manda. Cuesta una
        petición más por orden; comprar dos veces cuesta bastante más.
        """
        cliente_id = orden.cliente_id or id_de_orden(orden)

        try:
            previa = self._buscar(orden.simbolo, cliente_id)
        except NoPudePreguntar as motivo:
            return Resultado(
                ok=False, estado="en_duda", crudo={"motivo": str(motivo)},
                mensaje="No pude comprobar si esta orden ya estaba puesta, así que no la he "
                        "mandado: prefiero no arriesgarme a comprar dos veces. Mira tus "
                        "órdenes en Binance y vuelve a intentarlo.")
        if previa is not None:
            if str(previa.get("status")) in VIVAS:
                return Resultado(ok=True, id_broker=str(previa.get("orderId", "")),
                                 estado="ya_estaba", crudo=previa,
                                 mensaje=f"Esa orden ya estaba puesta "
                                         f"({previa.get('status')}): no se ha duplicado.")
            # Cancelada, caducada o rechazada: no se compró nada, así que reintentar es lo
            # correcto. Con un id nuevo, porque el viejo ya tiene dueño.
            cliente_id = id_de_orden(orden, "reintento1")
        cuerpo = {
            "symbol": orden.simbolo,
            "side": "BUY" if orden.lado == "COMPRAR" else "SELL",
            "type": "LIMIT",
            "timeInForce": "GTC",
            "quantity": _texto(orden.cantidad),
            "price": _texto(orden.precio),
        }
        for intento in range(MAXIMO_REINTENTOS + 1):
            try:
                r = self._pedir("POST", "/v3/order",
                                {**cuerpo, "newClientOrderId": cliente_id})
            except _ErrorDeBinance as e:
                if not e.es_duplicada:
                    return e.como_resultado(cliente_id)
                try:
                    previa = self._buscar(orden.simbolo, cliente_id)
                except NoPudePreguntar as motivo:
                    # No saberlo NO es «no existe». Mandar otra aquí es como se
                    # acaba con dos compras.
                    return Resultado(
                        ok=False, estado="en_duda",
                        crudo={"motivo": str(motivo)},
                        mensaje="Binance dice que esa orden ya existe, pero no pude "
                                "comprobar si sigue viva. NO he mandado otra, para no comprar "
                                "dos veces. Mira tus órdenes abiertas antes de volver a "
                                "intentarlo.")
                if previa is not None and str(previa.get("status")) in VIVAS:
                    return Resultado(ok=True, id_broker=str(previa.get("orderId", "")),
                                     estado="ya_estaba", crudo=previa,
                                     mensaje="Esa orden ya estaba puesta: no se ha duplicado.")
                cliente_id = id_de_orden(orden, f"reintento{intento + 1}")
                continue
            return Resultado(ok=True, id_broker=str(r.get("orderId", "")),
                             estado=r.get("status", ""), crudo=r,
                             mensaje=f"Orden de compra puesta. Id {r.get('orderId')}.")
        return Resultado(ok=False, estado="rechazada",
                         mensaje="Binance sigue diciendo que el identificador está repetido "
                                 "después de varios intentos. Vuelve a analizar para empezar "
                                 "con números nuevos.")

    def _buscar(self, simbolo: str, cliente_id: str) -> dict | None:
        """La orden que ya usó ese id.

        `None` significa «Binance dice que no existe», y solo eso. Si no se pudo preguntar
        —red, permisos, límite de peticiones— se lanza `NoPudePreguntar`, porque tratar eso
        como «no existe» y reintentar con un id nuevo es como se acaba con dos compras.
        """
        try:
            return self._pedir("GET", "/v3/order",
                               {"symbol": simbolo, "origClientOrderId": cliente_id})
        except _ErrorDeBinance as e:
            if e.no_habia_nada:
                return None
            raise NoPudePreguntar(e.msg) from e
        except Exception as e:                      # red: ni siquiera llegó la pregunta
            raise NoPudePreguntar(str(e)) from e

    def _enviar_salidas(self, orden: Orden) -> Resultado:
        cliente_id = orden.cliente_id or id_de_orden(orden, "oco")
        try:
            r = self._pedir("POST", "/v3/orderList/oco", {
                "symbol": orden.simbolo,
                "side": "SELL",
                # Lo que se podrá vender tras la comisión, no lo que se compró.
                "quantity": _texto(orden.cantidad_venta or orden.cantidad),
                "aboveType": "LIMIT_MAKER",
                "abovePrice": _texto(orden.take_profit),
                "belowType": "STOP_LOSS_LIMIT",
                "belowStopPrice": _texto(orden.stop),
                "belowPrice": _texto(orden.stop_limite),
                "belowTimeInForce": "GTC",
                "listClientOrderId": cliente_id,
            })
        except _ErrorDeBinance as e:
            return e.como_resultado(cliente_id)
        return Resultado(ok=True, id_broker=str(r.get("orderListId", "")),
                         estado=r.get("listOrderStatus", ""), crudo=r,
                         mensaje="Salidas puestas: take profit y stop loss, la que salte "
                                 "primero cancela la otra.")

    def _cancelar_abiertas(self, simbolo: str) -> Resultado:
        """Cancela todo lo abierto del símbolo, listas OCO incluidas."""
        try:
            r = self._pedir("DELETE", "/v3/openOrders", {"symbol": simbolo})
        except _ErrorDeBinance as e:
            if e.no_habia_nada:
                return Resultado(ok=True, estado="sin_ordenes",
                                 mensaje=f"No había ninguna orden abierta de {simbolo}.")
            return e.como_resultado("")
        cuantas = len(r) if isinstance(r, list) else 1
        return Resultado(ok=True, estado="canceladas", crudo={"ordenes": r},
                         mensaje=f"Canceladas {cuantas} "
                                 f"{'orden' if cuantas == 1 else 'órdenes'} de {simbolo}.")

    def get_order(self, simbolo: str, id_broker: str) -> Resultado:
        try:
            r = self._pedir("GET", "/v3/order", {"symbol": simbolo, "orderId": id_broker})
        except _ErrorDeBinance as e:
            return e.como_resultado("")
        return Resultado(ok=True, id_broker=str(r.get("orderId", "")),
                         estado=r.get("status", ""), crudo=r)

    def get_order_list(self, simbolo: str, id_lista: str) -> Resultado:
        """El estado de la OCO: `listOrderStatus` y las dos patas con su `orderId`."""
        try:
            r = self._pedir("GET", "/v3/orderList", {"orderListId": id_lista})
        except _ErrorDeBinance as e:
            if e.no_habia_nada:
                return Resultado(ok=False, estado="no_existe", mensaje=str(e))
            raise NoPudePreguntar(str(e)) from None
        return Resultado(ok=True, id_broker=str(r.get("orderListId", "")),
                         estado=r.get("listOrderStatus", ""), crudo=r)

    def precio_de(self, simbolo: str) -> float:
        """El precio de un par, para convertir a dinero una comisión cobrada en otra moneda.

        Endpoint público: no gasta la clave ni necesita firma.
        """
        from markets import fuente
        return float(fuente("binance").get_price(simbolo))

    def get_fills(self, simbolo: str, id_broker: str) -> list[dict]:
        """Las ejecuciones de una orden, con su comisión."""
        try:
            trades = self._pedir("GET", "/v3/myTrades",
                                 {"symbol": simbolo, "orderId": id_broker})
        except _ErrorDeBinance as e:
            raise NoPudePreguntar(str(e)) from None
        return [{"cantidad": float(t.get("qty", 0)),
                 "precio": float(t.get("price", 0)),
                 "comision": float(t.get("commission", 0)),
                 "moneda_comision": str(t.get("commissionAsset", "")),
                 "compra": bool(t.get("isBuyer"))}
                for t in (trades or [])]


def _texto(n: float) -> str:
    """Sin notación científica: Binance rechaza '1E-8'."""
    return f"{n:.8f}".rstrip("0").rstrip(".") or "0"


class _ErrorDeBinance(Exception):
    """Lo que respondió Binance cuando dijo que no, traducido a algo legible."""

    def __init__(self, cuerpo: dict):
        self.cuerpo = cuerpo
        self.codigo = cuerpo.get("code")
        self.msg = str(cuerpo.get("msg", ""))
        super().__init__(self.msg)

    @property
    def es_duplicada(self) -> bool:
        return any(m in self.msg.lower() for m in DUPLICADA)

    @property
    def no_habia_nada(self) -> bool:
        # -2011 CANCEL_REJECTED y -2013 NO_SUCH_ORDER: el segundo es el «no existe» que
        # devuelve GET /v3/order, y sin él una consulta de una orden inexistente se tomaba
        # por «no pude preguntar».
        return (self.codigo in (-2011, -2013)
                or "unknown order sent" in self.msg.lower()
                or "order does not exist" in self.msg.lower())

    def como_resultado(self, cliente_id: str) -> Resultado:
        if self.es_duplicada:
            # No es un fallo: es el doble clic chocando contra su propia protección.
            return Resultado(ok=True, id_broker=cliente_id, estado="ya_estaba",
                             crudo=self.cuerpo,
                             mensaje="Esa orden ya estaba puesta: no se ha duplicado.")
        return Resultado(ok=False, estado="rechazada", crudo=self.cuerpo,
                         mensaje=_en_cristiano(self.msg))


def _en_cristiano(msg: str) -> str:
    """Los rechazos que Axel se va a encontrar, dichos sin jerga."""
    m = msg.lower()
    if "insufficient balance" in m:
        return ("No hay saldo suficiente en la cuenta para esa orden. "
                "Si estás en testnet, pide fondos de prueba en testnet.binance.vision.")
    if "min_notional" in m or "notional" in m:
        return ("La orden es demasiado pequeña para este par: Binance exige un mínimo. "
                "Sube el dinero o elige un par más barato.")
    if "lot_size" in m or "step" in m:
        return "La cantidad no encaja con el escalón que exige el par."
    if "price_filter" in m or "percent_price" in m:
        return ("El precio está demasiado lejos del precio de mercado y Binance lo rechaza. "
                "Vuelve a analizar para tener números actuales.")
    if "limit_maker" in m or "would immediately match" in m:
        return ("El take profit o el stop están al otro lado del precio actual, así que la "
                "OCO no se puede poner. Hace falta que el precio esté entre los dos.")
    if "signature" in m:
        return "La clave o el secreto no son correctos para este entorno."
    if "timestamp" in m or "recvwindow" in m:
        return ("El reloj del PC está desajustado respecto al de Binance. "
                "Sincroniza la hora de Windows y vuelve a intentarlo.")
    return config.redact(msg) or "Binance rechazó la orden sin dar un motivo."
