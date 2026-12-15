"""Pruebas del evaluador (RF9).

Lo que de verdad se prueba aquí es que **no infle los resultados**. Un evaluador optimista
es peor que ninguno: le diría a Axel que el sistema funciona cuando no, y él va a decidir
con esos números si opera con dinero de verdad.
"""
import pandas as pd
import pytest

import evaluator as ev


def velas(filas):
    """Velas a partir de (high, low). El `close` solo importa para las sin resolver."""
    return pd.DataFrame(
        [{"open": h, "high": h, "low": l, "close": (h + l) / 2, "volume": 1.0}
         for h, l in filas],
        index=pd.date_range("2026-12-01", periods=len(filas), freq="4h"))


# entrada 100, stop 90, objetivo 120, cantidad 2
COMPRA = dict(entrada=100.0, stop=90.0, take_profit=120.0, cantidad=2.0)


def test_toca_el_objetivo():
    v = velas([(101, 99), (105, 100), (121, 110)])     # se llena en la 1ª, objetivo en la 3ª
    r = ev.evaluar_operacion(**COMPRA, velas=v, limite=30)
    assert r.estado == ev.GANO and r.velas == 3
    assert r.pnl == pytest.approx(40.0)                 # (120-100) * 2
    assert r.acerto and r.resuelto


def test_toca_el_stop():
    v = velas([(101, 99), (102, 89)])
    r = ev.evaluar_operacion(**COMPRA, velas=v, limite=30)
    assert r.estado == ev.PERDIO and r.velas == 2
    assert r.pnl == pytest.approx(-20.0)                # (90-100) * 2
    assert r.resuelto and not r.acerto


def test_no_toca_ninguno():
    r = ev.evaluar_operacion(**COMPRA, velas=velas([(101, 99), (105, 95), (108, 97)]),
                             limite=30)
    assert r.estado == ev.SIN_RESOLVER
    assert not r.resuelto, "sin resolver no es ni acierto ni fallo"


def test_si_el_precio_nunca_baja_hasta_la_entrada_no_hubo_operacion():
    """La entrada es una orden límite. Si el precio se va para arriba sin pasar por ahí,
    Axel nunca compró: contarlo como ganada sería contar dinero que no ganó."""
    r = ev.evaluar_operacion(**COMPRA, velas=velas([(130, 101), (140, 125)]), limite=30)
    assert r.estado == ev.NO_SE_LLENO
    assert r.pnl == 0.0 and not r.resuelto


def test_una_vela_que_toca_los_dos_es_ambigua_y_no_cuenta():
    """El caso que tienta a hacer trampa.

    Una vela OHLC no guarda el orden de lo que pasó dentro. Si tocó 121 y 89 en la misma
    vela de 4 horas, NO SE SABE cuál llegó primero. Suponer que ganó es justo lo que infla
    un win rate hasta que deja de significar nada.
    """
    r = ev.evaluar_operacion(**COMPRA, velas=velas([(121, 89)]), limite=30)
    assert r.estado == ev.AMBIGUO
    assert not r.resuelto and not r.acerto
    assert r.pnl == 0.0


def test_el_orden_importa_no_vale_mirar_el_maximo_del_tramo():
    """Stop el martes y objetivo el viernes es una PÉRDIDA.

    Si se mirase el máximo y el mínimo de todo el tramo, este caso saldría ambiguo o ganado.
    Por eso se recorre vela a vela.
    """
    v = velas([(101, 99), (102, 89), (125, 120)])      # stop en la 2ª, objetivo en la 3ª
    r = ev.evaluar_operacion(**COMPRA, velas=v, limite=30)
    assert r.estado == ev.PERDIO and r.velas == 2


def test_el_limite_de_velas_se_respeta():
    v = velas([(101, 99)] + [(105, 95)] * 10 + [(121, 110)])   # objetivo fuera del horizonte
    assert ev.evaluar_operacion(**COMPRA, velas=v, limite=5).estado == ev.SIN_DESENLACE
    assert ev.evaluar_operacion(**COMPRA, velas=v, limite=30).estado == ev.GANO


