#!/usr/bin/env bash
set -euo pipefail

export DATABASE_URL="${DATABASE_URL:-sqlite:////tmp/army-personnel-portal.db}"
export FLASK_SECRET_KEY="${FLASK_SECRET_KEY:-local-demo-not-for-production}"
export DEMO_AUTH_ENABLED=true
export PORTAL_ENVIRONMENT=local
export PYTHONPATH="${PYTHONPATH:-.}"

.venv/bin/python scripts/seed_demo.py
exec .venv/bin/flask --app portal.wsgi run --host 127.0.0.1 --port 8080
