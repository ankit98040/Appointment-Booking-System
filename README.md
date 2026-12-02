# Appointment Booking Assessment (Conflict-Safe UTC Service)

A bounded, zero-dependency Python 3 implementation of a conflict-safe appointment booking and cancellation service backed by a thread-safe in-memory store.

---

## Project Structure & Deliverables

```text
appointment-booking-assessment/
├── README.md                              # Setup, step-by-step execution guide, and test commands
├── pyproject.toml                         # Project metadata and pytest configuration
├── appointment_booking/
│   ├── __init__.py                        # Public Python API exports
│   ├── __main__.py                        # `python3 -m appointment_booking` entrypoint
│   ├── exceptions.py                      # ValidationError, BookingConflictError, DuplicateAppointmentError
│   ├── models.py                          # Immutable Appointment, AppointmentStatus, CancellationResult
│   ├── validation.py                      # Strict UTC timestamp parsing & half-open overlap logic
│   ├── service.py                         # Thread-safe in-memory BookingService
│   ├── server.py                          # Multi-threaded stdlib HTTP JSON API server
│   └── cli.py                             # `demo`, `repl`, and `serve` CLI commands
├── tests/
│   ├── __init__.py
│   ├── test_booking_service.py            # Core booking, overlap, adjacency, cancel, validation tests
│   ├── test_concurrency.py                # Barrier-synchronized multi-thread contention tests
│   ├── test_http_api.py                   # End-to-end HTTP server integration tests
│   └── test_cli.py                        # CLI demo & REPL command tests
└── docs/
    ├── DESIGN_SPEC.md                     # Service boundary, data/API design, concurrency & tradeoffs
    ├── ASSUMPTIONS_AND_INVARIANT.md       # Explicit assumptions and formal booking invariant
    ├── AI_PROMPT_AND_USE_RECORD.md        # AI prompts, review decisions, and verification evidence
    └── LIMITATIONS_AND_RISKS.md           # Scoped limitations and follow-up risks
```

---

## Prerequisites

- **Python 3.10+** (verified on Python 3.14.7)
- **No third-party packages required** — uses only the Python standard library (`unittest`, `http.server`, `threading`, `dataclasses`, `datetime`, `json`, `argparse`).
- *(Optional)* `curl` and `jq` (or `python3 -m json.tool`) if you want to exercise the HTTP server from a terminal.

---

## Step-by-Step Execution Guide

### Step 1: Enter the Assessment Directory

```bash
cd ~/Desktop/appointment-booking-assessment
python3 --version
```

---

### Step 2: Run the Automated Test Suite

Run all unit, concurrency, HTTP integration, and CLI tests using Python's built-in `unittest` runner:

```bash
python3 -m unittest discover -s tests -v
```

*(If you have `pytest` installed, you can also run `pytest` directly from this folder.)*

You can also run individual test modules:

```bash
python3 -m unittest tests.test_booking_service -v
python3 -m unittest tests.test_concurrency -v
python3 -m unittest tests.test_http_api -v
python3 -m unittest tests.test_cli -v
```

---

### Step 3: Run the Deterministic End-to-End Demo

Run the built-in demonstration script to see every acceptance criterion exercised in sequence:

```bash
python3 -m appointment_booking demo
```

This prints step-by-step verification of:
1. Booking a valid UTC slot (`10:00Z`–`11:00Z`) for `dr-smith`
2. Rejecting an overlapping request (`10:30Z`–`11:30Z`) for `dr-smith`
3. Allowing an adjacent slot (`11:00Z`–`12:00Z`) for `dr-smith`
4. Allowing the same slot (`10:00Z`–`11:00Z`) for a different provider (`dr-patel`)
5. Cancelling the first booking and immediately re-booking `10:00Z`–`11:00Z`
6. Returning clear outcomes for re-cancelling (`ALREADY_CANCELLED`) and unknown IDs (`NOT_FOUND`)
7. Rejecting naive/invalid timestamps without mutating active bookings

---

### Step 4: Run the Interactive Command-Line Prototype (`repl`)

Start an interactive in-memory session:

```bash
python3 -m appointment_booking repl
```

Try the following commands inside the `booking>` prompt:

```text
booking> book dr-smith client-1 2026-12-02T10:00:00Z 2026-12-02T11:00:00Z appt-1
booking> book dr-smith client-2 2026-12-02T10:30:00Z 2026-12-02T11:30:00Z
booking> book dr-smith client-3 2026-12-02T11:00:00Z 2026-12-02T12:00:00Z appt-2
booking> book dr-patel client-4 2026-12-02T10:00:00Z 2026-12-02T11:00:00Z appt-3
booking> cancel appt-1
booking> cancel appt-1
booking> cancel missing-id
booking> book dr-smith client-5 2026-12-02T10:00:00Z 2026-12-02T11:00:00Z appt-4
booking> list dr-smith --active-only
booking> quit
```

---

### Step 5: Run and Test the In-Memory HTTP JSON Service (`serve`)

#### 5.1 Start the Server (Terminal 1)

```bash
python3 -m appointment_booking serve --host 127.0.0.1 --port 8080
```

Expected output:

```text
Appointment Booking HTTP service listening on http://127.0.0.1:8080 (Ctrl+C to stop)
```

*(Press `Ctrl+C` when finished to stop the server.)*

