# Plan 0.1 — VTherm Fine-Grained Demand

The first version: the skeleton, the pure logic, the simulator, Home Assistant, the docs, control
through VT's extension point, and the tiles in the VTherm Dashboard. 🔒 marks a stop for the
owner; ✅ a finished step. Revised 2026-12-17 (below): the behaviour defined first, the base of
0.1 narrowed to a good boiler call, the steps after P2 rewritten, the work built by sub-agents in
roles. Revised 2026-12-25 (below): no observing; control built now, merged once VT releases its
extension point.

Source: the owner's reference of 2026-12-14 (private) and his answers of the same
day. The decision logic and its parameters are drafted in the git-ignored `research/`
(`research/2026-12-17-behaviour/definition.md`, from the literature, 2026-12-17): nothing of
their values is published before they are built.

## Decisions (the owner, 2026-12-14)

| # | Question | Decision |
|---|---|---|
| — | What | a separate plugin, VTherm Fine-Grained Demand; domain `vtherm_fine_grained_demand`; "Decides when the boiler heats, room by room, for Versatile Thermostat" |
| — | How | through VT, not around it: VT's central boiler stays the base and keeps working without the plugin; the plugin decides through VT's extension point and VT still sends the commands; the plugin never writes to the boiler or VT's helper |
| — | Versions | released versions only (VT, `vtherm_api`, SmartPI) |
| O1 | Licence | AGPL-3.0-only; the owner's own files from his other projects may be copied and adapted; nothing from VT's code (`vendor/`, the `vtherm/` workspace) |
| O2 | Until VT releases the extension point | observe only. Before the release, VT's decision is read from the entity VT's central boiler switches, picked by the user in the settings; after it, observing means registering as the decider and always answering "VT decides" (`None`), VT then passing its own threshold result |
| O3 | A VT without the extension point, once control exists | observe only, and say why (a repair issue) |
| O4 | Settings per house, or per house and room | after the simulator (P3) |
| O5 | The values (minimum burn, waits, limits) | after the simulator (P3); cautious defaults until then |
| O6 | The criteria | as proposed (below) |
| O7 | The pattern of the skeleton | another project of the owner's, read-only |

## Decisions (the owner, 2026-12-17)

