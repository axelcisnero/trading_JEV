"""La criba ordena por presupuesto; no decide. Estas pruebas fijan esa frontera."""
import criba


def resumen(corta=True, larga=True, impulso=True, rsi=50.0, dist=0.5):
    return {"ema20_sobre_ema50": corta, "precio_sobre_ema200": larga,
            "macd_sobre_senal": impulso, "rsi14": rsi, "distancia_ema50_en_atr": dist}


def test_los_pesos_suman_cien():
    assert sum(criba.PESOS.values()) == 100


def test_todo_a_favor_son_cien_y_nada_a_favor_es_cero():
    assert criba.puntuar(resumen())[0] == 100
    malo = resumen(corta=False, larga=False, impulso=False, rsi=85.0, dist=3.0)
    assert criba.puntuar(malo)[0] == 0


def test_un_rsi_que_falta_no_cuenta_como_favorable():
    """Ante la duda no suma. Si faltara un dato y contara a favor, la criba ascendería
    justo a los activos de los que menos se sabe."""
    s = criba.señales_de({"rsi14": None, "distancia_ema50_en_atr": None})
    assert s["no_sobrecomprado"] is False
    assert s["no_estirado"] is False


def test_el_corte_es_presupuesto_no_rechazo():
    """Lo que no entra se devuelve, no se tira: está fuera de cupo, no descalificado."""
    r = {"BUENO": resumen(), "REGULAR": resumen(impulso=False), "MALO": resumen(corta=False, larga=False, impulso=False)}
    fin, desc = criba.cribar(r, finalistas=1)
    assert [c.simbolo for c in fin] == ["BUENO"]
    assert sorted(c.simbolo for c in desc) == ["MALO", "REGULAR"]
    # Y el descartado conserva su puntaje, así que se puede enseñar por qué quedó fuera.
    assert all(c.puntaje >= 0 for c in desc)


def test_subir_el_cupo_no_cambia_el_orden():
    """El presupuesto mueve dónde se corta, nunca quién va delante."""
    r = {f"A{i}": resumen(impulso=i % 2 == 0) for i in range(6)}
    orden_4 = [c.simbolo for c in criba.cribar(r, finalistas=4)[0]]
    orden_6 = [c.simbolo for c in criba.cribar(r, finalistas=6)[0]]
    assert orden_6[:4] == orden_4


def test_dos_tandas_iguales_dan_el_mismo_orden():
    """Sin desempate estable, un backtest no se podría repetir y no valdría nada."""
    r = {s: resumen() for s in ["ZZZ", "AAA", "MMM"]}
    assert [c.simbolo for c in criba.cribar(r, finalistas=3)[0]] == ["AAA", "MMM", "ZZZ"]


def test_no_haber_podido_mirar_no_es_un_puntaje_bajo():
    """Un fallo de red no puede disfrazarse de «este activo pinta mal»."""
    fin, desc = criba.cribar({"ROTO": "no hubo velas", "SANO": resumen()}, finalistas=5)
    assert [c.simbolo for c in fin] == ["SANO"]
    roto = next(c for c in desc if c.simbolo == "ROTO")
    assert roto.mirado is False and roto.por_que == "no hubo velas"


def test_la_criba_no_conoce_las_reglas_de_decision():
    """Si la criba importara decision.py, habría dos sitios decidiendo. Es el fallo que
    este módulo existe para no cometer."""
    fuente = open(criba.__file__, encoding="utf-8").read()
    assert "import decision" not in fuente and "from decision" not in fuente


def test_el_motivo_se_puede_enseñar():
    c = criba.cribar({"X": resumen(impulso=False)}, finalistas=1)[0][0]
    assert "tendencia corta al alza" in c.por_que and "impulso al alza" not in c.por_que


# ------------------------------------------------------------------- el barrido

class FuenteFalsa:
    nombre = "Falsa"

    def __init__(self, rotos=()):
        self.rotos = set(rotos)
        self.pedidos = []

    def get_candles(self, simbolo, timeframe, velas):
        self.pedidos.append(simbolo)
        if simbolo in self.rotos:
            raise RuntimeError("sin velas para " + simbolo)
        return simbolo


def _resumen_por_simbolo(simbolo):
    # Cuanto antes en el abecedario, mejor puntaje, para poder comprobar el orden.
    bueno = simbolo < "M"
    return resumen(corta=bueno, larga=bueno, impulso=bueno)


def test_el_barrido_mira_todo_y_devuelve_los_mejores(monkeypatch):
    monkeypatch.setattr(criba, "resumir_velas", _resumen_por_simbolo)
    f = FuenteFalsa()
    fin, desc = criba.barrer(f, ["AAA", "BBB", "YYY", "ZZZ"], timeframe="1h", finalistas=2)
    assert [c.simbolo for c in fin] == ["AAA", "BBB"]
    assert sorted(c.simbolo for c in desc) == ["YYY", "ZZZ"]
    assert sorted(f.pedidos) == ["AAA", "BBB", "YYY", "ZZZ"]


def test_un_activo_roto_no_tumba_la_tanda(monkeypatch):
    """Con cientos de peticiones, que una falle es lo normal, no la excepción."""
    monkeypatch.setattr(criba, "resumir_velas", _resumen_por_simbolo)
    fin, desc = criba.barrer(FuenteFalsa(rotos=["BBB"]), ["AAA", "BBB", "CCC"],
                             timeframe="1h", finalistas=3)
    assert [c.simbolo for c in fin] == ["AAA", "CCC"]
    roto = next(c for c in desc if c.simbolo == "BBB")
    assert roto.mirado is False and "sin velas" in roto.por_que


def test_el_barrido_avisa_de_su_avance(monkeypatch):
    monkeypatch.setattr(criba, "resumir_velas", _resumen_por_simbolo)
    avisos = []
    criba.barrer(FuenteFalsa(), ["AAA", "BBB"], timeframe="1h", finalistas=1,
                 al_avanzar=lambda hechos, total: avisos.append((hechos, total)))
    assert avisos[0] == (0, 2) and avisos[-1] == (2, 2)


def test_la_etapa_barata_no_llama_a_jev_ni_al_asistente():
    """Es la razón de existir del módulo: mirar cientos sin gastar una llamada."""
    fuente = open(criba.__file__, encoding="utf-8").read()
    for prohibido in ("import jev", "import llm", "from jev", "from llm", "orchestrator"):
        assert prohibido not in fuente
