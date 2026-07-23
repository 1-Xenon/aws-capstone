from __future__ import annotations

from functools import lru_cache, wraps
import re
from urllib.parse import quote
from urllib.request import urlopen

import jwt
from flask import abort, current_app, g, redirect, request, session, url_for


ALB_KEY_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
AWS_REGION = re.compile(r"^[a-z]{2}(?:-gov)?-[a-z]+-\d$")
COGNITO_POOL_ID = re.compile(r"^[a-z]{2}(?:-gov)?-[a-z]+-\d_[A-Za-z0-9]+$")
PORTAL_ROLES = ("Administrator", "Officer", "User")


@lru_cache(maxsize=32)
def _fetch_public_key_url(url: str) -> bytes:
    with urlopen(url, timeout=3) as response:  # nosec B310
        public_key = response.read(16_385)
    if not public_key or len(public_key) > 16_384:
        raise ValueError("Invalid ALB public key response")
    return public_key


def _fetch_alb_public_key(region: str, key_id: str) -> bytes:
    """Fetch and cache one production or explicitly configured signing key."""
    if not AWS_REGION.fullmatch(region) or not ALB_KEY_ID.fullmatch(key_id):
        raise ValueError("Invalid ALB key location")
    template = current_app.config.get("ALB_PUBLIC_KEY_URL_TEMPLATE")
    if template:
        url = template.format(
            region=quote(region, safe=""), key_id=quote(key_id, safe="")
        )
        if not url.startswith(("http://", "https://")):
            raise ValueError("Invalid ALB public key URL")
    else:
        host = f"public-keys.auth.elb.{region}.amazonaws.com"
        url = f"https://{host}/{quote(key_id, safe='')}"
    return _fetch_public_key_url(url)


@lru_cache(maxsize=8)
def _cognito_jwk_client(
    region: str, user_pool_id: str, jwks_url: str = ""
) -> jwt.PyJWKClient:
    if (
        not AWS_REGION.fullmatch(region)
        or not COGNITO_POOL_ID.fullmatch(user_pool_id)
        or not user_pool_id.startswith(f"{region}_")
    ):
        raise ValueError("Invalid Cognito key location")
    issuer = f"https://cognito-idp.{region}.amazonaws.com/{user_pool_id}"
    return jwt.PyJWKClient(
        jwks_url or f"{issuer}/.well-known/jwks.json",
        cache_keys=True,
        cache_jwk_set=True,
        lifespan=3600,
        timeout=3,
    )


def _fetch_cognito_signing_key(region: str, user_pool_id: str, access_token: str):
    return (
        _cognito_jwk_client(
            region,
            user_pool_id,
            current_app.config.get("COGNITO_JWKS_URL", ""),
        )
        .get_signing_key_from_jwt(access_token)
        .key
    )


def _verified_alb_claims(encoded_claims: str) -> dict:
    expected_signer = current_app.config.get("EXPECTED_ALB_ARN")
    expected_client = current_app.config.get("COGNITO_CLIENT_ID")
    region = current_app.config.get("AWS_REGION")
    if not expected_signer or not expected_client or not region:
        abort(401)
    try:
        header = jwt.get_unverified_header(encoded_claims)
        if (
            header.get("alg") != "ES256"
            or header.get("signer") != expected_signer
            or header.get("client") != expected_client
        ):
            raise jwt.InvalidTokenError("Unexpected ALB token issuer")
        public_key = _fetch_alb_public_key(region, header.get("kid", ""))
        claims = jwt.decode(
            encoded_claims,
            public_key,
            algorithms=["ES256"],
            options={"verify_aud": False, "require": ["exp", "sub"]},
        )
    except (jwt.PyJWTError, OSError, TimeoutError, ValueError):
        abort(401)
    return claims


def _verified_cognito_access_claims(access_token: str) -> dict:
    region = current_app.config.get("AWS_REGION")
    user_pool_id = current_app.config.get("COGNITO_USER_POOL_ID")
    expected_client = current_app.config.get("COGNITO_CLIENT_ID")
    if not region or not user_pool_id or not expected_client:
        abort(401)
    issuer = current_app.config.get("COGNITO_ISSUER_URL") or (
        f"https://cognito-idp.{region}.amazonaws.com/{user_pool_id}"
    )
    try:
        signing_key = _fetch_cognito_signing_key(region, user_pool_id, access_token)
        claims = jwt.decode(
            access_token,
            signing_key,
            algorithms=["RS256"],
            issuer=issuer,
            options={
                "verify_aud": False,
                "require": ["exp", "iss", "sub", "token_use", "client_id"],
            },
        )
        if (
            claims.get("token_use") != "access"
            or claims.get("client_id") != expected_client
        ):
            raise jwt.InvalidTokenError("Unexpected Cognito access token")
    except (jwt.PyJWTError, OSError, TimeoutError, ValueError):
        abort(401)
    return claims


def _role_from_groups(groups) -> str:
    if isinstance(groups, str):
        groups = [groups]
    if not isinstance(groups, (list, tuple, set)):
        abort(403)
    for role in PORTAL_ROLES:
        if role in groups:
            return role
    abort(403)


def current_identity() -> dict | None:
    """Return the authenticated identity.

    In tests and explicitly enabled local demonstrations, identity is held in a
    signed Flask session. In AWS, Cognito authentication is performed by the ALB.
    Its claims are verified against the regional key, expected signer and client;
    the ECS security group also accepts traffic only from that ALB.
    """
    identity = session.get("identity")
    if identity:
        if (
            not isinstance(identity, dict)
            or identity.get("role") not in PORTAL_ROLES
            or not identity.get("service_number")
            or not identity.get("display_name")
        ):
            abort(401)
        return identity

    subject = request.headers.get("x-amzn-oidc-identity")
    encoded_claims = request.headers.get("x-amzn-oidc-data")
    access_token = request.headers.get("x-amzn-oidc-accesstoken")
    if not subject and not encoded_claims and not access_token:
        return None
    if not subject or not encoded_claims or not access_token:
        abort(401)

    # The network boundary accepts only ALB traffic, and the application also
    # verifies the regional ES256 key, signer ARN, client ID, expiry and subject.
    claims = _verified_alb_claims(encoded_claims)
    access_claims = _verified_cognito_access_claims(access_token)
    if claims.get("sub") != subject or access_claims.get("sub") != subject:
        abort(401)
    groups = access_claims.get("cognito:groups", [])
    role = _role_from_groups(groups)
    return {
        "service_number": claims.get("custom:service_number", subject),
        "display_name": claims.get("name") or claims.get("email") or subject,
        "role": role,
    }


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        identity = current_identity()
        if identity is None:
            if current_app.config["DEMO_AUTH_ENABLED"]:
                return redirect(url_for("portal.demo_login", role="User"))
            abort(401)
        g.identity = identity
        return view(*args, **kwargs)

    return wrapped


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if g.identity["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def personnel_required(view):
    return role_required("User", "Officer")(view)


def officer_required(view):
    return role_required("Officer")(view)


def administrator_required(view):
    return role_required("Administrator")(view)
