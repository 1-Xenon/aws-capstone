from __future__ import annotations

import base64
import json

from flask import Flask

from portal.auth import current_identity
from portal.config import database_url_from_environment


def unsigned_claims(claims: dict) -> str:
    encode = (
        lambda value: base64.urlsafe_b64encode(json.dumps(value).encode())  # noqa: E731
        .decode()
        .rstrip("=")
    )
    signature = base64.urlsafe_b64encode(b"test-signature").decode().rstrip("=")
    return f"{encode({'alg': 'ES256', 'typ': 'JWT'})}.{encode(claims)}.{signature}"


def test_database_url_uses_secret_values_and_escapes_password():
    environ = {
        "DATABASE_HOST": "portal.cluster.example",
        "DATABASE_PORT": "5432",
        "DATABASE_NAME": "personnel",
        "DATABASE_USERNAME": "portal_admin",
        "DATABASE_PASSWORD": "p@ss word/with:symbols",
    }
    result = database_url_from_environment(environ)
    assert result == (
        "postgresql+psycopg://portal_admin:p%40ss+word%2Fwith%3Asymbols@"
        "portal.cluster.example:5432/personnel?sslmode=require"
    )


def test_explicit_database_url_takes_precedence():
    assert database_url_from_environment({"DATABASE_URL": "sqlite:///local.db"}) == (
        "sqlite:///local.db"
    )


def test_cognito_group_claim_controls_officer_role_not_spoofed_header():
    app = Flask(__name__)
    app.secret_key = "test"
    token = unsigned_claims(
        {
            "sub": "cognito-subject",
            "custom:service_number": "O7654321B",
            "name": "CPT Maya Lim",
            "cognito:groups": ["Officer"],
        }
    )
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": token,
        "x-portal-role": "User",
    }
    with app.test_request_context(headers=headers):
        identity = current_identity()
    assert identity == {
        "service_number": "O7654321B",
        "display_name": "CPT Maya Lim",
        "role": "Officer",
    }


def test_non_officer_cognito_group_maps_to_user():
    app = Flask(__name__)
    app.secret_key = "test"
    token = unsigned_claims(
        {
            "sub": "cognito-subject",
            "email": "alex@example.test",
            "cognito:groups": ["User"],
        }
    )
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": token,
    }
    with app.test_request_context(headers=headers):
        identity = current_identity()
    assert identity["role"] == "User"
    assert identity["display_name"] == "alex@example.test"
