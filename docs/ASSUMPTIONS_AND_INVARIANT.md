# Assumptions and Booking Invariant

## Booking Invariant

Every appointment represents a half-open UTC time interval $[start\_time, end\_time)$ where:

1. **Positive Duration:** $start\_time < end\_time$ strictly. Zero-length ($start\_time = end\_time$) and negative-duration ($start\_time > end\_time$) intervals are invalid.
2. **Half-Open Overlap Rule:** Two intervals $[s_1, e_1)$ and $[s_2, e_2)$ overlap if and only if:
   $$s_1 < e_2 \land s_2 < e_1$$
3. **Provider Mutual Exclusion (Safety Invariant):** At every observable point in time, for any given `provider_id`, no two stored appointments with `status == ACTIVE` overlap under the half-open overlap rule.
4. **Atomic Check-and-Write:** Overlap checking and insertion execute within the same `threading.Lock` critical section so concurrent requests cannot race past validation.

---

## Key Behavioral Assumptions

1. **Strict UTC Enforcement:**
   - All timestamps must be explicit UTC (`Z`, `+00:00`, `-00:00`, or a Python `datetime` whose `utcoffset() == timedelta(0)`).
   - Naive timestamps (no timezone), date-only strings (e.g., `2026-12-02`), and non-UTC offsets (e.g., `+05:30`) are rejected with `ValidationError` rather than guessed or implicitly shifted.
2. **Required Identifiers:**
   - Booking requires non-empty `provider_id` and `client_id` strings (leading/trailing whitespace is trimmed).
   - Cancellation and retrieval require a non-empty `appointment_id`.
   - If an optional `appointment_id` is supplied to `book()`, it must be non-empty and unique across all stored appointments (active or cancelled).
3. **Provider-Scoped Conflicts Only:**
   - Double-booking is prevented per `provider_id`. Different providers may hold overlapping slots, and a single `client_id` is not restricted from booking overlapping slots with different providers.
4. **Adjacency:**
   - Because intervals are half-open $[start, end)$, an appointment ending at `11:00:00Z` and another starting at `11:00:00Z` for the same provider are adjacent and allowed.
5. **Cancellation Semantics:**
   - Cancelling an `ACTIVE` appointment transitions it to `CANCELLED` (preserving its audit record) and immediately frees its time interval for new bookings.
   - Cancelling an already-cancelled appointment returns `ALREADY_CANCELLED` (`HTTP 409`); cancelling an unknown ID returns `NOT_FOUND` (`HTTP 404`).
6. **Zero-Mutation on Error:**
   - Any rejected request (`ValidationError`, `BookingConflictError`, `DuplicateAppointmentError`) leaves the in-memory store completely unchanged.
