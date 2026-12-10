"""The scheduled status check names every breach and passes a healthy service."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "infra/ci"))
sys.path.insert(0, str(ROOT / "tests/backend"))
from checks import expect  # noqa: E402
from status_check import breaches, main  # noqa: E402

LIMITS = json.loads((ROOT / "infra/ci/status-thresholds.json").read_text())
HEALTHY = {
    "readiness": "ready",
    "worker_heartbeat_age_seconds": 12.0,
    "jobs": {"queued": 1, "running": 0, "oldest_queued_seconds": 3.0, "failed_24h": 0},
    "backup_age_seconds": 3600.0,
}


def test_healthy_status_has_no_breaches() -> None:
    expect(breaches(HEALTHY, LIMITS) == [], "healthy service passes")


def test_each_threshold_breach_is_reported() -> None:
    cases = {
        "readiness": {**HEALTHY, "readiness": "degraded"},
        "heartbeat": {**HEALTHY, "worker_heartbeat_age_seconds": None},
        "queue": {**HEALTHY, "jobs": {**HEALTHY["jobs"], "oldest_queued_seconds": 5000.0}},
        "failed": {**HEALTHY, "jobs": {**HEALTHY["jobs"], "failed_24h": 99}},
        "backup": {**HEALTHY, "backup_age_seconds": None},
        "summary": {**HEALTHY, "jobs": None},
    }
    for name, status in cases.items():
        expect(len(breaches(status, LIMITS)) == 1, f"{name} breach reported exactly once")


def test_unconfigured_check_fails_instead_of_passing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VC_STATUS_BASE_URL", raising=False)
    monkeypatch.setenv("VC_OPS_TOKEN", "x")
    expect(main() == 2, "missing base URL fails")
    monkeypatch.setenv("VC_STATUS_BASE_URL", "http://insecure.example")
    expect(main() == 2, "non-HTTPS base URL fails")
