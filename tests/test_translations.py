"""Translations: every language has exactly the keys of the English source, with the same
placeholders, and no empty text; and (plan-0.1 item E2, §6.5 and §8.5) the source holds the texts
the configuration and options flows need: every form's fields, every error, every state, note and
check line, every menu's items, with no description that is only a bound.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.config_flow import MenuState, VtCheck, ZonesNote
from custom_components.vtherm_fine_grained_demand.options import (
    ALONE,
    FIELDS,
    LEVEL,
    POWER_OFF_SHARE,
    RESTORE,
    OptionError,
    Step,
)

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


# --- the flows' texts (E2) ------------------------------------------------------------------------

KINDS = ["config", "options"]
STEPS_WITH_FIELDS = [
    Step.GENERAL,
    Step.ZONES,
    Step.WHEN,
    Step.ADVANCED_REQUESTS,
    Step.ADVANCED_CALL,
    Step.ADVANCED_STALE,
]
SHARED_STEPS = [*(step.value for step in STEPS_WITH_FIELDS), "advanced"]
"""The steps both flows have (the main menus differ: ``menu`` against ``init``)."""
MAIN_MENU = {
    "config": (
        "menu",
        {"general", "general_hidden", "zones", "when", "advanced", "finish", "incomplete"},
    ),
    "options": ("init", {"general", "general_hidden", "zones", "when", "advanced", "save"}),
}
SUB_MENU = {"advanced_requests", "advanced_call", "advanced_stale", "back"}


def step_fields(step: Step) -> set[str]:
    """The keys a step's form has: the table's, and the two the table does not hold."""
    special = {Step.GENERAL: {LEVEL, RESTORE}, Step.ZONES: {ALONE}}.get(step, set())
    return special | {field.key for field in FIELDS if field.step is step}


def text_at(kind: str, *path: str) -> Any:
    node: Any = SOURCE[kind]
    for part in path:
        assert isinstance(node, dict), f"{kind}.{'.'.join(path)}"
        assert part in node, f"{kind}.{'.'.join(path)}"
        node = node[part]
    return node


def test_the_table_the_texts_are_checked_against_names_every_key_once() -> None:
    keys = [field.key for field in FIELDS]
    assert len(keys) == len(set(keys))
    assert {field.step for field in FIELDS} <= set(STEPS_WITH_FIELDS)
    assert all(step_fields(step) for step in STEPS_WITH_FIELDS)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("step", STEPS_WITH_FIELDS)
def test_a_step_translates_exactly_its_fields(kind: str, step: Step) -> None:
    node = text_at(kind, "step", step.value)
    expected = step_fields(step)
    assert set(node["data"]) == expected
    assert set(node["data_description"]) == expected
    for key in expected:
        assert node["data"][key].strip(), key
        assert node["data_description"][key].strip(), key


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("name", SHARED_STEPS)
def test_every_step_has_a_title_and_a_description(kind: str, name: str) -> None:
    node = text_at(kind, "step", name)
    assert node["title"].strip()
    assert node["description"].strip()


@pytest.mark.parametrize("name", SHARED_STEPS)
def test_a_step_both_flows_have_reads_the_same_in_both(name: str) -> None:
    assert text_at("config", "step", name) == text_at("options", "step", name)


@pytest.mark.parametrize("kind", KINDS)
def test_every_error_has_a_text_in_each_flow(kind: str) -> None:
    errors = text_at(kind, "error")
    for code in OptionError:
        assert errors[code.value].strip(), code


def test_the_errors_read_the_same_in_both_flows() -> None:
    for code in OptionError:
        assert text_at("config", "error", code.value) == text_at("options", "error", code.value)


@pytest.mark.parametrize("kind", KINDS)
def test_the_menus_items_are_exactly_the_plans(kind: str) -> None:
    step, items = MAIN_MENU[kind]
    labels = text_at(kind, "step", step, "menu_options")
    assert set(labels) == items
    assert all(isinstance(text, str) and text.strip() for text in labels.values())
    sub = text_at(kind, "step", "advanced", "menu_options")
    assert set(sub) == SUB_MENU
    assert all(isinstance(text, str) and text.strip() for text in sub.values())


@pytest.mark.parametrize(
    ("selector", "enum"),
    [
        ("menu_state", MenuState),
        ("vt_check", VtCheck),
        ("zones_note", ZonesNote),
    ],
)
def test_every_state_note_and_check_has_its_text(selector: str, enum: Any) -> None:
    options = SOURCE["selector"][selector]["options"]
    assert set(options) == {member.value for member in enum}
    assert all(text.strip() for text in options.values())


def test_the_level_selector_has_both_levels() -> None:
    options = SOURCE["selector"]["level"]["options"]
    assert set(options) == {"simple", "advanced"}
    assert all(text.strip() for text in options.values())


def placeholders(text: str) -> set[str]:
    return set(PLACEHOLDER.findall(text))


@pytest.mark.parametrize("kind", KINDS)
def test_the_menus_descriptions_carry_the_placeholders_the_flow_fills(kind: str) -> None:
    step, _ = MAIN_MENU[kind]
    assert {"checks", "state"} <= placeholders(text_at(kind, "step", step, "description"))
    assert "state" in placeholders(text_at(kind, "step", "advanced", "description"))
    assert "note" in placeholders(text_at(kind, "step", "zones", "description"))


def test_the_check_lines_carry_their_names_and_no_others() -> None:
    options = SOURCE["selector"]["vt_check"]["options"]
    named = {
        "thresholds_set": {"count", "power"},
        "zones_counted": {"counted", "total"},
        "zones_none": {"total"},
    }
    for code in VtCheck:
        assert placeholders(options[code.value]) == named.get(code.value, set()), code


def test_the_states_and_notes_carry_no_placeholder() -> None:
    for selector in ("menu_state", "zones_note", "level"):
        for code, text in SOURCE["selector"][selector]["options"].items():
            assert placeholders(text) == set(), (selector, code)


def test_the_setup_has_no_user_step_and_keeps_the_single_instance_abort() -> None:
    assert "user" not in SOURCE["config"]["step"]
    assert SOURCE["config"]["abort"]["single_instance_allowed"].strip()


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("language", ["en.json", *LANGUAGES])
def test_the_empty_stops_share_in_the_text_is_the_constant(kind: str, language: str) -> None:
    """``power_off_w`` says what an empty stop means: the share of the start the code applies,
    as a whole percent with a space before the sign, as both files write it."""
    percent = round(POWER_OFF_SHARE * 100)
    assert percent == POWER_OFF_SHARE * 100  # a whole percent, or the text could not say it
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    text = data[kind]["step"]["when"]["data_description"]["power_off_w"]
    assert f"{percent} %" in text, (language, kind, text)


# --- no description is only a bound ---------------------------------------------------------------

SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def what_remains(text: str) -> str:
    """The text without the sentences that begin with "Must" (the bounds)."""
    sentences = SENTENCE_END.split(text.strip())
    return " ".join(s for s in sentences if s.strip() and not s.lstrip().startswith("Must")).strip()


def descriptions() -> list[tuple[str, str]]:
    """Every ``data_description`` of the English source, with its key."""
    found = [(key, text) for key, text in flatten(SOURCE).items() if ".data_description." in key]
    return sorted(found)


def test_there_are_descriptions_to_check() -> None:
    keys = [key for key, _ in descriptions()]
    assert len(keys) >= 2 * len(FIELDS)
    assert any(key.startswith("config.step.when.") for key in keys)
    assert any(key.startswith("options.step.advanced_call.") for key in keys)


@pytest.mark.parametrize(("key", "text"), descriptions(), ids=[key for key, _ in descriptions()])
def test_no_description_is_only_a_bound(key: str, text: str) -> None:
    """Each says what the option does or risks beyond its limit."""
    assert what_remains(text), key


@pytest.mark.parametrize(
    ("text", "left"),
    [
        ("Must be below 5.", ""),
        ("Must be below 5. Must also be above 1.", ""),
        ("Must be below 5! Must stay positive?", ""),
        ("", ""),
        ("   ", ""),
        ("Sets how long it waits. Must be below 5.", "Sets how long it waits."),
        ("Must be below 5. Longer means a slower start.", "Longer means a slower start."),
        ("It must be below 5.", "It must be below 5."),
    ],
    ids=[
        "one-bound",
        "two-bounds",
        "other-ends",
        "empty",
        "blank",
        "bound-last",
        "bound-first",
        "lowercase",
    ],
)
def test_the_bound_check_finds_a_description_that_is_only_a_bound(text: str, left: str) -> None:
    """Negative: the checker itself — a text of bounds alone leaves nothing."""
    assert what_remains(text) == left
