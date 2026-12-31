# Shared answers of `vtherm_zone_boiler_demand/dashboard`

Each file is one whole answer (every key present), made of invented names. The TypeScript tests read
them; the Python tests (`tests/test_websocket_api.py`) build the house described here and compare the
command's answer with the file exactly. A zone's id is `entry-<name>`; its title is the name. Where
the line says nothing, the unit is °C, `control` is `active`, every zone has 1000 W, its way is by
temperature, it may call the boiler alone, and the home's settings are the defaults: limit 0.1 K and end
0.1 K, a hysteresis of 50 W, no time a need must last. VT's own power threshold is 150 W: from there the zones by power start the
boiler together. A valve takes 600 s (VT's activation delay), so in most houses the boiler has not started yet
(`ran` false).

Figures: the house has two sums that are never added, and either one starts the boiler. `shortage_fill` is
that of the zones by temperature, a share of the start (1 starts the boiler), and each zone's part of it is its
`fill`; `asked_w` is that of the zones by power, whole watts, and each zone asks for its own `asked_w`; it
starts the boiler from `threshold_w` (VT's power threshold, null where there is none), and in a call that runs a
zone whose relay rests adds its watts too. `hysteresis_w` is the home's setting: a call by power goes on until
the zones ask for less than the threshold less it, which is the house's `end_w`, null where the sum holds no
call; a zone's `end_w` is the same for watts of its own that hold the call. A sum is null where no
zone has that way or none can be judged; a zone has only the figures of its own way, the others are null:
`fill`, `own_limit` and `to_end` by temperature, `asked_w`, `own_limit_w` and `end_w` by power (whole
watts). `demand` is VT's own figure, rounded down to one decimal; `power_w` is VT's power of the zone, null
where there is none; `temperature`, `setpoint` and `shortfall` are in the user's unit up to two decimals (null
where the value is no temperature or is not recent; `shortfall` is below 0 above the setpoint). `house` is null
while the evaluation failed. `zones` are sorted largest shortfall first, unknown last, then by title.

| File | House and answer |
|---|---|
| `heat-together.json` | Bedroom and Kitchen by power ask for 90 W each, 180 W of the 150 W together; Living room by temperature is 0.06 K short, 0.6 of its start, and adds nothing to them: heat `together`; all three joined; the boiler has not run |
| `heat-alone.json` | Attic 0.8 K short calls alone (caller); Living room warm; heat `alone` |
| `heat-lasting.json` | the boiler has run; Living room now 0.05 K above its setpoint, with its rest, and Bedroom by power at 100 W, where the sum still holds the call; both called; heat `lasting` |
| `heat-roles.json` | one zone for each role but `no_power`: Attic calls, Bedroom adds, Kitchen closed, Nursery opening unknown, Hallway held open, Pantry warm, Cellar off (quiet), Loft without a way, Garden room by power without a request, Porch unlinked, Study silent; `entry-garage` not counted; repairs `way_missing` and Study's `zone_stale`; heat `alone` |
| `heat-control-taken.json` | Living room calls, but another decider is registered (`control` `taken`, repair `control_taken`); `ran` true: what runs is not known; heat `alone` |
| `heat-empty-title.json` | one zone by power whose VT title is empty (the title is its id `entry-loft`); heat `alone` |
| `heat-fahrenheit.json` | unit °F: Living room 1.0 K short calls, Bedroom 0.06 K short joined; heat `alone` |
| `heat-failed.json` | the boiler runs and the last evaluation failed: the answer is still heat; reason `evaluation_failed`, no zones, `house` null; `entry-garage` and the repair `thresholds_zero` as known |
| `defer-failed.json` | the same with the answer `defer` |
| `defer-active-full-zone.json` | the answer is `defer` while the zones can be read (the plugin judges again after a gap, not yet trusted); `control` `active`; Living room calls; reason `alone` |
| `defer-not-readable.json` | blind: Bedroom and Living room both unlinked from VT; `defer` `vt_not_readable`; repairs `zone_unlinked` for both |
| `idle-nothing.json` | Bedroom by power at 0 W, its valve closed (quiet), Living room at its setpoint, Pantry above it; idle `nothing` |
| `idle-all-off.json` | Guest room window open, Office cooling, Cellar off: all skipped; idle `nothing` |
| `idle-below-limit.json` | only Hallway needs heat (by power, 90 W); idle `below_limit` |
| `idle-no-power.json` | VT's power threshold is off (0): Bathroom (by power, 200 W, calls alone from 300 W) and Bedroom (600 W, no watts of its own) cannot start the boiler; Hallway by temperature is 0.06 K short, 0.6 of the start; repair `power_threshold_missing` names Bedroom; idle `below_limit` |
| `idle-too-short.json` | Living room is at its limit, but the need must last 30 minutes; idle `too_short` |
| `idle-resting.json` | the boiler has run; the caller (Living room, by temperature, a relay) is in its pause and holds the call; the only open valve is Bedroom's, which may not call alone ("never"); idle `resting` |
| `idle-held-off.json` | the boiler has run; then the entity of the option `held_off`, `input_boolean.heating_off`, is `on`: Living room (by temperature, 0.8 K short) calls and holds the call, Bedroom (by power, 300 W, asks for 90 W) is joined, both valves open; idle `held_off` |
| `idle-not-open.json` | Living room (by power) and Bedroom (by temperature) need heat, both closed; idle `not_open` |
| `idle-opening-unknown.json` | Living room needs heat, its opening not known; Kitchen warm; idle `opening_unknown` |
| `idle-all-silent.json` | Loft and Study both silent; repairs `all_silent` and `zone_stale` for both; idle `all_silent` |
| `idle-not-alone.json` | only Attic needs heat and may not call alone: it only helps the others, and there is none; idle `not_alone` |
| `idle-no-zone-data.json` | Loft gives no setpoint (unreadable), Study silent; repair `zone_stale`; idle `no_zone_data`, both sums of the house null |
| `idle-no-zones.json` | no counted zone; `entry-cellar` and `entry-garage` not counted by VT; repair `no_zones`; idle `no_zone_data` |
| `idle-custom-limits.json` | a value written in for each way: Living room 0.5 K (0.2 K short, 0.4 of the start), Bedroom alone from 600 W (it asks for 300 W); VT's power threshold is 1500 W; idle `below_limit` |
