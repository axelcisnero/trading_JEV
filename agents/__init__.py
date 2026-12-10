"""Agentes de la aplicación (RF10).

No confundir con `.claude/agents/`, que son los agentes que **escriben** este proyecto. Estos
son los que corren dentro de la app cuando Axel pulsa Analizar.
"""
from agents.orchestrator import Peticion, Resultado, analizar
from agents.traza import Paso, Traza

__all__ = ["Peticion", "Resultado", "analizar", "Paso", "Traza"]
