"""Leer las noticias que llegan en Word.

Los casos de aquí salen de la carpeta real de Axel: tres días de noticias de un grupo de
WhatsApp, 96 capturas y 3 Word, uno de ellos el archivo temporal que deja Word abierto.
"""
import io
import zipfile

import pytest

import documentos as doc


def _docx(parrafos: list[str]) -> bytes:
    """Un .docx de verdad: un zip con el XML que Word pone dentro."""
    cuerpo = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in parrafos)
    xml = (f'<?xml version="1.0"?><w:document xmlns:w="x"><w:body>{cuerpo}'
           f'</w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


def test_saca_el_texto_de_un_word():
    datos = _docx(["Nvidia sube un 6%.", "El bitcoin cae por debajo de 47.000."])
    texto = doc.texto_de("Lunes 14 de diciembre.docx", datos)
    assert "Nvidia sube un 6%." in texto
    assert "El bitcoin cae" in texto


def test_cada_parrafo_queda_en_su_linea():
    """Sin esto las noticias se pegan unas a otras y el modelo lee una sola frase gigante,
    así que deja de distinguir dónde acaba una noticia y empieza la siguiente."""
    texto = doc.texto_de("x.docx", _docx(["Primera noticia.", "Segunda noticia."]))
    assert "Primera noticia.\nSegunda noticia." in texto


def test_el_temporal_de_word_se_rechaza_con_su_motivo():
    """Está en la carpeta real: `~$nes 14 de diciembre.docx`. Tiene metadatos, no texto, y
    colarlo le daría basura al modelo sin que nadie se enterara."""
    with pytest.raises(doc.NoSePuedeLeer) as e:
        doc.texto_de("~$nes 14 de diciembre.docx", b"basura")
    assert "temporal" in str(e.value)


@pytest.mark.parametrize("nombre", ["~$x.docx", "carpeta/~$x.docx", "C:\\\\ruta\\\\~$x.docx"])
def test_el_temporal_se_reconoce_venga_con_la_ruta_que_venga(nombre):
    assert not doc.es_legible(nombre)


def test_un_word_vacio_lo_dice_en_vez_de_pasar_por_bueno():
    """Devolver cadena vacía sería peor: el análisis seguiría como si el archivo no tuviera
    nada, y Axel creería que sus noticias se tuvieron en cuenta."""
    with pytest.raises(doc.NoSePuedeLeer) as e:
        doc.texto_de("vacio.docx", _docx([]))
    assert "no tiene texto" in str(e.value)


def test_un_doc_viejo_dice_qué_hacer():
    with pytest.raises(doc.NoSePuedeLeer) as e:
        doc.texto_de("noticias.docx", b"esto no es un zip")
    assert ".docx" in str(e.value)


def test_un_zip_que_no_es_word_se_detecta():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("otra/cosa.txt", "hola")
    with pytest.raises(doc.NoSePuedeLeer):
        doc.texto_de("falso.docx", buf.getvalue())


def test_un_tipo_que_no_sabe_leer_lo_dice():
    with pytest.raises(doc.NoSePuedeLeer) as e:
        doc.texto_de("noticias.pdf", b"%PDF-1.4")
    assert "Word" in str(e.value)


def test_lee_texto_plano():
    assert "Nvidia" in doc.texto_de("noticias.txt", "Nvidia sube.".encode("utf-8"))


def test_un_texto_en_otra_codificacion_no_revienta():
    assert doc.texto_de("x.txt", b"Nvidia sub\xf3 un 6%")


def test_un_archivo_enorme_se_corta():
    datos = _docx(["linea " * 50] * 2000)
    assert len(doc.texto_de("x.docx", datos)) <= doc.MAXIMO_POR_ARCHIVO


def test_un_zip_que_se_hincha_al_abrirlo_no_se_abre():
    """Un .docx es un zip, y un zip puede estar hecho para ocupar gigas al descomprimirlo."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", "A" * (doc.MAXIMO_DESCOMPRIMIDO + 1))
    with pytest.raises(doc.NoSePuedeLeer) as e:
        doc.texto_de("bomba.docx", buf.getvalue())
    assert "desmedido" in str(e.value)


# ---------------- Varios archivos a la vez ----------------

def test_juntar_pone_todo_y_separa_por_archivo():
    texto, problemas = doc.juntar([
        ("Viernes.docx", _docx(["Noticia del viernes."])),
        ("Lunes.docx", _docx(["Noticia del lunes."])),
    ])
    assert "Viernes.docx" in texto and "Lunes.docx" in texto
    assert "Noticia del viernes." in texto and "Noticia del lunes." in texto
    assert not problemas


def test_si_uno_falla_los_demas_entran_y_el_fallo_se_dice():
    """Lo que de verdad pasa al arrastrar la carpeta entera: va el bueno y va el temporal."""
    texto, problemas = doc.juntar([
        ("Lunes 14 de diciembre.docx", _docx(["Noticia buena."])),
        ("~$nes 14 de diciembre.docx", b"basura"),
    ])
    assert "Noticia buena." in texto
    assert len(problemas) == 1 and "temporal" in problemas[0]
