"""Translations: every language has exactly the keys of the English source, with the same
placeholders, and no empty text; and (plan-0.1 item E2, §6.5 and §8.5) the source holds the texts
the configuration and options flows need: every form's fields, every error, every state, note and
check line, every menu's items, with no description that is only a bound.

And (the control plan, plan-0.1-g §7.6, §7.7, §9): every code the entities, the checks, the repairs
and the fix flows can give has a text in both languages and no text is left for a code that is gone
(the observing mode, the start-up wait and its repairs, the boiler pick); the thresholds' fix flow
has its confirm step and both errors and no abort; and no visible text still says that the plugin
only observes or sends nothing.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from custom_components.vtherm_zone_boiler_demand import repairs as repairs_module
from custom_components.vtherm_zone_boiler_demand.config_flow import MenuState, VtCheck, ZonesNote
from custom_components.vtherm_zone_boiler_demand.const import VT_REQUIRED
from custom_components.vtherm_zone_boiler_demand.core.compare import Agreement
from custom_components.vtherm_zone_boiler_demand.core.heat import HeatReason, Pump
from custom_components.vtherm_zone_boiler_demand.core.house import HouseReason, Outcome, Role
from custom_components.vtherm_zone_boiler_demand.core.never import NeverCall
from custom_components.vtherm_zone_boiler_demand.core.params import Way
from custom_components.vtherm_zone_boiler_demand.core.reading import Problem
from custom_components.vtherm_zone_boiler_demand.core.zone import Block
from custom_components.vtherm_zone_boiler_demand.entity import (
    FAILED_REASON,
    NOT_READABLE_REASON,
    ZoneRequest,
)
from custom_components.vtherm_zone_boiler_demand.options import (
    FIELDS,
    MANY_FIELDS,
    ZONE_FIELDS,
    OptionError,
    Step,
)
from custom_components.vtherm_zone_boiler_demand.runtime import ControlState
from custom_components.vtherm_zone_boiler_demand.vt_boundary import ThresholdResult

TRANSLATIONS = (
    Path(__file__).resolve().parents[1] / "custom_components/vtherm_zone_boiler_demand/translations"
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
STEPS_WITH_FIELDS = [Step.HOME, Step.ZONE, Step.MANY]
SHARED_STEPS = [step.value for step in (Step.HOME, Step.ZONES, Step.ZONE, Step.MANY)]
"""The steps both flows have (the main menus differ: ``menu`` against ``init``)."""
MAIN_MENU = {
    "config": ("menu", {"home", "zones", "finish", "incomplete"}),
    "options": ("init", {"home", "zones", "save"}),
}


LISTS = {Step.MANY: {"zones"}}
"""Fields of a form that are no setting: labelled, with no description (the zones to tick)."""


def fields_of(step: Step) -> tuple[Any, ...]:
    return {Step.ZONE: ZONE_FIELDS, Step.MANY: MANY_FIELDS}.get(step, FIELDS)


def step_fields(step: Step) -> set[str]:
    """The keys a step's form has."""
    return {field.key for field in fields_of(step)} | LISTS.get(step, set())


def described_fields(step: Step) -> set[str]:
    return step_fields(step) - LISTS.get(step, set())


def step_sections(step: Step) -> dict[str, set[str]]:
    """The sections a step's form has, each with the keys of its fields."""
    found: dict[str, set[str]] = {}
    for field in fields_of(step):
        if field.section is not None:
            found.setdefault(field.section.value, set()).add(field.key)
    return found


def labels_of(node: dict[str, Any]) -> dict[str, str]:
    """The labels of a step's fields, in its sections or directly in it."""
    found = dict(node.get("data", {}))
    for part in node.get("sections", {}).values():
        found.update(part.get("data", {}))
    return found


def descriptions_of(node: dict[str, Any]) -> dict[str, str]:
    found = dict(node.get("data_description", {}))
    for part in node.get("sections", {}).values():
        found.update(part.get("data_description", {}))
    return found


def text_at(kind: str, *path: str) -> Any:
    node: Any = SOURCE[kind]
    for part in path:
        assert isinstance(node, dict), f"{kind}.{'.'.join(path)}"
        assert part in node, f"{kind}.{'.'.join(path)}"
        node = node[part]
    return node


def test_the_table_the_texts_are_checked_against_names_every_key_once() -> None:
    keys = [field.key for field in (*FIELDS, *ZONE_FIELDS)]
    assert len(keys) == len(set(keys))
    assert all(step_fields(step) for step in STEPS_WITH_FIELDS)


def test_the_list_of_zones_has_one_field_and_no_description_of_it() -> None:
    for kind in KINDS:
        node = text_at(kind, "step", "zones")
        assert set(node["data"]) == {"zone"}
        assert "data_description" not in node


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("step", STEPS_WITH_FIELDS)
def test_a_step_translates_exactly_its_fields(kind: str, step: Step) -> None:
    node = text_at(kind, "step", step.value)
    expected = step_fields(step)
    labels, described = labels_of(node), descriptions_of(node)
    assert set(labels) == expected
    assert set(described) == described_fields(step)
    for key in expected:
        assert labels[key].strip(), key
    for key in described_fields(step):
        assert described[key].strip(), key


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("step", STEPS_WITH_FIELDS)
def test_a_step_has_its_sections_and_each_field_stands_in_its_own(kind: str, step: Step) -> None:
    """J.1: the sections of the table, each with a name and a description; a field is labelled in
    the section it stands in, never beside it in the step (Home Assistant would not find it)."""
    node = text_at(kind, "step", step.value)
    sections = step_sections(step)
    assert set(node.get("sections", {})) == set(sections)
    for name, keys in sections.items():
        part = node["sections"][name]
        assert part["name"].strip(), name
        assert part["description"].strip(), name
        assert set(part["data"]) == keys, name
        assert set(part["data_description"]) == keys, name
    outside = step_fields(step) - {key for keys in sections.values() for key in keys}
    assert set(node.get("data", {})) == outside
    assert set(node.get("data_description", {})) == outside - LISTS.get(step, set())


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_sections_exist_in_every_language(language: str) -> None:
    """The names and descriptions of the sections are there in each file (key parity does the
    rest)."""
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    for kind in KINDS:
        for step in STEPS_WITH_FIELDS:
            for name in step_sections(step):
                part = data[kind]["step"][step.value]["sections"][name]
                assert part["name"].strip(), (kind, name)
                assert part["description"].strip(), (kind, name)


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
    assert "advanced" not in SOURCE[kind]["step"]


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


def placeholders(text: str) -> set[str]:
    return set(PLACEHOLDER.findall(text))


@pytest.mark.parametrize("kind", KINDS)
def test_the_menus_descriptions_carry_the_placeholders_the_flow_fills(kind: str) -> None:
    step, _ = MAIN_MENU[kind]
    assert {"checks", "state"} <= placeholders(text_at(kind, "step", step, "description"))
    assert {"note", "power_note"} <= placeholders(text_at(kind, "step", "zones", "description"))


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
    for selector in ("menu_state", "zones_note"):
        for code, text in SOURCE["selector"][selector]["options"].items():
            named = {"zones"} if code == "zones_left" else set()
            assert placeholders(text) == named, (selector, code)


def test_the_setup_has_no_user_step_and_keeps_the_single_instance_abort() -> None:
    assert "user" not in SOURCE["config"]["step"]
    assert SOURCE["config"]["abort"]["single_instance_allowed"].strip()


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
    assert len(keys) >= 2 * len((*FIELDS, *ZONE_FIELDS))
    assert any(key.startswith("config.step.home.") for key in keys)
    assert any(key.startswith("options.step.zone.") for key in keys)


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


# --- the entities' texts (E3a, plan-0.1-e3 §6.11, §8.5) -------------------------------------------


def values(enum: Any) -> set[str]:
    return {member.value for member in enum}


