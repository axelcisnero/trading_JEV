"""El modo «pego noticias y dime qué mirar».

El flujo de siempre va al revés: primero eliges el activo, luego pegas la noticia. Eso obliga a
adivinar de qué va la noticia ANTES de leerla, y hace que una noticia de Nvidia pegada con
Bitcoin seleccionado se descarte entera por no hablar de Bitcoin.

Aquí el orden se invierte: pegas lo que te llegó, el modelo dice QUÉ ACTIVOS se nombran, y el
análisis de siempre —velas, indicadores, reglas y Jev— se corre sobre cada uno. La comparación
final la deciden las reglas con precios reales, no el modelo: él no ve ni un precio.

El reparto no cambia, solo el orden en que se usa:

    modelo  -> lee el material y nombra activos
    código  -> resuelve el símbolo, pide velas, corre las reglas
    Jev     -> contesta sobre cada activo
    código  -> ordena por el puntaje de las reglas
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import config
import decision as dec
import llm
from agents import orchestrator as orq

#: Nombres corrientes que la gente usa en un grupo de trading, y a qué símbolo van. La clave
#: se compara en minúsculas y sin acentos. No pretende ser exhaustiva: es el atajo para que
#: «el bitcoin» o «Ripple» no dependan de que el modelo acierte el símbolo.
ALIAS = {
    # Cripto, que en Binance cotizan contra USDT
    "bitcoin": "BTCUSDT", "btc": "BTCUSDT", "xbt": "BTCUSDT",
    "ethereum": "ETHUSDT", "eth": "ETHUSDT", "ether": "ETHUSDT",
    "solana": "SOLUSDT", "sol": "SOLUSDT",
    "bnb": "BNBUSDT", "binance coin": "BNBUSDT",
    "xrp": "XRPUSDT", "ripple": "XRPUSDT",
    "cardano": "ADAUSDT", "ada": "ADAUSDT",
    "dogecoin": "DOGEUSDT", "doge": "DOGEUSDT",
    # Acciones e índices
    "apple": "AAPL", "nvidia": "NVDA", "microsoft": "MSFT", "tesla": "TSLA",
    "amazon": "AMZN", "google": "GOOGL", "alphabet": "GOOGL", "meta": "META",
    "facebook": "META", "netflix": "NFLX", "s&p 500": "SPY", "sp500": "SPY",
    "s&p500": "SPY", "nasdaq": "QQQ", "nasdaq 100": "QQQ",
}

#: Cripto conocidas: si el símbolo acaba así, se pide a Binance y no a Alpaca.
_SUFIJOS_CRIPTO = ("USDT", "USDC", "BUSD")

#: Un símbolo de bolsa plausible. Sirve para no salir a pedir velas de «EL BANCO CENTRAL».
_PARECE_TICKER = re.compile(r"^[A-Z]{1,5}$")

#: Los únicos veredictos que valen como «esto se puede operar». Es una lista BLANCA a
#: propósito. Con una lista negra («todo lo que no diga NO OPERAR») la primera prueba de
#: verdad señaló «SEÑAL BAJISTA — NO COMPRAR» como lo mejor de la tanda, porque esa frase no
#: contiene «NO OPERAR». Un veredicto nuevo que alguien añada mañana se quedaría fuera por
#: defecto, que es el lado seguro del error.
OPERABLES = ("COMPRAR",)


@dataclass
class Candidato:
    """Un activo que salió de las noticias, con lo que se supo de él."""
    nombre: str
    simbolo: str = ""
    fuente: str = ""
    por_que: str = ""
    tono: int = 0
    #: Por qué no se pudo analizar. Vacío si sí se pudo.
    descartado: str = ""
    resultado: orq.Resultado | None = None

    @property
    def analizado(self) -> bool:
        return self.resultado is not None and not self.resultado.error

    @property
    def puntaje(self) -> float:
        """El puntaje de las REGLAS, que es lo que ordena. Sin análisis, no hay puntaje."""
        if not self.analizado or not self.resultado.decision:
            return -1.0
        return float(self.resultado.decision.get("puntaje") or 0.0)

    @property
    def accion(self) -> str:
        if not self.analizado or not self.resultado.decision:
            return ""
        return str(self.resultado.decision.get("accion") or "")


@dataclass
class Exploracion:
    """Lo que salió de una tanda de noticias."""
    candidatos: list[Candidato] = field(default_factory=list)
    resumen: str = ""
    riesgos: list[str] = field(default_factory=list)
    error: str = ""
    #: Lo que hubo que dejar fuera: capturas de más, archivos que no se pudieron leer. Se
    #: enseña siempre. Un análisis hecho sobre la mitad del material que subiste, presentado
    #: como si fuera sobre todo, es peor que no tener análisis.
    avisos: list[str] = field(default_factory=list)

    @property
    def analizados(self) -> list[Candidato]:
        """Los que se pudieron mirar, del mejor puntaje al peor."""
        return sorted([c for c in self.candidatos if c.analizado],
                      key=lambda c: c.puntaje, reverse=True)

    @property
    def sin_analizar(self) -> list[Candidato]:
        """Los que se nombraron pero no se pudieron mirar, y por qué."""
        return [c for c in self.candidatos if not c.analizado]

    @property
    def mejor(self) -> Candidato | None:
        """El de mejor puntaje ENTRE LOS OPERABLES, o `None` si no hay ninguno.

        Devuelve `None` cuando ninguno llega a señal, en vez del «menos malo»: en una tanda
        donde todo sale NO OPERAR, señalar un ganador sería inventar una señal que no existe,
        y encima con la cara de ser la conclusión del sistema.
        """
        for c in self.analizados:
            if c.accion.strip().upper() in OPERABLES:
                return c
        return None

    @property
    def para_revisar(self) -> list[Candidato]:
        """Los de la zona gris: ni señal ni descarte. Se enseñan, pero no como ganadores."""
        return [c for c in self.analizados if c.accion.strip().upper() == "REVISIÓN MANUAL"]


def _sin_acentos(t: str) -> str:
    tabla = str.maketrans("áéíóúÁÉÍÓÚàèìòùÀÈÌÒÙäëïöüÄËÏÖÜñÑ", "aeiouAEIOUaeiouAEIOUaeiouAEIOUnN")
    return t.translate(tabla)


def resolver(nombre: str, simbolo: str, tipo: str) -> tuple[str, str]:
    """Del nombre que dio el modelo al símbolo y la fuente de velas.

    Devuelve `("", "")` si no se puede resolver con confianza. Preferir no resolver a resolver
    mal: un símbolo equivocado hace que el sistema analice OTRA empresa y lo enseñe como si
    fuera la de la noticia, que es la clase de error que nadie detecta mirando la pantalla.
    """
    clave = _limpiar(nombre)
    if clave in ALIAS:
        return _con_fuente(ALIAS[clave])

    # «el bitcoin», «las acciones de Apple», «Nvidia Corp»: en un grupo de trading nadie
    # escribe el nombre pelado. Se busca el alias como PALABRA ENTERA, no como trozo, para
    # que «meta» no salte dentro de «metales» ni «sol» dentro de «solamente».
    # Ojo con el nombre de estas variables: si la del bucle se llamara `simbolo`, al no
    # encontrar ningún alias se quedaría pisando el parámetro con el ÚLTIMO de la tabla, y
    # «Boeing» acabaría resuelto como QQQ. Pasó.
    for alias, destino in ALIAS.items():
        if re.search(rf"(?<![\w]){re.escape(alias)}(?![\w])", clave):
            return _con_fuente(destino)

    simbolo = _sin_acentos(simbolo or "").strip().upper()
    if not simbolo:
        return "", ""

    # El modelo suele dar «BTC» a secas; en Binance eso no existe como par.
    if simbolo.lower() in ALIAS:
        return _con_fuente(ALIAS[simbolo.lower()])
    if simbolo.endswith(_SUFIJOS_CRIPTO):
        return simbolo, "binance"
    if tipo == "cripto":
        return f"{simbolo}USDT", "binance"
    if _PARECE_TICKER.match(simbolo):
        return simbolo, "alpaca"
    return "", ""


#: Artículos y muletillas que vienen pegadas al nombre y no dicen nada.
_RUIDO = re.compile(r"\b(el|la|los|las|un|una|de|del|acciones?|token|moneda|criptomoneda)\b")


def _limpiar(nombre: str) -> str:
    t = _sin_acentos(nombre or "").strip().lower()
    t = _RUIDO.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


def _con_fuente(simbolo: str) -> tuple[str, str]:
    return simbolo, "binance" if simbolo.endswith(_SUFIJOS_CRIPTO) else "alpaca"


def explorar(material: str, *, timeframe: str, horizonte: str, perfil: dec.Perfil,
             imagenes: list[bytes] | None = None, maximo: int = 4,
             extraer=None, analizar=None) -> Exploracion:
    """Lee el material, saca los activos y corre el análisis de siempre sobre cada uno.

    `maximo` existe porque cada activo cuesta velas y una llamada a Jev. Cuatro es el tope por
    defecto: con seis la pantalla tarda tanto que parece colgada.

    Las decisiones de aquí NO se guardan en la bitácora. Explorar es mirar; la bitácora mide
    decisiones tomadas, y llenarla de cuatro filas por cada tanda de noticias falsearía el win
    rate con análisis que Axel ni llegó a ver.
    """
    extraer = extraer or llm.extraer_activos
    analizar = analizar or orq.analizar

    try:
        leido = extraer(material, imagenes=imagenes).datos
    except Exception as e:
        return Exploracion(error=config.redact(str(e)))

    ex = Exploracion(resumen=leido.get("resumen", ""), riesgos=leido.get("riesgos", []),
                     avisos=[a for a in [leido.get("aviso", "")] if a])

    for bruto in leido.get("activos", []):
        simbolo, fuente = resolver(bruto["nombre"], bruto["simbolo"], bruto["tipo"])
        c = Candidato(nombre=bruto["nombre"], simbolo=simbolo, fuente=fuente,
                      por_que=bruto.get("por_que", ""), tono=bruto.get("tono", 0))
        if not simbolo:
            c.descartado = "No sé con qué símbolo cotiza, así que no pido sus velas a ciegas."
        ex.candidatos.append(c)

    pendientes = [c for c in ex.candidatos if c.simbolo][:maximo]
    for c in ex.candidatos:
        if c.simbolo and c not in pendientes:
            c.descartado = f"Se analizan {maximo} como mucho; este se quedó fuera."

    for c in pendientes:
        try:
            r = analizar(orq.Peticion(
                simbolo=c.simbolo, timeframe=timeframe, horizonte=horizonte, perfil=perfil,
                nombre_fuente=c.fuente, noticias=c.por_que,
                usar_llm=False,          # el material ya se leyó una vez, arriba
                guardar_en_bitacora=False,
            ))
        except Exception as e:
            c.descartado = config.redact(str(e))
            continue
        if r.error:
            c.descartado = config.redact(r.error)
            continue
        c.resultado = r

    return ex
