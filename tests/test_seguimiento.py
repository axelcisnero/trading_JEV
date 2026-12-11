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
    pnl, exacto = sg.dinero_real(
        [{"cantidad": 1.0, "precio": 100.0, "comision": 0.1, "moneda_comision": "USDT"}],
        [{"cantidad": 1.0, "precio": 120.0, "comision": 0.12, "moneda_comision": "USDT"}],
        "USDT")
    assert exacto
    assert pnl == pytest.approx(20.0 - 0.22)


def test_una_comision_en_otra_moneda_se_marca_como_no_exacta():
    """Binance puede cobrar en BNB o en el activo comprado.

    El bruto que sale es MEJOR de lo que fue, y este número alimenta el tope de pérdida
    diaria: creerse el optimista es dejar operar cuando habría que parar.
    """
    _, exacto = sg.dinero_real(
        [{"cantidad": 1.0, "precio": 100.0, "comision": 0.001, "moneda_comision": "BNB"}],
        [{"cantidad": 1.0, "precio": 120.0, "comision": 0.0, "moneda_comision": "USDT"}],
        "USDT")
    assert not exacto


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
    _fila_con_orden()
    _fila_con_orden()
    hechos = sg.revisar(lambda _: BrokerFalso(entrada=None, lista=None))
    assert len(hechos) == 2, "las dos se intentan"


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
