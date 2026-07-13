FROM python:3.12-slim AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build
COPY pyproject.toml requirements.txt ./
COPY portal ./portal
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install .

FROM python:3.12-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

RUN groupadd --system portal \
    && useradd --system --gid portal --home-dir /app portal

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=portal:portal portal ./portal
COPY --chown=portal:portal scripts/seed_demo.py ./scripts/seed_demo.py

USER portal
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3)"

CMD ["sh", "-c", "flask --app portal.wsgi init-db && if [ \"${SEED_DEMO_DATA:-false}\" = true ]; then python scripts/seed_demo.py; fi && exec gunicorn --bind 0.0.0.0:8080 --workers 2 --threads 4 --access-logfile - --error-logfile - portal.wsgi:app"]
