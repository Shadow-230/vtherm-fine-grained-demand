[Polska wersja](../../pl/development/plan.md)

# Development plan

This file is the project's one board of work: what is done, what is being built and what is left
to do, each row with its plan. The plans are in English. A plan's own ✅ marks are the fine print of one row.

Status: current.

**In short:** version 0.1 is out. Its checks on a test Home Assistant with Versatile Thermostat 14.0.0
passed, and a run of 24 hours with SmartPI still goes on; what it finds will be mended. No new functions are planned after it. The earlier ideas are dropped; "Dropped" says why.

## In work

| Code | What | State | Waits for | Plan |
|---|---|---|---|---|
| P6 | Tests on a test Home Assistant, from the scenarios in the pull requests | Every check that was run passed, with Versatile Thermostat 13.0.2, 13.1.0, 14.0.0-beta1 and 14.0.0. The rule of the third beta passed there on 2026-12-29: calling by power, both ways in one home, the power threshold off, out of reach and changed, the limits of the settings, the panel and the cards. On 2026-12-30 its end in watts passed too, with the hysteresis, the gauge and the chart's new line, many zones set at once in a browser, and the update from the third beta. On 2027-01-01, with Versatile Thermostat 14.0.0-beta1, these passed: a toggle helper that holds the heating off, also deleted during the hold, a hold of over an hour, a switched-off head whose valve reports open, and the house tile's line "Heating now". On 2027-01-02, with Versatile Thermostat 14.0.0, these passed too: a `binary_sensor` and a `switch` that hold the heating off, the entity that holds it off while it is unavailable, a restart of Home Assistant in a hold, a radiator head that is switched off or becomes unavailable (a state set by hand) while the boiler heats for its zone, and both tiles and the plugin's "Overview" in the VTherm Dashboard 0.6.0. An earlier form of the rule passed with zones of different power, valves that open part way, the update from the second beta and the tools for AI assistants; with SmartPI about two hours, without an error. The zone's words were wrong there when its radiator head went off or became unavailable while the boiler heated for it by temperature: mended since, and the new words were right there. Going on: a run of 24 hours by power with SmartPI and Versatile Thermostat 14.0.0, until 2027-01-03, which will also show whether a hysteresis of 50 W is enough when the zones' requests waver. Not checked yet: a long run by power with Auto TPI, zones by power without a power, a power sensor in kW, temperatures in °F, clicking through the other settings in a browser, the plugin's "Settings" page in the VTherm Dashboard 0.6.0, a thermostat that does not say how much it asks for, Versatile Thermostat refusing the plugin, the AI tools with watts, with a real language model or by voice | the end of the long run with SmartPI | [`plan-0.1.md`](plans/plan-0.1.md), P6 |
| DOC | The documentation of version 0.1: the README, the user guide, the technical documentation, the documentation map, this board | All of them describe version 0.1 as released; the result of the long run in P6 is still to be added | P6 | — |

## To do

| Aimed at | Code | What | Plan |
|---|---|---|---|
| 0.1.1 | — | Corrections, if the tests of P6 or the users' reports find something to mend | — |

## Dropped

Ideas that stood on this board and will not be built. What users report may bring one back.

