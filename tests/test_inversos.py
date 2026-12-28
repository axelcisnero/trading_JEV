"""Operar a la baja comprando ETF inversos.

Lo que más se vigila aquí no es que funcione, es que NO proponga de más. Un inverso
plausible pero equivocado es peor que ninguno: manda dinero real a un instrumento que no es
lo contrario de lo que se analizó.
"""
import pytest

import decision as dec
import inversos

_IND = {"precio": 100.0, "atr": 2.0, "atr14": 2.0, "atr_pct": 2.0, "rsi14": 40,
        "ema20": 99.0, "ema50": 98.0, "variacion_ultimas_24_velas_pct": -5}
_FILTROS = {"tick_size": "0.01", "step_size": "0.01", "min_qty": "0",
            "min_notional": "0", "base": "SPY", "quote": "USD"}


def _bajista(simbolo, tipo="accion"):
    a = {"direccion": {"choice": "short", "confidence": 0.8, "probabilities": {"long": 0.2}},
         "fuerza_tendencia": {"score": 1.0}, "noticia_negativa": {"noul": 0.2},
         "sentimiento_favorable": {"noul": 0.3}, "sobreextendido": {"noul": 0.2}}
    return dec.decidir(a, _IND, _FILTROS, dec.Perfil(), simbolo, tipo)


# ------------------------------------------------- lo que NO se propone

def test_una_accion_suelta_no_tiene_inverso():
    """No existe un inverso de NVDA. Proponer SQQQ porque NVDA está en el Nasdaq sería
    cambiar una cosa por otra parecida, el mismo error que BITCOIN y BITCOIN CASH."""
    for s in ("NVDA", "AAPL", "TSLA", "MSFT", "GS"):
        assert inversos.para(s) is None
        assert "inverso" not in _bajista(s)


def test_en_cripto_no_hay_nada_que_comprar():
    assert inversos.para("BTCUSDT") is None
    r = _bajista("BTCUSDT", "cripto")
    assert "inverso" not in r
    assert "cripto al contado" in " ".join(r["notas"])


@pytest.mark.parametrize("apalancado", ["SQQQ", "SPXU", "SDS"])
def test_los_apalancados_no_estan_y_eso_es_una_decision(apalancado):
    """Se pueden comprar en Alpaca (lo comprobé) y aun así están fuera.

    Un −3x pierde tres veces más rápido, y el tamaño por riesgo fijo da por supuesto que el
    activo se mueve como su índice. Además se reajustan a diario, así que en un mercado que
    sube y baja pierden valor aunque el índice acabe donde empezó.
    """
    assert apalancado not in {i.simbolo for i in inversos.INVERSOS.values()}
    assert apalancado in inversos.APALANCADOS_FUERA, "la ausencia tiene que estar explicada"


def test_ningun_inverso_del_mapa_es_apalancado():
    """La prueba que importa si alguien añade uno mañana sin leer el módulo."""
    for i in inversos.INVERSOS.values():
        assert i.simbolo not in inversos.APALANCADOS_FUERA
        assert "x" not in i.nombre.lower().replace("proshares", ""), i.nombre


# ------------------------------------------------- lo que sí

@pytest.mark.parametrize("indice,etf", [("SPY", "SH"), ("QQQ", "PSQ"),
                                        ("DIA", "DOG"), ("IWM", "RWM")])
def test_los_indices_cubiertos_apuntan_a_su_inverso(indice, etf):
    assert inversos.para(indice).simbolo == etf
    assert _bajista(indice)["inverso"] == etf


def test_da_igual_como_se_escriba():
    assert inversos.para("spy").simbolo == "SH"
    assert inversos.para("  SPY  ").simbolo == "SH"


# ------------------------------------------------- lo que no se puede romper

def test_el_veredicto_no_cambia():
    """Seguir siendo «no compres ESTE activo» es el punto. Lo que se añade es qué hacer."""
    assert _bajista("SPY")["accion"] == "SEÑAL BAJISTA: NO COMPRAR"
    assert _bajista("NVDA")["accion"] == "SEÑAL BAJISTA: NO COMPRAR"


def test_no_se_estrena_ninguna_regla():
    """Las mismas seis de siempre: esto informa, no decide."""
    assert len(_bajista("SPY")["checks"]) == len(_bajista("NVDA")["checks"])


def test_una_senal_alcista_no_propone_ningun_inverso():
    a = {"direccion": {"choice": "long", "confidence": 0.9, "probabilities": {"long": 0.8}},
         "fuerza_tendencia": {"score": 3.5}, "noticia_negativa": {"noul": 0.1},
         "sentimiento_favorable": {"noul": 0.8}, "sobreextendido": {"noul": 0.2}}
    assert "inverso" not in dec.decidir(a, _IND, _FILTROS, dec.Perfil(), "SPY", "accion")


def test_los_numeros_del_indice_no_se_reutilizan_para_el_inverso():
    """Lo único que viaja es el símbolo. Si viajaran niveles, serían inventados: SH no vale
    33 porque SPY valga 600, y las dos cosas no se mueven en la misma escala."""
    r = _bajista("SPY")
    assert r["inverso"] == "SH"
    assert isinstance(r["inverso"], str), "solo el símbolo, nunca precios ni niveles"
    assert r.get("entrada") in (None, 0) or "SH" not in str(r.get("entrada"))


def test_el_boton_de_la_pantalla_no_le_pasa_la_noticia_al_inverso():
    """Una mala noticia sobre el S&P hace SUBIR a SH. Pasársela haría que la regla «sin
    malas noticias» vetara justo la operación que se aprovecha de ella."""
    import pathlib
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    i = fuente.index('key=f"inv_')
    trozo = fuente[i:i + 260]
    assert '"alpaca", ""' in trozo, f"la noticia viaja con el inverso: {trozo[:160]}"
