"""Pruebas del seguimiento de órdenes (#23).

Lo que se prueba aquí es sobre todo lo que NO debe pasar: dar por cerrada una operación que
sigue viva, inventarse un número cuando el bróker no contestó, o pisarle a Axel lo que anotó
a mano. Este módulo escribe en la bitácora y su PnL alimenta el tope de pérdida diaria.
"""
import pytest

import config
import journal
import seguimiento as sg
from brokers.base import NoPudePreguntar, Resultado


class BrokerFalso:
    """Un bróker de mentira al que se le dice qué contestar a cada cosa."""

    def __init__(self, entrada=None, lista=None, patas=(), fills=None, revienta=None):
        self.entrada, self.lista, self.patas = entrada, lista, list(patas)
        self.fills = fills or {}
        self.revienta = revienta
        self.preguntas = []

    def get_order(self, simbolo, id_broker):
        self.preguntas.append(("order", id_broker))
        if self.revienta == "order":
            raise NoPudePreguntar("se cayó la red")
        for r in self.patas:
            if r.id_broker == str(id_broker):
                return r
        return self.entrada

    def get_order_list(self, simbolo, id_lista):
        self.preguntas.append(("list", id_lista))
        if self.revienta == "list":
            raise NoPudePreguntar("se cayó la red")
        return self.lista

    def get_fills(self, simbolo, id_broker):
        if self.revienta == "fills":
            raise NoPudePreguntar("no pude leer las ejecuciones")
        return self.fills.get(str(id_broker), [])


def orden(estado, id_="100", tipo=""):
    return Resultado(ok=True, id_broker=id_, estado=estado, crudo={"status": estado,
                                                                   "type": tipo})


def oco(ids=("201", "202"), estado="EXECUTING"):
    return Resultado(ok=True, id_broker="999", estado=estado,
                     crudo={"orders": [{"orderId": i} for i in ids]})


FILA = {"id": 1, "simbolo": "BTCUSDT", "orden_id": "100", "salidas_id": "999",
        "quote": "USDT", "salidas_crudo": {}, "resultado": None}


# ------------------------------------------------------------------ estados

def test_la_entrada_todavia_sin_llenar():
    b = BrokerFalso(entrada=orden("NEW"))
    s = sg.revisar_fila(b, FILA)
    assert s.estado == sg.SIN_LLENAR and not s.cerrada
    assert ("list", "999") not in b.preguntas, "ni se molesta en mirar las salidas"


def test_la_entrada_cancelada_no_es_ni_ganada_ni_perdida():
    s = sg.revisar_fila(BrokerFalso(entrada=orden("CANCELED")), FILA)
    assert s.estado == sg.CANCELADA and s.pnl == 0.0


def test_comprado_y_las_salidas_esperando():
    b = BrokerFalso(entrada=orden("FILLED"), lista=oco(),
                    patas=[orden("NEW", "201"), orden("NEW", "202")])
    s = sg.revisar_fila(b, FILA)
    assert s.estado == sg.EN_POSICION and not s.cerrada


def test_comprado_sin_salidas_puestas_avisa():
    """Una posición abierta sin stop es lo peor que le puede pasar a Axel sin saberlo."""
    s = sg.revisar_fila(BrokerFalso(entrada=orden("FILLED")),
                        {**FILA, "salidas_id": None})
    assert s.estado == sg.EN_POSICION
    assert "sin stop" in s.detalle


def test_cerrada_por_el_objetivo():
    b = BrokerFalso(
        entrada=orden("FILLED"), lista=oco(),
        patas=[orden("FILLED", "201", "LIMIT_MAKER"), orden("EXPIRED", "202")],
        fills={"100": [{"cantidad": 1.0, "precio": 100.0, "comision": 0.0,
                        "moneda_comision": "BTC", "compra": True}],
               "201": [{"cantidad": 1.0, "precio": 120.0, "comision": 0.0,
                        "moneda_comision": "BTC", "compra": False}]})
    s = sg.revisar_fila(b, FILA)
    assert s.estado == sg.GANADA and s.cerrada
    assert s.pnl == pytest.approx(20.0)


