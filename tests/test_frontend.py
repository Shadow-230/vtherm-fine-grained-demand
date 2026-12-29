"""The package of the plugin's widgets in the VTherm Dashboard: what ships, what it is built of, and
that the two sides — Python and TypeScript — name the same things.

Written from plan-0.1 item H (§6.2, §6.3, §7, §8 "Package", §11, §15), not from the code. These
tests read files only; they run without Home Assistant. Some wait for the build: the module
(``custom_components/vtherm_zone_boiler_demand/frontend/vtherm-zone-boiler-demand-dashboard.js``)
and ``THIRD_PARTY_LICENSES.txt`` are built by the main session and committed; until then the tests
of the built file fail (they are not skipped, so nothing ships without them).

Negative tests: the dashboard in a dependency list (it would hold up the plugin's start, §4), a
package outside the consented list, a loose version, a text key in one language only or with other
placeholders, a code one side sends and the other has no text for, a raw key or placeholder where a
sentence is meant.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import pytest

from custom_components.vtherm_zone_boiler_demand import dashboard as dashboard_module
from custom_components.vtherm_zone_boiler_demand import runtime as runtime_module
from custom_components.vtherm_zone_boiler_demand import websocket_api
from custom_components.vtherm_zone_boiler_demand.core.answer import ANSWER_MAX_AGE_S
from custom_components.vtherm_zone_boiler_demand.core.house import (
    HouseInput,
    HouseReason,
    HouseState,
    Outcome,
    Role,
    ZoneCall,
    decide,
)
from custom_components.vtherm_zone_boiler_demand.core.params import (
    HouseParams,
    Way,
    ZoneSettings,
    weights,
)
from custom_components.vtherm_zone_boiler_demand.core.reading import Problem
from custom_components.vtherm_zone_boiler_demand.core.zone import Block, ZoneResult, ZoneState
from custom_components.vtherm_zone_boiler_demand.entity import (
    FAILED_REASON,
    NOT_READABLE_REASON,
    ZoneRequest,
)
from custom_components.vtherm_zone_boiler_demand.issues import IssueKey

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "custom_components/vtherm_zone_boiler_demand"
BUILT = PACKAGE / "frontend"
MODULE = BUILT / "vtherm-zone-boiler-demand-dashboard.js"
LICENSES = BUILT / "THIRD_PARTY_LICENSES.txt"
FRONT = ROOT / "frontend"
SRC = FRONT / "src"
MAX_MODULE_BYTES = 250_000
"""The module under 250 kB (§6.3 said 200 kB, before the charts and the settings page)."""


def text(path: Path) -> str:
    return path.read_text("utf-8")


def built(path: Path) -> str:
    """A built file's text; its absence is a failure that says what to build."""
    assert path.is_file(), f"{path.name} is not built (npm run build); it ships with the plugin"
    return text(path)


def holds(body: str, sentence: str) -> bool:
    """The built module has the sentence, in any form the bundler writes one: a string of an
    object, the inside of a literal in other quotes, or (a large catalog) a string within the text
    of a ``JSON.parse("…")``, where every escape is escaped once more."""
    written = json.dumps(sentence, ensure_ascii=False)
    forms = (
        written,
        written[1:-1].replace('\\"', '"'),
        json.dumps(written, ensure_ascii=False)[1:-1],
    )
    # The bundler writes a hard space as an escape; the sentence has the character itself.
    plain = re.sub(r"\\+(?:xA0|u00[aA]0)", "\u00a0", body)
    return any(form in plain for form in forms)


def source(name: str) -> str:
    return text(SRC / name)


def load(path: Path) -> Any:
    return json.loads(text(path))


def flat(section: Any, prefix: str = "") -> dict[str, str]:
    """A nested catalog as the dashboard's flat one: ``{"a": {"b": "x"}}`` → ``{"a.b": "x"}``."""
    found: dict[str, str] = {}
    for name, value in section.items():
        if isinstance(value, str):
            found[f"{prefix}{name}"] = value
        else:
            found.update(flat(value, f"{prefix}{name}."))
    return found


PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
BRAND = "Zone Boiler Demand"
WORDS = re.compile(r"[^\W\d_]{4,}")
"""A word long enough to need a translation: a unit ("min", "h") is not one."""


def placeholders(sentence: str) -> set[str]:
    return set(PLACEHOLDER.findall(sentence))


# --- the built module and its licences (they wait for the build) ---------------------------------


def test_the_built_module_is_there_not_empty_and_under_the_limit() -> None:
    assert MODULE.is_file(), f"{MODULE} is not built (npm run build); it ships with the plugin"
    size = MODULE.stat().st_size
    assert 0 < size < MAX_MODULE_BYTES


def test_the_built_module_names_what_python_declares_and_asks() -> None:
    body = built(MODULE)
    for name in (
        dashboard_module.PLUGIN_ID,
        websocket_api.COMMAND,
        ".widget.house",
        ".widget.zone",
        ".remove.boiler_power",
        "vtherm-zone-boiler-demand-house",
        "vtherm-zone-boiler-demand-zone",
        "core_central_boiler.widget.boiler",
        "core_central_boiler.widget.boiler_power",
        "core_central_boiler.widget.thermostat",
    ):
        assert name in body, name


