"""Bounded durable worker; signal-aware and restart-safe."""

from __future__ import annotations

import logging
import os
import signal
import time
from types import FrameType

from .database import check_runtime_role, transaction
from .jobs import process_one
from .observability import configure_logging, log
from .settings import get_settings


def run() -> None:
    settings = get_settings()
    configure_logging(settings, "worker")
    running = True

    def stop(_: int, __: FrameType | None) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    with transaction(settings) as db:
        check_runtime_role(db)
    heartbeat = settings.worker_heartbeat_path
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    log(logging.INFO, "worker.started")
    recorded = 0.0
    while running:
        try:
            worked = process_one(settings)
            with transaction(settings) as db:
                db.execute("DELETE FROM demo_sessions WHERE mode='demo' AND expires_at<=now()")
                # Bounded write rate: the shared liveness record is refreshed, not appended.
                if time.monotonic() - recorded >= settings.worker_heartbeat_timeout_seconds / 3:
                    db.execute(
                        "INSERT INTO ops_heartbeats(component,seen_at) VALUES('worker',now()) "
                        "ON CONFLICT(component) DO UPDATE SET seen_at=EXCLUDED.seen_at"
                    )
                    recorded = time.monotonic()
            descriptor = os.open(heartbeat, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            with os.fdopen(descriptor, "w") as stream:
                stream.write(str(time.time()))
            if not worked:
                time.sleep(settings.worker_poll_seconds)
        except Exception as exc:
            log(logging.ERROR, "worker.infrastructure_error", error_class=type(exc).__name__)
            time.sleep(settings.worker_retry_seconds)
    log(logging.INFO, "worker.stopped")


if __name__ == "__main__":
    run()
