"""Pruebas del tablero (RF9).

Lo que se prueba es que **no finja saber**. La bitácora de Axel está casi vacía, y un tablero
que enseña «0 %» donde la verdad es «todavía no se sabe» le haría tirar un sistema que a lo
mejor funciona.
"""
import pandas as pd
import pytest

import dashboard as db
import evaluator as ev


def tabla(filas):
    base = {"id": 1, "fecha": "2026-12-01T10:00:00", "simbolo": "BTCUSDT", "timeframe": "4h",
            "accion": "COMPRAR", "confianza": 0.8, "entorno": None, "entrada": None,
            "stop": None, "take_profit": None, "cantidad": None, "auto_estado": ev.GANO,
            "auto_velas": 3, "auto_pnl": 0.0, "auto_detalle": "", "resultado": None,
            "pnl": None}
    return pd.DataFrame([{**base, **f, "id": i} for i, f in enumerate(filas, start=1)])


def test_sin_nada_resuelto_el_win_rate_no_es_cero():
    """El caso de Axel hoy: siete decisiones, ninguna juzgable todavía."""
    r = db.resumen_de(tabla([{"auto_estado": ev.SIN_RESOLVER}] * 7))
    assert r.total == 7 and r.resueltos == 0
    assert r.win_rate is None, "None es «no se sabe»; 0 % seria «falla siempre»"


def test_un_grupo_sin_resolver_sale_con_raya_no_con_cero():
    t = tabla([{"simbolo": "BTCUSDT", "auto_estado": ev.GANO, "auto_pnl": 10.0},
               {"simbolo": "AAPL", "auto_estado": ev.SIN_RESOLVER}])
    g = db.por_grupo(t, "simbolo").set_index("simbolo")
    assert g.loc["BTCUSDT", "win rate"] == "100%"
    assert g.loc["AAPL", "win rate"] == "—"
    assert g.loc["AAPL", "resueltas"] == 0


def test_los_ambiguos_no_entran_en_el_win_rate():
    """Si contaran como ganadas, el porcentaje subiría con lo que NO se sabe."""
    t = tabla([{"auto_estado": ev.GANO}, {"auto_estado": ev.AMBIGUO},
               {"auto_estado": ev.AMBIGUO}, {"auto_estado": ev.PERDIO}])
    r = db.resumen_de(t)
    assert r.resueltos == 2 and r.win_rate == pytest.approx(50.0)


def test_la_curva_solo_lleva_lo_resuelto():
    t = tabla([
        {"fecha": "2026-12-01T10:00:00", "auto_estado": ev.GANO, "auto_pnl": 10.0},
        {"fecha": "2026-12-02T10:00:00", "auto_estado": ev.SIN_RESOLVER, "auto_pnl": 99.0},
        {"fecha": "2026-12-03T10:00:00", "auto_estado": ev.PERDIO, "auto_pnl": -4.0},
    ])
    c = db.curva_pnl(t)
    assert len(c) == 2, "la que sigue abierta no entra"
    assert list(c["PnL acumulado"]) == [10.0, 6.0]


def test_el_pnl_de_las_vivas_no_se_mezcla_con_el_cerrado():
    """La métrica grande decía +105 mientras la curva de al lado acababa en +6.

    En la misma pantalla. El dinero de una operación que sigue abierta AÚN NO EXISTE, y mi
    test anterior pasaba por construcción porque usaba el pnl por defecto, 0.0: el único
    valor con el que el fallo no se ve.
    """
    t = tabla([{"auto_estado": ev.GANO, "auto_pnl": 10.0},
               {"auto_estado": ev.SIN_RESOLVER, "auto_pnl": 99.0},
               {"auto_estado": ev.PERDIO, "auto_pnl": -4.0}])
    r = db.resumen_de(t)
    assert r.pnl == pytest.approx(6.0), "lo que se enseña es lo cerrado"
    assert r.pnl_abierto == pytest.approx(99.0), "y lo vivo va aparte"
    assert r.pnl == pytest.approx(db.curva_pnl(t)["PnL acumulado"].iloc[-1]), \
        "la métrica y la curva de la misma pantalla tienen que coincidir"


