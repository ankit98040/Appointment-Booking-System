"""Minimal stdlib HTTP JSON server exposing the in-memory BookingService."""

from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from .exceptions import BookingConflictError, DuplicateAppointmentError, ValidationError
from .models import CancelOutcome
from .service import BookingService

MAX_BODY_BYTES = 64 * 1024


class _BookingHTTPHandler(BaseHTTPRequestHandler):
    """HTTP request handler delegating to a shared BookingService instance."""

    server: BookingHTTPServer  # type: ignore[assignment]

    def log_message(self, format: str, *args: Any) -> None:
        """Suppress noisy stderr logs when quiet mode is enabled."""
        if not self.server.quiet:
            super().log_message(format, *args)

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status.value)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length_header = self.headers.get("Content-Length")
        if length_header is None:
            raise ValidationError("Request body is required and must be a JSON object.")
        try:
            length = int(length_header)
        except ValueError as exc:
            raise ValidationError("Invalid Content-Length header.") from exc

        if length <= 0 or length > MAX_BODY_BYTES:
            raise ValidationError("Request body must be non-empty and under 64 KiB.")

        raw_bytes = self.rfile.read(length)
        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"Malformed JSON payload: {exc}") from exc

        if not isinstance(parsed, dict):
            raise ValidationError("JSON payload must be an object.")
        return parsed

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        if path == "/health":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return

        if path == "/appointments":
            query = parse_qs(parsed.query, keep_blank_values=True)
            provider_values = query.get("provider_id")
            provider_id = provider_values[0] if provider_values else None
            include_cancelled_raw = (query.get("include_cancelled") or ["true"])[0].lower()
            if include_cancelled_raw not in {"true", "false"}:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "'include_cancelled' must be 'true' or 'false'."},
                )
                return

            try:
                appointments = self.server.booking_service.list_appointments(
                    provider_id=provider_id,
                    include_cancelled=(include_cancelled_raw == "true"),
                )
            except ValidationError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            self._send_json(
                HTTPStatus.OK,
                {"appointments": [appt.to_dict() for appt in appointments]},
            )
            return

        if path.startswith("/appointments/"):
            raw_id = unquote(path[len("/appointments/") :])
            if "/" in raw_id:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
                return
            try:
                appointment = self.server.booking_service.get_appointment(raw_id)
            except ValidationError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            if appointment is None:
                self._send_json(
                    HTTPStatus.NOT_FOUND,
                    {"error": f"Appointment '{raw_id}' was not found."},
                )
                return
            self._send_json(HTTPStatus.OK, {"appointment": appointment.to_dict()})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        if path == "/appointments":
            try:
                body = self._read_json_body()
                appointment = self.server.booking_service.book(
                    provider_id=body.get("provider_id"),  # type: ignore[arg-type]
                    client_id=body.get("client_id"),  # type: ignore[arg-type]
                    start_time=body.get("start_time"),  # type: ignore[arg-type]
                    end_time=body.get("end_time"),  # type: ignore[arg-type]
                    appointment_id=body.get("appointment_id"),
                )
            except ValidationError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            except (BookingConflictError, DuplicateAppointmentError) as exc:
                self._send_json(HTTPStatus.CONFLICT, {"error": str(exc)})
                return

            self._send_json(HTTPStatus.CREATED, {"appointment": appointment.to_dict()})
            return

        if path.startswith("/appointments/") and path.endswith("/cancel"):
            inner = path[len("/appointments/") : -len("/cancel")]
            raw_id = unquote(inner)
            if "/" in raw_id:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})
                return
            try:
                result = self.server.booking_service.cancel(raw_id)
            except ValidationError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            status_map = {
                CancelOutcome.CANCELLED: HTTPStatus.OK,
                CancelOutcome.ALREADY_CANCELLED: HTTPStatus.CONFLICT,
                CancelOutcome.NOT_FOUND: HTTPStatus.NOT_FOUND,
            }
            self._send_json(status_map[result.outcome], result.to_dict())
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})


class BookingHTTPServer(ThreadingHTTPServer):
    """Multi-threaded HTTP server bound to an in-memory BookingService."""

    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        booking_service: BookingService | None = None,
        quiet: bool = False,
    ) -> None:
        self.booking_service = booking_service or BookingService()
        self.quiet = quiet
        super().__init__(server_address, _BookingHTTPHandler)


def create_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    service: BookingService | None = None,
    quiet: bool = False,
) -> BookingHTTPServer:
    """Create a configured BookingHTTPServer instance."""
    return BookingHTTPServer((host, port), booking_service=service, quiet=quiet)
