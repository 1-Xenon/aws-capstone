from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timezone


@dataclass(frozen=True)
class LeaveRecord:
    service_number: str
    start_date: date
    end_date: date
    reason: str
    id: int | None = None
    status: str = "PENDING"
    decided_by: str | None = None
    decision_comment: str | None = None
    decided_at: datetime | None = None

    @property
    def duration_days(self) -> int:
        return (self.end_date - self.start_date).days + 1

    def with_decision(self, status: str, officer: str, comment: str):
        return replace(
            self,
            status=status,
            decided_by=officer,
            decision_comment=comment,
            decided_at=datetime.now(timezone.utc),
        )

    def cancelled(self):
        return replace(self, status="CANCELLED")