def test_lo_que_no_juzga_al_sistema_no_cuenta_como_acierto_suyo():
    """«Revisión manual» es el sistema diciendo «mira esto tú»: no se mojó."""
    t = tabla([{"auto_estado": ev.NO_DECIDIO}, {"auto_estado": ev.SIN_DESENLACE},
               {"auto_estado": ev.GANO}])
    r = db.resumen_de(t)
    assert r.resueltos == 1 and r.win_rate == pytest.approx(100.0)


def test_la_curva_vacia_no_revienta():
    assert db.curva_pnl(tabla([{"auto_estado": ev.SIN_RESOLVER}])).empty


def test_el_orden_de_la_curva_es_por_fecha_no_por_id():
    t = tabla([
        {"fecha": "2026-12-05T10:00:00", "auto_estado": ev.GANO, "auto_pnl": 5.0},
        {"fecha": "2026-12-01T10:00:00", "auto_estado": ev.GANO, "auto_pnl": 100.0},
    ])
    assert list(db.curva_pnl(t)["PnL acumulado"]) == [100.0, 105.0]


def test_tramos_de_confianza():
    t = tabla([
        {"confianza": 0.9, "auto_estado": ev.GANO},
        {"confianza": 0.75, "auto_estado": ev.GANO},
        {"confianza": 0.5, "auto_estado": ev.PERDIO},
        {"confianza": 0.2, "auto_estado": ev.SIN_RESOLVER},
    ])
    c = db.por_confianza(t).set_index("confianza de Jev")
    assert c.loc["alta (0,7–1)", "acierto"] == "100%"
    assert c.loc["media (0,4–0,7)", "acierto"] == "0%"
    assert c.loc["baja (0–0,4)", "acierto"] == "—", "una sin resolver no es un fallo"


def test_la_confianza_uno_entra_en_el_tramo_alto():
    """El borde: Jev devuelve 1.0 y con un tramo [0,7; 1) se caería de la tabla."""
    c = db.por_confianza(tabla([{"confianza": 1.0, "auto_estado": ev.GANO}]))
    assert c.set_index("confianza de Jev").loc["alta (0,7–1)", "decisiones"] == 1


# ---------------- La vara con que se compara contra el azar ----------------

def test_la_linea_base_usa_el_horizonte_de_la_decision_no_uno_fijo():
    """El número que se proyecta en la presentación, y el que mas facil es falsear.

    `días (swing)` y `cripto` estaban escritos a mano, y la temporalidad salia de la fila
    mas vieja. Mientras todo arrancaba en 4h+swing coincidia de casualidad; desde que arranca
    en 1h+intradia (#28), no. Medido en BTCUSDT: al azar sale ~85 % con 12 velas de 1h y
    ~77 % con 30 de 4h. Ocho puntos, y hacia el lado que halaga.
    """
    t = tabla([{"simbolo": "BTCUSDT", "timeframe": "1h", "horizonte": "horas (intradía)",
                "tipo_de_activo": "cripto", "auto_estado": ev.GANO, "auto_pnl": 1.0}] * 3)
    assert db._vara(t) == ("1h", "horas (intradía)", "cripto")


def test_con_temporalidades_mezcladas_no_se_inventa_una_referencia():
    """Mezclar 1h y 4h y compararlas contra una sola linea base da un numero sin sentido.

    Antes que enseñar ese numero, no se enseña ninguno: es la regla de siempre del tablero.
    """
    t = tabla([{"simbolo": "BTCUSDT", "timeframe": "1h", "horizonte": "horas (intradía)",
                "tipo_de_activo": "cripto", "auto_estado": ev.GANO, "auto_pnl": 1.0},
               {"simbolo": "BTCUSDT", "timeframe": "4h", "horizonte": "días (swing)",
                "tipo_de_activo": "cripto", "auto_estado": ev.GANO, "auto_pnl": 1.0}])
    assert db._vara(t) is None


