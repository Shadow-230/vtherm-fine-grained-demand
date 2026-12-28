# Shared answers of `vtherm_zone_boiler_demand/dashboard`

Each file is one whole answer (every key present), made of invented names. The TypeScript tests read
them; the Python tests (`tests/test_websocket_api.py`) build the house described here and compare the
command's answer with the file exactly. A zone's id is `entry-<name>`; its title is the name. Where
the line says nothing, the unit is °C, `control` is `active`, every zone has 1000 W (weight 1), its
way is by temperature, it may call the boiler alone, and the home's settings are the defaults: limit
0.1 K and end 0.1 K by temperature, limit 15 % and end 5 % by per cent, no time a need must last. A
valve takes 600 s (VT's activation delay), so in most houses the boiler has not started yet (`ran`
false).

Figures: `demand`, `part` and the house's `fill` in per cent, rounded down to one decimal; `own_limit`
rounded up (per cent to one decimal, degrees to two); `to_end` in the zone's own way; `temperature`,
`setpoint` and `shortfall` in the user's unit up to two decimals (null where the value is no
temperature or is not recent; `shortfall` is below 0 above the setpoint). `part` is what the zone
fills of the measure, so the parts add up to `fill`; 100 % starts the boiler. `house` is null while the
evaluation failed, `fill` null while nothing can be judged. `zones` are sorted largest shortfall
first, unknown last, then by title.

| File | House and answer |
|---|---|
| `heat-together.json` | Living room by temperature 0.06 K short and Bedroom by per cent at 9 %, 60 % each: heat `together`; both joined; the boiler has not run |
| `heat-alone.json` | Attic 0.8 K short calls alone (caller); Living room warm; heat `alone` |
| `heat-lasting.json` | the boiler has run; Living room (caller) now 0.05 K above its setpoint, Bedroom (by per cent, 10 %) joined; each with its rest; heat `lasting` |
| `heat-roles.json` | one zone for each role: Attic calls, Bedroom adds, Kitchen closed, Nursery opening unknown, Hallway held open, Pantry warm, Cellar off (quiet), Loft without a way, Garden room by per cent without a percentage, Porch unlinked, Study silent; `entry-garage` not counted; repairs `way_missing` and Study's `zone_stale`; heat `alone` |
| `heat-control-taken.json` | Living room calls, but another decider is registered (`control` `taken`, repair `control_taken`); `ran` true: what runs is not known; heat `alone` |
| `heat-empty-title.json` | one zone by per cent whose VT title is empty (the title is its id `entry-loft`); heat `alone` |
| `heat-fahrenheit.json` | unit °F: Living room 1.0 K short calls, Bedroom 0.06 K short joined; heat `alone` |
| `heat-failed.json` | the boiler runs and the last evaluation failed: the answer is still heat; reason `evaluation_failed`, no zones, `house` null; `entry-garage` and the repair `thresholds_zero` as known |
| `defer-failed.json` | the same with the answer `defer` |
| `defer-active-full-zone.json` | the answer is `defer` while the zones can be read (the plugin judges again after a gap, not yet trusted); `control` `active`; Living room calls; reason `alone` |
| `defer-not-readable.json` | blind: Bedroom and Living room both unlinked from VT; `defer` `vt_not_readable`; repairs `zone_unlinked` for both |
| `idle-nothing.json` | Bedroom by per cent at 5 % (quiet), Living room at its setpoint, Pantry above it; idle `nothing` |
| `idle-all-off.json` | Guest room window open, Office cooling, Cellar off: all skipped; idle `nothing` |
| `idle-below-limit.json` | only Hallway needs heat (by per cent 9 %, 60 %); idle `below_limit` |
| `idle-too-short.json` | Living room is at its limit, but the need must last 30 minutes; idle `too_short` |
| `idle-resting.json` | the boiler has run; the caller's (Living room, a relay) valve is in its pause; the only open valve is Bedroom's, which may not call alone ("never"): it does not hold the call; idle `resting` |
| `idle-not-open.json` | Living room (per cent) and Bedroom (temperature) need heat, both closed; idle `not_open` |
| `idle-opening-unknown.json` | Living room needs heat, its opening not known; Kitchen warm; idle `opening_unknown` |
| `idle-all-silent.json` | Loft and Study both silent; repairs `all_silent` and `zone_stale` for both; idle `all_silent` |
| `idle-not-alone.json` | only Attic needs heat and may not call alone: its part is cut to 0; idle `below_limit` |
| `idle-no-zone-data.json` | Loft gives no setpoint (unreadable), Study silent; repair `zone_stale`; idle `no_zone_data`, `fill` null |
| `idle-no-zones.json` | no counted zone; `entry-cellar` and `entry-garage` not counted by VT; repair `no_zones`; idle `no_zone_data` |
| `idle-custom-limits.json` | a written limit in each way: Living room 0.5 K (40 %), Bedroom 60 % (50 %); idle `below_limit` |
