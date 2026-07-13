import json
import re

from portal.extensions import db
from portal.models import AuditEvent, LeaveRequest


def test_health_endpoint_reports_database_ready(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "healthy"


def test_health_endpoint_emits_parseable_cloudwatch_emf(client, capsys):
    capsys.readouterr()
    response = client.get("/health")
    assert response.status_code == 200
    output = capsys.readouterr().out.strip().splitlines()
    assert output
    metric = json.loads(output[-1])
    assert metric["_aws"]["CloudWatchMetrics"][0]["Namespace"] == (
        "ArmyPersonnelPortal"
    )
    assert metric["Path"] == "/health"
    assert metric["StatusCode"] == 200
    assert metric["Latency"] >= 0


def test_mutating_request_without_csrf_token_is_rejected(app, client):
    app.config["WTF_CSRF_ENABLED"] = True
    response = client.post("/logout")
    assert response.status_code == 400


def test_rendered_form_issues_working_csrf_token(app, user_client):
    app.config["WTF_CSRF_ENABLED"] = True
    form = user_client.get("/profile")
    assert form.status_code == 200
    match = re.search(rb'name="csrf_token"[^>]+value="([^"]+)"', form.data)
    assert match

    response = user_client.post(
        "/profile",
        data={
            "csrf_token": match.group(1).decode(),
            "email": "alex.updated@example.test",
            "phone": "81234567",
        },
    )
    assert response.status_code == 302


def test_logout_expires_alb_session_and_redirects_to_cognito(app, user_client):
    logout_url = (
        "https://portal.auth.ap-southeast-1.amazoncognito.com/logout?"
        "client_id=test&logout_uri=https%3A%2F%2Fpersonnel.xenon.build%2F"
    )
    app.config.update(COGNITO_LOGOUT_URL=logout_url, SESSION_COOKIE_SECURE=True)
    response = user_client.post("/logout")
    assert response.status_code == 302
    assert response.headers["Location"] == logout_url
    cookies = response.headers.getlist("Set-Cookie")
    for name in [
        "AWSELBAuthSessionCookie",
        "AWSELBAuthSessionCookie-0",
        "AWSELBAuthSessionCookie-1",
        "AWSELBAuthSessionCookie-2",
        "AWSELBAuthSessionCookie-3",
    ]:
        assert any(cookie.startswith(f"{name}=;") for cookie in cookies)


def test_leave_submission_persists_request_and_audit(user_client, app):
    response = user_client.post(
        "/leave",
        data={
            "start_date": "2026-08-10",
            "end_date": "2026-08-12",
            "reason": "Family commitment",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    with app.app_context():
        assert LeaveRequest.query.one().status == "PENDING"
        assert AuditEvent.query.one().action == "LEAVE_SUBMITTED"


def test_user_cannot_access_officer_queue(user_client):
    response = user_client.get("/officer/leave")
    assert response.status_code == 403


def test_officer_can_approve_persisted_request(user_client, officer_client, app):
    user_client.post(
        "/leave",
        data={
            "start_date": "2026-08-10",
            "end_date": "2026-08-12",
            "reason": "Family commitment",
        },
    )
    response = officer_client.post(
        "/officer/leave/1/decision",
        data={"decision": "APPROVED", "comment": "Duty covered"},
    )
    assert response.status_code == 302
    with app.app_context():
        assert db.session.get(LeaveRequest, 1).status == "APPROVED"


def test_assignment_orders_are_scoped_to_signed_in_user(user_client):
    response = user_client.get("/orders")
    assert response.status_code == 200
    assert b"AO-2026-0042" in response.data
