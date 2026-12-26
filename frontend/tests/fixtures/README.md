# Shared answers of `vtherm_fine_grained_demand/dashboard`

Each file is one whole answer (plan H §6.1 and §15.2; every key present), made of invented names. The
TypeScript tests read them; the Python tests (`tests/test_websocket_api.py`) build the house described
here and compare the command's answer with the file exactly. A zone's id is `entry-<name>`; its title
is the name. Where the line says nothing, the unit is °C, `control` is `active`, every zone has VT's
default weight 1, and the limits are the ones every house sets for itself in the Python test (so that
no file moves when a default does): call on 1.0 and off 0.0, the demand rule on (request from 95 %,
off under 10 %), a wait of 0.3 K for 5 minutes, a partial request from 0.25 K, the setpoint taken as
reached within 0.05 K.

Figures: `demand` whole %, `temperature` and `setpoint` in the user's unit, up to two decimals (null where
the value is no temperature or is not recent), `shortfall` in the user's unit (the zone sensor's attribute of the same name
is the same figure to one decimal, and its `temperature_unit` is this file's `unit`) up to two decimals
here (converted from the unrounded kelvin, then rounded; plan H §15.8 item 6), `waiting_min` whole
minutes, `requests` two decimals, `power_w` whole W. `limits.demand_rule` is a boolean: with it false
the widgets say the plugin does not react to the demand (`demand_on` and `demand_off` keep their
values). `zones` are sorted as §6.1 says (largest shortfall first, unknown last, then by title).

`limits.very_cold_on` (after `wait_min`) is the shortfall from which a zone asks without waiting
(plan I §3), a temperature difference like `wait_on` and `partial_on`: 2.0 in °C, 3.6 in °F (the
fixed 2.0 K), in every file. A zone held back by its switch has the role `joins`; it is listed in the
heat call's `zones_joining` and, with only such zones asking, the reason is `only_joining`.

| File | House (zones, settings, unit, answer) |
|---|---|
| `heat-requests.json` | Living room full by demand, Bedroom full after the wait, Hallway partial by shortfall, Kitchen asks but is closed, Study unreadable (stale); `entry-garage` not counted by VT; repairs `thresholds_zero` and Study's `zone_stale`; heat `requests`, 2.5 |
| `heat-held.json` | the house was calling; only Hallway asks partly (0.5), Living room is quiet; heat `held` |
| `heat-power.json` | power criterion 1500 / 1000 W; Floor open with 3000 W at 60 % demand (power only, 1800 W), Annex closed, Guest room window open (skipped); heat `power`, no request |
| `heat-alone.json` | Attic may start the boiler alone (weight 2) and asks full after the wait; Living room quiet; heat `requests`, 2.0 |
| `heat-empty-title.json` | one zone whose VT title is empty (the title is its id `entry-loft`), asking full; heat `requests`, 1.0 |
| `heat-control-taken.json` | Living room asks full, but another decider is registered (`control` `taken`; repair `control_taken`); heat `requests` |
| `heat-fahrenheit.json` | unit °F: Living room full (1.0 K below its setpoint, 1.8 °F), Bedroom partial (0.5 K, 0.9 °F); limits `wait_on` 0.3 K = 0.54 °F, `partial_on` 0.25 K = 0.45 °F; heat `requests`, 1.5 |
| `heat-failed.json` | the last evaluation failed while the answer is still heat: reason `evaluation_failed`, no zones, `house` null; `entry-garage` and the repair `thresholds_zero` as known |
| `defer-failed.json` | the same with the answer `defer` |
| `defer-active-full-zone.json` | the answer is `defer` while the zones can be read (the plugin is judging again after a gap, not yet trusted); `control` `active`; Living room asks full by demand, open and counted (requests 1); reason `requests` |
| `defer-not-readable.json` | blind: Bedroom and Living room both unlinked from VT (unreadable); defer `vt_not_readable`; repairs `zone_unlinked` for both |
| `idle-no-requests.json` | nothing listed: Bedroom 0.3 °C below for 1 min, Living room at its setpoint, Pantry above it, Cellar off, Guest room window open; `control` `waiting`; idle `no_requests` |
| `idle-too-little.json` | only Hallway asks partly (0.5, below `call_on` 1); two quiet zones; idle `too_weak` (a request above 0, not enough) |
| `idle-too-weak.json` | `call_on` 3, `call_off` 1: Living room full by demand, Bedroom full after the wait, Hallway partial, all open and counted (requests 2.5 < 3); idle `too_weak` |
| `idle-opening.json` | Living room asks full, its emitter active but not yet for the opening delay (role `opening`), Bedroom asks full and is known closed, Hallway quiet (requests 0); idle `no_opening` |
| `idle-no-opening.json` | Living room and Bedroom ask full, both known closed (requests 0); idle `no_opening` |
| `idle-opening-unknown.json` | Living room asks full, its opening not known; Kitchen quiet; idle `opening_unknown` |
| `idle-no-zone-data.json` | Loft (VT not ready) and Study (stale) both unreadable; repairs `zone_not_ready`, `zone_stale`; idle `no_zone_data` |
| `idle-no-zones.json` | no counted zone; `entry-cellar` and `entry-garage` not counted by VT; house repair `no_zones`; idle `no_zone_data` |
| `idle-only-joining.json` | Study (full by demand) and Attic (full after the wait) ask, but their switches are off (role `joins`); Living room quiet; requests 0; idle `only_joining` |
| `idle-custom-limits.json` | settings: `call_on` 2.5, `call_off` 1.0, power 2000 / 1500 W, request on/off 90 / 15 %, wait on 0.5 °C after 900 s, partial requests off; Living room full by demand (92 %), Bedroom full after the wait, both with emitters of 1000 W (power 920 + 400 = 1320 W); sum 2.0 < 2.5: idle `too_weak` |
