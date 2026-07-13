from __future__ import annotations

from functools import wraps

import jwt
from flask import abort, current_app, g, redirect, request, session, url_for


def current_identity() -> dict | None:
    """Return the authenticated identity.

    In tests and explicitly enabled local demonstrations, identity is held in a
    signed Flask session. In AWS, Cognito authentication is performed by the ALB
    and its claims arrive in trusted headers; the ECS security group accepts
    traffic only from that ALB.
    """
    identity = session.get("identity")
    if identity:
        return identity

    subject = request.headers.get("x-amzn-oidc-identity")
    encoded_claims = request.headers.get("x-amzn-oidc-data")
    if not subject or not encoded_claims:
        return None

    # The ALB authenticates and overwrites its reserved x-amzn-oidc-* headers;
    # the ECS security group accepts requests only from that ALB. Authorization
    # is derived from Cognito claims, never from a caller-controlled role header.
    try:
        claims = jwt.decode(
            encoded_claims,
            options={"verify_signature": False, "verify_aud": False},
            algorithms=["ES256"],
        )
    except jwt.InvalidTokenError:
        abort(401)
    if claims.get("sub") and claims["sub"] != subject:
        abort(401)
    groups = claims.get("cognito:groups", [])
    if isinstance(groups, str):
        groups = [groups]
    role = "Officer" if "Officer" in groups else "User"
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


def officer_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if g.identity["role"] != "Officer":
            abort(403)
        return view(*args, **kwargs)

    return wrapped
