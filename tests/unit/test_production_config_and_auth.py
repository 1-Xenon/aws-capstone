from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from flask import Flask
from werkzeug.exceptions import Forbidden, Unauthorized

import portal.auth as auth
from portal.auth import current_identity
from portal.config import database_url_from_environment


EXPECTED_SIGNER = (
    "arn:aws:elasticloadbalancing:ap-southeast-1:123456789012:"
    "loadbalancer/app/portal/1234567890abcdef"
)
EXPECTED_CLIENT = "cognito-client-id"
USER_POOL_ID = "ap-southeast-1_TestPool123"
EXPECTED_ISSUER = f"https://cognito-idp.ap-southeast-1.amazonaws.com/{USER_POOL_ID}"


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


@pytest.fixture
def cognito_keys(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    monkeypatch.setattr(
        auth,
        "_fetch_cognito_signing_key",
        lambda region, user_pool_id, token: public_key,
        raising=False,
    )
    return private_key


def signed_claims(
    private_key,
    claims: dict,
    signer=EXPECTED_SIGNER,
    client=EXPECTED_CLIENT,
) -> str:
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
            "client": client,
        },
    )


def signed_access_token(
    private_key,
    groups: list[str],
    *,
    issuer=EXPECTED_ISSUER,
    client=EXPECTED_CLIENT,
    subject="cognito-subject",
) -> str:
    return jwt.encode(
        {
            "sub": subject,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            "iss": issuer,
            "client_id": client,
            "token_use": "access",
            "cognito:groups": groups,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "cognito-test-key"},
    )


def authenticated_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = "test"
    app.config.update(
        AWS_REGION="ap-southeast-1",
        EXPECTED_ALB_ARN=EXPECTED_SIGNER,
        COGNITO_CLIENT_ID=EXPECTED_CLIENT,
        COGNITO_USER_POOL_ID=USER_POOL_ID,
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


def test_database_sslmode_can_be_overridden_for_local_emulator():
    environ = {
        "DATABASE_HOST": "floci",
        "DATABASE_PORT": "7001",
        "DATABASE_NAME": "personnel",
        "DATABASE_USERNAME": "portal_admin",
        "DATABASE_PASSWORD": "local-password",
        "DATABASE_SSLMODE": "disable",
    }
    assert database_url_from_environment(environ).endswith(
        "@floci:7001/personnel?sslmode=disable"
    )


def test_cognito_group_claim_controls_officer_role_not_spoofed_header(
    alb_keys, cognito_keys
):
    app = authenticated_app()
    token = signed_claims(
        alb_keys,
        {
            "sub": "cognito-subject",
            "custom:service_number": "O7654321B",
            "name": "CPT Maya Lim",
            "cognito:groups": ["User"],
        },
    )
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": token,
        "x-amzn-oidc-accesstoken": signed_access_token(cognito_keys, ["Officer"]),
        "x-portal-role": "User",
    }
    with app.test_request_context(headers=headers):
        identity = current_identity()
    assert identity == {
        "service_number": "O7654321B",
        "display_name": "CPT Maya Lim",
        "role": "Officer",
    }


def test_non_officer_cognito_group_maps_to_user(alb_keys, cognito_keys):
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
        "x-amzn-oidc-accesstoken": signed_access_token(cognito_keys, ["User"]),
    }
    with app.test_request_context(headers=headers):
        identity = current_identity()
    assert identity["role"] == "User"
    assert identity["display_name"] == "alex@example.test"


def test_administrator_group_has_priority_over_officer_and_user(alb_keys, cognito_keys):
    app = authenticated_app()
    token = signed_claims(
        alb_keys,
        {
            "sub": "cognito-subject",
            "email": "admin@example.test",
        },
    )
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": token,
        "x-amzn-oidc-accesstoken": signed_access_token(
            cognito_keys,
            ["User", "Officer", "Administrator"],
        ),
    }
    with app.test_request_context(headers=headers):
        identity = current_identity()
    assert identity["role"] == "Administrator"
    assert identity["display_name"] == "admin@example.test"


