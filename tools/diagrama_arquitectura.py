"""Genera el diagrama final de arquitectura: `.drawio` (editable) y `.png` (para la memoria).

Los dos salen de la MISMA definicion de abajo, asi que no pueden contradecirse. Si cambia la
arquitectura, se edita `NODOS`/`FLECHAS` y se vuelve a correr:

    python tools/diagrama_arquitectura.py

Lo que el diagrama tiene que dejar claro, porque es la tesis del proyecto: solo DOS piezas
pueden mover dinero, `decision.py` (lo calcula) y `brokers/` (lo manda). El LLM no tiene
camino hacia ninguna de las dos.
"""
from __future__ import annotations

import pathlib
import xml.sax.saxutils as sx

from PIL import Image, ImageDraw, ImageFont

SALIDA = pathlib.Path(__file__).resolve().parent.parent / "docs" / "specs"
ANCHO, ALTO = 1560, 980

# kind: (relleno, borde, discontinuo)
ESTILOS = {
    "codigo": ("#dae8fc", "#5b7fa8", False),
    "dinero": ("#f8cecc", "#b03a35", False),
    "modelo": ("#fff2cc", "#c9a227", False),
    "humano": ("#d5e8d4", "#6a9e5a", False),
    "externo": ("#f2f2f2", "#9a9a9a", True),
    "externo_dinero": ("#fbe3e2", "#b03a35", True),
    "apagado": ("#ededed", "#a8a8a8", True),
}
DRAWIO = {
    "codigo": "fillColor=#dae8fc;strokeColor=#6c8ebf;",
    "dinero": "fillColor=#f8cecc;strokeColor=#b85450;",
    "modelo": "fillColor=#fff2cc;strokeColor=#d6b656;",
    "humano": "fillColor=#d5e8d4;strokeColor=#82b366;",
    "externo": "fillColor=#f5f5f5;strokeColor=#999999;dashed=1;",
    "externo_dinero": "fillColor=#f8cecc;strokeColor=#b85450;dashed=1;",
    "apagado": "fillColor=#eeeeee;strokeColor=#999999;dashed=1;",
}

# id: (titulo, detalle, x, y, w, h, kind)
NODOS = {
    "velas":      ("Binance · Alpaca", "velas, endpoints públicos", 50, 190, 240, 80, "externo"),
    "axel_in":    ("Axel pega", "noticias · posts · capturas", 50, 340, 240, 85, "humano"),

    "markets":    ("markets/", "un adaptador por fuente", 340, 150, 240, 75, "codigo"),
    "indic":      ("indicators.py", "RSI · EMA · ATR · MACD", 340, 245, 240, 75, "codigo"),
    "chat":       ("chat.py + llm.py", "ordena el texto y lee las\ncapturas · OpenRouter", 340, 340, 240, 95, "modelo"),
    "mcp":        ("mcp_trading.py", "MCP de solo lectura\n(construido, sin cablear)", 340, 460, 240, 80, "apagado"),

    "jev_api":    ("Jev · TypeSafe", "POST /v1/systemone", 640, 45, 240, 70, "externo"),
    "jev":        ("jev.py", "preguntas tipadas + caché", 640, 150, 240, 80, "codigo"),
    "decision":   ("decision.py", "REGLAS FIJAS\n\ncantidad = capital × riesgo%\n÷ (entrada − stop)", 640, 275, 240, 160, "dinero"),

    "riesgo":     ("agents/riesgo.py", "vetos: bolsa cerrada, datos\nviejos, no cabe, perdiste hoy", 940, 150, 240, 85, "codigo"),
    "appy":       ("app.py", "enseña el resumen y recoge\nla confirmación", 940, 275, 240, 80, "codigo"),
    "confirma":   ("Axel confirma", "casilla + botón, por orden", 940, 390, 240, 70, "humano"),
    "brokers":    ("brokers/", "tope por orden · límite + OCO\n· bracket", 940, 490, 240, 80, "dinero"),
    "ordenes":    ("API de órdenes", "Binance · Alpaca", 940, 600, 240, 70, "externo_dinero"),

    "journal":    ("journal.py", "bitácora SQLite", 1240, 150, 250, 70, "codigo"),
    "segui":      ("seguimiento.py", "el PnL real del bróker", 1240, 250, 250, 75, "codigo"),
    "evalr":      ("evaluator.py", "juzga con las velas\nposteriores", 1240, 355, 250, 80, "codigo"),
    "dash":       ("dashboard.py", "«¿Funciona?» y la\nlínea base del azar", 1240, 465, 250, 80, "codigo"),

    "orq":        ("agents/orchestrator.py", "coordina TODO el recorrido de arriba, paso a paso, y guarda la traza «Cómo se decidió»: qué recibió y qué devolvió cada agente", 340, 700, 840, 75, "codigo"),
}

