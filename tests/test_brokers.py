"""Los brókeres: sobre todo, que las protecciones no se puedan saltar.

Aquí un fallo cuesta dinero de verdad, así que estos tests no comprueban que el código
«funcione»: comprueban que se NIEGUE a funcionar cuando toca.
"""
import json

import pytest

import config
from brokers.alpaca_broker import AlpacaBroker
from brokers.base import ENTORNOS, Broker, Orden, OrdenRechazada, Resultado
from brokers.binance_broker import BinanceBroker, id_de_orden

ORDEN = Orden(simbolo="BTCUSDT", lado="COMPRAR", cantidad=0.001, precio=56000.0,
              stop=54000.0, stop_limite=53900.0, take_profit=60000.0, notional=56.0,
              quote="USDT")
PEQUENA = Orden(**{**ORDEN.__dict__, "cantidad": 0.0005, "notional": 28.0})


@pytest.fixture(autouse=True)
def claves_de_mentira(monkeypatch):
    """Claves falsas para todos los entornos, para no depender del PC."""
    monkeypatch.setattr(config, "secret_available", lambda n: True)
    monkeypatch.setattr(config, "get_secret", lambda n, **kw: f"falsa-{n}")


class Respuesta:
    def __init__(self, cuerpo, status=200):
        self._cuerpo, self.status_code = cuerpo, status
        self.text = json.dumps(cuerpo)

    def json(self):
        return self._cuerpo


def NO_EXISTE():
    """Lo que contesta Binance por una orden que no existe: el caso normal antes de mandar."""
    return Respuesta({"code": -2013, "msg": "Order does not exist."}, 400)


class Transporte:
    """Se queda con lo que se mandó, para poder mirarlo."""

    def __init__(self, *respuestas, previa=None):
        """`previa` contesta la comprobación de «¿ya mandé esta orden?».

        Va aparte de la cola porque esa consulta ocurre ANTES de todo lo demás, y meterla en
        la cola obligaba a cada test a saber en qué posición cae. Por defecto dice «no
        existe», que es el caso normal de una orden que todavía no se ha mandado.
        """
        self.respuestas = list(respuestas)
        self.previa = previa if previa is not None else NO_EXISTE()
        self.llamadas = []
        self._pregunto = False

    def request(self, metodo, url, **kw):
        self.llamadas.append({"metodo": metodo, "url": url, **kw})
        if metodo == "GET" and "origClientOrderId=" in url and not self._pregunto:
            self._pregunto = True
            return self.previa
        return self.respuestas.pop(0) if self.respuestas else Respuesta({"orderId": 1})


def envio(t, n=0):
    """La n-ésima llamada que MANDA algo, saltándose la comprobación previa.

    Los tests miran lo que se envió; que antes haya una consulta es un detalle de cómo se
    evita comprar dos veces, no algo que cada test deba contar.
    """
    envios = [ll for ll in t.llamadas if ll["metodo"] != "GET"]
    return envios[n]


def binance(transporte=None, **kw):
    b = BinanceBroker(ENTORNOS["binance_testnet"], **kw)
    b._sesion = transporte or Transporte()
    return b


def alpaca(transporte=None, **kw):
    b = AlpacaBroker(ENTORNOS["alpaca_paper"], **kw)
    b._sesion = transporte or Transporte()
    return b


# ---------------- El tope no se puede saltar ----------------

def test_una_orden_por_encima_del_tope_no_sale():
    b = binance(max_order_usd=50)
    grande = Orden(**{**ORDEN.__dict__, "notional": 50.01})
    with pytest.raises(OrdenRechazada, match="tope por orden"):
        b.place_entry(grande)
    assert b._sesion.llamadas == [], "no se llegó a llamar a la API"


@pytest.mark.parametrize("capital,riesgo", [(100, 1), (1_000, 2), (100_000, 5),
                                            (1_000_000, 10)])
def test_con_cualquier_capital_el_tope_aguanta(capital, riesgo, monkeypatch, tmp_path):
    """El criterio del RF7: da igual lo que calcule la regla de riesgo."""
    import decision as dec

    monkeypatch.setattr(config, "JOURNAL_DB", str(tmp_path / "b.db"))
    answers = {"direccion": {"choice": "long", "confidence": 0.9,
                             "probabilities": {"long": 0.9, "short": 0.05, "no_operar": 0.05}},
               "fuerza_tendencia": {"score": 3.5}, "noticia_negativa": {"noul": 0.05},
               "sentimiento_favorable": {"noul": 0.9}, "sobreextendido": {"noul": 0.1}}
    d = dec.decidir(answers, {"precio": 56000.0, "atr14": 800.0, "atr_pct": 1.4},
                    {"base": "BTC", "quote": "USDT", "step_size": "0.00001",
                     "tick_size": "0.01", "min_qty": "0.00001", "min_notional": "5"},
                    dec.Perfil(capital=capital, riesgo_pct=riesgo), "BTCUSDT")
    if d["accion"] != "COMPRAR":
        pytest.skip("con estos números la regla no compra")

    b = binance(max_order_usd=50)
    orden = Orden.desde_decision("BTCUSDT", d)
    if orden.notional > 50:
        with pytest.raises(OrdenRechazada):
            b.place_entry(orden)
        assert b._sesion.llamadas == []
    else:
        b.place_entry(orden)
        assert orden.notional <= 50


