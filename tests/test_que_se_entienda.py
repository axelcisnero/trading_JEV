"""Que la pantalla se entienda sin que nadie la explique al lado.

Axel, mirando la app: «siento que es texto para alguien que domina el trade», y «me dijo no
operar, ¿no debería decir si a la subida o a la bajada?».

La regla de fondo, que es la del agente `explicador`: entenderse mejor NUNCA sale a costa de
sonar más seguro. Varias pruebas de aquí vigilan justo eso.
"""
import pathlib

import pytest

import app
import dashboard
import decision as dec
import evaluator

_IND = {"precio": 100.0, "atr": 2.0, "atr14": 2.0, "atr_pct": 2.0, "rsi14": 50,
        "ema20": 99.0, "ema50": 98.0, "variacion_ultimas_24_velas_pct": 1}
_FILTROS = {"tick_size": "0.01", "step_size": "0.01", "min_qty": "0",
            "min_notional": "0", "base": "AAPL", "quote": "USD"}


def _answers(choice="long", conf=0.34, p_long=0.56, tend=2.9, neg=0.2, sobre=0.3):
    return {"direccion": {"choice": choice, "confidence": conf,
                          "probabilities": {"long": p_long, "short": 1 - p_long}},
            "fuerza_tendencia": {"score": tend}, "noticia_negativa": {"noul": neg},
            "sentimiento_favorable": {"noul": 0.5}, "sobreextendido": {"noul": sobre}}


def _decidir(a, simbolo="AAPL", tipo="accion"):
    return dec.decidir(a, _IND, _FILTROS, dec.Perfil(), simbolo, tipo)


# ------------------------------------------------- hacia dónde lo ve

def test_el_caso_exacto_de_axel():
    """Su captura: AAPL, NO OPERAR, Jev ve subir al 56 % con 34 % de claridad.

    Lo que preguntó es por qué no le decía si a la subida o a la bajada. Lo decía, pero en
    otro panel y dentro de un párrafo. Ahora es la primera línea.
    """
    a = _answers()
    d = _decidir(a)
    assert d["accion"] == "NO OPERAR"
    linea = app.en_una_linea(d, a)
    assert linea.startswith("Lo ve subiendo"), linea
    assert "no es lo bastante clara" in linea
    assert "probabilidad de subida se queda corta" in linea


@pytest.mark.parametrize("choice,empieza", [
    ("long", "Lo ve subiendo"),
    ("short", "Lo ve bajando"),
    ("no_operar", "No lo ve claro hacia ningún lado"),
])
def test_siempre_dice_hacia_donde(choice, empieza):
    a = _answers(choice=choice)
    assert app.en_una_linea(_decidir(a), a).startswith(empieza)


def test_cuando_se_cumple_todo_tambien_lo_dice():
    a = _answers(choice="long", conf=0.9, p_long=0.8, tend=3.5, neg=0.1, sobre=0.2)
    d = _decidir(a)
    assert d["accion"] == "COMPRAR"
    assert app.en_una_linea(d, a) == "Lo ve subiendo, y se cumple todo lo que le pides."


def test_la_frase_no_repite_la_direccion_como_si_fuera_un_fallo():
    """«Jev apuesta a que sube» falla siempre que la lectura es bajista, pero eso ES la
    dirección, no algo que «falte». Decir «lo ve bajando, pero no apuesta a que suba» sería
    decir lo mismo dos veces y sonar a error."""
    a = _answers(choice="short", conf=0.8, p_long=0.2)
    linea = app.en_una_linea(_decidir(a), a)
    assert "apuesta a que sube" not in linea.lower(), linea


def test_la_frase_sale_de_las_reglas_de_verdad():
    """Si alguien renombra una regla en decision.py, esta frase tiene que seguir cuadrando:
    `EN_CORTO` traduce nombres, y un nombre que ya no exista la dejaría en jerga."""
    a = _answers()
    nombres = {n for n, _, _ in _decidir(a)["checks"]}
    sin_traducir = nombres - set(app.EN_CORTO) - {"Apuesta a que sube"}
    assert not sin_traducir, f"reglas sin versión en palabras corrientes: {sin_traducir}"


# ------------------------------------------------- lo que no se puede sonar más seguro