def test_cerrada_por_el_stop():
    b = BrokerFalso(
        entrada=orden("FILLED"), lista=oco(),
        patas=[orden("EXPIRED", "201"), orden("FILLED", "202", "STOP_LOSS_LIMIT")],
        fills={"100": [{"cantidad": 1.0, "precio": 100.0, "comision": 0.0,
                        "moneda_comision": "USDT", "compra": True}],
               "202": [{"cantidad": 1.0, "precio": 90.0, "comision": 0.0,
                        "moneda_comision": "USDT", "compra": False}]})
    s = sg.revisar_fila(b, FILA)
    assert s.estado == sg.PERDIDA
    assert s.pnl == pytest.approx(-10.0)


# ------------------------------------------------------------------ el dinero

def test_las_comisiones_en_la_moneda_del_dinero_se_restan():
    pnl = sg.dinero_real(
        [{"cantidad": 1.0, "precio": 100.0, "comision": 0.1, "moneda_comision": "USDT"}],
        [{"cantidad": 1.0, "precio": 120.0, "comision": 0.12, "moneda_comision": "USDT"}],
        "USDT")
    assert pnl == pytest.approx(20.0 - 0.22)


def test_una_comision_en_otra_moneda_se_convierte_a_dinero():
    """Binance puede cobrar en BNB, y eso NO es gratis.

    Antes el bruto se escribía tal cual con una nota al lado, y la nota se perdía por el
    camino: lo que acababa en la bitácora era mejor de lo que fue. Aquí una pérdida de 10
    con 0,01 BNB de comisión a 600 son 16 de pérdida real, un 60 % más.
    """
    pnl = sg.dinero_real(
        [{"cantidad": 1.0, "precio": 100.0, "comision": 0.01, "moneda_comision": "BNB"}],
        [{"cantidad": 1.0, "precio": 90.0, "comision": 0.0, "moneda_comision": "USDT"}],
        "USDT", convertir=lambda s: 600.0)
    assert pnl == pytest.approx(-16.0)


def test_sin_poder_convertir_la_comision_no_hay_cifra():
    """Mejor sin número que con uno optimista: este PnL alimenta el tope de pérdida diaria,
    y creerse una pérdida más pequeña es seguir operando cuando habría que parar."""
    with pytest.raises(sg.DineroDesconocido):
        sg.dinero_real(
            [{"cantidad": 1.0, "precio": 100.0, "comision": 0.01, "moneda_comision": "BNB"}],
            [{"cantidad": 1.0, "precio": 90.0, "comision": 0.0, "moneda_comision": "USDT"}],
            "USDT", convertir=None)
    with pytest.raises(sg.DineroDesconocido):
        sg.dinero_real(
            [{"cantidad": 1.0, "precio": 100.0, "comision": 0.01, "moneda_comision": "BNB"}],
            [{"cantidad": 1.0, "precio": 90.0, "comision": 0.0, "moneda_comision": "USDT"}],
            "USDT", convertir=lambda s: (_ for _ in ()).throw(RuntimeError("sin precio")))


def test_una_orden_llena_sin_ejecuciones_no_vale_cero():
    """Significa que la pregunta salió mal, no que no se moviera dinero.

    Devolvía 0 y la cerraba como «perdida de cero»: la operación desaparecía de las cuentas
    con el dinero real sin contar.
    """
    with pytest.raises(sg.DineroDesconocido):
        sg.dinero_real([], [], "USDT")
    with pytest.raises(sg.DineroDesconocido):
        sg.dinero_real([{"cantidad": 1.0, "precio": 100.0, "comision": 0.0,
                         "moneda_comision": "USDT"}], [], "USDT")


def test_si_no_se_pueden_leer_las_ejecuciones_no_se_inventa_el_dinero():
    b = BrokerFalso(entrada=orden("FILLED"), lista=oco(),
                    patas=[orden("FILLED", "201", "LIMIT_MAKER"), orden("EXPIRED", "202")],
                    revienta="fills")
    s = sg.revisar_fila(b, FILA)
    assert s.estado == sg.GANADA
    assert s.pnl is None, "mejor sin cifra que con una inventada"


