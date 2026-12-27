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

from custom_components.vtherm_fine_grained_demand import repairs as repairs_module
from custom_components.vtherm_fine_grained_demand.config_flow import MenuState, VtCheck, ZonesNote
from custom_components.vtherm_fine_grained_demand.const import VT_REQUIRED
from custom_components.vtherm_fine_grained_demand.core.compare import Agreement
from custom_components.vtherm_fine_grained_demand.core.heat import HeatReason, Pump
from custom_components.vtherm_fine_grained_demand.core.house import HouseReason, Outcome, Role
from custom_components.vtherm_fine_grained_demand.core.never import NeverCall
from custom_components.vtherm_fine_grained_demand.core.reading import Problem
from custom_components.vtherm_fine_grained_demand.core.zone import Block, Reason
from custom_components.vtherm_fine_grained_demand.entity import (
    FAILED_REASON,
    NOT_READABLE_REASON,
    PowerCriterion,
    ZoneRequest,
)
from custom_components.vtherm_fine_grained_demand.options import (
    ALONE,
    FIELDS,
    LEVEL,
    POWER_OFF_SHARE,
    RESTORE,
    OptionError,
    Step,
)
from custom_components.vtherm_fine_grained_demand.runtime import ControlState
from custom_components.vtherm_fine_grained_demand.vt_boundary import ThresholdResult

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
    Step.ADVANCED_HEAT,  # plan K: the heat sensor's page, last
]
SHARED_STEPS = [*(step.value for step in STEPS_WITH_FIELDS), "advanced"]
"""The steps both flows have (the main menus differ: ``menu`` against ``init``)."""
MAIN_MENU = {
    "config": ("menu", {"general", "general_hidden", "when", "advanced", "finish", "incomplete"}),
    "options": ("init", {"general", "general_hidden", "when", "advanced", "save"}),
}
SUB_MENU = {"advanced_requests", "advanced_call", "zones", "advanced_heat", "back"}
"""The Advanced sub-menu (J.4): small zones moved in, the stale page is gone; plan K adds the heat
sensor's page."""


def step_fields(step: Step) -> set[str]:
    """The keys a step's form has: the table's, and the two the table does not hold."""
    special = {Step.GENERAL: {LEVEL, RESTORE}, Step.ZONES: {ALONE}}.get(step, set())
    return special | {field.key for field in FIELDS if field.step is step}


def step_sections(step: Step) -> dict[str, set[str]]:
    """The sections a step's form has, each with the keys of its fields (the table's)."""
    found: dict[str, set[str]] = {}
    for field in FIELDS:
        if field.step is step and field.section is not None:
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
    keys = [field.key for field in FIELDS]
    assert len(keys) == len(set(keys))
    assert {field.step for field in FIELDS} <= set(STEPS_WITH_FIELDS)
    assert all(step_fields(step) for step in STEPS_WITH_FIELDS)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("step", STEPS_WITH_FIELDS)
def test_a_step_translates_exactly_its_fields(kind: str, step: Step) -> None:
    node = text_at(kind, "step", step.value)
    expected = step_fields(step)
    labels, described = labels_of(node), descriptions_of(node)
    assert set(labels) == expected
    assert set(described) == expected
    for key in expected:
        assert labels[key].strip(), key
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
    assert set(node.get("data_description", {})) == outside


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
    sub = text_at(kind, "step", "advanced", "menu_options")
    assert set(sub) == SUB_MENU
    assert all(isinstance(text, str) and text.strip() for text in sub.values())


@pytest.mark.parametrize("kind", KINDS)
def test_the_heat_page_has_no_section_and_its_menu_item_names_its_title(kind: str) -> None:
    """Plan K §7: two fields on a page of their own, no section; the sub-menu's item says what
    the page's title says, so the user finds the page by the name."""
    assert step_sections(Step.ADVANCED_HEAT) == {}
    assert step_fields(Step.ADVANCED_HEAT) == {"overrun_min", "pump_entity"}
    node = text_at(kind, "step", "advanced_heat")
    assert "sections" not in node
    item = text_at(kind, "step", "advanced", "menu_options", "advanced_heat")
    assert item == node["title"]
    assert item.strip()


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
    section = data[kind]["step"]["advanced_requests"]["sections"]["power"]
    text = section["data_description"]["power_off_w"]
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


