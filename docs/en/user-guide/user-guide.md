[Polska wersja](../../pl/user-guide/user-guide.md)

# VTherm Fine-Grained Demand — user guide

Status: current.

> **For now the plugin only observes.** It shows what it would decide about the boiler beside what
> Versatile Thermostat does, and controls nothing. Control comes with a Versatile Thermostat
> release that can ask a plugin about the boiler; none up to 13.0.2 can.

VTherm Fine-Grained Demand is a plugin (not part of VT and not made by its authors) for
[Versatile Thermostat][vt] (VT), a Home Assistant integration that runs the rooms of a house. It
watches the house zone by zone and works out when the boiler should heat. It does not control
rooms, valves or the boiler's water.

This guide is the full manual for using the plugin as it is today. Names in quotes are exactly
what Home Assistant shows on screen.

## Contents

1. [Prerequisites](#1-prerequisites)
2. [Installation](#2-installation)
3. [Quick start](#3-quick-start)
4. [How it works](#4-how-it-works)
5. [The link with Versatile Thermostat](#5-the-link-with-versatile-thermostat)
6. [Safety: who decides when](#6-safety-who-decides-when)
7. [Repairs](#7-repairs)
8. [State diagram of the answer](#8-state-diagram-of-the-answer)
9. [Entities](#9-entities)
10. [How often data updates](#10-how-often-data-updates)
11. [What stays local](#11-what-stays-local)
12. [Options and risks](#12-options-and-risks)
13. [Automation examples](#13-automation-examples)
14. [Troubleshooting](#14-troubleshooting)
15. [Known limitations](#15-known-limitations)
16. [Removal](#16-removal)

<a id="prerequisites"></a>

## 1. Prerequisites

- **Home Assistant 2026.11.0 or later.** The newest Versatile Thermostat (13.0.2) needs it too.
- **Versatile Thermostat with its central boiler set up**, as listed below.
- The `vtherm_api` library, 0.14.1 or later. Home Assistant installs it with VT and the plugin.
- **Smart Boiler** is optional ([4.3](#43-with-smart-boiler-and-without)).

The plugin works through VT, so VT must be set up first:

- **The central boiler** is configured in VT's central configuration, with its commands (the
  commands that switch the boiler on and off). Without commands VT cannot switch the boiler.
- **The thresholds** of the central boiler (the number of active devices, and the power) are
  set to one or more. They are VT's fall-back: VT uses them whenever the plugin is silent, fails
  or cannot judge. VT reads fewer than one active device, or a power of zero, as off. With both
  thresholds off VT never starts the boiler on its own.
- **The zones** are the thermostats that heat from the boiler. Tick the central boiler in each of
  them, in VT. Those thermostats are the plugin's zones.
- **A zone that should never start the boiler** is unticked from the central boiler in VT, not in
  the plugin.
- **The zones' power**, only if you want the power criterion: enter each thermostat's device
  power in VT. A zone without it adds nothing, so with no power entered the criterion never calls
  the boiler, and nothing says so.

If something is missing, the plugin tells you in the settings menu and in Home Assistant's
Repairs ([7](#7-repairs)).

<a id="installation"></a>

## 2. Installation

The plugin is installed from its releases, listed on the
[releases page](https://github.com/Shadow-230/vtherm-fine-grained-demand/releases). While that
page is empty, there is nothing to install. It needs Home Assistant 2026.11.0 or newer and
Versatile Thermostat with its central boiler configured.

Pick a release, not the branch `main`. The branch has no zip file.

Menu and button names are given in English, as in Home Assistant's own documentation; in another
language they may read differently.

**Through the Marketplace**

1. Settings → **Marketplace** → **Add from link** (upper right), enter
   `Shadow-230/vtherm-fine-grained-demand` and select **Add**. A repository added from its link
   needs the GitHub connection; Home Assistant asks for it the first time.
2. Open **VTherm Fine-Grained Demand** and install it: it offers the newest release. Betas and
   release candidates are offered only once you switch pre-releases on for this repository.
3. Restart Home Assistant.

**By hand:** download `vtherm_fine_grained_demand.zip` from a release. Unpack it into
`custom_components/vtherm_fine_grained_demand/` in your Home Assistant configuration folder, then
restart Home Assistant. Updates are then up to you.

Only one entry of the plugin can exist: it serves the whole house. After the restart, follow the
[quick start](#3-quick-start).

<a id="quick-start"></a>

## 3. Quick start

1. **Prepare VT.** Set up the central boiler with its two commands, tick it in each thermostat that
   heats from the boiler, and keep at least one of its thresholds on
   ([Prerequisites](#1-prerequisites)).
2. **Add the plugin.** Settings → Devices & services → Add integration → **VTherm Fine-Grained
   Demand**.
3. **Go through the menu.** At its top the menu lists what the plugin finds in VT. Confirm each
   part; every value has a cautious default, and "Simple" is enough to start. Until every part is
   confirmed the last line reads "Configuration incomplete"; then it becomes "Create".
4. **Choose "Create".** The plugin starts observing. Your heating goes on as before.
5. **Look at the heat call.** "Why" gives the reason for its answer ([Entities](#9-entities)). Look
   in Repairs too: what is missing is named there.
6. **Compare for a week or two.** The two minute counters show where the plugin's answer and VT's
   boiler differed ([13.1](#131-a-card-with-what-the-plugin-would-change)).

<a id="how-it-works"></a>

## 4. How it works

The plugin watches your house zone by zone. A zone is one [Versatile Thermostat][vt] (VT)
thermostat that VT's central boiler counts. For each zone the plugin works out whether the zone
really needs the boiler. From that it works out whether the boiler should heat now, and it puts
the answer beside what VT's central boiler is actually doing.

**For now the plugin only observes.** It sends nothing to VT and nothing to the boiler. Heating
works exactly as it did before you installed it. Control comes later, once Versatile Thermostat
releases the extension point it needs. Until then the plugin shows you what it would have decided,
so you can judge it before it decides anything.

What stays with others:

- **Windows** are VT's. VT's window detection turns a zone off; the plugin reads that and counts
  the zone as skipped.
- **Boiler timers** (minimum burn time, rest time, delay before stopping) are Smart Boiler's or
  the boiler's own. The plugin has none.
- **Heat between zones** is the zones' own regulators' work (VT's TPI, SmartPI, and so on). The
  plugin does not change how a zone regulates; it only reads how much a zone asks.

### 4.1 When the plugin would call the boiler

- **A zone's request** is none, partial (counts one half) or full (counts one). A zone asks in full
  when its regulator asks for nearly full heat, or when it stays below its setpoint for a while,
  whatever its regulator says. It asks in part when it is a little below its setpoint.
- **A demand in percent** comes only from a regulator that works in percent. A zone without one asks
  by its temperature alone.
- **Only open zones count.** A zone counts once VT has reported its valve or relay open for the
  opening delay.
- **The call** starts once the open zones' requests together reach the call level (at the standard
  settings, one full request or two partial ones), and ends when no open zone asks any more.
- **Power.** VT's power criterion is off unless you set a start value. It adds up the open zones
  that are short of their setpoint, each as the power entered for it in VT times its demand, and
  switches once the sum has held for the house hold.
- **When it cannot judge**, the plugin leaves the decision to VT.

Each limit, and what a wrong one risks, is in [Options and risks](#12-options-and-risks).

### 4.2 Slow valves (thermal actuators) and the opening threshold

A zone counts for the boiler only while its valve or relay is really open. This keeps the boiler
from being called into a house where every valve is shut.

Thermal actuators (the small heads on a manifold) take minutes to open. For such zones, the
"Opening delay (s)" in Advanced, "Requests and hysteresis", may need to be longer. If it is too
short, the boiler may be called before the valve is open. If it is too long, a zone with short
relay "on" phases never counts. With thermal actuators, a longer cycle for the zone in VT helps,
because each "on" phase then lasts well beyond the opening delay. For a fast motorised zone valve,
a shorter delay suits. The field's own text says the same: at zero the plugin follows the relay's
on phase.

A relay zone on a short VT cycle needs care. VT's default cycle is short. At the default opening
delay such a zone counts as open only once its relay has stayed on for the whole delay, so in each
cycle it is open only briefly, or not at all. So the boiler is called seldom, and the zone may stay
cool. This is the rule working as intended: a zone short of heat with its valve closed is reported,
not served by the boiler. The cure is in VT: for gas or oil central heating, VT's own guide advises a cycle of 30 to 60 minutes
and a minimum activation delay of 300 seconds. Each "on" phase then outlasts the opening delay.
For the repair to clear, one "on" phase must last about twice the delay, so a zone with a low demand
may need the longer of these cycles.

If a zone asks for heat but is not counted as open for long enough, check VT's opening threshold
for its valve as well. The repair "Zone ... asks, but is not open long enough" points to both.

### 4.3 With Smart Boiler and without

The plugin works with [Smart Boiler][sb] and without it. Smart Boiler keeps following VT's central
boiler, so there is nothing to change in it. The boiler's timers (minimum burn, rest, delay before
stopping) stay with Smart Boiler. Without Smart Boiler, they stay with the boiler's own controls.

<a id="link-with-vt"></a>

## 5. The link with Versatile Thermostat

The plugin reads VT; it sends nothing back.

**What the plugin reads.** For each thermostat that VT's central boiler counts: its mode, its
temperature, its setpoint, its demand, whether its valve or relay is open, and its power. It reads
them through VT's plugin interface. It also reads VT's central mode and the state of VT's central
boiler, to put its own answer beside it.

**What the plugin writes.** Nothing: neither to VT nor to the boiler.

**What comes with control.** Once a VT release can ask a plugin about the boiler, VT will ask, the
plugin will answer, and VT will still send every command.

### 5.1 The boiler pick

The plugin compares its answer with what VT's central boiler does, so it needs VT's own boiler
sensor. When it is missing, the best fix is to turn the central boiler on in VT's central
configuration: the sensor appears and the repair goes by itself.

If something else switches your boiler, the repair lets you pick the entity that shows when the
boiler heats. It must be a binary sensor, an input boolean or a switch whose state is on while
the boiler heats and off otherwise. The plugin only reads it. It restarts once to use it. The
form refuses an entity that does not exist, one of the plugin's own entities, VT's own boiler
sensor left behind while its central boiler is off, and an entity with no current state. A wrong
pick makes the comparison wrong, never the heating.

If the picked entity is later removed or stops giving a state, the repair returns and lets you
pick again. A pick that works cannot be changed in this version; removing the integration clears
it. Pick carefully.

<a id="safety"></a>

## 6. Safety: who decides when

**Today VT decides, always.** Its thresholds (the number of active devices and the power) switch
the boiler, exactly as without the plugin. Nothing the plugin does, and no failure of it, changes
your heating.

**Keep at least one threshold on.** They are the only heating decision there is now, and they stay
VT's fall-back once the plugin controls. Both off means VT never starts the boiler on its own.

**When the plugin leaves the decision to VT.** Its answer is then "Versatile Thermostat decides":

- after a start, until every zone has been known for one of its cycles;
- when no zone can be read, or VT's own state is not known;
- when it cannot tell whether an asking zone is open, and that would decide the call;
- for a moment after such a spell, so that its answer does not flicker;
- when its own check failed.

<a id="repairs"></a>

## 7. Repairs

When something needs your attention, the plugin raises a repair in Home Assistant's Repairs. Most
repairs appear only after their cause has lasted for a while, so a short blip raises nothing;
"Some settings could not be used" appears at once. A repair goes by itself once its cause is
over; "Zone ... keeps asking for heat" you can also close yourself
([7.1](#71-a-zone-that-keeps-asking)). A zone's repairs wait while VT is missing or does not let the plugin read its zones, and
while the plugin's own last check failed, because then every zone would look broken for the same
reason.

**Versatile Thermostat**

- "Versatile Thermostat not found": VT is not loaded. Install or enable it.
- "Versatile Thermostat does not let the plugin read its zones": this VT version does not accept
  the plugin's link. Update VT and reload it.
- "Versatile Thermostat's boiler sensor not found": see [the boiler pick](#51-the-boiler-pick).
- "Versatile Thermostat's central boiler has no command": set the commands in VT's central
  configuration.
- "Versatile Thermostat's thresholds are both off": set at least one threshold to one or more in
  VT.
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

- "Zone ... keeps asking for heat": see [7.1](#71-a-zone-that-keeps-asking).
- "Zone ... asks, but is not open long enough": the zone has asked for a long time without staying
  open long enough for the boiler to heat it. With a relay, lengthen the zone's cycle in VT
  ([4.2](#42-slow-valves-thermal-actuators-and-the-opening-threshold)) or check the plugin's opening delay against the relay's on time. With a valve,
  check its opening threshold in VT. The repair goes once the zone has been open for long enough
  without a break (one "on" phase of about twice the opening delay) or is nearly at its setpoint
  again.
- "Zone ... can never ask for heat": its temperature or setpoint is not known and its demand
  stays low. Check its sensor and setpoint in VT.

**The plugin**

- "Start-up takes longer than it should": the repair names the zones that have not yet been known
  for a full cycle. Check that their thermostats and devices are available in VT.
- "Some settings could not be used": stored settings that could not be used are back at their
  defaults. Open the options; "Save and finish" stores the defaults and the repair goes.

### 7.1 A zone that keeps asking

This repair says a zone has been at full demand (its regulator asking for its valve or relay
fully open) for most of its running time, over many hours: it keeps asking for more heat than
it gets. Possible causes: a setpoint too high for the zone, an emitter that is too small, a valve
that does not open (stuck shut, a failed actuator), a sensor in a cold or draughty spot. The
plugin's decision does not change. When you have fixed the cause, open the repair and confirm
that you fixed it: the plugin counts the zone's time again from zero. The repair also goes by itself once the
zone has not kept asking for an hour.

<a id="state-diagram"></a>

## 8. State diagram of the answer

The diagram shows the plugin's answer: what the heat call shows and what moves it.

```mermaid
stateDiagram-v2
    state "Versatile Thermostat decides (unknown)" as Defer
    state "No heat" as Idle
    state "Heat" as Heat

    [*] --> Defer
    Defer --> Idle: every zone is known, and the open ones ask too little
    Defer --> Heat: every zone is known, and the open ones ask enough
    Idle --> Heat: the open zones' requests reach the call level, or the power criterion is on
    Heat --> Idle: no open zone asks any more
    Idle --> Defer: the plugin cannot judge
    Heat --> Defer: the plugin cannot judge
```

Notes on the diagram:

- It is the plugin's answer, not the boiler: today VT's thresholds alone switch the boiler.
- With VT stopped, or its central mode off, the answer is "No heat".

<a id="entities"></a>

## 9. Entities

The plugin makes one device, with the plugin's name. Its entities are written after each check, so
they are unavailable until the first check and after the plugin stops. They only observe: none of
them is a command. When the plugin's last check failed, the heat call is unknown and its "Why"
shows "The plugin's last check failed", the agreement shows "Not compared", and the zone request
sensors are unknown with every attribute empty.

The ids below are what Home Assistant would generate from the English names for a plugin entry
and a zone called "Zone A". Check the ids in your own Home Assistant.

**Heat call** (`binary_sensor.vtherm_fine_grained_demand_heat_call`). Whether the plugin would
heat now. It shows "Heat" or "No heat". It shows unknown when the plugin lets VT decide (for
example while it starts up or cannot judge). The attributes say why:

- "Answer": "Heat", "No heat" or "Versatile Thermostat decides".
- "Why": the reason, in words.
- "Mode": "Observing only (sends nothing)".
- "Versatile Thermostat's boiler": what VT's central boiler shows ("On", "Off", "Unknown", "Not
  ready", "Unavailable", "Not found"), and "Boiler state read from": VT's own sensor, the entity
  you picked in a repair, or nowhere.
- "Requests (sum)" and "Power criterion" ("On", "Off", "Not used").
- The zones: "Zones asking (open)" with the rule for each, "Zones asking but not open", "Zones not
  readable", and "Zones counted".

**Agreement with Versatile Thermostat** (`sensor.vtherm_fine_grained_demand_agreement_with_versatile_thermostat`).
The plugin's answer beside VT's boiler: "Agree", "VT heats, the plugin would not", "The plugin
would heat, VT does not", or "Not compared". The attribute "Since" says since when.

**The two minute counters.**

- "VT heated, the plugin would not": the minutes VT's boiler heated while the plugin would not
  have. This is the saving the plugin might bring.
- "The plugin would have heated, VT did not": the minutes a zone waited while the plugin would
  have heated. This is the price in comfort.

Both keep their total across restarts. Each has the attributes "Number of times" and "Counted
since". How to read them:

- VT acts at its zones' cycle ends and after its activation delay. A few minutes at each change
  are therefore timing, not a wrong decision. Read the minutes together with the number of times:
  many short spells with few minutes each are timing; few long spells are real differences.
- Each save of the options during a lasting spell adds one to the number of times.
- A restart of Home Assistant or of the plugin keeps the totals. A crash or a power cut may lose
  the last 10 minutes of them.

**One request sensor per zone** (`sensor.vtherm_fine_grained_demand_zone_a_request`), named "Zone A
request". Its state is "None", "Partial", "Full" or "Skipped (off or window open)". It is
unknown while the zone cannot be read. A zone gets its request sensor when VT's central boiler
starts counting it. When VT stops counting the zone, its sensor goes away, and it returns, with
the same id, if the zone is counted again. The attributes say why: "Rule" (which rule made it ask),
"In the boiler call", "Held back by", "Problem", "May start the boiler alone", "Really open",
"Demand (%)", "Below its setpoint (K)", "Waiting since", "Known for a full cycle", "Share of time
at full demand (%)", "Keeps asking" and "Can never call". The zone sensors are diagnostic entities. A zone
renamed in VT keeps its sensor's name until the plugin reloads; the entity can also be renamed by
hand.

A card with the change per day is among the [examples](#13-automation-examples).

<a id="data-updates"></a>

## 10. How often data updates

- The plugin checks every zone every **30 s**, and at most every **5 s** when a thermostat, VT's
  central mode or VT's boiler changes, or when VT ends a control cycle.
- Every entity is written after each check.
- A zone's temperature counts as stale past its limit ([12](#12-options-and-risks), "Stale data").
- The minute counters are stored at most every **10 minutes**, and when Home Assistant stops.

<a id="what-stays-local"></a>

## 11. What stays local

Everything. The plugin talks to no cloud service and sends nothing outside Home Assistant. It keeps
only its settings and the totals of its minute counters and checks, in Home Assistant's own
storage, and its entities go to Home Assistant's recorder like any other. A diagnostics download
removes the zones' names and every entity id before you share it
([14.1](#141-diagnostics)).

<a id="options-and-risks"></a>

## 12. Options and risks

Every option has a cautious default. Its form says what it does and what a wrong value risks.

The plugin has one entry for the whole house. Adding it, and later its options, show the same
parts. At the top the menu lists what the plugin finds in VT: that VT is found, its central boiler,
its thresholds and the zones counted. Go through each part. Each part returns to the menu once you
confirm it. When adding, the last line is "Configuration incomplete" until every part is
confirmed, then "Create". In the options it is always "Save and finish".

- Nothing is saved before you choose "Create" (when adding) or "Save and finish" (in the
  options). Closing the window discards the changes.
- Saving restarts the plugin once. Changing only the level of detail restarts nothing.
- Only the values you change are stored. The others follow the plugin's defaults. Every form
  shows its current value, and each field says what it does and what it risks.
- Temperature differences in these forms are in kelvin: 1 K = 1 °C = 1.8 °F of difference. Your
  thermostats' readings in °F are converted.

**General.** The level of detail: "Simple" or "Advanced". It changes only what you see in the
menu, never how the plugin decides. At the advanced level the menu adds the "Advanced" part. If
you have changed advanced settings and then go back to "Simple", they stay active although hidden;
the menu then shows "General (some hidden advanced settings are active)". Tick "Restore advanced
settings to their defaults" to put them all back. Risk: the tuning you made is lost.

**Zones.** "Zones that may start the boiler alone". A ticked zone counts double: its partial
request counts as one full request, which is enough to call the boiler by itself at the standard
call level (one full request). Tick only a zone that would not get warm otherwise, for example a
small zone that VT's single threshold never serves. Risk: short boiler burns for a small load. Every other zone counts once. The list shows
only the zones VT's central boiler counts.

**When to heat.** When a zone that stays cold asks for heat whatever its own regulator says:

- "Cold zone: shortfall (K)" is how far below its setpoint a zone must be to start a bounded
  wait. "Cold zone: wait (min)" is how long it waits for its own regulator. When the wait ends, the
  zone asks in full, whatever its valve says; the boiler is still called only while some zone is
  really open ([4.2](#42-slow-valves-thermal-actuators-and-the-opening-threshold)). Lower and shorter: cold
  zones are served sooner, with more boiler starts. Higher and longer: a zone may stay cool longer.
- "Power criterion: start at (W)" and "Power criterion: stop below (W)" switch on VT's power
  criterion: the boiler is also called once the open zones that are short of their setpoint reach
  that power together. The stop value must be below the start. Leave the start empty and the
  criterion is off. Too low a start calls the boiler for small loads. Each zone adds
  the power entered for it in VT times its demand (1000 W at 20 % adds 200 W); a zone without a
  power or a demand adds nothing.

**Advanced.** It has three parts.

- *Requests and hysteresis.* When a zone asks in full or in part, and when it stops. Every limit is
  a pair: it starts at its value and ends below a lower one, so a request does not flicker. Close
  values make it flicker; a very low end value holds a request after the need has gone. The part
  also holds the "Zone hold (s)" (how long a change must last before a rule follows it) and the
  "Opening delay (s)" ([4.2](#42-slow-valves-thermal-actuators-and-the-opening-threshold)).
- *The boiler call and start-up.* When the zones' requests together call the boiler: a full
  request counts as one, a partial request as half, and double for a zone that may start the boiler
  alone. "House hold (s)" smooths short gaps. After a start, VT keeps deciding until every zone has been
  known for one of its cycles, at most the "Longest settling at start-up (min)". Then it keeps
  deciding for the "Start delay (min)" more, even when every zone has settled. The start delay
  needs a house hold above 0; the form says so. Long values mean VT decides longer after each
  restart.
- *Stale data.* When a zone's temperature is too old to trust. The plugin leaves a stale zone out
  of the boiler call; when no zone can be read, VT decides. Too short: zones whose sensors report
  rarely are left out. Too long: decisions on old data.

"Back" returns from the advanced part to the main menu. The menu lines the plugin generates (such
as the check list and what is left to confirm) follow Home Assistant's system language.

<a id="automation-examples"></a>

## 13. Automation examples

### 13.1 A card with what the plugin would change

The minute counters feed Home Assistant's long-term statistics. This card
shows the change per day. Replace the ids with those in your Home Assistant.

```yaml
type: statistics-graph
title: What the plugin would have changed
chart_type: bar
period: day
days_to_show: 14
stat_types:
  - change
entities:
  - sensor.vtherm_fine_grained_demand_vt_heated_the_plugin_would_not
  - sensor.vtherm_fine_grained_demand_the_plugin_would_have_heated_vt_did_not
```

### 13.2 A notice when a zone keeps the boiler waiting

This automation tells you when the plugin would have heated for half an hour and VT did not.
Replace the id with the one in your Home Assistant.

```yaml
alias: The plugin would heat, VT does not
triggers:
  - trigger: state
    entity_id: sensor.vtherm_fine_grained_demand_agreement_with_versatile_thermostat
    to: zone_waiting
    for: "00:30:00"
actions:
  - action: persistent_notification.create
    data:
      title: A zone waits for the boiler
      message: The plugin would have heated for half an hour; VT's thresholds did not.
```

<a id="troubleshooting"></a>

## 14. Troubleshooting

- **The boiler does not follow the plugin.** That is right for now: it only observes
  ([6](#6-safety-who-decides-when)).
- **The heat call is unknown.** The plugin leaves the decision to VT. "Why" says what it waits for.
  After a start it waits until every zone has been known for one of its cycles.
- **A cold zone does not ask.** Its sensor "Zone … request" says why: "Rule" names what made it ask,
  "Held back by" and "Problem" what stops it, "Really open" whether it counts. See
  [slow valves](#42-slow-valves-thermal-actuators-and-the-opening-threshold) too.
- **The plugin does not list a zone.** Tick the central boiler in that thermostat, in VT.
- **The power criterion never calls the boiler.** Enter the zones' power in VT
  ([1](#1-prerequisites)).
- **A repair is open.** [Repairs](#7-repairs) says what each means and what to do.
- **Logs.** Debug logging:

  ```yaml
  logger:
    logs:
      custom_components.vtherm_fine_grained_demand: debug
  ```

### 14.1 Diagnostics

On the integration's page, "Download diagnostics" gives a file for a bug report. It holds the
versions of the plugin, Home Assistant and VT, the plugin's settings, its last check in full, the
stored minute totals and the state of its repairs. It removes the zones' names (they may name
people), every entity id (VT's thermostats, VT's boiler sensor and the entity you picked) and
the stored boiler pick. VT's entry ids stay: they are random, and let a maintainer match them to
VT's own diagnostics.

<a id="known-limitations"></a>

## 15. Known limitations

- The plugin only observes. Control comes later, once VT releases its extension point.
- A boiler pick that works cannot be changed in this version. Removing the integration clears it.
- A zone renamed in VT keeps its sensor's name until the plugin reloads. You may rename the entity
  by hand.
- The menu's generated lines (the check list and what is left to confirm) follow Home Assistant's
  system language, not your user's.
- The settings and the attribute "Below its setpoint (K)" are in kelvin, also where Home Assistant
  uses °F.
- Each reload of the plugin, including each save of the options, restarts the repairs' waiting
  time, and each save during a lasting spell adds one to the counters' number of times.

<a id="removal"></a>

## 16. Removal

Remove the integration on its page in Home Assistant. Its device and entities go with it, and so
does any boiler pick. VT keeps working on its own thresholds, as it did before you installed the
plugin.

[vt]: https://github.com/jmcollin78/versatile_thermostat
[sb]: https://github.com/Shadow-230/vtherm-smart-boiler
