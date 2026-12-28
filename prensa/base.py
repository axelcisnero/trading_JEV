"""Qué es una fuente de noticias, y qué promete.

Una clase por sitio de donde salen noticias, igual que `markets/` tiene una por bróker. Lo
que todas devuelven es **texto**: el mismo texto que hoy Axel pega a mano en «Qué mirar».

**Esto no decide, y tampoco nombra activos.** Produce texto y se aparta. Quien saca de ahí
«esto habla de Dogecoin, o sea DOGEUSDT» es `explorador`, que ya lo hace y está probado.

La única excepción es una fuente que traiga el símbolo **puesto por el proveedor**, como
Alpaca con las acciones. Ahí el dato viene de quien publica la noticia, no de una traducción
nuestra. La diferencia no es menor: adivinar el símbolo aquí fue justo el error que destapó
el issue #72, donde pedirle a Alpaca noticias de `BTC` devuelve una minera de oro.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Noticia:
    """Una noticia, ya limpia de HTML."""
    titular: str
    resumen: str = ""
    url: str = ""
    cuando: datetime | None = None
    #: Solo si los pone LA FUENTE. Vacío significa «esta fuente no dice de qué activo habla»,
    #: y entonces lo averigua `explorador`. Nunca se rellena adivinando.
    simbolos: tuple[str, ...] = ()

    def como_texto(self) -> str:
        cabecera = self.titular
        if self.simbolos:
            cabecera = f"[{', '.join(self.simbolos)}] {cabecera}"
        if self.cuando:
            cabecera = f"{self.cuando:%d-%m %H:%M} · {cabecera}"
        return f"{cabecera}\n{self.resumen}".strip()


@dataclass
class Tanda:
    """Lo que trajo una fuente en una pasada.

    `error` lleno y `noticias` vacía NO es lo mismo que las dos vacías. La primera dice «no
    pude preguntar» y la segunda «pregunté y hoy no hay nada». Confundirlas es la misma regla
    que ya tiene `seguimiento.py`, y por el mismo motivo: callar un fallo lo convierte en un
    dato tranquilizador que nadie pidió.
    """
    fuente: str
    noticias: list[Noticia] = field(default_factory=list)
    error: str = ""

    @property
    def hubo_respuesta(self) -> bool:
        return not self.error

    def como_texto(self) -> str:
        if not self.noticias:
            return ""
        cuerpo = "\n\n".join(n.como_texto() for n in self.noticias)
        return f"=== {self.fuente} ===\n\n{cuerpo}"


class FuenteNoticias:
    """Lo que toda fuente sabe hacer."""

    nombre = "sin nombre"

    def traer(self, *, limite: int = 30) -> Tanda:
        """Las últimas noticias. Nunca lanza: los fallos van en `Tanda.error`."""
        raise NotImplementedError


def juntar(tandas: list[Tanda]) -> tuple[str, list[str]]:
    """El texto de todas, y los avisos de las que no se pudieron leer.

    Los avisos se devuelven aparte para que la pantalla los enseñe. Un análisis hecho sobre la
    mitad de las fuentes, presentado como si fuera sobre todas, es peor que no tener análisis.
    """
    textos, avisos = [], []
    for t in tandas:
        if t.error:
            avisos.append(f"No pude leer {t.fuente}: {t.error}")
        elif not t.noticias:
            avisos.append(f"{t.fuente} respondió, pero hoy no traía nada.")
        else:
            textos.append(t.como_texto())
    return "\n\n".join(textos), avisos