# (origen, destino, etiqueta, estilo)   estilo: normal | corte
FLECHAS = [
    ("velas", "markets", "velas", "normal"),
    ("markets", "indic", "", "normal"),
    ("axel_in", "chat", "", "normal"),
    ("indic", "jev", "state", "normal"),
    ("chat", "jev", "contexto en JSON", "normal"),
    ("jev", "jev_api", "", "normal"),
    ("jev", "decision", "respuestas", "normal"),
    ("decision", "riesgo", "COMPRAR", "normal"),
    ("riesgo", "appy", "sin veto", "normal"),
    ("appy", "confirma", "", "normal"),
    ("confirma", "brokers", "su clic", "normal"),
    ("brokers", "ordenes", "", "normal"),
    ("decision", "journal", "toda decisión", "normal"),
    ("brokers", "journal", "la orden", "normal"),
    ("segui", "ordenes", "¿cómo acabó?", "normal"),
    ("journal", "segui", "", "normal"),
    ("journal", "evalr", "", "normal"),
    ("evalr", "dash", "", "normal"),
    # La tesis, dibujada: el LLM no tiene camino hacia el dinero.
    ("chat", "decision", "NO HAY CAMINO", "corte"),
]

LEYENDA = [
    ("dinero", "Puede mover dinero: solo estas dos"),
    ("modelo", "Modelo de lenguaje"),
    ("codigo", "Código del proyecto"),
    ("humano", "Axel"),
    ("externo", "Servicio externo"),
]


def _fuente(tam: int, negrita: bool = False):
    for nombre in (("arialbd.ttf", "seguisb.ttf") if negrita else ("arial.ttf", "segoeui.ttf")):
        try:
            return ImageFont.truetype(nombre, tam)
        except OSError:
            continue
    return ImageFont.load_default()


def _partir(texto: str, fuente, ancho: int, dibujo) -> list[str]:
    lineas: list[str] = []
    for parrafo in texto.split("\n"):
        actual = ""
        for palabra in parrafo.split():
            prueba = f"{actual} {palabra}".strip()
            if dibujo.textlength(prueba, font=fuente) <= ancho:
                actual = prueba
            else:
                if actual:
                    lineas.append(actual)
                actual = palabra
        lineas.append(actual)
    return lineas


def _borde(caja, hacia):
    """Punto del borde de `caja` en direccion a `hacia`."""
    x, y, w, h = caja
    cx, cy = x + w / 2, y + h / 2
    hx, hy = hacia
    dx, dy = hx - cx, hy - cy
    if dx == 0 and dy == 0:
        return cx, cy
    escalas = []
    if dx:
        escalas.append((w / 2) / abs(dx))
    if dy:
        escalas.append((h / 2) / abs(dy))
    t = min(escalas)
    return cx + dx * t, cy + dy * t


def _punta(dibujo, origen, fin, color, tam=9):
    import math
    ang = math.atan2(fin[1] - origen[1], fin[0] - origen[0])
    izq = (fin[0] - tam * math.cos(ang - math.pi / 7), fin[1] - tam * math.sin(ang - math.pi / 7))
    der = (fin[0] - tam * math.cos(ang + math.pi / 7), fin[1] - tam * math.sin(ang + math.pi / 7))
    dibujo.polygon([fin, izq, der], fill=color)


def _solape(x: float, y: float, ancho: float, puestas=(), margen: int = 5) -> float:
    """Cuanto pisa el RECTANGULO de la etiqueta a las cajas y a las etiquetas ya puestas.

    Mirar solo el centro no basta: lo que invade la caja es el ancho del texto. Se devuelve
    area, y no si/no, para poder quedarse con el menos malo cuando no hay ningun hueco.
    """
    izq, der, arr, aba = x - ancho / 2 - 5, x + ancho / 2 + 5, y - 9, y + 10
    total = 0.0
    cajas = [(cx, cy, w, h) for _, _, cx, cy, w, h, _ in NODOS.values()]
    cajas += list(puestas)
    for cx, cy, w, h in cajas:
        ancho_comun = min(der, cx + w + margen) - max(izq, cx - margen)
        alto_comun = min(aba, cy + h + margen) - max(arr, cy - margen)
        if ancho_comun > 0 and alto_comun > 0:
            total += ancho_comun * alto_comun
    return total


