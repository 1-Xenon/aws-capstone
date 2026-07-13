from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from flask import Flask
from werkzeug.exceptions import Unauthorized

import portal.auth as auth
from portal.auth import current_identity
from portal.config import database_url_from_environment


EXPECTED_SIGNER = (
    "arn:aws:elasticloadbalancing:ap-southeast-1:123456789012:"
    "loadbalancer/app/portal/1234567890abcdef"
)
EXPECTED_CLIENT = "cognito-client-id"


@pytest.fixture
def alb_keys(monkeypatch):
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    monkeypatch.setattr(
        auth, "_fetch_alb_public_key", lambda region, kid: public_key, raising=False
    )
    return private_key


def signed_claims(private_key, claims: dict, signer=EXPECTED_SIGNER) -> str:
    payload = {
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
        **claims,
    }
    return jwt.encode(
        payload,
        private_key,
        algorithm="ES256",
        headers={
            "kid": "test-key-id",
            "signer": signer,
            "client": EXPECTED_CLIENT,
        },
    )


def authenticated_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = "test"
    app.config.update(
        AWS_REGION="ap-southeast-1",
        EXPECTED_ALB_ARN=EXPECTED_SIGNER,
        COGNITO_CLIENT_ID=EXPECTED_CLIENT,
    )
    return app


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


def test_cognito_group_claim_controls_officer_role_not_spoofed_header(alb_keys):
    app = authenticated_app()
    token = signed_claims(
        alb_keys,
        {
            "sub": "cognito-subject",
            "custom:service_number": "O7654321B",
            "name": "CPT Maya Lim",
            "cognito:groups": ["Officer"],
        },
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


def test_non_officer_cognito_group_maps_to_user(alb_keys):
    app = authenticated_app()
    token = signed_claims(
        alb_keys,
        {
            "sub": "cognito-subject",
            "email": "alex@example.test",
            "cognito:groups": ["User"],
        },
    )
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": token,
    }
    with app.test_request_context(headers=headers):
        identity = current_identity()
    assert identity["role"] == "User"
    assert identity["display_name"] == "alex@example.test"


def test_alb_claim_with_wrong_signer_is_rejected(alb_keys):
    app = authenticated_app()
    token = signed_claims(
        alb_keys,
        {"sub": "cognito-subject", "cognito:groups": ["Officer"]},
        signer=(
            "arn:aws:elasticloadbalancing:ap-southeast-1:999999999999:"
            "loadbalancer/app/attacker/id"
        ),
    )
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": token,
    }
    with app.test_request_context(headers=headers), pytest.raises(Unauthorized):
        current_identity()


def test_alb_claim_with_tampered_signature_is_rejected(alb_keys):
    app = authenticated_app()
    attacker_key = ec.generate_private_key(ec.SECP256R1())
    tampered = signed_claims(
        attacker_key,
        {"sub": "cognito-subject", "cognito:groups": ["Officer"]},
    )
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": tampered,
    }
    with app.test_request_context(headers=headers), pytest.raises(Unauthorized):
        current_identity()
