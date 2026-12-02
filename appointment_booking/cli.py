"""Command-line prototype, demo runner, and HTTP service launcher."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from typing import Sequence

from .exceptions import BookingError
from .server import create_server
from .service import BookingService


def run_demo(service: BookingService | None = None) -> int:
    """Run a deterministic end-to-end demonstration of all booking invariants."""
    svc = service or BookingService()
    print("=== Appointment Booking Service Demo (UTC, In-Memory) ===")

    appt1 = svc.book(
        provider_id="dr-smith",
        client_id="client-101",
        start_time="2026-12-02T10:00:00Z",
        end_time="2026-12-02T11:00:00Z",
    )
    print(f"1. Booked valid appointment: {appt1.appointment_id} (10:00Z-11:00Z, dr-smith)")

    try:
        svc.book(
            provider_id="dr-smith",
            client_id="client-102",
            start_time="2026-12-02T10:30:00Z",
            end_time="2026-12-02T11:30:00Z",
        )
    except BookingError as exc:
        print(f"2. Rejected overlapping booking for dr-smith: {exc}")

    appt2 = svc.book(
        provider_id="dr-smith",
        client_id="client-103",
        start_time="2026-12-02T11:00:00Z",
        end_time="2026-12-02T12:00:00Z",
    )
    print(f"3. Booked adjacent appointment: {appt2.appointment_id} (11:00Z-12:00Z, dr-smith)")

    appt3 = svc.book(
        provider_id="dr-patel",
        client_id="client-104",
        start_time="2026-12-02T10:00:00Z",
        end_time="2026-12-02T11:00:00Z",
    )
    print(f"4. Booked same slot for different provider (dr-patel): {appt3.appointment_id}")

    cancel_res = svc.cancel(appt1.appointment_id)
    print(f"5. Cancelled {appt1.appointment_id}: outcome={cancel_res.outcome.value}")

    rebooked = svc.book(
        provider_id="dr-smith",
        client_id="client-105",
        start_time="2026-12-02T10:00:00Z",
        end_time="2026-12-02T11:00:00Z",
    )
    print(f"6. Re-booked freed slot 10:00Z-11:00Z: {rebooked.appointment_id}")

    already = svc.cancel(appt1.appointment_id)
    missing = svc.cancel("non-existent-id")
    print(f"7. Re-cancel outcome={already.outcome.value}; missing cancel outcome={missing.outcome.value}")

    try:
        svc.book(
            provider_id="dr-smith",
            client_id="client-106",
            start_time="2026-12-02T12:00:00",  # missing UTC indicator
            end_time="2026-12-02T13:00:00Z",
        )
    except BookingError as exc:
        print(f"8. Rejected invalid timestamp: {exc}")

    active = svc.list_appointments(include_cancelled=False)
    print(f"\nActive appointments remaining ({len(active)}):")
    print(json.dumps([item.to_dict() for item in active], indent=2))
    return 0


def _print_repl_help() -> None:
    print(
        "Commands:\n"
        "  book <provider_id> <client_id> <start_utc> <end_utc> [appointment_id]\n"
        "  cancel <appointment_id>\n"
        "  get <appointment_id>\n"
        "  list [provider_id] [--active-only]\n"
        "  help\n"
        "  quit | exit"
    )


def process_repl_command(line: str, service: BookingService) -> tuple[bool, str]:
    """Execute one REPL command against the provided BookingService.

    Returns (should_continue, output_text).
    """
    stripped = line.strip()
    if not stripped:
        return True, ""

    try:
        parts = shlex.split(stripped)
    except ValueError as exc:
        return True, f"Parse error: {exc}"

    cmd = parts[0].lower()
    args = parts[1:]

    if cmd in {"quit", "exit"}:
        return False, "Bye."
    if cmd == "help":
        return True, (
            "Commands: book <provider_id> <client_id> <start_utc> <end_utc> [appointment_id] | "
            "cancel <appointment_id> | get <appointment_id> | list [provider_id] [--active-only] | quit"
        )

    try:
        if cmd == "book":
            if len(args) not in {4, 5}:
                return True, "Usage: book <provider_id> <client_id> <start_utc> <end_utc> [appointment_id]"
            appt = service.book(
                provider_id=args[0],
                client_id=args[1],
                start_time=args[2],
                end_time=args[3],
                appointment_id=args[4] if len(args) == 5 else None,
            )
            return True, json.dumps(appt.to_dict(), indent=2)

        if cmd == "cancel":
            if len(args) != 1:
                return True, "Usage: cancel <appointment_id>"
            res = service.cancel(args[0])
            return True, json.dumps(res.to_dict(), indent=2)

        if cmd == "get":
            if len(args) != 1:
                return True, "Usage: get <appointment_id>"
            appt = service.get_appointment(args[0])
            if appt is None:
                return True, json.dumps({"error": f"Appointment '{args[0]}' was not found."})
            return True, json.dumps(appt.to_dict(), indent=2)

        if cmd == "list":
            active_only = "--active-only" in args
            positional = [arg for arg in args if arg != "--active-only"]
            if len(positional) > 1:
                return True, "Usage: list [provider_id] [--active-only]"
            provider = positional[0] if positional else None
            appts = service.list_appointments(
                provider_id=provider,
                include_cancelled=not active_only,
            )
            return True, json.dumps([item.to_dict() for item in appts], indent=2)

        return True, f"Unknown command '{cmd}'. Type 'help' for available commands."
    except BookingError as exc:
        return True, f"Rejected ({type(exc).__name__}): {exc}"


def run_repl(service: BookingService | None = None) -> int:
    """Run an interactive in-memory CLI session."""
    svc = service or BookingService()
    print("Appointment Booking Interactive CLI (in-memory, UTC). Type 'help' or 'quit'.")
    _print_repl_help()
    while True:
        try:
            line = input("booking> ")
        except EOFError:
            print()
            break
        should_continue, output = process_repl_command(line, svc)
        if output:
            print(output)
        if not should_continue:
            break
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="appointment_booking",
        description="Conflict-safe UTC appointment booking and cancellation prototype.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve_parser = subparsers.add_parser("serve", help="Start the in-memory HTTP JSON service.")
    serve_parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    serve_parser.add_argument("--port", type=int, default=8080, help="Port to listen on (default: 8080)")

    subparsers.add_parser("demo", help="Run a deterministic demonstration of all booking rules.")
    subparsers.add_parser("repl", help="Start an interactive CLI session backed by an in-memory store.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "demo":
        return run_demo()
    if args.command == "repl":
        return run_repl()
    if args.command == "serve":
        server = create_server(host=args.host, port=args.port)
        host, port = server.server_address
        print(f"Appointment Booking HTTP service listening on http://{host}:{port} (Ctrl+C to stop)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down...")
        finally:
            server.server_close()
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
