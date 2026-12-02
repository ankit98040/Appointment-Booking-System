"""Domain exceptions for the appointment booking service."""


class BookingError(Exception):
    """Base exception for all booking domain errors."""


class ValidationError(BookingError):
    """Raised when input identifiers, UTC timestamps, or time intervals are invalid."""


class BookingConflictError(BookingError):
    """Raised when a booking overlaps an existing active appointment for the same provider."""

    def __init__(self, message: str, conflicting_appointment_id: str | None = None) -> None:
        super().__init__(message)
        self.conflicting_appointment_id = conflicting_appointment_id


class DuplicateAppointmentError(BookingError):
    """Raised when an explicitly supplied appointment_id already exists."""
