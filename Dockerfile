FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PAWPULSE_DB_PATH=/app/runtime/pawpulse.db

WORKDIR /app

# libgomp is required by LightGBM on slim Debian images.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY src ./src
COPY artifacts ./artifacts
COPY data ./data
COPY scripts ./scripts
COPY notebooks ./notebooks
COPY tests ./tests

RUN mkdir -p /app/runtime \
    && useradd --create-home --uid 10001 pawpulse \
    && chown -R pawpulse:pawpulse /app
USER pawpulse

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,sys,urllib.request; p=os.environ.get('PORT','8000'); sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{p}/health', timeout=4).status == 200 else 1)"

# Respect the platform's PORT (Render/Railway/HF Spaces set it); default 8000 for local Docker.
CMD ["sh", "-c", "exec uvicorn src.backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
