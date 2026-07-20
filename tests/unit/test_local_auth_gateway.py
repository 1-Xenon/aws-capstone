from __future__ import annotations

import time

from botocore.exceptions import ClientError
from flask import Response
import jwt

import portal.local_auth_gateway as gateway


def gateway_client(monkeypatch):
    monkeypatch.setenv("COGNITO_CLIENT_ID", "local-client")
    monkeypatch.setenv("COGNITO_CLIENT_SECRET", "local-secret")
    gateway.AUTH_SESSIONS.clear()
    gateway.app.config.update(TESTING=True, SECRET_KEY="gateway-test-secret")
    return gateway.app.test_client()


def auth_record(role="User"):
    return {
        "access_token": "real-floci-access-token",
        "claims": {
            "sub": "floci-subject",
            "custom:service_number": (
                "O7654321B" if role == "Officer" else "S1234567A"
            ),
            "email": "alex@example.test",
            "name": "Alex Tan",
            "cognito:groups": [role],
        },
        "expires_at": int(time.time()) + 600,
    }


def test_login_keeps_only_an_opaque_server_side_session(monkeypatch):
    client = gateway_client(monkeypatch)
    record = auth_record()
    monkeypatch.setattr(gateway, "_authenticate", lambda username, password: record)
    monkeypatch.setattr(
        gateway,
        "_proxy",
        lambda active_record, path: Response(
            f"{active_record['claims']['sub']}:{path}", status=200
        ),
    )

    response = client.post(
        "/local-auth/login",
        data={
            "username": "alex@example.test",
            "password": "LocalUser123!",
            "next": "/dashboard",
        },
    )
    assert response.status_code == 302
    assert response.headers["Location"] == "/dashboard"
    cookie = response.headers["Set-Cookie"]
    assert "portal-local-auth=" in cookie
    assert "real-floci-access-token" not in cookie

    proxied = client.get("/dashboard")
    assert proxied.status_code == 200
    assert proxied.text == "floci-subject:dashboard"


def test_invalid_cognito_credentials_return_generic_error(monkeypatch):
    client = gateway_client(monkeypatch)

    def reject(username, password):
        raise ClientError(
            {"Error": {"Code": "NotAuthorizedException", "Message": "details"}},
            "InitiateAuth",
        )

    monkeypatch.setattr(gateway, "_authenticate", reject)
    response = client.post(
        "/local-auth/login",
        data={"username": "alex@example.test", "password": "wrong"},
    )
    assert response.status_code == 401
    assert "Invalid local Cognito credentials" in response.text
    assert "details" not in response.text


def test_unauthenticated_front_door_redirects_get_and_rejects_post(monkeypatch):
    client = gateway_client(monkeypatch)
    response = client.get("/officer/leave?state=pending")
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/local-auth/login?next=")
    assert client.post("/leave").status_code == 401


def test_gateway_signs_the_expected_alb_header_contract(monkeypatch):
    gateway_client(monkeypatch)
    monkeypatch.setattr(gateway, "_expected_signer", lambda: "local-alb-arn")
    encoded = gateway._alb_claims(auth_record("Officer"))
    header = jwt.get_unverified_header(encoded)
    claims = jwt.decode(
        encoded,
        gateway.SIGNING_KEY.public_key(),
        algorithms=["ES256"],
        options={"verify_aud": False},
    )
    assert header == {
        "alg": "ES256",
        "client": "local-client",
        "kid": gateway.KEY_ID,
        "signer": "local-alb-arn",
        "typ": "JWT",
    }
    assert claims["sub"] == "floci-subject"
    assert claims["custom:service_number"] == "O7654321B"


def test_gateway_authenticates_and_matches_cognito_tokens(monkeypatch):
    gateway_client(monkeypatch)
    captured = {}

    class FakeCognito:
        def initiate_auth(self, **request):
            captured.update(request)
            return {
                "AuthenticationResult": {
                    "AccessToken": "access-token",
                    "IdToken": "id-token",
                }
            }

    monkeypatch.setattr(gateway, "_cognito_client", lambda: FakeCognito())

    def verify(token, token_use, *, audience=None):
        if token_use == "access":
            return {
                "sub": "same-subject",
                "client_id": "local-client",
                "exp": int(time.time()) + 300,
            }
        return {
            "sub": "same-subject",
            "custom:service_number": "S1234567A",
            "exp": int(time.time()) + 200,
        }

    monkeypatch.setattr(gateway, "_verify_cognito_token", verify)
    result = gateway._authenticate("alex@example.test", "password")
    assert result["access_token"] == "access-token"
    assert result["claims"]["sub"] == "same-subject"
    assert captured["AuthFlow"] == "USER_PASSWORD_AUTH"
    assert captured["AuthParameters"]["SECRET_HASH"]


def test_gateway_public_key_and_safe_redirect_boundaries(monkeypatch):
    client = gateway_client(monkeypatch)
    assert client.get(f"/local-auth/keys/{gateway.KEY_ID}").status_code == 200
    assert client.get("/local-auth/keys/unknown").status_code == 404
    assert gateway._safe_destination("//attacker.example") == "/dashboard"
    assert gateway._safe_destination("https://attacker.example") == "/dashboard"
    assert gateway._safe_destination("/orders") == "/orders"
