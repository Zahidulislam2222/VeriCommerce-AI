"""Every question term must be covered by one passage; product-type words scope the question.

Runs with the lexical engine (no model), so it checks the rules that need no vectors.
"""

from __future__ import annotations

from typing import Any

from checks import expect


def ask(client: Any, query: str, product_id: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"query": query}
    if product_id:
        body["product_id"] = product_id
    reply = client.post("/api/answers", json=body)
    expect(reply.status_code == 200, reply.text[:300])
    return dict(reply.json())


def test_a_related_passage_never_answers_a_question_about_a_missing_fact(client: Any) -> None:
    # Each shares most of its words with one passage, which still does not state the fact asked for.
    for question in (
        "How much does the 30 mL bottle cost?",
        "Can the dropper bottle be refilled?",
        "Is a USB-C power adapter included with the lamp?",
        "What is the Bluetooth range of the headphones?",
    ):
        expect(ask(client, question)["abstained"], question)


def test_a_product_type_word_scopes_the_question_like_its_name(client: Any) -> None:
    lamp = ask(client, "What power input does the lamp use?")
    expect(not lamp["abstained"], "the lamp's power passage answers")
    expect({c["product_id"] for c in lamp["citations"]} == {"arc-light"}, "only the lamp is cited")
    # Battery evidence exists, but for the headphones: the lamp scope must not borrow it.
    expect(
        ask(client, "What is the lamp's battery life?")["abstained"],
        "another product's passage never answers",
    )


def test_words_one_letter_from_a_product_word_are_not_names_or_matches(client: Any) -> None:
    """Review of 2026-12-11: one-edit matching turned real words into other words ("night" into
    "light", "tower" into "power", "cable" into "table") and answered unsupported questions."""
    for question in (
        "Can the lamp be used at night?",
        "Is the lamp tablet compatible?",
        "Is the Arc Table Light a tower lamp?",
        "Does the Forma One come with a table?",
        "Does the Forma One battery come out?",
        "What kind of battery is in the Forma One?",
    ):
        expect(ask(client, question)["abstained"], question)
    cable = ask(client, "Is a cable included?")
    expect(not cable["abstained"], "the cable question is not scoped to the table lamp")
    expect(
        {c["product_id"] for c in cable["citations"]} == {"forma-one"},
        "the headphones' cable passage answers",
    )


def test_a_variant_option_title_is_never_a_type_word(settings: Any) -> None:
    """Shopify variants carry their option title ("Black / Large") as subtitle and often option words in
    their SKU; scoping on either can exclude the right product (2026-12-10). Only an exact SKU names one."""
    from vericommerce_core.retrieval import RetrievalEngine

    rows = [
        {
            "id": "p1",
            "name": "Trail Jacket",
            "subtitle": None,
            "product_type": "Outerwear",
            "category": "Outerwear",
            "sku": None,
            "parent": None,
        },
        {
            "id": "v1",
            "name": "Trail Jacket",
            "subtitle": "Black / Large",
            "product_type": None,
            "category": "Outerwear",
            "sku": "TJ-BLK-L",
            "parent": "p1",
        },
    ]

    class Result:
        def fetchall(self) -> list[dict[str, Any]]:
            return rows

    class Database:
        def execute(self, *_: Any) -> Result:
            return Result()

    names = RetrievalEngine(settings).aliases(Database(), "tenant", {"p1", "v1"})  # type: ignore[arg-type]
    expect({"trail", "jacket", "outerwear"} <= names["p1"], "the parent is named by its name and type")
    expect(names["v1"] == set(), "a variant is named only by its exact SKU, never by option words")


def test_two_named_products_never_borrow_each_others_evidence(client: Any) -> None:
    # "lamp" names the table light and "audio" the headphones' category: the headphones' cable
    # passage must not answer a question about the lamp.
    expect(ask(client, "Does the lamp include an audio cable?")["abstained"], "two named products")


def test_word_vector_coverage_is_bounded_and_fails_towards_abstention(settings: Any) -> None:
    import threading

    import numpy as np
    from vericommerce_core.retrieval import RetrievalEngine

    class Model:
        calls = 0

        def embed(self, words: list[str]) -> Any:
            Model.calls += 1
            return [np.ones(4, dtype=np.float32) for _ in words]  # every word identical: all "close"

    engine = RetrievalEngine(
        settings.model_copy(update={"term_vector_max_words": 10, "word_vector_cache_size": 100})
    )
    engine.model = Model()
    passage = [{"passage_id": "p", "text": "alpha beta gamma"}]
    expect(
        engine.close_terms({"delta": ["delta"]}, passage) == {"p": {"delta"}}, "close vectors cover a term"
    )
    wide = [{"passage_id": "p", "text": " ".join(f"word{i}" for i in range(20))}]
    expect(engine.close_terms({"delta": ["delta"]}, wide) == {}, "over the word cap: nothing covered")
    engine.lock = threading.Lock()
    engine.lock.acquire()
    engine.settings = engine.settings.model_copy(update={"embedding_query_timeout_seconds": 0.05})
    expect(engine.close_terms({"omega": ["omega"]}, passage) == {}, "model busy: nothing covered")
    engine.lock.release()
    engine.model = None
    expect(engine.close_terms({"omega": ["omega"]}, passage) == {}, "no model: nothing covered")
