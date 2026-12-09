# Jev Trader en el VPS, publicado bajo /trade detrás del proxy que ya existe.
#
# Aquí no entra ningún secreto: las claves llegan como variables de entorno desde
# /opt/jev-trader/.env, y el login de Google desde /opt/jev-trader/secrets.toml, los dos
# montados por docker-compose. La imagen se puede reconstruir sin exponer nada.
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
    JEV_CACHE_DIR=/data/jev_cache

EXPOSE 8501

# Si Streamlit deja de responder, Docker lo reinicia.
HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8501/trade/_stcore/health', timeout=4)"

# Las banderas mandan sobre .streamlit/config.toml, que es el de desarrollo en el PC de Axel.
CMD ["streamlit", "run", "app.py", \
     "--server.address=0.0.0.0", \
     "--server.port=8501", \
     "--server.baseUrlPath=trade", \
     "--server.headless=true", \
     "--server.enableXsrfProtection=true", \
     "--browser.gatherUsageStats=false"]
