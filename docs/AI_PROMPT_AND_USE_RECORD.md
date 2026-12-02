# AI Prompt and Use Record

This record documents how AI assistance was used to decompose, implement, review, and verify this bounded appointment booking assessment. No credentials, tokens, or sensitive data were included in any prompt or record.

---

## Summary of AI-Assisted Activities

### 1. Problem Decomposition & Scope Alignment
- **Prompt Summary:**
  > "Decompose the AI-Assisted Engineering Assessment (Appointment Booking) into a minimal, dependency-free Python service and CLI prototype using an in-memory store, strictly adhering to all acceptance criteria and scope boundaries (no frontend, no auth, no external DB, no deployment scaffolding)."
- **AI Contribution Summary:**
  Proposed a modular Python package (`models.py`, `exceptions.py`, `validation.py`, `service.py`, `server.py`, `cli.py`) using Python 3 standard library only (`dataclasses`, `datetime`, `threading`, `http.server`, `unittest`).
- **Disposition:** **Accepted with edits.**
  - *Accepted:* Separating pure domain logic (`BookingService`) from thin transport adapters (`server.py` and `cli.py`), and avoiding external frameworks or Docker/CI deployment manifests that fall outside scope boundaries.
  - *Edited:* Kept the package at the repository root (`appointment_booking/`) rather than `src/appointment_booking/` so reviewers can run `python3 -m unittest` and `python3 -m appointment_booking` directly without `pip install` or `PYTHONPATH` configuration.
- **Files Informed:** `pyproject.toml`, `appointment_booking/__init__.py`, `appointment_booking/__main__.py`, `docs/DESIGN_SPEC.md`.

### 2. UTC Validation & Booking Invariant Design
- **Prompt Summary:**
  > "Design strict UTC timestamp parsing, positive-duration checks, half-open interval overlap logic, and clear cancellation outcomes without mutating state on invalid input."
- **AI Contribution Summary:**
  Suggested using `datetime.fromisoformat()`, checking `start < end`, using `start_a < end_b and start_b < end_a` for half-open intervals, and returning a `CancellationResult` enum (`CANCELLED`, `ALREADY_CANCELLED`, `NOT_FOUND`).
- **Disposition:** **Edited after independent review.**
  - *Review finding 1:* In Python 3.11+, `datetime.fromisoformat("2026-12-02")` silently parses a date-only string into a naive `datetime` instead of raising `ValueError`. Edited `parse_utc_timestamp()` in `appointment_booking/validation.py` to require a time delimiter (`T`/`t`) and explicit UTC offset (`utcoffset() == timedelta(0)`).
  - *Review finding 2:* Rejected the option of silently converting non-UTC offsets (e.g., `+05:30`) to UTC; instead enforced explicit UTC rejection to match the scope rule *"Keep time-zone handling to UTC and document that assumption."*
  - *Review finding 3:* Made `Appointment` a frozen dataclass (`@dataclass(frozen=True)`) so callers cannot mutate stored records outside the lock.
- **Files Informed:** `appointment_booking/validation.py`, `appointment_booking/models.py`, `appointment_booking/exceptions.py`, `docs/ASSUMPTIONS_AND_INVARIANT.md`.

### 3. Concurrency Safety & Test Verification
- **Prompt Summary:**
  > "Implement thread-safe booking and cancellation in `BookingService` and write focused unit, concurrency, HTTP, and CLI tests covering all acceptance criteria."
- **AI Contribution Summary:**
  Proposed a `threading.Lock` wrapping overlap check + insertion in `BookingService.book()` and state transition in `BookingService.cancel()`, plus a `ThreadPoolExecutor` + `threading.Barrier` contention test and `ThreadingHTTPServer` integration tests.
- **Disposition:** **Accepted with edits after test run.**
  - *Independent review & fix:* During the initial test execution under Python 3.14.7, `tests/test_http_api.py` emitted `ResourceWarning: Implicitly cleaning up <HTTPError ...>` when reading `400`/`404`/`409` responses from `urllib.request.urlopen`. Edited `_request()` in `tests/test_http_api.py` to explicitly close `HTTPError` in a `finally` block.
- **Files Informed:** `appointment_booking/service.py`, `appointment_booking/server.py`, `tests/test_booking_service.py`, `tests/test_concurrency.py`, `tests/test_http_api.py`, `tests/test_cli.py`.

---

## Independent Verification Evidence

All checks were executed locally after the final code edit:

1. **Automated Test Suite (`python3 -m unittest discover -s tests -v`):**
   - Result: **12 tests ran in 2.779s — `OK` (exit code 0, zero warnings).**
   - Covered:
     - Valid UTC bookings (`Z`, `+00:00`, aware `datetime`)
     - Same-provider overlap variants (exact, start overlap, end overlap, containment, enclosing)
     - Adjacent boundaries in forward and reverse order
     - Multi-provider independence
     - Cancellation freeing slots + `CANCELLED` / `ALREADY_CANCELLED` / `NOT_FOUND` results
     - Invalid identifiers, naive/non-UTC/malformed timestamps, zero/negative durations, duplicate IDs, and zero-mutation verification
     - 20-thread barrier contention on a single provider slot (1 succeeds, 19 raise `BookingConflictError`) and 24-thread mixed multi-provider book/cancel invariant verification
     - Live HTTP endpoint integration (`GET /health`, `POST /appointments`, `POST /appointments/{id}/cancel`, `GET /appointments`)
     - CLI demo and REPL command handling

2. **CLI End-to-End Walkthrough (`python3 -m appointment_booking demo`):**
   - Result: **Exit code 0**, demonstrating booking, overlap rejection, adjacent booking, different-provider booking, cancellation + rebooking, repeat/missing cancellation outcomes, and invalid timestamp rejection.
