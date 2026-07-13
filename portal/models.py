from __future__ import annotations

from datetime import datetime, timezone

from portal.extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class UserProfile(db.Model):
    __tablename__ = "user_profiles"

    service_number = db.Column(db.String(32), primary_key=True)
    display_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    phone = db.Column(db.String(24), nullable=False)
    unit = db.Column(db.String(80), nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class LeaveRequest(db.Model):
    __tablename__ = "leave_requests"

    id = db.Column(db.Integer, primary_key=True)
    service_number = db.Column(
        db.String(32), db.ForeignKey("user_profiles.service_number"), nullable=False
    )
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(500), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="PENDING", index=True)
    decided_by = db.Column(db.String(32), nullable=True)
    decision_comment = db.Column(db.String(500), nullable=True)
    decided_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class AssignmentOrder(db.Model):
    __tablename__ = "assignment_orders"

    id = db.Column(db.Integer, primary_key=True)
    service_number = db.Column(
        db.String(32), db.ForeignKey("user_profiles.service_number"), nullable=False
    )
    order_number = db.Column(db.String(40), unique=True, nullable=False)
    title = db.Column(db.String(160), nullable=False)
    reporting_unit = db.Column(db.String(80), nullable=False)
    effective_date = db.Column(db.Date, nullable=False)
    classification = db.Column(db.String(32), nullable=False, default="RESTRICTED")


class AuditEvent(db.Model):
    __tablename__ = "audit_events"

    id = db.Column(db.Integer, primary_key=True)
    actor = db.Column(db.String(64), nullable=False, index=True)
    action = db.Column(db.String(64), nullable=False, index=True)
    resource_type = db.Column(db.String(64), nullable=False)
    resource_id = db.Column(db.String(64), nullable=True)
    details = db.Column(db.JSON, nullable=False, default=dict)
    occurred_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