def test_ninguna_subclase_sobrescribe_las_puertas():
    """`place_entry`, `place_exits` y `cancel_open` son concretos en la base y nadie los pisa.

    Se recorren TODAS las subclases, no una lista escrita a mano, para que un bróker nuevo
    no pueda colarse sin que este test se entere.
    """
    def todas(cls):
        for sub in cls.__subclasses__():
            yield sub
            yield from todas(sub)

    # Solo las del paquete: las que definen otros tests (espías, dobles) no cuentan, y si se
    # cuelan hacen que este test pase o falle según el orden del archivo, que fue lo que pasó.
    subclases = [c for c in todas(Broker) if c.__module__.startswith("brokers")]
    assert len(subclases) >= 2, "si no hay subclases, este test no prueba nada"
    for sub in subclases:
        for puerta in ("place_entry", "place_exits", "_comprobar", "revisar"):
            assert puerta not in sub.__dict__, f"{sub.__name__} sobrescribe {puerta}"


def test_las_dos_puertas_comprueban_de_verdad():
    """No se mira el código: se cuenta si `_comprobar` corrió."""
    corridas = []

    class Espia(BinanceBroker):
        def _comprobar(self, orden):
            corridas.append(orden)
            super()._comprobar(orden)

    b = Espia(ENTORNOS["binance_testnet"])
    b._sesion = Transporte(Respuesta({"orderId": 1}), Respuesta({"orderListId": 2}))
    b.place_entry(PEQUENA)
    b.place_exits(PEQUENA)
    assert len(corridas) == 2


def test_el_real_esta_apagado_por_defecto():
    b = BinanceBroker(ENTORNOS["binance_real"], trading_enabled=False)
    b._sesion = Transporte()
    with pytest.raises(OrdenRechazada, match="apagadas"):
        b.place_entry(PEQUENA)
    assert b._sesion.llamadas == []


def test_sin_claves_no_se_intenta_nada(monkeypatch):
    monkeypatch.setattr(config, "secret_available", lambda n: False)
    b = binance()
    with pytest.raises(OrdenRechazada, match="Faltan las claves"):
        b.place_entry(PEQUENA)
    assert b._sesion.llamadas == []


@pytest.mark.parametrize("stop", [56000.0, 56500.0])
def test_un_stop_que_no_protege_se_rechaza(stop):
    b = binance()
    mala = Orden(**{**PEQUENA.__dict__, "stop": stop})
    with pytest.raises(OrdenRechazada, match="no protegería nada"):
        b.place_entry(mala)


@pytest.mark.parametrize("campo,valor", [("cantidad", 0), ("cantidad", -1), ("precio", 0)])
def test_numeros_imposibles(campo, valor):
    b = binance()
    with pytest.raises(OrdenRechazada, match="mayores que cero"):
        b.place_entry(Orden(**{**PEQUENA.__dict__, campo: valor}))


def test_las_salidas_tambien_se_comprueban():
    """Vender sin arriesgar dinero nuevo, pero con números absurdos, deja la posición sola."""
    b = binance()
    with pytest.raises(OrdenRechazada):
        b.place_exits(Orden(**{**PEQUENA.__dict__, "cantidad": 0}))


# ---------------- Idempotencia ----------------

def test_la_misma_orden_lleva_el_mismo_id():
    assert id_de_orden(ORDEN) == id_de_orden(Orden(**ORDEN.__dict__))


def test_una_orden_distinta_lleva_otro_id():
    otra = Orden(**{**ORDEN.__dict__, "precio": 56001.0})
    assert id_de_orden(ORDEN) != id_de_orden(otra)


