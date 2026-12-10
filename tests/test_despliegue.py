"""Las protecciones del despliegue, comprobadas en el archivo.

Por qué existe este archivo: en el PR #10 se "corrigieron" dos cosas del Dockerfile
(`REQUIRE_LOGIN=1` y `--client.showErrorDetails=none`) que en realidad nunca llegaron al archivo.
El reemplazo falló en silencio, el comentario de arriba sí se escribió, y el Dockerfile quedó
documentando una protección que no tenía. Nadie se dio cuenta porque ningún test miraba ahí.

Estos casos no prueban que Docker funcione: prueban que las decisiones de seguridad que se
tomaron siguen escritas donde tienen que estar.
"""
import pathlib

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
DOCKERFILE = (RAIZ / "Dockerfile").read_text(encoding="utf-8")
COMPOSE = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
REQUIREMENTS = (RAIZ / "requirements.txt").read_text(encoding="utf-8")
DOCKERIGNORE = (RAIZ / ".dockerignore").read_text(encoding="utf-8")


def sin_comentarios(texto: str) -> str:
    """Solo lo que se ejecuta. Un comentario que promete algo no lo cumple."""
    return "\n".join(l for l in texto.splitlines() if not l.strip().startswith("#"))


# ---------------- Dockerfile ----------------

def test_el_contenedor_exige_login():
    """Sin esto, un secrets.toml ausente o ilegible publica la app abierta."""
    assert "REQUIRE_LOGIN=1" in sin_comentarios(DOCKERFILE)


def test_no_se_muestran_tracebacks_al_visitante():
    assert "--client.showErrorDetails=none" in sin_comentarios(DOCKERFILE)


def test_la_app_no_corre_como_root():
    ejecutable = sin_comentarios(DOCKERFILE)
    assert "USER jev" in ejecutable
    assert ejecutable.index("USER jev") < ejecutable.index("CMD"), "USER tiene que ir antes del CMD"


def test_la_app_se_publica_bajo_trade():
    assert "--server.baseUrlPath=trade" in sin_comentarios(DOCKERFILE)


def test_el_healthcheck_apunta_a_la_misma_ruta():
    """Si el baseUrlPath y el healthcheck no coinciden, el contenedor sale unhealthy siempre."""
    assert "/trade/_stcore/health" in DOCKERFILE


@pytest.mark.parametrize("prohibido", ["JEV_API_KEY", "OPENROUTER_API_KEY", "BINANCE_API_KEY",
                                       "ALPACA_API_KEY", "cookie_secret", "client_secret"])
def test_ningun_secreto_en_la_imagen(prohibido):
    assert prohibido not in DOCKERFILE
    assert prohibido not in COMPOSE


# ---------------- docker-compose ----------------

def test_el_puerto_no_queda_expuesto_a_internet():
    """Solo nginx, desde la propia máquina, puede llegar al 8501."""
    ejecutable = sin_comentarios(COMPOSE)
    assert '"127.0.0.1:8501:8501"' in ejecutable
    assert '"8501:8501"' not in ejecutable


def test_el_login_se_monta_como_carpeta_y_de_solo_lectura():
    """Montar el archivo hacía que Docker creara un directorio si no existía."""
    ejecutable = sin_comentarios(COMPOSE)
    assert "/opt/trader/conf:/app/.streamlit:ro" in ejecutable
    assert "secrets.toml:" not in ejecutable, "no se monta el archivo suelto"


def test_la_bitacora_vive_en_un_volumen():
    ejecutable = sin_comentarios(COMPOSE)
    assert "/opt/trader/datos:/data" in ejecutable
    assert "JOURNAL_DB: /data/bitacora.db" in ejecutable


def test_nada_en_el_servidor_delata_las_herramientas():
    """Decisión de Axel (10-12-2026): las carpetas del VPS no nombran las herramientas.

    Lo que se ve en el servidor con un `ls` o un `docker ps` es neutro. Renombrar esto después
    de desplegar obligaría a mover datos en caliente, por eso se fijó antes del primer arranque.
    Los nombres dentro del código y de la pantalla son otra tarea, posterior a la presentación.
    """
    ejecutable = sin_comentarios(COMPOSE)
    for linea in ejecutable.splitlines():
        if "/opt/" in linea or "container_name" in linea or "image:" in linea:
            assert "jev" not in linea.lower(), linea.strip()


def test_el_contenedor_se_levanta_solo_tras_un_reinicio():
    assert "restart: unless-stopped" in sin_comentarios(COMPOSE)


# ---------------- requirements ----------------

def test_streamlit_esta_fijado():
    """Un build la víspera de la presentación no puede traer una versión que rompa la app."""
    linea = [l for l in REQUIREMENTS.splitlines() if l.strip().startswith("streamlit")]
    assert len(linea) == 1, REQUIREMENTS
    assert "==" in linea[0], "streamlit tiene que ir fijado, no con >="
    assert "[auth]" in linea[0], "sin el extra [auth] no hay Authlib y st.login() no funciona"


def test_ninguna_dependencia_queda_sin_techo():
    for linea in REQUIREMENTS.splitlines():
        linea = linea.split("#")[0].strip()
        if not linea:
            continue
        assert "==" in linea or "<" in linea, f"sin límite superior: {linea}"


# ---------------- .dockerignore ----------------

@pytest.mark.parametrize("patron", [".env", "**/secrets.toml", "*.db", "jev_cache/", "_plantillas/"])
def test_lo_sensible_no_entra_al_contexto_de_build(patron):
    assert patron in DOCKERIGNORE.splitlines()


def test_tzdata_esta_declarado_aunque_la_ci_no_lo_note():
    """`tzdata` se declara a propósito, y ningún otro test lo protege.

    El gráfico de acciones convierte la hora a Nueva York. En Windows pandas instala `tzdata`;
    en Linux no, y entonces la conversión depende de que la imagen base traiga la base de zonas
    del sistema. Hoy la trae (comprobado en el contenedor del VPS), así que esto no es un
    arreglo de un fallo: es dejar de depender de algo que nadie prometió. Y la CI no lo vigila,
    porque su Ubuntu también trae las zonas: si alguien borra la línea, la CI sigue verde.
    """
    requisitos = (RAIZ / "requirements.txt").read_text(encoding="utf-8")
    assert "tzdata" in requisitos, (
        "Sin tzdata, pasar el eje del gráfico a hora de Nueva York depende de la imagen base.")
