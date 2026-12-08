from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from enum import StrEnum
from zoneinfo import ZoneInfo

SGT = ZoneInfo("Asia/Singapore")
SERVICE = "CDC counter eAppointment (BTT-only eligibility not independently verified)"

class Status(StrEnum):
    AVAILABLE = "AVAILABLE"
    NO_AVAILABILITY = "NO_AVAILABILITY"
    PARTIAL_CHECK = "PARTIAL_CHECK"
    CHECK_FAILED = "CHECK_FAILED"

class CheckError(Exception):
    def __init__(self, category: str, message: str, transient: bool = False):
        super().__init__(message)
        self.category, self.transient = category, transient

@dataclass(frozen=True, order=True)
class Slot:
    starts_at: datetime
    appointment_type: str
    booking_url: str
    checked_at: datetime

    def __post_init__(self):
        if self.starts_at.tzinfo is None or self.checked_at.tzinfo is None:
            raise ValueError("Slot timestamps must be timezone-aware")

@dataclass
class Result:
    execution_id: str
    target_url: str
    started_at: datetime
    ended_at: datetime | None = None
    status: Status = Status.CHECK_FAILED
    verified: bool = False
    expected_window_days: int | None = None
    coverage_complete: bool = False
    inspected_dates: list[date] = field(default_factory=list)
    visited_ranges: list[list[str]] = field(default_factory=list)
    slots: list[Slot] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    email_outcome: str = "not_requested"

    def finish(self):
        self.inspected_dates = sorted(set(self.inspected_dates))
        self.slots = sorted({s.starts_at: s for s in self.slots}.values())
        if not self.verified:
            self.slots = []
        self.status = (Status.AVAILABLE if self.slots else
                       Status.NO_AVAILABILITY if self.verified and self.coverage_complete and not self.errors else
                       Status.PARTIAL_CHECK if self.inspected_dates else Status.CHECK_FAILED)
        if self.slots and not self.coverage_complete:
            self.warnings.append("Incomplete coverage; earliest confirmed slot may not be earliest across the calendar.")
        self.ended_at = datetime.now(SGT)
        return self

    def to_dict(self):
        d = asdict(self)
        d.update(number_of_dates_inspected=len(self.inspected_dates),
                 first_date_inspected=self.inspected_dates[0] if self.inspected_dates else None,
                 last_date_inspected=self.inspected_dates[-1] if self.inspected_dates else None,
                 number_of_confirmed_slots=len(self.slots),
                 duration_seconds=((self.ended_at or datetime.now(SGT)) - self.started_at).total_seconds())
        return d