HEAT_CALL_STATES: dict[str, set[str] | None] = {
    "answer": values(Outcome),
    "reason": {*values(HouseReason), FAILED_REASON, NOT_READABLE_REASON},
    "control": values(ControlState),
    "vt_thresholds": {"on", "off"},
    "vt_boiler": {"on", "off"},
    "asked_w": None,
    "end_w": None,
    "temperature_unit": None,
    "vt_power_threshold": None,
    "zones_calling": None,
    "zones_in_call": None,
    "zones_joining": None,
    "zones_not_open": None,
    "zones_unreadable": None,
    "zones_counted": None,
}
"""Each attribute of the heat call, with the values whose texts it needs (None: a number or a
list, no state text)."""
ZONE_STATES: dict[str, set[str] | None] = {
    "way": {*values(Way), "not_chosen"},
    "role": values(Role),
    "blocked": values(Block),
    "problem": values(Problem),
    "may_call": None,
    "member": {"caller", "joined"},
    "holds": None,
    "open": None,
    "demand": None,
    "shortfall": None,
    "temperature_unit": None,
    "asked_w": None,
    "power_w": None,
    "own_limit": None,
    "own_limit_w": None,
    "to_end": None,
    "end_w": None,
    "asking_share": None,
    "rogue": None,
    "never": values(NeverCall),
}
ATTRIBUTES_OF: dict[tuple[str, str], dict[str, set[str] | None]] = {
    ("binary_sensor", "heat_call"): HEAT_CALL_STATES,
    ("binary_sensor", "heat_unavailable"): {
        "reason": values(HeatReason),  # plan K: why the sensor is what it is
        "pump": values(Pump),
    },
    ("sensor", "vt_agreement"): {"since": None},
    ("sensor", "needless_call_time"): {"spells": None, "counted_since": None},
    ("sensor", "zone_waiting_time"): {"spells": None, "counted_since": None},
    ("sensor", "zone_request"): ZONE_STATES,
}
STATES_OF: dict[tuple[str, str], set[str]] = {
    ("binary_sensor", "heat_call"): {"on", "off"},
    ("binary_sensor", "heat_unavailable"): {"on", "off"},
    ("sensor", "vt_agreement"): values(Agreement),
    ("sensor", "zone_request"): values(ZoneRequest),
}
"""The entities that have a state text, and the states each needs."""


def entity_node(domain: str, key: str, language: str = "en.json") -> dict[str, Any]:
    tree = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    node = tree.get("entity", {}).get(domain, {}).get(key)
    assert isinstance(node, dict), f"entity.{domain}.{key} is missing from {language}"
    return node


def test_the_entity_tree_holds_exactly_the_entities_of_the_plan() -> None:
    tree = SOURCE.get("entity")
    assert isinstance(tree, dict)
    assert set(tree) == {"binary_sensor", "sensor"}
    assert set(tree["binary_sensor"]) == {"heat_call", "heat_unavailable"}
    assert set(tree["sensor"]) == {
        "vt_agreement",
        "needless_call_time",
        "zone_waiting_time",
        "zone_request",
    }


@pytest.mark.parametrize(("domain", "key"), sorted(ATTRIBUTES_OF))
def test_every_entity_has_a_name_and_every_attribute_its_name(domain: str, key: str) -> None:
    node = entity_node(domain, key)
    assert node["name"].strip()
    attributes = node["state_attributes"]
    assert set(attributes) == set(ATTRIBUTES_OF[domain, key])
    for name, expected in ATTRIBUTES_OF[domain, key].items():
        assert attributes[name]["name"].strip(), name
        if expected is None:
            assert "state" not in attributes[name], name  # a number or a list has no state text
        else:
            texts = attributes[name]["state"]
            assert set(texts) == expected, name  # every value its text, no stale one
            assert all(text.strip() for text in texts.values()), name


@pytest.mark.parametrize(("domain", "key"), sorted(STATES_OF))
def test_every_state_of_an_entity_has_its_text(domain: str, key: str) -> None:
    texts = entity_node(domain, key)["state"]
    assert set(texts) == STATES_OF[domain, key]
    assert all(text.strip() for text in texts.values())


@pytest.mark.parametrize("key", ["needless_call_time", "zone_waiting_time"])
def test_the_minute_counters_have_no_state_text(key: str) -> None:
    """A number: Home Assistant shows it with its unit."""
    assert "state" not in entity_node("sensor", key)


def test_the_zone_entities_names_carry_the_zone_and_nothing_else_does() -> None:
    assert placeholders(entity_node("sensor", "zone_request")["name"]) == {"zone"}
    found = {
        key: placeholders(text)
        for key, text in flatten(SOURCE["entity"]).items()
        if placeholders(text)
    }
    assert found == {"sensor.zone_request.name": {"zone"}}


def test_the_heat_calls_lists_of_zones_have_names_of_their_own() -> None:
    attributes = entity_node("binary_sensor", "heat_call")["state_attributes"]
    names = [attributes[key]["name"] for key in HEAT_CALL_STATES if key.startswith("zones_")]
    assert len(names) == len(set(names))


def test_the_heat_call_is_not_offered_as_a_signal_to_act_on() -> None:
    """E3-32: it is what VT gets, shown; nothing in its texts calls it a trigger or a command to
    act on. The one "command" is VT's own last boiler command, which the attribute names."""
    flat = flatten(entity_node("binary_sensor", "heat_call"))
    for key, text in flat.items():
        for word in ("trigger", "automation", "switch the boiler", "signal"):
            assert word not in text.lower(), (key, word)
        if "command" in text.lower():
            assert key == "state_attributes.vt_boiler.name", key


def test_the_heat_call_names_what_it_is_the_plugins_answer_not_an_observation() -> None:
    """The plugin decides: the state texts say heat or no heat, and the attributes say whether VT
    follows. Nothing calls it a mode or a source (both are gone)."""
    node = entity_node("binary_sensor", "heat_call")
    assert set(node["state"]) == {"on", "off"}
    assert set(node["state_attributes"]) == set(HEAT_CALL_STATES)
    assert "mode" not in node["state_attributes"]
    assert "vt_boiler_source" not in node["state_attributes"]
    answer = node["state_attributes"]["answer"]["state"]
    assert set(answer) == values(Outcome)
    assert "threshold" in answer["defer"].lower()  # "defer" says whose thresholds decide


HEAT_CALL_ATTRIBUTES = "entity.binary_sensor.heat_call.state_attributes"
NUMBERS_TOLD = {
    # the repairs that advise a relay's cycle, in minutes
    "issues.zone_never_open.description": ["30"],
    "issues.no_valve_time.description": ["30"],
    # how many watts a kilowatt is, for a power typed into VT
    "issues.power_needed.description": ["1000"],
}
"""The only numbers a text of an entity or a repair holds."""


@pytest.mark.parametrize("language", ["en.json", *LANGUAGES])
def test_no_entity_or_issue_text_holds_a_digit_but_the_cycle_and_the_kilowatt(
    language: str,
) -> None:
    """No default number in any text; the two repairs on relays advise a cycle of 30 minutes, and
    the repair on missing powers says what a kilowatt is."""
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    for tree in ("entity", "issues"):
        for key, text in flatten(data.get(tree, {}), tree).items():
            expected = NUMBERS_TOLD.get(key, [])
            assert re.findall(r"\d+", text) == expected, (language, key, text)


@pytest.mark.parametrize("language", ["en.json", *LANGUAGES])
def test_no_entity_or_issue_text_says_room(language: str) -> None:
    """ "Zone" (Polish "strefa"), never "room" (§15)."""
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    for tree in ("entity", "issues"):
        for key, text in flatten(data.get(tree, {}), tree).items():
            assert "room" not in text.lower(), (language, key)
            assert not re.search(r"\bpok[oó][jiu]", text.lower()), (language, key)


def test_the_thresholds_zero_check_says_both_are_off_and_what_follows() -> None:
    """The menu's line (plan-0.1-g §7.7: as the repair): both thresholds are off, and while the
    plugin does not work there is no heat at all — also after it is disabled or removed."""
    options = SOURCE["selector"]["vt_check"]["options"]
    text = options["thresholds_zero"].lower()
    assert "both" in text
    assert "off" in text
    assert "no heat at all" in text
    assert "disable or remove" in text
    assert placeholders(text) == set()  # the key and its placeholders are E2's


@pytest.mark.parametrize("language", ["en.json", *LANGUAGES])
def test_the_thresholds_zero_check_holds_no_digit(language: str) -> None:
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    text = data["selector"]["vt_check"]["options"]["thresholds_zero"]
    assert not re.search(r"\d", text), language


# --- the texts of item I (plan-0.1-i §5.6, §12.3 and the owner's decision of 2026-12-25) ---------


def path_text(language: str, *path: str) -> str:
    node: Any = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    for key in path:
        assert key in node, (language, path, key)
        node = node[key]
    assert isinstance(node, str)
    return node


ZONE_REQUEST = ("entity", "sensor", "zone_request", "state_attributes")
HEAT_CALL = ("entity", "binary_sensor", "heat_call", "state_attributes")


