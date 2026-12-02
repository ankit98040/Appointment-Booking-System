"""Unit tests for BookingService covering all acceptance criteria."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from appointment_booking import (
    AppointmentStatus,
    BookingConflictError,
    BookingService,
    CancelOutcome,
    DuplicateAppointmentError,
    ValidationError,
)


class BookingServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = BookingService()

    def test_valid_booking_with_utc_z_and_plus_offset(self) -> None:
        appt = self.service.book(
            provider_id="dr-smith",
            client_id="patient-1",
            start_time="2026-12-02T10:00:00Z",
            end_time="2026-12-02T11:00:00+00:00",
        )
        self.assertTrue(appt.appointment_id)
        self.assertEqual(appt.provider_id, "dr-smith")
        self.assertEqual(appt.client_id, "patient-1")
        self.assertEqual(appt.status, AppointmentStatus.ACTIVE)
        self.assertEqual(appt.start_time, datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc))
        self.assertEqual(appt.end_time, datetime(2026, 12, 2, 11, 0, tzinfo=timezone.utc))
        self.assertIsNone(appt.cancelled_at)

    def test_valid_booking_with_aware_utc_datetimes(self) -> None:
        start = datetime(2026, 12, 2, 14, 0, tzinfo=timezone.utc)
        end = datetime(2026, 12, 2, 14, 30, tzinfo=timezone.utc)
        appt = self.service.book("dr-lee", "patient-2", start, end, appointment_id="appt-001")
        self.assertEqual(appt.appointment_id, "appt-001")
        self.assertEqual(self.service.get_appointment("appt-001"), appt)

    def test_same_provider_overlap_scenarios_rejected(self) -> None:
        self.service.book("dr-smith", "p1", "2026-12-02T10:00:00Z", "2026-12-02T11:00:00Z")

        overlapping_windows = [
            ("2026-12-02T10:00:00Z", "2026-12-02T11:00:00Z"),  # exact same
            ("2026-12-02T09:30:00Z", "2026-12-02T10:30:00Z"),  # overlaps start
            ("2026-12-02T10:30:00Z", "2026-12-02T11:30:00Z"),  # overlaps end
            ("2026-12-02T10:15:00Z", "2026-12-02T10:45:00Z"),  # contained inside
            ("2026-12-02T09:00:00Z", "2026-12-02T12:00:00Z"),  # encloses existing
        ]

        for idx, (start, end) in enumerate(overlapping_windows):
            with self.subTest(case=idx, start=start, end=end):
                with self.assertRaises(BookingConflictError):
                    self.service.book("dr-smith", f"p-{idx}", start, end)

        self.assertEqual(len(self.service.list_appointments(provider_id="dr-smith")), 1)

    def test_adjacent_appointments_allowed_in_both_orders(self) -> None:
        first = self.service.book("dr-smith", "p1", "2026-12-02T10:00:00Z", "2026-12-02T11:00:00Z")
        after = self.service.book("dr-smith", "p2", "2026-12-02T11:00:00Z", "2026-12-02T12:00:00Z")
        before = self.service.book("dr-smith", "p3", "2026-12-02T09:00:00Z", "2026-12-02T10:00:00Z")

        listed = self.service.list_appointments(provider_id="dr-smith")
        self.assertEqual([a.appointment_id for a in listed], [before.appointment_id, first.appointment_id, after.appointment_id])

    def test_different_providers_do_not_conflict(self) -> None:
        a1 = self.service.book("dr-smith", "p1", "2026-12-02T10:00:00Z", "2026-12-02T11:00:00Z")
        a2 = self.service.book("dr-patel", "p1", "2026-12-02T10:00:00Z", "2026-12-02T11:00:00Z")
        self.assertNotEqual(a1.appointment_id, a2.appointment_id)
        self.assertEqual(len(self.service.list_appointments()), 2)

    def test_cancel_frees_slot_and_reports_clear_outcomes(self) -> None:
        appt = self.service.book("dr-smith", "p1", "2026-12-02T10:00:00Z", "2026-12-02T11:00:00Z")

        cancelled = self.service.cancel(appt.appointment_id)
        self.assertEqual(cancelled.outcome, CancelOutcome.CANCELLED)
        self.assertIsNotNone(cancelled.appointment)
        assert cancelled.appointment is not None
        self.assertEqual(cancelled.appointment.status, AppointmentStatus.CANCELLED)
        self.assertIsNotNone(cancelled.appointment.cancelled_at)

        # Cancelled slot can now be booked again
        replacement = self.service.book("dr-smith", "p2", "2026-12-02T10:00:00Z", "2026-12-02T11:00:00Z")
        self.assertEqual(replacement.status, AppointmentStatus.ACTIVE)

        # Re-cancelling returns ALREADY_CANCELLED
        already = self.service.cancel(appt.appointment_id)
        self.assertEqual(already.outcome, CancelOutcome.ALREADY_CANCELLED)

        # Missing ID returns NOT_FOUND
        missing = self.service.cancel("does-not-exist")
        self.assertEqual(missing.outcome, CancelOutcome.NOT_FOUND)
        self.assertIsNone(missing.appointment)

    def test_invalid_inputs_rejected_without_mutating_state(self) -> None:
        baseline = self.service.book("dr-smith", "p1", "2026-12-02T10:00:00Z", "2026-12-02T11:00:00Z")

        invalid_book_calls = [
            ("", "p2", "2026-12-02T12:00:00Z", "2026-12-02T13:00:00Z"),  # blank provider
            ("   ", "p2", "2026-12-02T12:00:00Z", "2026-12-02T13:00:00Z"),
            (None, "p2", "2026-12-02T12:00:00Z", "2026-12-02T13:00:00Z"),
            ("dr-smith", "", "2026-12-02T12:00:00Z", "2026-12-02T13:00:00Z"),  # blank client
            ("dr-smith", None, "2026-12-02T12:00:00Z", "2026-12-02T13:00:00Z"),
            ("dr-smith", "p2", "2026-12-02T12:00:00", "2026-12-02T13:00:00Z"),  # naive timestamp
            ("dr-smith", "p2", "2026-12-02T12:00:00+05:30", "2026-12-02T13:00:00Z"),  # non-UTC offset
            ("dr-smith", "p2", "2026-12-02", "2026-12-02T13:00:00Z"),  # date-only
            ("dr-smith", "p2", "not-a-timestamp", "2026-12-02T13:00:00Z"),  # malformed
            ("dr-smith", "p2", "2026-02-30T12:00:00Z", "2026-02-30T13:00:00Z"),  # impossible calendar date
            ("dr-smith", "p2", 123456, "2026-12-02T13:00:00Z"),  # non-string
            (
                "dr-smith",
                "p2",
                datetime(2026, 12, 2, 12, 0),  # naive datetime
                datetime(2026, 12, 2, 13, 0, tzinfo=timezone.utc),
            ),
            (
                "dr-smith",
                "p2",
                datetime(2026, 12, 2, 12, 0, tzinfo=timezone(timedelta(hours=2))),
                datetime(2026, 12, 2, 13, 0, tzinfo=timezone.utc),
            ),
            ("dr-smith", "p2", "2026-12-02T12:00:00Z", "2026-12-02T12:00:00Z"),  # zero duration
            ("dr-smith", "p2", "2026-12-02T13:00:00Z", "2026-12-02T12:00:00Z"),  # negative duration
        ]

        for idx, args in enumerate(invalid_book_calls):
            with self.subTest(case=idx, args=args):
                with self.assertRaises(ValidationError):
                    self.service.book(*args)  # type: ignore[arg-type]

        with self.assertRaises(ValidationError):
            self.service.book(
                "dr-smith",
                "p2",
                "2026-12-02T12:00:00Z",
                "2026-12-02T13:00:00Z",
                appointment_id="   ",
            )

        with self.assertRaises(DuplicateAppointmentError):
            self.service.book(
                "dr-patel",
                "p2",
                "2026-12-02T12:00:00Z",
                "2026-12-02T13:00:00Z",
                appointment_id=baseline.appointment_id,
            )

        with self.assertRaises(ValidationError):
            self.service.cancel("")

        # Stored bookings must be completely unchanged
        stored = self.service.list_appointments()
        self.assertEqual(stored, [baseline])


if __name__ == "__main__":
    unittest.main()
