# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts

# The demo dataset is generated while the image is built, so no large file is committed and
# nothing is seeded at start-up. Lower these build arguments for a smaller, faster image.
ARG SEED_CANDIDATES=100000
ARG SEED_JOBS=10000
RUN python -m scripts.seed --db data/demo.db --demo-accounts --reset \
    --candidates ${SEED_CANDIDATES} --jobs ${SEED_JOBS}

# The database lives on a volume (or a throwaway disk on Render's free tier).
RUN useradd --system --uid 10001 --home-dir /app hireshelf \
    && mkdir /data \
    && chown hireshelf /data
USER hireshelf

ENV APP_ENV=production \
    DATABASE_URL=sqlite:////data/hireshelf.db \
    PORT=8000

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import os, urllib.request as u; u.urlopen('http://127.0.0.1:%s/health' % os.environ['PORT'], timeout=4)"

# prepare_db installs the demo data if no database exists, then migrates.
# --no-proxy-headers: the app reads X-Forwarded-For itself, and only as far as
# TRUSTED_PROXY_COUNT allows.
CMD ["sh", "-c", "python -m scripts.prepare_db && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --no-server-header --no-proxy-headers"]
