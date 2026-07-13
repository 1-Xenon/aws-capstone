from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from portal.domain import LeaveRecord
from portal.services.leave import LeaveService, LeaveValidationError


class InMemoryLeaveRepository:
    def __init__(self):
        self.records: dict[int, LeaveRecord] = {}
        self.next_id = 1

    def add(self, record):
        saved = replace(record, id=self.next_id)
        self.records[self.next_id] = saved
        self.next_id += 1
        return saved

    def get(self, leave_id):
        return self.records.get(leave_id)

    def save(self, record):
        self.records[record.id] = record
        return record


class RecordingAuditLog:
    def __init__(self):
        self.events = []

    def record(self, **event):
        self.events.append(event)


@pytest.fixture()
def service():
    return LeaveService(InMemoryLeaveRepository(), RecordingAuditLog())


@pytest.mark.unit
def test_submit_leave_creates_pending_request(service):
    leave = service.submit(
        service_number="S1234567A",
        start_date=date(2026, 8, 10),
        end_date=date(2026, 8, 12),
        reason="Family commitment",
    )
    assert leave.status == "PENDING"
    assert leave.duration_days == 3


@pytest.mark.unit
def test_submit_leave_rejects_end_before_start(service):
    with pytest.raises(LeaveValidationError, match="on or after"):
        service.submit(
            "S1234567A", date(2026, 8, 12), date(2026, 8, 10), "Recovery"
        )


@pytest.mark.unit
def test_submit_leave_requires_meaningful_reason(service):
    with pytest.raises(LeaveValidationError, match="reason"):
        service.submit("S1234567A", date(2026, 8, 10), date(2026, 8, 10), "x")


@pytest.mark.unit
def test_officer_can_approve_pending_leave(service):
    leave = service.submit(
        "S1234567A", date(2026, 8, 10), date(2026, 8, 12), "Family event"
    )
    decided = service.decide(leave.id, "O7654321B", "APPROVED", "Duty covered")
    assert decided.status == "APPROVED"
    assert decided.decided_by == "O7654321B"


@pytest.mark.unit
def test_decided_leave_cannot_be_decided_twice(service):
    leave = service.submit(
        "S1234567A", date(2026, 8, 10), date(2026, 8, 12), "Family event"
    )
    service.decide(leave.id, "O7654321B", "REJECTED", "Operational need")
    with pytest.raises(LeaveValidationError, match="pending"):
        service.decide(leave.id, "O7654321B", "APPROVED", "Changed mind")


@pytest.mark.unit
def test_owner_can_cancel_pending_leave(service):
    leave = service.submit(
        "S1234567A", date(2026, 8, 10), date(2026, 8, 12), "Family event"
    )
    cancelled = service.cancel(leave.id, "S1234567A")
    assert cancelled.status == "CANCELLED"


@pytest.mark.unit
def test_other_user_cannot_cancel_leave(service):
    leave = service.submit(
        "S1234567A", date(2026, 8, 10), date(2026, 8, 12), "Family event"
    )
    with pytest.raises(LeaveValidationError, match="owner"):
        service.cancel(leave.id, "S0000000Z")