def test_el_doble_clic_no_manda_una_segunda_orden():
    """Dos clics seguidos: el primero compra, el segundo se para en la comprobación previa.

    El id es el mismo porque sale de los números de la orden, y ese id es justo lo que
    permite reconocer el segundo clic antes de mandar nada.
    """
    class DosClics(Transporte):
        """Después de la primera compra, preguntar por ese id devuelve la orden."""

        puesta = None

        def request(self, metodo, url, **kw):
            self.llamadas.append({"metodo": metodo, "url": url, **kw})
            if metodo == "GET" and "origClientOrderId=" in url:
                return (Respuesta(self.puesta) if self.puesta else NO_EXISTE())
            self.puesta = {"orderId": 7, "status": "FILLED"}
            return Respuesta(self.puesta)

    t = DosClics()
    b = binance(t)
    primero = b.place_entry(PEQUENA)
    segundo = b.place_entry(PEQUENA)

    ids = [l["url"].split("newClientOrderId=")[1].split("&")[0]
           for l in t.llamadas if "newClientOrderId=" in l["url"]]
    assert len(ids) == 1, "solo salió una orden"
    assert primero.ok and primero.id_broker == "7"
    assert segundo.ok and segundo.estado == "ya_estaba"
    assert segundo.id_broker == "7", "es la misma orden, no otra"
    assert "no se ha duplicado" in segundo.mensaje


def test_el_id_cabe_en_lo_que_acepta_binance():
    largo = id_de_orden(ORDEN)
    assert len(largo) <= 36
    assert largo.isalnum(), "sin caracteres raros"


# ---------------- La firma ----------------

def test_se_firma_exactamente_la_cadena_que_se_manda():
    """Firmar un diccionario y mandar otro es el fallo clásico, y no da pistas."""
    import hashlib
    import hmac
    import urllib.parse

    t = Transporte(Respuesta({"orderId": 1, "status": "NEW"}))
    binance(t).place_entry(PEQUENA)

    url = envio(t)["url"]
    cadena, firma = url.split("?", 1)[1].rsplit("&signature=", 1)
    esperada = hmac.new(b"falsa-BINANCE_TESTNET_API_SECRET", cadena.encode(),
                        hashlib.sha256).hexdigest()
    assert firma == esperada

    params = dict(urllib.parse.parse_qsl(cadena))
    assert "timestamp" in params and "recvWindow" in params, "van firmados"
    assert "signature" not in params


def test_la_clave_viaja_en_la_cabecera_y_no_en_la_url():
    t = Transporte(Respuesta({"orderId": 1}))
    binance(t).place_entry(PEQUENA)
    llamada = envio(t)
    assert llamada["headers"]["X-MBX-APIKEY"] == "falsa-BINANCE_TESTNET_API_KEY"
    assert "falsa-BINANCE_TESTNET_API_KEY" not in llamada["url"]
    assert "falsa-BINANCE_TESTNET_API_SECRET" not in llamada["url"]


def test_ningun_secreto_acaba_en_lo_que_se_guarda():
    """`crudo` va a la bitácora: no puede llevar claves."""
    t = Transporte(Respuesta({"code": -1022, "msg": "Signature for this request is not valid."},
                             400))
    r = binance(t).place_entry(PEQUENA)
    guardado = json.dumps(r.crudo) + r.mensaje
    assert "falsa-" not in guardado


# ---------------- Lo que se manda ----------------

def test_la_entrada_es_una_limite_de_compra():
    import urllib.parse

    t = Transporte(Respuesta({"orderId": 9, "status": "NEW"}))
    binance(t).place_entry(PEQUENA)
    p = dict(urllib.parse.parse_qsl(envio(t)["url"].split("?", 1)[1]))

    assert (p["symbol"], p["side"], p["type"], p["timeInForce"]) == \
           ("BTCUSDT", "BUY", "LIMIT", "GTC")
    assert float(p["price"]) == PEQUENA.precio
    assert float(p["quantity"]) == PEQUENA.cantidad


def test_la_oco_pone_el_take_profit_arriba_y_el_stop_abajo():
    import urllib.parse

    t = Transporte(Respuesta({"orderListId": 3, "listOrderStatus": "EXECUTING"}))
    binance(t).place_exits(PEQUENA)
    p = dict(urllib.parse.parse_qsl(envio(t)["url"].split("?", 1)[1]))

    assert "/v3/orderList/oco" in envio(t)["url"], "el endpoint vigente, no el deprecated"
    assert p["side"] == "SELL"
    assert p["aboveType"] == "LIMIT_MAKER"
    assert float(p["abovePrice"]) == PEQUENA.take_profit
    assert p["belowType"] == "STOP_LOSS_LIMIT"
    assert float(p["belowStopPrice"]) == PEQUENA.stop
    assert float(p["belowPrice"]) == PEQUENA.stop_limite
    assert float(p["abovePrice"]) > float(p["belowStopPrice"])