def test_el_plazo_agotado_no_se_confunde_con_es_pronto():
    """Eran el mismo estado y no es lo mismo.

    «Sin resolver» invita a volver a mirarla; «sin desenlace» es que el plazo se acabó y no
    pasó nada. Mezclarlos hacía que esas filas se volvieran a pedir a la API en cada pasada
    para siempre, enseñando además un texto falso («aún es pronto») a Axel.
    """
    quietas = velas([(101, 99)] + [(105, 95)] * 29)
    agotado = ev.evaluar_operacion(**COMPRA, velas=quietas, limite=30)
    assert agotado.estado == ev.SIN_DESENLACE
    assert "pronto" not in agotado.detalle

    pronto = ev.evaluar({"horizonte": "días (swing)", "timeframe": "4h", "accion": "COMPRAR",
                         **COMPRA}, velas([(101, 99), (102, 98)]))
    assert pronto.estado == ev.SIN_RESOLVER
    assert "pronto" in pronto.detalle


# ----------------------------------------------------------------- no comprar

def test_no_comprar_y_la_operacion_habria_perdido_es_un_acierto():
    """Precio 100, ATR 2 -> stop en 97, objetivo en 106. El precio se va al stop."""
    r = ev.evaluar_espera(100.0, 2.0, velas([(101, 99), (99, 96)]), limite=30)
    assert r.estado == ev.BIEN_FUERA and r.acerto
    assert r.pnl == 0.0, "no hubo operación: no hay dinero que contar"


def test_no_comprar_y_la_operacion_habria_ganado_es_un_fallo():
    r = ev.evaluar_espera(100.0, 2.0, velas([(101, 99), (107, 100)]), limite=30)
    assert r.estado == ev.SE_ESCAPO and r.resuelto and not r.acerto


def test_si_no_habria_tocado_ninguno_no_cuenta_como_acierto():
    """El fallo de la primera versión: la rama por defecto era el acierto.

    Así es como se fabrica un win rate bonito, y era el 100 % de la bitácora de Axel.
    """
    r = ev.evaluar_espera(100.0, 2.0, velas([(101, 99)] * 30), limite=30)
    assert r.estado == ev.SIN_DESENLACE
    assert not r.acerto and not r.resuelto


def test_el_no_comprar_se_mide_con_la_misma_geometria_que_una_compra():
    """Stop a 1,5 ATR y objetivo al doble de lo arriesgado, igual que `decision.py`."""
    stop, objetivo = ev.niveles_contrafactuales(100.0, 2.0)
    assert stop == pytest.approx(97.0)
    assert objetivo == pytest.approx(106.0)


def test_sin_atr_no_se_inventa_donde_iba_el_stop():
    r = ev.evaluar_espera(100.0, 0.0, velas([(110, 90)] * 30), limite=30)
    assert r.estado == ev.SIN_DATOS


def test_sin_precio_guardado_no_se_inventa_nada():
    assert ev.evaluar_espera(0.0, 2.0, velas([(110, 90)]), limite=30).estado == ev.SIN_DATOS


def test_sin_velas_todavia_es_aun_pronto_y_no_sin_datos():
    """«No ha pasado nada todavía» no es lo mismo que «no se puede saber».

    Salió sembrando la bitácora del VPS: siete decisiones recién tomadas se evaluaron al
    momento, no había velas posteriores y quedaron selladas como «sin datos». Como
    `para_evaluar` salta toda fila ya sellada, esas siete no se habrían vuelto a mirar
    nunca: su único problema era ser recientes.
    """
    assert ev.evaluar_operacion(**COMPRA, velas=velas([]), limite=30).estado == ev.AUN_PRONTO
    assert ev.evaluar_espera(100.0, 2.0, None, limite=30).estado == ev.AUN_PRONTO


def test_aun_pronto_no_cuenta_como_resuelto():
    """Si colara en RESUELTOS, el tablero contaría como acierto algo que no ha pasado."""
    assert ev.AUN_PRONTO not in ev.RESUELTOS
    assert not ev.Veredicto(ev.AUN_PRONTO).resuelto


# ----------------------------------------------------------------- despacho y cuentas

def test_una_decision_joven_esta_sin_resolver_no_fallada():
    """Contar como fallo una operación que aún no ha terminado haría parecer malo al sistema
    solo por ir despacio."""
    fila = {"horizonte": "días (swing)", "timeframe": "4h", **COMPRA}
    r = ev.evaluar(fila, velas([(101, 99), (102, 98)]))         # 2 velas de 30
    assert r.estado == ev.SIN_RESOLVER
    assert "pronto" in r.detalle


def test_despacha_a_espera_cuando_no_hubo_niveles():
    fila = {"horizonte": "días (swing)", "timeframe": "4h", "precio": 100.0, "atr": 2.0}
    r = ev.evaluar(fila, velas([(101, 90)] * 30))
    assert r.estado == ev.BIEN_FUERA


