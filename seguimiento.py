"""Qué pasó con las órdenes que se mandaron, según el bróker (paso 6 del plan).

Hasta ahora la app mandaba la orden y no volvía a preguntar. Axel tendría que cerrar cada
operación a mano en la bitácora, y se le iban a olvidar: justo el agujero por el que los
datos dejan de servir. Esto lo cierra solo, con lo que dice el bróker.

**Tres reglas, y las tres son de las que duelen si se incumplen.**

1. **Lo que Axel escribió a mano no se pisa.** Si ya puso un resultado, se respeta; si no
   cuadra con el bróker, se avisa y decide él. Ya borré una vez un `orden_id` por escribir
   encima sin mirar.
2. **«No pude preguntar» no es «no pasó nada».** Un bróker caído, un error de reloj o una
   respuesta rara dejan la fila como estaba y se reintenta luego. Tratar el silencio como
   «sigue abierta» es lo que haría cerrar una operación que en realidad saltó por el stop.
3. **Si el dinero exacto no se puede saber, se tira hacia la pérdida.** Este número alimenta
   `journal.perdido_hoy()`, que es el tope de pérdida diaria. Equivocarse por optimismo ahí
   significa dejar operar cuando habría que parar, que es el lado peligroso.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import config
import journal
from brokers.base import NoPudePreguntar

#: Estados del seguimiento, tal y como se le enseñan a Axel.
SIN_LLENAR = "la entrada no se ha llenado"
EN_POSICION = "comprado, esperando salida"
GANADA = "ganada"
PERDIDA = "perdida"
CANCELADA = "cancelada"
NO_SE_SABE = "no se pudo preguntar"

#: Estados de Binance/Alpaca que significan «esto ya no va a pasar».
MUERTAS = {"CANCELED", "EXPIRED", "REJECTED", "EXPIRED_IN_MATCH",
           "canceled", "expired", "rejected"}
LLENA = {"FILLED", "filled"}


@dataclass
class Seguimiento:
    """Lo que se averiguó de una operación."""
    id_fila: int
    estado: str
    pnl: float | None = None
    detalle: str = ""
    discrepancia: str = ""          # el bróker dice una cosa y Axel anotó otra
    crudo: dict = field(default_factory=dict)

    @property
    def cerrada(self) -> bool:
        return self.estado in (GANADA, PERDIDA)


def _ejecutado(crudo: dict) -> float:
    """Cuánto se llegó a comprar de verdad, pase lo que pase con el estado de la orden."""
    try:
        return float((crudo or {}).get("executedQty") or 0)
    except (TypeError, ValueError):
        return 0.0


def _lleno(estado: str) -> bool:
    return str(estado) in LLENA


def _muerta(estado: str) -> bool:
    return str(estado) in MUERTAS


class DineroDesconocido(Exception):
    """No se puede saber cuánto se ganó o perdió. Mejor sin cifra que con una inventada."""


def dinero_real(fills_compra: list[dict], fills_venta: list[dict], quote: str,
                convertir=None) -> float:
    """El PnL de verdad: lo que salió menos lo que entró, comisiones incluidas.

    **Lanza `DineroDesconocido` en vez de devolver un número flojo.** Antes devolvía
    `(pnl, exacto)` y el `exacto` se perdía por el camino: acababa escribiéndose el PnL bruto,
    que es MEJOR de lo que fue, y `perdido_hoy()` (el tope de pérdida diaria) no tenía forma
    de saberlo. Un tope que se cree una pérdida más pequeña deja operar cuando habría que
    parar, y ese es el lado en el que no se puede fallar.

    Las comisiones en otra moneda (BNB, o el propio activo) se CONVIERTEN con `convertir`,
    que recibe el símbolo y devuelve su precio. Si no se puede convertir, no hay cifra.
    """
    if not fills_compra or not fills_venta:
        # Una orden FILLED sin ejecuciones significa que la pregunta salió mal, no que no se
        # moviera dinero. Devolver 0 la cerraba como perdida de cero.
        raise DineroDesconocido("El bróker no devolvió las ejecuciones de la operación.")

    gastado = sum(f["cantidad"] * f["precio"] for f in fills_compra)
    recibido = sum(f["cantidad"] * f["precio"] for f in fills_venta)
    for f in (*fills_compra, *fills_venta):
        moneda = str(f.get("moneda_comision") or "").upper()
        comision = float(f.get("comision") or 0)
        if not comision:
            continue
        if moneda == quote.upper():
            recibido -= comision
            continue
        if convertir is None:
            raise DineroDesconocido(f"Hay una comisión en {moneda} y no sé a cuánto está.")
        try:
            precio = float(convertir(f"{moneda}{quote.upper()}"))
        except Exception:
            raise DineroDesconocido(
                f"Hay una comisión de {comision:g} {moneda} y no pude saber su precio.") from None
        if precio <= 0:
            raise DineroDesconocido(f"El precio de {moneda} vino en cero.")
        recibido -= comision * precio
    return recibido - gastado


def _patas(broker, simbolo: str, salidas_crudo: dict, salidas_id: str):
    """Las dos órdenes de la OCO, cada una con su estado actual."""
    lista = broker.get_order_list(simbolo, salidas_id)
    if not lista.ok:
        if lista.estado == "no_existe":
            return None, lista
        raise NoPudePreguntar(lista.mensaje or "El bróker no supo decir cómo van las salidas.")
    ordenes = (lista.crudo or {}).get("orders") or []
    detalles = []
    for o in ordenes:
        r = broker.get_order(simbolo, str(o.get("orderId", "")))
        if not r.ok and r.estado != "no_existe":
            raise NoPudePreguntar(r.mensaje or "No pude leer una de las salidas.")
        detalles.append(r)
    return detalles, lista


def _es_el_stop(crudo: dict) -> bool:
    """¿La salida que saltó era el stop loss, o el objetivo?

    Se mira lo que distingue a un stop en CUALQUIER bróker: que lleva precio de disparo. El
    take profit es una orden límite normal y no lo lleva. Los nombres de tipo no sirven,
    porque cada bróker usa los suyos (`STOP_LOSS_LIMIT` en Binance, `stop_limit` en Alpaca).

    Ante la duda dice que NO era el stop, es decir, que se ganó. Puede parecer el lado
    optimista, y lo es, pero aquí no hay dinero en juego: el PnL se calcula aparte con las
    ejecuciones reales, así que esto solo decide la etiqueta. Y una etiqueta equivocada se
    ve en «Mis operaciones», donde Axel la corrige a mano.
    """
    tipo = str(crudo.get("type") or "").upper()
    if "STOP" in tipo:
        return True
    for clave in ("stopPrice", "stop_price"):
        valor = crudo.get(clave)
        try:
            if valor is not None and float(valor) > 0:
                return True
        except (TypeError, ValueError):
            continue
    return False


def _donde(broker) -> str:
    """El nombre del sitio donde se está operando, para no decir «Binance» en Alpaca."""
    etiqueta = getattr(getattr(broker, "entorno", None), "etiqueta", "") or "el bróker"
    return etiqueta.split(":")[0].strip()


def revisar_fila(broker, fila: dict) -> Seguimiento:
    """Qué pasó con la operación de una fila de la bitácora."""
    id_fila = int(fila["id"])
    simbolo = str(fila["simbolo"])
    quote = str(fila.get("quote") or "USDT")

    if not fila.get("orden_id"):
        return Seguimiento(id_fila, SIN_LLENAR, detalle="No hay ninguna orden mandada.")

    entrada = broker.get_order(simbolo, str(fila["orden_id"]))
    if not entrada.ok and entrada.estado != "no_existe":
        raise NoPudePreguntar(entrada.mensaje or "El bróker no supo decir cómo va la compra.")
    estado_entrada = entrada.estado

    comprado = _ejecutado(entrada.crudo)
    if _muerta(estado_entrada) and not comprado:
        return Seguimiento(id_fila, CANCELADA, pnl=0.0, crudo=entrada.crudo,
                           detalle=f"La compra quedó en «{estado_entrada}»: nunca llegaste a "
                                   f"entrar, así que no ganaste ni perdiste nada.")
    if _muerta(estado_entrada) and comprado:
        # Se llenó A MEDIAS y luego se canceló. Decir «nunca llegaste a entrar» con la moneda
        # ya en la cuenta es la peor forma de equivocarse: Axel la tiene y la app le dice
        # que no, así que ni la vigila ni la vende.
        return Seguimiento(id_fila, EN_POSICION, crudo=entrada.crudo,
                           detalle=f"**La compra se llenó a medias** ({comprado:g}) y el "
                                   f"resto se canceló. Tienes esa cantidad comprada: "
                                   f"revísala en el bróker, porque las salidas no le cuadran.")
    if not _lleno(estado_entrada):
        return Seguimiento(id_fila, SIN_LLENAR, crudo=entrada.crudo,
                           detalle=f"La compra sigue puesta y sin llenarse "
                                   f"(«{estado_entrada}»). El precio no ha bajado hasta tu "
                                   f"entrada.")

    # La compra se llenó. ¿Y las salidas?
    if not fila.get("salidas_id"):
        return Seguimiento(id_fila, EN_POSICION, crudo=entrada.crudo,
                           detalle="Compraste, pero no hay salidas puestas. Tienes la "
                                   "posición sin stop ni objetivo: ponlos o véndela.")

    patas, lista = _patas(broker, simbolo, fila.get("salidas_crudo") or {},
                          str(fila["salidas_id"]))
    if patas is None:
        return Seguimiento(id_fila, EN_POSICION, crudo=entrada.crudo,
                           detalle=f"Compraste y el bróker ya no encuentra las salidas. "
                                   f"Míralo en {_donde(broker)}: puede que las cancelaras.")

    llena = next((r for r in patas if _lleno(r.estado)), None)
    if llena is None:
        # Lo encontré preguntando al testnet de verdad: una OCO puede estar «ALL_DONE» con
        # las DOS patas canceladas. Ahí no queda nada protegiendo la posición, y decir «las
        # salidas siguen esperando» sería mentira justo en el caso en que más importa.
        if patas and all(_muerta(r.estado) for r in patas):
            return Seguimiento(id_fila, EN_POSICION, crudo=lista.crudo,
                               detalle="**Compraste y ya no hay salidas**: las dos se "
                                       "cancelaron. Tienes la posición sin stop ni objetivo. "
                                       "Ponlos otra vez o véndela.")
        vivas = ", ".join(r.estado for r in patas) or "sin datos"
        return Seguimiento(id_fila, EN_POSICION, crudo=lista.crudo,
                           detalle=f"Compraste y las salidas siguen esperando ({vivas}). "
                                   f"Todavía no ha saltado ninguna.")

    # Saltó una. ¿Cuál? Esto NO puede decidirse con los nombres de tipo de un bróker.
    #
    # Antes era `"LIMIT_MAKER" in tipo or "TAKE_PROFIT" in tipo`, que son los nombres de
    # Binance. En Alpaca el take profit es de tipo `limit` a secas, así que ninguno de los
    # dos casaba y **una operación ganada se habría apuntado como perdida**. Eso no es un
    # detalle de texto: ensucia el win rate, que es justo el número con el que Axel va a
    # decidir si opera con dinero de verdad.
    gano = not _es_el_stop(llena.crudo)

    try:
        compras = broker.get_fills(simbolo, str(fila["orden_id"]))
        ventas = broker.get_fills(simbolo, str(llena.id_broker))
        pnl = dinero_real(compras, ventas, quote, convertir=getattr(broker, "precio_de", None))
        nota = ""
    except (NoPudePreguntar, DineroDesconocido) as e:
        pnl = None
        nota = (f" No pongo el dinero porque no lo sé con certeza ({config.redact(str(e))[:120]}). "
                f"Prefiero dejarlo vacío a apuntar una cifra que no es, y la operación sigue "
                f"en la lista para volver a mirarla.")

    estado = GANADA if gano else PERDIDA
    como = "llegó al objetivo" if gano else "saltó por el stop"
    return Seguimiento(id_fila, estado, pnl=pnl, crudo=llena.crudo,
                       detalle=f"Cerrada: {como}." + nota)


def _discrepancia(fila: dict, s: Seguimiento) -> str:
    """Lo que Axel anotó contra lo que dice el bróker."""
    suyo = str(fila.get("resultado") or "").strip().lower()
    if not suyo or not s.cerrada or suyo == s.estado:
        return ""
    return (f"Tú anotaste «{suyo}» y el bróker dice «{s.estado}». No te lo cambio: "
            f"míralo y corrige el que esté mal.")


def revisar(crear_broker, filas=None) -> list[Seguimiento]:
    """Revisa las operaciones que siguen abiertas y cierra en la bitácora las que acabaron.

    `crear_broker` recibe la clave del entorno de CADA fila y devuelve su bróker: una
    operación de testnet y una de Alpaca no se preguntan en el mismo sitio, y usar uno solo
    para todas acabaría preguntando por un `orderId` a quien no lo tiene.

    Devuelve lo que encontró, incluidas las que no se pudieron consultar.
    """
    hechos = []
    for fila in (filas if filas is not None else journal.abiertas()):
        try:
            s = revisar_fila(crear_broker(str(fila.get("entorno") or "")), fila)
        except NoPudePreguntar as e:
            hechos.append(Seguimiento(int(fila["id"]), NO_SE_SABE,
                                      detalle=config.redact(str(e))[:200]))
            continue
        except Exception as e:                      # una fila rara no para la pasada
            hechos.append(Seguimiento(int(fila["id"]), NO_SE_SABE,
                                      detalle=config.redact(str(e))[:200]))
            continue

        s.discrepancia = _discrepancia(fila, s)
        journal.anotar_seguimiento(s.id_fila, s.estado, s.detalle + (
            f" {s.discrepancia}" if s.discrepancia else ""), s.crudo)

        # Se cierra solo si acabó, si hay cifra y si Axel no lo había anotado ya. Si falta la
        # cifra, la fila SIGUE abierta a propósito: `journal.abiertas()` solo retira lo que
        # además quedó anotado, para que nada desaparezca a medio cerrar.
        suyo = str(fila.get("resultado") or "").strip()
        if not suyo:
            if s.estado == CANCELADA:
                journal.actualizar_resultado(s.id_fila, "no ejecutada", 0.0, s.detalle)
            elif s.cerrada and s.pnl is not None:
                journal.actualizar_resultado(s.id_fila, s.estado, round(s.pnl, 8), s.detalle)
        hechos.append(s)
    return hechos
