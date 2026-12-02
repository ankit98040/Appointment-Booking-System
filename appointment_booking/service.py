"""Thread-safe in-memory appointment booking and cancellation service."""

from __future__ import annotations

import threading
import uuid
from dataclasses import replace
from datetime import datetime, timezone

from .exceptions import BookingConflictError, DuplicateAppointmentError
from .models import Appointment, AppointmentStatus, CancelOutcome, CancellationResult, format_utc_iso
from .validation import intervals_overlap, validate_identifier, validate_interval


class BookingService:
    """In-memory scheduling service enforcing conflict-free active bookings per provider."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._appointments: dict[str, Appointment] = {}
        self._provider_index: dict[str, list[str]] = {}

    def book(
        self,
        provider_id: str,
        client_id: str,
        start_time: str | datetime,
        end_time: str | datetime,
        appointment_id: str | None = None,
    ) -> Appointment:
        """Book a positive-duration UTC appointment if no active provider conflict exists."""
        clean_provider = validate_identifier(provider_id, "provider_id")
        clean_client = validate_identifier(client_id, "client_id")
        clean_appt_id = (
            validate_identifier(appointment_id, "appointment_id")
            if appointment_id is not None
            else None
        )
        start, end = validate_interval(start_time, end_time)

        with self._lock:
            resolved_id = clean_appt_id or str(uuid.uuid4())
            if resolved_id in self._appointments:
                raise DuplicateAppointmentError(
                    f"Appointment ID '{resolved_id}' already exists."
                )

            for existing_id in self._provider_index.get(clean_provider, ()):
                existing = self._appointments[existing_id]
                if existing.status is not AppointmentStatus.ACTIVE:
                    continue
                if intervals_overlap(start, end, existing.start_time, existing.end_time):
                    raise BookingConflictError(
                        (
                            f"Provider '{clean_provider}' already has an active appointment "
                            f"'{existing.appointment_id}' from {format_utc_iso(existing.start_time)} "
                            f"to {format_utc_iso(existing.end_time)}."
                        ),
                        conflicting_appointment_id=existing.appointment_id,
                    )

            appointment = Appointment(
                appointment_id=resolved_id,
                provider_id=clean_provider,
                client_id=clean_client,
                start_time=start,
                end_time=end,
                status=AppointmentStatus.ACTIVE,
                created_at=datetime.now(timezone.utc),
            )
            self._appointments[resolved_id] = appointment
            self._provider_index.setdefault(clean_provider, []).append(resolved_id)
            return appointment

    def cancel(self, appointment_id: str) -> CancellationResult:
        """Cancel an active appointment so its interval no longer blocks new bookings."""
        clean_appt_id = validate_identifier(appointment_id, "appointment_id")

        with self._lock:
            existing = self._appointments.get(clean_appt_id)
            if existing is None:
                return CancellationResult(
                    outcome=CancelOutcome.NOT_FOUND,
                    appointment_id=clean_appt_id,
                    appointment=None,
                    message=f"Appointment '{clean_appt_id}' was not found.",
                )

            if existing.status is AppointmentStatus.CANCELLED:
                return CancellationResult(
                    outcome=CancelOutcome.ALREADY_CANCELLED,
                    appointment_id=clean_appt_id,
                    appointment=existing,
                    message=f"Appointment '{clean_appt_id}' is already cancelled.",
                )

            updated = replace(
                existing,
                status=AppointmentStatus.CANCELLED,
                cancelled_at=datetime.now(timezone.utc),
            )
            self._appointments[clean_appt_id] = updated
            return CancellationResult(
                outcome=CancelOutcome.CANCELLED,
                appointment_id=clean_appt_id,
                appointment=updated,
                message=f"Appointment '{clean_appt_id}' has been cancelled.",
            )

    def get_appointment(self, appointment_id: str) -> Appointment | None:
        """Fetch a single appointment by ID, or None if not found."""
        clean_appt_id = validate_identifier(appointment_id, "appointment_id")
        with self._lock:
            return self._appointments.get(clean_appt_id)

    def list_appointments(
        self,
        provider_id: str | None = None,
        include_cancelled: bool = True,
    ) -> list[Appointment]:
        """List stored appointments, optionally filtered by provider and cancellation state."""
        clean_provider = (
            validate_identifier(provider_id, "provider_id")
            if provider_id is not None
            else None
        )

        with self._lock:
            if clean_provider is not None:
                ids = self._provider_index.get(clean_provider, ())
                items = [self._appointments[appt_id] for appt_id in ids]
            else:
                items = list(self._appointments.values())

            if not include_cancelled:
                items = [item for item in items if item.status is AppointmentStatus.ACTIVE]

            items.sort(key=lambda item: (item.start_time, item.created_at, item.appointment_id))
            return items