HEAT_UNAVAILABLE = ("entity", "binary_sensor", "heat_unavailable")
ITEM_K_TEXTS: dict[tuple[str, ...], dict[str, str]] = {
    (*HEAT_UNAVAILABLE, "name"): {
        "en.json": "Heat unavailable",
        "pl.json": "Brak ciepła z kotła",
    },
    (*HEAT_UNAVAILABLE, "state", "on"): {
        "en.json": "No heat from the boiler",
        "pl.json": "Brak ciepła",
    },
    (*HEAT_UNAVAILABLE, "state", "off"): {
        "en.json": "Heat available",
        "pl.json": "Ciepło dostępne",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "reason", "name"): {
        "en.json": "Why",
        "pl.json": "Dlaczego",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "reason", "state", "boiler_on"): {
        "en.json": "Versatile Thermostat has switched the boiler on",
        "pl.json": "Versatile Thermostat włączył kocioł",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "reason", "state", "overrun"): {
        "en.json": "The boiler is off, the water still heats",
        "pl.json": "Kocioł wyłączony, woda jeszcze grzeje",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "reason", "state", "pump_running"): {
        "en.json": "The boiler is off, its pump still runs",
        "pl.json": "Kocioł wyłączony, pompa jeszcze pracuje",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "reason", "state", "minutes_over"): {
        "en.json": "The boiler is off and the set minutes are over",
        "pl.json": "Kocioł wyłączony, ustawione minuty minęły",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "reason", "state", "pump_stopped"): {
        "en.json": "The boiler is off and its pump has stopped",
        "pl.json": "Kocioł wyłączony, pompa stanęła",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "reason", "state", "pump_too_long"): {
        "en.json": "The boiler has been off for long, though its pump still runs",
        "pl.json": "Kocioł od dawna wyłączony, choć pompa wciąż pracuje",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "reason", "state", "not_known"): {
        "en.json": (
            "Versatile Thermostat does not ask the plugin, or the boiler's state is not known"
        ),
        "pl.json": "Versatile Thermostat nie pyta wtyczki albo stan kotła nie jest znany",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "pump", "name"): {
        "en.json": "The boiler's pump",
        "pl.json": "Pompa kotła",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "pump", "state", "running"): {
        "en.json": "Running",
        "pl.json": "Pracuje",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "pump", "state", "stopped"): {
        "en.json": "Stopped",
        "pl.json": "Stoi",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "pump", "state", "unreadable"): {
        "en.json": "Cannot be read",
        "pl.json": "Nie da się odczytać",
    },
    (*HEAT_UNAVAILABLE, "state_attributes", "pump", "state", "not_set"): {
        "en.json": "Not chosen",
        "pl.json": "Nie wybrano",
    },
}
"""Each text of plan K's §7 table, as the plan words it (the heat page's own are below)."""


@pytest.mark.parametrize("flow", ["config", "options"])
@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_pumps_choice_names_smartpis_field_in_bold_and_no_quote(
    flow: str, language: str
) -> None:
    """SmartPI's field is none of ours, so it stands in bold, unquoted."""
    text = path_text(
        language, flow, "step", "home", "sections", "common", "data_description", "overrun_by"
    )
    assert "**Heating unavailable entity**" in text
    assert "SmartPI" in text
    assert "“Heating unavailable entity”" not in text
    assert "„Heating unavailable entity”" not in text


ERROR_TEXTS: dict[str, dict[str, str]] = {
    "wrong_entity": {
        "en.json": (
            "“{field}”: choose an entity that is on or off: a binary sensor, a toggle helper or "
            "a switch."
        ),
        "pl.json": (
            "„{field}”: wybierz encję, która jest włączona albo wyłączona: czujnik binarny, "
            "pomocnik typu przełącznik albo encja przełącznika."
        ),
    },
    "own_entity": {
        "en.json": "“{field}”: this entity belongs to this plugin. Choose another one.",
        "pl.json": "„{field}”: ta encja należy do tej wtyczki. Wybierz inną.",
    },
}


@pytest.mark.parametrize("path", sorted(ITEM_K_TEXTS))
@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_entity_texts_of_item_k_say_what_the_plan_says(
    language: str, path: tuple[str, ...]
) -> None:
    assert path_text(language, *path) == ITEM_K_TEXTS[path][language]


@pytest.mark.parametrize("code", sorted(ERROR_TEXTS))
@pytest.mark.parametrize("flow", ["config", "options"])
@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_two_new_errors_say_what_the_plan_says(language: str, flow: str, code: str) -> None:
    assert path_text(language, flow, "error", code) == ERROR_TEXTS[code][language]
    assert placeholders(ERROR_TEXTS[code][language]) == {"field"}


@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_dashboard_says_where_a_read_only_setting_is_changed(language: str) -> None:
    """Plan §7: ``dashboard.settings.read_only`` is longer; the pump's entity is shown but cannot
    be changed there, and the text tells where it can. Both languages hold the same keys."""
    path = TRANSLATIONS.parents[2] / "frontend" / "translations" / language
    data = json.loads(path.read_text(encoding="utf-8"))
    english = json.loads((path.parent / "en.json").read_text(encoding="utf-8"))
    assert set(flatten(data)) == set(flatten(english))
    text = data["dashboard"]["settings"]["read_only"]
    expected = {
        "en.json": (
            "This setting cannot be changed here. Change it in the plugin's options in Home "
            "Assistant."
        ),
        "pl.json": (
            "Tego ustawienia nie można tu zmienić. Zmienisz je w opcjach wtyczki w Home Assistant."
        ),
    }
    assert text == expected[language]


def test_no_visible_text_promises_a_cold_zone_switched_off_starts_the_boiler() -> None:
    """No exception exists: nothing in a visible text says a zone switched off counts alone from
    some shortfall (searched in both languages' whole trees)."""
    for language in ("en.json", "pl.json"):
        flat = flatten(json.loads((TRANSLATIONS / language).read_text(encoding="utf-8")))
        for key, text in flat.items():
            low = text.lower()
            assert "as if switched on" not in low, (language, key)
            assert "counts as if" not in low, (language, key)
            assert "liczy się jak włączona" not in low, (language, key)


# --- the icons (E3a, §6.4) ------------------------------------------------------------------------

ICONS = TRANSLATIONS.parent / "icons.json"
STATE_ICONS: dict[tuple[str, str], set[str]] = {
    ("binary_sensor", "heat_call"): {"on", "off"},
    ("binary_sensor", "heat_unavailable"): {"on", "off"},
    ("sensor", "vt_agreement"): values(Agreement),
    ("sensor", "zone_request"): values(ZoneRequest),
}


def icon_tree() -> dict[str, Any]:
    assert ICONS.is_file(), "icons.json is missing"
    tree = json.loads(ICONS.read_text(encoding="utf-8"))["entity"]
    assert isinstance(tree, dict)
    return tree


def test_every_entity_has_a_default_icon_and_every_icon_is_an_mdi_one() -> None:
    tree = icon_tree()
    for domain, key in ATTRIBUTES_OF:
        node = tree[domain][key]
        assert node["default"].startswith("mdi:"), (domain, key)
        for state, icon in node.get("state", {}).items():
            assert icon.startswith("mdi:"), (domain, key, state)


def test_the_icon_states_are_states_the_entity_can_have() -> None:
    """A state icon for a state the entity never has would be dead; a typo hides a real one."""
    tree = icon_tree()
    for (domain, key), states in STATE_ICONS.items():
        assert set(tree[domain][key].get("state", {})) <= states, (domain, key)
    for key in ("needless_call_time", "zone_waiting_time"):
        assert "state" not in tree["sensor"][key]


def test_the_icons_of_the_plan() -> None:
    tree = icon_tree()
    heat = tree["binary_sensor"]["heat_call"]
    assert heat["default"] == "mdi:fire"
    assert heat["state"]["off"] == "mdi:fire-off"
    unavailable = tree["binary_sensor"]["heat_unavailable"]
    assert unavailable["default"] == "mdi:radiator-off"  # no heat is the sensor's "on"
    assert unavailable["state"] == {"off": "mdi:radiator"}
    agreement = tree["sensor"]["vt_agreement"]
    assert agreement["default"] == "mdi:scale-balance"
    assert agreement["state"][Agreement.NEEDLESS_CALL.value] == "mdi:fire-alert"
    assert agreement["state"][Agreement.ZONE_WAITING.value] == "mdi:timer-sand"
    assert tree["sensor"]["needless_call_time"]["default"] == "mdi:fire-alert"
    assert tree["sensor"]["zone_waiting_time"]["default"] == "mdi:timer-sand"
    zone = tree["sensor"]["zone_request"]
    assert zone["default"] == "mdi:radiator"
    assert zone["state"][ZoneRequest.NONE.value] == "mdi:radiator-off"
    assert zone["state"][ZoneRequest.SKIPPED.value] == "mdi:window-open-variant"


# --- the repairs (E3b, §6.8, §6.9, §6.11, §8.5) ---------------------------------------------------

