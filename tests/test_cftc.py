"""El posicionamiento de la CFTC.

Dos cosas se prueban aquí por encima del resto, y las dos son fallos silenciosos:

- Que el contrato se nombre a mano. Buscar «BITCOIN» por parecido devuelve seis contratos, y
  uno es `BITCOIN CASH PERP STYLE`, que es otra moneda.
- Que un activo sin informe no mande nada. Un cero se leería como «los especuladores están
  igualados» cuando la verdad es «aquí no hay dato».
"""
from datetime import date
from unittest.mock import patch

import pytest

import cftc


@pytest.fixture(autouse=True)
def _sin_cache():
    cftc.limpiar_cache()
    yield
    cftc.limpiar_cache()


FILA = {"noncomm_positions_long_all": "3000", "noncomm_positions_short_all": "1200",
        "report_date_as_yyyy_mm_dd": "2026-12-21T00:00:00.000"}


# -------------------------------------------------------- el contrato, nombrado a mano

def test_bitcoin_es_bitcoin_y_no_bitcoin_cash():
    """El fallo que esto impide: `BITCOIN CASH PERP STYLE` es otra moneda.

    Hay seis contratos cuyo nombre contiene «BITCOIN». Elegir por parecido da el número de
    otro mercado sin dar ningún error, que es justo lo que pasó al probarlo a mano.
    """
    assert cftc.CONTRATOS["BTCUSDT"] == "BITCOIN - CHICAGO MERCANTILE EXCHANGE"
    assert "CASH" not in cftc.CONTRATOS["BTCUSDT"]
    assert all("PERP" not in c for c in cftc.CONTRATOS.values())


def test_todos_los_contratos_estan_escritos_enteros():
    """Ninguno puede ser un trozo: la consulta compara por igualdad, no por parecido."""
    for activo, contrato in cftc.CONTRATOS.items():
        assert " - " in contrato, f"{activo} no nombra la bolsa"
        assert contrato == contrato.strip()


def test_se_consulta_por_igualdad_y_no_por_parecido():
    with patch("cftc._pedir", return_value=FILA) as falso:
        cftc.posicion_de("BTCUSDT")
    (contrato,), _ = falso.call_args
    assert contrato == "BITCOIN - CHICAGO MERCANTILE EXCHANGE"


# -------------------------------------------------------- lo que no se sabe, no se manda

@pytest.mark.parametrize("simbolo", ["SOLUSDT", "DOGEUSDT", "ADAUSDT", "AAPL", "NVDA", "TSLA"])
def test_un_activo_sin_informe_devuelve_nada_y_no_sale_a_la_red(simbolo):
    """No hay COT de acciones sueltas ni de estas criptos. Cero sería mentira."""
    with patch("cftc._pedir") as falso:
        assert cftc.posicion_de(simbolo) is None
    falso.assert_not_called()
    assert not cftc.hay_cobertura(simbolo)


def test_un_fallo_de_red_no_se_confunde_con_no_hay_dato():
    """`None` es «no hay informe de esto». Un fallo lanza, para que no se mezclen."""
    with patch("cftc._pedir", side_effect=cftc.SinRespuesta("sin red")):
        with pytest.raises(cftc.SinRespuesta):
            cftc.posicion_de("BTCUSDT")


def test_una_respuesta_rara_se_cuenta_como_fallo_y_no_como_cero():
    with patch("cftc._pedir", return_value={"algo": "que no esperaba"}):
        with pytest.raises(cftc.SinRespuesta):
            cftc.posicion_de("BTCUSDT")


# -------------------------------------------------------- el número y su fecha

def test_el_neto_es_largos_menos_cortos():
    with patch("cftc._pedir", return_value=FILA):
        p = cftc.posicion_de("BTCUSDT")
    assert p.neto == 1800
    assert p.sesgo.startswith("más apuestas a la subida")


def test_el_texto_nunca_sale_sin_la_fecha_del_informe():
    """El informe sale el viernes y refleja el martes anterior: puede tener diez días."""
    with patch("cftc._pedir", return_value=FILA):
        p = cftc.posicion_de("BTCUSDT")
    assert "21-12-2026" in p.como_texto()
    assert p.informe == date(2026, 12, 21)