def test_los_numeros_van_sin_notacion_cientifica():
    """Binance rechaza '1E-08'."""
    import urllib.parse

    t = Transporte(Respuesta({"orderId": 1}))
    minuscula = Orden(**{**PEQUENA.__dict__, "cantidad": 0.00000001})
    binance(t).place_entry(minuscula)
    p = dict(urllib.parse.parse_qsl(envio(t)["url"].split("?", 1)[1]))
    assert p["quantity"] == "0.00000001"
    assert "e" not in p["quantity"].lower()


# ---------------- Alpaca ----------------

def test_alpaca_manda_entrada_y_salidas_de_una_vez():
    """Con acciones enteras: la fracción no puede llevar salidas y se rechaza antes."""
    t = Transporte(Respuesta({"id": "abc", "status": "accepted"}))
    entera = Orden(**{**PEQUENA.__dict__, "cantidad": 2.0, "precio": 20.0, "notional": 40.0,
                      "stop": 18.0, "stop_limite": 17.9, "take_profit": 25.0})
    alpaca(t).place_entry(entera)
    cuerpo = envio(t)["json"]

    assert cuerpo["order_class"] == "bracket"
    assert cuerpo["side"] == "buy" and cuerpo["type"] == "limit"
    assert float(cuerpo["take_profit"]["limit_price"]) == entera.take_profit
    assert float(cuerpo["stop_loss"]["stop_price"]) == entera.stop


def test_alpaca_no_manda_un_segundo_paso():
    t = Transporte()
    entera = Orden(**{**PEQUENA.__dict__, "cantidad": 2.0, "precio": 20.0, "notional": 40.0,
                      "stop": 18.0, "stop_limite": 17.9, "take_profit": 25.0})
    r = alpaca(t).place_exits(entera)
    assert r.ok
    assert t.llamadas == [], "no hay segunda petición"
    assert "ya están puestas" in r.mensaje


def test_alpaca_cancela_solo_el_simbolo_pedido():
    """`DELETE /v2/orders` cancelaría TODO, de todos los símbolos. No es lo que pide el botón."""
    t = Transporte(Respuesta([{"id": "a"}, {"id": "b"}]), Respuesta({}), Respuesta({}))
    r = alpaca(t).cancel_open("AAPL")

    assert t.llamadas[0]["params"] == {"status": "open", "symbols": "AAPL"}
    assert [l["metodo"] for l in t.llamadas[1:]] == ["DELETE", "DELETE"]
    assert all(l["url"].endswith(("/a", "/b")) for l in t.llamadas[1:])
    assert r.ok and "2" in r.mensaje


def test_alpaca_sin_nada_abierto_no_es_un_error():
    r = alpaca(Transporte(Respuesta([]))).cancel_open("AAPL")
    assert r.ok and r.estado == "sin_ordenes"


def test_alpaca_tambien_tiene_tope():
    """El tope se mira ANTES que lo de las fracciones: es la protección de más arriba."""
    with pytest.raises(OrdenRechazada, match="tope por orden"):
        alpaca(max_order_usd=10).place_entry(PEQUENA)


# ---------------- Los rechazos, en cristiano ----------------

@pytest.mark.parametrize("msg,espera", [
    ("Account has insufficient balance for requested action.", "saldo suficiente"),
    ("Filter failure: MIN_NOTIONAL", "demasiado pequeña"),
    ("Filter failure: LOT_SIZE", "escalón"),
    ("Filter failure: PERCENT_PRICE_BY_SIDE", "lejos del precio"),
    ("Order would immediately match and take.", "al otro lado del precio"),
    ("Timestamp for this request is outside of the recvWindow.", "reloj del PC"),
])
def test_los_rechazos_de_binance_se_entienden(msg, espera):
    t = Transporte(Respuesta({"code": -1013, "msg": msg}, 400))
    r = binance(t).place_entry(PEQUENA)
    assert not r.ok
    assert espera in r.mensaje
    assert msg not in r.mensaje, "no se le enseña el mensaje crudo de la API"


def test_cancelar_sin_nada_abierto_no_asusta():
    t = Transporte(Respuesta({"code": -2011, "msg": "Unknown order sent."}, 400))
    r = binance(t).cancel_open("BTCUSDT")
    assert r.ok and "No había ninguna orden abierta" in r.mensaje


# ---------------- El orden de los dos pasos ----------------

