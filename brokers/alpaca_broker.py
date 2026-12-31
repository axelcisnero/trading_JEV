"""Alpaca paper: una orden *bracket* pone la entrada y las dos salidas de una vez.

Documentación: https://docs.alpaca.markets/reference/postorder

La diferencia con Binance es de forma, y cambia cómo se usa esta clase: en Binance hay que
poner la entrada, esperar a que se llene y entonces poner la OCO; en Alpaca, una sola petición
con `order_class: "bracket"` deja la entrada y las dos salidas colgadas de ella, y el bróker
se encarga de activarlas cuando la entrada se llena.

Así que aquí `_enviar_salidas` no manda nada: las salidas ya se fueron con la entrada. Lo dice
en vez de fingir que hizo algo, para que la pantalla no le enseñe a Axel dos pasos cuando solo
hubo uno.

**Un `client_order_id` usado no se libera nunca.** También comprobado: después de colocar y
CANCELAR una orden, repetir el mismo id da «client_order_id must be unique». Como el id se
deriva del contenido de la orden, eso significaba que una orden cancelada bloqueaba esa misma
orden para siempre, y la app le habría dicho a Axel «ya estaba puesta» cuando no había
ninguna: peor que el duplicado que se quería evitar. Por eso, ante un id repetido, aquí se
PREGUNTA por la orden anterior: si sigue viva, es un doble clic de verdad; si está cancelada o
rechazada, Axel está reintentando y se manda con un id nuevo.

**Las fracciones de acción no se pueden proteger.** Comprobado contra la API paper, no leído:

    fracción + bracket + gtc  ->  "fractional orders must be DAY orders"
    fracción + bracket + day  ->  "fractional orders must have order_class=simple"
    fracción + simple  + day  ->  aceptada
    entera   + bracket + gtc  ->  aceptada

O sea: una fracción de acción solo puede ir sola, sin take profit y sin stop loss. Y como
todo este programa se basa en no entrar nunca sin stop, aquí se rechaza en vez de colocar una
posición desprotegida. Con el tope por orden en 50 USD y las acciones caras, eso significa que
muchas acciones no se pueden operar desde la app: se dice, que es mejor que fingir que sí.

Alpaca tampoco tiene un «cancelar todo lo de este símbolo»: `DELETE /v2/orders` cancela TODO,
de todos los símbolos, que no es lo que pide el botón. Por eso `cancel_open` lista las abiertas
del símbolo y cancela una por una.
"""
import requests

import config
from brokers.base import (Broker, Entorno, NoPudePreguntar, Orden,
                          OrdenRechazada, Resultado)

TIEMPO_LIMITE = 15

#: Alpaca acepta hasta 128 caracteres en client_order_id; se deja corto igual.
LARGO_ID = 32

#: Cuántas veces se reintenta con un id nuevo cuando el anterior quedó quemado.
MAXIMO_REINTENTOS = 2

#: Estados en los que la orden anterior sigue contando: aquí «ya estaba puesta» es verdad.
VIVAS = {"new", "accepted", "pending_new", "accepted_for_bidding", "partially_filled",
         "filled", "held", "replaced", "done_for_day", "calculated", "stopped",
         "pending_replace", "pending_cancel"}


def id_de_orden(orden: Orden, sufijo: str = "") -> str:
    from brokers.binance_broker import id_de_orden as _id
    return _id(orden, sufijo)[:LARGO_ID]


