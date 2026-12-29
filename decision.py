"""Árbitro: combina las respuestas del motor de decisión con reglas fijas y calcula el tamaño.

El MONTO nunca lo decide un modelo: sale de la regla de riesgo fijo
    cantidad = capital * riesgo% / (entrada - stop)
"""
import inversos
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_DOWN


@dataclass
class Perfil:
    capital: float = 100.0            # USDT disponibles para operar
    riesgo_pct: float = 1.0           # % del capital que aceptas perder si salta el stop
    umbral_confianza: float = 0.5     # confianza mínima del motor en "direccion"
    zona_gris: float = 0.15           # confianza en [umbral - zona_gris, umbral) -> revisión manual
    min_prob_long: float = 0.6        # probabilidad mínima de "long"
    min_tendencia_long: float = 2.5   # fuerza_tendencia (0=bajista fuerte .. 4=alcista fuerte)
    max_noticia_negativa: float = 0.4
    max_sobreextendido: float = 0.6
    atr_mult: float = 1.5             # stop = entrada - atr_mult * ATR
    rr: float = 2.0                   # take profit = entrada + rr * (entrada - stop)
    max_pct_capital: float = 100.0    # en spot no hay apalancamiento


TRADUCCION = {"long": "va a subir", "short": "va a bajar", "no_operar": "mejor esperar"}


def _floor(x: float, step: str) -> Decimal:
    s = Decimal(step)
    if s == 0:
        return Decimal(str(x))
    return (Decimal(str(x)) / s).to_integral_value(rounding=ROUND_DOWN) * s


def puntaje(a: dict) -> float:
    """Resumen 0-100 solo para mostrar; la decisión usa las reglas, no este número."""
    p_long = a["direccion"]["probabilities"].get("long", 0)
    t = a["fuerza_tendencia"]["score"] / 4
    s = (0.40 * p_long + 0.20 * t
         + 0.15 * (1 - a["noticia_negativa"]["noul"])
         + 0.15 * a["sentimiento_favorable"]["noul"]
         + 0.10 * (1 - a["sobreextendido"]["noul"]))
    return round(s * 100, 1)


