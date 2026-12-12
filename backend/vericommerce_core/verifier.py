"""Paid second opinion for declined questions (owner-approved 2026-12-12).

The strict word-coverage rule decides first. Only when it declines does this module ask a small
model which of a few already-scoped candidate passages directly answers the question. The model
may only pick passage labels; the answer stays the passages' own words with their citations.
Every failure (disabled, a cap reached, timeout, bad output or configuration) leaves the strict
decision in place.

Spending is bounded three ways: checks per day, reported cost per day, and the size of each
request (characters per passage and passages per check). One workspace may use only an hourly
share, so a single visitor cannot spend the whole day's allowance.
"""

from __future__ import annotations

import json
import logging
import math
import re
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .database import Connection
from .observability import log
from .settings import Settings

# Provider request fields the prompt file may set. Everything else, notably a fallback model
# list or streaming, would change which model is billed or how the reply arrives.
ALLOWED_REQUEST_OPTIONS = frozenset({"reasoning", "response_format", "stop"})
# A single check costs a fraction of a cent; anything above this is a provider reporting error.
MAX_REPORTED_COST_USD = 1.0


class VerifierPrompt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    system: str = Field(min_length=1, max_length=4000)
    user: str = Field(min_length=1, max_length=4000)
    passage: str = Field(min_length=1, max_length=400)
    # Provider request options, e.g. turning off hidden reasoning, which otherwise spends the
    # whole output budget and returns no answer. They can never replace the fields set in ask().
    request_options: dict[str, Any] = Field(default_factory=dict)


def prompt(settings: Settings) -> VerifierPrompt:
    """The validated prompt file; also called at startup so a broken file fails the deploy."""
    template = VerifierPrompt.model_validate_json(Path(settings.verifier_prompt_path).read_text())
    unknown = set(template.request_options) - ALLOWED_REQUEST_OPTIONS
    if unknown:
        raise ValueError("Unsupported answer-check request options: " + ", ".join(sorted(unknown)))
    # Every placeholder must be one the code fills, so formatting can never fail at request time.
    template.passage.format(label="P1", product="x", text="x")
    template.user.format(question="x", passages="x")
    return template


def reserve(db: Connection, settings: Settings) -> date | None:
    """Count one check against today's caps atomically; the day counted, or None at a cap."""
    row = db.execute(
        "INSERT INTO assistant_verifier_usage(day,checks) VALUES(current_date,1) "
        "ON CONFLICT(day) DO UPDATE SET checks=assistant_verifier_usage.checks+1 "
        "WHERE assistant_verifier_usage.checks<%s AND assistant_verifier_usage.cost_microusd<%s "
        "RETURNING day",
        (settings.verifier_daily_cap, round(settings.verifier_daily_cost_usd * 1_000_000)),
    ).fetchone()
    return row["day"] if row else None


def record_cost(db: Connection, day: date, cost_usd: float) -> None:
    """Add a reported cost to the day the check was counted on (a call may cross midnight)."""
    if not math.isfinite(cost_usd) or cost_usd < 0:
        cost_usd = 0.0
    micro = round(min(cost_usd, MAX_REPORTED_COST_USD) * 1_000_000)
    db.execute(
        "UPDATE assistant_verifier_usage SET cost_microusd=cost_microusd+%s WHERE day=%s", (micro, day)
    )


def usage(db: Connection) -> dict[str, Any]:
    row = db.execute(
        "SELECT checks,cost_microusd FROM assistant_verifier_usage WHERE day=current_date"
    ).fetchone()
    return {
        "checks_today": row["checks"] if row else 0,
        "cost_usd_today": (row["cost_microusd"] if row else 0) / 1e6,
    }


def product_name(candidate: dict[str, Any]) -> str:
    name = str(candidate.get("product_name") or "")
    subtitle = str(candidate.get("product_subtitle") or "")
    return f"{name} ({subtitle})" if subtitle else name


def build_messages(
    settings: Settings, template: VerifierPrompt, question: str, candidates: list[dict[str, Any]]
) -> list[dict[str, str]]:
    # Passages and question are data. Labels are short and local, so the model never sees or
    # echoes database identifiers, and anything it returns outside those labels is ignored. Each
    # passage names its product, so the model can tell which product a passage is about.
    limit = settings.verifier_max_passage_chars
    blocks = "\n".join(
        template.passage.format(
            label=f"P{index}",
            product=json.dumps(product_name(c), ensure_ascii=False),
            text=json.dumps(c["text"][:limit], ensure_ascii=False),
        )
        for index, c in enumerate(candidates, start=1)
    )
    return [
        {"role": "system", "content": template.system},
        {
            "role": "user",
            "content": template.user.format(
                question=json.dumps(question, ensure_ascii=False), passages=blocks
            ),
        },
    ]


def parse_pick(content: str, count: int, max_parts: int) -> list[int]:
    """Indexes (0-based) of picked candidates. The model lists each part of the question with the
    labels that answer it; a pick counts only when every part is answered, so a quotation that
    covers half of a two-part question never looks like a full answer. Anything malformed picks
    nothing."""
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return []
    parts = data.get("parts") if isinstance(data, dict) else None
    if not isinstance(parts, list) or not parts or len(parts) > max_parts:
        return []
    result: list[int] = []
    for part in parts:
        labels = part.get("answered_by") if isinstance(part, dict) else None
        if not isinstance(labels, list):
            return []
        covered = [index for index in map(label_index, labels) if index is not None and index < count]
        if not covered:
            return []
        result.extend(index for index in covered if index not in result)
    # Quote in retrieval order, whatever order the model named them in.
    return sorted(result)


def label_index(label: Any) -> int | None:
    if isinstance(label, str) and re.fullmatch(r"P[1-9][0-9]?", label):
        return int(label[1:]) - 1
    return None


def ask(settings: Settings, question: str, candidates: list[dict[str, Any]]) -> tuple[list[int], float]:
    """One bounded call; returns (picked indexes, reported cost). Never raises."""
    key, url = settings.verifier_api_key, settings.verifier_url
    if key is None or url is None or not candidates:
        return [], 0.0
    try:
        template = prompt(settings)
        body = {
            **template.request_options,
            "model": settings.verifier_model,
            "messages": build_messages(settings, template, question, candidates),
            "max_tokens": settings.verifier_max_output_tokens,
            "temperature": 0,
            "provider": {"data_collection": "deny"},
            "usage": {"include": True},
        }
        response = httpx.post(
            url,
            json=body,
            headers={"Authorization": "Bearer " + key.get_secret_value()},
            timeout=settings.verifier_timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
        choice = data["choices"][0]
        content = choice["message"]["content"] or ""
        if choice.get("finish_reason") == "length":
            # A cut-off reply never parses, so it declines; log it so a too-small budget shows.
            log(logging.WARNING, "assistant.verifier_reply_cut")
        cost = float((data.get("usage") or {}).get("cost") or 0.0)
    except (
        httpx.HTTPError,
        OSError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        RecursionError,
    ) as error:
        # ValueError covers JSON and pydantic validation errors and a broken prompt template.
        log(logging.WARNING, "assistant.verifier_unavailable", error=type(error).__name__)
        return [], 0.0
    try:
        return parse_pick(str(content), len(candidates), settings.verifier_max_question_parts), cost
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError) as error:
        # The call was made and may have been charged: keep its cost, pick nothing.
        log(logging.WARNING, "assistant.verifier_reply_unusable", error=type(error).__name__)
        return [], cost