# ------------------------------------------------------------------ la bitácora

@pytest.fixture
def bitacora(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "JOURNAL_DB", str(tmp_path / "b.db"))


def _fila_con_orden(resultado=None):
    id_ = journal.guardar("BTCUSDT", "4h", {"accion": "COMPRAR"}, {}, {})
    journal.anotar_orden(id_, "binance_testnet",
                         Resultado(ok=True, id_broker="100", estado="NEW"), "c1",
                         {"quote": "USDT"})
    journal.anotar_salidas(id_, Resultado(ok=True, id_broker="999", estado="EXECUTING"))
    if resultado:
        journal.actualizar_resultado(id_, resultado, 7.0, "lo cerré yo")
    return id_


def _broker_ganador():
    return BrokerFalso(
        entrada=orden("FILLED"), lista=oco(),
        patas=[orden("FILLED", "201", "LIMIT_MAKER"), orden("EXPIRED", "202")],
        fills={"100": [{"cantidad": 1.0, "precio": 100.0, "comision": 0.0,
                        "moneda_comision": "USDT", "compra": True}],
               "201": [{"cantidad": 1.0, "precio": 120.0, "comision": 0.0,
                        "moneda_comision": "USDT", "compra": False}]})


def test_una_operacion_cerrada_queda_cerrada_en_la_bitacora(bitacora):
    id_ = _fila_con_orden()
    sg.revisar(lambda _: _broker_ganador())

    df = journal.listar().set_index("id")
    assert df.loc[id_, "resultado"] == "ganada"
    assert df.loc[id_, "pnl"] == pytest.approx(20.0)


def test_no_se_pisa_lo_que_axel_anoto_a_mano(bitacora):
    """Si él ya la cerró, se respeta y se avisa de que no cuadra."""
    id_ = _fila_con_orden(resultado="perdida")
    hechos = sg.revisar(lambda _: _broker_ganador())

    df = journal.listar().set_index("id")
    assert df.loc[id_, "resultado"] == "perdida", "lo suyo manda"
    assert df.loc[id_, "pnl"] == pytest.approx(7.0)
    assert "no cuadra" in hechos[0].discrepancia or "dice" in hechos[0].discrepancia


def test_si_el_broker_no_contesta_no_se_escribe_nada(bitacora):
    id_ = _fila_con_orden()
    hechos = sg.revisar(lambda _: BrokerFalso(revienta="order"))

    assert hechos[0].estado == sg.NO_SE_SABE
    df = journal.listar().set_index("id")
    assert not df.loc[id_, "resultado"], "el silencio no cierra nada"
    assert len(journal.abiertas()) == 1, "y se reintenta la próxima vez"


def test_lo_ya_cerrado_no_se_vuelve_a_preguntar(bitacora):
    _fila_con_orden()
    sg.revisar(lambda _: _broker_ganador())
    assert journal.abiertas() == [], "cerrada: fuera de la lista"

    b2 = _broker_ganador()
    sg.revisar(lambda _: b2)
    assert b2.preguntas == [], "ni una llamada más"


def test_una_fila_rara_no_para_la_pasada(bitacora):
    """Antes esto pasaba por un AttributeError sobre None: habría pasado con cualquier
    excepción y no comprobaba lo que importa, que es que no se escriba nada."""
    a, b = _fila_con_orden(), _fila_con_orden()

    def rompe(_):
        raise RuntimeError("algo muy raro")

    hechos = sg.revisar(rompe)
    assert len(hechos) == 2 and all(h.estado == sg.NO_SE_SABE for h in hechos)
    df = journal.listar().set_index("id")
    assert not df.loc[a, "resultado"] and not df.loc[b, "resultado"]
    assert len(journal.abiertas()) == 2, "las dos se reintentan"


