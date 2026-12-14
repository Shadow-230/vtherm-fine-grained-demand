"""Translations: every language has exactly the keys of the English source, with the same
placeholders, and no empty text."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

TRANSLATIONS = (
    Path(__file__).resolve().parents[1]
    / "custom_components/vtherm_fine_grained_demand/translations"
)
SOURCE = json.loads((TRANSLATIONS / "en.json").read_text(encoding="utf-8"))
PLACEHOLDER = re.compile(r"\{(\w+)\}")
LANGUAGES = sorted(p.name for p in TRANSLATIONS.glob("*.json") if p.name != "en.json")


def flatten(data: object, prefix: str = "") -> dict[str, str]:
    if isinstance(data, dict):
        result: dict[str, str] = {}
        for key, value in data.items():
            result.update(flatten(value, f"{prefix}.{key}" if prefix else key))
        return result
    return {prefix: str(data)}


def differences(source: dict[str, str], other: dict[str, str]) -> list[str]:
    """What ``other`` lacks, adds, or says with other placeholders or an empty text."""
    found = [f"missing {key}" for key in sorted(set(source) - set(other))]
    found += [f"extra {key}" for key in sorted(set(other) - set(source))]
    for key in sorted(set(source) & set(other)):
        if set(PLACEHOLDER.findall(source[key])) != set(PLACEHOLDER.findall(other[key])):
            found.append(f"placeholders {key}")
        if not other[key].strip():
            found.append(f"empty {key}")
    return found


def test_there_is_a_polish_translation() -> None:
    assert "pl.json" in LANGUAGES


@pytest.mark.parametrize("language", LANGUAGES)
def test_same_keys_and_placeholders(language: str) -> None:
    other = flatten(json.loads((TRANSLATIONS / language).read_text(encoding="utf-8")))
    assert differences(flatten(SOURCE), other) == []


def test_the_check_finds_each_difference() -> None:
    """Negative: a missing, an extra, a changed placeholder and an empty text are each found."""
    source = {"a": "x {n}", "b": "y", "c": "z"}
    other = {"a": "x {m}", "c": " ", "d": "w"}
    assert differences(source, other) == [
        "missing b",
        "extra d",
        "placeholders a",
        "empty c",
    ]
