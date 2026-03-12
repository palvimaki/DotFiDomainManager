"""
Worker entrypoint.

Runs reconcile_acquisitions once per invocation.
Designed for systemd oneshot + timer (every 10 minutes).

Why oneshot over a long-running loop:
  - Systemd restart policy handles crashes cleanly
  - No state leaks between runs
  - Easy to observe: each run is a distinct unit in journalctl
  - Timer interval is tunable in the .timer file without code changes

Usage:
  python -m src.jobs.worker          # manual run
  systemctl start dotfi-worker       # oneshot via systemd
"""
import logging

from src.jobs.reconcile_acquisitions import run


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    run()


if __name__ == "__main__":
    main()