def test_cada_fila_se_pregunta_en_su_entorno(bitacora):
    """Una operación de testnet y una de Alpaca no viven en el mismo sitio.

    Con un solo bróker para todas se acabaría preguntando por un `orderId` a quien no lo
    tiene, y la respuesta («no existe») se parece peligrosamente a «se canceló».
    """
    id_ = journal.guardar("AAPL", "4h", {"accion": "COMPRAR"}, {}, {})
    journal.anotar_orden(id_, "alpaca_paper",
                         Resultado(ok=True, id_broker="100", estado="NEW"), "c1", {})
    _fila_con_orden()                      # esta es de binance_testnet

    pedidos = []
    sg.revisar(lambda e: pedidos.append(e) or BrokerFalso(entrada=orden("NEW")))
    assert set(pedidos) == {"alpaca_paper", "binance_testnet"}


def test_una_oco_con_las_dos_patas_canceladas_avisa_de_que_no_hay_stop():
    """Lo encontré preguntando al testnet de verdad, no escribiendo tests.

    Una OCO puede quedar «ALL_DONE» con las dos patas canceladas. Mi código decía «las
    salidas siguen esperando», que es mentira justo en el caso en que más importa: una
    posición abierta sin nada que la proteja.
    """
    b = BrokerFalso(entrada=orden("FILLED"), lista=oco(estado="ALL_DONE"),
                    patas=[orden("CANCELED", "201"), orden("CANCELED", "202")])
    s = sg.revisar_fila(b, FILA)
    assert s.estado == sg.EN_POSICION and not s.cerrada
    assert "sin stop" in s.detalle
    assert "esperando" not in s.detalle


def test_una_ganada_sin_cifra_no_desaparece_de_la_lista(bitacora):
    """El peor fallo que encontró la revisión, y el que mi test anterior no veía.

    `anotar_seguimiento` escribía «ganada» antes de decidir el cierre, y `abiertas()` retiraba
    cualquier fila con ese estado. Si no se podían leer las ejecuciones, la operación se
    quedaba SIN resultado, SIN PnL, fuera de las estadísticas, fuera del tope de pérdida
    diaria y sin que nadie volviera a preguntar por ella. El dinero se perdía de vista.
    """
    id_ = _fila_con_orden()
    b = BrokerFalso(entrada=orden("FILLED"), lista=oco(),
                    patas=[orden("FILLED", "201", "LIMIT_MAKER"), orden("EXPIRED", "202")],
                    revienta="fills")
    hechos = sg.revisar(lambda _: b)

    assert hechos[0].estado == sg.GANADA and hechos[0].pnl is None
    df = journal.listar().set_index("id")
    assert not df.loc[id_, "resultado"], "no se cierra a medias"
    assert any(f["id"] == id_ for f in journal.abiertas()), "y sigue para volver a mirarla"


def test_una_compra_llena_a_medias_y_cancelada_no_dice_que_no_entraste():
    """Axel tiene la moneda en la cuenta. Decirle que no entró es la peor equivocación:
    ni la vigila ni la vende."""
    b = BrokerFalso(entrada=Resultado(ok=True, id_broker="100", estado="CANCELED",
                                      crudo={"status": "CANCELED", "executedQty": "0.5"}))
    s = sg.revisar_fila(b, FILA)
    assert s.estado == sg.EN_POSICION
    assert "a medias" in s.detalle
    assert s.estado != sg.CANCELADA


def test_una_cancelada_de_verdad_si_se_cierra(bitacora):
    id_ = _fila_con_orden()
    sg.revisar(lambda _: BrokerFalso(entrada=Resultado(
        ok=True, id_broker="100", estado="CANCELED",
        crudo={"status": "CANCELED", "executedQty": "0"})))
    df = journal.listar().set_index("id")
    assert df.loc[id_, "resultado"] == "no ejecutada"
    assert journal.abiertas() == [], "esta sí se retira: no hay nada que seguir"