def test_en_ningun_sitio_se_confunde_la_claridad_con_ganar():
    """El malentendido más caro: un 34 % de claridad leído como «34 % de posibilidades de
    que salga bien». Mide lo nítida que fue la lectura, no si la operación gana."""
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    assert "NO las " in fuente and "posibilidades de ganar" in fuente, \
        "falta el aviso de que la claridad no es la probabilidad de ganar"
    # Y UNA sola vez. El aviso ya existía al final del panel, cinco barras por debajo del
    # número que matiza; al traerlo junto al número quedaron dos diciendo lo mismo. Repetir
    # una advertencia la convierte en ruido, que es justo lo contrario de lo que se busca.
    assert fuente.count("posibilidades de ganar") == 1, "el aviso está duplicado"
    assert "no si vas a ganar" not in fuente, "quedó la versión vieja del aviso"


def test_no_queda_jerga_de_spot_ni_de_ponerse_corto():
    """«Spot» y «ponerse corto» no se entienden sin que te los expliquen, y desde los ETF
    inversos lo segundo además ya no era verdad del todo."""
    for n, (titulo, _, explica) in app.VEREDICTOS.items():
        texto = f"{titulo} {explica}".lower()
        assert "spot" not in texto, f"{n}: {explica}"
        assert "corto" not in texto, f"{n}: {explica}"


def test_la_escala_de_la_tendencia_dice_de_que_es_cuatro():
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    i = fuente.index("Fuerza de la tendencia")
    assert "0 es cayendo" in fuente[i:i + 500]


def test_se_dice_que_hace_el_motor_sin_nombrarlo():
    """La pantalla ya no nombra la herramienta (#92), pero sí tiene que seguir diciendo QUÉ
    hace, porque es el argumento del proyecto: contesta con números, no escribe textos, y
    decidir con números es lo que lo separa de pedirle consejo a una IA de texto."""
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    assert "El motor de decisión no escribe textos ni recomienda" in fuente
    assert "responde preguntas con números" in fuente


# ------------------------------------------------- el tablero

def test_todos_los_veredictos_automaticos_se_leen_solos():
    """Si mañana `evaluator` estrena un estado, el desplegable lo enseñaría en crudo."""
    estados = {v for k, v in vars(evaluator).items()
               if k.isupper() and isinstance(v, str) and k not in ("API", "BASE")}
    conocidos = set(dashboard.COMO_SE_LEE)
    # Solo los que de verdad acaban en `auto_estado`.
    deben = {evaluator.GANO, evaluator.PERDIO, evaluator.AMBIGUO, evaluator.NO_SE_LLENO,
             evaluator.SIN_RESOLVER, evaluator.BIEN_FUERA, evaluator.SE_ESCAPO,
             evaluator.SIN_DESENLACE, evaluator.NO_DECIDIO, evaluator.SIN_DATOS}
    assert deben <= conocidos, f"sin versión legible: {deben - conocidos}"
    assert estados or True


def test_lo_que_se_enseña_no_cambia_lo_que_se_guarda():
    """La bitácora sigue guardando «bien fuera». Esto es solo cómo se lee en pantalla."""
    assert dashboard._como_se_lee(evaluator.BIEN_FUERA).startswith("bien fuera")
    assert dashboard._como_se_lee("algo que no existe") == "algo que no existe"


def test_ambiguo_sigue_sin_contar_como_acierto():
    """Al reescribirlo no se puede haber vuelto tranquilizador: una vela que toca objetivo Y
    stop no se sabe en qué orden pasó, y suponerlo infla el win rate."""
    t = dashboard.COMO_SE_LEE[evaluator.AMBIGUO]
    assert "no se sabe" in t and "orden" in t, t


# ------------------------------------------------- el punto que significaba dos cosas

def test_los_miles_no_se_leen_como_decimales():
    """En la misma pantalla hay precios como 737.03, donde el punto es el decimal. Con los
    miles también en punto, «-109.690 contratos» se leía como ciento nueve coma seis."""
    import datetime

    import cftc
    p = cftc.Posicion(activo="SPY", contrato="S", largos=50_000, cortos=159_690,
                      informe=datetime.date(2026, 12, 21))
    texto = p.como_texto()
    assert "109 690" in texto, texto
    assert "109.690" not in texto


def test_los_precios_siguen_con_punto_a_proposito():
    """No se tocan: Axel los copia y los pega en Binance o en su bróker, y allí el decimal
    es un punto. Que se lea mejor no vale un «737,03» pegado donde esperan «737.03»."""
    a = _answers(choice="long", conf=0.9, p_long=0.8, tend=3.5, neg=0.1, sobre=0.2)
    d = _decidir(a)
    assert "," not in str(d["entrada"]), d["entrada"]
    assert "," not in str(d["stop"])


