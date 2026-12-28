"""Interfaz común de las fuentes de datos de mercado y temporalidades canónicas.

Todo lo que está arriba de esta capa (`decision.py`, `jev.py`, la bitácora, la UI) no sabe
de qué API vienen los datos: solo los adaptadores conocen cada API.

Un adaptador implementa:
    get_candles(symbol, timeframe, limit) -> DataFrame OHLCV
    get_rules(symbol)                     -> dict con las claves de REGLAS_CLAVES
    get_price(symbol)                     -> float
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd

#: Columnas que devuelve get_candles (índice: tiempo de apertura de la vela).
COLUMNAS_OHLCV = ["open", "high", "low", "close", "volume"]

#: Claves que devuelve get_rules. Los números van como texto para usarlos con Decimal
#: sin perder precisión: así `decision.py` calcula montos exactos.
REGLAS_CLAVES = ("base", "quote", "step_size", "tick_size", "min_qty", "min_notional")


@dataclass(frozen=True)
class Temporalidad:
    """Una temporalidad de las que puede elegir Axel."""
    clave: str       # canónica, la que usa el resto del programa: "15m", "1h", ...
    etiqueta: str    # lo que se ve en pantalla
    minutos: int     # duración de una vela, para el evaluador automático


#: Las seis temporalidades del PRD (RF3), en orden de más rápida a más lenta.
TEMPORALIDADES: dict[str, Temporalidad] = {
    t.clave: t for t in (
        Temporalidad("15m", "Velas de 15 minutos: muy rápido", 15),
        Temporalidad("1h", "Velas de 1 hora: recomendado", 60),
        Temporalidad("4h", "Velas de 4 horas: tranquilo", 240),
        Temporalidad("1d", "Velas de 1 día: muy tranquilo", 1440),
        Temporalidad("1w", "Velas de 1 semana: a largo plazo", 10080),
        Temporalidad("1M", "Velas de 1 mes: panorama general", 43200),
    )
}


def minutos(clave: str) -> int:
    return TEMPORALIDADES[clave].minutos


def cierre_de_cada_vela(indice, timeframe: str):
    """Cuándo cierra cada vela, exacto.

    No se suman minutos a ojo: un mes no dura 43.200 minutos todos los meses, y equivocarse
    por poco aquí deja pasar una vela que todavía se está formando, que es justo lo que no
    puede pasar (ver `recortar_hasta`).
    """
    import pandas as pd

    if timeframe == "1M":
        return indice + pd.offsets.MonthBegin(1)
    return indice + pd.Timedelta(minutes=minutos(timeframe))


def recortar_hasta(df, hasta, timeframe: str):
    """Solo las velas que YA HABÍAN CERRADO en `hasta`. Para reproducir un día pasado.

    Esta función es la que impide mirar el futuro, y por eso tira la vela que está a medio
    formar en vez de quedársela.

    El motivo es que una vela OHLC no guarda el orden de lo que pasó dentro. La vela de 4
    horas que contiene el momento de la decisión ya conoce el máximo y el mínimo de esas
    cuatro horas, incluidas las que todavía no han ocurrido. Usarla no es un error pequeño:
    es contarle al sistema cómo acaba la película. Y el resultado de esa trampa no es un
    backtest malo, es uno **bueno y falso**, que anima a operar con dinero de verdad.

    `hasta` en UTC. Si viene con zona horaria se pasa a UTC y se le quita, que es como
    vienen los índices de las dos fuentes.
    """
    import pandas as pd

    if hasta is None:
        return df
    corte = pd.Timestamp(hasta)
    corte = corte.tz_convert("UTC").tz_localize(None) if corte.tzinfo else corte
    return df[cierre_de_cada_vela(df.index, timeframe) <= corte]


def etiquetas(claves: tuple[str, ...] | None = None) -> dict[str, str]:
    """{etiqueta para la pantalla: clave canónica}, lista para un selectbox."""
    claves = claves or tuple(TEMPORALIDADES)
    return {TEMPORALIDADES[c].etiqueta: c for c in claves}



class Market(ABC):
    """Fuente de velas y reglas de un activo."""

    nombre: str = ""            # "Binance", "Alpaca"
    tipo_activo: str = ""       # "cripto" | "accion"
    sugerencias: tuple[str, ...] = ()
    #: Temporalidad canónica -> formato de esta API. Solo estas se pueden pedir.
    mapa_temporalidades: dict[str, str] = {}

    # -- temporalidades --

    def temporalidades(self) -> tuple[str, ...]:
        """Claves canónicas que esta fuente admite, en el orden del PRD."""
        return tuple(c for c in TEMPORALIDADES if c in self.mapa_temporalidades)

    def tf_api(self, timeframe: str) -> str:
        """Traduce la temporalidad canónica al formato de esta API."""
        try:
            return self.mapa_temporalidades[timeframe]
        except KeyError:
            raise ValueError(
                f"{self.nombre} no admite la temporalidad «{timeframe}». "
                f"Disponibles: {', '.join(self.temporalidades())}."
            ) from None

    # -- datos --

    @abstractmethod
    def get_candles(self, symbol: str, timeframe: str = "4h", limit: int = 300,
                    hasta=None) -> pd.DataFrame:
        """Velas OHLCV, la más reciente al final.

        Con `hasta` (un datetime en UTC) devuelve el mercado **tal como se veía entonces**:
        solo las velas que ya habían cerrado. Es lo que permite reproducir un día pasado sin
        mirar el futuro. Ver `recortar_hasta`.
        """

    @abstractmethod
    def get_rules(self, symbol: str) -> dict:
        """Reglas del activo (incrementos y mínimos). Ver REGLAS_CLAVES."""

    @abstractmethod
    def get_price(self, symbol: str) -> float:
        """Último precio."""

    def listar_activos(self, limite: int = 200) -> tuple[str, ...]:
        """Los activos más líquidos de esta fuente, del más negociado al menos.

        Para el embudo: sin esto solo se puede mirar una lista escrita a mano, y un filtro
        estricto sobre catorce candidatos da cero casi siempre.

        Devuelve una tupla vacía si la fuente no sabe listar. Vacío significa «no puedo
        darte un universo», no «no hay nada que mirar»: quien llame tiene que notar la
        diferencia y no quedarse callado.
        """
        return ()

    def estado_mercado(self) -> tuple[bool | None, str] | None:
        """(abierto, aviso) para mercados con horario. None si opera siempre (cripto).

        `abierto` tiene tres valores a propósito, no dos: `True`, `False` y `None` cuando no
        se pudo averiguar. "No lo sé" no es lo mismo que "está cerrada", y confundirlos hace
        que un fallo de red se convierta en un motivo falso en la pantalla de Axel.
        """
        return None


def validar_reglas(reglas: dict) -> dict:
    """Comprueba que un adaptador devolvió todas las claves que espera decision.py."""
    faltan = [k for k in REGLAS_CLAVES if k not in reglas]
    if faltan:
        raise ValueError(f"Reglas incompletas, faltan: {', '.join(faltan)}")
    return reglas