def test_the_built_module_loads_nothing_from_the_network_and_names_no_source_map() -> None:
    body = built(MODULE)
    assert not re.search(r"""(?:from|import)\s*\(?\s*["']https?:""", body)
    assert "sourceMappingURL" not in body


def test_the_built_module_holds_no_path_outside_the_frontend_folder() -> None:
    """Plan H §15.8 item 8: built where ``frontend/node_modules`` is a real folder, never a link, so
    no comment of the bundler names a path outside ``frontend/`` (the build place of one machine).
    No ``../`` stands before a ``node_modules`` anywhere in the module."""
    body = built(MODULE)
    found = [line[:120] for line in body.splitlines() if re.search(r"\.\./.*node_modules", line)]
    assert not found, f"a path outside frontend/ is in the module: {found[:3]}"


def test_a_sentence_is_found_in_every_form_the_bundler_writes_and_no_other_is() -> None:
    sentence = 'Off.\n\nSay "on", then wait.'
    as_json = json.dumps({"a": sentence}, ensure_ascii=False)
    assert holds(f"x={as_json}", sentence)
    assert holds("x='Off.\\n\\nSay \"on\", then wait.'", sentence)
    assert holds(f"x=JSON.parse({json.dumps(as_json, ensure_ascii=False)})", sentence)
    assert holds(r'x="from\xA05%"', "from\u00a05%")
    assert holds(r'x=JSON.parse("{\"a\":\"from\xA05%\"}")', "from\u00a05%")
    assert not holds(r'x="from 5%"', "from\u00a05%")
    for other in ("Off.", 'Off. Say "on", then wait.', "Off.\n\nSay 'on', then wait. Or not."):
        assert not holds("x=1", other)
        assert not holds(f"x={as_json}", f"{other} More.")


@pytest.mark.parametrize("language", ["en", "pl"])
def test_the_built_module_holds_the_texts_as_they_are_now(language: str) -> None:
    """The module bundles the plugin's own entity and repair texts beside the tiles': a text changed
    without a new build would show the old words, and CI would refuse the module."""
    body = built(MODULE)
    plugin = json.loads((PACKAGE / f"translations/{language}.json").read_text(encoding="utf-8"))
    tiles = json.loads((FRONT / f"translations/{language}.json").read_text(encoding="utf-8"))

    def texts(node: Any) -> list[str]:
        return [node] if isinstance(node, str) else [t for n in node.values() for t in texts(n)]

    wanted = texts({key: plugin[key] for key in ("entity", "issues")})
    wanted += texts(tiles["dashboard"])
    missing = [text for text in wanted if not holds(body, text)]
    assert not missing, f"build the module again (npm run build in frontend/): {missing[:3]}"


def test_the_digest_python_declares_is_the_built_modules() -> None:
    assert dashboard_module.FRONTEND_DIR == BUILT
    assert dashboard_module.MODULE == MODULE.name
    built(MODULE)
    expected = hashlib.sha256(MODULE.read_bytes()).hexdigest()[:12]
    assert dashboard_module.module_version() == expected != "missing"


def test_the_licences_are_beside_the_module_for_each_package_in_it() -> None:
    body = built(LICENSES)
    for package in (
        "lit",
        "lit-html",
        "lit-element",
        "@lit/reactive-element",
        "@vtherm/dashboard-sdk",
    ):
        assert re.search(rf"^{re.escape(package)} \d+\.\d+\.\d+", body, re.MULTILINE), package
    assert "Apache-2.0" in body
    assert "BSD-3-Clause" in body
    assert "Redistribution and use" in body  # the BSD text itself, not only its name
    assert "Apache License" in body  # and the Apache one


def test_the_licences_name_no_package_that_is_not_in_the_module() -> None:
    """Only Lit and the SDK end up in the module (§11): the build tools' licences are not
    shipped."""
    body = built(LICENSES)
    for tool in ("vite", "vitest", "typescript", "happy-dom", "playwright", "rolldown"):
        assert not re.search(rf"^{re.escape(tool)} \d", body, re.MULTILINE), tool


