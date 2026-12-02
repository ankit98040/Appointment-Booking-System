"""Integration tests for the stdlib HTTP JSON server."""

from __future__ import annotations

import json
import threading
import unittest
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from appointment_booking.server import create_server


class BookingHTTPServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = create_server(host="127.0.0.1", port=0, quiet=True)
        host, port = self.server.server_address
        self.base_url = f"http://{host}:{port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        data: bytes | None = None
        headers: dict[str, str] = {}
        if payload is not None:
            headers["Content-Type"] = "application/json"
            if isinstance(payload, str):
                data = payload.encode("utf-8")
            else:
                data = json.dumps(payload).encode("utf-8")

        req = Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=3) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            try:
                return err.code, json.loads(err.read().decode("utf-8"))
            finally:
                err.close()

    def test_http_booking_conflict_and_cancel_flow(self) -> None:
        status, health = self._request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(health, {"status": "ok"})

        status, created = self._request(
            "POST",
            "/appointments",
            {
                "provider_id": "dr-smith",
                "client_id": "c1",
                "start_time": "2026-12-02T10:00:00Z",
                "end_time": "2026-12-02T11:00:00Z",
            },
        )
        self.assertEqual(status, 201)
        appt_id = created["appointment"]["appointment_id"]

        # Overlap -> 409 Conflict
        status, conflict = self._request(
            "POST",
            "/appointments",
            {
                "provider_id": "dr-smith",
                "client_id": "c2",
                "start_time": "2026-12-02T10:30:00Z",
                "end_time": "2026-12-02T11:30:00Z",
            },
        )
        self.assertEqual(status, 409)
        self.assertIn("error", conflict)

        # Invalid JSON -> 400 Bad Request
        status, bad = self._request("POST", "/appointments", "{bad-json")
        self.assertEqual(status, 400)
        self.assertIn("error", bad)

        # Cancel -> 200 OK
        status, cancel_res = self._request("POST", f"/appointments/{appt_id}/cancel")
        self.assertEqual(status, 200)
        self.assertEqual(cancel_res["outcome"], "CANCELLED")

        # Cancel again -> 409 Conflict with ALREADY_CANCELLED
        status, cancel_again = self._request("POST", f"/appointments/{appt_id}/cancel")
        self.assertEqual(status, 409)
        self.assertEqual(cancel_again["outcome"], "ALREADY_CANCELLED")

        # Cancel missing -> 404 Not Found
        status, cancel_missing = self._request("POST", "/appointments/missing-id/cancel")
        self.assertEqual(status, 404)
        self.assertEqual(cancel_missing["outcome"], "NOT_FOUND")

        # Rebook freed slot -> 201 Created
        status, rebooked = self._request(
            "POST",
            "/appointments",
            {
                "provider_id": "dr-smith",
                "client_id": "c3",
                "start_time": "2026-12-02T10:00:00Z",
                "end_time": "2026-12-02T11:00:00Z",
            },
        )
        self.assertEqual(status, 201)
        self.assertNotEqual(rebooked["appointment"]["appointment_id"], appt_id)

        # List active only
        status, active_list = self._request("GET", "/appointments?provider_id=dr-smith&include_cancelled=false")
        self.assertEqual(status, 200)
        self.assertEqual(len(active_list["appointments"]), 1)


if __name__ == "__main__":
    unittest.main()
