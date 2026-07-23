"""Local Cognito front door used when Floci cannot emulate ALB authentication.

This module is never enabled by the production CloudFormation template.  It
authenticates repeatable local users against Floci Cognito, then proxies portal
requests with the same three headers that an AWS ALB supplies.  The portal still
performs its normal ALB ES256 and Cognito RS256 verification.
"""

from __future__ import annotations

import base64
from functools import lru_cache
import hashlib
import hmac
import http.client
import os
import secrets
import time
from http.cookies import SimpleCookie
from urllib.parse import quote, urlsplit
from urllib.request import urlopen

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from flask import Flask, Response, redirect, request, session
import jwt
from markupsafe import escape


app = Flask(__name__)
app.secret_key = os.getenv(
    "AUTH_GATEWAY_SECRET", "local-auth-gateway-secret-not-for-production"
)
app.config.update(
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_NAME="portal-local-auth",
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=False,
)

KEY_ID = "floci-local-gateway-v1"
SIGNING_KEY = ec.generate_private_key(ec.SECP256R1())
PUBLIC_KEY = SIGNING_KEY.public_key().public_bytes(
    serialization.Encoding.PEM,
    serialization.PublicFormat.SubjectPublicKeyInfo,
)
AUTH_SESSIONS: dict[str, dict] = {}
HOP_BY_HOP_HEADERS = {
    "connection",
    "content-length",
    "host",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}


def _required_setting(name: str) -> str:
    value = os.getenv(name, "")
    if not value:
        raise RuntimeError(f"Missing local auth gateway setting: {name}")
    return value


@lru_cache(maxsize=1)
def _cognito_client():
    return boto3.client(
        "cognito-idp",
        endpoint_url=_required_setting("AWS_ENDPOINT_URL"),
        region_name=os.getenv("AWS_REGION", "ap-southeast-1"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "testing"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "testing"),
        config=BotoConfig(ignore_configured_endpoint_urls=True),
    )


@lru_cache(maxsize=1)
def _cloudformation_client():
    return boto3.client(
        "cloudformation",
        endpoint_url=_required_setting("AWS_ENDPOINT_URL"),
        region_name=os.getenv("AWS_REGION", "ap-southeast-1"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "testing"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "testing"),
        config=BotoConfig(ignore_configured_endpoint_urls=True),
    )


@lru_cache(maxsize=1)
def _expected_signer() -> str:
    configured = os.getenv("EXPECTED_ALB_ARN", "")
    if configured:
        return configured
    stack_name = _required_setting("PORTAL_FLOCI_STACK_NAME")
    detail = _cloudformation_client().describe_stack_resource(
        StackName=stack_name,
        LogicalResourceId="ApplicationLoadBalancer",
    )["StackResourceDetail"]
    return detail["PhysicalResourceId"]


@lru_cache(maxsize=1)
def _jwk_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(
        _required_setting("COGNITO_JWKS_URL"),
        cache_keys=True,
        cache_jwk_set=True,
        lifespan=3600,
        timeout=3,
    )


def _secret_hash(username: str) -> str:
    client_id = _required_setting("COGNITO_CLIENT_ID")
    client_secret = _required_setting("COGNITO_CLIENT_SECRET")
    digest = hmac.new(
        client_secret.encode(),
        f"{username}{client_id}".encode(),
        hashlib.sha256,
    ).digest()
    return base64.b64encode(digest).decode()


def _verify_cognito_token(
    token: str, token_use: str, *, audience: str | None = None
) -> dict:
    signing_key = _jwk_client().get_signing_key_from_jwt(token).key
    options = {
        "verify_aud": audience is not None,
        "require": ["exp", "iss", "sub", "token_use"],
    }
    claims = jwt.decode(
        token,
        signing_key,
        algorithms=["RS256"],
        audience=audience,
        issuer=_required_setting("COGNITO_ISSUER_URL"),
        options=options,
    )
    if claims.get("token_use") != token_use:
        raise jwt.InvalidTokenError("Unexpected Cognito token use")
    return claims


