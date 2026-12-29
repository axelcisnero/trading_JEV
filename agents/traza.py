"""La traza de un análisis: qué recibió y qué devolvió cada agente (RF10).

Sirve para dos cosas distintas, y por eso existe:

1. Que Axel pueda abrir "Cómo se decidió" y ver por dónde pasó la decisión, en vez de tener
   que creerse un número.
2. Que se pueda demostrar, mirando la traza, que **el LLM no tocó los montos**: el paso del
   Analista de contexto no devuelve ni precios ni cantidades, y el del Gestor de riesgo dice
   de dónde salió cada número.

Nada de lo que entra aquí se muestra sin pasar por `config.redact()`, y las imágenes no entran:
una captura del gráfico puede tener saldos, nombres o la pantalla entera de Axel.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import config

#: Claves que nunca se copian a la traza, vengan de donde vengan.
PROHIBIDAS = ("imagen", "image", "assets", "data_base64", "api_key", "key", "token",
              "authorization", "secret", "clave", "contrasena", "contraseña", "secreto",
              "captura", "credencial", "password")

#: Un texto más largo que esto se corta: la traza se lee en pantalla, no es un log.
LARGO_MAXIMO = 600


def _limpiar(valor: Any, profundidad: int = 0) -> Any:
    """Deja el valor listo para enseñarse: sin secretos, sin imágenes y sin tochos."""
    if profundidad > 4:
        return "..."
    if isinstance(valor, dict):
        return {k: ("(no se guarda)" if any(p in str(k).lower() for p in PROHIBIDAS)
                    else _limpiar(v, profundidad + 1))
                for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_limpiar(v, profundidad + 1) for v in valor[:20]]
    if isinstance(valor, bytes):
        return f"({len(valor)} bytes, no se guardan)"
    if isinstance(valor, str):
        limpio = config.redact(valor)
        return limpio if len(limpio) <= LARGO_MAXIMO else limpio[:LARGO_MAXIMO] + "… (cortado)"
    if isinstance(valor, (int, float, bool)) or valor is None:
        return valor
    return config.redact(str(valor))[:LARGO_MAXIMO]


@dataclass
class Paso:
    """Lo que hizo un agente."""
    agente: str
    rol: str
    con_que: str                 # "código", "motor de decisión", "asistente de texto"...
    recibio: dict = field(default_factory=dict)
    devolvio: dict = field(default_factory=dict)
    segundos: float = 0.0
    estado: str = "ok"           # ok | omitido | error | veto
    nota: str = ""

    def como_dict(self) -> dict:
        return {"agente": self.agente, "rol": self.rol, "con_que": self.con_que,
                "recibio": _limpiar(self.recibio), "devolvio": _limpiar(self.devolvio),
                "segundos": round(self.segundos, 2), "estado": self.estado,
                "nota": config.redact(self.nota)}


class Traza:
    """Los pasos de un análisis, en orden."""

    def __init__(self) -> None:
        self.pasos: list[Paso] = []

    def anotar(self, paso: Paso) -> Paso:
        self.pasos.append(paso)
        return paso

    def medir(self, agente: str, rol: str, con_que: str, recibio: dict | None = None):
        """Context manager que cronometra un agente y lo anota pase lo que pase.

            with traza.medir("Decisor", "veredicto", "Jev", {"activo": "BTCUSDT"}) as paso:
                paso.devolvio = {...}
        """
        return _Medicion(self, agente, rol, con_que, recibio or {})

    # -- lectura --

    def como_lista(self) -> list[dict]:
        return [p.como_dict() for p in self.pasos]

    def agente(self, nombre: str) -> Paso | None:
        for p in self.pasos:
            if p.agente == nombre:
                return p
        return None

    @property
    def hubo_veto(self) -> bool:
        return any(p.estado == "veto" for p in self.pasos)

    def __len__(self) -> int:
        return len(self.pasos)


class _Medicion:
    def __init__(self, traza: Traza, agente: str, rol: str, con_que: str, recibio: dict):
        self.paso = Paso(agente=agente, rol=rol, con_que=con_que, recibio=recibio)
        self.traza = traza
        self._t0 = 0.0

    def __enter__(self) -> Paso:
        self._t0 = time.perf_counter()
        self.traza.anotar(self.paso)
        return self.paso

    def __exit__(self, tipo, valor, tb) -> bool:
        self.paso.segundos = time.perf_counter() - self._t0
        if tipo is not None:
            # El error se anota y se deja subir: quien llamó decide si el análisis sigue.
            self.paso.estado = "error"
            self.paso.nota = config.redact(f"{tipo.__name__}: {valor}")
        return False