ISSUES = SOURCE.get("issues", {})
NO_PLACEHOLDER: set[str] = set()
ISSUE_PLACEHOLDERS: dict[str, set[str]] = {
    "vt_missing": {"required"},  # the VT it needs (D-8)
    "control_unsupported": {"required", "version"},
    "control_taken": {"decider"},
    "boiler_left_on": NO_PLACEHOLDER,
    "boiler_not_configured": NO_PLACEHOLDER,
    "thresholds_zero": NO_PLACEHOLDER,
    "no_zones": NO_PLACEHOLDER,
    "settings_replaced": {"settings"},
    "zone_unlinked": {"zone"},
    "zone_not_ready": {"zone"},
    "zone_stale": {"zone"},
    "zone_safety": {"zone"},
    "zone_rogue": {"zone"},
    "zone_never_open": {"zone"},
    "zone_no_rule": {"zone"},
    "safety_delay_missing": {"zones", "minutes"},  # plan J.1
    "way_missing": {"zones"},
    "power_missing": {"zones"},
    "power_needed": {"zones"},
    "power_threshold_missing": {"zones"},
    "power_threshold_high": {"zones", "power", "threshold"},
    "no_valve_time": NO_PLACEHOLDER,
    "opening_unknown": NO_PLACEHOLDER,
    "all_silent": NO_PLACEHOLDER,
    "zone_no_percent": {"zone"},
    "zone_cold": {"zone"},
    "held_off_unreadable": NO_PLACEHOLDER,
    "zone_cold_held_off": {"zone"},
}
"""The placeholders each repair's texts use (§6.8's table, the control plan's §7.6); the rogue one's
flow adds two."""
FIXABLE_KEYS = {"thresholds_zero", "zone_rogue"}
GONE_REPAIRS = {"boiler_missing", "start_waiting", "vt_unsupported"}
"""The repairs of the older build that went with the boiler pick and the start-up wait, and the one
that became one with ``control_unsupported``."""


def issue_keys() -> set[str]:
    from custom_components.vtherm_zone_boiler_demand.issues import IssueKey

    return {key.value for key in IssueKey}


def test_the_table_here_is_the_issue_keys_of_the_code() -> None:
    assert set(ISSUE_PLACEHOLDERS) == issue_keys()
    assert len(ISSUE_PLACEHOLDERS) == 28
    assert not GONE_REPAIRS & issue_keys()


def test_the_issues_tree_holds_exactly_the_keys_of_the_plan() -> None:
    assert set(ISSUES) == issue_keys()
    assert "zone_weight_zero" not in ISSUES
    assert not GONE_REPAIRS & set(ISSUES)  # no text is left for a repair that is gone


@pytest.mark.parametrize("key", sorted(ISSUE_PLACEHOLDERS))
def test_every_issue_has_a_title(key: str) -> None:
    assert ISSUES[key]["title"].strip()


@pytest.mark.parametrize("key", sorted(set(ISSUE_PLACEHOLDERS) - FIXABLE_KEYS))
def test_every_issue_that_is_not_fixable_has_a_description_and_no_fix_flow(key: str) -> None:
    assert ISSUES[key]["description"].strip()
    assert "fix_flow" not in ISSUES[key]


def test_the_repairs_with_a_button_have_their_text_in_the_flow_alone() -> None:
    # hassfest allows a description or a fix flow, never both: the dialog says it all
    assert "description" not in ISSUES["thresholds_zero"]
    assert "fix_flow" in ISSUES["thresholds_zero"]
    assert "description" not in ISSUES["zone_rogue"]
    assert "fix_flow" in ISSUES["zone_rogue"]


@pytest.mark.parametrize("key", sorted(ISSUE_PLACEHOLDERS))
def test_each_issues_placeholders_are_exactly_those_of_the_plan(key: str) -> None:
    """Every text of the repair, its flow's included."""
    used: set[str] = set()
    for text in flatten(ISSUES[key]).values():
        used |= placeholders(text)
    expected = {"zone", "share", "hours"} if key == "zone_rogue" else ISSUE_PLACEHOLDERS[key]
    assert used == expected


def test_the_taken_places_repair_names_the_other_decider_in_its_text() -> None:
    assert "decider" in placeholders(ISSUES["control_taken"]["description"])


def test_the_control_repairs_say_what_the_user_does() -> None:
    """Each says what to do, and no text is a bare statement of fault."""
    assert "update" in ISSUES["control_unsupported"]["description"].lower()
    assert "decides about the boiler at once" in ISSUES["control_unsupported"]["description"]
    assert "restart" in ISSUES["control_taken"]["description"].lower()
    assert "by hand" in ISSUES["boiler_left_on"]["description"].lower()
    assert "reload" in ISSUES["boiler_not_configured"]["description"].lower()
    assert "both commands" in ISSUES["boiler_not_configured"]["description"].lower()


@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_texts_name_the_versatile_thermostat_the_plugin_needs(language: str) -> None:
    """The version stands in the code once; the texts without a placeholder must follow it."""
    tree = tree_of(language)
    for text in (
        tree["config"]["step"]["menu"]["description"],
        tree["selector"]["vt_check"]["options"]["decider_unsupported"],
    ):
        assert set(re.findall(r"\d+(?:\.\d+)+", text)) == {VT_REQUIRED}


def test_the_no_zones_repair_says_the_plugin_never_asks_for_heat() -> None:
    assert "never asks for heat" in ISSUES["no_zones"]["description"]


@pytest.mark.parametrize(
    "key",
    sorted(k for k, names in ISSUE_PLACEHOLDERS.items() if "zone" in names and k != "zone_rogue"),
)
def test_a_zones_repair_names_the_zone_in_its_title_and_its_text(key: str) -> None:
    assert "zone" in placeholders(ISSUES[key]["title"])
    named = set() if key == "zone_cold" else {"zone"}  # its title alone names the zone
    assert placeholders(ISSUES[key]["description"]) == named


def test_the_rogue_repairs_title_and_its_flow_name_the_zone() -> None:
    node = ISSUES["zone_rogue"]
    assert "zone" in placeholders(node["title"])
    step = node["fix_flow"]["step"]["confirm"]
    assert step["title"].strip()
    assert placeholders(step["description"]) == {"zone", "share", "hours"}
    assert placeholders(step["title"]) <= {"zone"}


THRESHOLD_ERRORS = {"thresholds_not_found", "thresholds_not_known", "thresholds_not_taken"}
"""The three results of setting VT's number that leave the form open (``ThresholdResult.NOT_FOUND``,
``NOT_KNOWN``, ``NOT_TAKEN``); ``DONE`` and ``NOT_ZERO`` close the flow, and need no text."""


def thresholds_flow(language: str = "en.json") -> dict[str, Any]:
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    flow = data["issues"]["thresholds_zero"]["fix_flow"]
    assert isinstance(flow, dict)
    return flow


@pytest.mark.parametrize("language", ["en.json", *LANGUAGES])
def test_the_thresholds_flow_has_its_confirm_step_and_both_errors_and_no_abort(
    language: str,
) -> None:
    flow = thresholds_flow(language)
    assert set(flow) == {"step", "error"}  # no abort: the flow never makes one
    assert set(flow["step"]) == {"confirm"}
    confirm = flow["step"]["confirm"]
    assert confirm["title"].strip()
    assert confirm["description"].strip()
    assert set(confirm) == {"title", "description"}  # no fields: a button, not a form
    assert set(flow["error"]) == THRESHOLD_ERRORS
    assert all(text.strip() for text in flow["error"].values())
    for text in (*confirm.values(), *flow["error"].values()):
        assert placeholders(text) == set()


def test_the_thresholds_flows_errors_are_the_ones_the_code_shows() -> None:
    """The form's errors are exactly those the text tree holds, one for each result that leaves it
    open; nothing else is shown."""
    shown = set(repairs_module._THRESHOLD_ERRORS.values())
    assert shown == THRESHOLD_ERRORS
    assert set(repairs_module._THRESHOLD_ERRORS) == {
        ThresholdResult.NOT_FOUND,
        ThresholdResult.NOT_KNOWN,
        ThresholdResult.NOT_TAKEN,
    }
    assert shown == set(thresholds_flow()["error"])


def test_the_thresholds_errors_are_told_apart_and_say_what_the_user_can_do() -> None:
    errors = thresholds_flow()["error"]
    assert len({text.strip() for text in errors.values()}) == len(errors)  # each says its own
    for key, text in errors.items():
        if key != "thresholds_not_known":  # that one has no way out of its own: wait for VT
            assert "yourself" in text.lower(), key  # the way out that needs no button
    assert "try again" in errors["thresholds_not_taken"].lower()
    assert "try again" in errors["thresholds_not_known"].lower()


def test_the_thresholds_not_known_error_says_it_in_both_languages() -> None:
    """§17.2: the plugin cannot read VT's thresholds now; try again when VT is running."""
    assert thresholds_flow()["error"]["thresholds_not_known"] == (
        "Versatile Thermostat's thresholds cannot be read now. Try again when it is running."
    )
    assert thresholds_flow("pl.json")["error"]["thresholds_not_known"] == (
        "Progów Versatile Thermostat nie da się teraz odczytać. Spróbuj ponownie, gdy będzie "
        "działał."
    )


