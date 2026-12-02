"""Data models for appointments and cancellation results."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def format_utc_iso(dt: datetime) -> str:
    """Format a UTC datetime as an ISO-8601 string with a trailing 'Z'."""
    utc_dt = dt.astimezone(timezone.utc)
    if utc_dt.microsecond == 0:
        return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return utc_dt.isoformat().replace("+00:00", "Z")


class AppointmentStatus(str, Enum):
    """Lifecycle states of an appointment."""

    ACTIVE = "ACTIVE"
    CANCELLED = "CANCELLED"


class CancelOutcome(str, Enum):
    """Explicit outcomes returned when cancelling an appointment."""

    CANCELLED = "CANCELLED"
    ALREADY_CANCELLED = "ALREADY_CANCELLED"
    NOT_FOUND = "NOT_FOUND"


@dataclass(frozen=True)
class Appointment:
    """Immutable representation of a scheduled appointment in UTC."""

    appointment_id: str
    provider_id: str
    client_id: str
    start_time: datetime
    end_time: datetime
    status: AppointmentStatus
    created_at: datetime
    cancelled_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize the appointment into a JSON-friendly dictionary."""
        return {
            "appointment_id": self.appointment_id,
            "provider_id": self.provider_id,
            "client_id": self.client_id,
            "start_time": format_utc_iso(self.start_time),
            "end_time": format_utc_iso(self.end_time),
            "status": self.status.value,
            "created_at": format_utc_iso(self.created_at),
            "cancelled_at": format_utc_iso(self.cancelled_at) if self.cancelled_at else None,
        }


@dataclass(frozen=True)
class CancellationResult:
    """Structured outcome returned by BookingService.cancel."""

    outcome: CancelOutcome
    appointment_id: str
    appointment: Appointment | None
    message: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize the cancellation result into a JSON-friendly dictionary."""
        return {
            "outcome": self.outcome.value,
            "appointment_id": self.appointment_id,
            "appointment": self.appointment.to_dict() if self.appointment else None,
            "message": self.message,
        }