| What | Why |
|---|---|
| Limits that adjust themselves | By temperature, the limit of each zone already follows from its power. By power, you set the limits yourself, in watts: the power threshold in Versatile Thermostat and, where you want it, a zone's own |
| A notice when the boiler call changes too often | The cause is mostly gone: with the default settings a call ends a little past where it starts. The chart of the last 24 hours shows every call, and the user guide says [what to change](../user-guide/user-guide.md#125-how-to-choose-a-limit) when there are too many |
| Fewer starts for a zone on a relay with a cycle of about 10 minutes | A longer cycle is the better cure: in the simulator, with the rule of an earlier beta and -8 °C outside, radiators started the boiler 69 times a day with 10 minutes and 32 times with 30, and the rooms were warmer. The user guide advises [30 minutes for every relay](../user-guide/user-guide.md#43-slow-valves-thermal-actuators-and-the-opening-threshold) |
| Versatile Thermostat leaving out its own activation delay while the plugin decides | That delay is now the time the valves get to open. Without it the plugin would have to wait for them itself, and Versatile Thermostat would have to change |
| A specification as a document of its own (DOC-2) | The README says what the plugin does and does not do, the [technical documentation](../technical/technical.md) how it is built, and the [simulator results](../technical/simulator-results.md) where the values come from |

## Done

Newest first. All of it is in version 0.1.0.

| Release | Code | What | Plan |
|---|---|---|---|
| 0.1 | — | [Version 0.1.0](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0), 2027-01-02, the full release: it needs Versatile Thermostat 14.0.0, the first regular release that can ask a plugin about the boiler | — |
| 0.1 | — | A zone with its radiator head switched off says so, instead of naming its valve; the house tile's line "Heating now" follows Versatile Thermostat's own mark | — |
| 0.1 | HOLD | An entity can hold the heating off: while it is on, the plugin does not call the boiler; the reason, two repairs and the statistics follow. Built on the owner's order | — |
| 0.1 | — | [The second release candidate](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-rc.2), 2026-12-31: by power only zones with an open valve hold a call | — |
| 0.1 | — | By power only zones with an open valve hold a call, as only they start one: a relay in its pause adds no watts | — |
| 0.1 | — | [The first release candidate](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-rc.1), 2026-12-30: the call by power that ends in watts, many zones set at once, and a zone whose radiator heads are all off or unavailable that no longer starts the boiler with the first beta of Versatile Thermostat 14 | — |
| 0.1 | — | A call by power ends in watts, under Versatile Thermostat's power threshold minus a hysteresis, a new setting (50 W); every request counts; the dashboard's gauge always shows where the boiler starts. Not simulated | — |
| 0.1 | — | Many zones set at once in the plugin's settings, group after group: tick them and choose once how they call the boiler | — |
| 0.1 | — | [The third beta](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-beta.3), 2026-12-29: the new rule of the boiler call (N) and the data for AI assistants (M) | — |
| 0.1 | M | The plugin's data for AI assistants: four tools that only read its answer, zones, history and settings, off until one of its entities is exposed | — |
| 0.1 | N | A new rule, a page for each zone: a zone calls by temperature, from what it lacks and its power, or by power, from the watts its regulator asks for against Versatile Thermostat's own power threshold. The boiler starts when the open zones of one way are enough; the two are never added. It replaces the votes, the waits and the switches of the rows below | — |
| 0.1 | NAME | [The second beta, under the new name](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-beta.2), 2026-12-27: Zone Boiler Demand for Versatile Thermostat, in the plugin, its identifiers, the documents and the repository; what the plugin decides is as in the first beta | — |
| 0.1 | P7 | [The first beta, under the name VTherm Fine-Grained Demand](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-beta.1), 2026-12-27: without waiting for the end of the tests of P6 or for the full release of Versatile Thermostat 13.1.0 | [`plan-0.1.md`](plans/plan-0.1.md), P7 |
| 0.1 | — | New default values after runs with Versatile Thermostat's own regulators: cold zones ask sooner, and the regulator's request ends sooner in warm ones | — |
| 0.1 | L | A zone on a relay stays counted through the relay's short breaks, so the boiler does not stop at each of them | [`plan-0.1.md`](plans/plan-0.1.md), P8 |
| 0.1 | K | The sensor "Heat unavailable": whether the radiators get no heat from the boiler, for a regulator such as SmartPI | [`plan-0.1.md`](plans/plan-0.1.md), P8 |
| 0.1 | J | The owner's corrections before the first beta: simpler settings, clearer texts, votes, every zone heated to its setpoint, a tab in the dashboard with the last 24 hours | [`plan-0.1.md`](plans/plan-0.1.md), P8 |
| 0.1 | G, H, I | Control: the plugin's answer decides through Versatile Thermostat; the tiles in the VTherm Dashboard; a switch for each zone; a very cold zone asks almost at once | [`plan-0.1.md`](plans/plan-0.1.md), P8 |
| 0.1 | — | The new mark: icons, logos and the pictures of the README | — |
| 0.1 | P1.10 | The set-up on GitHub: branches, checks, the release | [`plan-0.1.md`](plans/plan-0.1.md), P1 |
| 0.1 | G0 | The repair for a zone that is not open long enough holds through short openings | [`plan-0.1.md`](plans/plan-0.1.md), P8 |
| 0.1 | F | The first user guide, in English and Polish | [`plan-0.1.md`](plans/plan-0.1.md), P5 |
| 0.1 | E1–E3 | The base in Home Assistant: reading the zones, the settings, the entities, the repairs, diagnostics | [`plan-0.1.md`](plans/plan-0.1.md), P4 |
| 0.1 | D | The simulator, and the first default values judged on it | [`plan-0.1.md`](plans/plan-0.1.md), P3 |
| 0.1 | A–C | The decision logic by zone: requests, open valves, the boiler call, the start-up | [`plan-0.1.md`](plans/plan-0.1.md), P2b |
| 0.1 | P1 | The skeleton: the integration, the tests, the checks on GitHub | [`plan-0.1.md`](plans/plan-0.1.md), P1 |
