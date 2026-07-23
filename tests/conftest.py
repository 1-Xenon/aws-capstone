from __future__ import annotations

from datetime import date

import pytest

from portal import create_app
from portal.extensions import db
from portal.models import AssignmentOrder, UserProfile


@pytest.fixture()
def app(tmp_path):
    database_path = tmp_path / "portal.db"
    application = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path}",
            "SECRET_KEY": "test-only-secret",
            "DEMO_AUTH_ENABLED": True,
            "WTF_CSRF_ENABLED": False,
            "AWS_REGION": "ap-southeast-1",
        }
    )
    with application.app_context():
        db.create_all()
        db.session.add_all(
            [
                UserProfile(
                    service_number="S1234567A",
                    display_name="3SG Alex Tan",
                    email="alex.tan@example.test",
                    phone="81234567",
                    unit="1 SIR",
                ),
                UserProfile(
                    service_number="O7654321B",
                    display_name="CPT Maya Lim",
                    email="maya.lim@example.test",
                    phone="87654321",
                    unit="1 SIR",
                ),
                AssignmentOrder(
                    service_number="S1234567A",
                    order_number="AO-2026-0042",
                    title="Section Commander Posting",
                    reporting_unit="3 SIR",
                    effective_date=date(2026, 9, 1),
                    classification="RESTRICTED",
                ),
            ]
        )
        db.session.commit()
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def user_client(client):
    with client.session_transaction() as session:
        session["identity"] = {
            "service_number": "S1234567A",
            "display_name": "3SG Alex Tan",
            "role": "User",
        }
    return client


@pytest.fixture()
def officer_client(client):
    with client.session_transaction() as session:
        session["identity"] = {
            "service_number": "O7654321B",
            "display_name": "CPT Maya Lim",
            "role": "Officer",
        }
    return client


@pytest.fixture()
def administrator_client(client):
    with client.session_transaction() as session:
        session["identity"] = {
            "service_number": "A0000001A",
            "display_name": "MAJ Sarah Chen",
            "role": "Administrator",
        }
    return client
