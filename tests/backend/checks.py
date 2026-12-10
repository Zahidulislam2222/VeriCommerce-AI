"""Explicit test checks that stay active under `python -O` (unlike bare assert)."""

from __future__ import annotations

from typing import Any


def expect(condition: Any, message: str = "expectation failed") -> None:
    if not condition:
        raise AssertionError(message)
