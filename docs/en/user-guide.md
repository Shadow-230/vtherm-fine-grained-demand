# VTherm Fine-Grained Demand: user guide

[Polski](../pl/user-guide.md) · [Back to the README](../../README.md)

This guide describes what the plugin does, how to set it up, what it shows, and what to do when it
raises a repair. Names in quotes are exactly what Home Assistant shows on screen.

## What it does, and what it does not

The plugin watches your house zone by zone. A zone is one [Versatile Thermostat][vt] (VT)
thermostat that VT's central boiler counts. For each zone the plugin works out whether the zone
really needs the boiler. From that it decides whether the boiler should heat now, and it tells VT.

**Once it is set up, the plugin decides about the boiler.** There is no observing mode and no
setting to switch it on. VT still sends the commands to the boiler; the plugin never does. Its
answer is "heat" or "no heat". To stop it, disable it or remove it (see "Control: who decides
when").

**It needs a VT release that can ask a plugin about the boiler.** No VT release up to 13.0.2 has
this. With an older VT the plugin works out its answer and shows it, but it cannot reach the
boiler. It says so in Repairs ("Versatile Thermostat does not follow the plugin"), and VT's own
thresholds go on deciding exactly as without the plugin. Which VT release will have it is VT's
author's to say.

What stays with others:

- **Windows** are VT's. VT's window detection turns a zone off; the plugin reads that and counts
  the zone as skipped.
- **Boiler timers** (minimum burn time, rest time, delay before stopping) are Smart Boiler's or
  the boiler's own. The plugin has none.
- **Heat between zones** is the zones' own regulators' work (VT's TPI, SmartPI, and so on). The
  plugin does not change how a zone regulates; it only reads how much a zone asks.
- **Pumps, heating circuits and valves** are not touched. Two thermostats in one room are two
  zones and two requests. One thermostat with two radiators is one zone and one request.

## When the plugin calls the boiler

Each zone makes a request: none, partial (counts one half) or full (counts one). The plugin adds
up the requests of the zones that are really open. These are the standard values; the settings can
change them.

- **A full request.** A zone asks in full when its regulator's demand reaches 95 %, until it falls
  below 10 %. It also asks in full when it stays 0.3 K or more below its setpoint for 10 minutes,
  whatever its demand, until it is back under 0.15 K short.
- **A very cold zone.** A zone 2 K or more below its setpoint for 2 minutes asks in full at once,
  without the 10-minute wait. It stops asking the way the wait does, once it is under 0.15 K short.
- **A partial request.** A zone 0.25 K or more below its setpoint for 2 minutes asks for half,
  until it is under 0.2 K short. A lasting demand can do the same, but that rule is off.
- **A zone that may start the boiler alone** (ticked in "Zones") counts double.
- **The call.** The boiler is called once the requests add up to one, and stays called while they
  are above zero. So one full request calls the boiler. Two partial requests do too. One partial
  request alone does not, unless its zone is ticked.
- **Only open zones count.** A zone counts only after VT has reported its valve or relay open for
  3 minutes. This keeps the boiler from being called into a house where every valve is shut. VT's
  own boiler activation delay (in VT's central configuration) comes on top of these 3 minutes. A
  short gap in a valve's reading, under 2 minutes, does not restart the 3 minutes.
- **The call ends** when no open zone asks any more.
- **Power.** VT's power criterion is kept, off unless you set a start value. It counts only open
  zones that are short of their setpoint.
- **Modes.** A zone in "heat", "auto" or "heat_cool" can ask. A zone that is off, or has its
  window open, asks nothing.
- **A zone nothing is known about does not ask.** With no zone readable there is no heat.

Minimum burn, rest and delay before stopping stay with Smart Boiler or the boiler.

## Control: who decides when

**The plugin decides** while it works: it has judged the house within the last 2 minutes. Its
answer, heat or no heat, is what VT gets whenever it asks. VT sends the commands.

**VT's own thresholds decide** (the number of active devices and the power) when the plugin does
not work:

- it is disabled, removed or being reloaded, or Home Assistant is stopping;
- VT cannot ask it (an older VT), or another plugin holds VT's one place for a decider;
- it cannot read VT's zones, or its last check failed, and its last answer is older than
  2 minutes. After such a break it answers again once its checks have worked for 3 minutes in a
  row.

Silent sensors are not a failure: a zone with no fresh data does not ask, and with no readable
zone the answer is "no heat". If every sensor stays silent past its limit (see "Stale data"), the
boiler is not called for as long as that lasts. VT opens the valves a little then, but with the
boiler off that warms nothing. Mind this where frost can reach the house.

**Why VT's thresholds should not both be off.** They are the only heating there is while the
plugin does not work, also after you disable or remove it. Both off means no heat at all. The
repair "Versatile Thermostat's thresholds are both off" has a button: after you confirm, the
plugin sets the number of active devices to one and checks that VT took it. It never touches a
threshold that is already on, and when it cannot read the thresholds it changes nothing and
says so. It is the plugin's only write to VT. You can also set a threshold in VT yourself.

**Automations that change VT's threshold** no longer steer the boiler while the plugin works. They
steer it again when VT's thresholds decide.

**VT's keep-alive** (a delay in VT's central boiler configuration that makes VT repeat the
boiler's command) stays VT's and goes on working. If the heat call says "Heat" and the boiler
stays off, look in VT's log, at the command and at the keep-alive.

**After a restart.** Nothing is remembered: only fresh readings count. At the start nobody asks.
Each zone counts as soon as it reports fresh data, without waiting for the others. At a zone's
first reading, a valve that is already open counts as open at once. A valve that opens only after
that, as at any other time, counts after its 3 minutes.
The price is one extra start of the boiler now and then, with up to about 3 minutes of burning
before the water can flow. After a reload of VT the boiler stops for about 3 minutes, until the
valves count as open again. After a restart a zone that is only a little cool may wait longer
than usual before it asks.

**What the plugin does not see.** A switch that fails while it runs, a boiler that does not
react, a boiler switched by hand, a start held back elsewhere (by Smart Boiler, for example).
There is no repair for a boiler that did not follow: VT logs what it does with its commands. The
one case the plugin reports is VT's central boiler being turned off while the boiler was on ("The
boiler may be left on").

**Heat pumps.** In "cool only", the plugin says no heat, so a heat pump switched as VT's
central boiler gets no call to cool.

## What Versatile Thermostat needs

The plugin works through VT, so VT must be set up first:

- **The central boiler** is configured in VT's central configuration, with its commands (the
  commands that switch the boiler on and off). Without commands VT cannot switch the boiler.
- **The thresholds** of the central boiler (the number of active devices, and the power) are
  set to one or more. They are VT's fall-back: VT uses them whenever the plugin does not work.
  VT reads fewer than one active device, or a power of zero, as off. Keep at least one on; see
  "Control: who decides when".
- **The zones** are the thermostats that heat from the boiler. Tick the central boiler in each of
  them, in VT. Those thermostats are the plugin's zones.
- **A zone that should never start the boiler**, also when the plugin does not work, is unticked
  from the central boiler in VT. The switch "… may call the boiler" (see below) is a different
  thing: it can be turned back on at any time.
- **A temperature sensor that repeats the same value** looks old after VT's safety delay, and its
  zone stops asking. Give the thermostat its sensor's "last seen" entity in VT.

If something is missing, the plugin tells you in the settings menu and in Home Assistant's
Repairs (see below).

## Installation

The plugin is installed from its releases, listed on the
[releases page](https://github.com/Shadow-230/vtherm-fine-grained-demand/releases). While that
page is empty, there is nothing to install. It needs Home Assistant 2026.11.0 or newer and
Versatile Thermostat with its central boiler configured.

Pick a release, not the branch `main`. The branch has no zip file, and the download stops with an
error.

- **Through HACS:** add this repository as a custom repository, of the type "Integration", then
  download a release. Betas and release candidates are listed only when HACS's switch for
  pre-releases is on for this repository. Restart Home Assistant afterwards.
- **By hand:** download `vtherm_fine_grained_demand.zip` from a release. Unpack it into
  `custom_components/vtherm_fine_grained_demand/` in your Home Assistant configuration folder, then
  restart Home Assistant.

After the restart, go to the integrations page and choose "Add integration". **When you choose
"Create", the plugin decides about the boiler at once**, wherever VT can ask it. Check VT's
thresholds first.

## Settings

The plugin has one entry for the whole house. Adding it, and later its options, show the same
menu. At the top the menu lists what the plugin finds in VT: that VT is found, its central boiler,
whether VT asks the plugin, its thresholds and the zones counted. Go through each part. Each part
returns to the menu once you confirm it.

- Nothing is saved before you choose "Create" (when adding) or "Save and finish" (in the
  options). Closing the window discards the changes.
- Saved settings apply at once. Nothing restarts, and a save does not switch the boiler off.
- Only the values you change are stored. The others follow the plugin's defaults. Every form
  shows its current value, and each field says what it does and what it risks.
- Temperature differences are in kelvin. 1 K = 1 °C of difference. Fahrenheit is not converted.

**General.** The level of detail: "Simple" or "Advanced". It changes only what you see in the
menu, never how the plugin decides. At the advanced level the menu adds the "Advanced" part. If
you have changed advanced settings and then go back to "Simple", they stay active although hidden;
the menu then shows "General (some hidden advanced settings are active)". Tick "Restore advanced
settings to their defaults" to put them all back. Risk: the tuning you made is lost.

**Zones.** "Zones that may start the boiler alone". A ticked zone counts double: its partial
request counts as one full request, which is enough to call the boiler by itself at the standard
call level (one full request). Tick only a zone that would not get warm otherwise, for example a
small zone that VT's single threshold never serves. Risk: short boiler burns for a small load.
Every other zone counts once, and can still start the boiler alone with a valve almost fully open,
after 10 minutes 0.3 K short of its setpoint, or after 2 minutes when 2 K short. The list shows only the
zones VT's central boiler counts. Each of these zones also has a switch (see "The switch for each
zone").

**When to heat.** When a zone that stays cold asks for heat whatever its own regulator says:

- "Cold zone: shortfall (K)" is how far below its setpoint a zone must be to start a bounded
  wait. "Cold zone: wait (min)" is how long it waits for its own regulator. When the wait ends, the
  zone asks in full, whatever its valve says; the boiler is still called only while some zone is
  really open (see [Slow valves (thermal actuators) and the opening
  threshold](#slow-valves-thermal-actuators-and-the-opening-threshold)). A zone 2 K or more below
  its setpoint does not wait: it asks in full after 2 minutes. Lower and shorter: cold zones are
  served sooner, with more boiler starts. Higher and longer: a zone may stay cool longer. If VT's
  window detection misses an open window, a falling sensor can make a zone ask after about
  3 minutes; keep VT's window detection on.
- "Power criterion: start at (W)" and "Power criterion: stop below (W)" switch on VT's power
  criterion: the boiler is also called once the open zones that are short of their setpoint reach
  that power together. The stop value must be below the start; left empty, it is 70 % of the
  start. Leave the start empty and the criterion is off. Too low a start calls the boiler for small loads.

**Advanced.** It has three parts.

- *Requests and hysteresis.* When a zone asks in full or in part, and when it stops. Every limit is
  a pair: it starts at its value and ends below a lower one, so a request does not flicker. Close
  values make it flicker; a very low end value holds a request after the need has gone. The part
  also holds the "Zone hold (s)" (how long a change must last before a rule follows it) and the
  "Opening delay (s)" (see the next sub-section).
- *The boiler call.* When the zones' requests together call the boiler: a full request counts as
  one, a partial request as half, and double for a zone that may start the boiler alone. "Call the
  boiler at (requests)" is the level that starts the call, "Keep calling while above (requests)"
  the level under which it ends. Above one, a single cold zone alone may never get heat; above two,
  not even one that may start alone. "House hold (s)" only smooths the power criterion.
- *Stale data.* When a zone's temperature is too old to trust. The plugin leaves a stale zone out
  of the boiler call: it asks for nothing. Too short: zones whose sensors report rarely are left
  out. Too long: decisions on old data.

"Back" returns from the advanced part to the main menu. The menu lines the plugin generates (such
as the check list and what is left to confirm) follow Home Assistant's system language.

### The switch for each zone

Each zone VT's central boiler counts gets a switch, "… may call the boiler" (for a zone called
"Zone A": "Zone A may call the boiler"). It is for your automations: a spare room nobody uses, a
guest room, an office used at set hours.

- **On** (the default): the zone is judged as the settings say.
- **Off:** the zone may not start the boiler alone. Its request counts only while an open zone
  that may call asks too, and its power only while such a zone adds power. By itself, or beside
  other zones that are off, it neither starts nor keeps the boiler. A zone that is off still
  heats along when the boiler runs for others.
- **However cold the zone gets, it does not start the boiler alone.** Nothing makes an exception.
  A switch left off by mistake can leave the room cold, and the switch gives no frost protection
  of its own. Turn it on again when the room is needed.
- **Off wins over the "alone" tick** in the settings. The "Keeps asking" check is not judged
  while the switch is off.
- **Several switches turned within one second of the first** are judged together, one second
  after the first. Handing over from one zone to another inside that second does not stop the
  boiler in between.
- **Nothing is reloaded.** The switch keeps its setting through restarts, and through a zone being
  unticked and ticked again in VT. The setting is stored in the plugin's options.
- **It does nothing while VT's thresholds decide** (an older VT, a disabled plugin). VT's
  thresholds know nothing of it and count the zone as VT's tick says. The minutes "VT's rule said
  heat, the plugin did not" then grow.
- **It is a configuration entity.** "Turn off everything in this area", aimed at an area, a floor
  or a device, leaves it alone, so a room's heating is not stopped by accident. A service that
  names the entity reaches it, and so does `entity_id: all`, so mind that last one.

An example: Zone A is a guest room that should call the boiler only while guests are in. A
helper "guests" (an input boolean) tells the plugin. Replace the ids with those in your Home
Assistant.

```yaml
automation:
  - alias: Zone A may call the boiler while guests are in
    triggers:
      - trigger: state
        entity_id: input_boolean.guests
        to: "on"
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.vtherm_fine_grained_demand_zone_a_may_call_the_boiler
  - alias: Zone A may not call the boiler when guests are away
    triggers:
      - trigger: state
        entity_id: input_boolean.guests
        to: "off"
    actions:
      - action: switch.turn_off
        target:
          entity_id: switch.vtherm_fine_grained_demand_zone_a_may_call_the_boiler
```

To hand over from Zone A to Zone B, call both services one right after the other in one script
(Zone A off, Zone B on): the plugin judges the two changes together, one second after the first.

**Groups of rooms.** The plugin has no groups of its own. To switch several rooms together, for
example two guest rooms, make a "Group" helper of type "Switch" in Home Assistant (Settings,
Devices and services, Helpers) and add the zones' switches to it. One switch then turns them all.
The group is Home Assistant's own; the plugin sees only the single switches.

### Slow valves (thermal actuators) and the opening threshold

A zone counts for the boiler only while its valve or relay is really open. This keeps the boiler
from being called into a house where every valve is shut.

Thermal actuators (the small heads on a manifold) take minutes to open. For such zones, the
"Opening delay (s)" in Advanced, "Requests and hysteresis", may need to be longer than its
standard 3 minutes. If it is too short, the boiler may be called before the valve is open. If it
is too long, a zone with short relay "on" phases never counts. With thermal actuators, a longer
cycle for the zone in VT helps, because each "on" phase then lasts well beyond the opening delay.
For a fast motorised zone valve, a shorter delay suits. The field's own text says the same: at
zero the plugin follows the relay's on phase.

A relay zone on a short VT cycle needs care. VT's default cycle is short. At the default opening
delay such a zone counts as open only once its relay has stayed on for the whole delay, so in each
cycle it is open only briefly, or not at all. VT's boiler activation delay adds to it: an "on"
phase must outlast both delays together. So the boiler is called seldom, and the zone may stay
cool. This is the rule working as intended: a zone short of heat with its valve closed is
reported, not served by the boiler. The cure is in VT: for gas or oil central heating, VT's own
guide advises a cycle of 30 to 60 minutes and a minimum activation delay of 300 seconds. Each "on"
phase then outlasts the opening delay. For the repair to clear, one "on" phase must last about
twice the delay, so a zone with a low demand may need the longer of these cycles.

If a zone asks for heat but is not counted as open for long enough, check VT's opening threshold
for its valve as well. The repair "Zone ... asks, but is not open long enough" points to both.

Some other things to know: a device that is not loaded yet when Home Assistant starts reads as
closed, so its zone waits its 3 minutes. One thermostat with two heads, one of them switched off by
hand with its valve left open, may count as open.

## Entities

The plugin makes one device, with the plugin's name. Its sensors are written after each check, so
they are unavailable until the first check and after the plugin stops. The heat call and the
sensors only show; none of them is a command. The switches are the only entities you can change.
When the plugin's last check failed, its answer stands for 2 minutes at most. The heat call's
"Why" shows "The plugin's last check failed", the agreement shows "Not compared", and the zone
request sensors are unknown with every attribute empty. The switches stay available.

The ids below are what Home Assistant would generate from the English names for a plugin entry
and a zone called "Zone A". Check the ids in your own Home Assistant.

**Heat call** (`binary_sensor.vtherm_fine_grained_demand_heat_call`). The plugin's answer to VT:
"Heat" or "No heat". It shows unknown when the plugin has no answer it can trust, and VT's
thresholds decide then. With a VT that cannot ask the plugin it still shows the plugin's answer,
but VT does not follow it. It is what VT gets when it asks, not a control signal to act on. The attributes say why:

- "Answer": "Heat", "No heat" or "Versatile Thermostat's thresholds decide".
- "Why": the reason, in words. For example "Zones ask for heat", "Zones ask, but too weakly to
  call the boiler", "Zones ask, but none that may call the boiler is open, or not long enough
  yet", "Only zones that may not call the boiler alone now ask", "No zone asks".
- "Control": whether VT follows the plugin: "Versatile Thermostat asks the plugin", "Waiting for
  Versatile Thermostat to ask the plugin", "This Versatile Thermostat cannot ask the plugin",
  "Another plugin decides in Versatile Thermostat" or "Versatile Thermostat's central boiler is
  not set up for the plugin".
- "What Versatile Thermostat's thresholds say" ("Heat" or "No heat") and "Boiler command before
  Versatile Thermostat's last question" ("On" or "Off"), both as they were at VT's last question.
- "Requests (sum)" and "Power criterion" ("On", "Off", "Not used").
- The zones: "Zones asking (open)" with the rule and the request for each, "Zones asking but not
  open", "Zones asking that may not call alone now", "Zones not readable" and "Zones counted".

**Agreement with Versatile Thermostat's rule**
(`sensor.vtherm_fine_grained_demand_agreement_with_versatile_thermostat_s_rule`). The plugin's
answer beside what VT's thresholds say, compared only where VT asks: "Agree", "VT's rule says
heat, the plugin does not", "The plugin says heat, VT's rule does not" or "Not compared". The
attribute "Since" says since when.

**The two minute counters.**

- "VT's rule said heat, the plugin did not": the minutes VT's thresholds said heat while the
  plugin did not. This is the saving the plugin brings.
- "The plugin said heat, VT's rule did not": the minutes the plugin said heat while VT's
  thresholds did not. This is the heat a zone would otherwise have waited for.

Both keep their total across restarts. Each has the attributes "Number of times" and "Counted
since". How to read them:

- VT acts at its zones' cycle ends and after its activation delay. A few minutes at each change
  are therefore timing, not a wrong decision. Read the minutes together with the number of times:
  many short spells with few minutes each are timing; few long spells are real differences.
- A zone switched off with its switch makes the first counter grow where VT's thresholds still
  count it.
- A restart of Home Assistant or of the plugin keeps the totals.

**One request sensor per zone** (`sensor.vtherm_fine_grained_demand_zone_a_request`), named "Zone A
request". Its state is "None", "Partial", "Full" or "Skipped (off or window open)". It is
unknown while the zone cannot be read. A zone gets its request sensor when VT's central boiler
starts counting it. When VT stops counting the zone, its sensor goes away, and it returns, with
the same id, if the zone is counted again. The attributes say why: "Rule" (which rule made it ask,
including "Very cold: asks until it has warmed up"), "In the boiler call" (for example "Counted",
"Asks, its valve has just opened: counts after a short delay", "Asks, but is closed" or "Asks, but
may not call the boiler alone now…"), "Held back by", "Problem", "May start the boiler alone",
"May call the boiler (its switch)", "Really open", "Demand (%)", "Below its setpoint (K)",
"Waiting since", "Share of time at full demand (%)", "Keeps asking" and "Can never call". The
zone sensors are diagnostic entities. A zone renamed in VT keeps its sensor's name until the
plugin reloads; the entity can also be renamed by hand.

**One switch per zone** (`switch.vtherm_fine_grained_demand_zone_a_may_call_the_boiler`), named
"Zone A may call the boiler". It is described in "The switch for each zone". It is a
configuration entity, on by default.

**A statistics card.** The minute counters feed Home Assistant's long-term statistics. This card
shows the change per day. Replace the ids with those in your Home Assistant.

```yaml
type: statistics-graph
title: What the plugin changed
chart_type: bar
period: day
days_to_show: 14
stat_types:
  - change
entities:
  - sensor.vtherm_fine_grained_demand_vt_s_rule_said_heat_the_plugin_did_not
  - sensor.vtherm_fine_grained_demand_the_plugin_said_heat_vt_s_rule_did_not
```

## In the VTherm Dashboard

If you use the VTherm Dashboard (version 0.5.2 or newer, below 1.0; the plugin was tested with 0.5.2), the
plugin adds two tiles to it. The dashboard is optional: without it nothing is lost, and the
heating never depends on it.

- **On the Overview**, one tile for the house. It shows whether heat is needed, and why in words;
  whether the boiler is on, off or not ready, and how long its start may take; the plugin's own
  thresholds (the requests, where the boiler starts and stops, the power criterion when it is
  on); and the zones: which count, which ask but do not count yet (valve just opened, closed,
  opening unknown, may not call alone now), and which cannot be read.
- **On each thermostat**, one tile that says whether this zone asks for heat, and why: its
  demand, how far it is below its setpoint, and from where it asks.
- **While VT's thresholds decide** (the plugin does not work), the house tile says so, names VT's
  thresholds and the thermostats that are heating now.

These tiles **replace** VT's three boiler tiles (the boiler, the boiler's power, and the
thermostat's boiler tile) while the plugin is set up. VT's thresholds stay in VT's own
configuration, as the backup. The tiles come back when the plugin is removed and the page is
loaded again. The tiles only show what the entities show: they change nothing.

## Repairs

When something needs your attention, the plugin raises a repair in Home Assistant's Repairs. Most
repairs appear only after their cause has lasted for a while, so a short blip raises nothing; the
ones about VT not following the plugin, and "Some settings could not be used", appear at once. A
repair goes by itself once its cause is over, except "Zone ... keeps asking for heat", which you
close yourself (see "A zone that keeps asking"). A zone's repairs wait while VT is missing or does
not let the plugin read its zones, and while the plugin's own last check failed, because then
every zone would look broken for the same reason.

**Versatile Thermostat**

- "Versatile Thermostat not found": VT is not loaded. Install or enable it.
- "Versatile Thermostat does not let the plugin read its zones": this VT version does not accept
  the plugin's link. Update VT and reload it.
- "Versatile Thermostat does not follow the plugin": this VT cannot ask a plugin about the
  boiler (no release up to 13.0.2 can), or it refused this one. VT's thresholds decide. Update VT;
  the plugin decides at once when it can.
- "Another plugin already decides about the boiler": VT has one place for a decider, and another
  plugin holds it. Keep one, then restart this plugin.
- "The boiler may be left on": VT's central boiler was turned off in VT while the boiler was on.
  Nothing switches the boiler off now: turn it off by hand. It goes when the central boiler is on
  again, or when Home Assistant restarts.
- "Versatile Thermostat's central boiler does not work with the plugin": VT does not ask the
  plugin, or cannot switch the boiler. Check that the central boiler has both commands and that
  none of its entities is disabled, then reload VT.
- "Versatile Thermostat's thresholds are both off": see "Control: who decides when". Its button
  "Set the number of active devices" sets it to one after you confirm.
- "Versatile Thermostat's central boiler counts no zone": tick the central boiler in the
  thermostats that heat from the boiler.

**Zones** (the zone's name is in the title)

- "Zone ... cannot be reached": reload VT; fix the thermostat's own entry if it shows an error.
- "Zone ... is not ready": VT has not reported it ready for a long time, often an unavailable
  device. Check its devices.
- "Zone ...: its data are too old or unknown": check its temperature sensor and its state in VT.
- "Zone ... is in Versatile Thermostat's safety mode": VT does not trust the zone's data. The zone
  returns once VT leaves its safety mode.

While one of these four lasts, the plugin leaves the zone out of the boiler call.

- "Zone ... keeps asking for heat": see "A zone that keeps asking" below.
- "Zone ... asks, but is not open long enough": the zone has asked for a long time without staying
  open long enough for the boiler to heat it. With a relay, lengthen the zone's cycle in VT (see
  "Slow valves") or check the plugin's opening delay against the relay's on time. With a valve,
  check its opening threshold in VT. The repair goes once the zone has been open for long enough
  without a break (one "on" phase of about twice the opening delay) or is nearly at its setpoint
  again.
- "Zone ... can never ask for heat": its temperature or setpoint is not known and its demand
  stays low. Check its sensor and setpoint in VT.

**The plugin**

- "Some settings could not be used": stored settings that could not be used are back at their
  defaults. Open the options; "Save and finish" stores the defaults and the repair goes.

### A zone that keeps asking

This repair says a zone has been at full demand (its regulator asking for its valve or relay
fully open) for nearly all its running time over many hours: it keeps asking for more heat than
it gets. Possible causes: a setpoint too high for the zone, an emitter that is too small, a valve
that does not open (stuck shut, a failed actuator), a sensor in a cold or draughty spot. The
plugin's decision does not change. When you have fixed the cause, open the repair and confirm
that you fixed it: the plugin counts the zone's time again from zero. A zone whose switch is off
is not judged for this.

## Diagnostics

On the integration's page, "Download diagnostics" gives a file for a bug report. It holds the
versions of the plugin, Home Assistant and VT, the plugin's settings, its last check in full, what
VT gets from the plugin and whether VT follows, the stored minute totals and the state of its
repairs. It removes the zones' names (they may name people) and every entity id. VT's entry ids
stay: they are random, and let a maintainer match them to VT's own diagnostics.

## With Smart Boiler and without

The plugin works with [Smart Boiler][sb] and without it. Smart Boiler keeps following VT's central
boiler, so there is nothing to change in it. The boiler's timers (minimum burn, rest, delay before
stopping) stay with Smart Boiler. Without Smart Boiler, they stay with the boiler's own controls.
A start that Smart Boiler holds back is Smart Boiler's own matter; the plugin does not see it.

## Known limitations

- The plugin cannot reach the boiler until VT releases its extension point. Until then VT's
  thresholds decide, and the plugin says so in Repairs.
- With every temperature sensor silent past its limit, there is no heat; mind frost.
- Cooling is not controlled: in "cool only" the plugin says no heat.
- The plugin does not see a boiler that fails to follow VT's command.
- A zone renamed in VT keeps its sensor's name until the plugin reloads. You may rename the entity
  by hand.
- The menu's generated lines (the check list and what is left to confirm) follow Home Assistant's
  system language, not your user's.
- Temperature differences are in kelvin and never converted to Fahrenheit.
- Each reload of the plugin restarts the repairs' waiting time.

## Removal

**Disabling the plugin is the off switch.** At that moment VT's thresholds decide, so check them
first (see "Control: who decides when"). Remove the integration on its page in Home Assistant. Its
device and entities go with it. VT keeps working on its own thresholds, as it did before you
installed the plugin.

[vt]: https://github.com/jmcollin78/versatile_thermostat
[sb]: https://github.com/Shadow-230/vtherm-smart-boiler