def test_the_thresholds_button_says_what_it_does_and_what_it_risks() -> None:
    """The button sets the number of active devices to one, in words (no digit), and says that
    while the plugin does not work VT may then start the boiler when a zone is heating."""
    confirm = thresholds_flow()["step"]["confirm"]
    text = confirm["description"].lower()
    assert "number of active devices" in text
    assert "one" in text
    assert "does not work" in text
    assert "start the boiler" in text
    assert not re.search(r"\d", confirm["description"])
    repair = ISSUES["thresholds_zero"]["fix_flow"]["step"]["confirm"]["description"].lower()
    assert "no heat at all" in repair  # the reason for the button
    assert "disable or remove" in repair


def test_no_text_is_left_for_the_boiler_pick() -> None:
    """The pick of the boiler is gone: no repair, no flow, no error, no abort, no field."""
    text = json.dumps(SOURCE).lower()
    for gone in ("boiler_missing", "vt_sensor", "not_there", "boiler_entity_id"):  # own_entity: K
        assert gone not in text, gone
    assert "boiler_found" in text  # ... but the check line "found, with both commands" stays


def test_the_rogue_reset_flow_has_its_aborts() -> None:
    flow = ISSUES["zone_rogue"]["fix_flow"]
    assert set(flow["abort"]) == {"entry_missing", "zone_gone"}
    assert all(text.strip() for text in flow["abort"].values())
    assert "step" in flow
    assert set(flow["step"]) == {"confirm"}


def test_the_fixable_repairs_have_a_flow_and_no_other_has() -> None:
    assert {key for key, node in ISSUES.items() if "fix_flow" in node} == FIXABLE_KEYS
    from custom_components.vtherm_zone_boiler_demand.issues import FIXABLE

    assert {key.value for key in FIXABLE} == FIXABLE_KEYS


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_has_the_issue_tree_with_the_same_placeholders(language: str) -> None:
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    assert differences(flatten(ISSUES, "issues"), flatten(data.get("issues", {}), "issues")) == []
    assert set(data.get("issues", {})) == set(ISSUES)


# --- the control plan's texts (plan-0.1-g §7.7) ---------------------------------------------------

ALL_LANGUAGES = ["en.json", *LANGUAGES]


def tree_of(language: str) -> dict[str, Any]:
    tree = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    assert isinstance(tree, dict)
    return tree


def segments(tree: dict[str, Any]) -> set[str]:
    """Every key of the tree, at any depth, one name at a time."""
    return {part for path in flatten(tree) for part in path.split(".")}


GONE_NAMES = {
    # the observing mode and the boiler pick
    "mode",
    "vt_boiler_source",
    "boiler_entity_id",
    "boiler_missing",
    # the start-up wait, the settle time and the repair that told of the wait
    "start_waiting",
    "start_delay_min",
    "settle_max_min",
    "start_delay_s",
    "settle_max_s",
    "start_delay_needs_hold",
    "settled",
    # the reasons that went with them
    "starting",
    "resuming",
    "vt_stopped",
    "vt_unknown",
    # the level of detail, the small zones, the switches and the votes
    "general",
    "general_hidden",
    "advanced",
    "advanced_requests",
    "advanced_call",
    "advanced_heat",
    "level",
    "votes",
    "restore_defaults",
    "zone_may_call",
    "delays_add_up",
    # the reasons, states, roles and attributes of the rule before
    "requests",
    "held",
    "power_criterion",
    "no_requests",
    "only_joining",
    "too_weak",
    "no_opening",
    "partial",
    "full",
    "counted",
    "power_only",
    "joins",
    "waiting_since",
    "weight_zero",
    "not_below_on",
    "wait_above_grade",
    "restore_conflict",
    "hidden_conflict",
    # the measure in per cent, and the home's limit by per cent
    "fill",
    "part",
    "limit_pct",
    # the points, and the settings by per cent
    "points",
    "end_pct",
    "end_too_high",
    "own_pct",
    "alone_by",
    # the least request that counted, and an end told as what is left to it
    "own_too_low",
    "to_end_w",
}
"""Names no key of any translation may have any more."""
OBSERVING = {
    "en.json": ("observ", "sends nothing"),
    "pl.json": ("obserw", "nic nie wysy"),
}
"""What no visible text may say any more: the plugin only observes, or sends nothing (the plan names
"observ", "sends nothing", "obserw" and "nic nie wysyła"; the Polish is cut so that no form of the
verb slips past)."""


def found_in(texts: dict[str, str], words: tuple[str, ...]) -> list[str]:
    """The keys of the texts that hold one of the words, in any letter case."""
    return sorted(key for key, text in texts.items() if any(w in text.lower() for w in words))


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_no_key_is_left_for_a_code_that_is_gone(language: str) -> None:
    left = GONE_NAMES & segments(tree_of(language))
    assert left == set(), left


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_no_visible_text_still_says_the_plugin_only_observes_or_sends_nothing(
    language: str,
) -> None:
    words = OBSERVING.get(language, ())
    texts = flatten(tree_of(language))
    assert found_in(texts, words) == []


def test_the_check_for_the_observing_words_finds_each_of_them() -> None:
    """Negative: the check itself — a text that says it, in either language, is found."""
    texts = {
        "a": "The plugin only observes.",
        "b": "It Sends Nothing to the boiler.",
        "c": "Wtyczka tylko obserwuje.",
        "d": "Nic nie wysyła do kotła.",
        "e": "The plugin decides about the boiler.",
    }
    assert found_in(texts, OBSERVING["en.json"]) == ["a", "b"]
    assert found_in(texts, OBSERVING["pl.json"]) == ["c", "d"]


def test_the_check_for_gone_names_finds_a_key_at_any_depth() -> None:
    tree = {"issues": {"start_waiting": {"title": "x"}}, "entity": {"a": {"mode": {"name": "y"}}}}
    assert GONE_NAMES & segments(tree) == {"start_waiting", "mode"}
    assert GONE_NAMES & segments({"a": {"mode_unknown": "z"}}) == set()  # a name, not a part of one


def test_no_text_calls_the_plugins_answer_the_start_up_or_a_settling() -> None:
    """The en source: nothing about the start-up wait or settling is left."""
    texts = flatten(SOURCE)
    assert found_in(texts, ("start-up", "start up", "settle", "settling")) == []


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_setups_notice_stands_on_the_page_with_create(language: str) -> None:
    """The notice is in the menu's description, between the checks and the parts, and the checks
    and the state stay its placeholders; the options' menu has no such notice."""
    tree = tree_of(language)
    text = tree["config"]["step"]["menu"]["description"]
    assert placeholders(text) == {"checks", "state"}
    assert text.index("{checks}") < text.index("**") < text.index("{state}")
    assert text.count("**") == 2  # one bold sentence
    assert "**" not in tree["options"]["step"]["init"]["description"]


def test_the_setups_notice_says_what_the_plan_says() -> None:
    text = SOURCE["config"]["step"]["menu"]["description"]
    bold = text.split("**")[1]
    assert bold == ("After “Create” the plugin decides about the boiler at once.")
    for sentence in (
        f"It needs Versatile Thermostat {VT_REQUIRED} or newer; "
        "with an older one Repairs will say so.",
        "Set safe thresholds in Versatile Thermostat: they decide when the plugin does not work.",
    ):
        assert sentence in text, sentence


def test_the_polish_notice_has_the_same_three_claims() -> None:
    """Checked by its anchors only: the create button and "at once", Repairs when it cannot, the
    safe thresholds as the fall-back. (The sentence on a zone without current data left the notice
    with plan J.1.)"""
    text = tree_of("pl.json")["config"]["step"]["menu"]["description"]
    bold = text.split("**")[1]
    assert "„Utwórz”" in bold
    assert "od razu" in bold  # at once
    assert "Napraw" in text  # Repairs
    assert "progi" in text  # the thresholds
    assert "bezpieczne" in text  # safe
    assert "bez aktualnych danych" not in text


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_markup_of_every_text_is_the_same_in_every_language(language: str) -> None:
    """Bold marks, new lines and quotation marks of Home Assistant's markdown: as many in each
    language as in the source, so that no text loses a line or a bold part in translation."""
    source, other = flatten(SOURCE), flatten(tree_of(language))
    for key, text in source.items():
        assert text.count("**") == other[key].count("**"), key
        assert text.count("\n") == other[key].count("\n"), key


