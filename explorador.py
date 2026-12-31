"""El modo «pego noticias y dime qué mirar».

El flujo de siempre va al revés: primero eliges el activo, luego pegas la noticia. Eso obliga a
adivinar de qué va la noticia ANTES de leerla, y hace que una noticia de Nvidia pegada con
Bitcoin seleccionado se descarte entera por no hablar de Bitcoin.

Aquí el orden se invierte: pegas lo que te llegó, el modelo dice QUÉ ACTIVOS se nombran, y el
análisis de siempre (velas, indicadores, reglas y Jev) se corre sobre cada uno. La comparación
final la deciden las reglas con precios reales, no el modelo: él no ve ni un precio.

El reparto no cambia, solo el orden en que se usa:

    modelo  -> lee el material y nombra activos
    código  -> resuelve el símbolo, pide velas, corre las reglas
    Jev     -> contesta sobre cada activo
    código  -> ordena por el puntaje de las reglas
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

import catalogo
import config
import criba
import decision as dec
import llm
import markets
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
    # Lleva punto, así que `_PARECE_TICKER` nunca lo dejaría pasar. Salió en las noticias
    # reales del martes y se quedó sin analizar por eso.
    "berkshire hathaway": "BRK.B", "berkshire": "BRK.B",
    "facebook": "META", "netflix": "NFLX", "s&p 500": "SPY", "sp500": "SPY",
    "s&p500": "SPY", "nasdaq": "QQQ", "nasdaq 100": "QQQ",
}

#: Cripto conocidas: si el símbolo acaba así, se pide a Binance y no a Alpaca.
_SUFIJOS_CRIPTO = ("USDT", "USDC", "BUSD")

#: Un símbolo de bolsa plausible. Sirve para no salir a pedir velas de «EL BANCO CENTRAL».
_PARECE_TICKER = re.compile(r"^[A-Z]{1,5}$")

#: Palabras que delatan un fondo, un ETF o un producto apalancado o inverso. Dentro de uno
#: de estos nombres, «bitcoin» o «s&p 500» dicen qué SIGUE el fondo, no qué es, así que el
#: alias por trozos no puede opinar: o lo dice el catálogo del bróker, o se descarta.
_PARECE_FONDO = re.compile(
    r"\b(etf|etn|fund|trust|index|ishares|spdr|vanguard|invesco|direxion|proshares|"
    r"roundhill|bear|bull|short|inverse|leveraged|[0-9]x)\b")

#: Cuántas capturas van en CADA llamada al asistente. El tope de la API son 25, pero el tope
#: de la API no es el tope del problema: con 36 capturas se hacen cinco llamadas cortas que
#: corren a la vez, en vez de una enorme que tarda un minuto y deja once fuera. Quien usa la
#: app suelta todo lo que tiene y no se entera de que esto existe.
POR_LLAMADA = 8

#: Y el peso, que es el otro tope de la API (12 MB por petición). Se deja margen porque el
#: base64 infla un tercio, y porque una captura de escritorio pesa diez veces una de móvil.
PESO_POR_LLAMADA = 8 * 1024 * 1024

#: Cuántas llamadas a la vez, al leer y al analizar. Más no acelera (OpenRouter, Binance y Jev
#: acaban marcando el ritmo) y multiplica lo que se rompe cuando una falla.
A_LA_VEZ = 4

#: El tope duro de activos analizados. No es una preferencia que el usuario elige: es el freno
#: que impide que un material raro dispare cien llamadas a Jev sin que nadie lo haya pedido.
TOPE = 24

#: Los únicos veredictos que valen como «esto se puede operar». Es una lista BLANCA a
#: propósito. Con una lista negra («todo lo que no diga NO OPERAR») la primera prueba de
#: verdad señaló «SEÑAL BAJISTA: NO COMPRAR» como lo mejor de la tanda, porque esa frase no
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
    #: True si salió de barrer el mercado en vez de leer noticias. La pantalla lo necesita
    #: porque la columna «Qué dice la noticia» no tiene sentido cuando no hubo ninguna.
    de_mercado: bool = False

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

    # EL CATÁLOGO DEL BRÓKER MANDA, y va ANTES que el alias suelto de abajo.
    #
    # La tabla de alias acertaba el 6 % medido contra las 100 acciones más negociadas de
    # verdad (29-12-2026): 92 de cada 100 se descartaban por no saber su símbolo. El bróker
    # tiene esa lista, con 13 500 nombres, así que se le pregunta en vez de adivinar.
    #
    # El orden importa, y no por rendimiento: el alias de abajo busca por trozos, y sobre
    # el nombre de un fondo eso resuelve AL REVÉS. Dos casos reales medidos:
    #   «iShares Bitcoin Trust ETF» (IBIT) -> BTCUSDT, que es otro instrumento.
    #   «Direxion Daily S&P 500 Bear 1X ETF» (SPDN) -> SPY, que es lo CONTRARIO.
    # El segundo es el peligroso de verdad: el sistema diría «compra» mirando el índice y
    # Axel compraría el fondo que gana cuando el índice baja.
    del_catalogo = catalogo.simbolo_de(nombre)
    if del_catalogo:
        return _con_fuente(del_catalogo)

    # «el bitcoin», «las acciones de Apple», «Nvidia Corp»: en un grupo de trading nadie
    # escribe el nombre pelado. Se busca el alias como PALABRA ENTERA, no como trozo, para
    # que «meta» no salte dentro de «metales» ni «sol» dentro de «solamente».
    # Ojo con el nombre de estas variables: si la del bucle se llamara `simbolo`, al no
    # encontrar ningún alias se quedaría pisando el parámetro con el ÚLTIMO de la tabla, y
    # «Boeing» acabaría resuelto como QQQ. Pasó.
    #
    # Y no se aplica a nombres de fondos, por lo dicho arriba: dentro del nombre de un ETF,
    # «bitcoin» o «s&p 500» dicen QUÉ SIGUE el fondo, no qué es. Si uno de esos no está en
    # el catálogo, se descarta y se dice; adivinarlo es como se analiza lo contrario.
    if not _PARECE_FONDO.search(clave):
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


def trocear(imagenes, por_llamada: int = POR_LLAMADA,
            peso: int = PESO_POR_LLAMADA) -> list[list[bytes]]:
    """Las capturas repartidas en grupos que caben en una llamada.

    **No se tira ninguna.** Antes, pasarse de 25 significaba que las primeras se quedaban
    fuera con un aviso, y la respuesta honesta a «tengo 37» era «cárgalas en dos tandas». Eso
    sirve para uso propio y no sirve para enseñarle el programa a nadie: quien lo use suelta
    lo que tiene y espera que el programa se arregle. El tope de 25 es de la API, y partir
    por dentro es exactamente lo que había que hacer con él.
    """
    grupos: list[list[bytes]] = []
    actual: list[bytes] = []
    suma = 0
    for img in imagenes or []:
        if actual and (len(actual) >= por_llamada or suma + len(img) > peso):
            grupos.append(actual)
            actual, suma = [], 0
        actual.append(img)
        suma += len(img)
    if actual:
        grupos.append(actual)
    return grupos


def _en_paralelo(tareas, trabajo, al_avanzar=None, etapa: str = ""):
    """Corre `trabajo` sobre cada tarea a la vez, y avisa según van cayendo.

    Devuelve los resultados EN EL ORDEN DE ENTRADA, no en el de llegada: el orden de llegada
    depende de qué servidor contestó antes, y eso haría que la misma tanda saliera distinta
    cada vez. Un resultado es `(valor, None)` o `(None, error)`; una tarea que revienta no se
    lleva por delante a las demás.

    Nada de aquí dentro toca Streamlit. El aviso de progreso se dispara en el hilo principal,
    donde sí se puede pintar.
    """
    tareas = list(tareas)
    if not tareas:
        return []
    salida: list = [None] * len(tareas)
    hechos = 0
    if al_avanzar:
        al_avanzar(etapa, 0, len(tareas))
    with ThreadPoolExecutor(max_workers=min(A_LA_VEZ, len(tareas))) as pool:
        futuros = {pool.submit(trabajo, t): n for n, t in enumerate(tareas)}
        for f in as_completed(futuros):
            n = futuros[f]
            try:
                salida[n] = (f.result(), None)
            except Exception as e:                      # noqa: BLE001 - se reporta, no se traga
                salida[n] = (None, config.redact(str(e)))
            hechos += 1
            if al_avanzar:
                al_avanzar(etapa, hechos, len(tareas))
    return salida


def _leer_material(material: str, imagenes, extraer, al_avanzar):
    """Lee TODO el material, en tantas llamadas como haga falta, y junta lo que sale.

    Devuelve `(activos, resumenes, riesgos, avisos, hubo_alguna_buena)`.
    """
    grupos = trocear(imagenes) or [[]]
    # El texto va SOLO con el primer grupo. Repetirlo en cada llamada costaría cinco veces lo
    # mismo y haría que el mismo activo saliera nombrado cinco veces desde el mismo párrafo.
    tareas = [(material if n == 0 else "", g) for n, g in enumerate(grupos)]

    def una(tarea):
        texto, imgs = tarea
        return extraer(texto, imagenes=imgs or None).datos

    resultados = _en_paralelo(tareas, una, al_avanzar, "leer")

    activos, resumenes, riesgos, avisos = [], [], [], []
    buenas = 0
    for n, (datos, error) in enumerate(resultados):
        if error:
            avisos.append(
                f"La tanda {n + 1} de {len(tareas)} ({len(tareas[n][1])} capturas) no se pudo "
                f"leer: {error}. Lo demás sí se analizó.")
            continue
        buenas += 1
        activos.extend(datos.get("activos", []))
        if datos.get("resumen"):
            resumenes.append(datos["resumen"])
        riesgos.extend(datos.get("riesgos", []))
        if datos.get("aviso"):
            avisos.append(datos["aviso"])

    # Leer bien y no encontrar nada se tiene que poder distinguir de no haber leído. Antes
    # las dos cosas se veían igual: una pantalla vacía. Con capturas de por medio el riesgo
    # es peor, porque una captura ilegible devuelve lista vacía sin quejarse, y eso se lee
    # como «hoy no hay nada que operar», que es la mentira cara.
    cuantas = sum(len(g) for g in grupos)
    if buenas and not activos and cuantas:
        avisos.append(
            f"Leí {cuantas} captura(s) y no saqué ningún activo de ellas. Puede que no "
            f"nombren ninguno, o que la letra sea demasiado pequeña para leerla.")
    return activos, resumenes, riesgos, avisos, buenas


def _sin_repetir(cosas: list[str]) -> list[str]:
    """Las mismas frases en el mismo orden, sin las repetidas. Cinco tandas repiten riesgos."""
    vistas, salida = set(), []
    for c in cosas:
        clave = " ".join(str(c).lower().split())
        if clave and clave not in vistas:
            vistas.add(clave)
            salida.append(c)
    return salida


def explorar(material: str, *, timeframe: str, horizonte: str, perfil: dec.Perfil,
             imagenes: list[bytes] | None = None, maximo: int = TOPE,
             extraer=None, analizar=None, unir=None, al_avanzar=None) -> Exploracion:
    """Lee TODO el material de una vez y corre el análisis de siempre sobre cada activo.

    Se sueltan 37 archivos y salen 37 analizados, no los 25 que caben en una llamada. Por
    dentro son varias llamadas en paralelo; por fuera es un botón. `maximo` ya no es una
    opción de la pantalla sino un freno: `TOPE` llamadas a Jev es mucho, cien sería absurdo.

    Las decisiones de aquí NO se guardan en la bitácora. Explorar es mirar; la bitácora mide
    decisiones tomadas, y llenarla de veinte filas por cada tanda de noticias falsearía el win
    rate con análisis que nadie llegó a ver.
    """
    extraer = extraer or llm.extraer_activos
    analizar = analizar or orq.analizar
    unir = unir or llm.unir_resumenes

    brutos, resumenes, riesgos, avisos, buenas = _leer_material(
        material, imagenes, extraer, al_avanzar)

    if not buenas:
        return Exploracion(error=avisos[0] if avisos else "No pude leer el material.")

    ex = Exploracion(riesgos=_sin_repetir(riesgos)[:12], avisos=avisos)
    ex.resumen = _juntar_resumenes(resumenes, unir, ex)

    # Deduplicar DESPUÉS de resolver: cada llamada ya quita sus repetidos, pero una tanda
    # puede decir «Nvidia» y otra «NVDA», y eso son dos velas, dos llamadas a Jev y el mismo
    # activo contado dos veces en la comparación.
    vistos: set[str] = set()
    for bruto in brutos:
        simbolo, fuente = resolver(bruto["nombre"], bruto["simbolo"], bruto["tipo"])
        clave = simbolo or _limpiar(bruto["nombre"])
        if clave in vistos:
            continue
        vistos.add(clave)
        c = Candidato(nombre=bruto["nombre"], simbolo=simbolo, fuente=fuente,
                      por_que=bruto.get("por_que", ""), tono=bruto.get("tono", 0))
        if not simbolo:
            c.descartado = "No sé con qué símbolo cotiza, así que no pido sus velas a ciegas."
        ex.candidatos.append(c)

    pendientes = [c for c in ex.candidatos if c.simbolo][:maximo]
    for c in ex.candidatos:
        if c.simbolo and c not in pendientes:
            c.descartado = f"Se analizan {maximo} como mucho; este se quedó fuera."

    def analizar_uno(c: Candidato):
        return analizar(orq.Peticion(
            simbolo=c.simbolo, timeframe=timeframe, horizonte=horizonte, perfil=perfil,
            nombre_fuente=c.fuente, noticias=c.por_que,
            usar_llm=False,          # el material ya se leyó una vez, arriba
            guardar_en_bitacora=False,
        ))

    for c, (r, error) in zip(pendientes,
                             _en_paralelo(pendientes, analizar_uno, al_avanzar, "analizar")):
        if error:
            c.descartado = error
        elif r.error:
            c.descartado = config.redact(r.error)
        else:
            c.resultado = r

    return ex


def _juntar_resumenes(resumenes: list[str], unir, ex: Exploracion) -> str:
    """Un solo párrafo con lo que cuentan todas las tandas.

    Pegar cinco resúmenes uno detrás de otro se lee como lo que es (cinco trozos) y lo
    primero que ve quien abre la pantalla es el resumen. Por eso se juntan con una llamada de
    texto, que es barata. **Si falla, se pegan y ya**: el resumen es contexto para leer, no
    entra en ninguna decisión, así que no vale la pena tumbar el análisis entero por él.
    """
    resumenes = [r for r in resumenes if r]
    if len(resumenes) <= 1:
        return resumenes[0] if resumenes else ""
    try:
        return unir(resumenes)
    except Exception as e:                              # noqa: BLE001
        ex.avisos.append(
            f"No pude juntar los resúmenes de las {len(resumenes)} tandas en uno "
            f"({config.redact(str(e))}), así que van seguidos.")
        return " ".join(resumenes)


#: Cuántos activos se miran y cuántos llegan a Jev cuando se barre el mercado entero.
#: El primero es barato (solo velas); el segundo es el que cuesta dinero.
UNIVERSO = 200
FINALISTAS = 20


def barrer_mercado(fuente_clave: str, *, timeframe: str, horizonte: str, perfil: dec.Perfil,
                   universo: int = UNIVERSO, finalistas: int = FINALISTAS,
                   al_avanzar=None, analizar=None, listar=None) -> Exploracion:
    """Mira el mercado entero sin que haga falta pegar ninguna noticia.

    La otra entrada, `explorar`, analiza lo que las noticias nombren. Esta no espera a que
    alguien nombre nada: coge los activos más negociados de la fuente, los criba con código
    barato y le pregunta a Jev solo por los finalistas.

    Existe porque el 16-12-2026 el sistema miró 16 activos y dijo NO OPERAR en los dieciséis.
    Acertó, pero una lista de rechazos no es una asesoría: el problema era el embudo. Un filtro
    estricto sobre catorce candidatos da cero casi siempre; el mismo filtro sobre doscientos da
    unos cuantos, **sin tocar un solo umbral**.

    Devuelve lo mismo que `explorar`, para que la pantalla no tenga que saber de dónde vino.
    """
    analizar = analizar or orq.analizar
    try:
        fuente = markets.FUENTES[fuente_clave]()
    except KeyError:
        return Exploracion(error=f"No conozco la fuente «{fuente_clave}».")

    try:
        simbolos = list(listar(fuente, universo) if listar else fuente.listar_activos(universo))
    except Exception as e:                      # noqa: BLE001 - se reporta, no se traga
        return Exploracion(error=config.redact(str(e)))
    if not simbolos:
        return Exploracion(error=(
            f"{getattr(fuente, 'nombre', fuente_clave)} no me dio ninguna lista de activos. "
            "No es que no haya nada que mirar: es que no pude preguntarlo."))

    def avance_criba(hechos: int, total: int) -> None:
        if al_avanzar:
            al_avanzar("cribar", hechos, total)

    buenos, fuera = criba.barrer(fuente, simbolos, timeframe=timeframe,
                                 finalistas=finalistas, al_avanzar=avance_criba)

    ex = Exploracion(de_mercado=True)
    rotos = [c for c in fuera if not c.mirado]
    ex.avisos.append(
        f"Miré {len(simbolos)} activos de {getattr(fuente, 'nombre', fuente_clave)} con "
        f"indicadores, que no cuesta ninguna consulta, y le pregunté a Jev por los "
        f"{len(buenos)} que mejor pintaban.")
    if rotos:
        ex.avisos.append(
            f"{len(rotos)} no se pudieron mirar por un fallo al pedir sus velas. No es que "
            "pinten mal: es que no se supo.")

    for c in buenos:
        ex.candidatos.append(Candidato(nombre=c.simbolo, simbolo=c.simbolo, fuente=fuente_clave,
                                       por_que=c.por_que))

    def analizar_uno(c: Candidato):
        return analizar(orq.Peticion(
            simbolo=c.simbolo, timeframe=timeframe, horizonte=horizonte, perfil=perfil,
            nombre_fuente=c.fuente, noticias="",
            usar_llm=False,          # no hay noticias que leer: esto sale de los precios
            guardar_en_bitacora=False,
        ))

    for c, (r, error) in zip(ex.candidatos,
                             _en_paralelo(list(ex.candidatos), analizar_uno, 
                                          lambda e, h, t: al_avanzar and al_avanzar("analizar", h, t),
                                          "analizar")):
        if error:
            c.descartado = error
        elif r.error:
            c.descartado = config.redact(r.error)
        else:
            c.resultado = r
    return ex