class AlpacaBroker(Broker):
    #: En Alpaca el take profit y el stop loss van DENTRO de la orden de compra (bracket),
    #: así que no hay un segundo paso que poner ni que confirmar. Y es mejor que en Binance,
    #: donde entre la compra y la OCO hay un hueco en el que la posición está sin proteger.
    salidas_van_con_la_entrada = True

    def __init__(self, entorno: Entorno, **kw):
        super().__init__(entorno, **kw)
        self._sesion = requests.Session()

    def _cabeceras(self) -> dict:
        nombre_key, nombre_secret = self.entorno.claves
        return {"APCA-API-KEY-ID": config.get_secret(nombre_key),
                "APCA-API-SECRET-KEY": config.get_secret(nombre_secret)}

    def _pedir(self, metodo: str, ruta: str, *, json=None, params=None):
        r = self._sesion.request(metodo, self.entorno.base_url + ruta, json=json,
                                 params=params, headers=self._cabeceras(),
                                 timeout=TIEMPO_LIMITE)
        try:
            cuerpo = r.json()
        except ValueError:
            cuerpo = {"message": r.text[:300]}
        if r.status_code >= 400:
            raise _ErrorDeAlpaca(cuerpo, r.status_code)
        return cuerpo

    def _comprobar_propio(self, orden: Orden) -> None:
        if orden.cantidad != int(orden.cantidad):
            raise OrdenRechazada(
                f"Alpaca no deja poner stop loss ni take profit a una fracción de acción, y "
                f"con este dinero sale {orden.cantidad:g} de {orden.simbolo}. Entrar sin stop "
                f"no es una opción. Una acción entera son unos "
                f"{orden.precio * (int(orden.cantidad) + 1):.0f} USD"
                + (f", por encima del tope de {self.max_order_usd:.0f} USD por orden, así que "
                   f"con este tope esta acción no se puede operar desde aquí: elige una más "
                   f"barata."
                   if orden.precio * (int(orden.cantidad) + 1) > self.max_order_usd
                   else ": sube el dinero hasta ahí, o elige una acción más barata."))

    def _enviar_entrada(self, orden: Orden) -> Resultado:
        """Entrada límite + take profit + stop loss, en una sola petición."""
        cliente_id = orden.cliente_id or id_de_orden(orden)
        cuerpo = {
            "symbol": orden.simbolo,
            "qty": str(int(orden.cantidad)),
            "side": "buy" if orden.lado == "COMPRAR" else "sell",
            "type": "limit",
            "limit_price": _texto(orden.precio),
            "time_in_force": "gtc",
            "order_class": "bracket",
            "take_profit": {"limit_price": _texto(orden.take_profit)},
            "stop_loss": {"stop_price": _texto(orden.stop),
                          "limit_price": _texto(orden.stop_limite)},
        }
        for intento in range(MAXIMO_REINTENTOS + 1):
            try:
                r = self._pedir("POST", "/v2/orders",
                                json={**cuerpo, "client_order_id": cliente_id})
            except _ErrorDeAlpaca as e:
                if not e.es_duplicada:
                    return e.como_resultado(cliente_id)
                try:
                    previa = self._buscar(cliente_id)
                except NoPudePreguntar as motivo:
                    # No saberlo NO es «no existe». Mandar otra aquí es como se
                    # acaba con dos compras.
                    return Resultado(
                        ok=False, estado="en_duda",
                        crudo={"motivo": str(motivo)},
                        mensaje="Alpaca dice que esa orden ya existe, pero no pude "
                                "comprobar si sigue viva. NO he mandado otra, para no comprar "
                                "dos veces. Mira tus órdenes abiertas antes de volver a "
                                "intentarlo.")
                if previa is not None and str(previa.get("status")) in VIVAS:
                    return Resultado(ok=True, id_broker=str(previa.get("id", "")),
                                     estado="ya_estaba", crudo=previa,
                                     mensaje="Esa orden ya estaba puesta: no se ha duplicado.")
                # La anterior está cancelada o rechazada: esto es un reintento legítimo.
                cliente_id = id_de_orden(orden, f"reintento{intento + 1}")
                continue
            return Resultado(ok=True, id_broker=str(r.get("id", "")),
                             estado=str(r.get("status", "")), crudo=r,
                             mensaje="Orden puesta con sus dos salidas (bracket): entrada, "
                                     "take profit y stop loss, todo de una vez.")
        return Resultado(ok=False, estado="rechazada",
                         mensaje="Alpaca sigue diciendo que el identificador está repetido "
                                 "después de varios intentos. Vuelve a analizar para empezar "
                                 "con números nuevos.")

    def _buscar(self, cliente_id: str) -> dict | None:
        """La orden que ya usó ese id.

        `None` solo cuando Alpaca responde que no existe (404). Cualquier otro fallo es
        `NoPudePreguntar`: no saberlo y reintentar con un id nuevo es como se acaba con dos
        compras.
        """
        try:
            return self._pedir("GET", "/v2/orders:by_client_order_id",
                               params={"client_order_id": cliente_id})
        except _ErrorDeAlpaca as e:
            if e.codigo_http == 404:
                return None
            raise NoPudePreguntar(e.mensaje) from e
        except Exception as e:
            raise NoPudePreguntar(str(e)) from e

    def _enviar_salidas(self, orden: Orden) -> Resultado:
        """No manda nada: en Alpaca las salidas ya se fueron con la entrada."""
        return Resultado(ok=True, estado="ya_iban_con_la_entrada",
                         mensaje="En Alpaca las salidas van dentro de la misma orden, así "
                                 "que no hay un segundo paso: ya están puestas.")

    def _cancelar_abiertas(self, simbolo: str) -> Resultado:
        try:
            abiertas = self._pedir("GET", "/v2/orders",
                                   params={"status": "open", "symbols": simbolo})
        except _ErrorDeAlpaca as e:
            return e.como_resultado("")
        if not abiertas:
            return Resultado(ok=True, estado="sin_ordenes",
                             mensaje=f"No había ninguna orden abierta de {simbolo}.")
        fallos = []
        for o in abiertas:
            try:
                self._pedir("DELETE", f"/v2/orders/{o['id']}")
            except _ErrorDeAlpaca as e:
                fallos.append(f"{o['id']}: {e.mensaje}")
        if fallos:
            return Resultado(ok=False, estado="parcial", crudo={"fallos": fallos},
                             mensaje=f"Cancelé {len(abiertas) - len(fallos)} de "
                                     f"{len(abiertas)}. No pude con: {'; '.join(fallos)}")
        return Resultado(ok=True, estado="canceladas", crudo={"ordenes": abiertas},
                         mensaje=f"Canceladas {len(abiertas)} "
                                 f"{'orden' if len(abiertas) == 1 else 'órdenes'} de {simbolo}.")

    def get_order(self, simbolo: str, id_broker: str) -> Resultado:
        try:
            r = self._pedir("GET", f"/v2/orders/{id_broker}")
        except _ErrorDeAlpaca as e:
            return e.como_resultado("")
        return Resultado(ok=True, id_broker=str(r.get("id", "")),
                         estado=str(r.get("status", "")), crudo=r)

    def get_order_list(self, simbolo: str, id_lista: str) -> Resultado:
        """Las dos salidas del bracket, que en Alpaca viven DENTRO de la orden de entrada.

        En Binance la OCO es una orden aparte con su propio identificador. Aquí no: el take
        profit y el stop loss son «patas» (`legs`) de la compra, así que `id_lista` es el
        identificador de la propia entrada.

        Se devuelven con la misma forma que las da Binance (una lista bajo `orders`, cada
        una con su `orderId`) para que `seguimiento.py` no tenga que saber de qué bróker
        vinieron.
        """
        try:
            r = self._pedir("GET", f"/v2/orders/{id_lista}", params={"nested": "true"})
        except _ErrorDeAlpaca as e:
            if e.no_habia_nada:
                return Resultado(ok=False, estado="no_existe", mensaje=e.mensaje)
            raise NoPudePreguntar(e.mensaje) from e
        except Exception as e:
            raise NoPudePreguntar(str(e)) from e

        patas = r.get("legs") or []
        if not patas:
            # Una entrada sin patas no es «las salidas están bien»: es que no hay salidas.
            # Decir que no existen deja que el seguimiento avise de la posición desprotegida.
            return Resultado(ok=False, estado="no_existe",
                             mensaje="Esa compra no llevaba salidas dentro.")
        return Resultado(ok=True, id_broker=str(r.get("id", "")),
                         estado=str(r.get("status", "")),
                         crudo={"orders": [{"orderId": p.get("id")} for p in patas],
                                "legs": patas})

    def get_fills(self, simbolo: str, id_broker: str) -> list[dict]:
        """Las ejecuciones de una orden, de las actividades de la cuenta.

        **Sobre la comisión.** Alpaca no la da por ejecución, y en acciones de EE. UU. no
        cobra ninguna, así que va en cero. Eso NO es «no lo sé puesto a cero»: es que no la
        hay. La diferencia importa porque el PnL alimenta el tope de pérdida diaria, y ahí
        equivocarse por optimismo es el lado peligroso.

        Por eso esto solo vale mientras el entorno sea de mentira. En una cuenta real de
        Alpaca hay tasas regulatorias en las ventas (SEC y TAF) que no salen aquí, y darlas
        por cero haría la pérdida más pequeña de lo que fue. Si algún día se añade un
        entorno real de Alpaca, esto tiene que mirar las actividades de tasas antes de
        devolver nada, y mientras tanto prefiere no contestar.
        """
        if self.entorno.es_real:
            raise NoPudePreguntar(
                "En una cuenta real de Alpaca no sé las tasas regulatorias de la venta, así "
                "que no puedo dar el dinero exacto. Míralo en Alpaca.")
        try:
            actividades = self._pedir("GET", "/v2/account/activities/FILL",
                                      params={"page_size": 100})
        except _ErrorDeAlpaca as e:
            raise NoPudePreguntar(e.mensaje) from e
        except Exception as e:
            raise NoPudePreguntar(str(e)) from e

        fills = []
        for a in (actividades or []):
            if str(a.get("order_id") or "") != str(id_broker):
                continue
            fills.append({"cantidad": float(a.get("qty") or 0),
                          "precio": float(a.get("price") or 0),
                          "comision": 0.0,
                          "moneda_comision": "",
                          "compra": str(a.get("side") or "").lower().startswith("buy")})
        return fills


