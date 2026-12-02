# Limitations and Follow-Up Risks

The following limitations and risks were identified within the bounded scope of this prototype:

1. **Volatile In-Memory State:**
   - All appointments are stored in process memory (`dict`). Process restarts clear all bookings, and running multiple server processes will not share state.
   - *Follow-up:* Introduce a transactional relational store (e.g., PostgreSQL with an exclusion constraint `EXCLUDE USING gist (provider_id WITH =, tstzrange(start_time, end_time, '[)') WITH &&) WHERE (status = 'ACTIVE')`) when persistence across restarts is needed.

2. **Unbounded History Growth in Memory:**
   - Cancelled and historical appointments are retained indefinitely in `_appointments` and `_provider_index` so `cancel()` can distinguish `ALREADY_CANCELLED` from `NOT_FOUND`.
   - *Follow-up:* Add retention/archival policies or pagination if long-lived processes accumulate high volume.

3. **Coarse-Grained Synchronization & Linear Provider Scan:**
   - `BookingService` uses a single `threading.Lock` across all providers and scans a provider's appointment list linearly (`O(N)` per provider).
   - *Follow-up:* For high throughput across many providers, shard locks per `provider_id` and maintain an interval tree or sorted boundary index (`bisect`) per provider.

4. **Strict UTC Rejection vs. Offset Normalization:**
   - Requests containing non-UTC ISO-8601 offsets (such as `+05:30`) are rejected rather than converted to UTC.
   - *Follow-up:* Confirm API consumer expectations; if client-local offsets must be accepted at the edge, normalize them explicitly to UTC at the API boundary while keeping core storage strictly UTC.

5. **Single-Operation Idempotency & Missing Client Conflict Rules:**
   - Retrying a `POST /appointments` request without an explicit `appointment_id` creates a new booking (or returns `409 Conflict` if the slot overlaps). Client-side idempotency keys are not implemented.
   - Overlapping appointments for the same `client_id` across *different* providers are permitted because the invariant is scoped strictly to provider availability.

6. **Localhost HTTP Prototype Hardening:**
   - The stdlib `ThreadingHTTPServer` intentionally omits TLS, authentication, rate limiting, and request timeouts beyond basic payload size limits (`64 KiB`), per scope boundaries. Do not expose it directly to untrusted networks without a reverse proxy and auth layer.
