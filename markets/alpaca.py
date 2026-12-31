"""Alpaca: velas y reglas de acciones de EE. UU.

Solo lectura, pero a diferencia de Binance esta API **sí pide claves** incluso para los datos:
`ALPACA_API_KEY` y `ALPACA_API_SECRET`, que se leen con `config.get_secret` y no se escriben
en ningún sitio.

Dos diferencias con cripto que el resto del programa tiene que conocer, y por eso salen de aquí:

1. **La bolsa cierra.** `estado_mercado()` pregunta el horario a Alpaca en vez de adivinarlo:
   festivos, medias sesiones y cambios de hora los sabe Alpaca, no nosotros.
2. **El plan gratis da datos con retraso.** Son del feed IEX, no del consolidado, y el precio
   que se ve puede ir hasta 15 minutos por detrás. Eso se avisa, no se esconde: una decisión
   sobre un precio viejo es una decisión mala.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

import config
from markets.base import Market, minutos, recortar_hasta, validar_reglas

DATOS = "https://data.alpaca.markets"
#: El horario y la ficha del activo viven en la API de trading. Paper y real responden lo mismo
#: para esto, y las claves de Axel son de paper.
TRADING = "https://paper-api.alpaca.markets"

#: Feed del plan gratuito. El consolidado (SIP) es de pago.
FEED = "iex"

AVISO_RETRASO = ("Datos del plan gratis de Alpaca (feed IEX): el precio puede ir hasta "
                 "15 minutos por detrás del mercado.")


#: Un símbolo de bolsa: letras, y como mucho un punto o un guion (BRK.B, RDS-A).
#: Hasta 10 porque los hay largos, como el FAKEPACA de los ejemplos de Alpaca. Lo que importa
#: no es la longitud, sino que no entren barras ni interrogantes y no se salga de la ruta.
SIMBOLO_VALIDO = re.compile(r"^[A-Z]{1,10}([.-][A-Z]{1,4})?$")


def _simbolo(symbol: str) -> str:
    """Comprueba el símbolo antes de meterlo en la URL.

    El símbolo lo escribe Axel a mano y va dentro de la **ruta** de una petición firmada con
    las claves. Sin comprobarlo, algo como `../../v2/account` sale de la ruta prevista. Hoy no
    hace daño porque `.upper()` lo rompe, pero eso es suerte, no una defensa.
    """
    s = (symbol or "").upper().strip()
    if not SIMBOLO_VALIDO.match(s):
        raise RuntimeError(
            f"Alpaca: «{symbol}» no parece un símbolo de bolsa. Se escriben en letras, por "
            f"ejemplo AAPL, NVDA o SPY.")
    return s


def _claves() -> dict:
    # required=False a propósito: si se dejara en True, `get_secret` lanzaría su propio error
    # y el aviso de abajo, que dice qué hacer, no se vería nunca.
    k = config.get_secret("ALPACA_API_KEY", required=False)
    s = config.get_secret("ALPACA_API_SECRET", required=False)
    if not k or not s:
        raise RuntimeError(
            "Faltan las claves de Alpaca. Crea ALPACA_API_KEY y ALPACA_API_SECRET "
            "como variables de usuario; mira la pestaña Ayuda.")
    return {"APCA-API-KEY-ID": k, "APCA-API-SECRET-KEY": s}


def _get(base: str, path: str, params: dict | None = None) -> dict:
    try:
        r = requests.get(base + path, params=params or {}, headers=_claves(), timeout=15)
        r.raise_for_status()
        return r.json()
    except requests.HTTPError as e:
        cuerpo = getattr(e.response, "text", "")[:200]
        raise RuntimeError(config.redact(f"Alpaca respondió {e.response.status_code}: {cuerpo}")) from None
    except RuntimeError:
        raise
    except Exception as e:
        raise RuntimeError(config.redact(f"No se pudo consultar Alpaca: {e}")) from None


#: La bolsa abre unas 6,5 horas al día y 5 días de 7, así que para juntar N velas intradía
#: hay que pedir bastante más tiempo del que durarían seguidas: 24/6,5 x 7/5 ≈ 5,2. Se usa 6
#: para ir sobrados. Pedir de más no cuesta nada, porque `sort=desc` + `limit` recorta a las
#: N más recientes; pedir de menos deja el gráfico sin EMAs.
HUECOS_INTRADIA = 6
HUECOS_DIARIO = 2        # festivos y fines de semana


def _como_utc(cuando) -> datetime:
    """Un datetime en UTC con zona, venga como venga. Alpaca pide RFC-3339."""
    d = cuando if isinstance(cuando, datetime) else datetime.fromisoformat(str(cuando))
    return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _desde(timeframe: str, limit: int, hasta=None) -> str:
    """Fecha de inicio para juntar `limit` velas, en el formato que pide Alpaca (RFC-3339).

    Con `hasta` se cuenta hacia atrás desde ESA fecha, no desde hoy. Contar desde hoy para
    reproducir un día de hace dos semanas pediría una ventana que empieza demasiado tarde y
    devolvería muchas menos velas de las que hacen falta, sin avisar de nada.
    """
    periodo = minutos(timeframe)
    holgura = HUECOS_INTRADIA if periodo < 1440 else HUECOS_DIARIO
    fin = datetime.now(timezone.utc) if hasta is None else _como_utc(hasta)
    inicio = fin - timedelta(minutes=periodo * limit * holgura)
    # Alpaca no tiene datos anteriores a 2016 y rechaza fechas absurdas.
    inicio = max(inicio, datetime(2016, 1, 4, tzinfo=timezone.utc))
    return inicio.strftime("%Y-%m-%dT%H:%M:%SZ")


class AlpacaMarket(Market):
    nombre = "Alpaca"
    tipo_activo = "accion"
    sugerencias = ("AAPL", "NVDA", "MSFT", "TSLA", "AMZN", "GOOGL", "SPY", "QQQ")
    #: Alpaca escribe las temporalidades a su manera.
    mapa_temporalidades = {"15m": "15Min", "1h": "1Hour", "4h": "4Hour",
                           "1d": "1Day", "1w": "1Week", "1M": "1Month"}

    def get_candles(self, symbol: str, timeframe: str = "4h", limit: int = 300,
                    hasta=None) -> pd.DataFrame:
        params = {"timeframe": self.tf_api(timeframe), "limit": limit,
                  "start": _desde(timeframe, limit, hasta),
                  "feed": FEED, "adjustment": "split", "sort": "desc"}
        if hasta is not None:
            # Igual que en Binance: se pide el corte Y se recorta después, porque el
            # parámetro de la API incluye la vela que está a medio formar.
            params["end"] = _como_utc(hasta).strftime("%Y-%m-%dT%H:%M:%SZ")
        datos = _get(DATOS, f"/v2/stocks/{_simbolo(symbol)}/bars", params)
        barras = datos.get("bars") or []
        if not barras:
            raise RuntimeError(
                f"Alpaca no devolvió velas de «{symbol.upper()}». Comprueba que el símbolo "
                f"existe y que cotiza en una bolsa de EE. UU.")
        df = pd.DataFrame(barras)
        df["time"] = pd.to_datetime(df["t"], format="ISO8601", utc=True).dt.tz_localize(None)
        df = df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})
        # Se piden en orden descendente (las más recientes primero, que es lo que importa
        # cuando hay menos historia de la que se pidió) y se devuelven ascendentes.
        df = df[["time", "open", "high", "low", "close", "volume"]].set_index("time").sort_index()
        return recortar_hasta(df, hasta, timeframe)

    def get_price(self, symbol: str) -> float:
        datos = _get(DATOS, f"/v2/stocks/{_simbolo(symbol)}/trades/latest", {"feed": FEED})
        return float(datos["trade"]["p"])

    def get_rules(self, symbol: str) -> dict:
        """Reglas de la acción, preguntadas a Alpaca en vez de supuestas.

        Importa de verdad: si la acción no admite fracciones, el mínimo es **una acción
        entera**, y con poco capital puede que no entre ninguna. Mejor que `decision.py` lo
        sepa y diga que no, a que calcule 0,4 acciones que nadie puede comprar.
        """
        a = _get(TRADING, f"/v2/assets/{_simbolo(symbol)}")
        if not a.get("tradable", False):
            raise RuntimeError(f"Alpaca no deja operar «{symbol.upper()}» ahora mismo.")
        fraccionable = bool(a.get("fractionable"))
        paso = str(a.get("min_order_size") or "0.001") if fraccionable else "1"
        out = {"base": a.get("symbol", symbol.upper()), "quote": "USD",
               "step_size": paso,
               "tick_size": str(a.get("price_increment") or "0.01"),
               "min_qty": paso,
               "min_notional": "1"}   # Alpaca pide al menos 1 USD por orden
        return validar_reglas(out)

    def estado_mercado(self) -> tuple[bool | None, str]:
        """(abierto, aviso). El horario lo dice Alpaca: los festivos no se adivinan.

        `abierto` es None si el reloj no respondió. Antes aquí se devolvía `False`, que es
        mentira: decir "está cerrada" cuando lo que pasa es que no hay respuesta le da a Axel
        un motivo falso, y al Gestor de riesgo una razón para detener una compra correcta.
        """
        try:
            reloj = _get(TRADING, "/v2/clock")
        except RuntimeError:
            # Sin horario se sigue pudiendo mirar el gráfico; solo no se puede prometer que abra.
            return None, "No pude comprobar si la bolsa está abierta. " + AVISO_RETRASO

        abierto = bool(reloj.get("is_open"))
        if abierto:
            return True, f"Bolsa abierta, cierra a las {_hora(reloj.get('next_close'))}. {AVISO_RETRASO}"
        return False, (f"**La bolsa está cerrada.** Abre el {_fecha_y_hora(reloj.get('next_open'))}. "
                       f"Las velas que ves son las de la última sesión. {AVISO_RETRASO}")


    def listar_activos(self, limite: int = 200) -> tuple[str, ...]:
        """Las acciones más negociadas, ordenadas por volumen **en dólares**.

        El cribador de Alpaca ordena por número de acciones, y eso asciende a las de centavos:
        medido el 28-12-2026, FBLG movió 4,3 millones de acciones a 0,03 dólares, o sea 0,1
        millones de dólares, y apareció por delante de NVDA, que movió 338 millones de dólares.
        Ordenar por acciones llenaría el embudo de ruido, así que se vuelve a pedir el precio
        y se reordena por dinero movido, que es lo que de verdad mide la liquidez.
        """
        # OJO con el tope: Alpaca RECHAZA `top` mayor que 100 con un 400, no lo recorta.
        #
        # Antes esto pedía `limite * 3`, así que con cualquier límite por encima de 33 la
        # llamada moría. El barrido de mercado pide 200, de modo que «Busca tú en acciones»
        # no funcionaba NUNCA: fallaba entero antes de mirar una sola vela. Lo encontré el
        # 29-12-2026 midiendo otra cosa, y llevaba desplegado desde que existe el barrido.
        #
        # Pedir 3 veces más servía para reordenar por dinero movido y quedarse con los
        # mejores. Con el tope de la API eso ya no se puede, así que se piden los 100 que
        # deja y se reordenan esos. Son los más activos de todas formas.
        datos = _get(DATOS, "/v1beta1/screener/stocks/most-actives",
                     {"top": min(max(limite * 3, 100), 100)})
        simbolos = []
        for a in datos.get("most_actives", []):
            sim = (a.get("symbol") or "").upper()
            if SIMBOLO_VALIDO.fullmatch(sim):
                simbolos.append(sim)
        if not simbolos:
            return ()
        por_dinero: list[tuple[float, str]] = []
        # En tandas, porque todos los símbolos en una sola URL no caben.
        for i in range(0, len(simbolos), 100):
            trozo = simbolos[i:i + 100]
            try:
                snaps = _get(DATOS, "/v2/stocks/snapshots",
                             {"symbols": ",".join(trozo), "feed": FEED})
            except RuntimeError:
                continue   # un trozo que falle no puede tumbar el universo entero
            for sim, d in (snaps or {}).items():
                barra = (d or {}).get("dailyBar") or {}
                try:
                    dinero = float(barra["c"]) * float(barra["v"])
                except (KeyError, TypeError, ValueError):
                    continue
                por_dinero.append((dinero, sim))
        por_dinero.sort(key=lambda x: (-x[0], x[1]))
        return tuple(sim for _, sim in por_dinero[:limite])

def _parsear(iso: str | None) -> datetime | None:
    if not iso:
        return None
    try:
        return datetime.fromisoformat(iso)
    except ValueError:
        return None


def _hora(iso: str | None) -> str:
    t = _parsear(iso)
    return t.strftime("%H:%M (%Z)") if t else "el cierre"


def _fecha_y_hora(iso: str | None) -> str:
    t = _parsear(iso)
    if not t:
        return "próximo día hábil"
    dias = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
    # El "hoy" es el de Nueva York, no el de UTC: a las 20:00 de allí ya es mañana en UTC, y
    # el aviso diría el día equivocado. El huso lo da la propia respuesta de Alpaca.
    hoy = datetime.now(t.tzinfo).date() if t.tzinfo else datetime.now(timezone.utc).date()
    cuando = "hoy" if t.date() == hoy else dias[t.weekday()]
    return f"{cuando} a las {t.strftime('%H:%M')} hora de Nueva York"
