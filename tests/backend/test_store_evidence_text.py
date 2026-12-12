"""Imported store records become plain sentences (escaped 2026-12-12: raw JSON reached a draft)."""

from vericommerce_core.shopify_repository import readable


def test_variant_reads_as_a_sentence() -> None:
    text = readable(
        "variants",
        {
            "id": "1",
            "sku": "ICE-1",
            "title": "Ice",
            "color": "Ice",
            "selectedOptions": [{"name": "Color", "value": "Ice"}],
        },
    )
    assert text == "Variant Ice (Color: Ice), SKU ICE-1."


def test_variant_without_sku_or_options() -> None:
    assert readable("variants", {"id": "1", "sku": "", "title": "", "selectedOptions": []}) == "Variant."


def test_image_alt_text_is_labelled_unverified_and_whitespace_collapsed() -> None:
    image = {"id": "gid://shopify/MediaImage/1", "alt": "Top view\n of a board", "mediaContentType": "IMAGE"}
    text = readable("media", image)
    assert text == "Store image description (unverified): Top view of a board"


def test_image_without_alt_text_is_not_evidence() -> None:
    assert readable("media", {"id": "gid://shopify/MediaImage/1", "mediaContentType": "IMAGE"}) == ""