@pytest.mark.parametrize("horizonte,tf,esperado", [
    ("horas (intradía)", "15m", 48),
    ("días (swing)", "4h", 30),
    ("semanas", "1d", 21),
    ("semanas", "15m", ev.VELAS_MAXIMAS),      # se corta arriba
    ("horas (intradía)", "1w", ev.VELAS_MINIMAS),   # y abajo
])
def test_cuantas_velas_por_horizonte(horizonte, tf, esperado):
    assert ev.cuantas_velas(horizonte, tf) == esperado


def test_el_win_rate_solo_cuenta_lo_resuelto():
    r = ev.resumir([
        ev.Veredicto(ev.GANO, pnl=40), ev.Veredicto(ev.PERDIO, pnl=-20),
        ev.Veredicto(ev.BIEN_FUERA),
        ev.Veredicto(ev.AMBIGUO), ev.Veredicto(ev.SIN_RESOLVER),
        ev.Veredicto(ev.NO_SE_LLENO), ev.Veredicto(ev.SIN_DATOS),
    ])
    assert r.total == 7
    assert r.resueltos == 3, "ambiguo, sin resolver, no llenada y sin datos no cuentan"
    assert r.aciertos == 2
    assert r.win_rate == pytest.approx(200 / 3)
    assert r.pnl == pytest.approx(20.0)


def test_sin_nada_resuelto_el_win_rate_es_none_y_no_cero():
    """Cero por ciento dice «falla siempre»; `None` dice «todavía no se sabe». No es lo
    mismo, y con la bitácora casi vacía de Axel es la diferencia que importa."""
    r = ev.resumir([ev.Veredicto(ev.SIN_RESOLVER), ev.Veredicto(ev.AMBIGUO)])
    assert r.win_rate is None
    assert ev.resumir([]).win_rate is None


# ------------------------------------------------- la pasada y la bitácora

import sqlite3
from datetime import datetime, timedelta

import config
import journal


@pytest.fixture
def bitacora(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "JOURNAL_DB", str(tmp_path / "b.db"))
    return tmp_path


def _guardar(accion="NO OPERAR", **state):
    base = {"horizonte": "días (swing)", "tipo_de_activo": "cripto",
            "indicadores": {"precio": 100.0, "atr14": 2.0}}
    return journal.guardar("BTCUSDT", "4h", {"accion": accion}, {}, {**base, **state})


def test_el_veredicto_no_pisa_lo_que_axel_escribe_a_mano(bitacora):
    """Una pasada automática no puede borrarle lo suyo.

    Es el mismo error que ya cometí una vez con `orden_id`, y hasta ahora esto no estaba
    probado: solo afirmado.
    """
    id_ = _guardar()
    journal.actualizar_resultado(id_, "ganada", 42.0, "lo cerré a mano")

    journal.anotar_veredicto(id_, ev.Veredicto(ev.PERDIO, velas=3, pnl=-7.0, detalle="x"))

    with sqlite3.connect(config.JOURNAL_DB) as c:
        c.row_factory = sqlite3.Row
        f = c.execute("SELECT * FROM decisiones WHERE id=?", (id_,)).fetchone()
    assert f["resultado"] == "ganada" and f["pnl"] == 42.0 and f["notas"] == "lo cerré a mano"
    assert f["auto_estado"] == ev.PERDIO and f["auto_pnl"] == -7.0


def test_lo_ya_juzgado_no_se_vuelve_a_pedir_a_la_api(bitacora):
    """Solo se reintenta lo que todavía puede cambiar."""
    pronto = _guardar()
    journal.anotar_veredicto(pronto, ev.Veredicto(ev.SIN_RESOLVER))
    cerrado = _guardar()
    journal.anotar_veredicto(cerrado, ev.Veredicto(ev.GANO))
    agotado = _guardar()
    journal.anotar_veredicto(agotado, ev.Veredicto(ev.SIN_DESENLACE))

    pendientes = [f["id"] for f in journal.para_evaluar(estados_vivos=(ev.SIN_RESOLVER,))]
    assert pronto in pendientes
    assert cerrado not in pendientes
    assert agotado not in pendientes, "el plazo agotado ya no cambia: no se vuelve a pedir"