def test_the_options_menu_says_saving_applies_everything_at_once() -> None:
    text = text_at("options", "step", "init", "description")
    assert "“Save and finish”" in text
    assert "Changes work at once after “Save and finish”." in text
    assert "Closing the window discards them." in text
    assert placeholders(text) == {"checks", "state"}


def test_the_check_lines_of_the_control_say_what_the_plan_says() -> None:
    options = SOURCE["selector"]["vt_check"]["options"]
    assert "both commands" in options["boiler_found"]
    assert "no command" in options["boiler_not_configured"]
    assert "one of its two commands" in options["boiler_command_missing"]
    assert "asks this plugin about the boiler" in options["decider_ready"]  # §17.5: VT asks
    assert "cannot ask the plugin" in options["decider_unsupported"]
    assert "Update" in options["decider_unsupported"]
    assert "Another plugin" in options["decider_taken"]
    assert "has not asked" in options["decider_waiting"]
    assert "boiler_missing" not in options  # gone: a missing boiler is its commands now
    for code in ("decider_ready", "decider_unsupported", "decider_taken", "decider_waiting"):
        assert placeholders(options[code]) == set(), code


def test_each_check_line_has_a_text_in_every_language() -> None:
    for language in ALL_LANGUAGES:
        options = tree_of(language)["selector"]["vt_check"]["options"]
        assert set(options) == {code.value for code in VtCheck}, language
        assert all(text.strip() for text in options.values()), language


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_every_code_an_entity_can_show_has_a_text_in_every_language(language: str) -> None:
    """The heat call's reasons, controls and on/off states; the zones' rules, roles, blocks,
    problems and never-reasons; each entity's states — in the language, not only in the source."""
    entities = tree_of(language)["entity"]
    heat = entities["binary_sensor"]["heat_call"]["state_attributes"]
    for name, expected in HEAT_CALL_STATES.items():
        if expected is not None:
            assert set(heat[name]["state"]) == expected, (language, name)
    zone = entities["sensor"]["zone_request"]["state_attributes"]
    for name, expected in ZONE_STATES.items():
        if expected is not None:
            assert set(zone[name]["state"]) == expected, (language, name)
    for (domain, key), states in STATES_OF.items():
        assert set(entities[domain][key]["state"]) == states, (language, domain, key)


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_every_repair_the_code_can_raise_has_its_text_in_every_language(language: str) -> None:
    issues = tree_of(language)["issues"]
    assert set(issues) == issue_keys()
    for key in issue_keys():
        assert issues[key]["title"].strip(), (language, key)
    for key in issue_keys() - FIXABLE_KEYS:
        assert issues[key]["description"].strip(), (language, key)


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_control_attribute_names_say_whose_thresholds_and_whose_command(language: str) -> None:
    """VT's thresholds and VT's last boiler command: the names are VT's, in both languages."""
    attributes = tree_of(language)["entity"]["binary_sensor"]["heat_call"]["state_attributes"]
    for name in ("control", "vt_thresholds", "vt_boiler"):
        assert attributes[name]["name"].strip(), (language, name)
        assert "Versatile Thermostat" in attributes[name]["name"] or name == "control"
    assert set(attributes["control"]["state"]) == values(ControlState)


# --- the texts of the review (plan-0.1-g §17.3 to §17.5) -----------------------------------------


def heat_attributes(language: str) -> dict[str, Any]:
    node = tree_of(language)["entity"]["binary_sensor"]["heat_call"]["state_attributes"]
    assert isinstance(node, dict)
    return node


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_state_of_the_boiler_command_is_told_to_be_the_one_before_vts_last_question(
    language: str,
) -> None:
    """§17.5: ``vt_boiler`` is the command before VT's last question (not its state now)."""
    name = heat_attributes(language)["vt_boiler"]["name"].lower()
    assert ("before" in name and "question" in name) or ("przed" in name and "pytani" in name)


def test_the_check_line_of_a_ready_decider_says_vt_asks_this_plugin() -> None:
    assert SOURCE["selector"]["vt_check"]["options"]["decider_ready"].endswith(
        "asks this plugin about the boiler."
    )
    pl = tree_of("pl.json")["selector"]["vt_check"]["options"]["decider_ready"]
    assert "pyta" in pl
    assert "kocioł" in pl


# --- the names the texts quote, and the unit no text fixes (plan J.1, J.4) ------------------------

LABEL_KEY = re.compile(r"(^|\.)(title|name|submit)$|\.data\.[^.]+$|\.menu_options\.[^.]+$")
"""The keys that hold a label or a title the user sees: step and section titles, field labels,
menu items, a form's button."""
QUOTED = {"en.json": re.compile(r"“([^”]+)”"), "pl.json": re.compile(r"„([^”]+)”")}
VT_NAMES = {
    "en.json": {"Safety delay", "Device power", "Activation delay", "Power activation threshold"},
    "pl.json": {
        "Zwłoka trybu bezpiecznego",
        "Moc urządzenia",
        "Opóźnienie załączenia",
        "Power activation threshold",
    },
}
"""Versatile Thermostat's own names, which our texts quote so that the user finds them there (the
threshold is an entity, and VT has one name for it in every language)."""
UNIT_PATTERNS = (
    re.compile(r"°"),
    re.compile(r"(?<![\w{])K(?![\w}])"),
    re.compile(r"\b(kelvin|celsius|fahrenheit)\w*", re.IGNORECASE),
)
PLAN_ERRORS = [
    "out_of_range",
    "not_chosen",
    "own_too_high",
    "own_needless",
    "own_no_room",
]
"""The errors both flows carry, beside the pump's two."""


def quoted_names(language: str) -> list[tuple[str, str]]:
    """Every name a text of ours puts between quotation marks, with the key of the text; a name
    with a placeholder (``“{field}”``) is filled in by the flow and checked there."""
    found = []
    for key, text in flatten(tree_of(language)).items():
        if LABEL_KEY.search(key):
            continue
        for name in QUOTED[language].findall(text):
            if "{" not in name:
                found.append((key, name))
    return found


@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_every_name_a_text_quotes_exists_as_a_label_or_a_title(language: str) -> None:
    """A user told to open “Small zones” or to change “Start from” finds that name on a page:
    every quoted name of an error, a description or a repair is a title, a menu item, a section's
    name or a field's label of the same language, or one of Versatile Thermostat's own."""
    tree = flatten(tree_of(language))
    known = {text for key, text in tree.items() if LABEL_KEY.search(key)} | VT_NAMES[language]
    # a choice a repair tells the user to make is a name on a page too
    known |= {text for key, text in tree.items() if key.startswith("selector.start_by.options.")}
    quoted = quoted_names(language)
    assert len(quoted) > 5  # the check really reads the texts
    for key, name in quoted:
        assert name in known, (language, key, name)


def test_the_check_of_quoted_names_finds_a_name_that_is_no_label() -> None:
    """The check above is not blind: a name nobody labels is not in its set of known names, and
    Versatile Thermostat's is there only through the short list."""
    tree = flatten(tree_of("en.json"))
    known = {text for key, text in tree.items() if LABEL_KEY.search(key)}
    assert "Zones" in known
    assert "Not a name of any page" not in known
    assert "Safety delay" not in known
    assert ("issues.safety_delay_missing.description", "Safety delay") in quoted_names("en.json")


def has_a_unit(text: str) -> bool:
    return any(pattern.search(text) for pattern in UNIT_PATTERNS)


@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_no_text_fixes_a_unit_of_temperature(language: str) -> None:
    """J.4: the form tells the user's own unit through its placeholders; no text of ours says
    "K", "°C" or "°F"."""
    for key, text in flatten(tree_of(language)).items():
        assert not has_a_unit(text), (language, key, text)


def test_the_unit_check_finds_each_unit_and_spares_the_placeholders() -> None:
    for text in ("0.3 K", "2 °C", "70 °F", "in Kelvin", "in Celsius", "Fahrenheit"):
        assert has_a_unit(text), text
    for text in ("{gap}", "{very_cold}", "Keep heating above", "kocioł", "Kiedy grzać"):
        assert not has_a_unit(text), text


@pytest.mark.parametrize("language", ["en.json", "pl.json"])
@pytest.mark.parametrize("code", PLAN_ERRORS)
def test_the_errors_of_the_plan_are_in_both_flows_and_the_gone_ones_are_not(
    language: str, code: str
) -> None:
    tree = tree_of(language)
    for kind in KINDS:
        errors = tree[kind]["error"]
        assert errors[code].strip(), (language, kind, code)
        assert not {"wait_not_above_release", "stale_default_above_max"} & set(errors)


# --- the settings' texts are short ----------------------------------------------------------------

PARAGRAPH = re.compile(r"\n\n")
A_PICTURE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
A_NOTE = re.compile(r"\{\w+\}")


