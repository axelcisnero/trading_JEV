"""La limpieza de la traza (RF10).

Lo que entra aquí se dibuja en pantalla, y lo que se dibuja en pantalla puede acabar en una
captura que Axel enseña en la presentación. Esta es la única defensa entre el state y esa
captura, así que conviene que esté probada y no solo escrita.
"""
import pytest

from agents.traza import LARGO_MAXIMO, Paso, Traza, _limpiar


# ---------------- Lo que no puede salir ----------------

@pytest.mark.parametrize("clave", [
    "imagen", "image", "assets", "data_base64", "api_key", "token", "authorization",
    "secret", "clave", "contraseña", "secreto", "captura", "credencial", "password",
])
def test_las_claves_sospechosas_no_copian_su_valor(clave):
    limpio = _limpiar({clave: "esto-no-puede-salir"})
    assert limpio[clave] == "(no se guarda)"
    assert "esto-no-puede-salir" not in str(limpio)


def test_da_igual_como_este_escrita_la_clave():
    for variante in ("API_KEY", "Api_Key", "jev_api_key", "mi_token_raro"):
        assert _limpiar({variante: "x"})[variante] == "(no se guarda)"


def test_los_bytes_no_se_guardan():
    limpio = _limpiar({"captura_del_grafico": b"\x89PNG" + b"x" * 9000})
    assert "PNG" not in str(limpio)


def test_los_bytes_sueltos_dicen_cuanto_ocupaban():
    assert _limpiar(b"abc") == "(3 bytes, no se guardan)"


def test_un_secreto_dentro_de_un_texto_se_tapa(monkeypatch):
    """`config.redact()` tapa los valores, no solo los nombres."""
    import config

    monkeypatch.setattr(config, "get_secret",
                        lambda n, required=True: "sk-secreto-123" if n == "JEV_API_KEY" else None)
    texto = _limpiar("falló la llamada con la clave sk-secreto-123 al final")
    assert "sk-secreto-123" not in texto


def test_tambien_se_limpia_lo_que_viene_anidado():
    sucio = {"state": {"peticion": {"api_key": "x", "activo": "BTCUSDT"}}}
    limpio = _limpiar(sucio)
    assert limpio["state"]["peticion"]["api_key"] == "(no se guarda)"
    assert limpio["state"]["peticion"]["activo"] == "BTCUSDT"


def test_dentro_de_una_lista_tambien():
    assert _limpiar([{"token": "x"}])[0]["token"] == "(no se guarda)"


# ---------------- Que siga siendo legible ----------------

def test_un_texto_larguisimo_se_corta():
    limpio = _limpiar("a" * 5000)
    assert len(limpio) < LARGO_MAXIMO + 50
    assert limpio.endswith("(cortado)")


def test_una_lista_enorme_se_recorta():
    assert len(_limpiar(list(range(500)))) == 20


def test_lo_muy_anidado_no_cuelga():
    hondo = {"a": {"b": {"c": {"d": {"e": {"f": "fondo"}}}}}}
    assert "..." in str(_limpiar(hondo))


def test_los_numeros_y_los_booleanos_pasan_tal_cual():
    assert _limpiar({"rsi": 54.2, "abierto": True, "nada": None}) == {
        "rsi": 54.2, "abierto": True, "nada": None}


def test_un_objeto_raro_no_revienta():
    class Cosa:
        def __str__(self):
            return "soy una cosa"

    assert _limpiar(Cosa()) == "soy una cosa"


# ---------------- La traza en sí ----------------

def test_medir_cronometra_y_anota():
    t = Traza()
    with t.medir("Uno", "rol", "código", {"a": 1}) as paso:
        paso.devolvio = {"b": 2}
    assert len(t) == 1
    assert t.agente("Uno").devolvio == {"b": 2}
    assert t.agente("Uno").estado == "ok"


def test_un_error_se_anota_y_se_deja_subir():
    """Quien llamó decide si el análisis sigue; la traza solo deja constancia."""
    t = Traza()
    with pytest.raises(RuntimeError):
        with t.medir("Uno", "rol", "código"):
            raise RuntimeError("se cayó")
    assert t.agente("Uno").estado == "error"
    assert "se cayó" in t.agente("Uno").nota


def test_el_paso_queda_aunque_reviente_a_la_mitad():
    t = Traza()
    try:
        with t.medir("Uno", "rol", "código"):
            raise ValueError("x")
    except ValueError:
        pass
    assert len(t) == 1, "un paso que falla tiene que verse, no desaparecer"


def test_un_error_con_una_url_firmada_no_filtra_la_clave(monkeypatch):
    import config

    monkeypatch.setattr(config, "get_secret",
                        lambda n, required=True: "abc123" if n == "ALPACA_API_KEY" else None)
    t = Traza()
    try:
        with t.medir("Uno", "rol", "código"):
            raise RuntimeError("falló GET https://x/v2/bars?key=abc123&symbol=AAPL")
    except RuntimeError:
        pass
    assert "abc123" not in t.agente("Uno").como_dict()["nota"]


def test_hubo_veto_solo_con_un_veto():
    t = Traza()
    t.anotar(Paso("Uno", "rol", "código"))
    assert not t.hubo_veto
    t.anotar(Paso("Dos", "rol", "código", estado="veto"))
    assert t.hubo_veto


def test_agente_devuelve_none_si_no_esta():
    assert Traza().agente("Nadie") is None


def test_como_lista_es_dato_plano():
    import json

    t = Traza()
    with t.medir("Uno", "rol", "código", {"a": 1}) as paso:
        paso.devolvio = {"b": 2.5}
    json.dumps(t.como_lista())   # revienta si queda algún objeto suelto