# --- the entities' texts (E3a, plan-0.1-e3 §6.11, §8.5) -------------------------------------------


def values(enum: Any) -> set[str]:
    return {member.value for member in enum}


HEAT_CALL_STATES: dict[str, set[str] | None] = {
    "answer": values(Outcome),
    "reason": {*values(HouseReason), FAILED_REASON, NOT_READABLE_REASON},
    "control": values(ControlState),
    "vt_thresholds": {"on", "off"},
    "vt_boiler": {"on", "off"},
    "requests": None,
    "power_criterion": values(PowerCriterion),
    "zones_calling": None,
    "zones_not_open": None,
    "zones_unreadable": None,
    "zones_counted": None,
    "zones_joining": None,  # plan I §5.5, after ``zones_not_open``
}
"""Each attribute of the heat call, with the values whose texts it needs (None: a number or a
list, no state text)."""
ZONE_STATES: dict[str, set[str] | None] = {
    "rule": values(Reason),
    "role": values(Role),
    "blocked": values(Block),
    "problem": values(Problem),
    "alone": None,
    "may_call": None,  # plan I §5.5: the zone's switch, after ``alone``
    "open": None,
    "demand": None,
    "shortfall": None,
    "temperature_unit": None,  # plan J.1: the unit the shortfall is in
    "waiting_since": None,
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
    assert set(tree) == {"binary_sensor", "sensor", "switch"}
    assert set(tree["binary_sensor"]) == {"heat_call", "heat_unavailable"}
    assert set(tree["switch"]) == {"zone_may_call"}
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
    assert placeholders(entity_node("switch", "zone_may_call")["name"]) == {"zone"}
    found = {
        key: placeholders(text)
        for key, text in flatten(SOURCE["entity"]).items()
        if placeholders(text)
    }
    assert found == {
        "sensor.zone_request.name": {"zone"},
        "switch.zone_may_call.name": {"zone"},
    }


def test_the_switch_has_a_name_and_no_state_text_of_its_own() -> None:
    """Home Assistant gives a switch "on" and "off"; the plugin adds no state text."""
    for language in ("en.json", *LANGUAGES):
        node = entity_node("switch", "zone_may_call", language)
        assert set(node) == {"name"}, language


def test_the_heat_calls_attribute_names_say_what_the_plan_says() -> None:
    """The zone list is "Zones asking (open)" (E3-36): its words, not a copy of the sentence."""
    attributes = entity_node("binary_sensor", "heat_call")["state_attributes"]
    calling = attributes["zones_calling"]["name"].lower()
    not_open = attributes["zones_not_open"]["name"].lower()
    assert "asking" in calling
    assert "open" in calling
    assert "not" in not_open
    assert attributes["zones_calling"]["name"] != attributes["zones_not_open"]["name"]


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


@pytest.mark.parametrize("language", ["en.json", *LANGUAGES])
def test_no_entity_or_issue_text_holds_a_digit(language: str) -> None:
    """No default number in any text (D7 is pending), the mock-up's numbers included. The one
    exception is the plan's own: ``delays_add_up`` tells the user they can set VT's delay to 0
    (plan J.1's table), a value that is no default of the plugin."""
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    for tree in ("entity", "issues"):
        for key, text in flatten(data.get(tree, {}), tree).items():
            if key == "issues.delays_add_up.description":
                text = re.sub(r"(?<![\d.,])0(?!\d|[.,]\d)", "", text, count=1)
            assert not re.search(r"\d", text), (language, key, text)


@pytest.mark.parametrize("language", ["en.json", *LANGUAGES])
def test_the_one_digit_the_delays_text_holds_is_a_zero(language: str) -> None:
    """The exception above is exactly one zero, no other number."""
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    text = data["issues"]["delays_add_up"]["description"]
    assert re.findall(r"\d+", text) == ["0"]


@pytest.mark.parametrize("language", ["en.json", *LANGUAGES])
def test_no_entity_or_issue_text_says_room(language: str) -> None:
    """ "Zone" (Polish "strefa"), never "room" (§15)."""
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    for tree in ("entity", "issues"):
        for key, text in flatten(data.get(tree, {}), tree).items():
            assert "room" not in text.lower(), (language, key)
            assert not re.search(r"\bpok[oó][jiu]", text.lower()), (language, key)


def test_there_is_no_text_for_a_zone_weight_repair() -> None:
    """The weight is not a form field in 0.1 (E3-29): only the sensor's `never` state names it."""
    assert "zone_weight_zero" not in SOURCE.get("issues", {})
    assert (
        NeverCall.WEIGHT_ZERO.value
        in entity_node("sensor", "zone_request")["state_attributes"]["never"]["state"]
    )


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
ITEM_I_TEXTS: dict[tuple[str, ...], dict[str, str]] = {
    ("entity", "switch", "zone_may_call", "name"): {
        "en.json": "{zone} may call the boiler",
        "pl.json": "Strefa {zone} może wzywać kocioł",
    },
    (*ZONE_REQUEST, "rule", "state", "very_cold"): {
        "en.json": "Very cold: asks until it has warmed up",
        "pl.json": "Bardzo zimna: prosi, aż się dogrzeje",
    },
    (*ZONE_REQUEST, "role", "state", "joins"): {
        "en.json": (
            "Asks, but may not call the boiler alone now: counts once an open zone that may "
            "call asks too"
        ),
        "pl.json": (
            "Prosi o ciepło, ale teraz nie może sama wzywać kotła: policzy się, gdy poprosi "
            "też otwarta strefa, która może"
        ),
    },
    (*ZONE_REQUEST, "may_call", "name"): {
        "en.json": "May call the boiler (its switch)",
        "pl.json": "Może wzywać kocioł (jej przełącznik)",
    },
    (*HEAT_CALL, "reason", "state", "only_joining"): {
        "en.json": "Only zones that may not call the boiler alone now ask",
        "pl.json": "Proszą tylko strefy, które teraz nie mogą same wzywać kotła",
    },
    (*HEAT_CALL, "zones_joining", "name"): {
        "en.json": "Zones asking that may not call alone now",
        "pl.json": "Strefy proszące o ciepło, które teraz nie mogą same wzywać kotła",
    },
}
"""Each text of the plan's table, as the plan words it (§12.3 changed ``joins``)."""


@pytest.mark.parametrize("path", sorted(ITEM_I_TEXTS))
@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_texts_of_item_i_say_what_the_plan_says(language: str, path: tuple[str, ...]) -> None:
    assert path_text(language, *path) == ITEM_I_TEXTS[path][language]


HEAT_UNAVAILABLE = ("entity", "binary_sensor", "heat_unavailable")
HEAT_PAGE = ("step", "advanced_heat")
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
HEAT_PAGE_TEXTS: dict[tuple[str, ...], dict[str, str]] = {
    ("title",): {"en.json": "Heat unavailable sensor", "pl.json": "Czujnik braku ciepła"},
    ("description",): {
        "en.json": (
            "A sensor that is on while the radiators get no heat from the boiler. By itself it "
            "changes nothing in the heating. A regulator that uses it may ask for heat later. In "
            "SmartPI choose it in the field **Heating unavailable entity**. If anything besides "
            "Versatile Thermostat switches the boiler on, do not give this sensor to SmartPI."
        ),
        "pl.json": (
            "Czujnik jest włączony, gdy grzejniki nie dostają ciepła z kotła. Sam niczego nie "
            "zmienia w grzaniu. Regulator, który z niego korzysta, może później poprosić o "
            "ciepło. W SmartPI wybierz go w polu **Heating unavailable entity**. Jeśli kocioł "
            "włącza coś jeszcze poza Versatile Thermostat, nie podawaj tego czujnika w SmartPI."
        ),
    },
    ("data", "overrun_min"): {
        "en.json": "How many minutes the water still heats after the boiler stops",
        "pl.json": "Ile minut po zatrzymaniu kotła woda jeszcze grzeje",
    },
    ("data_description", "overrun_min"): {
        "en.json": (
            "Counted from the moment Versatile Thermostat switches the boiler off. If you choose "
            "the pump's entity below, the minutes count only when the pump is not running then, "
            "or cannot be read."
        ),
        "pl.json": (
            "Liczone od chwili, gdy Versatile Thermostat wyłączy kocioł. Jeśli niżej wybierzesz "
            "encję pompy, minuty liczą się tylko wtedy, gdy pompa wtedy nie pracuje albo nie da "
            "się jej odczytać."
        ),
    },
    ("data", "pump_entity"): {
        "en.json": "The boiler pump's entity (optional)",
        "pl.json": "Encja pompy kotła (opcjonalnie)",
    },
    ("data_description", "pump_entity"): {
        "en.json": (
            "It must be on whenever the pump runs: while the boiler heats and for the minutes "
            "the pump runs on afterwards. When the pump stops after heating, the heat has ended. "
            "A pump that never stops counts for an hour at most. Empty: the minutes count."
        ),
        "pl.json": (
            "Ma być włączona zawsze, gdy pompa pracuje: gdy kocioł grzeje i jeszcze przez te "
            "minuty po jego wyłączeniu. Gdy pompa po grzaniu stanie, ciepło się skończyło. "
            "Pompa, która nigdy nie staje, liczy się najwyżej godzinę. Puste: liczą się minuty."
        ),
    },
}
"""The heat page's texts of the plan's §7, the same in the configuration and the options flow."""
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
        "en.json": "“{field}”: this entity belongs to this plugin. Choose the pump's own.",
        "pl.json": "„{field}”: ta encja należy do tej wtyczki. Wybierz encję samej pompy.",
    },
}
RESTORE_TAIL = {
    "en.json": "The boiler pump's entity stays.",
    "pl.json": "Encja pompy kotła zostaje.",
}
"""The restore button's description ends with the pump's sentence (plan §7: "the present text,
then")."""