def test_una_accion_no_se_compara_contra_la_linea_base_de_una_cripto():
    t = tabla([{"simbolo": "AAPL", "timeframe": "1h", "horizonte": "horas (intradía)",
                "tipo_de_activo": "accion", "auto_estado": ev.GANO, "auto_pnl": 1.0}] * 2)
    assert db._vara(t) == ("1h", "horas (intradía)", "accion")


def test_el_tablero_recibe_el_horizonte_desde_la_bitacora(tmp_path, monkeypatch):
    """`horizonte` y `tipo_de_activo` no son columnas: viven dentro del JSON de `state`.

    Si `journal.evaluadas()` deja de traerlos, `_vara` devuelve None y la comparación
    desaparece sin que nadie se entere. Esta prueba une las dos piezas.
    """
    import config, journal

    monkeypatch.setattr(config, "JOURNAL_DB", str(tmp_path / "b.db"))
    estado = {"horizonte": "horas (intradía)", "tipo_de_activo": "cripto"}
    id_ = journal.guardar("BTCUSDT", "1h",
                          {"accion": "COMPRAR", "entrada": 100.0, "stop": 90.0,
                           "take_profit": 120.0, "cantidad": 1.0, "confianza": 0.8,
                           "puntaje": 70.0},
                          {}, estado)
    journal.anotar_veredicto(id_, ev.Veredicto(ev.GANO, velas=5, pnl=20.0,
                                               detalle="tocó el objetivo"))

    df = journal.evaluadas()
    assert list(df.horizonte) == ["horas (intradía)"]
    assert list(df.tipo_de_activo) == ["cripto"]
    assert db._vara(df) == ("1h", "horas (intradía)", "cripto")


# ---------------- Cómo se pinta (issue #34) ----------------

def test_el_estado_lleva_color_pero_tambien_la_palabra():
    """Eran emojis de colores en la celda; ahora es el color del texto.

    La información no se perdió al quitarlos: lo que pasó ya estaba escrito en la celda
    («ganó», «perdió», «sin resolver»), y el color solo acelera la lectura. Verde para lo que
    salió a favor, rojo para lo que salió en contra, gris para lo que todavía no se sabe.
    """
    import estilo

    assert db.color_de(ev.GANO) == f"color: {estilo.SEMANTICOS['verde']}"
    assert db.color_de(ev.BIEN_FUERA) == f"color: {estilo.SEMANTICOS['verde']}"
    assert db.color_de(ev.PERDIO) == f"color: {estilo.SEMANTICOS['rojo']}"
    assert db.color_de(ev.SE_ESCAPO) == f"color: {estilo.SEMANTICOS['rojo']}"
    # Lo que no se sabe no se pinta ni de verde ni de rojo: eso sería opinar.
    for sin_juicio in (ev.SIN_RESOLVER, ev.AMBIGUO, ev.SIN_DATOS, ev.NO_DECIDIO):
        assert db.color_de(sin_juicio) == f"color: {estilo.PALETA['texto_suave']}"


def test_la_tabla_de_una_por_una_se_puede_pintar():
    """El color va con el estilizador de pandas, que es lo único que Streamlit lee aquí.

    Si esa llamada se rompiera, la pestaña «¿Funciona?» se caería entera, así que se prueba
    que el HTML sale y que lleva el color dentro.
    """
    t = tabla([{"auto_estado": ev.GANO}, {"auto_estado": ev.PERDIO}])
    t["qué pasó"] = t.auto_estado
    html = t[["id", "qué pasó"]].style.map(db.color_de, subset=["qué pasó"]).to_html()
    assert db.COLORES[ev.GANO] in html
    assert db.COLORES[ev.PERDIO] in html
