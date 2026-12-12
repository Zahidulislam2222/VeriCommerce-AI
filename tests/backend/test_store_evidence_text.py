"""Imported store records become plain sentences (escaped 2026-12-12: raw JSON reached a draft)."""

import json
from pathlib import Path

from vericommerce_core.shopify_repository import MEDIA_LABEL, readable

POLICY = json.loads((Path(__file__).resolve().parents[2] / "backend/data/policy.json").read_text())
WORDING = POLICY["store_evidence_wording"]


def test_variant_reads_as_a_sentence() -> None:
    item = {"sku": "ICE-1", "title": "Ice", "selectedOptions": [{"name": "Color", "value": "Ice"}]}
    assert readable("variants", item, WORDING) == "Variant Ice (Color: Ice), SKU ICE-1."


def test_shopify_default_variant_says_nothing_and_is_not_stored() -> None:
    """Review of 2026-12-12: "Variant Default Title (Title: Default Title)." would be drafted."""
    default = {
        "sku": "",
        "title": "Default Title",
        "selectedOptions": [{"name": "Title", "value": "Default Title"}],
    }
    assert readable("variants", default, WORDING) == ""
    assert readable("variants", {**default, "sku": "BOARD-1"}, WORDING) == "Variant, SKU BOARD-1."


def test_variant_without_anything_readable_is_not_stored() -> None:
    assert readable("variants", {"sku": "", "title": "", "selectedOptions": []}, WORDING) == ""
    assert readable("variants", {"sku": " ", "title": "\n", "selectedOptions": None}, WORDING) == ""


def test_whitespace_in_titles_and_options_is_collapsed() -> None:
    item = {
        "sku": "",
        "title": "Blue\n /  Large",
        "selectedOptions": [{"name": " Size ", "value": "Large\n"}],
    }
    assert readable("variants", item, WORDING) == "Variant Blue / Large (Size: Large)."


def test_image_alt_text_is_labelled_unverified_and_whitespace_collapsed() -> None:
    image = {"id": "gid://shopify/MediaImage/1", "alt": "Top view\n of a board", "mediaContentType": "IMAGE"}
    assert readable("media", image, WORDING) == "Store image description (unverified): Top view of a board"


def test_image_without_alt_text_is_not_evidence() -> None:
    assert readable("media", {"id": "gid://shopify/MediaImage/1", "mediaContentType": "IMAGE"}, WORDING) == ""


def test_the_image_label_is_the_one_drafts_exclude() -> None:
    """Renaming the label in one place only would let image text back into product copy."""
    assert MEDIA_LABEL.casefold() in {label.casefold() for label in POLICY["draft_excluded_labels"]}
    intelligence = json.loads(
        (Path(__file__).resolve().parents[2] / "backend/data/intelligence.json").read_text()
    )
    assert MEDIA_LABEL in intelligence["non_scalar_labels"], (
        "distinct image ids must not read as contradictions"
    )