def decidir(a: dict, ind: dict, filtros: dict, perfil: Perfil, simbolo: str,
            tipo_activo: str = "cripto") -> dict:
    d = a["direccion"]
    conf = d.get("confidence") or 0
    p_long = d["probabilities"].get("long", 0)
    tend = a["fuerza_tendencia"]["score"]
    neg = a["noticia_negativa"]["noul"]
    sobre = a["sobreextendido"]["noul"]

    checks = [
        ("Apuesta a que sube", d["choice"] == "long", f"dice: {TRADUCCION.get(d['choice'], d['choice'])}"),
        ("Lo ve con claridad", conf >= perfil.umbral_confianza, f"claridad {conf:.0%} (mínimo {perfil.umbral_confianza:.0%})"),
        ("Probabilidad de que suba", p_long >= perfil.min_prob_long, f"{p_long:.0%} (mínimo {perfil.min_prob_long:.0%})"),
        ("La tendencia acompaña", tend >= perfil.min_tendencia_long, f"{tend:.1f} de 4 (mínimo {perfil.min_tendencia_long})"),
        ("Sin malas noticias", neg <= perfil.max_noticia_negativa, f"riesgo por noticias {neg:.0%} (máximo {perfil.max_noticia_negativa:.0%})"),
        ("El precio no está estirado", sobre <= perfil.max_sobreextendido, f"{sobre:.0%} (máximo {perfil.max_sobreextendido:.0%})"),
    ]
    if "grafico_alcista" in a:
        g = a["grafico_alcista"]["noul"]
        checks.append(("Tu captura confirma", g >= 0.5, f"gráfico alcista {g:.0%} (mínimo 50%)"))

    res = {"puntaje": puntaje(a), "checks": checks, "confianza": conf, "pasos": [], "notas": []}

    fallan = [n for n, ok, _ in checks if not ok]
    # Compara por NOMBRE: si alguien renombra la regla de arriba, esto tiene que cambiar en
    # el mismo commit o la revisión manual deja de saltar sin que nada avise.
    if fallan == ["Lo ve con claridad"] and conf >= perfil.umbral_confianza - perfil.zona_gris:
        res["accion"] = "REVISIÓN MANUAL"
        res["notas"].append("Todo apunta a long, pero la claridad está en la zona gris. "
                            "Revisa el gráfico tú mismo o espera la siguiente vela antes de comprar.")
        return res

    if fallan:
        bajista = d["choice"] == "short" and conf >= perfil.umbral_confianza and tend <= 1.5
        if bajista:
            # El veredicto NO cambia: sigue siendo no comprar ESTE activo. Lo que se añade
            # es qué se puede hacer con esa información, que antes se quedaba en nada.
            res["accion"] = "SEÑAL BAJISTA: NO COMPRAR"
            inv = inversos.para(simbolo)
            if inv is None:
                res["notas"].append(inversos.por_que_no(simbolo, tipo_activo == "cripto"))
            else:
                # Solo el puntero. Los niveles de este activo NO valen para su inverso
                # aunque se muevan al revés, así que el inverso se analiza aparte, con sus
                # propias velas y las seis reglas de siempre.
                res["inverso"] = inv.simbolo
                res["notas"].append(
                    f"Esta bajada sí se puede operar, comprando {inv.como_texto()} "
                    f"Hay que analizarlo aparte: sus números son suyos, no los de "
                    f"{simbolo.upper()} al revés.")
                res["notas"].append("Y si ya tienes el activo, puedes reducir la posición o "
                                    "subir tu stop.")
        else:
            res["accion"] = "NO OPERAR"
            res["notas"].append("Falta que se cumpla: " + "; ".join(fallan) + ". "
                                "Esperar también es una decisión.")
        return res

    # ---- Tamaño de posición (riesgo fijo) ----
    tick, step = filtros["tick_size"], filtros["step_size"]
    entrada = _floor(ind["precio"], tick)
    stop = _floor(float(entrada) - perfil.atr_mult * ind["atr14"], tick)
    if stop <= 0 or stop >= entrada:
        res["accion"] = "NO OPERAR"
        res["notas"].append("Stop inválido (ATR demasiado grande respecto al precio).")
        return res
    riesgo_unit = entrada - stop
    tp = _floor(float(entrada + riesgo_unit * Decimal(str(perfil.rr))), tick)
    stop_limite = _floor(float(stop) * 0.998, tick)   # margen para que la orden stop se llene

    riesgo_usd = Decimal(str(perfil.capital * perfil.riesgo_pct / 100))
    qty = riesgo_usd / riesgo_unit
    max_notional = Decimal(str(perfil.capital * perfil.max_pct_capital / 100))
    if qty * entrada > max_notional:
        qty = max_notional / entrada
        res["notas"].append("Cantidad limitada por tu capital disponible (spot, sin apalancamiento): "
                            "el riesgo real será menor al % configurado.")
    qty = _floor(float(qty), step)
    notional = qty * entrada

    if qty < Decimal(filtros["min_qty"]) or notional < Decimal(filtros["min_notional"]) or qty == 0:
        res["accion"] = "NO OPERAR"
        donde = "de Binance" if tipo_activo == "cripto" else "del bróker"
        nota = (f"Capital insuficiente para el mínimo {donde} "
                f"(mín. {filtros['min_notional']} {filtros['quote']}).")
        if tipo_activo != "cripto" and Decimal(filtros["step_size"]) >= 1:
            # Con acciones enteras, lo que impide la compra no es el mínimo en dinero sino que
            # no da para una acción. Decirlo evita que Axel crea que es cuestión de céntimos.
            nota += " Esta acción no se puede comprar por fracciones: o entra una entera, o nada."
        res["notas"].append(nota)
        return res

    qty_venta = _floor(float(qty) * 0.999, step)  # la comisión 0,1% se cobra en el activo comprado
    base, quote = filtros["base"], filtros["quote"]
    perdida = (entrada - stop) * qty
    ganancia = (tp - entrada) * qty

    res.update({
        "accion": "COMPRAR",
        "entrada": float(entrada), "stop": float(stop), "stop_limite": float(stop_limite),
        "take_profit": float(tp), "cantidad": float(qty), "notional": float(notional),
        # Lo que quedará para vender tras la comisión. Ya se usaba en los pasos a mano; ahora
        # también lo necesita la OCO automática, que si no vende más de lo que hay.
        "cantidad_venta": float(qty_venta), "quote": quote,
        "perdida_max": float(perdida), "ganancia_obj": float(ganancia),
    })
    resultado = (f"Resultado: si salta el stop pierdes ≈ **{perdida:.2f} {quote}**; "
                 f"si llega al objetivo ganas ≈ **{ganancia:.2f} {quote}**"
                 f"{' (antes de comisiones)' if tipo_activo == 'cripto' else ''}.")
    cierre = "No muevas el stop hacia abajo. Registra el resultado en la bitácora."

    if tipo_activo == "accion":
        res["pasos"] = [
            f"Abre tu bróker y busca **{simbolo}**.",
            f"Orden de compra **límite**: precio **{entrada}**, cantidad **{qty} "
            f"{'acción' if qty == 1 else 'acciones'}** (≈ {notional:.2f} {quote}).",
            "Si la bolsa está cerrada, la orden se queda esperando a la apertura y puede "
            "llenarse a otro precio: revísala cuando abra.",
            f"En cuanto se llene, protege la posición con las dos salidas a la vez "
            f"(en Alpaca, una orden **bracket**; en otros brókeres, **OCO**): "
            f"take profit en **{tp}** y stop loss en **{stop}**.",
            resultado,
            cierre,
        ]
    else:
        res["pasos"] = [
            f"Binance → Trade → Spot → par **{simbolo}**.",
            f"Pestaña **Comprar**, tipo **Límite**: precio **{entrada}**, cantidad **{qty} {base}** "
            f"(≈ {notional:.2f} {quote}).",
            "Espera a que la orden se llene (Órdenes abiertas → Historial).",
            f"Pestaña **Vender**, tipo **OCO**, cantidad **{qty_venta} {base}** "
            f"(un poco menos por la comisión del 0,1%).",
            f"Take profit (precio límite): **{tp}**.",
            f"Stop loss: precio de activación **{stop}**, precio límite **{stop_limite}**.",
            resultado,
            cierre,
        ]
    return res
