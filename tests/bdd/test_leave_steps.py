from pytest_bdd import given, parsers, scenarios, then, when

from portal.extensions import db
from portal.models import LeaveRequest


scenarios("../../features/leave_management.feature")


@given(parsers.parse("I am signed in as soldier {service_number}"), target_fixture="actor")
def signed_in_soldier(client, service_number):
    with client.session_transaction() as session:
        session["identity"] = {
            "service_number": service_number,
            "display_name": "3SG Alex Tan",
            "role": "User",
        }
    return client


@given(parsers.parse("I am signed in as officer {service_number}"), target_fixture="actor")
def signed_in_officer(client, service_number):
    with client.session_transaction() as session:
        session["identity"] = {
            "service_number": service_number,
            "display_name": "CPT Maya Lim",
            "role": "Officer",
        }
    return client


@given(parsers.parse("soldier {service_number} has pending leave"))
def pending_leave(user_client, service_number):
    user_client.post(
        "/leave",
        data={
            "start_date": "2026-08-10",
            "end_date": "2026-08-12",
            "reason": "Family commitment",
        },
    )


@when(
    parsers.parse(
        'I submit leave from {start_date} through {end_date} for "{reason}"'
    ),
    target_fixture="response",
)
def submit_leave(actor, start_date, end_date, reason):
    return actor.post(
        "/leave",
        data={"start_date": start_date, "end_date": end_date, "reason": reason},
        follow_redirects=True,
    )


@when(
    parsers.parse('I approve the pending leave with comment "{comment}"'),
    target_fixture="response",
)
def approve_leave(actor, comment):
    return actor.post(
        "/officer/leave/1/decision",
        data={"decision": "APPROVED", "comment": comment},
        follow_redirects=True,
    )


@then(parsers.parse('the leave request is recorded as "{status}"'))
def leave_has_status(app, status):
    with app.app_context():
        assert db.session.get(LeaveRequest, 1).status == status


@then(parsers.parse('I am shown the validation error "{message}"'))
def validation_error(response, message):
    assert response.status_code == 400
    assert message.encode() in response.data