def test_en_binance_la_oco_es_un_segundo_paso():
    """Para vender hay que tener antes lo que se vende: son dos peticiones, no una."""
    t = Transporte(Respuesta({"orderId": 1, "status": "NEW"}),
                   Respuesta({"orderListId": 2, "listOrderStatus": "EXECUTING"}))
    b = binance(t)
    b.place_entry(PEQUENA)
    b.place_exits(PEQUENA)

    assert len([ll for ll in t.llamadas if ll["metodo"] != "GET"]) == 2
    assert "/v3/order?" in envio(t)["url"], "primero la entrada"
    assert "/v3/orderList/oco" in envio(t, 1)["url"], "y después las salidas"


def test_la_entrada_y_la_oco_llevan_ids_distintos():
    assert id_de_orden(PEQUENA) != id_de_orden(PEQUENA, "oco")


# ---------------- Las fracciones de acción no se pueden proteger ----------------
#
# Comprobado contra la API paper de Alpaca, no leído en la documentación:
#   fracción + bracket + gtc -> "fractional orders must be DAY orders"
#   fracción + bracket + day -> "fractional orders must have order_class=simple"
# O sea, una fracción solo puede ir sola, sin stop loss y sin take profit.

@pytest.mark.parametrize("cantidad", [0.117, 0.5, 1.5, 2.001])
def test_alpaca_no_manda_una_fraccion_sin_proteger(cantidad):
    t = Transporte()
    orden = Orden(**{**PEQUENA.__dict__, "quote": "USD", "cantidad": cantidad, "precio": 340.0,
                     "notional": cantidad * 340.0, "stop": 320.0, "stop_limite": 319.0,
                     "take_profit": 380.0})
    with pytest.raises(OrdenRechazada, match="fracción de acción"):
        alpaca(t, max_order_usd=10_000).place_entry(orden)
    assert t.llamadas == [], "ni se intenta"


def test_el_mensaje_dice_cuanto_dinero_haria_falta():
    orden = Orden(**{**PEQUENA.__dict__, "cantidad": 0.117, "precio": 340.0,
                     "notional": 39.8, "stop": 320.0, "stop_limite": 319.0,
                     "take_profit": 380.0})
    with pytest.raises(OrdenRechazada) as e:
        alpaca(max_order_usd=10_000).place_entry(orden)
    assert "340 USD" in str(e.value), "el precio de una acción entera"


def test_con_acciones_enteras_si_va_y_lleva_las_dos_salidas():
    t = Transporte(Respuesta({"id": "abc", "status": "accepted"}))
    orden = Orden(**{**PEQUENA.__dict__, "cantidad": 2.0, "precio": 20.0, "notional": 40.0,
                     "stop": 18.0, "stop_limite": 17.9, "take_profit": 25.0})
    alpaca(t, max_order_usd=10_000).place_entry(orden)

    cuerpo = envio(t)["json"]
    assert cuerpo["qty"] == "2", "entera, sin decimales que Alpaca rechace"
    assert cuerpo["order_class"] == "bracket" and cuerpo["time_in_force"] == "gtc"


# ---------------- Un id repetido no es siempre un doble clic ----------------
#
# Comprobado contra la API paper de Alpaca: un client_order_id usado NO se libera al cancelar
# la orden. Como el id sale del contenido, una orden cancelada bloqueaba esa misma orden para
# siempre, y la app decía "ya estaba puesta" sin que hubiera ninguna. Así que ante un id
# repetido se pregunta por la anterior y se decide con la respuesta.

def test_si_la_anterior_sigue_viva_es_un_doble_clic():
    t = Transporte(previa=Respuesta({"orderId": 55, "status": "NEW"}))
    r = binance(t).place_entry(PEQUENA)

    assert r.ok and r.estado == "ya_estaba"
    assert r.id_broker == "55", "se devuelve la orden que ya estaba"
    assert len(t.llamadas) == 1, "preguntó y no mandó nada"


@pytest.mark.parametrize("estado", ["CANCELED", "EXPIRED", "REJECTED"])
def test_si_la_anterior_esta_muerta_se_reintenta_con_otro_id(estado):
    """Axel cancela y vuelve a intentar: tiene que poder."""
    import urllib.parse

    # La comprobación previa encuentra la orden muerta; después sale la nueva.
    t = Transporte(Respuesta({"orderId": 56, "status": "NEW"}),
                   previa=Respuesta({"orderId": 55, "status": estado}))
    r = binance(t).place_entry(PEQUENA)

    assert r.ok and r.id_broker == "56", "se colocó una nueva"
    quemado = dict(urllib.parse.parse_qsl(
        t.llamadas[0]["url"].split("?", 1)[1])).get("origClientOrderId")
    puesto = dict(urllib.parse.parse_qsl(
        envio(t)["url"].split("?", 1)[1])).get("newClientOrderId")
    assert quemado and puesto and quemado != puesto, "con un id distinto del quemado"


