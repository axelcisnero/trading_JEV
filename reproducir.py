"""Reproducir un día pasado: qué habría dicho el sistema entonces, y qué pasó después.

Idea de Axel. En vez de inventar un backtest sobre precios sueltos, se usa lo que él ya
tiene: las noticias que recibe cada mañana en su grupo, guardadas por día. Se le dan al
sistema **las noticias de ese día y las velas cortadas en ese día**, y luego se mira qué
hizo el precio después.

Es mejor que un backtest de precios en lo que más importa:

- Prueba el producto ENTERO, noticias incluidas. Un backtest normal no puede, porque no hay
  noticias históricas que darle.
- No hay sesgo de supervivencia: los activos son los que se nombraban ese día.
- Y la trampa de mirar el futuro se corta en un solo sitio (`markets.base.recortar_hasta`),
  no repartida por todo el código.

Lo que NO prueba, y conviene decirlo antes de que alguien lo suponga:

- La ejecución. Aquí no se coloca ninguna orden, así que no hay llenado ni huecos. Para eso
  está la otra mitad de la idea: operar en Alpaca paper día a día.
- Las reglas del par (`get_rules`) se piden a día de hoy, no a la fecha reproducida. Cambian
  muy poco y no afectan a la dirección de la decisión, pero no es histórico.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import partial
from pathlib import Path

import decision as dec
import explorador
import indicators
import journal
from agents import orchestrator as orq
from markets import fuente

#: De «WhatsApp Image 2026-12-14 at 6.37.53 AM (3).jpeg» salen la fecha y la hora.
_NOMBRE = re.compile(r"(\d{4})-(\d{2})-(\d{2})\s+at\s+(\d{1,2})\.(\d{2})\.(\d{2})\s*([AP])M",
                     re.IGNORECASE)
IMAGENES = {".jpg", ".jpeg", ".png", ".webp"}


@dataclass(frozen=True)
class Dia:
    """Un día de noticias de Axel, con el instante en que las tuvo todas."""
    fecha: date
    momento: datetime
    imagenes: tuple[Path, ...] = ()

    @property
    def cuantas(self) -> int:
        return len(self.imagenes)


@dataclass
class Reproduccion:
    """Lo que salió de reproducir un día."""
    dia: Dia
    candidatos: list = field(default_factory=list)
    guardados: list[int] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    error: str = ""


def _cuando(nombre: str) -> datetime | None:
    m = _NOMBRE.search(nombre)
    if not m:
        return None
    a, mes, d, h, mi, s, ampm = m.groups()
    hora = int(h) % 12 + (12 if ampm.upper() == "P" else 0)
    return datetime(int(a), int(mes), int(d), hora, int(mi), int(s))


def dias_de(carpeta: Path | str) -> list[Dia]:
    """Los días que hay en la carpeta de noticias, por la fecha de cada archivo.

    El día se saca del NOMBRE del archivo, no de la carpeta: las carpetas de Axel se llaman
    «Lunes» y «Martes», y eso no dice de qué semana son. Tampoco de la fecha del sistema de
    archivos, que cambia al copiar.

    **La hora se toma como UTC a propósito, aunque WhatsApp la escriba en hora local.** Es la
    opción conservadora: su hora local va por detrás de UTC, así que tratarla como UTC corta
    ANTES del momento real y nunca después. Cortar antes como mucho da menos información;
    cortar después sería mirar el futuro, que es el error que no se puede cometer.
    """
    carpeta = Path(carpeta)
    por_fecha: dict[date, list[tuple[datetime, Path]]] = {}
    for p in sorted(carpeta.rglob("*")):
        if p.suffix.lower() not in IMAGENES:
            continue
        cuando = _cuando(p.name)
        if cuando is None:
            continue
        por_fecha.setdefault(cuando.date(), []).append((cuando, p))
    dias = []
    for f, pares in sorted(por_fecha.items()):
        pares.sort()
        # El momento de la decisión es el de la ÚLTIMA noticia del día: antes de esa hora
        # Axel todavía no las tenía todas, y fingir que sí sería adelantarle información.
        dias.append(Dia(fecha=f, momento=pares[-1][0],
                        imagenes=tuple(p for _, p in pares)))
    return dias


def _cargar_cortado(simbolo: str, tf: str, nombre_fuente: str, *, hasta: datetime):
    """El mercado tal como se veía en `hasta`. Es el único sitio que toca las velas."""
    m = fuente(nombre_fuente)
    df = m.get_candles(simbolo, tf, hasta=hasta)
    if df.empty:
        raise RuntimeError(f"No hay velas de {simbolo} anteriores a {hasta:%d-%m-%Y %H:%M}.")
    return df, indicators.summarize(df), m.get_rules(simbolo)


def reproducir(dia: Dia, *, perfil: dec.Perfil, timeframe: str = "4h",
               horizonte: str = "dias", maximo: int = explorador.TOPE,
               al_avanzar=None, explorar=None) -> Reproduccion:
    """Corre el sistema entero sobre un día pasado, sin dejarle ver nada posterior."""
    def analizar_cortado(p: orq.Peticion):
        return orq.analizar(p, cargar_mercado=partial(_cargar_cortado, hasta=dia.momento))

    explorar = explorar or explorador.explorar
    try:
        ex = explorar("", imagenes=[p.read_bytes() for p in dia.imagenes],
                      timeframe=timeframe, horizonte=horizonte, perfil=perfil,
                      maximo=maximo, analizar=analizar_cortado, al_avanzar=al_avanzar)
    except Exception as e:
        return Reproduccion(dia=dia, error=str(e))
    return Reproduccion(dia=dia, candidatos=list(ex.candidatos),
                        avisos=list(ex.avisos), error=ex.error)


def guardar(rep: Reproduccion, bitacora: Path | str,
            timeframe: str = "4h") -> list[int]:
    """Anota las decisiones del día en una bitácora APARTE.

    Nunca en la de Axel. Una reproducción no es una decisión suya: nadie la confirmó y nadie
    arriesgó nada, así que contarla en su historial sería inflarlo con operaciones que no
    hizo. Y ese historial es con el que va a decidir si opera con dinero de verdad.
    """
    ids = []
    with journal.en_otra_bitacora(bitacora):
        for c in rep.candidatos:
            r = c.resultado
            if c.descartado or r is None or not getattr(r, "decision", None):
                continue
            ids.append(journal.guardar(
                c.simbolo, timeframe, r.decision, r.answers or {},
                {"reproduccion": rep.dia.fecha.isoformat(),
                 "momento": rep.dia.momento.isoformat(),
                 # De esto depende a QUÉ bolsa se le piden luego las velas para evaluar.
                 # Sin ello, `evaluator` cae en su valor por defecto y le pregunta a Binance
                 # por acciones de EE. UU.: 78 decisiones guardadas y cero evaluables, sin
                 # un solo error a la vista.
                 "tipo_de_activo": getattr(r, "tipo_activo", None) or "accion"},
                # Con la fecha del día reproducido, no la de hoy: el evaluador mira las
                # velas posteriores a lo anotado, y con la de hoy no habría ninguna.
                fecha=rep.dia.momento))
    rep.guardados = ids
    return ids
