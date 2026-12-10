"""Scheduled external status check: exits non-zero, naming only the breached checks.

Inputs come from the environment so nothing deployment-specific is tracked:
VC_STATUS_BASE_URL (public HTTPS origin) and VC_OPS_TOKEN (the operations bearer
token; its SHA-256 digest is what the server is configured with). Thresholds live
in status-thresholds.json beside this file. The token is never printed.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

THRESHOLDS = Path(__file__).with_name("status-thresholds.json")


def fetch(client: httpx.Client, path: str, token: str | None = None) -> tuple[int, dict[str, Any]]:
    """Certificate-verified HTTPS through the locked client; bounded response size."""
    headers = {"Authorization": "Bearer " + token} if token else {}
    try:
        response = client.get(path, headers=headers)
    except httpx.HTTPError:
        return 0, {}
    if response.status_code != 200 or len(response.content) > 65536:
        return response.status_code, {}
    try:
        data = response.json()
    except ValueError:
        return response.status_code, {}
    return response.status_code, data if isinstance(data, dict) else {}


def breaches(status: dict[str, Any], limits: dict[str, Any]) -> list[str]:
    found = []
    if status.get("readiness") != limits["readiness_required"]:
        found.append(f"readiness is {status.get('readiness')!r}")
    heartbeat = status.get("worker_heartbeat_age_seconds")
    if heartbeat is None or heartbeat > limits["worker_heartbeat_max_age_seconds"]:
        found.append(f"worker heartbeat age {heartbeat}")
    jobs = status.get("jobs") or {}
    if not jobs:
        found.append("queue summary unavailable")
    else:
        if jobs.get("oldest_queued_seconds", 0) > limits["queue_oldest_max_age_seconds"]:
            found.append(f"oldest queued job {jobs['oldest_queued_seconds']:.0f}s")
        if jobs.get("failed_24h", 0) > limits["failed_jobs_24h_max"]:
            found.append(f"{jobs['failed_24h']} failed jobs in 24h")
    backup = status.get("backup_age_seconds")
    if backup is None or backup > limits["backup_max_age_seconds"]:
        found.append(f"backup age {backup}")
    return found


def main() -> int:
    limits = json.loads(THRESHOLDS.read_text())
    parsed = urlsplit(os.environ.get("VC_STATUS_BASE_URL", "").rstrip("/"))
    token = os.environ.get("VC_OPS_TOKEN", "")
    if parsed.scheme != "https" or not parsed.hostname or parsed.path or not token:
        print("Status check is not configured: set VC_STATUS_BASE_URL (HTTPS origin) and VC_OPS_TOKEN")
        return 2
    problems = []
    with httpx.Client(
        base_url=f"https://{parsed.netloc}",
        timeout=float(limits["request_timeout_seconds"]),
        headers={"Accept": "application/json", "User-Agent": "vericommerce-status-check"},
        follow_redirects=False,
    ) as client:
        health_code, _ = fetch(client, "/api/healthz")
        code, status = fetch(client, "/api/ops/status", token)
    if health_code != 200:
        problems.append(f"health returned {health_code}")
    if code != 200:
        problems.append(f"operations status returned {code}")
    else:
        problems.extend(breaches(status, limits))
        summary = {key: status.get(key) for key in ("release", "readiness", "retrieval", "assistant", "jobs")}
        print(json.dumps(summary))
    for problem in problems:
        print("BREACH:", problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
