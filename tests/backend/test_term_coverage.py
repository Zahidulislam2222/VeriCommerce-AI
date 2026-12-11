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


def test_one_edit_is_a_typo_only_for_longer_words() -> None:
    from vericommerce_core.retrieval import near

    expect(near("batery", "battery") and near("verdent", "verdant") and near("cable", "cable"), "typos match")
    expect(not near("dose", "does") and not near("cost", "most"), "short words never match by one edit")
    expect(not near("charge", "changes") and not near("cable", "tables"), "two edits never match")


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


def test_a_misspelt_word_or_name_is_still_covered(client: Any) -> None:
    answer = ask(client, "What is the batery life of the Forma One?")
    expect(not answer["abstained"], "a one-letter typo of a passage word is covered")
    expect(
        {c["product_id"] for c in answer["citations"]} == {"forma-one"},
        "the cited passage is the battery one",
    )


def test_a_variant_option_title_is_never_a_type_word(settings: Any) -> None:
    """Shopify variants carry their option title ("Black / Large") as subtitle; scoping on it once
    excluded the right product (2026-12-10). Variants are named by SKU only."""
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
    expect(names["v1"] == {"tj", "blk", "l"}, "the variant is named by its SKU only")
