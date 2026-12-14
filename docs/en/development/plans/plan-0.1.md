# Plan 0.1 — VTherm Fine-Grained Demand

The first version: the skeleton, the pure logic, the simulator, Home Assistant, the docs, a beta
that observes only, and control once VT releases its extension point. 🔒 marks a stop for the
owner; ✅ a finished step.

Source: the owner's reference of 2026-12-14 (Smart Boiler's
`research/2026-12-14-0.3-priorities/HANDOVER-fine-grained-demand.md`) and his answers of the same
day. The decision logic and its parameters are drafted in the git-ignored
`research/logic-draft.md`: nothing of them is published before they are defined or built.

## Decisions (the owner, 2026-12-14)

| # | Question | Decision |
|---|---|---|
| — | What | a separate plugin, VTherm Fine-Grained Demand; domain `vtherm_fine_grained_demand`; "Decides when the boiler heats, room by room, for Versatile Thermostat" |
| — | How | through VT, not around it: VT's central boiler stays the base and keeps working without the plugin; the plugin decides through VT's extension point and VT still sends the commands; the plugin never writes to the boiler or VT's helper |
| — | Versions | released versions only (VT, `vtherm_api`, SmartPI) |
| O1 | Licence | AGPL-3.0-only, as Smart Boiler; Smart Boiler's own files may be copied and adapted; nothing from VT's code (`vendor/`, the `vtherm/` workspace) |
| O2 | Until VT releases the extension point | observe only. Before the release, VT's decision is read from the entity VT's central boiler switches, picked by the user in the settings; after it, observing means registering as the decider and always answering "VT decides" (`None`), VT then passing its own threshold result |
| O3 | A VT without the extension point, once control exists | observe only, and say why (a repair issue) |
| O4 | Settings per house, or per house and room | after the simulator (P3) |
| O5 | The values (minimum burn, waits, limits) | after the simulator (P3); cautious defaults until then |
| O6 | The criteria | as proposed (below) |
| O7 | Smart Boiler's local checkout | read-only, as the pattern of the skeleton |

## Goals and criteria (O6)

- Every room that needs heat gets it, without more starts than one house-wide threshold gives.
- Judged in the simulator against two baselines — VT with a device count of 1, VT with a power
  threshold — at the same weather:
  - at most 6 starts an hour, with a median burn of at least 10 min;
  - no room more than 0.5 °C below its setpoint for over an hour;
  - every room with a lasting shortfall served within its bounded wait;
  - no more gas than the baselines.
- Safety first: this switches real homes' heating — when in doubt, the more cautious option.

## Architecture

### Through VT's extension point (being built upstream, not released)

- The plugin registers as the central boiler's decider (one at a time). At every central-boiler
  decision VT asks it: on, off, or "VT decides" (`None`), passing its own threshold result; the
  answer is instant, from memory, without I/O.
- The plugin can ask VT to decide again when its own state changes (timers, minimum times).
- No plugin, an error, or no answer in time → VT's thresholds, the safety net the installer sets
  (non-zero). VT keeps the commands, the activation delay, the keep-alive, its on/off state and
  event — Auto-TPI, VT's boiler sensor, Smart Boiler and every automation work unchanged.
- The exact names come from the upstream pull requests: the plugin's VT boundary is one module
  (`vt_boundary.py`) that detects the capability (`hasattr`, the typed errors) and adapts once the
  API is released.

### The plugin's side

- The rooms are read only through `vtherm_api` (a feature manager, one module: `rooms.py`).
- Its own hard limits: VT stopped or its central mode off, a room off or its window open, data
  stale or unknown — never "on" against them.
- It checks what VT did: VT's boiler state against its own answer, after VT's activation delay
  and a margin; a difference raises a repair issue.
- Documented for the installer: VT's central boiler configured (commands set), its thresholds
  non-zero (the fall-back while the plugin is silent).

### Coexistence

- Smart Boiler keeps following VT's helper; nothing changes there.
- SmartPI reads no central boiler; with VT deciding through the plugin, VT's boiler state is the
  real commanded state, so Auto-TPI learns right.
- Other plugins (inhibition, auto-start/stop, the VTherm Dashboard) are untouched; an inhibited
  room simply asks for nothing.

## What the plugin creates (proposal)

- a binary sensor, the heat call (its decision), with the reasons and VT's own result beside it;
- per room, or as attributes: what each room asks for and why;
- while observing: "would heat" against VT's actual state, with the time each differed;
- repairs: VT without the extension point, VT's central boiler not configured, VT not doing what
  the plugin answered, a room without the data it needs;
- a diagnostics download; translations EN and PL.

## Settings (O4)

House and, after P3 perhaps, room settings; observe-only or control; the entity VT's central
boiler switches (O2). No output entity: VT sends the commands. Every option has a cautious default
and a translated description of what it does and what it risks.

## Layout

    custom_components/vtherm_fine_grained_demand/   the plugin
      core/            pure logic, no Home Assistant imports
      rooms.py         the only module reading the rooms (vtherm_api)
      vt_boundary.py   the only module talking to VT's central boiler (vtherm_api)
      __init__.py manifest.json config_flow.py const.py
      binary_sensor.py diagnostics.py repairs.py translations/{en,pl}.json brand/
    sim/               the simulator, not shipped (P3)
    tests/core/        pure tests, no Home Assistant
    tests/             Home Assistant tests, with the real VT from vendor/
    docs/en/ docs/pl/  the documentation
    scripts/           env.sh, vendor.sh, release.py
    devenv/            the test Home Assistant, later; local.env and ssh/ git-ignored

## Steps

### P0 🔒 — the owner's answers ✅

O1–O7 answered; the consents given (the git repository linked to GitHub; the tools of the
skeleton; Smart Boiler read-only); the bot's push access checked (2026-12-14).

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

The mark (`brand/`, the owner's choice of 2026-12-14): a flame of horizontal bars cut by the
decision line, drawn by `scripts/brand.py`; light and dark icons and logos, the README banner.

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

### P3 🔒 — the simulator

Its own small model (not Smart Boiler's): rooms with power, heat capacity and loss (fast
radiators, slow floors), a TPI-like duty and a SmartPI-like valve, a boiler with minimum and
maximum power and a minimum burn; cold and mild days; houses that stress the call (a small floor
room beside large radiator rooms, warm rooms held ajar with one cold room, a rogue room).
Variants: VT's device count of 1, VT's power threshold, the plugin's logic. Metrics: starts an
hour, median burn, short-burn share, each room's time short and worst shortfall, gas. The owner
picks the values, O4 and O5.

### P4 — Home Assistant

The feature manager and the rooms' reading, the config flow, the entities, observe-only (O2), the
VT boundary module (the extension point detected), the check of what VT did, diagnostics,
repairs, translations EN and PL.

### P5 — documentation EN and PL

The user guide, with Smart Boiler and without it, VT's settings it needs, the limits.

### P6 🔒 — tests on a test Home Assistant, started by the owner only

### P7 🔒 — the first beta: observe-only until VT's release; the owner tags and publishes

### P8 — control, once VT releases the extension point (released versions only)

### Later — the automatic limits (off by default; after the manual version)