def _hueco(p1, p2, ancho: float, puestas, desp: int = 0):
    """Donde poner la etiqueta: el primer sitio libre sobre la flecha, apartandola a un lado
    si hace falta. Si NINGUNO esta libre (pasa en tramos cortos entre dos cajas) se devuelve
    el que menos pisa, que es mejor que dejarla encima del titulo de una caja.
    """
    import math

    largo = math.hypot(p2[0] - p1[0], p2[1] - p1[1]) or 1
    nx, ny = -(p2[1] - p1[1]) / largo, (p2[0] - p1[0]) / largo
    pasos = (0.5, 0.38, 0.62, 0.3, 0.7, 0.22, 0.78, 0.14, 0.86)
    mejor, mejor_area = None, None
    for lado in (0, 22, -22, 38, -38, 56, -56, 74, -74):
        for t in pasos:
            x = p1[0] + (p2[0] - p1[0]) * t + nx * lado
            y = p1[1] + (p2[1] - p1[1]) * t + ny * lado + desp
            area = _solape(x, y, ancho, puestas)
            if area == 0:
                return x, y
            if mejor_area is None or area < mejor_area:
                mejor, mejor_area = (x, y), area
    return mejor


def png(destino: pathlib.Path) -> None:
    img = Image.new("RGB", (ANCHO, ALTO), "white")
    d = ImageDraw.Draw(img)
    f_tit, f_caja, f_det, f_eti = _fuente(23, True), _fuente(15, True), _fuente(12), _fuente(11, True)

    d.text((50, 38), "Jev Trader · arquitectura final", font=f_tit, fill="#1a1a1a")
    d.text((50, 70), "El monto no lo decide ningún modelo: sale de decision.py. 11-12-2026",
           font=_fuente(13), fill="#555555")

    # Flechas primero, cajas despues, y las etiquetas de las flechas al final de todo.
    pendientes: list[tuple[float, float, str, str]] = []
    ocupado: list[tuple[float, float, float, float]] = []
    for origen, hasta, etiqueta, estilo in FLECHAS:
        a = NODOS[origen][2:6]
        b = NODOS[hasta][2:6]
        ca = (a[0] + a[2] / 2, a[1] + a[3] / 2)
        cb = (b[0] + b[2] / 2, b[1] + b[3] / 2)
        p1, p2 = _borde(a, cb), _borde(b, ca)
        corte = estilo == "corte"
        color = "#b03a35" if corte else "#7a8899"
        if corte:
            for i in range(0, 100, 10):
                t1, t2 = i / 100, min((i + 5) / 100, 1)
                d.line([(p1[0] + (p2[0] - p1[0]) * t1, p1[1] + (p2[1] - p1[1]) * t1),
                        (p1[0] + (p2[0] - p1[0]) * t2, p1[1] + (p2[1] - p1[1]) * t2)],
                       fill=color, width=3)
            mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
            d.line([(mx - 11, my - 11), (mx + 11, my + 11)], fill=color, width=5)
            d.line([(mx - 11, my + 11), (mx + 11, my - 11)], fill=color, width=5)
        else:
            d.line([p1, p2], fill=color, width=2)
            _punta(d, p1, p2, color)
        if etiqueta:
            # El punto medio a veces cae DENTRO de una caja; se prueban varias posiciones a
            # lo largo de la flecha y se usa la primera que queda al aire.
            ancho_eti = d.textlength(etiqueta, font=f_eti)
            mx, my = _hueco(p1, p2, ancho_eti, ocupado, 30 if corte else 0)
            ocupado.append((mx - ancho_eti / 2 - 5, my - 9, ancho_eti + 10, 19))
            # Se apuntan y se pintan despues de las cajas: si no, las cajas las tapan.
            pendientes.append((mx, my, etiqueta, color))

    for titulo, detalle, x, y, w, h, kind in NODOS.values():
        relleno, borde, discontinuo = ESTILOS[kind]
        if discontinuo:
            d.rectangle([x, y, x + w, y + h], fill=relleno)
            paso, en = 7, True
            for px in range(x, x + w, paso):
                if en:
                    d.line([(px, y), (min(px + paso, x + w), y)], fill=borde, width=2)
                    d.line([(px, y + h), (min(px + paso, x + w), y + h)], fill=borde, width=2)
                en = not en
            en = True
            for py in range(y, y + h, paso):
                if en:
                    d.line([(x, py), (x, min(py + paso, y + h))], fill=borde, width=2)
                    d.line([(x + w, py), (x + w, min(py + paso, y + h))], fill=borde, width=2)
                en = not en
        else:
            grosor = 3 if kind == "dinero" else 2
            d.rectangle([x, y, x + w, y + h], fill=relleno, outline=borde, width=grosor)
        d.text((x + 12, y + 10), titulo, font=f_caja, fill="#1a1a1a")
        cursor = y + 32
        for linea in _partir(detalle, f_det, w - 24, d):
            d.text((x + 12, cursor), linea, font=f_det, fill="#333333")
            cursor += 16

    for mx, my, etiqueta, color in pendientes:
        ancho_txt = d.textlength(etiqueta, font=f_eti)
        d.rectangle([mx - ancho_txt / 2 - 5, my - 9, mx + ancho_txt / 2 + 5, my + 10],
                    fill="white", outline="#d8dee6")
        d.text((mx - ancho_txt / 2, my - 7), etiqueta, font=f_eti, fill=color)

    # Leyenda
    ly = 830
    d.text((50, ly - 28), "Leyenda", font=_fuente(14, True), fill="#1a1a1a")
    for i, (kind, texto) in enumerate(LEYENDA):
        relleno, borde, _ = ESTILOS[kind]
        bx = 50 + (i % 3) * 420
        by = ly + (i // 3) * 36
        d.rectangle([bx, by, bx + 26, by + 18], fill=relleno, outline=borde, width=2)
        d.text((bx + 36, by + 2), texto, font=_fuente(13), fill="#333333")
    d.line([(1050, ly + 4), (1086, ly + 4)], fill="#b03a35", width=3)
    d.line([(1062, ly - 5), (1074, ly + 13)], fill="#b03a35", width=4)
    d.line([(1062, ly + 13), (1074, ly - 5)], fill="#b03a35", width=4)
    d.text((1096, ly + 2), "Camino que NO existe", font=_fuente(13), fill="#333333")

    img.save(destino, "PNG")


def drawio(destino: pathlib.Path) -> None:
    celdas = []
    for cid, (titulo, detalle, x, y, w, h, kind) in NODOS.items():
        valor = sx.escape(titulo) + "&#10;" + sx.escape(detalle).replace("\n", "&#10;")
        estilo = ("rounded=0;whiteSpace=wrap;html=1;align=left;verticalAlign=top;"
                  "spacing=8;fontSize=12;" + DRAWIO[kind])
        celdas.append(
            f'        <mxCell id="{cid}" value="{valor}" style="{estilo}" vertex="1" parent="1">\n'
            f'          <mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/>\n'
            f'        </mxCell>')
    for i, (origen, destino_id, etiqueta, estilo) in enumerate(FLECHAS):
        if estilo == "corte":
            e = ("edgeStyle=none;html=1;dashed=1;strokeWidth=3;strokeColor=#B03A35;"
                 "endArrow=cross;endSize=12;fontColor=#B03A35;fontSize=11;fontStyle=1;")
        else:
            e = ("edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;strokeColor=#7A8899;"
                 "fontSize=11;fontStyle=1;")
        celdas.append(
            f'        <mxCell id="f{i}" value="{sx.escape(etiqueta)}" style="{e}" '
            f'edge="1" parent="1" source="{origen}" target="{destino_id}">\n'
            f'          <mxGeometry relative="1" as="geometry"/>\n'
            f'        </mxCell>')
    cuerpo = "\n".join(celdas)
    destino.write_text(
        '<mxfile host="app.diagrams.net" type="device">\n'
        '  <diagram name="Arquitectura final" id="jev-trader-final">\n'
        f'    <mxGraphModel dx="1560" dy="980" grid="0" gridSize="10" page="1" '
        f'pageWidth="1560" pageHeight="980" math="0" shadow="0">\n'
        '      <root>\n'
        '        <mxCell id="0"/>\n'
        '        <mxCell id="1" parent="0"/>\n'
        f'{cuerpo}\n'
        '      </root>\n'
        '    </mxGraphModel>\n'
        '  </diagram>\n'
        '</mxfile>\n', encoding="utf-8")


if __name__ == "__main__":
    SALIDA.mkdir(parents=True, exist_ok=True)
    png(SALIDA / "architecture-final.png")
    drawio(SALIDA / "architecture-final.drawio")
    print("Escritos:")
    for n in ("architecture-final.png", "architecture-final.drawio"):
        print(f"  docs/specs/{n}  ({(SALIDA / n).stat().st_size:,} bytes)")
