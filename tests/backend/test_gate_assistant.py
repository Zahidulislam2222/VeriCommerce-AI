"""Resumption gate G14 (backend): off switch, dedicated answer quota and bounded feedback."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import expect  # noqa: E402

QUESTION = {"query": "battery life", "product_id": "forma-one"}


def workspace(settings: Any, address: str, **updates: Any) -> TestClient:
    from vericommerce_core.main import create_app

    client = TestClient(
        create_app(settings.model_copy(update=updates)),
        base_url="https://testserver",
        client=(address, 50000),
    )
    client.headers["Origin"] = "https://testserver"
    client.__enter__()
    expect(client.post("/api/session", json={}).status_code == 200, "workspace session")
    return client


def test_switched_off_assistant_refuses_answers_but_search_still_works(settings: Any) -> None:
    client = workspace(settings, "gate-assistant-off", assistant_enabled=False)
    try:
        answer = client.post("/api/answers", json=QUESTION)
        search = client.post("/api/search", json=QUESTION)
        ready = client.get("/api/readyz").json()
    finally:
        client.__exit__(None, None, None)
    expect(answer.status_code == 503, "answers refused while switched off")
    expect(search.status_code == 200, "search keeps working")
    expect(ready["assistant"] == "disabled", "readiness reports the switch")


def test_answer_quota_is_dedicated_and_returns_retry_after(settings: Any) -> None:
    client = workspace(settings, "gate-assistant-quota", answer_requests_per_minute=2)
    try:
        codes = [client.post("/api/answers", json=QUESTION).status_code for _ in range(3)]
        limited = client.post("/api/answers", json=QUESTION)
        search = client.post("/api/search", json=QUESTION)
    finally:
        client.__exit__(None, None, None)
    expect(codes[:2] == [200, 200] and codes[2] == 429, f"quota enforced: {codes}")
    expect(limited.headers.get("retry-after") == "60", "429 says when to retry")
    expect(search.status_code == 200, "search is not consumed by the answer quota")


def test_feedback_is_digest_only_validated_and_bounded(settings: Any) -> None:
    client = workspace(settings, "gate-assistant-feedback", feedback_max_per_tenant=10)
    digest = hashlib.sha256(b"shown answer").hexdigest()
    good = {"rating": 1, "reason": "helpful", "answer_sha256": digest, "method": "extractive_quotation"}
    try:
        first = client.post("/api/answers/feedback", json=good)
        text = client.post("/api/answers/feedback", json={**good, "question": "private text"})
        rating = client.post("/api/answers/feedback", json={**good, "rating": 5})
        codes = [client.post("/api/answers/feedback", json=good).status_code for _ in range(10)]
    finally:
        client.__exit__(None, None, None)
    expect(first.status_code == 201, "feedback recorded")
    expect(text.status_code == 422 and rating.status_code == 422, "no free text, closed rating set")
    expect(codes.count(201) == 9 and codes[-1] == 429, f"per-workspace cap enforced: {codes}")
