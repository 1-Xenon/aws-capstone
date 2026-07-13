from __future__ import annotations

from portal.domain import LeaveRecord
from portal.extensions import db
from portal.models import AuditEvent, LeaveRequest, UserProfile


class SqlAlchemyLeaveRepository:
    @staticmethod
    def _domain(model: LeaveRequest) -> LeaveRecord:
        return LeaveRecord(
            id=model.id,
            service_number=model.service_number,
            start_date=model.start_date,
            end_date=model.end_date,
            reason=model.reason,
            status=model.status,
            decided_by=model.decided_by,
            decision_comment=model.decision_comment,
            decided_at=model.decided_at,
        )

    def add(self, record: LeaveRecord) -> LeaveRecord:
        model = LeaveRequest(
            service_number=record.service_number,
            start_date=record.start_date,
            end_date=record.end_date,
            reason=record.reason,
            status=record.status,
        )
        db.session.add(model)
        db.session.flush()
        return self._domain(model)

    def get(self, leave_id: int) -> LeaveRecord | None:
        model = db.session.get(LeaveRequest, leave_id)
        return self._domain(model) if model else None

    def save(self, record: LeaveRecord) -> LeaveRecord:
        model = db.session.get(LeaveRequest, record.id)
        if model is None:
            raise LookupError("Leave request not found")
        model.status = record.status
        model.decided_by = record.decided_by
        model.decision_comment = record.decision_comment
        model.decided_at = record.decided_at
        db.session.flush()
        return self._domain(model)


class SqlAlchemyProfileRepository:
    def update(self, service_number: str, **changes):
        profile = db.session.get(UserProfile, service_number)
        if profile is None:
            raise LookupError("Profile not found")
        for key, value in changes.items():
            setattr(profile, key, value)
        db.session.flush()
        return changes


class SqlAlchemyAuditLog:
    def record(self, **event):
        db.session.add(
            AuditEvent(
                actor=event["actor"],
                action=event["action"],
                resource_type=event["resource_type"],
                resource_id=str(event.get("resource_id") or ""),
                details=event.get("details", {}),
            )
        )
        db.session.flush()