@pytest.mark.parametrize("path", sorted(ITEM_K_TEXTS))
@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_entity_texts_of_item_k_say_what_the_plan_says(
    language: str, path: tuple[str, ...]
) -> None:
    assert path_text(language, *path) == ITEM_K_TEXTS[path][language]


@pytest.mark.parametrize("path", sorted(HEAT_PAGE_TEXTS))
@pytest.mark.parametrize("flow", ["config", "options"])
@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_heat_page_says_what_the_plan_says_in_both_flows(
    language: str, flow: str, path: tuple[str, ...]
) -> None:
    assert path_text(language, flow, *HEAT_PAGE, *path) == HEAT_PAGE_TEXTS[path][language]


@pytest.mark.parametrize("code", sorted(ERROR_TEXTS))
@pytest.mark.parametrize("flow", ["config", "options"])
@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_two_new_errors_say_what_the_plan_says(language: str, flow: str, code: str) -> None:
    assert path_text(language, flow, "error", code) == ERROR_TEXTS[code][language]
    assert placeholders(ERROR_TEXTS[code][language]) == {"field"}


@pytest.mark.parametrize("flow", ["config", "options"])
@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_restore_button_says_the_pump_stays(language: str, flow: str) -> None:
    text = path_text(language, flow, "step", "general", "data_description", "restore_defaults")
    assert text.endswith(RESTORE_TAIL[language])
    assert len(text) > len(RESTORE_TAIL[language]) + 40  # the present text is still there