#### 5.2 Exercise the API (Terminal 2)

1. **Health check:**

   ```bash
   curl -s http://127.0.0.1:8080/health
   ```

2. **Book a valid UTC appointment (`201 Created`):**

   ```bash
   curl -i -s -X POST http://127.0.0.1:8080/appointments \
     -H "Content-Type: application/json" \
     -d '{
       "appointment_id": "appt-100",
       "provider_id": "dr-smith",
       "client_id": "client-1",
       "start_time": "2026-12-02T10:00:00Z",
       "end_time": "2026-12-02T11:00:00Z"
     }'
   ```

3. **Attempt an overlapping booking for the same provider (`409 Conflict`):**

   ```bash
   curl -i -s -X POST http://127.0.0.1:8080/appointments \
     -H "Content-Type: application/json" \
     -d '{
       "provider_id": "dr-smith",
       "client_id": "client-2",
       "start_time": "2026-12-02T10:30:00Z",
       "end_time": "2026-12-02T11:30:00Z"
     }'
   ```

4. **Book an adjacent slot starting at `11:00:00Z` (`201 Created`):**

   ```bash
   curl -i -s -X POST http://127.0.0.1:8080/appointments \
     -H "Content-Type: application/json" \
     -d '{
       "provider_id": "dr-smith",
       "client_id": "client-3",
       "start_time": "2026-12-02T11:00:00Z",
       "end_time": "2026-12-02T12:00:00Z"
     }'
   ```

5. **Book the same `10:00:00Z`–`11:00:00Z` slot for a different provider (`201 Created`):**

   ```bash
   curl -i -s -X POST http://127.0.0.1:8080/appointments \
     -H "Content-Type: application/json" \
     -d '{
       "provider_id": "dr-patel",
       "client_id": "client-4",
       "start_time": "2026-12-02T10:00:00Z",
       "end_time": "2026-12-02T11:00:00Z"
     }'
   ```

6. **Cancel `appt-100` (`200 OK`), then re-cancel (`409 Conflict`), then cancel unknown (`404 Not Found`):**

   ```bash
   curl -i -s -X POST http://127.0.0.1:8080/appointments/appt-100/cancel
   curl -i -s -X POST http://127.0.0.1:8080/appointments/appt-100/cancel
   curl -i -s -X POST http://127.0.0.1:8080/appointments/does-not-exist/cancel
   ```

7. **Re-book the cancelled `10:00:00Z`–`11:00:00Z` slot (`201 Created`):**

   ```bash
   curl -i -s -X POST http://127.0.0.1:8080/appointments \
     -H "Content-Type: application/json" \
     -d '{
       "provider_id": "dr-smith",
       "client_id": "client-5",
       "start_time": "2026-12-02T10:00:00Z",
       "end_time": "2026-12-02T11:00:00Z"
     }'
   ```

8. **Reject invalid input without mutating state (`400 Bad Request`):**

   ```bash
   # Non-UTC / naive timestamp
   curl -i -s -X POST http://127.0.0.1:8080/appointments \
     -H "Content-Type: application/json" \
     -d '{"provider_id":"dr-smith","client_id":"c6","start_time":"2026-12-02T14:00:00","end_time":"2026-12-02T15:00:00Z"}'

   # Non-positive duration (end == start)
   curl -i -s -X POST http://127.0.0.1:8080/appointments \
     -H "Content-Type: application/json" \
     -d '{"provider_id":"dr-smith","client_id":"c6","start_time":"2026-12-02T14:00:00Z","end_time":"2026-12-02T14:00:00Z"}'

   # Missing provider_id
   curl -i -s -X POST http://127.0.0.1:8080/appointments \
     -H "Content-Type: application/json" \
     -d '{"provider_id":"","client_id":"c6","start_time":"2026-12-02T14:00:00Z","end_time":"2026-12-02T15:00:00Z"}'
   ```

9. **List active appointments:**

   ```bash
   curl -s "http://127.0.0.1:8080/appointments?include_cancelled=false"
   ```

---

## Acceptance Criteria Traceability

| Criterion | Implementation | Verification |
|---|---|---|
| 1. Valid positive-duration UTC booking | `BookingService.book()`, `validate_interval()` | `test_valid_booking_*` |
| 2. Same-provider overlap rejected; different providers allowed | `intervals_overlap()`, `_provider_index` | `test_same_provider_overlap_scenarios_rejected`, `test_different_providers_do_not_conflict` |
| 3. Adjacent intervals allowed | Half-open `[start, end)` check `s1 < e2 and s2 < e1` | `test_adjacent_appointments_allowed_in_both_orders` |
| 4. Cancelled slot freed; clear missing/already-cancelled outcomes | `BookingService.cancel()`, `CancelOutcome` | `test_cancel_frees_slot_and_reports_clear_outcomes` |
| 5. Invalid timestamps/durations/IDs rejected without mutation | Pre-lock validation in `validation.py` | `test_invalid_inputs_rejected_without_mutating_state` |
| 6. Focused tests + concurrency test | `tests/` + `threading.Lock` | `test_concurrency.py`, `test_http_api.py`, `test_cli.py` |
| 7. AI prompt/use record + review & verification | `docs/AI_PROMPT_AND_USE_RECORD.md` | Verified test & CLI runs documented |