| # | Question | Decision |
|---|---|---|
| — | The behaviour | defined before more code, from the literature (ASHRAE Guideline 36, the UK boiler interlock, trade and maker practice, VT's code, the owner's data, VT #2345); twelve decisions D1–D12 and the settings (§15), private until built |
| D1 | Minimum burn, minimum rest, off-delay, a starts budget | **not FGD's** (the owner's split of 2026-12-15); removed from the core built in P2 |
| — | The base of 0.1 | "a good, sensible boiler call": judged on two reference cases — VT #2345 (warm zones held ajar do not call; the cold zone is served; a calm start; the zones counted shown) and a small floor zone on a relay (a small, lasting demand may start the boiler; the call follows the relay's real opening, never a burn into the bypass) — plus hysteresis on every limit |
| — | Checks kept in 0.1 | the zone that keeps asking (in Guideline 36's form) and the zone that can never call |
| — | Words | "zone", not "room": one VT thermostat is one zone (code, interface, docs) |
| — | Coupling between zones | not in 0.1; zone groups considered later if the simulator shows a double count; heat between zones and its delay are the zone regulator's (SmartPI), not FGD's |
| — | Tests on a real Home Assistant | the owner's separate session; here only the scenarios to repeat there |
| — | Building | by sub-agents in roles (`CLAUDE.md`), at most two at once |
| — | The 🔒 stops of P2a–P5 | the owner, 2026-12-17: "zatwierdzam plan, wykonaj pełny plan, zaraportuj, gdy wersja 0.1 będzie gotowa" — taken on Claude's recommendation, each recorded in its step; the stops that need the owner remain (his test session, tags, the upstream releases) |

## Decisions (the owner, 2026-12-25)

They win over what the plan says elsewhere.

| # | Question | Decision |
|---|---|---|
| D-1 | The answer to VT | a working plugin always answers heat or no heat; a zone it cannot judge does not ask |
| D-2 | After a restart | only fresh readings; a valve open at the first reading counts at once, later ones after their delay; one extra start accepted |
| D-3 | VT's thresholds | they decide only while the plugin does not work; both off is a repair whose button, once confirmed, sets the number of active devices to one; a threshold in use is never touched |
| D-4 | Data | through VT's API alone, the thresholds excepted |
| D-5 | Holding back a boiler's start | not the plugin's: a separate matter |
| D-6 | When | control built now and kept in `qas` (the owner, 2026-12-26; until then it waited on its own branch); 0.1.0 is released only after a VT release holds the extension point; betas go out before it, while VT 13.1.0 is a pre-release (the owner, 2026-12-26) |
| D-7 | Observing (O2, O3, the mode in General) | **withdrawn**: the plugin decides as soon as it is set up; with a VT that cannot ask, VT's thresholds decide and a repair says so |
| D-8 | The VT it needs | 13.1.0 or newer, required by 0.1 (the owner, 2026-12-26): the first with the extension point, that day a pre-release, tested against by its commit. Whether a VT can ask is asked of VT, not read from its version; an older one leaves the decision to VT's thresholds, and a repair names both versions |
| — | The VTherm Dashboard | in 0.1: two tiles, for the house and for a thermostat, in place of VT's three boiler tiles while the plugin is set up |
| — | A very cold zone | 2 °C short for 2 minutes asks without the wait |
| — | A switch per zone, "may call the boiler" | in 0.1: off, the zone never calls the boiler alone, however cold; it counts beside an open zone that may call |
| — | A relay's short OFF phase | a zone that counts stays counted while its relay is off for less than "Time for the valve to open", where VT's OFF phase, (1 − demand) × cycle, is to be shorter than that too. It changes the earlier rule, by which the call followed the relay's ON phase alone. That a thermal actuator closes as slowly as it opens is assumed (the owner, 2026-12-26: item L) |
| — | Zone groups | not in 0.1: the guide describes a Home Assistant group of the switches |
| — | GitHub | branches, rulesets, workflows and release set up; `dev` is gone |

## Goals and criteria (O6)

- Every zone that needs heat gets it, and the boiler is called only when a zone really takes heat.
- Judged in the simulator against two baselines — VT with a device count of 1, VT with a power
  threshold — at the same weather (revised 2026-12-17; the starts and burns criteria left with D1):
  - the two reference cases pass;
  - every zone with a lasting shortfall served within its bounded wait; no zone more than 0.5 °C
    below its setpoint for over an hour;
  - no call without a real opening (no burn into the bypass);
  - fewer needless-call minutes than the baselines; a call that does not flicker;
  - no more gas than the better baseline; starts and burns shown, not targets.
- Safety first: this switches real homes' heating — when in doubt, the more cautious option.

## Architecture

### Through VT's extension point (in VT from 13.1.0)

- The plugin registers as the central boiler's decider (one at a time). At every central-boiler
  decision VT asks it: heat or no heat; "VT decides" (`None`) only where the plugin has no answer it
  can trust. The answer is instant, from memory, without I/O.
- The plugin asks VT to decide again when its own answer changes.
- No plugin, an error, or no trusted answer → VT's thresholds, the safety net the installer sets
  (non-zero). VT keeps the commands, the activation delay, the keep-alive, its on/off state and
  event — Auto-TPI, VT's boiler sensor and every automation work unchanged.
- The exact names come from the upstream pull requests: the plugin's VT boundary is one module
  (`vt_boundary.py`) that detects the capability (`hasattr`, the typed errors) and adapts once the
  API is released.

### The plugin's side

- The zones are read only through `vtherm_api` (a feature manager, one module: `zones.py`).
- Its own hard limits: a zone off or its window open, data stale or unknown — never "on" against
  them.
- It checks what VT did: VT's commands against its own answer, after VT's activation delay and a
  margin; a difference raises a repair issue.
- Documented for the installer: VT's central boiler configured (commands set), its thresholds
  non-zero (the fall-back while the plugin is silent).

### Coexistence

- SmartPI reads no central boiler; with VT deciding through the plugin, VT's boiler state is the
  real commanded state, so Auto-TPI learns right.
- Other plugins (inhibition, auto-start/stop, the VTherm Dashboard) are untouched; an inhibited
  zone simply asks for nothing.

## What the plugin creates

- a binary sensor, the heat call (its decision), with the zones counted, the rule that counted
  each, and VT's own result beside it;
- per zone: its request (none, partial, full) and why;
- per zone: the switch "may call the boiler", for automations;
- what VT's own rule would have decided beside the plugin's answer, with the minutes each differed;
- repairs: VT or its central boiler missing or not configured, its thresholds both off, a stale
  zone, a zone that keeps asking, a zone that can never call, VT without the extension point,
  another plugin deciding, VT not doing what the plugin answered, a boiler that may be left on;
- two tiles for the VTherm Dashboard; a diagnostics download; translations EN and PL.

## Settings (O4)

A menu: **General** (the level of detail),
**Zones** (one field: the zones that may start the boiler alone; a zone that never should is
unticked in VT's own central boiler), **When to heat** (the cold zone's wait; the power criterion,
off by default), **Advanced** (thresholds and hysteresis, stale data; at the advanced
level). The checks of VT stand in the menu's description; "Create" only when complete. No output
entity: VT sends the commands. Every option has a cautious default and a translated description of
what it does and what it risks.

## Layout

    custom_components/vtherm_fine_grained_demand/   the plugin
      core/            pure logic, no Home Assistant imports
      zones.py         the only module reading the zones (vtherm_api)
      vt_boundary.py   the only module talking to VT's central boiler (vtherm_api)
      __init__.py manifest.json config_flow.py options.py const.py runtime.py
      entity.py binary_sensor.py sensor.py switch.py diagnostics.py issues.py repairs.py
      dashboard.py websocket_api.py icons.json translations/{en,pl}.json brand/
      frontend/        the tiles' built module and its licences
    frontend/          the tiles' source, their tests and the browser tests
    sim/               the simulator, not shipped (P3)
    tests/core/        pure tests, no Home Assistant
    tests/             Home Assistant tests, with the real VT from vendor/
    docs/en/ docs/pl/  the documentation
    scripts/           env.sh, vendor.sh, release.py, ci_select.py, the bootstrap scripts
    devenv/            the test Home Assistant, later; local.env and ssh/ git-ignored

## Steps

### P0 🔒 — the owner's answers ✅

O1–O7 answered; the consents given (the git repository linked to GitHub; the tools of the
skeleton); the bot's push access checked (2026-12-14).

### P1 — the skeleton

| Step | What | Done when |
|---|---|---|
| P1.1 ✅ | git repository, linked to `Shadow-230/vtherm-fine-grained-demand` | `git remote -v` |
| P1.2 ✅ | `scripts/env.sh`; uv 0.13.15 from PyPI, SHA-256 checked, into `.tools/bootstrap/`; Python 3.14.11 into `.tools/python/` (`--no-bin`); `.venv/` with the `test` and `ha` groups under Home Assistant's constraints | `uv cache dir`, `uv python dir`, `uv python dir --bin` inside the project |
| P1.3 ✅ | VT 12.1.1's sources into `vendor/` by its release commit (`scripts/vendor.sh`) | VT loads beside the plugin in a test |
| P1.4 ✅ | the integration: manifest, a confirmation-only config flow, an entry that does nothing, `core/`, translations EN and PL, `LICENSE` | the tests pass on Home Assistant 2026.12.2 and 2026.11.0 |
| P1.5 ✅ | guards: `core/` without Home Assistant; VT only through `vtherm_api` in its two modules; translation parity; the release check | each with a negative test |
| P1.6 ✅ | `CLAUDE.md`, `CONTRIBUTING.md`, `README.md` and `README.pl.md`, `CHANGELOG.md`, `hacs.json`, `.gitignore`, `CODEOWNERS`, this plan | — |
| P1.7 ✅ | CI: tests on the supported and the oldest Home Assistant, the docs-only short path, coverage floors, early warnings (newest VT, newest `vtherm_api`), hassfest, HACS, release drafting | the first run green (pull request #1, 2026-12-14) |
| P1.8 ✅ | the first push creates `main` and `dev` (2026-12-14); the workflows follow in a pull request into `dev` once the owner grants the bot the `workflow` scope for that push | the branches on GitHub |
| P1.9 🔒 ✅ | the owner reviews the skeleton and applies the rulesets (`.github/rulesets/`) | accepted and applied, 2026-12-14 |
| P1.10 ✅ | the set-up on GitHub (the owner, 2026-12-25): no `dev`, working branch → `qas` → `main`, one required check, the full test set in parts; later steps that say `dev` mean `qas` | the rulesets applied and `dev` gone |

The mark (`brand/`, the owner's choice of 2026-12-26, in place of the flame of 2026-12-14): a white
house on a dark blue square, four rooms, two of them warm in red and orange, drawn by
`scripts/brand.py`; one icon for both themes, the logo and the README banner in light and dark.

### P2 — `core/` ✅

Demand, requests with hysteresis, the bounded wait, weights, the house's decision, debounce,
minimum times, hard limits — pure functions, unit and negative tests (2026-12-14).

| Step | What | Module |
|---|---|---|
| P2.1 ✅ | the parameters, their draft defaults and their checks | `core/params.py` |
| P2.2 ✅ | one room's request: demand with hysteresis, the bounded wait, the shortfall levels, the room's hard limits | `core/room.py` |
| P2.3 ✅ | the house's decision: weighted requests and ignores, VT's power criterion kept, the off debounce, the minimum burn and rest, VT stopped, "VT decides" | `core/house.py` |
| P2.4 ✅ | the rogue room flag | `core/rogue.py` |
| P2.5 ✅ | the parts together on #2345's case (a toy model; the simulator judges) | `tests/core/test_chain.py` |

Choices made in P2, to confirm in P3:
- **When the plugin cannot judge, VT decides** (answer "defer"): VT's own state unknown, no room
  the plugin can read, no usable clock, wrong parameters. A room that is off or has its window
  open is known (it needs no heat); a stale room or one without data is not, and asks for
  nothing.
- **Wrong input is unknown, never a request:** a demand outside 0–1 (a percentage given as 45), a
  temperature outside −40…60 °C, NaN, infinity, a wrongly typed flag.
- **A fresh start owes no minimum time** (no history); a clock that goes back restarts the timers.
- **Own values, provisional:** the level release 0.3 K; the minimum rest 3 min (G36's 15 min is a
  plant rule, too long for a cold room in a house).
- **Not yet:** an over_climate room without a proportional algorithm (no demand 0–1) asks only
  through its shortfall until P4 designs its demand.

The parts of P2 that D1 and the definition of 2026-12-17 replace (the off debounce, the minimum
burn and rest, the rogue room by the last hour, the levels in the call, the chain test's starts
and burns) are reworked in P2b; P2 stays as history.

### P2a 🔒 — the behaviour defined

The definition and its decisions (D1–D12, the settings) from the literature, 2026-12-17; D1
accepted by the owner; the others on Claude's recommendation under the owner's go-ahead of the
same day.

### P2b — the core to the definition (each item: plan, critic, code beside tests, critic, docs)

| Item | What |
|---|---|
| A ✅ | "zone" everywhere (`core/zone.py`, `zones.py`, the guards, the translations); the minimum burn, minimum rest and off debounce out, with their parameters and tests |
| B ✅ | the call: a zone's request on demand (a pair) or after the bounded wait; partial requests (a moderate shortfall, a lasting demand); "may start the boiler alone"; a valve under its opening threshold counts nothing; a switch zone counts in its relay's ON phase; no call without a real opening; the power criterion only on zones short of setpoint; hysteresis — a pair and a persistence — on every limit; the house's call on at a full request, off only when no open zone asks; "VT decides" when an asking zone's opening is unknown |
| C ✅ | the start-up gate (every counted zone ready and fresh for one cycle); the call explains itself (the zones counted, the rule for each); the two reference cases as named tests; the zone that keeps asking (Guideline 36's form) and the zone that can never call |

### P3 🔒 — the simulator (item D) ✅

Its own small model: zones with power, heat capacity and loss (fast
radiators, slow floors), TPI-like and SmartPI-like regulators, valves with an opening threshold and
relays, internal walls and doors between some zones, a boiler with minimum and maximum output; cold
and mild days; a restart. Houses: the two reference cases first; warm zones held ajar with one cold
zone; an open kitchen with a living room; a room with a floor and a radiator on two thermostats; a
zone that keeps asking. Variants: VT's device count of 1, VT's power threshold, the plugin with full
requests only, the plugin with partial requests. Metrics: each zone's time short, worst shortfall
and wait; needless-call minutes; calls without a real opening; request flips; gas; starts and burns
shown. The values and O4, O5 follow (under the go-ahead of 2026-12-17: on Claude's recommendation,
recorded).

- D ✅: the simulator (pull request #9); the judge's later changes, the rogue check on ASHRAE
  Guideline 36's reset request, and the default values — the owner's choice of 2026-12-18: the
  literature's where it gives one (ASHRAE Guideline 36, thermal actuator makers), the simulator's
  where it is silent. A further rule change the runs ask for goes to a later item.

### P4 — Home Assistant, observing only until P8 (items E1, E2, E3)

- E1 ✅: the zones' reading through `vtherm_api` 0.14.1 (the counted zones, their data and freshness,
  VT's off reasons and safety), VT's boiler state and central mode, the house's loop (every 30 s
  and at the zones' changes, the answer kept in memory); observing only.
- E2 ✅: the config flow and options (the menu above): General (the level), Zones, When to heat and,
  at the advanced level, Advanced (requests and hysteresis, the boiler call and start-up, stale
  data); the menu shows what the plugin finds in VT; only changed values stored; saving restarts
  once, a change of the level alone restarts nothing.
- E3 ✅: the entities, repairs, diagnostics; translations EN and PL — in two parts:
  - E3a ✅: the heat call beside VT's boiler, the agreement with VT and the minutes they
    differed, a request sensor per zone, diagnostics; observing only.
  - E3b ✅: the repairs (each after its cause has lasted), the boiler pick when VT's sensor is
    not found, the reset of the zone that keeps asking.

### P5 — documentation EN and PL (item F) ✅

The user guide: what it does and what it does not (windows are VT's; boiler timers are not
the plugin's; heat between zones is the regulator's); VT's settings it needs;
the entities and the repairs.

- F ✅: `docs/en/user-guide/user-guide.md` and its Polish twin — what it does and
  does not, what VT needs, installation, the settings (slow valves and the opening threshold),
  the entities with a statistics card, the repairs (the boiler pick, the reset), diagnostics,
  the known limitations, removal; linked from both READMEs. No default value
  in the text: the defaults are the owner's (P3).

### P6 🔒 — tests on a test Home Assistant: the owner's separate session, from the scenarios in the pull requests' "Test impact", with VT 13.1.0, a pre-release

### P7 ✅ (2026-12-27) — the first beta, with control: without waiting for VT's full release or for the end of P6 (the owner, 2026-12-26), whose findings go into the next beta; the owner tags and publishes

### P8 — control, the tiles and the switch (items G, H, I; released versions only)

Built 2026-12-25 on a branch of its own; merged into `qas` on the owner's word of 2026-12-26, before a
VT release held the extension point; VT 13.1.0 holds it (D-8).

- G ✅ built: the plugin registers as the central boiler's decider, answers from memory, asks VT to
  decide again at its own changes, checks what VT did; the repairs above; the entity for VT's
  boiler and the start-up gate gone; a zone heating in VT's "auto" and "heat_cool" counts; a short
  gap in a valve's reading does not start its delay anew.
- H ✅ built: the two tiles (`frontend/`), their tests, the browser tests in the real dashboard,
  the module beside the plugin; the checks on GitHub.
- I ✅ built: the very cold zone; the switch per zone.
- J ✅ built 2026-12-26: the corrections of the settings and their texts, one common end of a zone's
  request (the setpoint, with a tolerance), Home Assistant's temperature unit, the dashboard tab with
  its chart and settings page, the zones tile, two more repairs.
- K ✅ built 2026-12-26: the "Heat unavailable" sensor, on while the radiators get no heat from the
  boiler, for a regulator that takes such an entity.
- L ✅ built 2026-12-26: a zone on a relay stays counted through a short OFF phase (the decision
  above). In the simulator, four radiator zones on relays at VT's default 5-minute cycle: the
  burner starts 29 times on a cold day and 32 on a mild one, before 281 and 161; the coldest room
  0.42 and 0.44 °C short on average, before 0.74 and 0.89; the burner on with every valve shut for
  under 2 minutes a day. A 10-minute cycle hardly changes and a 30-minute one not at all: a longer
  cycle is still the advice. A cycle under 5 minutes is judged as 5: the zone is held only above a
  demand of 0.4. Known and accepted: a zone at a demand of 0.4 to 0.6 on such a cycle starts to
  count only after a phase of higher demand, or when its relay is on at the first reading after a
  restart, and then goes on counting; a relay VT cannot reach reads as off, so it is held for under
  3 minutes too.
- After the merge: P6, P7, then 0.1.0, which the owner releases.

Before control, from the review of item D (item G0):

- G0 ✅ (2026-12-25): a relay zone on a short VT cycle, whose "on" phases rarely pass the opening
  delay. The "asks, but is not open long enough" repair is no longer reset by a brief opening: only
  by one that lasts, or by the zone being warm again. The call rule stays: the repair and the guide
  name the cure, a longer VT cycle. (The rule changed on 2026-12-26: item L.)
- The start-up gate and the resume after a spell VT decides against the opening delay: not changed
  here. The owner's decisions on control (2026-12-25) replace both; they belong to item G.

### Later

The automatic limits (off by default; after the manual version); the flicker diagnostic. Measured
2026-12-25 and left as they are (the owner; the last again after his tests): a warm zone that keeps the
call, the gap between two zones' requests, the "off" phase of a floor loop on a relay (since then item L, for the short ones).
