"""Operar a la baja comprando: ETF inversos.

Un ETF inverso sube cuando su índice baja. Como se **compra**, no hace falta margen ni abrir
un short, así que encaja con todo lo que ya existe: riesgo fijo, stop, take profit y la
confirmación de Axel por cada orden.

Dos límites, los dos a propósito, y los dos son el contenido real de este módulo.

**Solo índices.** Si el sistema ve caída en SPY hay algo que es exactamente lo contrario de
SPY. Si la ve en NVDA, no existe un inverso de NVDA, y proponer SQQQ porque NVDA está en el
Nasdaq sería cambiar una cosa por otra parecida. Es el mismo error que confundir BITCOIN con
BITCOIN CASH, o pedir «BTC» y recibir una minera de oro inglesa. El mapa está escrito a
mano por eso.

**Nada apalancado.** SQQQ (−3x), SPXU (−3x) y SDS (−2x) se pueden comprar en Alpaca y aun
así no están aquí. No por prudencia genérica:

- Un −3x pierde tres veces más rápido, y el tamaño por riesgo fijo de `decision.py` da por
  supuesto que el activo se mueve como su índice.
- Se reajustan a diario, así que en un mercado que sube y baja pierden valor **aunque el
  índice acabe donde empezó**. No sirven para horizontes de días, que son los de aquí.

Están ausentes, no «disponibles con un aviso». Axel pidió algo usable por alguien sin
nociones de trading, y un −3x delante de esa persona contradice el encargo.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Inverso:
    """El ETF que sube cuando baja su índice."""
    simbolo: str
    indice: str
    nombre: str

    def como_texto(self) -> str:
        return (f"{self.simbolo} ({self.nombre}): sube cuando {self.indice} baja, "
                f"y se compra como cualquier acción.")


#: Índice → su inverso sin apalancamiento. Escrito a mano, uno por uno.
#: Las claves son los símbolos tal como los pide Alpaca.
INVERSOS: dict[str, Inverso] = {
    "SPY": Inverso("SH", "SPY", "ProShares Short S&P500"),
    "QQQ": Inverso("PSQ", "QQQ", "ProShares Short QQQ"),
    "DIA": Inverso("DOG", "DIA", "ProShares Short Dow30"),
    "IWM": Inverso("RWM", "IWM", "ProShares Short Russell2000"),
}

#: Los que existen y NO se usan, con el motivo. Está aquí para que quien lo lea vea que la
#: ausencia es una decisión y no un olvido, y para que una prueba pueda comprobarlo.
APALANCADOS_FUERA = {
    "SQQQ": "−3x del Nasdaq: pierde tres veces más rápido y se reajusta a diario.",
    "SPXU": "−3x del S&P 500: igual que SQQQ.",
    "SDS": "−2x del S&P 500: igual, en menor grado.",
}


def para(simbolo: str) -> Inverso | None:
    """El inverso de este activo, o `None` si no tiene uno honesto.

    `None` es la respuesta correcta y frecuente: la mayoría de los activos (cualquier acción
    suelta, y toda la cripto) no tienen inverso. Devolver «algo parecido» sería peor que
    devolver nada.
    """
    return INVERSOS.get(simbolo.upper().strip())


def hay_para(simbolo: str) -> bool:
    return para(simbolo) is not None


def por_que_no(simbolo: str, es_cripto: bool = False) -> str:
    """Qué decirle a Axel cuando ve una caída y no hay nada que comprar.

    Se dice en vez de callarlo: si la pantalla no explica por qué unas veces ofrece operar
    la bajada y otras no, parece que el sistema falla a ratos.
    """
    if es_cripto:
        return ("En cripto al contado no hay forma de operar la bajada: no existe un "
                "equivalente inverso que se pueda comprar. Si ya tienes el activo, lo que "
                "sí puedes hacer es reducir la posición o subir tu stop.")
    return (f"No existe un instrumento que sea lo contrario de {simbolo.upper()}. Los hay "
            f"para índices enteros (S&P 500, Nasdaq, Dow, Russell), no para una acción "
            f"suelta. Esto se queda en información: te dice que no compres, no que vendas.")