def _texto(n: float) -> str:
    return f"{n:.6f}".rstrip("0").rstrip(".") or "0"


class _ErrorDeAlpaca(Exception):
    def __init__(self, cuerpo: dict, codigo_http: int):
        self.cuerpo = cuerpo
        self.codigo_http = codigo_http
        self.mensaje = str(cuerpo.get("message", ""))
        super().__init__(self.mensaje)

    @property
    def no_habia_nada(self) -> bool:
        """404: esa orden no existe. Es distinto de «no pude preguntar».

        La diferencia vale dinero: «no existe» deja seguir, y «no pude preguntar» tiene que
        parar el seguimiento en vez de dar la operación por cerrada.
        """
        return self.codigo_http == 404

    @property
    def es_duplicada(self) -> bool:
        # El texto real de Alpaca es «client_order_id must be unique», que no lleva «exist».
        m = self.mensaje.lower()
        return "client_order_id" in m and ("unique" in m or "exist" in m)

    def como_resultado(self, cliente_id: str) -> Resultado:
        if self.es_duplicada:
            return Resultado(ok=True, id_broker=cliente_id, estado="ya_estaba",
                             crudo=self.cuerpo,
                             mensaje="Esa orden ya estaba puesta: no se ha duplicado.")
        return Resultado(ok=False, estado="rechazada", crudo=self.cuerpo,
                         mensaje=_en_cristiano(self.mensaje))


def _en_cristiano(msg: str) -> str:
    m = msg.lower()
    if "insufficient buying power" in m or "buying power" in m:
        return "No hay suficiente dinero disponible en la cuenta para esa orden."
    if "not fractionable" in m or "fractional" in m:
        return ("Este símbolo no admite fracciones de acción: hay que comprar acciones "
                "enteras, y con tu dinero no sale una entera.")
    if "market is closed" in m or "outside" in m:
        return ("La bolsa está cerrada. La orden se queda esperando a la apertura, y puede "
                "llenarse a un precio distinto del calculado.")
    if "asset" in m and ("not found" in m or "inactive" in m):
        return "Alpaca no conoce ese símbolo o no se puede operar ahora mismo."
    if "forbidden" in m or "unauthorized" in m:
        return "Las claves de Alpaca no son válidas para este entorno."
    return config.redact(msg) or "Alpaca rechazó la orden sin dar un motivo."