def test_the_built_files_are_not_ignored_by_git() -> None:
    ignored = [
        line.strip()
        for line in text(ROOT / ".gitignore").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    for line in ignored:
        stripped = line.strip("/")
        assert (
            not (stripped in {"custom_components", "frontend"} or stripped.endswith("/frontend"))
            or stripped == "frontend/node_modules"
        ), f"{line} would hide the built module"
        assert not stripped.endswith((".js", ".txt")), line


# --- the names agree between Python and TypeScript ------------------------------------------------


def test_the_plugin_id_is_one_in_python_and_in_typescript() -> None:
    assert dashboard_module.PLUGIN_ID == "vtherm_zone_boiler_demand"
    declared = re.search(r'export const PLUGIN_ID = "([^"]+)"', source("dashboard.ts"))
    assert declared is not None
    assert declared.group(1) == dashboard_module.PLUGIN_ID
    assert load(PACKAGE / "manifest.json")["domain"] == dashboard_module.PLUGIN_ID


def test_the_command_is_one_in_python_and_in_typescript() -> None:
    asked = re.search(r'export const COMMAND = "([^"]+)"', source("poll.ts"))
    assert asked is not None
    assert asked.group(1) == websocket_api.COMMAND


def test_the_widgets_ids_start_with_the_plugin_id_and_a_dot() -> None:
    body = source("dashboard.ts")
    for suffix in ("widget.house", "widget.zone", "remove.boiler_power"):
        assert f"${{PLUGIN_ID}}.{suffix}" in body, suffix  # §6.3: an id starts with the plugin's


def test_the_module_file_and_folder_the_build_writes_are_the_ones_python_serves() -> None:
    config = text(FRONT / "vite.config.ts")
    assert f'"{dashboard_module.MODULE}"' in config
    assert "../custom_components/vtherm_zone_boiler_demand/frontend" in config
    assert dashboard_module.FRONTEND_DIR == PACKAGE / "frontend"
    assert dashboard_module.STATIC_URL == f"/{dashboard_module.PLUGIN_ID}_frontend"


def test_the_dashboard_range_starts_at_the_sdk_the_widgets_are_built_with() -> None:
    """``>=0.5.2,<1.0`` from what is tested: the dashboard and its SDK are one version."""
    sdk = load(FRONT / "package.json")["dependencies"]["@vtherm/dashboard-sdk"]
    match = re.fullmatch(r">=(\d+\.\d+\.\d+),<(\d+\.\d+)", dashboard_module.DASHBOARD_VERSIONS)
    assert match is not None, dashboard_module.DASHBOARD_VERSIONS
    assert match.group(1) == sdk == "0.5.2"
    assert match.group(2) == "1.0"  # an upper bound: a 0.x dashboard may break the widgets


def test_the_screens_patience_is_the_plugins_tick_and_shorter_than_an_answers_life() -> None:
    poll = source("poll.ts")
    refresh = re.search(r"export const REFRESH_MS = ([\d_]+);", poll)
    stale = re.search(r"export const STALE_MS = ([\d_]+);", poll)
    assert refresh is not None
    assert stale is not None
    refresh_ms, stale_ms = (
        int(refresh.group(1).replace("_", "")),
        int(stale.group(1).replace("_", "")),
    )
    assert refresh_ms == runtime_module.TICK.total_seconds() * 1000  # asks as often as it changes
    assert stale_ms == 3 * refresh_ms  # three missed ticks
    assert stale_ms < ANSWER_MAX_AGE_S * 1000  # it never shows what the plugin would not


@pytest.mark.parametrize("name", ["answer.ts"])
def test_every_key_of_the_answer_is_named_by_the_typescript_that_reads_it(name: str) -> None:
    body = source(name)
    for key in sorted(set().union(*websocket_api_keys().values())):
        assert re.search(rf"\b{key}\b", body), f"{name} does not name {key!r}"


def websocket_api_keys() -> dict[str, set[str]]:
    """The keys of the answer, as the command sends them."""
    return {
        "answer": {"answer", "reason", "control", "unit", "zones", "others", "issues", "house"},
        "zone": {
            "id",
            "title",
            "state",
            "role",
            "way",
            "blocked",
            "problem",
            "may_call",
            "member",
            "holds",
            "demand",
            "shortfall",
            "points",
            "power_w",
            "own_limit",
            "to_end",
            "temperature",
            "setpoint",
        },
        "house": {"points", "ran", "threshold_w"},
    }


@pytest.mark.parametrize("path", sorted((FRONT / "tests/fixtures").glob("*.json")), ids=str)
def test_the_shared_answers_have_exactly_the_keys_of_the_answer(path: Path) -> None:
    keys = websocket_api_keys()
    shared = load(path)
    assert set(shared) == keys["answer"]
    for zone in shared["zones"]:
        assert set(zone) == keys["zone"]
    assert shared["house"] is None or set(shared["house"]) == keys["house"]


def test_the_codes_python_sends_are_the_codes_the_typescript_knows() -> None:
    """A code one side sends and the other does not know is a mixed-up pair: the widget would show
    the general text where a plain one is meant."""
    wording, answer = source("wording.ts"), source("answer.ts")
    codes = {reason.value for reason in HouseReason} | {FAILED_REASON, NOT_READABLE_REASON}
    for code in sorted(codes):
        assert re.search(rf"\b{code}\b", wording), (
            f"wording.ts has no place for the reason {code!r}"
        )
    for outcome in Outcome:
        assert re.search(rf"\b{outcome.value}\b", answer), outcome
    for state in runtime_module.ControlState:
        assert re.search(rf"\b{state.value}\b", wording), state
    for role in Role:
        if role is Role.QUIET:
            continue  # a zone that adds nothing is on no list of the house card
        assert re.search(rf"\b{role.value}\b", wording + answer), role
    for request in ZoneRequest:
        assert re.search(rf"\b{request.value}\b", wording + answer), request


# --- the texts ----------------------------------------------------------------------------------


def widget_texts(language: str) -> dict[str, str]:
    return flat(load(FRONT / "translations" / f"{language}.json")["dashboard"], "dashboard.")


def test_the_widgets_texts_have_the_same_keys_in_english_and_polish() -> None:
    english, polish = widget_texts("en"), widget_texts("pl")
    assert english, "no English texts"
    assert set(english) - set(polish) == set(), "missing in Polish"
    assert set(polish) - set(english) == set(), "only in Polish"


def test_the_widgets_texts_have_the_same_placeholders_in_each_language() -> None:
    english, polish = widget_texts("en"), widget_texts("pl")
    for key in sorted(english):
        assert placeholders(english[key]) == placeholders(polish[key]), (
            key,
            english[key],
            polish[key],
        )


def test_the_widgets_texts_are_texts_not_empty_not_keys_not_the_same_in_polish_as_english() -> None:
    english, polish = widget_texts("en"), widget_texts("pl")
    same = {key for key in english if english[key] == polish[key]}
    for language in (english, polish):
        for key, sentence in language.items():
            assert sentence.strip(), key
            assert sentence != key, key
            assert not sentence.startswith("dashboard."), key
            assert "{{" not in sentence, key
            assert "}}" not in sentence, key
            assert "<" not in sentence, key  # a text is drawn as text, never as markup
    # a sentence that is the same in both languages is a forgotten translation, but for one made of
    # placeholders and units alone
    for key in sorted(same):
        assert not WORDS.search(PLACEHOLDER.sub("", english[key]).replace(BRAND, "")), (
            f"{key} is not translated: {english[key]!r}"
        )


def test_the_widgets_titles_are_the_plans_in_english() -> None:
    english = widget_texts("en")
    assert english["dashboard.house.title"] == "Zone Boiler Demand: what the zones ask"
    assert english["dashboard.zone.title"] == "Zone Boiler Demand: does this zone ask for heat?"
    polish = widget_texts("pl")
    assert polish["dashboard.house.title"].startswith("Zone Boiler Demand: ")
    assert polish["dashboard.house.title"] != english["dashboard.house.title"]


def test_every_text_key_the_typescript_names_is_in_the_catalogs() -> None:
    """No raw key on the screen: each key written out in the source has its sentence, in both
    languages."""
    english, polish = widget_texts("en"), widget_texts("pl")
    named: set[str] = set()
    for path in sorted(SRC.glob("*.ts")):
        named |= set(re.findall(r'"(dashboard\.[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*)"', text(path)))
    assert named
    for key in sorted(named):
        assert key in english, f"{key} is named in the source but has no English text"
        assert key in polish, f"{key} is named in the source but has no Polish text"


def test_the_texts_built_from_a_code_exist_for_every_code_python_can_send() -> None:
    english = widget_texts("en")
    for state in runtime_module.ControlState:
        if state is not runtime_module.ControlState.ACTIVE:
            assert f"dashboard.house.control.{state.value}" in english, state
    assert "dashboard.house.control.active" in english
    for kind in ("loading", "not_running", "unreadable"):
        assert f"dashboard.{kind}" in english, kind


@pytest.mark.parametrize("language", ["en", "pl"])
def test_the_plugins_own_texts_have_a_sentence_for_every_rule_problem_and_repair_the_widgets_show(
    language: str,
) -> None:
    """The widgets say a rule, a problem and a repair's title in the entities' and the repairs'
    own words: each code the command can send has them (§5)."""
    translations = load(PACKAGE / "translations" / f"{language}.json")
    attributes = translations["entity"]["sensor"]["zone_request"]["state_attributes"]
    for way in Way:
        assert attributes["way"]["state"].get(way.value), way
    for problem in Problem:
        if problem.value in {"bad_params"}:
            continue
        assert attributes["problem"]["state"].get(problem.value), problem
    for role in Role:
        assert attributes["role"]["state"].get(role.value), role
    for block in Block:
        assert attributes["blocked"]["state"].get(block.value), block
    for key in IssueKey:
        assert translations["issues"][key.value]["title"].strip(), key
    zone_states = translations["entity"]["sensor"]["zone_request"]["state"]
    for request in ZoneRequest:
        assert zone_states.get(request.value), request


# --- what it is built of -------------------------------------------------------------------------

CONSENTED_DEPENDENCIES = {"@vtherm/dashboard-sdk": "0.5.2", "lit": "3.3.3"}
CONSENTED_DEV = {
    "happy-dom": "21.0.4",
    "playwright": "1.64.1",
    "typescript": "7.0.2",
    "vite": "8.3.7",
    "vitest": "5.1.0",
}
ALLOWED_LICENCES = {"MIT", "ISC", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "0BSD", "MPL-2.0"}


def test_exactly_the_consented_packages_at_their_exact_versions() -> None:
    package = load(FRONT / "package.json")
    assert package["dependencies"] == CONSENTED_DEPENDENCIES
    assert package["devDependencies"] == CONSENTED_DEV
    for section in ("dependencies", "devDependencies"):
        for name, version in package[section].items():
            assert re.fullmatch(r"\d+\.\d+\.\d+", version), f"{name} {version} is not exact"
    for other in ("peerDependencies", "optionalDependencies", "bundledDependencies"):
        assert other not in package, other
    assert "workspaces" not in package


def test_no_script_of_the_package_runs_at_its_installation() -> None:
    scripts = load(FRONT / "package.json")["scripts"]
    for hook in ("preinstall", "install", "postinstall", "prepare", "prepublish"):
        assert hook not in scripts, hook
    npmrc = text(FRONT / ".npmrc")
    assert "ignore-scripts=true" in npmrc
    assert "save-exact=true" in npmrc


def test_the_lock_file_holds_the_same_direct_packages_and_only_what_the_plan_allows() -> None:
    lock = load(FRONT / "package-lock.json")
    package = load(FRONT / "package.json")
    root = lock["packages"][""]
    assert root["dependencies"] == package["dependencies"]
    assert root["devDependencies"] == package["devDependencies"]
    for path, entry in lock["packages"].items():
        if not path:
            continue
        assert entry["resolved"].startswith("https://registry.npmjs.org/"), path
        assert entry["integrity"].startswith("sha512-"), path
        assert entry.get("license") in ALLOWED_LICENCES, (path, entry.get("license"))
        if entry.get("hasInstallScript"):
            assert entry.get("dev") is True, f"{path} runs a script at installation and ships"


def test_what_the_module_bundles_is_lit_and_the_sdk_only() -> None:
    """The lock file's non-dev packages are what the module can hold: Lit and its parts, the SDK."""
    lock = load(FRONT / "package-lock.json")
    shipped = {
        path.removeprefix("node_modules/")
        for path, entry in lock["packages"].items()
        if path and not entry.get("dev")
    }
    assert {"lit", "@vtherm/dashboard-sdk"} <= shipped
    assert shipped <= {
        "lit",
        "lit-html",
        "lit-element",
        "@lit/reactive-element",
        "@lit-labs/ssr-dom-shim",
        "@vtherm/dashboard-sdk",
        "@types/trusted-types",
    }, shipped


# --- the dashboard is in no dependency list ------------------------------------------------------


def test_vtherm_dashboard_is_in_neither_dependency_list_nor_the_requirements() -> None:
    """A display plugin that hangs at its start would hold up control (§4, F10): the dashboard is
    met by its loading event, never awaited by Home Assistant."""
    manifest = load(PACKAGE / "manifest.json")
    for key in ("dependencies", "after_dependencies", "requirements"):
        for item in manifest.get(key, []):
            assert "vtherm_dashboard" not in item.lower().replace("-", "_"), (key, item)
    assert dashboard_module.DASHBOARD_DOMAIN == "vtherm_dashboard"


def test_the_manifest_waits_for_the_frontend_the_http_server_and_the_websocket_api_only_after() -> (
    None
):
    manifest = load(PACKAGE / "manifest.json")
    assert {"frontend", "http", "websocket_api", "versatile_thermostat"} <= set(
        manifest["after_dependencies"]
    )
    assert manifest["dependencies"] == []  # none of them is a hard dependency
    assert manifest["after_dependencies"] == sorted(manifest["after_dependencies"])


def test_hacs_does_not_name_the_dashboard_either() -> None:
    hacs = text(ROOT / "hacs.json").lower().replace("-", "_")
    assert "vtherm_dashboard" not in hacs


# --- the heating is first in the code too --------------------------------------------------------


def function(tree: ast.Module, name: str) -> ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
            return node
    raise AssertionError(name)


def test_the_dashboard_part_comes_after_the_decider_and_inside_a_try_that_catches_all() -> None:
    tree = ast.parse(text(PACKAGE / "__init__.py"))
    setup = function(tree, "async_setup_entry")
    body = setup.body
    decider = next(i for i, node in enumerate(body) if "start_decider" in ast.unparse(node))
    attempt = next(
        i
        for i, node in enumerate(body)
        if isinstance(node, ast.Try) and "DashboardPlugin" in ast.unparse(node)
    )
    assert decider < attempt, "the dashboard part must come after the decider is registered"
    block = body[attempt]
    assert isinstance(block, ast.Try)
    assert "DashboardPlugin" in ast.unparse(block)
    handlers = [ast.unparse(h.type) if h.type is not None else "bare" for h in block.handlers]
    assert handlers == ["Exception"]
    # nothing is awaited in the try: a cancelled await there could take control away
    assert not [node for node in ast.walk(block) if isinstance(node, ast.Await)]
    # and nothing of the part is imported by the package at module level
    for node in tree.body:
        if isinstance(node, ast.ImportFrom | ast.Import):
            assert "dashboard" not in ast.unparse(node)
    assert isinstance(body[-1], ast.Return)
    assert ast.unparse(body[-1]) == "return True"


@pytest.mark.parametrize("name", ["dashboard.py", "websocket_api.py"])
def test_the_dashboard_part_never_imports_vt_or_vtherm_api(name: str) -> None:
    """VT's API only through ``zones.stored_api``: never created, ``vtherm_api`` not imported."""
    tree = ast.parse(text(PACKAGE / name))
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        for module in names:
            assert not module.startswith(("vtherm_api", "custom_components.versatile")), (
                name,
                module,
            )
            assert "versatile_thermostat" not in module, (name, module)


def test_the_part_does_not_name_an_entity_id_or_write_to_vt() -> None:
    for name in ("dashboard.py", "websocket_api.py"):
        body = text(PACKAGE / name)
        assert not re.search(
            r"""["'](climate|sensor|binary_sensor|number|switch|select)\.\w""", body
        )
        for call in ("async_call(", "hass.services", "async_set(", "async_update_entry("):
            assert call not in body, (name, call)


# --- the cards' module: the second one built ------------------------------------------------------

CARDS_MODULE = BUILT / "vtherm-zone-boiler-demand-cards.js"
CARD_TAGS = (
    "vtherm-zone-boiler-demand-boiler-card",
    "vtherm-zone-boiler-demand-chart-card",
    "vtherm-zone-boiler-demand-zones-card",
)


def test_the_cards_module_is_there_not_empty_and_under_the_limit() -> None:
    assert CARDS_MODULE.is_file(), f"{CARDS_MODULE} is not built (npm run build); it ships"
    size = CARDS_MODULE.stat().st_size
    assert 0 < size < MAX_MODULE_BYTES


def test_the_cards_module_declares_the_three_cards_and_what_a_card_must_have() -> None:
    body = built(CARDS_MODULE)
    for name in (*CARD_TAGS, "customCards", "setConfig", "getConfigForm", "getStubConfig"):
        assert name in body, name
    for name in ("getGridOptions", "getCardSize", websocket_api.COMMAND):
        assert name in body, name
    assert "vtherm_zone_boiler_demand/history" in body


def test_the_cards_module_registers_nothing_with_the_dashboard() -> None:
    """It is loaded by Home Assistant's frontend on any dashboard, with or without VTherm Dashboard:
    it holds none of the dashboard's registration, ids, tab or tiles."""
    body = built(CARDS_MODULE)
    for name in (
        "VThermUiPluginRegistry",
        ".widget.house",
        ".widget.zone",
        ".widget.zones",
        ".remove.boiler_power",
        "core_central_boiler",
        "vtherm_dashboard",
        "registerUiPlugin",
    ):
        assert name not in body, name
    # the dashboard's own tags (house, zone, zones, overview) are not defined by this module
    assert not re.search(r"""["']vtherm-zone-boiler-demand-(house|zone|zones|overview)["']""", body)


def test_the_cards_module_loads_nothing_from_the_network_and_names_no_source_map() -> None:
    body = built(CARDS_MODULE)
    assert not re.search(r"""(?:from|import)\s*\(?\s*["']https?:""", body)
    assert "sourceMappingURL" not in body


def test_the_cards_module_holds_no_path_outside_the_frontend_folder() -> None:
    body = built(CARDS_MODULE)
    found = [line[:120] for line in body.splitlines() if re.search(r"\.\./.*node_modules", line)]
    assert not found, f"a path outside frontend/ is in the module: {found[:3]}"


@pytest.mark.parametrize("language", ["en", "pl"])
def test_the_cards_module_holds_the_texts_as_they_are_now(language: str) -> None:
    """The texts the cards say, and the plugin's own entity and repair texts they word the answer
    with, are in the module in both languages: a text changed without a new build would show the
    old words, and CI would refuse the module."""
    body = built(CARDS_MODULE)
    plugin = json.loads((PACKAGE / f"translations/{language}.json").read_text(encoding="utf-8"))
    tiles = json.loads((FRONT / f"translations/{language}.json").read_text(encoding="utf-8"))

    def texts(node: Any) -> list[str]:
        return [node] if isinstance(node, str) else [t for n in node.values() for t in texts(n)]

    wanted = texts({key: plugin[key] for key in ("entity", "issues")})
    dashboard = tiles["dashboard"]
    for section in ("cards", "house", "zone", "overview", "chart"):
        wanted += texts(dashboard[section])
    wanted += [dashboard[key] for key in ("loading", "not_running", "unreadable")]
    missing = [text for text in wanted if not holds(body, text)]
    assert not missing, f"build the module again (npm run build in frontend/): {missing[:3]}"


def test_the_cards_module_is_built_from_the_cards_source_by_the_same_build() -> None:
    assert (SRC / "cards.ts").is_file()
    build = "\n".join(
        text(path) for path in (FRONT / "vite.config.ts", FRONT / "scripts/build.mjs")
    )
    assert CARDS_MODULE.name in build
    assert "src/cards.ts" in build
    assert dashboard_module.MODULE in build  # and the first one still


def test_the_folder_python_serves_is_the_one_the_cards_module_is_built_into() -> None:
    from custom_components.vtherm_zone_boiler_demand import cards as cards_module

    folder = getattr(cards_module, "FRONTEND_DIR", dashboard_module.FRONTEND_DIR)
    assert folder == BUILT == PACKAGE / "frontend"
    assert dashboard_module.STATIC_URL == f"/{dashboard_module.PLUGIN_ID}_frontend"


def test_the_cards_source_names_what_python_serves_and_the_card_picker_lists() -> None:
    body = source("cards.ts")
    for tag in CARD_TAGS:
        assert tag in body, tag
        assert f'"custom:{tag}"' not in body  # the picker's type has no `custom:` in it
    assert "customCards" in body
    assert "registerUiPlugin" not in body
    assert not re.search(r"""from\s+["']\./(dashboard|settings)["']""", body)


def test_the_card_tags_follow_the_plugins_naming() -> None:
    for tag in CARD_TAGS:
        assert tag.startswith("vtherm-zone-boiler-demand-")
        assert tag.endswith("-card")
    assert len(set(CARD_TAGS)) == 3


CARD_KEYS = (
    "boiler.title",
    "boiler.description",
    "chart.title",
    "chart.description",
    "zones.title",
    "zones.description",
    "zones.none_on",
    "form.title",
    "form.title_help",
    "form.hours",
    "form.hide_off",
    "error.config",
    "error.title",
    "error.hours",
    "error.hide_off",
)


@pytest.mark.parametrize("key", CARD_KEYS)
def test_every_card_text_has_a_sentence_in_both_languages_that_differs(key: str) -> None:
    english, polish = widget_texts("en"), widget_texts("pl")
    full = f"dashboard.cards.{key}"
    assert english.get(full, "").strip(), full
    assert polish.get(full, "").strip(), full
    assert english[full] != polish[full], full
    assert placeholders(english[full]) == placeholders(polish[full]), full
    for sentence in (english[full], polish[full]):
        assert "<" not in sentence
        assert not sentence.startswith("dashboard.")


def test_the_card_texts_are_those_and_no_others() -> None:
    english = widget_texts("en")
    found = {
        k.removeprefix("dashboard.cards.") for k in english if k.startswith("dashboard.cards.")
    }
    assert found == set(CARD_KEYS)


def test_the_error_text_of_the_hours_says_which_are_allowed() -> None:
    for language in ("en", "pl"):
        sentence = widget_texts(language)["dashboard.cards.error.hours"]
        for hours in ("1", "6", "24"):
            assert hours in sentence, (language, hours)


# --- the cards' part comes after the heating, on its own ---------------------------------------


def test_the_cards_part_comes_after_the_decider_in_a_try_of_its_own_that_catches_all() -> None:
    tree = ast.parse(text(PACKAGE / "__init__.py"))
    body = function(tree, "async_setup_entry").body
    decider = next(i for i, node in enumerate(body) if "start_decider" in ast.unparse(node))
    tries = [
        i
        for i, node in enumerate(body)
        if isinstance(node, ast.Try) and "CardsModule" in ast.unparse(node)
    ]
    assert len(tries) == 1, "the cards' part is one try block"
    block = body[tries[0]]
    assert isinstance(block, ast.Try)
    assert decider < tries[0], "the cards' part must come after the decider is registered"
    assert [ast.unparse(h.type) if h.type else "bare" for h in block.handlers] == ["Exception"]
    assert not [node for node in ast.walk(block) if isinstance(node, ast.Await)]
    # on its own: neither part is in the other's try, so one failing cannot stop the other
    assert "DashboardPlugin" not in ast.unparse(block)
    for other in body:
        if isinstance(other, ast.Try) and "DashboardPlugin" in ast.unparse(other):
            assert "CardsModule" not in ast.unparse(other)
    # run in a background task of the entry and stopped with it
    assert "async_create_background_task" in ast.unparse(block)
    assert "stop" in ast.unparse(block)
    for node in tree.body:
        if isinstance(node, ast.ImportFrom | ast.Import):
            assert "cards" not in ast.unparse(node)
    assert ast.unparse(body[-1]) == "return True"


def test_the_cards_part_imports_no_vt_names_no_entity_and_writes_nothing() -> None:
    tree = ast.parse(text(PACKAGE / "cards.py"))
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        for module in names:
            assert not module.startswith(("vtherm_api", "custom_components.versatile")), module
            assert "versatile_thermostat" not in module, module
    body = text(PACKAGE / "cards.py")
    assert not re.search(r"""["'](climate|sensor|binary_sensor|number|switch|select)\.\w""", body)
    for call in ("async_call(", "hass.services", "async_set(", "async_update_entry("):
        assert call not in body, call
    # VT's dashboard is not a dependency of the cards either
    assert "register_ui_plugin" not in body
    assert "stored_api" not in body


# --- the picture of the settings ------------------------------------------------------------------

PICTURES = ("points-en.svg", "points-pl.svg")
PICTURE_PARAGRAPH = re.compile(r"!\[[^\]]*\]\(([^)]*)\)")
SVG = "{http://www.w3.org/2000/svg}"


def every_text(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    return [one for value in node.values() for one in every_text(value)]


@pytest.mark.parametrize("language", ["en", "pl"])
def test_each_picture_named_in_the_texts_exists_and_is_in_the_served_folder(language: str) -> None:
    named: set[str] = set()
    for folder in (PACKAGE / "translations", FRONT / "translations"):
        for sentence in every_text(load(folder / f"{language}.json")):
            for address in PICTURE_PARAGRAPH.findall(sentence):
                assert address.startswith("{pictures}/"), address
                name = address.removeprefix("{pictures}/")
                assert (BUILT / name).is_file(), name
                named.add(name)
    assert named == {f"points-{language}.svg"}


ZONE_NAMES = {
    "en": ("Living room", "Bedroom", "Kitchen", "Bathroom"),
    "pl": ("Salon", "Sypialnia", "Kuchnia", "Łazienka"),
}
STARTS = {"en": "boiler starts", "pl": "kocioł rusza"}
WAITS = {"en": "boiler waits", "pl": "kocioł czeka"}
TOGETHER = {"en": "points", "pl": "punktów"}


@pytest.mark.parametrize("language", ["en", "pl"])
def test_the_pictures_name_zones_and_hold_no_degrees_no_script_and_no_address(
    language: str,
) -> None:
    body = text(BUILT / f"points-{language}.svg")
    root = ElementTree.fromstring(body)
    assert root.tag == f"{SVG}svg"
    assert root.get("width") == "360"
    words = {*ZONE_NAMES[language], STARTS[language], WAITS[language]}
    said: set[str] = set()
    for element in root.iter():
        tag = element.tag.removeprefix(SVG)
        assert tag in {"svg", "g", "rect", "circle", "path", "line", "text"}, tag
        for attribute, value in element.attrib.items():
            assert not attribute.startswith("on"), attribute
            assert "href" not in attribute, attribute
            assert "url(" not in value, value
            assert "//" not in value, value
        words_here = (element.text or "").strip()
        if tag == "text":
            figure = re.fullmatch(rf"\d+( W| {TOGETHER[language]})?", words_here)
            assert words_here in words or figure, words_here
            assert float(element.get("font-size", "0")) >= 12
            said.add(words_here)
        else:
            assert not words_here, words_here
    assert words <= said
    assert "°" not in body
    assert "%" not in body
    assert body.count("http") == 1  # the SVG namespace


def rows_of(language: str) -> list[tuple[list[float], list[int], int, bool]]:
    """Each row of a picture: its zones' powers, their points in the bar, the points together, and
    whether the boiler starts, by the words and by the flame."""
    root = ElementTree.fromstring(text(BUILT / f"points-{language}.svg"))
    found: list[tuple[float, str]] = []
    flames: list[float] = []
    for element in root.iter():
        place = re.match(r"translate\([\d.]+ ([\d.]+)\)", element.get("transform", ""))
        if place:
            flames.append(float(place.group(1)))
        elif element.tag == f"{SVG}text":
            found.append((float(element.get("y", "nan")), element.text or ""))
    rows: list[tuple[list[float], list[int], int, bool]] = []
    for top in (0, 90, 178):
        here = [said for y, said in found if top <= y < top + 90]
        powers = [float(said.removesuffix(" W")) for said in here if said.endswith(" W")]
        parts = [int(said) for said in here if said.isdigit()]
        (together,) = (int(said.split()[0]) for said in here if said.endswith(TOGETHER[language]))
        starts = STARTS[language] in here
        assert (WAITS[language] in here) is not starts
        assert any(top <= flame < top + 90 for flame in flames) is starts
        rows.append((powers, parts, together, starts))
    return rows


POWERS = {"small": 500.0, "middle": 1000.0, "middle_2": 1000.0, "big": 2000.0}


def cold(value: float) -> ZoneCall:
    """A zone by temperature with an open valve that is ``value`` short (kelvin)."""
    result = ZoneResult(
        blocked=None,
        demand=None,
        shortage_k=value,
        open=True,
        open_now=True,
        open_since=0.0,
        opening_known=True,
        opening=False,
        held_open=False,
        counts=True,
        resting=False,
        gone=False,
        unsure=False,
        state=ZoneState(),
    )
    return ZoneCall(result=result, settings=ZoneSettings(way=Way.TEMPERATURE))


def decided(names: tuple[str, ...], short: float) -> tuple[list[float], list[int], int, bool]:
    """What the rule makes of these zones, each ``short`` of its setpoint, as a picture's row."""
    weight = weights(POWERS)
    given = {
        name: ZoneCall(result=call.result, settings=call.settings, weight=weight[name])
        for name in names
        for call in (cold(short),)
    }
    decision = decide(HouseState(), HouseInput(zones=given), HouseParams(), 1000.0)
    parts = [round(decision.zones[name].part * 100) for name in names]
    together = round(decision.fill * 100)
    return [POWERS[name] for name in names], parts, together, decision.outcome is Outcome.HEAT


@pytest.mark.parametrize("language", ["en", "pl"])
def test_the_pictures_say_what_the_rule_does(language: str) -> None:
    half = HouseParams().limit_k / 2
    rows = [
        decided(zones, half) for zones in (("big",), ("middle", "middle_2"), ("middle", "small"))
    ]
    assert rows_of(language) == rows
    assert [starts for *_, starts in rows] == [True, True, False]
