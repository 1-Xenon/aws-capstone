from pytest_bdd import given, parsers, scenarios, then, when

from portal.extensions import db
from portal.models import UserProfile


scenarios("../../features/profile_and_orders.feature")


@given(
    parsers.parse("I am signed in as soldier {service_number}"), target_fixture="actor"
)
def signed_in_soldier(client, service_number):
    with client.session_transaction() as session:
        session["identity"] = {
            "service_number": service_number,
            "display_name": "3SG Alex Tan",
            "role": "User",
        }
    return client


@when(
    parsers.parse('I change my email to "{email}" and phone to "{phone}"'),
    target_fixture="response",
)
def change_contact(actor, email, phone):
    return actor.post(
        "/profile", data={"email": email, "phone": phone}, follow_redirects=True
    )


@then(parsers.parse('my profile shows email "{email}"'))
def profile_email(app, email):
    with app.app_context():
        profile = db.session.get(UserProfile, "S1234567A")
        assert profile.email == email


@when("I open my assignment orders", target_fixture="response")
def open_orders(actor):
    return actor.get("/orders")


@then(parsers.parse('I see assignment order "{order_number}"'))
def see_order(response, order_number):
    assert response.status_code == 200
    assert order_number.encode() in response.data


@when("I open the officer leave queue", target_fixture="response")
def open_officer_queue(actor):
    return actor.get("/officer/leave")


@then("access is forbidden")
def forbidden(response):
    assert response.status_code == 403
