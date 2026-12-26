[Polska wersja](../../pl/development/plan.md)

# Development plan

This file is the project's one board of work: what is done, what is being built and what is left
to do, each row with its plan. The plans are in English. A plan's own ✅ marks are the fine print of one row.

Status: current.

## In work

| Code | What | State | Waits for | Plan |
|---|---|---|---|---|
| G, H, I | Control: the plugin's answer decides through Versatile Thermostat; the tiles in the VTherm Dashboard; a switch for each zone; a very cold zone asks almost at once | Built on a branch of its own | a Versatile Thermostat release that can ask a plugin about the boiler (none up to 13.0.2), then the owner's word | [`plan-0.1.md`](plans/plan-0.1.md), P8 |
| J | The owner's corrections before the first beta: simpler settings, clearer texts, votes, every zone heated to its setpoint, a tab in the dashboard with the last 24 hours | Being built on the same branch | as above | published once built |
| DOC | The documentation of version 0.1: the README, the user guide, the technical documentation, the documentation map, this board | All of them describe version 0.1 as it will be released, with the default values the simulation confirmed | J | — |

## To do

| Aimed at | Code | What | Plan |
|---|---|---|---|
| 0.1 | — | A sensor "heat not available": it shows that heat does not reach the radiators, and can be picked where a regulator asks for such an entity (SmartPI's "Heating unavailable entity") | published once built |
| 0.1 | P6 | Tests on a test Home Assistant, from the scenarios in the pull requests | [`plan-0.1.md`](plans/plan-0.1.md), P6 |
| 0.1 | P7 | The first beta | [`plan-0.1.md`](plans/plan-0.1.md), P7 |
| 0.1 | DOC-2 | The specification: the scope, the literature, the reference codes used in the code | — |
| Later | — | Limits that adjust themselves, off by default; a notice when the boiler call changes too often | [`plan-0.1.md`](plans/plan-0.1.md), Later |

## Done

Newest first. All of it goes out with the first release.

| Release | Code | What | Plan |
|---|---|---|---|
| 0.1 | — | The new mark: icons, logos and the pictures of the README | — |
| 0.1 | P1.10 | The set-up on GitHub: branches, checks, the release | [`plan-0.1.md`](plans/plan-0.1.md), P1 |
| 0.1 | G0 | The repair for a zone that is not open long enough holds through short openings | [`plan-0.1.md`](plans/plan-0.1.md), P8 |
| 0.1 | F | The first user guide, in English and Polish | [`plan-0.1.md`](plans/plan-0.1.md), P5 |
| 0.1 | E1–E3 | The base in Home Assistant: reading the zones, the settings, the entities, the repairs, diagnostics | [`plan-0.1.md`](plans/plan-0.1.md), P4 |
| 0.1 | D | The simulator, and the first default values judged on it | [`plan-0.1.md`](plans/plan-0.1.md), P3 |
| 0.1 | A–C | The decision logic by zone: requests, open valves, the boiler call, the start-up | [`plan-0.1.md`](plans/plan-0.1.md), P2b |
| 0.1 | P1 | The skeleton: the integration, the tests, the checks on GitHub | [`plan-0.1.md`](plans/plan-0.1.md), P1 |