def test_si_el_id_sigue_repitiendose_se_rinde_y_lo_dice():
    # La comprobación previa ve una muerta (así que toca reintentar), y después Binance
    # sigue diciendo «repetido» a cada POST: una carrera con otra pestaña, por ejemplo.
    muerta = Respuesta({"orderId": 1, "status": "CANCELED"})
    duplicada = Respuesta({"code": -2010, "msg": "Duplicate order sent."}, 400)
    t = Transporte(*([duplicada, muerta] * 4), previa=muerta)
    r = binance(t).place_entry(PEQUENA)

    assert not r.ok
    assert "varios intentos" in r.mensaje


def test_alpaca_reconoce_el_texto_que_devuelve_de_verdad():
    """El mensaje real es «client_order_id must be unique», que no lleva «exist»."""
    t = Transporte(Respuesta({"message": "client_order_id must be unique"}, 422),
                   Respuesta({"id": "yaestaba", "status": "accepted"}))
    entera = Orden(**{**PEQUENA.__dict__, "cantidad": 2.0, "precio": 20.0, "notional": 40.0,
                      "stop": 18.0, "stop_limite": 17.9, "take_profit": 25.0})
    r = alpaca(t).place_entry(entera)

    assert r.ok and r.estado == "ya_estaba"
    assert r.id_broker == "yaestaba"


def test_alpaca_reintenta_si_la_anterior_estaba_cancelada():
    t = Transporte(Respuesta({"message": "client_order_id must be unique"}, 422),
                   Respuesta({"id": "vieja", "status": "canceled"}),
                   Respuesta({"id": "nueva", "status": "accepted"}))
    entera = Orden(**{**PEQUENA.__dict__, "cantidad": 2.0, "precio": 20.0, "notional": 40.0,
                      "stop": 18.0, "stop_limite": 17.9, "take_profit": 25.0})
    r = alpaca(t).place_entry(entera)

    assert r.ok and r.id_broker == "nueva"
    assert envio(t, -1)["json"]["client_order_id"] != envio(t)["json"]["client_order_id"]


# ---------------- Ante la duda, no se manda otra ----------------
#
# `_buscar` devolviendo None significaba a la vez «no existe» y «no pude preguntar». El
# código asumía lo primero y reintentaba con un id nuevo: con un timeout o un límite de
# peticiones, eso son DOS compras.

@pytest.mark.parametrize("fallo", [
    Respuesta({"code": -1003, "msg": "Too many requests."}, 429),
    Respuesta({"code": -2015, "msg": "Invalid API-key, IP, or permissions."}, 401),
    Respuesta({"msg": "gateway timeout"}, 504),
])
def test_si_no_se_puede_comprobar_no_se_manda_otra(fallo):
    t = Transporte(previa=fallo)
    r = binance(t).place_entry(PEQUENA)

    assert not r.ok
    assert r.estado == "en_duda"
    assert "no la he mandado" in r.mensaje
    assert len(t.llamadas) == 1, "no se mandó nada después de no poder preguntar"
    assert all(ll["metodo"] == "GET" for ll in t.llamadas), "ninguna fue un POST"


def test_si_la_red_se_cae_al_comprobar_tampoco():
    class Caido(Transporte):
        def request(self, metodo, url, **kw):
            self.llamadas.append({"metodo": metodo, "url": url, **kw})
            raise OSError("la red se fue")

    t = Caido()
    r = binance(t).place_entry(PEQUENA)
    assert not r.ok and r.estado == "en_duda"
    assert len(t.llamadas) == 1, "no se mandó la orden a ciegas"


def test_alpaca_solo_toma_el_404_como_no_existe():
    t = Transporte(Respuesta({"message": "client_order_id must be unique"}, 422),
                   Respuesta({"message": "forbidden"}, 403))
    entera = Orden(**{**PEQUENA.__dict__, "cantidad": 2.0, "precio": 20.0, "notional": 40.0,
                      "stop": 18.0, "stop_limite": 17.9, "take_profit": 25.0})
    r = alpaca(t).place_entry(entera)

    assert not r.ok and r.estado == "en_duda"


# ---------------- Números que no cuadran ----------------

def test_la_oco_vende_lo_que_quedara_tras_la_comision():
    """`decision.py` calcula una cantidad de venta menor. Venderla entera deja la OCO sin saldo."""
    import urllib.parse

    t = Transporte(Respuesta({"orderListId": 1, "listOrderStatus": "EXECUTING"}))
    orden = Orden(**{**PEQUENA.__dict__, "cantidad": 0.001, "cantidad_venta": 0.00099})
    binance(t).place_exits(orden)

    p = dict(urllib.parse.parse_qsl(envio(t)["url"].split("?", 1)[1]))
    assert float(p["quantity"]) == 0.00099, "lo que habrá, no lo que se compró"