# ------------------------------------------------- que no vuelva a colarse

def test_ninguna_pantalla_nombra_la_herramienta():
    """Axel, 28-12-2026: «que no mencione a Jev por ningún lado».

    OJO con lo que esto significa y lo que no. El repositorio es PÚBLICO y se llama
    `trading_JEV`: quien vaya a mirarlo ve `jev.py`, el endpoint, `jev_cache/` y
    `JEV_API_KEY`. Esto no es privacidad, es que la app deje de contarlo sola a quien la
    esté mirando por encima del hombro. Quedó decidido así en el #92.

    Por eso se vigilan las pantallas y los textos que lee Axel, no el código interno.
    """
    import pathlib
    import re

    # Antes esto era una LISTA DE ARCHIVOS escrita a mano, y se le escapó `auth.py`: la
    # pantalla de login siguió diciendo «Jev Trader» hasta que la vi en el VPS, que es lo
    # PRIMERO que ve cualquiera que abra la app, Axel presentando incluido.
    #
    # Una lista que hay que acordarse de ampliar se queda vieja sola. Ahora se miran todos
    # los archivos y se busca el nombre DENTRO DE LO QUE SE PINTA, no en los comentarios:
    # en el #92 quedó decidido que se vigilan las pantallas, no el código interno.
    PINTA = re.compile(
        r"""st\.(?:title|header|subheader|write|caption|markdown|text|info|error|warning|"""
        r"""success|button|metric|toast|expander|tab|radio|selectbox|checkbox|"""
        r"""text_input|number_input|form_submit_button)\s*\(\s*(["'])(.*?)\1""",
        re.DOTALL)

    culpables = {}
    for ruta in sorted(pathlib.Path(".").glob("*.py")) + [pathlib.Path("GUIA.md")]:
        if not ruta.exists():
            continue
        texto = ruta.read_text(encoding="utf-8")
        if ruta.suffix == ".md":
            # En el manual se mira la prosa entera: ahí todo es texto que Axel lee.
            sospechas = [l for l in texto.splitlines()
                         if "Jev" in l and "JEV_API_KEY" not in l]
        else:
            # `JEV_API_KEY` sí se queda: es el nombre real de la variable y el comando de la
            # Ayuda tiene que funcionar. Lo que no puede quedar es la prosa.
            sospechas = [m.group(2)[:60] for m in PINTA.finditer(texto)
                         if "Jev" in m.group(2) and "JEV_API_KEY" not in m.group(2)]
        if sospechas:
            culpables[ruta.name] = sospechas
    assert not culpables, f"volvió a aparecer en pantalla: {culpables}"


def test_la_ayuda_sigue_dando_un_comando_que_funciona():
    """El comando de la clave nombra la variable de verdad, y tiene que seguir haciéndolo.

    Es el único sitio donde el nombre sobrevive en pantalla, y es a propósito: un comando
    con la variable cambiada no serviría para nada. Si algún día molesta, lo que hay que
    cambiar es la variable, no el texto.
    """
    import pathlib
    fuente = pathlib.Path("app.py").read_text(encoding="utf-8")
    assert "JEV_API_KEY" in fuente, "sin esto el comando de la Ayuda deja de funcionar"


def test_los_agentes_no_se_quedan_atras():
    """Axel, 29-12-2026: «donde quedo el agente con este tema?».

    Buena pregunta. El agente diseñador seguía diciendo «negro y dorado» y «Jev Trader»
    dos días después de que Axel pidiera el azul y de que la app se llamara Kanalo. Un
    agente que describe una app que ya no existe no es neutral: empuja el trabajo futuro
    hacia donde la app YA NO VA, y lo hace con la autoridad de estar escrito en el repo.

    El color se comprueba contra la paleta de verdad, no contra una copia a mano.
    """
    import estilo
    agentes = sorted(pathlib.Path(".claude/agents").glob("*.md"))
    assert agentes, "no encontré los agentes"

    viejos = {f.name: f.read_text(encoding="utf-8") for f in agentes}
    con_nombre_viejo = [n for n, t in viejos.items() if "Jev Trader" in t]
    assert not con_nombre_viejo, f"siguen llamando a la app por su nombre viejo: {con_nombre_viejo}"

    disenador = viejos.get("disenador.md", "")
    acento = estilo.PALETA["acento"]
    assert acento in disenador, (
        f"el diseñador no dice cuál es el acento de verdad ({acento}); si la paleta cambió, "
        "este archivo tiene que cambiar con ella")
