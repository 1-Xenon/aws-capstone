import os


class Config:
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "replace-through-secrets-manager")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", "sqlite:////tmp/army-personnel-portal.db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    ENVIRONMENT = os.getenv("PORTAL_ENVIRONMENT", "local")
    AWS_REGION = os.getenv("AWS_REGION", "ap-southeast-1")
    DEMO_AUTH_ENABLED = os.getenv("DEMO_AUTH_ENABLED", "false").lower() == "true"
