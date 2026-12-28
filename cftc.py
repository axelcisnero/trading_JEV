"""Posicionamiento de los grandes especuladores, del informe COT de la CFTC.

Dice cómo están apostando los operadores grandes: neto positivo es que hay más apuestas a la
subida que a la bajada. Es lo más cerca que tiene el sistema de una respuesta a «¿a la subida
o a la bajada?» que no salga de mirar el precio.

**No decide nada.** El dato entra en el `state` que Jev lee, y Jev lo tiene en cuenta al
responder lo que ya responde. No hay ninguna regla nueva en `decision.py`: añadir una séptima
regla cambiaría la lógica de la decisión, y eso es otra conversación.

## Tres cosas que este módulo hace a propósito

**El contrato se nombra a mano.** Buscar «BITCOIN» por parecido devuelve seis contratos, entre
ellos `BITCOIN CASH PERP STYLE`, que es otra moneda. Es el mismo error que el `BTC` de Alpaca,
que daba una minera de oro (#72). Por eso `CONTRATOS` está escrito entero y hay prueba.

**Si no se sabe, no se manda nada.** La mayoría de los activos de Axel no tienen COT: no hay
informe de acciones sueltas, ni de Solana, Dogecoin o Cardano. Devolver 0 para esos se leería
como «los especuladores están equilibrados», y la verdad es «aquí no hay dato». La misma regla
que ya tiene `bolsa_abierta` en el orquestador.

**El dato es viejo y se dice.** El informe sale los viernes y refleja el martes anterior, así
que puede tener diez días. Nunca se enseña sin su fecha.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date

import config

API = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"

#: De activo a contrato, con el nombre EXACTO que usa la CFTC. Nada de buscar por parecido:
#: para «BITCOIN» hay seis contratos y para «XRP» ocho, y elegir mal da el número de otro
#: mercado sin dar ningún error.
#:
#: Los índices usan el contrato «Consolidated», que junta todos los tamaños. SPY y QQQ no son
#: los futuros, pero siguen al mismo índice, así que el posicionamiento del futuro es lo más
#: parecido que hay. Eso se dice en pantalla.
CONTRATOS = {
    "BTCUSDT": "BITCOIN - CHICAGO MERCANTILE EXCHANGE",
    "ETHUSDT": "ETHER CASH SETTLED - CHICAGO MERCANTILE EXCHANGE",
    "XRPUSDT": "XRP - CHICAGO MERCANTILE EXCHANGE",
    "SPY": "S&P 500 Consolidated - CHICAGO MERCANTILE EXCHANGE",
    "QQQ": "NASDAQ-100 Consolidated - CHICAGO MERCANTILE EXCHANGE",
}

#: Cuánto se guarda una respuesta. El informe es SEMANAL: preguntar más de una vez por hora
#: es gastar red para que te den el mismo número.
VIGENCIA_S = 3600

_cache: dict[str, tuple[float, "Posicion | None"]] = {}


@dataclass(frozen=True)
class Posicion:
    """Lo que dice el último informe sobre un contrato."""
    activo: str
    contrato: str
    largos: int
    cortos: int
    informe: date

    @property
    def neto(self) -> int:
        return self.largos - self.cortos

    @property
    def sesgo(self) -> str:
        """Hacia dónde apuestan, en palabras. Sin esto el signo no dice nada a quien no opera."""
        if self.neto > 0:
            return "más apuestas a la subida que a la bajada"
        if self.neto < 0:
            return "más apuestas a la bajada que a la subida"
        return "igualados"

    def como_texto(self) -> str:
        """Siempre con la fecha: el informe puede tener diez días."""
        # Los miles se separan aparte. Hacerlo sobre la frase entera convertía en punto la
        # coma que va antes de «informe», y quedaba «a la bajada). informe del».
        #
        # Y van con ESPACIO, no con punto. En la misma pantalla hay precios como 737.03,
        # donde el punto es el decimal, así que «-109.690 contratos» se leía como ciento
        # nueve coma seis. El punto no puede significar dos cosas a la vez.
        #
        # Se arregla por aquí y no en los precios porque esos números Axel los copia y los
        # pega en Binance o en su bróker, y allí el decimal es un punto. Cambiarlos a coma
        # se leería mejor y haría que pegara «737,03» en un campo que espera «737.03».
        numero = f"{self.neto:+,}".replace(",", " ")
        return (f"{numero} contratos netos de especuladores ({self.sesgo}), "
                f"informe del {self.informe:%d-%m-%Y}")


class SinRespuesta(RuntimeError):
    """No se pudo preguntar. Distinto de «pregunté y no hay dato para este activo»."""


def _pedir(contrato: str) -> dict | None:
    params = {
        "$where": f"market_and_exchange_names='{contrato}'",
        "$limit": 1,
        "$order": "report_date_as_yyyy_mm_dd DESC",
    }
    url = f"{API}?{urllib.parse.urlencode(params)}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "JevTrader/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            filas = json.load(r)
    except (urllib.error.URLError, OSError, TimeoutError, ValueError) as e:
        raise SinRespuesta(config.redact(str(e))) from None
    return filas[0] if filas else None


def posicion_de(simbolo: str) -> Posicion | None:
    """El posicionamiento de un activo, o `None` si la CFTC no cubre ese activo.

    `None` significa «no hay informe de esto», que NO es lo mismo que un fallo de red: eso
    lanza `SinRespuesta`. Quien llame tiene que poder decir las dos cosas por separado.
    """
    contrato = CONTRATOS.get(simbolo.upper().strip())
    if not contrato:
        return None

    ahora = time.time()
    guardado = _cache.get(contrato)
    if guardado and ahora - guardado[0] < VIGENCIA_S:
        return guardado[1]

    fila = _pedir(contrato)
    if fila is None:
        _cache[contrato] = (ahora, None)
        return None
    try:
        p = Posicion(
            activo=simbolo.upper().strip(),
            contrato=contrato,
            largos=int(fila["noncomm_positions_long_all"]),
            cortos=int(fila["noncomm_positions_short_all"]),
            informe=date.fromisoformat(fila["report_date_as_yyyy_mm_dd"][:10]),
        )
    except (KeyError, ValueError) as e:
        raise SinRespuesta(f"la CFTC devolvió algo que no supe leer ({e})") from None
    _cache[contrato] = (ahora, p)
    return p


def hay_cobertura(simbolo: str) -> bool:
    """Si este activo tiene informe. Sirve para no prometer en pantalla lo que no hay."""
    return simbolo.upper().strip() in CONTRATOS


def limpiar_cache() -> None:
    _cache.clear()
