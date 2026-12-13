"""Verify that every translation stays in step with the English source."""

import json
import re
from pathlib import Path

import pytest

TRANSLATIONS = (
    Path(__file__).parents[1]
    / "custom_components"
    / "european_electricity_prices"
    / "translations"
)
PLACEHOLDER = re.compile(r"\{[^{}]*\}")


def _strings(path: Path) -> dict[str, str]:
    """Flatten a translation file into dotted key paths and their texts."""
    flat: dict[str, str] = {}

    def walk(node: object, prefix: str) -> None:
        if isinstance(node, dict):
            for key, child in node.items():
                walk(child, f"{prefix}.{key}" if prefix else key)
        else:
            assert isinstance(node, str), f"{prefix} is not a string"
            flat[prefix] = node

    walk(json.loads(path.read_text(encoding="utf-8")), "")
    return flat


def test_german_has_the_same_keys_as_english() -> None:
    """German translates every English string and adds none of its own."""
    english = _strings(TRANSLATIONS / "en.json")
    german = _strings(TRANSLATIONS / "de.json")

    assert sorted(set(english) - set(german)) == []
    assert sorted(set(german) - set(english)) == []


def test_german_keeps_the_placeholders_of_every_string() -> None:
    """Each German text uses exactly the placeholders of its English text."""
    english = _strings(TRANSLATIONS / "en.json")
    german = _strings(TRANSLATIONS / "de.json")

    mismatched = {
        key: (PLACEHOLDER.findall(text), PLACEHOLDER.findall(german[key]))
        for key, text in english.items()
        if key in german
        and sorted(PLACEHOLDER.findall(text))
        != sorted(PLACEHOLDER.findall(german[key]))
    }

    assert mismatched == {}


@pytest.mark.parametrize("path", sorted(TRANSLATIONS.glob("*.json")))
def test_no_translation_text_is_empty(path: Path) -> None:
    """An empty string would show nothing instead of falling back to English."""
    assert [key for key, text in _strings(path).items() if not text.strip()] == []