@pytest.mark.parametrize("flow", ["config", "options"])
def test_the_heat_pages_texts_name_smartpi_with_the_field_in_bold_and_no_quote(flow: str) -> None:
    """Plan §7: a quoted name must be a label, and SmartPI's field is none of ours, so it stands in
    bold, unquoted — in both languages the same field name, SmartPI's own."""
    for language in ("en.json", "pl.json"):
        text = path_text(language, flow, *HEAT_PAGE, "description")
        assert "**Heating unavailable entity**" in text, language
        assert "SmartPI" in text, language
        assert "“Heating unavailable entity”" not in text, language
        assert "„Heating unavailable entity”" not in text, language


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


@pytest.mark.parametrize(
    ("language", "start", "end"),
    [
        ("en.json", "Zones ask, but none that may call the boiler is open", "not long enough yet"),
        (
            "pl.json",
            "żadna, która może wzywać kocioł, nie jest otwarta",
            "zbyt krótko",
        ),
    ],
)
def test_no_opening_is_true_beside_an_open_zone_held_back(
    language: str, start: str, end: str
) -> None:
    """§12.3: the reason ``no_opening`` can hold with an open zone that may not call the boiler,
    so the text says that none that *may call* is open; the rest of the sentence as it was."""
    text = path_text(language, *HEAT_CALL, "reason", "state", "no_opening")
    assert start in text
    assert text.startswith("Zones ask" if language == "en.json" else "Strefy proszą")
    assert text.endswith(end)


