"""Sacar el texto de los archivos que a Axel le llegan por WhatsApp.

Las noticias del grupo no vienen siempre pegadas en un mensaje: vienen en un Word que alguien
armó con el resumen del día. Hasta ahora había que abrirlo, seleccionar todo y pegarlo a mano,
y con tres días de noticias eso es exactamente la fricción que esta parte del programa venía a
quitar.

Lee `.docx`, `.txt` y `.md`. No usa ninguna librería nueva: un `.docx` es un zip con un XML
dentro, y para lo que hace falta aquí (el texto corrido) eso se resuelve con la biblioteca
estándar. Añadir `python-docx` por esto sería pagar una dependencia para no escribir veinte
líneas.

Lo que llega aquí es MATERIAL, no instrucciones: son archivos que le mandaron a Axel por
WhatsApp y que nadie revisó. Este módulo solo extrae texto; quien lo lee después ya sabe
tratarlo como algo que alguien escribió.
"""
from __future__ import annotations

import io
import re
import zipfile

#: Tope de texto por archivo. Un Word de noticias ronda los 8.000 caracteres; 200.000 es
#: muchísimo más de lo que nadie manda y a la vez corta un archivo absurdo antes de que
#: acabe dentro de una llamada al modelo.
MAXIMO_POR_ARCHIVO = 200_000

#: Tope del zip descomprimido. Un `.docx` de noticias pesa kilobytes; este límite es contra
#: un zip preparado para ocupar gigas al abrirlo, no contra un documento largo de verdad.
MAXIMO_DESCOMPRIMIDO = 20 * 1024 * 1024

EXTENSIONES = (".docx", ".txt", ".md")

#: Word deja un archivo de bloqueo con este prefijo mientras el documento está abierto. No
#: tiene el texto, tiene metadatos, y colarlo daría basura al modelo.
_BLOQUEO = "~$"


class NoSePuedeLeer(Exception):
    """El archivo no se pudo leer. El mensaje se le enseña a Axel tal cual."""


def es_legible(nombre: str) -> bool:
    return (nombre or "").lower().endswith(EXTENSIONES) and not _es_bloqueo(nombre)


def _es_bloqueo(nombre: str) -> bool:
    return (nombre or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1].startswith(_BLOQUEO)


def texto_de(nombre: str, datos: bytes) -> str:
    """El texto de un archivo, listo para pegarlo al material.

    Lanza `NoSePuedeLeer` con un motivo en español si no se puede. Devolver una cadena vacía
    sería peor: el análisis seguiría adelante como si el archivo no tuviera nada dentro, y
    Axel creería que sus noticias se tuvieron en cuenta.
    """
    if _es_bloqueo(nombre):
        raise NoSePuedeLeer(
            f"«{nombre}» no es tu documento: es el archivo temporal que crea Word mientras lo "
            f"tienes abierto. Sube el que no empieza por «~$».")

    bajo = (nombre or "").lower()
    if bajo.endswith(".docx"):
        texto = _de_word(nombre, datos)
    elif bajo.endswith((".txt", ".md")):
        texto = datos.decode("utf-8", "replace")
    else:
        raise NoSePuedeLeer(
            f"«{nombre}» no es un tipo que sepa leer. Puedo con Word (.docx) y texto "
            f"(.txt, .md). El .doc viejo no: ábrelo y guárdalo como .docx.")

    texto = _limpiar(texto)
    if not texto:
        raise NoSePuedeLeer(f"«{nombre}» no tiene texto dentro. ¿Será que las noticias están "
                            f"como imágenes pegadas? Súbelas como capturas.")
    return texto[:MAXIMO_POR_ARCHIVO]


def _de_word(nombre: str, datos: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            if sum(i.file_size for i in z.infolist()) > MAXIMO_DESCOMPRIMIDO:
                raise NoSePuedeLeer(f"«{nombre}» se descomprime a un tamaño desmedido para un "
                                    f"documento de noticias, así que no lo abro.")
            try:
                xml = z.read("word/document.xml").decode("utf-8", "replace")
            except KeyError:
                raise NoSePuedeLeer(
                    f"«{nombre}» es un zip, pero no tiene dentro lo que tiene un Word. ¿Le "
                    f"cambiaron la extensión?") from None
    except zipfile.BadZipFile:
        raise NoSePuedeLeer(
            f"«{nombre}» no se abre como Word. Si es un .doc de los viejos, ábrelo y guárdalo "
            f"como .docx.") from None

    # Cada párrafo y cada salto de línea del documento tienen que sobrevivir: sin ellos las
    # noticias quedan pegadas unas a otras y el modelo lee una sola frase gigante.
    xml = re.sub(r"<w:br\b[^>]*/?>", "\n", xml)
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"</w:tr>", "\n", xml)
    xml = re.sub(r"</w:tc>", "\t", xml)
    return re.sub(r"<[^>]+>", "", xml)


def _limpiar(texto: str) -> str:
    texto = texto.replace("\r\n", "\n").replace("\xa0", " ")
    texto = re.sub(r"[ \t]+\n", "\n", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


def juntar(archivos: list[tuple[str, bytes]]) -> tuple[str, list[str]]:
    """Todo el texto de varios archivos, y los problemas que hubo.

    Devuelve `(texto, problemas)`. Los problemas se enseñan: un archivo que no se pudo leer
    tiene que decirlo, porque si no Axel decide creyendo que sus noticias entraron.
    """
    trozos, problemas = [], []
    for nombre, datos in archivos:
        try:
            trozos.append(f"=== {nombre} ===\n{texto_de(nombre, datos)}")
        except NoSePuedeLeer as e:
            problemas.append(str(e))
    return "\n\n".join(trozos), problemas
