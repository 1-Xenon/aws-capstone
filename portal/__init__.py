from __future__ import annotations

import json
import time

from flask import Flask, g, request
from sqlalchemy import text

from portal.config import Config
from portal.extensions import csrf, db


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    from portal.routes import portal

    app.register_blueprint(portal)

    @app.get("/health")
    def health():
        db.session.execute(text("SELECT 1"))
        return {"status": "healthy", "service": "army-personnel-portal"}

    @app.before_request
    def start_request_timer():
        g.request_started_at = time.perf_counter()

    @app.after_request
    def emit_operational_metrics(response):
        latency_ms = (time.perf_counter() - g.request_started_at) * 1000
        metric = {
            "_aws": {
                "Timestamp": int(time.time() * 1000),
                "CloudWatchMetrics": [
                    {
                        "Namespace": "ArmyPersonnelPortal",
                        "Dimensions": [["Environment"]],
                        "Metrics": [
                            {"Name": "Latency", "Unit": "Milliseconds"},
                            {"Name": "ErrorCount", "Unit": "Count"},
                        ],
                    }
                ],
            },
            "Environment": app.config["ENVIRONMENT"],
            "Latency": round(latency_ms, 3),
            "ErrorCount": 1 if response.status_code >= 500 else 0,
            "Path": request.path,
            "StatusCode": response.status_code,
        }
        print(json.dumps(metric, separators=(",", ":")), flush=True)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self'; img-src 'self' data:"
        )
        return response

    csrf.init_app(app)

    @app.cli.command("init-db")
    def init_db_command():
        """Create database tables for a new environment."""
        db.create_all()

    return app