@pytest.mark.parametrize("flow", ["config", "options"])
@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_zones_step_is_about_the_double_vote_and_the_long_switch_text_has_gone(
    language: str, flow: str
) -> None:
    """Plan J.1, B.5 (the owner, 01:19 UTC): the page keeps the note and says a double vote for a
    small zone; the longer explanation of the switch left the form (the guide has it); nothing says
    that a cold zone counts as if switched on."""
    text = path_text(language, flow, "step", "zones", "description")
    assert text.startswith("{note}\n\n")
    assert placeholders(text) == {"note"}
    if language == "en.json":
        assert "A double vote for a small zone" in text
        assert "only from 2 votes" in text
        assert "switch" not in text
        assert "as if switched on" not in text
    else:
        assert "Podwójny głos dla małej strefy" in text
        assert "od 2 głosów" in text
        assert "przełącznik" not in text
        assert "liczy się jak włączona" not in text


@pytest.mark.parametrize("language", ["en.json", "pl.json"])
def test_the_two_flows_say_the_same_of_the_zones_step(language: str) -> None:
    config = path_text(language, "config", "step", "zones", "description")
    options = path_text(language, "options", "step", "zones", "description")
    assert config == options


@pytest.mark.parametrize("flow", ["config", "options"])
def test_the_alone_tick_says_the_switch_counts_and_the_wait_text_carries_the_very_cold_names(
    flow: str,
) -> None:
    """Plan J.1: the tick has no effect while the zone's switch is off; the wait text no longer
    fixes a number of degrees: it carries ``{very_cold}`` and ``{very_cold_min}``, which the flow
    fills in the user's unit."""
    alone = path_text("en.json", flow, "step", "zones", "data_description", "alone")
    assert "It has no effect while the zone's switch is off." in alone
    assert "Tick sparingly" in alone
    wait = path_text(
        "en.json", flow, "step", "when", "sections", "cold", "data_description", "wait_min"
    )
    assert placeholders(wait) == {"very_cold", "very_cold_min"}
    alone_pl = path_text("pl.json", flow, "step", "zones", "data_description", "alone")
    assert "Nie działa, gdy przełącznik strefy jest wyłączony." in alone_pl
    wait_pl = path_text(
        "pl.json", flow, "step", "when", "sections", "cold", "data_description", "wait_min"
    )
    assert placeholders(wait_pl) == {"very_cold", "very_cold_min"}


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
    "delays_add_up": {"opening", "vt_delay", "total", "vt_field"},  # plan J.1
}
"""The placeholders each repair's texts use (§6.8's table, the control plan's §7.6); the rogue one's
flow adds two."""
FIXABLE_KEYS = {"thresholds_zero", "zone_rogue"}
GONE_REPAIRS = {"boiler_missing", "start_waiting", "vt_unsupported"}
"""The repairs of the older build that went with the boiler pick and the start-up wait, and the one
that became one with ``control_unsupported``."""


def issue_keys() -> set[str]:
    from custom_components.vtherm_fine_grained_demand.issues import IssueKey

    return {key.value for key in IssueKey}


def test_the_table_here_is_the_issue_keys_of_the_code() -> None:
    assert set(ISSUE_PLACEHOLDERS) == issue_keys()
    assert len(ISSUE_PLACEHOLDERS) == 17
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
    assert "zone" in placeholders(ISSUES[key]["description"])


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
    from custom_components.vtherm_fine_grained_demand.issues import FIXABLE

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


