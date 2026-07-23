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


def test_administrator_is_redirected_to_architecture_control(
    administrator_client,
):
    response = administrator_client.get("/dashboard")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/administrator/architecture")


def test_administrator_control_has_no_default_personnel_access(
    administrator_client,
):
    response = administrator_client.get("/administrator/architecture")
    assert response.status_code == 200
    assert b"Administrator management plane" in response.data
    assert b"No default personnel-data access" in response.data
    for path in ("/profile", "/leave", "/orders", "/officer/leave"):
        assert administrator_client.get(path).status_code == 403


def test_user_and_officer_cannot_access_administrator_control(
    user_client, officer_client
):
    assert user_client.get("/administrator/architecture").status_code == 403
    assert officer_client.get("/administrator/architecture").status_code == 403


def test_administrator_operation_is_executed_and_audited(
    administrator_client, app, monkeypatch
):
    class FakeArchitecture:
        def start_pipeline(self):
            return {
                "message": "Pipeline started",
                "resource_id": "execution-123",
            }

        def redeploy_service(self):
            raise AssertionError("unexpected operation")

        def create_database_snapshot(self):
            raise AssertionError("unexpected operation")

    monkeypatch.setattr(
        "portal.routes.architecture_service", lambda: FakeArchitecture()
    )
    response = administrator_client.post("/administrator/architecture/start-pipeline")
    assert response.status_code == 302
    with app.app_context():
        event = AuditEvent.query.one()
        assert event.actor == "A0000001A"
        assert event.action == "ADMIN_PIPELINE_STARTED"
        assert event.resource_type == "ArchitectureControl"
        assert event.resource_id == "execution-123"
        assert event.details == {"operation": "start-pipeline"}


def test_unknown_administrator_operation_is_rejected(administrator_client):
    response = administrator_client.post("/administrator/architecture/delete-all")
    assert response.status_code == 404


def test_failed_administrator_operation_is_not_audited(
    administrator_client, app, monkeypatch
):
    from portal.services.architecture import ArchitectureOperationError

    class FailingArchitecture:
        def overview(self):
            return []

        def start_pipeline(self):
            raise ArchitectureOperationError("AccessDeniedException")

        def redeploy_service(self):
            raise AssertionError("unexpected operation")

        def create_database_snapshot(self):
            raise AssertionError("unexpected operation")

    monkeypatch.setattr(
        "portal.routes.architecture_service", lambda: FailingArchitecture()
    )
    response = administrator_client.post(
        "/administrator/architecture/start-pipeline",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"AccessDeniedException" in response.data
    with app.app_context():
        assert AuditEvent.query.count() == 0


def test_demo_login_supports_only_known_roles(client):
    response = client.get("/demo/login/Administrator")
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert session["identity"]["role"] == "Administrator"
    assert client.get("/demo/login/Root").status_code == 404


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