def test_unknown_cognito_group_is_denied_instead_of_defaulting_to_user(
    alb_keys, cognito_keys
):
    app = authenticated_app()
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": signed_claims(alb_keys, {"sub": "cognito-subject"}),
        "x-amzn-oidc-accesstoken": signed_access_token(
            cognito_keys, ["UnexpectedGroup"]
        ),
    }
    with app.test_request_context(headers=headers), pytest.raises(Forbidden):
        current_identity()


def test_alb_claim_with_wrong_signer_is_rejected(alb_keys, cognito_keys):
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
        "x-amzn-oidc-accesstoken": signed_access_token(cognito_keys, ["User"]),
    }
    with app.test_request_context(headers=headers), pytest.raises(Unauthorized):
        current_identity()


def test_alb_claim_with_tampered_signature_is_rejected(alb_keys, cognito_keys):
    app = authenticated_app()
    attacker_key = ec.generate_private_key(ec.SECP256R1())
    tampered = signed_claims(
        attacker_key,
        {"sub": "cognito-subject", "cognito:groups": ["Officer"]},
    )
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": tampered,
        "x-amzn-oidc-accesstoken": signed_access_token(cognito_keys, ["User"]),
    }
    with app.test_request_context(headers=headers), pytest.raises(Unauthorized):
        current_identity()


def test_cognito_access_token_with_tampered_signature_is_rejected(
    alb_keys, cognito_keys
):
    app = authenticated_app()
    token = signed_claims(alb_keys, {"sub": "cognito-subject"})
    attacker_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": token,
        "x-amzn-oidc-accesstoken": signed_access_token(attacker_key, ["Officer"]),
    }
    with app.test_request_context(headers=headers), pytest.raises(Unauthorized):
        current_identity()


def test_partial_alb_header_contract_is_rejected():
    app = authenticated_app()
    with (
        app.test_request_context(headers={"x-amzn-oidc-identity": "cognito-subject"}),
        pytest.raises(Unauthorized),
    ):
        current_identity()


def test_expired_alb_claim_is_rejected(alb_keys, cognito_keys):
    app = authenticated_app()
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": signed_claims(
            alb_keys,
            {
                "sub": "cognito-subject",
                "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
            },
        ),
        "x-amzn-oidc-accesstoken": signed_access_token(cognito_keys, ["User"]),
    }
    with app.test_request_context(headers=headers), pytest.raises(Unauthorized):
        current_identity()


def test_alb_claim_with_wrong_client_is_rejected(alb_keys, cognito_keys):
    app = authenticated_app()
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": signed_claims(
            alb_keys,
            {"sub": "cognito-subject"},
            client="attacker-client",
        ),
        "x-amzn-oidc-accesstoken": signed_access_token(cognito_keys, ["User"]),
    }
    with app.test_request_context(headers=headers), pytest.raises(Unauthorized):
        current_identity()


def test_cognito_token_with_wrong_issuer_is_rejected(alb_keys, cognito_keys):
    app = authenticated_app()
    headers = {
        "x-amzn-oidc-identity": "cognito-subject",
        "x-amzn-oidc-data": signed_claims(alb_keys, {"sub": "cognito-subject"}),
        "x-amzn-oidc-accesstoken": signed_access_token(
            cognito_keys,
            ["User"],
            issuer="https://cognito-idp.ap-southeast-1.amazonaws.com/wrong",
        ),
    }
    with app.test_request_context(headers=headers), pytest.raises(Unauthorized):
        current_identity()


def test_mismatched_forwarded_subject_is_rejected(alb_keys, cognito_keys):
    app = authenticated_app()
    headers = {
        "x-amzn-oidc-identity": "different-subject",
        "x-amzn-oidc-data": signed_claims(alb_keys, {"sub": "cognito-subject"}),
        "x-amzn-oidc-accesstoken": signed_access_token(cognito_keys, ["User"]),
    }
    with app.test_request_context(headers=headers), pytest.raises(Unauthorized):
        current_identity()