def test_el_objetivo_tiene_que_estar_por_encima_de_la_entrada():
    with pytest.raises(OrdenRechazada, match="nace perdiendo"):
        binance().place_entry(Orden(**{**PEQUENA.__dict__, "take_profit": 55_000.0}))


def test_el_limite_del_stop_no_puede_estar_por_encima_del_disparo():
    with pytest.raises(OrdenRechazada, match="no se ejecutaría"):
        binance().place_entry(Orden(**{**PEQUENA.__dict__, "stop_limite": 54_500.0}))


@pytest.mark.parametrize("quote", ["BTC", "ETH", "BNB"])
def test_un_par_que_no_cotiza_en_dolares_no_se_opera(quote):
    """El tope está en dólares. Con ETHBTC, «0.001 BTC» vs «50 USD» lo deja inoperante."""
    with pytest.raises(OrdenRechazada, match="no en dólares"):
        binance().place_entry(Orden(**{**PEQUENA.__dict__, "quote": quote}))


def test_el_tope_se_lee_cada_vez_y_la_basura_no_lo_anula(monkeypatch):
    """`60 > nan` es False: un nan en la variable desactivaba el tope en silencio."""
    import config

    for basura in ("nan", "inf", "-5", "0", "abc"):
        monkeypatch.setattr(config, "_leer_variable", lambda n, v=basura: v)
        assert config._tope_por_orden() == config.TOPE_POR_DEFECTO, basura


def test_el_tope_lee_de_verdad_la_variable():
    """Que el tope se LEA, no solo que exista la función.

    Sin esto, sustituir `_tope_por_orden` por `lambda: 50.0` (una función que ignora su
    variable, que es exactamente el fallo original) dejaba la suite entera en verde.
    """
    import os
    from unittest import mock

    import config

    with mock.patch.dict(os.environ, {"MAX_ORDER_USD": "137.5"}):
        assert config._tope_por_orden() == 137.5
    with mock.patch.dict(os.environ, {"MAX_ORDER_USD": "12"}):
        assert config._tope_por_orden() == 12.0


def test_el_interruptor_del_real_lee_de_verdad_la_variable():
    import os
    from unittest import mock

    import config

    with mock.patch.dict(os.environ, {"TRADING_ENABLED": "true"}):
        assert config.trading_real_habilitado() is True
    for apagado in ("false", "0", "no", ""):
        with mock.patch.dict(os.environ, {"TRADING_ENABLED": apagado}):
            assert config.trading_real_habilitado() is False, apagado


def test_el_tope_llega_desde_la_variable_hasta_el_rechazo():
    """El camino entero: variable -> bróker -> orden rechazada."""
    import os
    from unittest import mock

    with mock.patch.dict(os.environ, {"MAX_ORDER_USD": "20"}):
        b = BinanceBroker(ENTORNOS["binance_testnet"])
        b._sesion = Transporte()
        with pytest.raises(OrdenRechazada, match="20.00 USD"):
            b.place_entry(PEQUENA)        # son 28 USD
        assert b._sesion.llamadas == []


def test_sin_saber_en_que_cotiza_el_par_no_se_opera():
    """Un `quote` por defecto sería un defecto que ABRE: con ETHBTC dejaría pasar el tope."""
    with pytest.raises(OrdenRechazada, match="No sé en qué moneda cotiza"):
        binance().place_entry(Orden(**{**PEQUENA.__dict__, "quote": ""}))


def test_desde_decision_sin_filtros_no_inventa_la_moneda():
    """Con ETHBTC y sin filtros, un «USDT» por defecto dejaría pasar el tope."""
    d = {"cantidad": 1.0, "entrada": 10.0, "stop": 9.0, "take_profit": 12.0, "notional": 10.0}
    assert Orden.desde_decision("ETHBTC", d).quote == ""


def test_una_orden_ya_llena_no_se_vuelve_a_comprar():
    """El fallo que solo salió hablando con testnet el 11-12-2026.

    La documentación de Binance dice que un `newClientOrderId` repetido se acepta «solo
    cuando el anterior ya se llenó». Leído como protección, parece que repetir el id impide
    duplicar; lo que de verdad significa es lo contrario: en cuanto la compra se ejecuta, el
    id queda libre y la misma orden entra otra vez sin una queja. Me salieron dos compras.
    """
    t = Transporte(previa=Respuesta({"orderId": 3194982, "status": "FILLED",
                                     "clientOrderId": "jevX", "executedQty": "0.00104"}))
    r = binance(t).place_entry(PEQUENA)

    assert r.ok and r.estado == "ya_estaba"
    assert "FILLED" in r.mensaje
    assert len(t.llamadas) == 1, "preguntó y se detuvo"
    assert t.llamadas[0]["metodo"] == "GET", "no mandó ningún POST"


