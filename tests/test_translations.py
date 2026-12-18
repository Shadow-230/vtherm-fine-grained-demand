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
from custom_components.vtherm_fine_grained_demand.core.compare import Agreement
from custom_components.vtherm_fine_grained_demand.core.house import HouseReason, Outcome, Role
from custom_components.vtherm_fine_grained_demand.core.never import NeverCall
from custom_components.vtherm_fine_grained_demand.core.reading import Problem
from custom_components.vtherm_fine_grained_demand.core.zone import Block, Reason
from custom_components.vtherm_fine_grained_demand.entity import (
    FAILED_REASON,
    MODE_OBSERVE,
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
from custom_components.vtherm_fine_grained_demand.vt_boundary import BoilerSource, BoilerState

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


# --- the entities' texts (E3a, plan-0.1-e3 §6.11, §8.5) -------------------------------------------


def values(enum: Any) -> set[str]:
    return {member.value for member in enum}


HEAT_CALL_STATES: dict[str, set[str] | None] = {
    "answer": values(Outcome),
    "reason": {*values(HouseReason), FAILED_REASON},
    "mode": {MODE_OBSERVE},
    "vt_boiler": values(BoilerState),
    "vt_boiler_source": values(BoilerSource),
    "requests": None,
    "power_criterion": values(PowerCriterion),
    "zones_calling": None,
    "zones_not_open": None,
    "zones_unreadable": None,
    "zones_counted": None,
}
"""Each attribute of the heat call, with the values whose texts it needs (None: a number or a
list, no state text)."""
ZONE_STATES: dict[str, set[str] | None] = {
    "rule": values(Reason),
    "role": values(Role),
    "blocked": values(Block),
    "problem": values(Problem),
    "alone": None,
    "open": None,
    "demand": None,
    "shortfall": None,
    "waiting_since": None,
    "settled": None,
    "asking_share": None,
    "rogue": None,
    "never": values(NeverCall),
}
ATTRIBUTES_OF: dict[tuple[str, str], dict[str, set[str] | None]] = {
    ("binary_sensor", "heat_call"): HEAT_CALL_STATES,
    ("sensor", "vt_agreement"): {"since": None},
    ("sensor", "needless_call_time"): {"spells": None, "counted_since": None},
    ("sensor", "zone_waiting_time"): {"spells": None, "counted_since": None},
    ("sensor", "zone_request"): ZONE_STATES,
}
STATES_OF: dict[tuple[str, str], set[str]] = {
    ("binary_sensor", "heat_call"): {"on", "off"},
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
    assert set(tree["binary_sensor"]) == {"heat_call"}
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


def test_the_zone_sensors_name_carries_the_zone_and_nothing_else_does() -> None:
    assert placeholders(entity_node("sensor", "zone_request")["name"]) == {"zone"}
    found = {
        key: placeholders(text)
        for key, text in flatten(SOURCE["entity"]).items()
        if placeholders(text)
    }
    assert found == {"sensor.zone_request.name": {"zone"}}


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
    """E3-32: it is an observation; nothing in its texts calls it a trigger or a command."""
    texts = " ".join(flatten(entity_node("binary_sensor", "heat_call")).values()).lower()
    for word in ("trigger", "automation", "command", "switch the boiler", "signal"):
        assert word not in texts, word


@pytest.mark.parametrize("language", ["en.json", *LANGUAGES])
def test_no_entity_or_issue_text_holds_a_digit(language: str) -> None:
    """No default number in any text (D7 is pending), the mock-up's numbers included."""
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    for tree in ("entity", "issues"):
        for key, text in flatten(data.get(tree, {}), tree).items():
            assert not re.search(r"\d", text), (language, key, text)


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


def test_the_thresholds_zero_check_says_zero_or_below_one_in_words() -> None:
    """E3-26: VT treats a threshold below one as off; the menu's line says so, in words."""
    options = SOURCE["selector"]["vt_check"]["options"]
    text = options["thresholds_zero"]
    assert "zero" in text.lower()
    assert "below one" in text.lower()
    assert placeholders(text) == set()  # the key and its placeholders are E2's


@pytest.mark.parametrize("language", ["en.json", *LANGUAGES])
def test_the_thresholds_zero_check_holds_no_digit(language: str) -> None:
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    text = data["selector"]["vt_check"]["options"]["thresholds_zero"]
    assert not re.search(r"\d", text), language


# --- the icons (E3a, §6.4) ------------------------------------------------------------------------

ICONS = TRANSLATIONS.parent / "icons.json"
STATE_ICONS: dict[tuple[str, str], set[str]] = {
    ("binary_sensor", "heat_call"): {"on", "off"},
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
    "vt_missing": NO_PLACEHOLDER,
    "vt_unsupported": NO_PLACEHOLDER,
    "boiler_missing": NO_PLACEHOLDER,
    "boiler_not_configured": NO_PLACEHOLDER,
    "thresholds_zero": NO_PLACEHOLDER,
    "no_zones": NO_PLACEHOLDER,
    "start_waiting": {"zones"},
    "settings_replaced": {"settings"},
    "zone_unlinked": {"zone"},
    "zone_not_ready": {"zone"},
    "zone_stale": {"zone"},
    "zone_safety": {"zone"},
    "zone_rogue": {"zone"},
    "zone_never_open": {"zone"},
    "zone_no_rule": {"zone"},
}
"""The placeholders each repair's texts use (§6.8's table); the rogue one's flow adds two."""
FIXABLE_KEYS = {"boiler_missing", "zone_rogue"}


def issue_keys() -> set[str]:
    from custom_components.vtherm_fine_grained_demand.issues import IssueKey

    return {key.value for key in IssueKey}


def test_the_table_here_is_the_issue_keys_of_the_code() -> None:
    assert set(ISSUE_PLACEHOLDERS) == issue_keys()
    assert len(ISSUE_PLACEHOLDERS) == 15


def test_the_issues_tree_holds_exactly_the_keys_of_the_plan() -> None:
    assert set(ISSUES) == issue_keys()
    assert "zone_weight_zero" not in ISSUES


@pytest.mark.parametrize("key", sorted(ISSUE_PLACEHOLDERS))
def test_every_issue_has_a_title(key: str) -> None:
    assert ISSUES[key]["title"].strip()


@pytest.mark.parametrize("key", sorted(set(ISSUE_PLACEHOLDERS) - FIXABLE_KEYS))
def test_every_issue_that_is_not_fixable_has_a_description_and_no_fix_flow(key: str) -> None:
    assert ISSUES[key]["description"].strip()
    assert "fix_flow" not in ISSUES[key]


@pytest.mark.parametrize("key", sorted(ISSUE_PLACEHOLDERS))
def test_each_issues_placeholders_are_exactly_those_of_the_plan(key: str) -> None:
    node = ISSUES[key]
    used: set[str] = set()
    for name in ("title", "description"):
        if name in node:
            used |= placeholders(node[name])
    if key == "zone_rogue":
        used |= placeholders(node["fix_flow"]["step"]["confirm"]["description"])
        expected = {"zone", "share", "hours"}
    else:
        expected = ISSUE_PLACEHOLDERS[key]
    assert used == expected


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


def test_the_boiler_pick_flow_has_its_step_its_errors_and_its_aborts() -> None:
    flow = ISSUES["boiler_missing"]["fix_flow"]
    pick = flow["step"]["pick"]
    assert pick["title"].strip()
    assert pick["description"].strip()
    assert pick["data"]["entity_id"].strip()
    assert pick["data_description"]["entity_id"].strip()
    assert set(flow["error"]) == {"not_found", "own_entity", "vt_sensor", "not_there"}
    assert set(flow["abort"]) == {"entry_missing", "boiler_found"}
    for text in (*flow["error"].values(), *flow["abort"].values()):
        assert text.strip()
    for text in (pick["title"], pick["description"], pick["data"]["entity_id"]):
        assert placeholders(text) == set()


def test_the_pick_errors_are_told_apart_and_name_no_placeholder() -> None:
    errors = ISSUES["boiler_missing"]["fix_flow"]["error"]
    assert len({text.strip() for text in errors.values()}) == len(errors)  # each says its own
    for text in errors.values():
        assert placeholders(text) == set()
    assert "boiler" in errors["vt_sensor"].lower()  # VT's own sensor, named for what it is


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_has_the_pick_errors(language: str) -> None:
    data = json.loads((TRANSLATIONS / language).read_text(encoding="utf-8"))
    errors = data["issues"]["boiler_missing"]["fix_flow"]["error"]
    assert set(errors) == {"not_found", "own_entity", "vt_sensor", "not_there"}
    assert all(text.strip() for text in errors.values())


def test_the_pick_says_what_a_wrong_choice_risks_and_that_it_is_not_undone_later() -> None:
    """E3-11, E3-20: the risk is in the field's text, and the description says the pick cannot be
    changed afterwards in this version — in whatever words the texts use."""
    pick = ISSUES["boiler_missing"]["fix_flow"]["step"]["pick"]
    risk = pick["data_description"]["entity_id"].lower()
    assert "wrong" in risk
    text = pick["description"].lower()
    assert "chang" in text or "clear" in text or "remov" in text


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