def own_sentences(text: str) -> list[str]:
    """The sentences of a text, without its picture and the notes the plugin fills in."""
    bare = [A_NOTE.sub("", A_PICTURE.sub("", part)).strip() for part in PARAGRAPH.split(text)]
    return [one for part in bare for one in SENTENCE_END.split(part) if one.strip("* ")]


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_settings_say_each_field_in_a_few_short_sentences(language: str) -> None:
    """A form is read at a glance: the details stand in the guide. At most three sentences and
    220 characters to a field; the page's own words at most six sentences, with one picture."""
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    for kind in KINDS:
        for step in STEPS_WITH_FIELDS:
            node = data[kind]["step"][step.value]
            for key, text in descriptions_of(node).items():
                said = own_sentences(text)
                assert len(said) <= 3, (key, said)
                assert sum(map(len, said)) <= 220, (key, sum(map(len, said)))
                assert not A_PICTURE.search(text), key
            assert len(own_sentences(node["description"])) <= 6
            assert len(A_PICTURE.findall(node["description"])) <= 1
            for name, part in node.get("sections", {}).items():
                assert len(own_sentences(part["description"])) <= 3, name
                assert len(part["description"]) <= 220, name


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_a_sections_text_holds_no_markup(language: str) -> None:
    """Home Assistant draws a section's description as plain text: a bold mark, a new line or a
    picture would stand there as written. The line put into it is under the same rule."""
    tree = tree_of(language)
    texts = dict(tree["selector"]["threshold_note"]["options"])
    for kind in KINDS:
        for step in STEPS_WITH_FIELDS:
            for name, part in tree[kind]["step"][step.value].get("sections", {}).items():
                texts[f"{kind}.{step.value}.{name}"] = part["description"]
    for key, text in texts.items():
        for mark in ("**", "\n", "![", "`"):
            assert mark not in text, (key, mark)


NOTES = ("threshold_note", "alone", "auto_note", "relay_note", "way_note")
"""The lines the plugin puts into a field's or a section's text as the form is filled in."""


@pytest.mark.parametrize("language", ALL_LANGUAGES)
@pytest.mark.parametrize("selector", NOTES)
def test_the_lines_put_into_a_fields_text_are_as_short_as_the_text(
    selector: str, language: str
) -> None:
    for code, text in tree_of(language)["selector"][selector]["options"].items():
        assert text.strip(), code
        assert len(SENTENCE_END.split(text.strip())) <= 3, (code, text)
        assert len(text) <= 220, (code, len(text))


# --- watts and temperature, never points or per cent ---------------------------------------------

ALONE_PLACEHOLDERS = {
    "reaches": {"power", "threshold"},
    "never": {"power", "threshold"},
    "never_many": {"zones"},
    "off": NO_PLACEHOLDER,
    "unknown": NO_PLACEHOLDER,
    "no_power": NO_PLACEHOLDER,
}
THRESHOLD_PLACEHOLDERS = {"set": {"power"}, "off": NO_PLACEHOLDER, "unknown": NO_PLACEHOLDER}
ERROR_PLACEHOLDERS = {
    "own_too_high": {"field", "high"},
    "own_needless": {"field", "threshold"},
    "own_no_room": {"threshold"},
    "not_given": {"field"},
    "own_not_all": {"field", "zones"},
    "no_percent": {"zones"},
}
NOT_FOR_THE_USER = {
    "en.json": re.compile(r"\b(votes?|voting|bars?|weigh(s|t|ts|ed|ing)?)\b", re.IGNORECASE),
    "pl.json": re.compile(
        r"\b(głos\w*|pas(ek|ka|ku|kiem|ki|ków|kami|kach)|wag(a|i|ę|ą|om|ami|ach))\b", re.IGNORECASE
    ),
}
"""Words of the rules before, of the chart's drawing and of the code."""
POINTS = {
    "en.json": re.compile(r"\bpoints?\b", re.IGNORECASE),
    "pl.json": re.compile(r"punkt", re.IGNORECASE),
}
IN_PER_CENT = {
    "en.json": re.compile(r"%|\bper ?cent", re.IGNORECASE),
    "pl.json": re.compile(r"%|\bprocent", re.IGNORECASE),
}
DECIMAL_MARK = {"widgets.dashboard.settings.not_a_number"}
"""Where "point" is the mark before a number's decimals, not a measure."""
PER_CENT_ALLOWED = {
    # VT's own reading of what a regulator asks for: no limit of the plugin's
    "entity.sensor.zone_request.state_attributes.demand.name",
    # the check of a zone that keeps asking: a share of its running time
    "entity.sensor.zone_request.state_attributes.asking_share.name",
    "issues.zone_rogue.fix_flow.step.confirm.description",
}
"""Where per cent stands and is no limit and no request of the plugin's."""
A_VALVE = re.compile(r"valve|zaw[oó]r", re.IGNORECASE)
"""A valve's opening is told in per cent."""
REASONS = ("alone", "together", "below_limit", "not_alone")


def visible_texts(language: str) -> dict[str, str]:
    """Every text of the plugin and of its widgets and cards, without the placeholders: what a
    figure brings with it is filled in later."""
    widgets = TRANSLATIONS.parents[2] / "frontend" / "translations" / language
    found = flatten(tree_of(language))
    found |= flatten(json.loads(widgets.read_text(encoding="utf-8")), "widgets")
    return {key: PLACEHOLDER.sub("", text) for key, text in found.items()}


def points_in(texts: dict[str, str], language: str) -> list[str]:
    return sorted(
        key
        for key, text in texts.items()
        if key not in DECIMAL_MARK and POINTS[language].search(text)
    )


def per_cents_in(texts: dict[str, str], language: str) -> list[str]:
    return sorted(
        key
        for key, text in texts.items()
        if key not in PER_CENT_ALLOWED
        and IN_PER_CENT[language].search(text)
        and not A_VALVE.search(text)
    )


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_no_translation_panel_text_or_entity_name_measures_in_points(language: str) -> None:
    assert points_in(visible_texts(language), language) == []


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_no_limit_and_no_request_is_told_in_per_cent(language: str) -> None:
    assert per_cents_in(visible_texts(language), language) == []


@pytest.mark.parametrize(
    ("language", "bad", "good"),
    [
        (
            "en.json",
            ["The zone has 100 points", "One point", "from 30 %", "30 per cent", "Percent"],
            ["1500 W", "a disappointment", "The valve is 30 % open"],
        ),
        (
            "pl.json",
            ["Strefa ma 100 punktów", "Punkty razem", "od 30 %", "według procentów"],
            ["1500 W", "Zawór otwarty w 30 %"],
        ),
    ],
)
def test_the_checks_of_the_measures_words_find_each_and_spare_the_others(
    language: str, bad: list[str], good: list[str]
) -> None:
    for said in bad:
        texts = {"some.key": said}
        assert points_in(texts, language) or per_cents_in(texts, language), said
    for said in good:
        texts = {"some.key": said}
        assert not points_in(texts, language), said
        assert not per_cents_in(texts, language), said


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_no_text_speaks_of_votes_a_bar_or_a_weight(language: str) -> None:
    texts = visible_texts(language)
    found = [key for key, text in texts.items() if NOT_FOR_THE_USER[language].search(text)]
    assert found == []


@pytest.mark.parametrize("language", ALL_LANGUAGES)
@pytest.mark.parametrize("reason", REASONS)
def test_every_reason_of_the_two_sums_has_its_text(language: str, reason: str) -> None:
    text = flatten(tree_of(language))[f"{HEAT_CALL_ATTRIBUTES}.reason.state.{reason}"]
    assert text.strip()
    assert not placeholders(text)


@pytest.mark.parametrize("language", ALL_LANGUAGES)
@pytest.mark.parametrize(
    "path",
    [
        ("binary_sensor", "heat_call", "asked_w"),
        ("binary_sensor", "heat_call", "end_w"),
        ("binary_sensor", "heat_call", "vt_power_threshold"),
        ("sensor", "zone_request", "asked_w"),
        ("sensor", "zone_request", "power_w"),
        ("sensor", "zone_request", "own_limit_w"),
        ("sensor", "zone_request", "end_w"),
    ],
    ids=lambda path: f"{path[1]}-{path[2]}",
)
def test_the_name_of_a_figure_in_watts_says_w(language: str, path: tuple[str, str, str]) -> None:
    domain, key, attribute = path
    name = entity_node(domain, key, language)["state_attributes"][attribute]["name"]
    assert "(W)" in name, name


