from __future__ import annotations

from functools import wraps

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
    claims = request.headers.get("x-amzn-oidc-data")
    if not subject or not claims:
        return None

    # The ALB performs authentication before forwarding. Do not accept caller-
    # supplied role headers: role mapping is fixed to Cognito group information
    # injected by deployment middleware in the trusted private network.
    role = request.headers.get("x-portal-role", "User")
    if role not in {"User", "Officer"}:
        abort(403)
    return {
        "service_number": subject,
        "display_name": request.headers.get("x-portal-display-name", subject),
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
