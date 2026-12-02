"""Focused concurrency tests verifying thread-safe booking invariants."""

from __future__ import annotations

import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

from appointment_booking import BookingConflictError, BookingService, CancelOutcome
from appointment_booking.validation import intervals_overlap


class BookingConcurrencyTests(unittest.TestCase):
    def test_concurrent_same_provider_same_slot_allows_only_one_booking(self) -> None:
        service = BookingService()
        workers = 20
        barrier = threading.Barrier(workers)
        successes = []
        conflicts = []
        unexpected = []

        def attempt(idx: int) -> None:
            barrier.wait(timeout=5)
            try:
                appt = service.book(
                    provider_id="dr-smith",
                    client_id=f"client-{idx}",
                    start_time="2026-12-02T10:00:00Z",
                    end_time="2026-12-02T11:00:00Z",
                )
                successes.append(appt)
            except BookingConflictError as exc:
                conflicts.append(exc)
            except Exception as exc:  # pragma: no cover
                unexpected.append(exc)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(attempt, i) for i in range(workers)]
            for future in futures:
                future.result()

        self.assertEqual(unexpected, [])
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(conflicts), workers - 1)
        self.assertEqual(len(service.list_appointments(include_cancelled=False)), 1)

    def test_concurrent_multi_provider_and_cancel_maintains_no_overlap_invariant(self) -> None:
        service = BookingService()
        providers = ["dr-a", "dr-b", "dr-c"]
        slots = [
            ("2026-12-02T09:00:00Z", "2026-12-02T10:00:00Z"),
            ("2026-12-02T09:30:00Z", "2026-12-02T10:30:00Z"),
            ("2026-12-02T10:00:00Z", "2026-12-02T11:00:00Z"),
        ]
        workers = 24
        barrier = threading.Barrier(workers)

        def worker(idx: int) -> None:
            barrier.wait(timeout=5)
            provider = providers[idx % len(providers)]
            start, end = slots[idx % len(slots)]
            try:
                appt = service.book(provider, f"client-{idx}", start, end)
                if idx % 4 == 0:
                    res = service.cancel(appt.appointment_id)
                    self.assertIn(res.outcome, {CancelOutcome.CANCELLED, CancelOutcome.ALREADY_CANCELLED})
            except BookingConflictError:
                pass

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(worker, i) for i in range(workers)]
            for future in futures:
                future.result()

        # Verify invariant: no two active appointments for the same provider overlap
        for provider in providers:
            active = service.list_appointments(provider_id=provider, include_cancelled=False)
            for i in range(len(active)):
                for j in range(i + 1, len(active)):
                    self.assertFalse(
                        intervals_overlap(
                            active[i].start_time,
                            active[i].end_time,
                            active[j].start_time,
                            active[j].end_time,
                        ),
                        f"Overlap detected for {provider}: {active[i]} vs {active[j]}",
                    )


if __name__ == "__main__":
    unittest.main()