def test_the_general_step_only_asks_for_the_level() -> None:
    """Plan J.1 (B.1): the page asks how many settings the user wants to see, and nothing about the
    start-up."""
    for kind in KINDS:
        step = text_at(kind, "step", "general")
        assert step["description"] == "How many settings you want to see."
        assert "start-up" not in step["data_description"]["level"].lower()
        assert "start" not in step["description"].lower()


def test_the_options_menu_says_saving_applies_everything_at_once() -> None:
    text = text_at("options", "step", "init", "description")
    assert "“Save and finish”" in text
    assert "Changes work at once after “Save and finish”." in text
    assert "Closing the window discards them." in text
    assert placeholders(text) == {"checks", "state"}


def test_the_votes_page_is_about_how_many_votes_start_the_boiler() -> None:
    """Plan J.1 (B.4): the page and its menu item are named by the question the user answers; the
    delays are on other pages and the persistence of the power is a field of the votes page."""
    for kind in KINDS:
        assert text_at(kind, "step", "advanced", "menu_options", "advanced_call") == (
            "How many votes start the boiler"
        )
        step = text_at(kind, "step", "advanced_call")
        assert step["title"] == "How many votes start the boiler"
        assert set(step["data"]) == {"call_on", "call_off"}
        assert set(step["data_description"]) == {"call_on", "call_off"}
        assert "{" not in step["description"]  # no placeholder: the form fills none
        power = text_at(kind, "step", "advanced_requests", "sections", "power")
        assert "call_persist_s" in power["data"]


def test_no_step_has_a_field_for_a_wait_before_the_first_call() -> None:
    """The opening delay stays (a zone counts as open after it); the start delay and the settle
    time have no field and no text in either flow."""
    for kind in KINDS:
        for step in ("advanced_requests", "advanced_call", "when", "zones"):
            node = text_at(kind, "step", step)
            assert not {"start_delay_min", "settle_max_min"} & set(labels_of(node)), (kind, step)
            assert not {"start_delay_min", "settle_max_min"} & set(descriptions_of(node))
    assert "opening_s" in labels_of(text_at("config", "step", "advanced_requests"))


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


WORDS_OF_THE_REVIEW = {
    "en.json": {
        "too_weak": "Zones ask, but too weakly to call the boiler",
        "no_opening": (
            "Zones ask, but none that may call the boiler is open, or not long enough yet"
        ),
        "no_zone_data": "No zone to go by: no heat",
        "active": "Versatile Thermostat asks the plugin",
    },
    "pl.json": {
        "too_weak": "Strefy proszą o ciepło, ale za słabo, by wezwać kocioł",
        "no_opening": (
            "Strefy proszą o ciepło, ale żadna, która może wzywać kocioł, nie jest otwarta "
            "albo jest otwarta zbyt krótko"
        ),
        "no_zone_data": "Brak danych z jakiejkolwiek strefy: nie grzać",
        "active": "Versatile Thermostat pyta wtyczkę",
    },
}
"""The plan's wording, in both languages (the owner approved it)."""


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_reasons_and_the_control_state_of_the_review_have_the_plans_words(
    language: str,
) -> None:
    attributes = heat_attributes(language)
    words = WORDS_OF_THE_REVIEW[language]
    reasons = attributes["reason"]["state"]
    for key in ("too_weak", "no_opening", "no_zone_data"):
        assert reasons[key] == words[key], (language, key)
    assert attributes["control"]["state"]["active"] == words["active"]
    assert "too_weak" in values(HouseReason)  # the reason exists in the code, too


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_role_opening_says_the_valve_has_just_opened(language: str) -> None:
    """§17.4: EN "Asks, its valve has just opened: counts after …"; the number of minutes only
    where the place takes a placeholder, else "a short delay" (no digit in an entity text)."""
    roles = tree_of(language)["entity"]["sensor"]["zone_request"]["state_attributes"]["role"]
    text = roles["state"]["opening"]
    start = {
        "en.json": "Asks, its valve has just opened: counts after",
        "pl.json": "Prosi o ciepło, zawór dopiero się otworzył: policzy się po",
    }[language]
    assert text.startswith(start), (language, text)
    assert "opening" in values(Role)
    assert roles["state"]["opening"] != roles["state"]["closed"]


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


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_call_level_says_that_one_cold_zone_alone_may_never_get_heat(language: str) -> None:
    """§17.5: ``call_on``'s description, in every form that has it, says it (and says where)."""
    texts = {
        key: text
        for key, text in flatten(tree_of(language)).items()
        if key.endswith("data_description.call_on")
    }
    assert texts, language
    needle = {
        "en.json": "a single cold zone may get no heat at all",
        "pl.json": "jedna zimna strefa może w ogóle nie dostać ciepła",
    }
    for key, text in texts.items():
        assert needle[language] in text, key


