# Jev Trader en el VPS, publicado bajo /trade detrás del proxy que ya existe.
#
# Aquí no entra ningún secreto: las claves llegan como variables de entorno desde
# /opt/trader/.env, y el login de Google desde /opt/trader/conf/secrets.toml, los dos
# montados por docker-compose. La imagen se puede reconstruir sin exponer nada.
#
# REQUIRE_LOGIN=1: aquí el login no es opcional. Si no se puede leer, la app se niega a abrir.
# showErrorDetails=none: un visitante sin sesión no puede ver un traceback, que es justo lo que
# CLAUDE.md prohíbe enseñar.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Las dependencias primero: cambiar el código no obliga a reinstalarlas.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# La app no corre como root, y /data es el volumen con la bitácora y la caché.
# .streamlit se crea vacío: ahí se monta el secrets.toml del VPS.
RUN useradd --create-home --uid 10001 jev \
    && mkdir -p /data /app/.streamlit \
    && chown -R jev:jev /app /data
USER jev

ENV JOURNAL_DB=/data/bitacora.db \
    JEV_CACHE_DIR=/data/cache \
    REQUIRE_LOGIN=1

EXPOSE 8501

# Marca el contenedor como unhealthy si Streamlit deja de responder. No lo reinicia solo:
# eso lo hace `restart: unless-stopped` cuando el proceso se cae del todo.
HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8501/trade/_stcore/health', timeout=4)"

# Las banderas mandan sobre .streamlit/config.toml, que es el de desarrollo en el PC de Axel.
#
# El tema negro y dorado va aquí repetido, y no solo en .streamlit/config.toml, porque
# docker-compose monta /opt/trader/conf ENCIMA de /app/.streamlit: ese config.toml no llega
# al contenedor, así que sin estas banderas el VPS saldría con el tema claro de Streamlit.
# Los valores son los de `estilo.PALETA`, y `tests/test_estilo.py` comprueba que los tres
# sitios digan lo mismo para que no se desincronicen.
CMD ["streamlit", "run", "app.py", \
     "--server.address=0.0.0.0", \
     "--server.port=8501", \
     "--server.baseUrlPath=trade", \
     "--server.headless=true", \
     "--server.enableXsrfProtection=true", \
     "--client.showErrorDetails=none", \
     "--browser.gatherUsageStats=false", \
     "--theme.base=dark", \
     "--theme.primaryColor=#C9A227", \
     "--theme.backgroundColor=#0B0B0D", \
     "--theme.secondaryBackgroundColor=#141418", \
     "--theme.textColor=#EDEDEF", \
     "--theme.borderColor=#2A2A31", \
     "--theme.dataframeBorderColor=#2A2A31", \
     "--theme.dataframeHeaderBackgroundColor=#141418", \
     "--theme.codeBackgroundColor=#141418", \
     "--theme.linkColor=#E3C254", \
     "--theme.redColor=#E5484D", \
     "--theme.greenColor=#2EBE82", \
     "--theme.orangeColor=#F08A3C", \
     "--theme.yellowColor=#E3C254", \
     "--theme.blueColor=#5B8DEF", \
     "--theme.grayColor=#9A9AA3", \
     "--theme.font=Inter, 'Segoe UI Variable Text', 'Segoe UI', 'Helvetica Neue', Arial, system-ui, sans-serif", \
     "--theme.baseFontSize=17", \
     "--theme.baseRadius=small", \
     "--theme.buttonRadius=small", \
     "--theme.paddingTop=2rem", \
     "--theme.metricValueFontSize=2rem", \
     "--theme.metricValueFontWeight=600"]
