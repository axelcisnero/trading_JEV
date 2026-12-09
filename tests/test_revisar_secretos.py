"""La revisión de secretos tiene que detectar de verdad, y fallar en rojo si no puede revisar.

Los "secretos" de estos tests son inventados.
"""
import importlib.util
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("revisar_secretos",
                                              RAIZ / "tools" / "revisar_secretos.py")
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)


def motivo(texto: str) -> str | None:
    for patron, descripcion in rs.PATRONES:
        if patron.search(texto):
            return descripcion
    if rs.parece_clave_larga(texto):
        return "cadena larga que parece una clave"
    return None


# ---------------- Qué se detecta ----------------

# Las "claves" de abajo son inventadas. La marca evita que el detector se marque a sí mismo al
# revisar este archivo; ver MARCA_PERMITIDA en tools/revisar_secretos.py.
@pytest.mark.parametrize("texto", [
    "OPENROUTER_API_KEY=sk-or-v1-0123456789abcdef0123456789abcdef",  # secreto-de-prueba
    "token = ghp_0123456789abcdefghijklmnopqrstuvwxyz",  # secreto-de-prueba
    "-----BEGIN OPENSSH PRIVATE KEY-----",  # secreto-de-prueba
    "aws = AKIAIOSFODNN7EXAMPLE",  # secreto-de-prueba
    "cookie = eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJheGVsIn0.firmaFalsaDePrueba",  # secreto-de-prueba
    "binance_secret = aB3dE5gH7jK9mN1pQ3rS5tU7vW9xY1zA3bC5dE7fG9hJ1kL3mN5p",  # secreto-de-prueba
])
def test_detecta_lo_que_parece_una_clave(texto):
    assert motivo(texto) is not None


@pytest.mark.parametrize("texto", [
    "JEV_MODEL=jev-latest",
    "Se lee con config.get_secret('JEV_API_KEY')",
    "https://api.typesafe.ai/v1/systemone",
    "cantidad = capital * riesgo / (entrada - stop)",
    # Un sha256 escrito entero: así se llaman los archivos de jev_cache/, sale en CLAUDE.md.
    "jev_cache/9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08.json",
    # Un hash de requirements y una URL larga con el sha de un commit.
    "requests==2.31.0 --hash=sha256:942c5a758f98d790eaed1a29cb6eefc7ffb0d1cf7af05c3d2791656dbd6ad1e1",
    "https://github.com/axelcisnero/trading_JEV/blob/44e38748c2a9f1b0d3e5a7c9b1d3f5a7c9b1d3f5/app.py",
])
def test_no_se_queja_de_lo_normal(texto):
    assert motivo(texto) is None


@pytest.mark.parametrize("ruta,esperado", [
    (".env", True),
    (".env.produccion", True),
    (".env.example", False),
    (".streamlit/secrets.toml", True),
    ("bitacora.db", True),
    ("vps.pem", True),
    ("_plantillas/clave.txt", True),
    ("jev_cache/abc123.json", True),
    ("markets/binance.py", False),
    ("docs/PRD-fase3.md", False),
])
def test_rutas_que_nunca_se_versionan(ruta, esperado):
    prohibida = any(p.search(ruta) for p, _ in rs.RUTAS_PROHIBIDAS)
    assert prohibida is esperado


# ---------------- La marca de prueba ----------------

CLAVE_FALSA = "sk-" + "aB3dE5gH7jK9mN1pQ3rS5t"


def test_la_marca_silencia_dentro_de_tests_y_documentacion():
    linea = f"clave = '{CLAVE_FALSA}'  # {rs.MARCA_PERMITIDA}"
    assert rs.revisar_linea("tests/test_algo.py", 1, linea, {}) == []
    assert rs.revisar_linea("docs/specs/api.md", 1, linea, {}) == []


def test_la_marca_fuera_de_su_sitio_es_un_hallazgo():
    """Que no se pueda callar un aviso incómodo poniendo un comentario en app.py."""
    linea = f"clave = '{CLAVE_FALSA}'  # {rs.MARCA_PERMITIDA}"
    hallazgos = rs.revisar_linea("app.py", 7, linea, {})
    assert len(hallazgos) == 2
    assert any("fuera de" in h for h in hallazgos)
    assert any("sk-" in h for h in hallazgos)


def test_la_marca_no_silencia_el_valor_real_de_un_secreto():
    linea = f"clave = 'VALOR-REAL-INVENTADO-123'  # {rs.MARCA_PERMITIDA}"
    hallazgos = rs.revisar_linea("tests/test_algo.py", 3, linea,
                                 {"JEV_API_KEY": "VALOR-REAL-INVENTADO-123"})
    assert hallazgos == ["tests/test_algo.py:3: contiene el valor real de JEV_API_KEY"]


def test_nunca_se_imprime_el_valor_de_un_secreto():
    valor = "VALOR-REAL-INVENTADO-123"
    hallazgos = rs.revisar_linea("app.py", 1, f"k = '{valor}'", {"JEV_API_KEY": valor})
    assert hallazgos and all(valor not in h for h in hallazgos)
    assert all("JEV_API_KEY" in h for h in hallazgos)


# ---------------- Si no puede revisar, se pone en rojo ----------------

def test_si_git_falla_termina_en_rojo(monkeypatch, capsys):
    """Un control que pasa en verde sin mirar nada es peor que no tenerlo."""
    def git_roto(*args):
        raise rs.ErrorDeGit("`git ls-files` falló: not a git repository")

    monkeypatch.setattr(rs, "git", git_roto)
    assert rs.main() == 1
    assert "No se pudo revisar" in capsys.readouterr().out


def test_si_git_no_devuelve_archivos_termina_en_rojo(monkeypatch, capsys):
    monkeypatch.setattr(rs, "git", lambda *args: "")
    assert rs.main() == 1
    assert "ningún archivo" in capsys.readouterr().out


def test_tambien_revisa_lo_que_aun_no_esta_registrado(monkeypatch):
    """Lo que rompió la CI la primera vez: el archivo nuevo todavía sin `git add`."""
    pedidos = []

    def git_falso(*args):
        pedidos.append(args)
        return "nuevo.py\n" if "--others" in args else ""

    monkeypatch.setattr(rs, "git", git_falso)
    assert rs.archivos() == ["nuevo.py"]
    assert any("--others" in p and "--exclude-standard" in p for p in pedidos)


# ---------------- El repo de verdad ----------------

def test_el_repo_actual_esta_limpio():
    """Lo mismo que corre la CI: si esto falla, hay algo que no debe subirse."""
    assert rs.main() == 0


def test_los_nombres_de_secretos_salen_de_config():
    import config
    assert rs.nombres_de_secretos() == tuple(config.SECRET_NAMES)