@pytest.mark.parametrize(
    ("language", "word"), [("en.json", "by the power"), ("pl.json", "według mocy")]
)
def test_the_way_by_the_regulators_request_is_named_by_power(language: str, word: str) -> None:
    node = entity_node("sensor", "zone_request", language)["state_attributes"]["way"]["state"]
    assert node["percent"].lower() == ("by power" if language == "en.json" else word)
    selectors = tree_of(language)["selector"]
    assert word in selectors["way"]["options"]["percent"].lower()


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_lines_of_a_zone_by_power_carry_their_figures_and_no_others(language: str) -> None:
    selectors = tree_of(language)["selector"]
    for selector, expected in (
        ("alone", ALONE_PLACEHOLDERS),
        ("threshold_note", THRESHOLD_PLACEHOLDERS),
    ):
        found = {code: placeholders(text) for code, text in selectors[selector]["options"].items()}
        assert set(found) == set(expected), selector
        for code, names in found.items():
            if code == "unknown":
                assert names <= {"power"}, selector
            else:
                assert names == expected[code], (selector, code)
    assert set(selectors["start_by"]["options"]) == {"together", "alone_from", "helps"}
    assert "alone_by" not in selectors
    assert set(selectors["relay_note"]["options"]) == {"on_time", "from"}
    for text in selectors["relay_note"]["options"].values():
        assert placeholders(text) == {"n"}


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_pages_show_the_lines_the_plugin_fills_in(language: str) -> None:
    tree = tree_of(language)
    for kind in KINDS:
        steps = tree[kind]["step"]
        home = steps["home"]
        assert placeholders(home["description"]) == {"power_note", "pictures"}
        assert list(home["sections"]) == ["temperature", "power", "held_off", "common"]
        by_power = home["sections"]["power"]
        assert placeholders(by_power["description"]) == {"threshold_note"}
        assert set(by_power["data"]) == set(by_power["data_description"]) == {"hysteresis_w"}
        assert placeholders(by_power["data_description"]["hysteresis_w"]) == set()
        assert "lasts_min" in home["sections"]["temperature"]["data"]
        assert "lasts_min" not in home["sections"]["common"]["data"]
        described = steps["zone"]["data_description"]
        assert placeholders(described["start_by"]) == {"alone", "relay_note_w"}
        assert placeholders(described["limit_by"]) == {"auto", "relay_note"}
        assert placeholders(described["own_w"]) == set()
        assert steps["zone"]["data"]["start_by"].strip()
        assert steps["zone"]["data"]["own_w"].strip()


@pytest.mark.parametrize(
    ("language", "word", "cost"),
    [("en.json", "hysteresis", "longer"), ("pl.json", "histereza", "dłużej")],
)
def test_the_hysteresis_says_where_a_call_by_power_ends_and_what_more_of_it_costs(
    language: str, word: str, cost: str
) -> None:
    """The example is the difference it names; a zone's own watts and a zone heated on alone point
    to the same setting, by its name."""
    tree = tree_of(language)
    for kind in KINDS:
        steps = tree[kind]["step"]
        by_power = steps["home"]["sections"]["power"]
        text = by_power["data_description"]["hysteresis_w"]
        start, less, end = (int(number) for number in re.findall(r"(\d+) W", text))
        assert start - less == end
        assert cost in text
        assert tree["selector"]["start_by"]["options"]["alone_from"] in text
        assert by_power["data"]["hysteresis_w"].lower() == word
        described = steps["zone"]["data_description"]
        assert word in described["own_w"]
        assert steps["home"]["title"] in described["own_w"]
        assert word in described["keep"]


@pytest.mark.parametrize("language", ALL_LANGUAGES)
@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("code", sorted(ERROR_PLACEHOLDERS))
def test_the_errors_of_own_watts_name_their_figure(language: str, kind: str, code: str) -> None:
    assert placeholders(tree_of(language)[kind]["error"][code]) == ERROR_PLACEHOLDERS[code]


@pytest.mark.parametrize(
    ("language", "ways_out"),
    [
        ("en.json", ("power threshold", "by power", "by temperature")),
        ("pl.json", ("progu mocy", "według mocy", "według temperatury")),
    ],
)
def test_the_repair_of_a_missing_threshold_names_the_zones_and_the_ways_out(
    language: str, ways_out: tuple[str, ...]
) -> None:
    tree = tree_of(language)
    text = tree["issues"]["power_threshold_missing"]["description"]
    assert placeholders(text) == {"zones"}
    assert "Versatile Thermostat" in text
    for way_out in ways_out:
        assert way_out in text.lower(), way_out
    assert tree["selector"]["start_by"]["options"]["alone_from"] in text


@pytest.mark.parametrize("language", ALL_LANGUAGES)
@pytest.mark.parametrize(
    "key", ["power_missing", "power_needed", "power_threshold_missing", "power_threshold_high"]
)
def test_the_repairs_of_the_watts_have_their_placeholders_in_every_language(
    language: str, key: str
) -> None:
    node = tree_of(language)["issues"][key]
    assert set(node) == {"title", "description"}
    assert placeholders(node["title"]) == set()  # the assistants are told the title alone
    assert placeholders(node["description"]) == ISSUE_PLACEHOLDERS[key]
    for name in ISSUE_PLACEHOLDERS[key] - {"zones"}:
        assert "{" + name + "} W" in node["description"], name  # whole watts, and said so


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_repairs_of_the_watts_are_told_apart_by_their_titles(language: str) -> None:
    issues = tree_of(language)["issues"]
    titles = [node.get("title", "") for node in issues.values()]
    assert len(set(titles)) == len(titles)


@pytest.mark.parametrize(
    ("language", "word"), [("en.json", "power threshold"), ("pl.json", "próg mocy")]
)
def test_an_off_threshold_is_told_with_its_cost_where_it_is_set(language: str, word: str) -> None:
    """On "Home": the threshold is off now, and only a zone with watts of its own starts."""
    tree = tree_of(language)
    home = tree["options"]["step"]["home"]["sections"]["power"]["description"]
    assert word in home.lower()
    assert "Versatile Thermostat" in home
    line = tree["selector"]["threshold_note"]["options"]["off"]
    assert {"en.json": "boiler", "pl.json": "kocioł"}[language] in line
    assert line != tree["selector"]["threshold_note"]["options"]["unknown"]


# --- many zones at once ---------------------------------------------------------------------------

MISFITS = {
    "no_percent": {"zone"},
    "own_too_high": {"zone", "high"},
}
"""The lines that name a zone which does not fit, each with what it brings."""


def test_the_page_of_many_shares_only_its_watts_with_a_zones_page() -> None:
    keys = [field.key for field in MANY_FIELDS]
    assert len(keys) == len(set(keys))
    assert set(keys) & {field.key for field in (*FIELDS, *ZONE_FIELDS)} == {"own_w"}
    assert "zones" not in keys  # the zones to tick are no setting


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_choices_of_many_and_the_lines_of_misfits_have_their_texts(language: str) -> None:
    selectors = tree_of(language)["selector"]
    choices = selectors["set_to"]["options"]
    assert set(choices) == set(MANY_FIELDS[0].choices) == {"together", "alone_from", "temperature"}
    assert all(text.strip() and not placeholders(text) for text in choices.values())
    assert len(set(choices.values())) == len(choices)
    lines = selectors["misfit"]["options"]
    assert {code: placeholders(text) for code, text in lines.items()} == MISFITS
    for code in ("many", "not_set", "power_missing"):
        text = selectors["zone_line"]["options"][code]
        assert text.strip(), code
        assert not placeholders(text), code


@pytest.mark.parametrize("language", ALL_LANGUAGES)
@pytest.mark.parametrize("kind", KINDS)
def test_the_page_of_many_has_its_button_and_the_placeholders_the_flow_fills(
    language: str, kind: str
) -> None:
    node = tree_of(language)[kind]["step"]["many"]
    assert node["submit"].strip()
    assert node["title"].strip()
    assert placeholders(node["title"]) == set()
    assert placeholders(node["description"]) == {"done", "all", "power_note"}
    described = node["data_description"]
    assert placeholders(described["set_to"]) == {"threshold_note", "weak_note"}
    assert placeholders(described["own_w"]) == set()


@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_repair_of_a_missing_way_names_the_page_of_many(language: str) -> None:
    tree = tree_of(language)
    title = tree["config"]["step"]["many"]["title"]
    assert title == tree["selector"]["zone_line"]["options"]["many"]  # one name for the page
    assert title in tree["issues"]["way_missing"]["description"]


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_repair_of_a_cold_zone_names_the_hold_among_its_causes(language: str) -> None:
    said = {"en.json": "holds the heating off", "pl.json": "ogrzewanie wstrzymuje encja"}
    text = tree_of(language)["issues"]["zone_cold"]["description"]
    assert said[language] in text


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_repair_of_the_hold_names_no_entity(language: str) -> None:
    node = tree_of(language)["issues"]["held_off_unreadable"]
    assert placeholders(node["title"]) == placeholders(node["description"]) == set()
