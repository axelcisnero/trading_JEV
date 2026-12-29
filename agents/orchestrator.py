"""Orquestador: llama a los seis agentes en orden y deja la traza (RF10).

Antes este flujo vivía suelto dentro de `app.py`, mezclado con los widgets. Aquí no se sabe
nada de Streamlit, así que se puede probar entero sin pantalla, y cada paso queda con nombre,
rol y lo que recibió y devolvió.

El reparto no es decorativo. Lo importante es **quién puede tocar qué**:

| Agente | Qué devuelve | Puede cambiar montos |
|---|---|---|
| Analista de mercado | velas, indicadores, reglas | no, los calcula el código |
| Analista de contexto | resumen de noticias en JSON | **no** |
| Decisor (Jev) | probabilidades y puntajes | no |
| Gestor de riesgo | monto, stop, objetivo, y el veto | sí, es el único |
| Ejecutor | nada todavía: las órdenes son E5 | — |
| Auditor | el número en la bitácora | no |

El Analista de contexto es el único que usa un modelo de lenguaje, y lo que devuelve entra al
state como texto resumido. Aunque las noticias pegadas traigan órdenes ("compra todo"), no hay
ningún camino desde ahí hasta la cantidad: la calcula `decision.py` con la fórmula del capital.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

import cftc
import config
import decision as dec
import indicators
import jev
import journal
from agents import riesgo
from agents.traza import Traza
from markets import fuente

#: Qué se le dice a Jev que es cada mercado. Que no diga "Binance spot" con una acción.
DESCRIPCION_MERCADO = {
    "binance": "Binance spot (solo compras, sin apalancamiento)",
    "alpaca": "Acciones de EE. UU. al contado, en horario de bolsa "
              "(solo compras, sin apalancamiento)",
}


@dataclass
class Peticion:
    """Lo que Axel pidió analizar."""
    simbolo: str
    timeframe: str
    horizonte: str
    perfil: dec.Perfil
    nombre_fuente: str = "binance"
    noticias: str = ""
    redes: str = ""
    imagen: bytes | None = None
    formato_imagen: str = "png"
    usar_llm: bool = False
    #: El contexto que el chat ya extrajo. Si viene, no se vuelve a llamar al modelo: ya se
    #: pagó una vez por leer ese mismo texto.
    contexto_ya_hecho: dict | None = None
    usar_cache: bool = True
    #: Explorar es mirar, no decidir. El modo «qué mirar» analiza varios activos de una tanda
    #: de noticias y Axel no llega a ver casi ninguno: guardarlos todos llenaría la bitácora
    #: de decisiones que nadie tomó y falsearía el win rate, que es justo el número con el que
    #: después se decide si operar con dinero de verdad.
    guardar_en_bitacora: bool = True
    #: Lo perdido hoy, en positivo. Si se deja en None lo pregunta a la bitácora: antes este
    #: campo valía 0.0 por defecto y nadie lo rellenaba nunca, así que el veto de pérdidas
    #: del día no lo podía disparar nadie.
    perdido_hoy: float | None = None


@dataclass
class Resultado:
    """Lo que salió, con la traza de cómo salió."""
    traza: Traza
    decision: dict | None = None
    answers: dict | None = None
    indicadores: dict = field(default_factory=dict)
    filtros: dict = field(default_factory=dict)
    state: dict = field(default_factory=dict)
    contexto: dict | None = None
    debug: dict = field(default_factory=dict)
    tipo_activo: str = "cripto"
    journal_id: int | None = None
    error: str = ""

    @property
    def hubo_veto(self) -> bool:
        return bool(self.decision and self.decision.get("vetos"))


def analizar(p: Peticion, *,
             cargar_mercado: Callable[..., Any] | None = None,
             resumir_contexto: Callable[..., dict] | None = None,
             estado_mercado: Callable[[str], Any] | None = None) -> Resultado:
    """El análisis completo, de las velas a la bitácora.

    Las tres funciones que se pueden pasar existen para que la app enchufe sus versiones
    cacheadas por Streamlit, y para que los tests enchufen las suyas. Si no se pasan, se usan
    las de verdad.
    """
    traza = Traza()
    r = Resultado(traza=traza)

    cargar = cargar_mercado or _cargar_mercado
    resumir = resumir_contexto or _resumir_contexto
    horario = estado_mercado or _estado_mercado

    m = fuente(p.nombre_fuente)
    r.tipo_activo = m.tipo_activo

    # ---- 1. Analista de mercado ----
    with traza.medir("Analista de mercado", "velas, indicadores y reglas del activo", "código",
                     {"activo": p.simbolo, "temporalidad": p.timeframe,
                      "fuente": m.nombre}) as paso:
        try:
            df, ind, filtros = cargar(p.simbolo, p.timeframe, p.nombre_fuente)
        except Exception as e:
            r.error = config.redact(str(e))
            return r
        r.indicadores, r.filtros = ind, filtros
        paso.devolvio = {"velas": len(df), "precio": ind.get("precio"),
                         "rsi14": ind.get("rsi14"), "atr_pct": ind.get("atr_pct"),
                         "reglas": filtros}

    estado = horario(p.nombre_fuente)

    # ---- 2. Analista de contexto ----
    hay_texto = bool(p.noticias or p.redes)
    with traza.medir("Analista de contexto", "resume noticias y redes", "asistente de texto",
                     {"noticias": p.noticias, "redes": p.redes}) as paso:
        if p.contexto_ya_hecho is not None:
            r.contexto = p.contexto_ya_hecho
            paso.devolvio = dict(r.contexto)
            paso.nota = "Ya lo había resumido en el chat; no se volvió a preguntar."
        elif not (p.usar_llm and hay_texto):
            paso.estado = "omitido"
            paso.nota = ("Sin texto que resumir." if not hay_texto
                         else "Sin IA de texto: lo pegado va tal cual a Jev.")
        else:
            try:
                r.contexto = resumir(p.simbolo, p.timeframe, r.indicadores, p.noticias, p.redes)
                paso.devolvio = dict(r.contexto or {})
            except Exception as e:
                paso.estado = "error"
                paso.nota = ("No se pudo resumir; el texto va tal cual a Jev. "
                             + config.redact(str(e)))
                r.contexto = None

    r.state = _armar_state(p, r, estado)

    # ---- 3. Decisor ----
    with traza.medir("Decisor", "veredicto con probabilidades", "motor de decisión",
                     {"state": r.state}) as paso:
        try:
            r.answers, r.debug = jev.ask(r.state, p.imagen, p.formato_imagen,
                                         use_cache=p.usar_cache)
        except Exception as e:
            r.error = config.redact(str(e))
            paso.estado = "error"
            paso.nota = r.error
            return r
        paso.devolvio = dict(r.answers)
        paso.nota = ("Respuesta guardada, no se volvió a preguntar"
                     if r.debug.get("desde_cache") else "Respuesta nueva de la API")

    # ---- 4. Gestor de riesgo ----
    with traza.medir("Gestor de riesgo", "monto, stop, objetivo y topes; puede vetar", "código",
                     {"capital": p.perfil.capital, "riesgo_pct": p.perfil.riesgo_pct,
                      "veredicto_del_motor": r.answers.get("direccion", {}).get("choice")}) as paso:
        d = dec.decidir(r.answers, r.indicadores, r.filtros, p.perfil, p.simbolo, r.tipo_activo)
        vetos = riesgo.revisar(d, df=df, timeframe=p.timeframe, estado_mercado=estado,
                               capital=p.perfil.capital,
                               perdido_hoy=(journal.perdido_hoy() if p.perdido_hoy is None
                                            else p.perdido_hoy),
                               riesgo_maximo_diario=riesgo.limite_diario(p.perfil))
        r.decision = riesgo.aplicar(d, vetos)
        paso.devolvio = {"accion": r.decision["accion"], "entrada": r.decision.get("entrada"),
                         "stop": r.decision.get("stop"),
                         "objetivo": r.decision.get("take_profit"),
                         "cantidad": r.decision.get("cantidad")}
        if vetos:
            paso.estado = "veto"
            paso.nota = " · ".join(v.regla for v in vetos)
            paso.devolvio["vetos"] = [v.como_dict() for v in vetos]

    # ---- 5. Ejecutor ----
    with traza.medir("Ejecutor", "coloca la orden solo si Axel confirma", "brokers") as paso:
        paso.estado = "omitido"
        # La app SI coloca ordenes desde E5. Esta traza se enseña en pantalla al lado del
        # boton "Enviar orden", asi que decir que no las pone es una contradiccion visible.
        paso.nota = ("Detenido por el Gestor de riesgo: no hay orden que colocar." if vetos
                     else "A la espera de que confirmes. Ninguna orden sale sin tu casilla "
                          "y tu botón.")

    # ---- 6. Auditor ----
    with traza.medir("Auditor", "guarda la decisión para poder medirla después", "código") as paso:
        try:
            if not p.guardar_en_bitacora:
                paso.estado = "omitido"
                paso.nota = ("Exploración: se está mirando, no decidiendo. No entra en la "
                             "bitácora para no falsear el win rate.")
            else:
                r.journal_id = journal.guardar(p.simbolo, p.timeframe, r.decision,
                                               r.answers, r.state)
                paso.devolvio = {"numero_en_la_bitacora": r.journal_id}
        except Exception as e:
            paso.estado = "error"
            paso.nota = config.redact(str(e))

    return r


# ---------------- Piezas ----------------

def _armar_state(p: Peticion, r: Resultado, estado) -> dict:
    """El state que ve Jev.

    El texto que pegó Axel entra como **dato**, nunca como instrucción: va dentro de campos
    con nombre ("noticias", "redes_sociales"), igual que el RSI o el precio.
    """
    state = {
        "activo": p.simbolo,
        "tipo_de_activo": r.tipo_activo,
        "mercado": DESCRIPCION_MERCADO.get(p.nombre_fuente, p.nombre_fuente),
        "timeframe": p.timeframe,
        "horizonte": p.horizonte,
        "indicadores": r.indicadores,
    }
    if estado is not None:
        # `bolsa_abierta` solo se manda si se sabe. Mandar null es peor que no mandarlo: Jev
        # decide sobre el state, y un campo vacío invita a interpretarlo.
        if estado[0] is not None:
            state["bolsa_abierta"] = estado[0]
        state["aviso_del_mercado"] = estado[1]
    if r.contexto:
        state["contexto"] = {k: v for k, v in r.contexto.items()
                             if k != "preguntas_para_el_usuario"}
    else:
        state["noticias"] = p.noticias or "(sin noticias)"
        state["redes_sociales"] = p.redes or "(sin datos)"

    # El posicionamiento de la CFTC va SOLO si se sabe, por la misma razón que `bolsa_abierta`
    # de arriba. La mayoría de los activos no tienen informe (no hay COT de acciones sueltas,
    # ni de Solana o Dogecoin), y mandar un cero para esos se leería como «los especuladores
    # están equilibrados» cuando la verdad es «aquí no hay dato».
    #
    # Un fallo de la CFTC tampoco manda nada y NO tumba el análisis: es un dato de apoyo, no
    # una pieza sin la que no se pueda decidir. Lo que falló se ve en pantalla, no aquí.
    try:
        pos = cftc.posicion_de(p.simbolo)
    except Exception:                 # noqa: BLE001 - a propósito, ver el comentario
        # `Exception` y no solo `SinRespuesta`: esto es un dato de APOYO, y ningún fallo
        # suyo, previsto o no, puede impedir que se decida. Lo que no se atrapa son las
        # BaseException (como la `RedProhibida` de las pruebas), que deben seguir subiendo.
        pos = None
    if pos is not None:
        state["posicionamiento_especulativo"] = {
            "neto_contratos": pos.neto,
            "sesgo": pos.sesgo,
            "contrato": pos.contrato,
            "fecha_del_informe": pos.informe.isoformat(),
            "ojo": "Informe semanal de la CFTC: refleja el martes anterior, no hoy.",
        }
    return state


def _cargar_mercado(simbolo: str, tf: str, nombre_fuente: str):
    m = fuente(nombre_fuente)
    df = m.get_candles(simbolo, tf)
    return df, indicators.summarize(df), m.get_rules(simbolo)


def _resumir_contexto(simbolo: str, tf: str, ind: dict, noticias: str, redes: str) -> dict:
    import llm
    return llm.preparar_contexto(simbolo, tf, ind, noticias, redes)


def _estado_mercado(nombre_fuente: str):
    return fuente(nombre_fuente).estado_mercado()