def test_una_fuente_caida_no_para_la_pasada_ni_se_guarda_como_veredicto(bitacora):
    bueno, malo = _guardar(), _guardar()

    def traer(simbolo, tf, desde, tipo):
        if malo == 2:      # el segundo guardado
            pass
        raise RuntimeError("la API no responde")

    hechos, fallos = ev.evaluar_pendientes(traer_velas=traer)
    assert hechos == [], "nada se guarda si no se pudo mirar"
    assert len(fallos) == 2
    assert len(journal.para_evaluar()) == 2, "se reintentan la próxima vez"


def test_una_decision_demasiado_vieja_no_se_juzga_con_el_tramo_equivocado(bitacora):
    """Si la ventana no llega hasta la decisión, lo que vuelve es OTRO tramo.

    El veredicto saldría con cara de normal («tocó el objetivo en 3 velas») midiendo algo que
    no tiene nada que ver con aquella decisión.
    """
    id_ = _guardar()

    def traer(simbolo, tf, desde, tipo):
        return velas([(121, 110)] * 40), False      # incompleta

    hechos, _ = ev.evaluar_pendientes(traer_velas=traer)
    assert hechos[0][1].estado == ev.SIN_DATOS
    assert "vieja" in hechos[0][1].detalle


def test_la_fecha_de_la_bitacora_se_lleva_a_utc():
    """El PC de Axel va 5 horas por detrás de UTC y las velas de Binance son UTC.

    Comparando a pelo, la ventana metía velas ANTERIORES a la decisión —en 15m, cinco horas
    de ellas— justo donde se decide si la entrada se llenó y si saltó el stop.
    """
    local = datetime(2026, 12, 11, 8, 13, 0)             # naive = hora local
    utc = ev.a_utc(local)
    desfase = (utc.to_pydatetime() - local).total_seconds() / 3600
    esperado = -local.astimezone().utcoffset().total_seconds() / 3600
    assert desfase == pytest.approx(esperado)
    assert utc.tzinfo is None, "sin zona, para comparar con el índice de Binance"


def test_las_velas_con_zona_se_normalizan_antes_de_comparar():
    con_zona = velas([(101, 99)] * 3).tz_localize("UTC")
    r = ev.evaluar_operacion(**COMPRA, velas=con_zona, limite=30)
    assert r.estado != ev.SIN_DATOS, "no puede reventar ni rendirse por la zona"


def test_lo_que_no_se_va_a_juzgar_nunca_no_dice_que_es_pronto():
    """«Detenido por riesgo» con dos velas: esperar no lo va a convertir en un juicio.

    Decía «aún es pronto para juzgarla», que es falso, y encima lo dejaba pidiéndose a la
    API en cada pasada para siempre.
    """
    r = ev.evaluar({"accion": "DETENIDO POR RIESGO", "horizonte": "días (swing)",
                    "timeframe": "4h", "precio": 100.0, "atr": 2.0},
                   velas([(101, 99), (102, 98)]))
    assert r.estado == ev.NO_DECIDIO
    assert "pronto" not in r.detalle


def test_lo_que_quedo_aun_pronto_se_vuelve_a_mirar(bitacora):
    """La prueba de que descongela: primero sin velas, luego con ellas.

    Sin esto, evaluar una decisión demasiado temprano la condena: queda sellada y
    `para_evaluar` no vuelve a pasar por ella ni cuando ya hay con qué juzgarla.
    """
    id_ = _guardar()

    hechos, _ = ev.evaluar_pendientes(traer_velas=lambda *a: (velas([]), True))
    assert hechos[0][1].estado == ev.AUN_PRONTO

    # Pasa el tiempo y ahora sí hay velas: la misma fila tiene que volver a entrar.
    hechos, _ = ev.evaluar_pendientes(traer_velas=lambda *a: (velas([(121, 110)] * 40), True))
    assert [i for i, _ in hechos] == [id_], "la fila sellada no volvió a mirarse"
    assert hechos[0][1].estado != ev.AUN_PRONTO


def test_lo_que_de_verdad_no_se_puede_saber_sigue_sin_reabrirse(bitacora):
    """La otra mitad: «sin datos» de verdad —una decisión tan vieja que las velas ya no
    caben— sigue siendo definitivo, y no se reintenta en cada carga del tablero."""
    _guardar()

    hechos, _ = ev.evaluar_pendientes(traer_velas=lambda *a: (velas([(121, 110)] * 40), False))
    assert hechos[0][1].estado == ev.SIN_DATOS

    hechos, _ = ev.evaluar_pendientes(traer_velas=lambda *a: (velas([(121, 110)] * 40), True))
    assert hechos == [], "una decisión imposible de juzgar no puede reabrirse sola"
