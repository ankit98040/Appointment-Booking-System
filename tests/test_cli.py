"""Tests for CLI demo and interactive REPL command processor."""

from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout

from appointment_booking import BookingService
from appointment_booking.cli import process_repl_command, run_demo


class CLITests(unittest.TestCase):
    def test_demo_runs_successfully(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = run_demo()
        self.assertEqual(code, 0)
        output = buf.getvalue()
        self.assertIn("Booked valid appointment", output)
        self.assertIn("Rejected overlapping booking", output)
        self.assertIn("Booked adjacent appointment", output)

    def test_repl_commands(self) -> None:
        service = BookingService()

        cont, out = process_repl_command(
            "book dr-smith c1 2026-12-02T10:00:00Z 2026-12-02T11:00:00Z a1",
            service,
        )
        self.assertTrue(cont)
        self.assertEqual(json.loads(out)["appointment_id"], "a1")

        cont, out = process_repl_command(
            "book dr-smith c2 2026-12-02T10:30:00Z 2026-12-02T11:30:00Z",
            service,
        )
        self.assertTrue(cont)
        self.assertIn("Rejected (BookingConflictError)", out)

        cont, out = process_repl_command("cancel a1", service)
        self.assertTrue(cont)
        self.assertEqual(json.loads(out)["outcome"], "CANCELLED")

        cont, out = process_repl_command("list dr-smith --active-only", service)
        self.assertTrue(cont)
        self.assertEqual(json.loads(out), [])

        cont, out = process_repl_command("quit", service)
        self.assertFalse(cont)


if __name__ == "__main__":
    unittest.main()
