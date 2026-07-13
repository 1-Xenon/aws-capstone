from __future__ import annotations

from datetime import date

from portal.domain import LeaveRecord


class LeaveValidationError(ValueError):
    pass


class LeaveService:
    def __init__(self, repository, audit_log):
        self.repository = repository
        self.audit_log = audit_log

    def submit(
        self,
        service_number: str,
        start_date: date,
        end_date: date,
        reason: str,
    ) -> LeaveRecord:
        reason = reason.strip()
        if end_date < start_date:
            raise LeaveValidationError("End date must be on or after start date")
        if len(reason) < 3:
            raise LeaveValidationError("A meaningful leave reason is required")
        record = self.repository.add(
            LeaveRecord(
                service_number=service_number,
                start_date=start_date,
                end_date=end_date,
                reason=reason,
            )
        )
        self.audit_log.record(
            actor=service_number,
            action="LEAVE_SUBMITTED",
            resource_type="LeaveRequest",
            resource_id=record.id,
            details={"duration_days": record.duration_days},
        )
        return record

    def decide(
        self,
        leave_id: int,
        officer: str,
        decision: str,
        comment: str,
    ) -> LeaveRecord:
        record = self._required(leave_id)
        decision = decision.upper()
        if record.status != "PENDING":
            raise LeaveValidationError("Only pending leave can be decided")
        if decision not in {"APPROVED", "REJECTED"}:
            raise LeaveValidationError("Decision must be APPROVED or REJECTED")
        if len(comment.strip()) < 3:
            raise LeaveValidationError("An officer comment is required")
        saved = self.repository.save(record.with_decision(decision, officer, comment))
        self.audit_log.record(
            actor=officer,
            action=f"LEAVE_{decision}",
            resource_type="LeaveRequest",
            resource_id=leave_id,
            details={"comment": comment},
        )
        return saved

    def cancel(self, leave_id: int, service_number: str) -> LeaveRecord:
        record = self._required(leave_id)
        if record.service_number != service_number:
            raise LeaveValidationError("Only the owner can cancel this leave request")
        if record.status != "PENDING":
            raise LeaveValidationError("Only pending leave can be cancelled")
        saved = self.repository.save(record.cancelled())
        self.audit_log.record(
            actor=service_number,
            action="LEAVE_CANCELLED",
            resource_type="LeaveRequest",
            resource_id=leave_id,
        )
        return saved

    def _required(self, leave_id: int) -> LeaveRecord:
        record = self.repository.get(leave_id)
        if record is None:
            raise LeaveValidationError("Leave request not found")
        return record