def test_los_miles_no_se_comen_la_coma_de_la_frase():
    """Regresión: `replace(',', '.')` sobre la frase entera dejaba «a la bajada). informe»."""
    with patch("cftc._pedir", return_value={**FILA, "noncomm_positions_long_all": "500000"}):
        p = cftc.posicion_de("BTCUSDT")
    assert "), informe del" in p.como_texto()
    # Con espacio y no con punto: en la misma pantalla hay precios como 737.03, donde el
    # punto ES el decimal, así que «498.800 contratos» se leía como cuatrocientos noventa y
    # ocho coma ocho. Los precios no se tocan porque Axel los pega en el bróker.
    assert "498 800" in p.como_texto()
    assert "498.800" not in p.como_texto()


def test_un_neto_negativo_se_dice_a_la_bajada():
    with patch("cftc._pedir", return_value={**FILA, "noncomm_positions_long_all": "100"}):
        p = cftc.posicion_de("BTCUSDT")
    assert p.neto < 0 and "bajada" in p.sesgo


# -------------------------------------------------------- lo que llega a Jev

def _state_de(simbolo, **kw):
    from agents import orchestrator as orq
    import decision as dec
    p = orq.Peticion(simbolo=simbolo, timeframe="1h", horizonte="horas", perfil=dec.Perfil(),
                     nombre_fuente="binance", usar_llm=False, guardar_en_bitacora=False)
    from agents.traza import Traza
    r = orq.Resultado(traza=Traza())
    r.tipo_activo = "cripto"
    r.indicadores = {"precio": 1.0}
    return orq._armar_state(p, r, None)


def test_un_activo_sin_cobertura_no_manda_el_campo_a_jev():
    """La misma regla que `bolsa_abierta`: un campo vacío invita a interpretarlo."""
    assert "posicionamiento_especulativo" not in _state_de("SOLUSDT")


def test_un_activo_con_cobertura_si_lo_manda_con_su_fecha():
    with patch("cftc._pedir", return_value=FILA):
        state = _state_de("BTCUSDT")
    pos = state["posicionamiento_especulativo"]
    assert pos["neto_contratos"] == 1800
    assert pos["fecha_del_informe"] == "2026-12-21"
    assert "martes anterior" in pos["ojo"], "Jev tiene que saber que el dato es viejo"


def test_si_la_cftc_se_cae_el_analisis_sigue_sin_el_campo():
    """Es un dato de apoyo, no una pieza sin la que no se pueda decidir."""
    with patch("cftc._pedir", side_effect=cftc.SinRespuesta("502")):
        state = _state_de("BTCUSDT")
    assert "posicionamiento_especulativo" not in state
    assert state["activo"] == "BTCUSDT", "el resto del state tiene que seguir entero"


# -------------------------------------------------------- el reparto

def test_la_cftc_no_decide_nada():
    import pathlib
    fuente = pathlib.Path("cftc.py").read_text(encoding="utf-8")
    assert "import decision" not in fuente
    assert "import jev" not in fuente


def test_no_se_anadio_ninguna_regla_a_la_decision():
    """Las seis de siempre, más la séptima que ya existía para la captura. Ni una más.

    Meter el posicionamiento como regla cambiaría la lógica de la decisión, y eso no es lo
    que se pidió aquí.
    """
    import pathlib
    fuente = pathlib.Path("decision.py").read_text(encoding="utf-8")
    assert "posicionamiento" not in fuente
    assert "cftc" not in fuente.lower()


def test_ningun_fallo_de_la_cftc_puede_tumbar_un_analisis():
    """Regresión de un fallo real que destapó la suite.

    El orquestador atrapaba solo `SinRespuesta`. Cualquier otro error (un cambio de esquema,
    un `None` donde no tocaba) habría subido hasta arriba y dejado a Axel sin decisión por un
    dato que es solo de apoyo. Ahora se atrapa `Exception` a propósito.
    """
    for revienta in (ValueError("algo raro"), KeyError("campo"), TypeError("vaya"),
                     cftc.SinRespuesta("502")):
        with patch("cftc.posicion_de", side_effect=revienta):
            state = _state_de("BTCUSDT")
        assert "posicionamiento_especulativo" not in state
        assert state["activo"] == "BTCUSDT", f"{revienta!r} dejó el state a medias"


def test_las_baseexception_si_suben():
    """La `RedProhibida` de las pruebas hereda de BaseException justo para no ser tragada.

    Si el `except Exception` del orquestador se convirtiera en `except BaseException`, una
    prueba que saliera a internet pasaría en verde por el motivo equivocado.
    """
    class Prohibida(BaseException):
        pass

    with patch("cftc.posicion_de", side_effect=Prohibida("salida a internet")):
        with pytest.raises(Prohibida):
            _state_de("BTCUSDT")