def test_un_broker_que_no_sabe_consultar_lo_dice_sin_reventar():
    """El que NO sepa contestar tiene que decirlo, no reventar ni inventarse una respuesta.

    Alpaca ya sabe (se implementó el 31-12-2026), así que aquí se prueba la red de
    seguridad de la clase base con un bróker que no la pisa. Sigue importando: un bróker
    que no sepa decir cómo acabaron las salidas NO puede hacer que una operación se dé por
    cerrada.
    """
    from brokers.base import Broker, NoPudePreguntar

    class BrokerMudo(Broker):
        def _comprobar_propio(self, orden): ...
        def _enviar_entrada(self, orden): ...
        def _enviar_salidas(self, orden): ...
        def _cancelar_abiertas(self, simbolo): ...
        def get_order(self, simbolo, id_broker): ...

    import brokers
    b = BrokerMudo(brokers.ENTORNOS["alpaca_paper"])
    for fn in (lambda: b.get_order_list("AAPL", "1"), lambda: b.get_fills("AAPL", "1")):
        with pytest.raises(NoPudePreguntar):
            fn()


def test_en_alpaca_las_salidas_son_las_patas_de_la_compra(monkeypatch):
    """En Binance la OCO es una orden aparte; en Alpaca son «patas» dentro de la compra.

    Se devuelven con la forma que espera `seguimiento.py` para que no tenga que saber de
    qué bróker vinieron.
    """
    import brokers
    b = brokers.crear("alpaca_paper")
    monkeypatch.setattr(b, "_pedir", lambda *a, **k: {
        "id": "ENTRADA", "status": "filled",
        "legs": [{"id": "TP", "type": "limit"}, {"id": "SL", "type": "stop_limit"}]})
    r = b.get_order_list("F", "ENTRADA")
    assert r.ok
    assert [o["orderId"] for o in r.crudo["orders"]] == ["TP", "SL"]


def test_una_compra_sin_patas_no_es_una_compra_protegida(monkeypatch):
    """Si la entrada no trae salidas dentro, se dice que no existen.

    Contestar «todo bien» aquí dejaría una posición sin stop ni objetivo pasando por
    protegida, que es justo lo que el seguimiento tiene que avisar.
    """
    import brokers
    b = brokers.crear("alpaca_paper")
    monkeypatch.setattr(b, "_pedir", lambda *a, **k: {"id": "X", "status": "filled",
                                                      "legs": []})
    r = b.get_order_list("F", "X")
    assert not r.ok and r.estado == "no_existe"


def test_en_una_cuenta_real_de_alpaca_no_se_inventa_la_comision(monkeypatch):
    """Alpaca no cobra comisión en acciones, pero en una cuenta REAL hay tasas en la venta.

    Darlas por cero haría la pérdida más pequeña de lo que fue, y ese número alimenta el
    tope de pérdida diaria, donde equivocarse por optimismo es el lado peligroso. Así que
    mientras no se miren esas tasas, en real no se contesta.
    """
    import brokers
    from brokers.base import Entorno, NoPudePreguntar
    from brokers.alpaca_broker import AlpacaBroker
    real = Entorno("alpaca_real_de_mentirijillas", "Alpaca REAL", True,
                   "https://api.alpaca.markets", ("ALPACA_API_KEY", "ALPACA_API_SECRET"))
    with pytest.raises(NoPudePreguntar):
        AlpacaBroker(real).get_fills("F", "1")


@pytest.mark.parametrize("crudo, es_stop, que", [
    ({"type": "LIMIT_MAKER"}, False, "take profit de Binance"),
    ({"type": "STOP_LOSS_LIMIT", "stopPrice": "11.5"}, True, "stop de Binance"),
    ({"type": "limit", "limit_price": "13.52"}, False, "take profit de Alpaca"),
    ({"type": "stop_limit", "stop_price": "11.68"}, True, "stop de Alpaca"),
])
def test_ganar_o_perder_no_se_decide_con_nombres_de_un_broker(crudo, es_stop, que):
    """Esto habría apuntado como PERDIDA una operación ganada en Alpaca.

    La comprobación era `"LIMIT_MAKER" in tipo or "TAKE_PROFIT" in tipo`, que son los
    nombres de Binance. El take profit de Alpaca es de tipo `limit` a secas, así que no
    casaba ninguno. No es un detalle de texto: ensucia el win rate, que es el número con el
    que Axel va a decidir si opera con dinero de verdad.
    """
    assert sg._es_el_stop(crudo) is es_stop, que
