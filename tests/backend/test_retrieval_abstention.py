"""Answer-or-abstain behaviour on development questions, with the real pinned CPU model."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

CASES = json.loads((Path(__file__).resolve().parent / "data/abstention-dev.json").read_text(encoding="utf-8"))


def dense_engine(settings: Any) -> Any:
    from vericommerce_core.retrieval import RetrievalEngine
    from vericommerce_core.settings import Settings

    cache = os.environ.get("VC_TEST_EMBEDDING_CACHE_DIR")
    if not cache:
        pytest.skip("Actual dense test requires an explicitly prewarmed VC_TEST_EMBEDDING_CACHE_DIR")
    example = Path(__file__).resolve().parents[2] / "backend/.env.example"
    engine = RetrievalEngine(
        Settings(
            _env_file=example,
            database_url=settings.database_url,
            allowed_origins=settings.allowed_origins,
            account_email_required=False,
            mfa_required_privileged=False,
            embedding_enabled=True,
            embedding_download_allowed=False,
            embedding_cache_dir=Path(cache),
            policy_path=settings.policy_path,
        )
    )
    engine.load()
    assert engine.model is not None, engine.status()
    return engine


def test_development_questions_answer_or_abstain_as_documented(client: Any, settings: Any) -> None:
    from vericommerce_core.database import transaction
    from vericommerce_core.models import SearchInput

    engine = dense_engine(settings)
    tenant_id = client.get("/api/session").json()["tenant_id"]
    wrong: list[str] = []
    with transaction(settings, tenant_id) as db:
        for expected_abstain, questions in ((False, CASES["supported"]), (True, CASES["unsupported"])):
            for question in questions:
                result = engine.answer(db, tenant_id, SearchInput(query=question))
                assert result["retrieval"]["method"] == "hybrid_rrf", result["retrieval"]
                correct = result["abstained"] is expected_abstain
                # Recorded misses must still miss: a fixed one means the record (and counts) need updating.
                if correct == (question in CASES["known_misses"]):
                    wrong.append(question)
    assert not wrong, wrong


def test_weak_terms_still_count_when_they_are_the_whole_question(settings: Any) -> None:
    from vericommerce_core.retrieval import RetrievalEngine

    engine = RetrievalEngine(settings)
    assert set(engine.terms("Which Bluetooth version is documented?", [])) == {"bluetooth", "version"}
    assert set(engine.terms("What documentation is provided?", [])) == {"documentation", "provided"}


def test_product_type_scoping_uses_only_the_head_noun() -> None:
    from vericommerce_core.repository import product_type_words

    assert product_type_words({"subtitle": "Over-ear headphones · Chalk"}) == {"headphones"}
    assert product_type_words({"subtitle": "Table lamp · Brushed silver", "product_type": "Lighting"}) == {
        "lamp",
        "lighting",
    }
    assert product_type_words({"name": "No subtitle"}) == set()