def _authenticate(username: str, password: str) -> dict:
    client_id = _required_setting("COGNITO_CLIENT_ID")
    result = _cognito_client().initiate_auth(
        AuthFlow="USER_PASSWORD_AUTH",
        ClientId=client_id,
        AuthParameters={
            "USERNAME": username,
            "PASSWORD": password,
            "SECRET_HASH": _secret_hash(username),
        },
    )["AuthenticationResult"]
    access_token = result["AccessToken"]
    id_token = result["IdToken"]
    access_claims = _verify_cognito_token(access_token, "access")
    id_claims = _verify_cognito_token(id_token, "id", audience=client_id)
    if (
        access_claims.get("sub") != id_claims.get("sub")
        or access_claims.get("client_id") != client_id
    ):
        raise jwt.InvalidTokenError("Mismatched Cognito token subject or client")
    return {
        "access_token": access_token,
        "claims": id_claims,
        "expires_at": min(access_claims["exp"], id_claims["exp"]),
    }


def _safe_destination(value: str | None) -> str:
    if value and value.startswith("/") and not value.startswith("//"):
        return value
    return "/dashboard"


def _login_page(destination: str, error: str = "") -> Response:
    message = f'<p role="alert">{escape(error)}</p>' if error else ""
    body = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Local Floci sign in</title>
