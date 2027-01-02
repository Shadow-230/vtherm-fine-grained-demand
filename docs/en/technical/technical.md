[Polska wersja](../../pl/technical/technical.md)

# Zone Boiler Demand for Versatile Thermostat — technical documentation

Status: current.

This document describes how the plugin is built: its parts, one evaluation from start to end, its
lifecycle, what it stores and how it is tested. What it does for the user is in the
[user guide](../user-guide/user-guide.md). Abbreviations: Home Assistant (HA), Versatile Thermostat
(VT).

The names of modules, classes and functions are those in the code. Default values are not repeated
here: every one stands, with its basis, in `core/params.py`, and the guide lists those the user can
change ([12](../user-guide/user-guide.md#12-options-and-risks)).

## Contents

1. [Overview](#1-overview)
2. [Repository structure](#2-repository-structure)
3. [Component responsibilities](#3-component-responsibilities)
4. [One evaluation](#4-one-evaluation)
5. [Lifecycle](#5-lifecycle)
6. [Persistent state](#6-persistent-state)
7. [Testing](#7-testing)

## 1. Overview

The integration (domain `vtherm_zone_boiler_demand`) is a plugin of VT. VT's central boiler sends
the boiler's commands; the plugin answers VT's question whether to heat. It reads the thermostats
VT's central boiler counts (the zones), judges each one, joins them into one decision for the house
and keeps that decision ready for VT.

```mermaid
flowchart LR
    VT1[VT thermostats] -- vtherm_api --> Z[zones.py]
    Z --> R[runtime.py]
    R <--> C[core/: the rules]
    R --> B[vt_boundary.py]
    B <-- question and answer --> VT2[VT's central boiler]
    VT2 -- commands --> K[Boiler]
    R --> E[Entities, repairs, diagnostics]
    R --> D[Widgets and tab in the VTherm Dashboard]
    R --> L[Cards on the user's own dashboards]
```

Five principles hold the design together:

- **Pure logic in `core/`.** Every rule that decides is plain Python with no HA import: a state, an
  input, the parameters and the time go in, a new state and a result come out. The same core runs
  in the unit tests, in the simulator and in HA. `tests/core/test_core_isolation.py` enforces it.
- **Two doors to VT, both through `vtherm_api`.** `zones.py` reads the zones, `vt_boundary.py`
  talks to the central boiler. VT's own modules are never imported. `tests/test_layout.py`
  enforces both.
- **The plugin commands nothing.** It answers when VT asks, and asks VT to decide again when VT
  does not have the newest answer. Its one write is VT's number of active devices, set to 1 after
  the user confirms it in a repair.
- **Three answers.** Heat, no heat, or no answer. With no answer VT's own thresholds decide, so a
  fault in the plugin leads back to what VT does without it.
- **What is not known does not ask.** A zone that cannot be read adds nothing to the call and holds
  nobody back. A missing, wrong or infinite value is unknown, never a full valve or a cold room.

## 2. Repository structure

```text
custom_components/vtherm_zone_boiler_demand/   the integration (HA side)
├── core/                                        pure logic, no HA imports
├── llm.py                                       the read-only tools for AI assistants
├── translations/                                en.json (the source) and pl.json
└── frontend/                                    the built modules (dashboard, cards) and their licenses
frontend/                                        its source (TypeScript, Lit, Vite)
├── src/                                         the widgets, the tab's pages, the chart, the cards
├── translations/                                the modules' own texts
├── tests/                                       unit tests
└── e2e/                                         the widgets in a real VTherm Dashboard and the cards, in a browser
tests/                                           tests: core/, sim/, and the HA side
sim/                                             the simulator of houses, boiler and VT's rule
scripts/                                         helper scripts
├── env.sh                                       runs a command with its tools and caches inside the project
├── vendor.sh                                    fetches VT's released sources for the tests
├── bootstrap_node.sh                            puts Node.js into .tools/
├── bootstrap_browser.sh                         puts a headless Chromium into .tools/
├── bootstrap_dashboard.sh                       puts the VTherm Dashboard's release into .tools/
├── brand.py, readme_images.py                   draw the icons and the documentation's diagrams
├── ci_select.py                                 decides what the test workflow runs
└── release.py                                   checks a release tag and prepares its GitHub release
.github/                                         workflows, the test environment, branch rules
docs/                                            the documentation, one folder per language
├── en/                                          English, the default
├── pl/                                          Polish: every current document, the same layout
└── images/                                      pictures shared by every language
```

`.tools/`, `.venv/`, `.tmp/` and `vendor/` are made on each machine and are not in the repository.

## 3. Component responsibilities

### The rules (`core/`)

| Module | What it does |
|---|---|
| `reading.py` | Turns the raw values of a zone (`ZoneRaw`) into what the rules know of it (`ZoneInput`), with the first problem found: not linked, not ready, mode unknown, too old, stopped by VT's safety |
| `zone.py` | What one zone does, whatever its way of calling: whether it wants heat, whether its valve or relay counts as open, whether a relay rests in its pause, how far below its setpoint it is, whether its thermometer is silent (`step_zone`) |
| `house.py` | The house's decision from all the zones: each zone's part by its way, the sum, the start and its taking back, who is in the call and who holds it, and the heat (`decide`) |
| `held_off.py` | Whether an entity holds the heating off: only "on" holds, and a hold whose entity cannot be read lasts `UNREADABLE_S`, 2 minutes, more |
| `answer.py` | The answer over time: how long it holds, when the plugin may answer again after a break, when VT must be asked again |
| `compare.py` | The answer beside what VT's thresholds would decide, in minutes and in spells |
| `rogue.py` | The flag of a zone that keeps asking for heat |
| `never.py` | The flag of a zone that can never call the boiler |
| `persist.py` | How long a condition must hold before a repair is raised or cleared |
| `heat.py` | Whether the radiators get no heat from the boiler, worked out from VT's questions, the pump and the clock |
| `history.py` | The last 24 hours as points, gaps included, for the chart |
| `params.py` | Every parameter with its default, its basis, its range and its checks |

**What a zone does.** `step_zone` knows nothing of the way of calling. It says whether the zone wants
heat (a wish), whether the valve or relay is reported open and for how long, and whether a relay is in
the OFF phase it can bridge. A zone without a fresh temperature is unsure: it has no part and no place
in a call.

**The house's decision.** `decide` sums the zones of each way apart, and the two sums are never added. By
temperature a zone's part is the shortage over its own limit, which comes from its power beside the median
of the zones; a sum of 1 starts a call. By power a zone asks for its request times its power, in watts; a
sum at VT's power threshold starts a call. Either sum needs one of its zones reported open. A zone with
watts of its own also starts one when it asks for them; a zone that may not call alone adds at most as
much as the others of its way. After the start the call is one for the house: it is taken back while the
boiler has not run, and goes on until the zones that hold it are done. By temperature each zone holds it
to its own end. By power the zones that count hold it together while their sum is not under the threshold
minus `hysteresis_w`, and a zone with watts of its own while it is not under them minus the same; each only
once it has reached its start in the call, and again once it has been under its end. A resting relay keeps its place in the call, but its watts hold nothing. While neither holds, a zone by power is
only heated along: for the others it is as if it were not in the call. Every request above 0 counts.
"Heat" is given in one place, only while the water has a way. While the heating is held off
(`held_off`), "heat" becomes "no heat" with its own reason; members, sums and the call are worked out as
without it, and VT's thresholds deciding is not touched. That reason stands wherever the zones need enough,
and for long enough, for a start or the call goes on, also while no valve is open. Every decision names each zone's part in it
(`ZoneShare`), and the texts on the screen are made from those codes only.

**The flags** (`rogue.py`, `never.py`) tell the user about a zone. They change no decision.

### Reading VT's zones (`zones.py`)

- It registers one feature manager factory with the API object VT stored for itself. It never
  creates that object. VT then hands over each thermostat, and the plugin keeps one link for each
  (`ZoneLink`).
- A zone is a thermostat with "Used by central boiler" ticked in VT, enabled, with its climate
  entity enabled. The others are only listed.
- `read_zone` reads the thermostat's runtime view, not the state of an entity: the mode and the
  reason it is off, the demand, the temperatures and the age of the measurement, whether the emitter
  is active, VT's safety delay. The power, whether the thermostat gives a demand as a number and a
  relay's cycle come from VT's entry for the thermostat.
- A link adds nothing to VT. Every method catches every exception, tells VT "no change" and only
  schedules an evaluation for later: the plugin never evaluates inside a call of VT's.

### VT's central boiler (`vt_boundary.py`)

- `BoilerDecider` is the object VT asks. It answers from memory with no input or output, and
  remembers what VT passed: what VT's thresholds would decide and the last command VT had sent.
- `DeciderRegistration` registers it (`register_central_boiler_decider`), asks VT to decide again
  (`request_central_boiler_decision`) and removes it. Only the library's typed error tells that the
  running VT cannot ask a plugin; a method being there proves nothing.
- VT has one place for such a plugin. Another one there is neither replaced nor taken over later.
- `read_central` reads whether the boiler's two commands are set, VT's activation delay (the time the
  valves get to open) and its two thresholds. The power threshold is also given in watts, by the unit of
  VT's number entity (W or kW), for the zones by power. `set_count_threshold` is the plugin's only
  write.

### The loop (`runtime.py`)

`ZbdRuntime` holds the states of the zones and of the house, evaluates, keeps the last result
(`Snapshot`), gives the command to VT and tells its listeners. VT's power threshold, its activation
delay and the zones' powers are read in every evaluation; the last ones read stand while they cannot be
read. The state of the entity that holds the heating off is read by `held_off.py` in every evaluation,
and followed by `core/held_off.py`. `ControlView` says in one word whether VT follows: `active`, `waiting`, `unsupported`, `taken` or
`not_configured`. [Section 4](#4-one-evaluation) follows one evaluation.

### Settings (`options.py`, `config_flow.py`, `settings_api.py`, `units.py`)

- `options.py` is the one table of the settings: which page shows which field, its unit and step, when
  it is shown (`visible` conditions), what is refused, what is stored. Defaults and ranges come from
  `core/params.py`. It imports no HA.
- `config_flow.py` draws the setup and the options from that table: the page "Home", a list of the
  zones and a page for each zone. Nothing is saved before "Create" or "Save and finish".
- `settings_api.py` serves the same pages to the dashboard's tab, for administrators only. A page is
  saved whole or not at all, and a save made from settings that have changed since is refused. Each zone has one record,
  and saving a zone copies that record and leaves the others as they are.
- `units.py` is the one place that knows the user's temperature unit. Inside, a difference is always
  in kelvin.
- The entity that holds the heating off is stored as `"held_off": {"entity_id": ...}`, only when picked.
  The tab shows it, only once picked, and cannot change it.

### What the user sees in HA

| Module | What it does |
|---|---|
| `entity.py` | The base of the entities and the one place that words a snapshot as states and attributes; watts are rounded to whole ones here |
| `binary_sensor.py` | The heat call: the answer VT gets; "Heat unavailable" |
| `heat.py` | `HeatWatch`: feeds the rule of `core/heat.py` with VT's questions, the pump's entity and the clock, for the sensor "Heat unavailable" |
| `sensor.py` | The agreement with VT's rule, the two minute counters, each zone's state: whether it needs heat, its way of calling, its watts and its own limit |
| `issues.py` | The repairs: `IssueWatcher` reads each condition after every evaluation and raises or clears it after its hold time |
| `repairs.py` | The two repairs with a button: VT's thresholds both off, and a zone that keeps asking |
| `diagnostics.py` | The diagnostics download, without zone names and entity ids |

Entities of a zone are added when VT's central boiler starts to count it and removed when it stops.
Their registry entries stay, so the same entities come back.

### The VTherm Dashboard and the cards (`dashboard.py`, `cards.py`, `websocket_api.py`, `history.py`, `frontend/`)

- `dashboard.py` serves the built module and declares it through VT's API (`register_ui_plugin`).
  Without the dashboard nothing happens. A refusal is logged once and never raised.
- The module has three widgets, for the house, for all the zones and for each thermostat, and a tab
  with the pages Overview and Settings. The widgets take the places of the dashboard's own tiles for
  the boiler and for the thermostats' summary.
- `cards.py` serves a second module with three cards for the user's own dashboards. While the plugin runs,
  HA's frontend loads it on every page (`add_extra_js_url`); stopping the plugin takes the address
  back. It needs neither the VTherm Dashboard nor VT's API. The address of each module carries a digest
  of its content, so a browser never keeps an old copy.
- The gauge, the chart and the list of the zones are the same code in the tab and in the cards.
- The modules ask four WebSocket commands; the cards use only the first two:

| Command | Who may ask | What it gives |
|---|---|---|
| `vtherm_zone_boiler_demand/dashboard` | any signed-in user | what the entities and the repairs show now, with how near each way is to a start, VT's power threshold, the hysteresis and where a call by power ends, and each zone's way, share or watts, power, own limit, temperature and setpoint in HA's unit |
| `vtherm_zone_boiler_demand/history` | any signed-in user | the last 24 hours for the chart |
| `vtherm_zone_boiler_demand/settings` | administrators | the settings pages with their texts, values and ranges |
| `vtherm_zone_boiler_demand/settings/save` | administrators | saves one page, or says what is wrong with it |

- The first three only read and never evaluate, so no number of open pages can reach the heating.
- What is not current is not shown as current: after a failed evaluation, or when the snapshot is
  too old, the answer holds no zone and no figure of the house.

### Tools for AI assistants (`llm.py`)

- Home Assistant collects the four tools from this file when it puts a set of AI tools together, for
  its MCP server and for a voice assistant with a language model. The plugin has no MCP code of its
  own.
- Nothing in the package imports the module, so a failure in it does not touch the heating. A tool
  never raises: it gives an error result.
- The tools are in the set "Assist" only (newer Home Assistant shows it as "Device control"), and only
  while an entity of the plugin is exposed to the assistant asking. Each call checks it again,
  because a set once put together may still be in use. HA's MCP server puts it together anew for each
  call: there a tool that was taken back is "not found".
- Every answer has `notes`: what its keys mean. An AI app connected through MCP may never ask for the
  text that explains the whole set.
- One rule names a zone, for every tool: VT has the thermostat now and its climate is exposed. It is
  named by VT's current title. Other zones are only counted, and their ids are never told.
- A question evaluates nothing, stores nothing, calls no service and asks VT for no decision. The
  answers come from what the plugin already holds, by the same functions as the entities and the
  dashboard's commands. The tools hold no formula of the rule.
- What is not current is not told as current, and of a house that was not judged no figure of the
  zones together or of the call is told.

## 4. One evaluation

`ZbdRuntime.async_evaluate` runs every 30 seconds. It also runs soon after a zone's climate changes
state, after the state of the entity that holds the heating off changes, after a control cycle of VT's
and when a thermostat appears or goes, at most once in 5 seconds. Only the beginning of a hold does not
wait those 5 seconds. A change of VT's power threshold starts none: it is read at the next one.
It does no input or output and never raises.

```mermaid
flowchart TD
    A[Timer or event] --> B[Check the registration of the zones' links, read VT's central settings]
    B --> C[For each counted zone: read_zone, read, step_zone]
    C --> D[The flags: observe, observe_never]
    D --> E[The house: decide]
    E --> F{Could this evaluation judge the house?}
    F -- yes --> G[It becomes the answer, with its time]
    F -- no --> H[The last answer stays, for 2 minutes at most]
    G --> I[Compare with VT's thresholds, keep the snapshot]
    H --> I
    I --> J{Does VT have this answer, and follow it?}
    J -- no --> K[Ask VT to decide again]
    J -- yes --> L[Entities, repairs, the chart]
    K --> L
```

- **All or nothing.** Everything is computed first and kept only when nothing can fail any more. An
  evaluation that raises leaves every state as it was, and the error is logged once per run of
  failures.
- **Which evaluation judges.** Not one that raised, not one where the plugin's own settings or clock
  cannot be used, and not a blind one, where VT does not take the plugin's links or no counted zone
  can be read. A thermometer that went silent is not blindness: that zone has no say, the others
  are judged, and with all of them silent the answer is no heat.
- **Whether the boiler has run** is worked out from VT's questions, which carry the command VT had
  sent before them. It tells the core whether a call may still be taken back.
- **A "heat" after a "no heat"** is given only once VT has taken that "no heat", so that VT counts its
  activation delay from the beginning. While VT has no central boiler it takes none, so no new "heat"
  is given.
- **An answer that could not be judged** stays "heat" only while the boiler runs and the heating is not
  held off; else it is "no heat", and the core is told so.
- **While the heating is held off** the answer is not compared with VT's thresholds, and the time counts
  for no zone as run or asking time (`rogue.py`).
- **How long an answer holds.** `ANSWER_MAX_AGE_S`, 2 minutes, measured when VT asks. After that
  there is no answer, and the plugin answers again only once judged evaluations have gone on for
  `RECOVER_S`, 3 minutes. The first one after a start answers at once.
- **When VT is asked to decide again.** VT decides only when something changes on its side. After
  every evaluation, also a failed one, the plugin asks VT to decide again in three cases: VT last
  got another answer, VT was reloaded, or the last command VT is known to have sent still differs
  from the answer after 90 seconds (`FOLLOW_MARGIN_S`), for a start with VT's activation delay on
  top. VT then puts its question as at any other time.
- **"Heat unavailable" is apart from this.** `HeatWatch` is told of each question of VT's in the next turn of
  the event loop, and has a timer of its own. It asks VT nothing and changes nothing in the answer. VT's
  question carries the command sent before it, so a start is only assumed until a later question confirms
  it; one that never went out leaves the old count as it was.
- **After the decision.** Entities, repairs and the chart's record are listeners. One that fails is
  logged and stops neither the others nor the answer.

## 5. Lifecycle

**Setup** (`async_setup_entry`). The order matters, because registering makes VT decide at once:

1. The settings are read from the options. One that cannot be used goes back to its default, and a
   repair says so.
2. The runtime restores its totals, registers its links with VT and makes the first evaluation.
3. The watch of "Heat unavailable", the entities and the repairs start. If the watch fails, the plugin runs
   without that sensor.
4. The decider is registered: from now on VT asks the plugin.
5. The dashboard's module, the cards' module, the 24-hour record and the settings commands start last. Whatever fails
   there is logged and leaves the heating alone.

Should a step before the fourth fail, the runtime is stopped and nothing was registered. VT missing
is not a failure: the plugin runs, says so and registers once VT is there.

**A change of settings** applies in the running loop, without a reload: the zones' timers and the
registration with VT stay.

**A restart of HA.** Nothing waits for all the zones: each counts as soon as it is read. A valve's
opening is counted from its first report, so a burning boiler is stopped once and there is no heat for
VT's activation delay.

**A reload of VT.** VT hands its thermostats over again and the plugin gets new links. The plugin
then asks VT to decide again.

**Unload, disable, remove.** The entities go first, then the runtime stops: the decider is taken
back, so VT's thresholds decide at once, and the totals are saved. Should the entities not unload,
the runtime goes on and VT keeps asking, except for a disabled or removed plugin, which is taken
back from VT in any case. A reload keeps the repairs for the next start; disabling deletes them;
removing also deletes the 24-hour record.

## 6. Persistent state

| What | Where | Written |
|---|---|---|
| The settings, with one record for each zone | the options of the config entry | at "Save and finish" and at a save in the tab |
| The totals of the two flags and of the comparison with VT | HA's storage, `vtherm_zone_boiler_demand.checks` | at most every 10 minutes, and at stop |
| The last 24 hours for the chart | HA's storage, `vtherm_zone_boiler_demand.<entry>.history` | at most every 10 minutes, and at stop |

- **The options** hold only what differs from the defaults, in the core's units. A setting left
  alone follows the default when an update improves it; a zone's way of calling is always stored. An
  unknown key beside them is kept as it is and never read; an unknown setting inside a record goes at the
  next save.
- **The totals** are restored part by part: one that cannot be read starts again, and the others
  stay.
- **The record** has at most one point a minute, besides every change of the call, and never more
  than 3000. A time nobody watched is a gap, not a zero. A damaged file can only empty the chart.
  A file of an older format is dropped and the chart begins anew.
- **Nothing that decides is stored.** Openings, the call and the count of "Heat unavailable" begin afresh
  at every start, so no old state can start or hold the boiler. A crash loses at most 10 minutes of the
  totals and of the chart.
- Of these three, only the 24-hour record holds zone names.

## 7. Testing

1. **Core tests** (`tests/core/`): plain pytest, no HA, no network. A change in `core/` starts here.
2. **Tests of the HA side** (`tests/`): HA runs inside the test process, no instance and no network.
   VT is played by `tests/vt_fakes.py`; `tests/test_with_vt.py` runs the plugin beside the real
   released VT, fetched by its release commit.
3. **The dashboard's and the cards' modules** (`frontend/`): their unit tests, their types, the widgets
   and pages in the real VTherm Dashboard and the cards on a page of their own, in a headless browser.
   `tests/test_frontend.py` checks that the built modules fit their source.
4. **A test Home Assistant**: the scenarios named in the pull requests, run before a release.

`tests/test_llm.py` also checks that a zone that is not exposed is named in no answer of any tool,
and that asking changes nothing.

Every input has negative tests too: wrong type, out of range, not a number, missing, too old,
contradictory. They check what the house would do, not only that nothing crashed.

**The simulator** (`sim/`, `python -m sim.run`) steps generic houses, a boiler and VT's own rule
through made-up weather, with the plugin's real core inside, and measures comfort, starts and
needless heating. `sim/criteria.py` holds what a run is judged by. Its model of VT is
written from VT's documented behaviour. No real home is described in it.

**Guards of the repository** keep the rules above true: `test_layout.py` (how VT is reached, no
other write), `test_translations.py` (the same keys in every language), `test_docs.py` (links, and
both languages with the same headings), `test_release.py` and `test_ci_select.py` (the release and
the checks on GitHub).

**Running the checks.** Locally, run only what the change touches; the pull request runs every test
once, on the newest and the oldest supported HA. Each module keeps at least 95 % coverage with
branches, the setup and options flows 100 %. The commands are in
[`CONTRIBUTING.md`](../../../CONTRIBUTING.md), "Before a pull request".