@pytest.mark.parametrize("estado", ["NEW", "PARTIALLY_FILLED", "FILLED"])
def test_ningun_estado_de_una_orden_previa_deja_comprar_otra_vez(estado):
    t = Transporte(previa=Respuesta({"orderId": 7, "status": estado}))
    r = binance(t).place_entry(PEQUENA)

    assert r.estado == "ya_estaba", f"con {estado} se mandó una segunda compra"
    assert not any(ll["metodo"] == "POST" for ll in t.llamadas)


def test_si_no_hay_nada_previo_la_orden_sale():
    """La otra mitad: la comprobación no puede bloquear las órdenes legítimas."""
    t = Transporte(Respuesta({"orderId": 55, "status": "NEW"}))
    r = binance(t).place_entry(PEQUENA)

    assert r.ok and r.estado == "NEW" and r.id_broker == "55"
    assert [ll["metodo"] for ll in t.llamadas] == ["GET", "POST"]


def test_un_rechazo_por_saldo_no_se_cuenta_como_duplicado():
    """-2010 es NEW_ORDER_REJECTED y tambien sale por saldo insuficiente.

    Si se tomara por duplicado, la respuesta seria `ok=True, "ya estaba puesta"`: la app le
    diria a Axel que su orden entro cuando Binance la rechazo. Es el mismo error de fondo que
    un PnL optimista, y aqui se nota mas porque decide si vuelve a intentarlo.
    """
    from brokers.binance_broker import _ErrorDeBinance

    e = _ErrorDeBinance({"code": -2010,
                         "msg": "Account has insufficient balance for requested action."})
    assert not e.es_duplicada

    r = e.como_resultado("cli-1")
    assert r.ok is False
    assert r.estado == "rechazada"
    assert "saldo suficiente" in r.mensaje
    assert "ya estaba" not in r.mensaje


def test_un_rechazo_por_saldo_no_reintenta_ni_manda_una_segunda_orden():
    """De punta a punta y con el codigo que de verdad manda Binance.

    El test de arriba mira el error aislado. Este comprueba la CONSECUENCIA: que un -2010 por
    saldo no dispare el camino de los duplicados, que reintenta con un id nuevo. Si alguien
    añade el codigo a `es_duplicada`, aqui salen varios POST y el mensaje cambia.

    (El GET previo si ocurre: es la consulta de «¿ya mande esta orden?», que pasa siempre.)
    """
    t = Transporte(Respuesta({"code": -2010,
                              "msg": "Account has insufficient balance for requested action."},
                             400))
    r = binance(t).place_entry(PEQUENA)

    assert not r.ok
    assert r.estado == "rechazada"
    assert "saldo suficiente" in r.mensaje
    metodos = [c["metodo"] for c in t.llamadas]
    assert metodos.count("POST") == 1, f"no debe reintentar, y mando {metodos}"


def test_un_duplicado_de_verdad_si_se_reconoce():
    from brokers.binance_broker import _ErrorDeBinance

    for msg in ("Duplicate order sent.", "The clOrdId is already in use."):
        e = _ErrorDeBinance({"code": -2010, "msg": msg})
        assert e.es_duplicada, msg
        assert e.como_resultado("cli-1").ok is True


def test_cancelar_en_la_cuenta_real_tambien_esta_apagado():
    """Cancelar no mueve dinero nuevo, y por eso se habia quedado fuera de la puerta.

    No es inofensivo: en una posicion viva las ordenes abiertas SON el stop y el objetivo, y
    cancelarlas la deja desnuda. El camino existia de verdad, no en teoria: `app.py` saca el
    entorno de la ORDEN guardada en la bitacora, no del selector, asi que una fila vieja con
    `entorno = binance_real` lo abria aunque la pantalla ya no deje elegir el real.
    """
    b = BinanceBroker(ENTORNOS["binance_real"], trading_enabled=False)
    b._sesion = Transporte()

    with pytest.raises(OrdenRechazada) as e:
        b.cancel_open("BTCUSDT")
    assert "apagado" in str(e.value).lower()


def test_con_dinero_de_mentira_cancelar_sigue_funcionando():
    """La puerta no puede estropear el caso normal, que es el unico que Axel usa hoy."""
    t = Transporte(Respuesta([], 200), Respuesta([], 200))
    r = binance(t).cancel_open("BTCUSDT")
    assert r.ok or r.estado != "rechazada"