<style>body{{font-family:system-ui;max-width:32rem;margin:4rem auto;padding:0 1rem}}
label{{display:block;margin-top:1rem}}input{{box-sizing:border-box;width:100%;padding:.6rem}}
button{{margin-top:1rem;padding:.7rem 1rem}}
code{{background:#eee;padding:.1rem .3rem}}</style>
</head><body><h1>Local Floci sign in</h1>
<p>This development-only gateway authenticates against the Floci Cognito
pool.</p>
{message}<form method="post" action="/local-auth/login">
<input type="hidden" name="next" value="{escape(destination)}">
<label>Email <input name="username" type="email" required autofocus></label>
<label>Password <input name="password" type="password" required></label>
<button type="submit">Sign in</button></form>
<p>User: <code>alex@example.test</code>; Officer: <code>maya@example.test</code>;
Administrator: <code>admin@example.test</code>.</p>
</body></html>"""
    return Response(body, mimetype="text/html")


def _active_auth_session() -> dict | None:
    session_id = session.get("auth_session")
    record = AUTH_SESSIONS.get(session_id, {})
    if not record or record.get("expires_at", 0) <= time.time():
        if session_id:
            AUTH_SESSIONS.pop(session_id, None)
        session.clear()
        return None
    return record


def _alb_claims(record: dict) -> str:
    source = record["claims"]
    now = int(time.time())
    claims = {
        "sub": source["sub"],
        "exp": min(now + 60, int(record["expires_at"])),
    }
    for name in ("custom:service_number", "email", "name"):
        if source.get(name):
            claims[name] = source[name]
    return jwt.encode(
        claims,
        SIGNING_KEY,
        algorithm="ES256",
        headers={
            "kid": KEY_ID,
            "signer": _expected_signer(),
            "client": _required_setting("COGNITO_CLIENT_ID"),
        },
    )


def _filtered_cookie_header() -> str:
    parsed = SimpleCookie()
    parsed.load(request.headers.get("Cookie", ""))
    parsed.pop(app.config["SESSION_COOKIE_NAME"], None)
    return "; ".join(f"{key}={morsel.value}" for key, morsel in parsed.items())


def _proxy(record: dict, path: str) -> Response:
    upstream = urlsplit(_required_setting("PORTAL_UPSTREAM"))
    connection_type = (
        http.client.HTTPSConnection
        if upstream.scheme == "https"
        else http.client.HTTPConnection
    )
    connection = connection_type(upstream.hostname, upstream.port, timeout=15)
    target = f"/{path}" if path else "/"
    if request.query_string:
        target = f"{target}?{request.query_string.decode()}"

    headers = {}
    for name, value in request.headers.items():
        lowered = name.lower()
        if lowered in HOP_BY_HOP_HEADERS or lowered.startswith("x-amzn-oidc-"):
            continue
        if lowered == "cookie":
            value = _filtered_cookie_header()
            if not value:
                continue
        headers[name] = value
    subject = record["claims"]["sub"]
    headers.update(
        {
            "X-Amzn-Oidc-Identity": subject,
            "X-Amzn-Oidc-Data": _alb_claims(record),
            "X-Amzn-Oidc-Accesstoken": record["access_token"],
            "X-Forwarded-For": request.remote_addr or "127.0.0.1",
            "X-Forwarded-Proto": request.scheme,
        }
    )
    body = request.get_data(cache=False)
    try:
        connection.request(request.method, target, body=body or None, headers=headers)
        upstream_response = connection.getresponse()
        response_body = upstream_response.read(5 * 1024 * 1024 + 1)
        if len(response_body) > 5 * 1024 * 1024:
            return Response("Upstream response too large", status=502)
        response = Response(response_body, status=upstream_response.status)
        for name, value in upstream_response.getheaders():
            if name.lower() not in HOP_BY_HOP_HEADERS:
                response.headers.add(name, value)
        response.headers["X-Local-Auth-Gateway"] = "floci-cognito"
        return response
    except OSError:
        return Response("Portal upstream unavailable", status=502)
    finally:
        connection.close()


@app.get("/local-auth/health")
def health():
    for url in (
        f"{_required_setting('AWS_ENDPOINT_URL').rstrip('/')}/_floci/health",
        f"{_required_setting('PORTAL_UPSTREAM').rstrip('/')}/health",
    ):
        with urlopen(url, timeout=3) as response:  # nosec B310
            if response.status != 200:
                return {"status": "unhealthy"}, 503
    return {"status": "healthy", "service": "portal-local-auth-gateway"}


@app.get("/local-auth/keys/<key_id>")
def public_key(key_id: str):
    if key_id != KEY_ID:
        return {"error": "unknown key"}, 404
    return Response(PUBLIC_KEY, mimetype="application/x-pem-file")


@app.get("/local-auth/login")
def login_form():
    return _login_page(_safe_destination(request.args.get("next")))


@app.post("/local-auth/login")
def login():
    destination = _safe_destination(request.form.get("next"))
    try:
        record = _authenticate(
            request.form.get("username", ""), request.form.get("password", "")
        )
    except (ClientError, KeyError, jwt.PyJWTError, OSError, RuntimeError):
        return _login_page(destination, "Invalid local Cognito credentials"), 401
    session.clear()
    session_id = secrets.token_urlsafe(32)
    AUTH_SESSIONS[session_id] = record
    session["auth_session"] = session_id
    return redirect(destination)


@app.post("/local-auth/logout")
def local_logout():
    session_id = session.get("auth_session")
    if session_id:
        AUTH_SESSIONS.pop(session_id, None)
    session.clear()
    return redirect("/local-auth/login")


@app.route(
    "/",
    defaults={"path": ""},
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
@app.route(
    "/<path:path>",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
def front_door(path: str):
    record = _active_auth_session()
    if record is None:
        if request.method in {"GET", "HEAD"}:
            destination = quote(
                _safe_destination(request.full_path.rstrip("?")), safe="/=?&"
            )
            return redirect(f"/local-auth/login?next={destination}")
        return {"error": "authentication required"}, 401
    response = _proxy(record, path)
    if path == "logout" and request.method == "POST" and response.status_code < 400:
        session_id = session.get("auth_session")
        if session_id:
            AUTH_SESSIONS.pop(session_id, None)
        session.clear()
    return response
