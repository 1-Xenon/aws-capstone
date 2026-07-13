#!/usr/bin/env python3
"""Idempotently seed synthetic users and an assignment order for local demos."""

from __future__ import annotations

from datetime import date

from portal import create_app
from portal.extensions import db
from portal.models import AssignmentOrder, UserProfile


def seed() -> None:
    app = create_app()
    with app.app_context():
        db.create_all()
        profiles = [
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
        ]
        for profile in profiles:
            if db.session.get(UserProfile, profile.service_number) is None:
                db.session.add(profile)
        if not AssignmentOrder.query.filter_by(order_number="AO-2026-0042").first():
            db.session.add(
                AssignmentOrder(
                    service_number="S1234567A",
                    order_number="AO-2026-0042",
                    title="Section Commander Posting",
                    reporting_unit="3 SIR",
                    effective_date=date(2026, 9, 1),
                    classification="RESTRICTED",
                )
            )
        db.session.commit()
    print("Synthetic demo profiles and assignment order are ready")


if __name__ == "__main__":
    seed()
