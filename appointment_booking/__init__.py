"""Public package exports for appointment_booking."""

from .exceptions import BookingConflictError, BookingError, DuplicateAppointmentError, ValidationError
from .models import Appointment, AppointmentStatus, CancelOutcome, CancellationResult
from .service import BookingService

__all__ = [
    "Appointment",
    "AppointmentStatus",
    "BookingConflictError",
    "BookingError",
    "BookingService",
    "CancelOutcome",
    "CancellationResult",
    "DuplicateAppointmentError",
    "ValidationError",
]