@pytest.mark.parametrize("language", ALL_LANGUAGES)
def test_the_alone_tick_is_a_double_vote_and_says_what_it_does_at_one_vote_and_at_two(
    language: str,
) -> None:
    """Plan J.1 (B.5, the owner's wording): the label is "Zones with a double vote"; the
    description tells what the tick does when the boiler starts from 2 votes and from 1, that the
    zone's switch off cancels it, and to tick sparingly."""
    tree = flatten(tree_of(language))
    texts = {k: t for k, t in tree.items() if k.endswith("data_description.alone")}
    labels = {k: t for k, t in tree.items() if k.endswith(".data.alone")}
    assert texts, language
    assert labels, language
    for key, text in texts.items():
        if language == "en.json":
            assert "starts from 2 votes" in text, key
            assert "At 1 vote" in text, key
            assert "switch is off" in text, key
            assert "sparingly" in text, key
        else:
            assert "od 2 głosów" in text, key
            assert "Przy 1 głosie" in text, key
            assert "przełącznik strefy jest wyłączony" in text, key
            assert "oszczędnie" in text, key
    expected = {"en.json": "Zones with a double vote", "pl.json": "Strefy z podwójnym głosem"}
    assert set(labels.values()) == {expected[language]}


# --- the names the texts quote, and the unit no text fixes (plan J.1, J.4) ------------------------

LABEL_KEY = re.compile(r"(^|\.)(title|name)$|\.data\.[^.]+$|\.menu_options\.[^.]+$")
"""The keys that hold a label or a title the user sees: step and section titles, field labels,
menu items."""
QUOTED = {"en.json": re.compile(r"“([^”]+)”"), "pl.json": re.compile(r"„([^”]+)”")}
VT_NAMES = {
    "en.json": {"Safety delay"},
    "pl.json": {"Zwłoka trybu bezpiecznego"},
}
"""Versatile Thermostat's own names, which our texts quote so that the user finds them there."""
UNIT_PATTERNS = (
    re.compile(r"°"),
    re.compile(r"(?<![\w{])K(?![\w}])"),
    re.compile(r"\b(kelvin|celsius|fahrenheit)\w*", re.IGNORECASE),
)
PLAN_ERRORS = [
    "out_of_range",
    "not_below_on",
    "wait_above_grade",
    "not_above_reached",
    "power_off_without_on",
    "power_on_too_low",
    "restore_conflict",
    "hidden_conflict",
]
"""The errors both flows carry (plan J.1 with part M): ``not_above_reached`` took the place of
``wait_not_above_release``."""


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
    quoted = quoted_names(language)
    assert len(quoted) > 15  # the check really reads the texts
    for key, name in quoted:
        assert name in known, (language, key, name)


def test_the_check_of_quoted_names_finds_a_name_that_is_no_label() -> None:
    """The check above is not blind: a name nobody labels is not in its set of known names, and
    Versatile Thermostat's is there only through the short list."""
    tree = flatten(tree_of("en.json"))
    known = {text for key, text in tree.items() if LABEL_KEY.search(key)}
    assert "Small zones" in known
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


def test_the_votes_selector_has_its_unit_text_in_every_language() -> None:
    """J.1: the votes fields' selector carries the unit text "votes" (Polish "głosów")."""
    for language, expected in (("en.json", "votes"), ("pl.json", "głosów")):
        text = path_text(language, "selector", "votes", "unit_of_measurement", "votes")
        assert text == expected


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
