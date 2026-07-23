import os
from urllib.parse import quote_plus


def database_url_from_environment(environ=None) -> str:
    values = environ if environ is not None else os.environ
    explicit = values.get("DATABASE_URL")
    if explicit:
        return explicit
    host = values.get("DATABASE_HOST")
    if not host:
        return "sqlite:////tmp/army-personnel-portal.db"
    required = ["DATABASE_NAME", "DATABASE_USERNAME", "DATABASE_PASSWORD"]
    missing = [name for name in required if not values.get(name)]
    if missing:
        raise RuntimeError(f"Missing database configuration: {', '.join(missing)}")
    username = quote_plus(values["DATABASE_USERNAME"])
    password = quote_plus(values["DATABASE_PASSWORD"])
    port = values.get("DATABASE_PORT", "5432")
    name = quote_plus(values["DATABASE_NAME"])
    sslmode = quote_plus(values.get("DATABASE_SSLMODE", "require"))
    return (
        f"postgresql+psycopg://{username}:{password}@{host}:{port}/{name}"
        f"?sslmode={sslmode}"
    )


class Config:
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "replace-through-secrets-manager")
    SQLALCHEMY_DATABASE_URI = database_url_from_environment()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    ENVIRONMENT = os.getenv("PORTAL_ENVIRONMENT", "local")
    SESSION_COOKIE_SECURE = ENVIRONMENT != "local"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    WTF_CSRF_TIME_LIMIT = 3600
    AWS_REGION = os.getenv("AWS_REGION", "ap-southeast-1")
    AWS_ENDPOINT_URL = os.getenv("AWS_ENDPOINT_URL", "")
    EXPECTED_ALB_ARN = os.getenv("EXPECTED_ALB_ARN", "")
    ALB_PUBLIC_KEY_URL_TEMPLATE = os.getenv("ALB_PUBLIC_KEY_URL_TEMPLATE", "")
    COGNITO_CLIENT_ID = os.getenv("COGNITO_CLIENT_ID", "")
    COGNITO_USER_POOL_ID = os.getenv("COGNITO_USER_POOL_ID", "")
    COGNITO_ISSUER_URL = os.getenv("COGNITO_ISSUER_URL", "")
    COGNITO_JWKS_URL = os.getenv("COGNITO_JWKS_URL", "")
    COGNITO_LOGOUT_URL = os.getenv("COGNITO_LOGOUT_URL", "")
    _ADMIN_RESOURCE_PREFIX = os.getenv("ADMIN_RESOURCE_PREFIX", "")
    ADMIN_PIPELINE_NAME = os.getenv("ADMIN_PIPELINE_NAME", _ADMIN_RESOURCE_PREFIX)
    ADMIN_ECS_CLUSTER = os.getenv("ADMIN_ECS_CLUSTER", _ADMIN_RESOURCE_PREFIX)
    ADMIN_ECS_SERVICE = os.getenv("ADMIN_ECS_SERVICE", _ADMIN_RESOURCE_PREFIX)
    ADMIN_AUTO_SCALING_GROUP = os.getenv(
        "ADMIN_AUTO_SCALING_GROUP",
        f"{_ADMIN_RESOURCE_PREFIX}-capacity" if _ADMIN_RESOURCE_PREFIX else "",
    )
    ADMIN_DATABASE_IDENTIFIER = os.getenv(
        "ADMIN_DATABASE_IDENTIFIER", _ADMIN_RESOURCE_PREFIX
    )
    ADMIN_ALARM_PREFIX = os.getenv("ADMIN_ALARM_PREFIX", _ADMIN_RESOURCE_PREFIX)
    ADMIN_CLOUDTRAIL_NAME = os.getenv("ADMIN_CLOUDTRAIL_NAME", _ADMIN_RESOURCE_PREFIX)
    ADMIN_SNAPSHOT_MODE = os.getenv("ADMIN_SNAPSHOT_MODE", "rds")
    ADMIN_RECOVERY_BUCKET = os.getenv("ADMIN_RECOVERY_BUCKET", "")
    DEMO_AUTH_ENABLED = os.getenv("DEMO_AUTH_ENABLED", "false").lower() == "true"
