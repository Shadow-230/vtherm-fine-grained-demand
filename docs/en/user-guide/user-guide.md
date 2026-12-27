[Polska wersja](../../pl/user-guide/user-guide.md)

# Zone Boiler Demand for Versatile Thermostat — user guide

Status: current.

> **Once set up, the plugin decides about the boiler, and Versatile Thermostat sends the
> commands.** What it needs is in the [prerequisites](#1-prerequisites).

Zone Boiler Demand for Versatile Thermostat is a plugin (not part of VT and not made by its
authors) for [Versatile Thermostat][vt] (VT), a Home Assistant integration that runs the rooms of a
house. It watches the house zone by zone and decides when the boiler should heat. It does not
control rooms, valves or the boiler's water.

This guide is the full manual for using the plugin. Names in quotes are exactly what Home
Assistant shows on screen.

## Contents

1. [Prerequisites](#1-prerequisites)
2. [Installation](#2-installation)
3. [Quick start](#3-quick-start)
4. [How it works](#4-how-it-works)
5. [The link with Versatile Thermostat](#5-the-link-with-versatile-thermostat)
6. [Safety: who decides when](#6-safety-who-decides-when)
7. [Repairs](#7-repairs)
8. [State diagram of control](#8-state-diagram-of-control)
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

- **Home Assistant 2026.11.0 or later.**
- **Versatile Thermostat 13.1.0 or newer**: 13.1.0 is the first release that can ask a plugin about
  the boiler. As long as 13.1.0 is a pre-release, it is offered only once you choose **Include
  pre-releases** in the menu on Versatile Thermostat's page in the Marketplace. Its central boiler
  must be set up as listed below. With an older Versatile Thermostat the plugin does not control the
  boiler: VT's own thresholds decide as they did without it, and a repair says so
  ([14](#14-troubleshooting)).
- **The `vtherm_api` library, 0.15.0 or later.** Home Assistant installs it with the plugin.
- **VTherm Dashboard** is optional: 0.5.2 or later, before 1.0 ([4.5](#45-in-the-vtherm-dashboard)).

The plugin works through VT, so VT must be set up first:

- **The central boiler** is configured in VT's central configuration, with its commands (the
  commands that switch the boiler on and off). Without commands VT cannot switch the boiler.
- **The thresholds** of the central boiler (the number of active devices, and the power) are
  set to one or more. They are VT's fall-back: VT uses them whenever the plugin does not work.
  VT reads fewer than one active device, or a power of zero, as off. Keep at least one on; see
  [Safety](#6-safety-who-decides-when).
- **The zones** are the thermostats that heat from the boiler. Tick the central boiler in each of
  them, in VT. Those thermostats are the plugin's zones.
- **A zone that should never start the boiler**, also when the plugin does not work, is unticked
  from the central boiler in VT. The switch "… may call the boiler" is a different
  thing: it can be turned back on at any time ([4.2](#42-the-switch-for-each-zone)).
- **The zones' power**, only if you want power as one more reason to heat: enter each thermostat's
  device power in VT. A zone without it adds nothing, so with no power entered this reason never
  starts the boiler, and nothing says so.
- **The safety delay** in VT's advanced settings is set. It says how old a zone's temperature may be
  before nobody trusts it, and the plugin uses the same limit. See
  [old temperatures](#41-when-the-plugin-calls-the-boiler).
- **A temperature sensor that repeats the same value** looks old after that delay, and its zone
  stops asking. Give the thermostat its sensor's "last seen" entity in VT.

If something is missing, the plugin tells you in the settings menu and in Home Assistant's
Repairs ([7](#7-repairs)).

<a id="installation"></a>

## 2. Installation

The plugin is installed from its releases, listed on the
[releases page](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases). It needs Home
Assistant 2026.11.0 or newer and Versatile Thermostat with its central boiler configured.

Pick a release, not the branch `main`. The branch has no zip file.

Menu and button names are given in English, as in Home Assistant's own documentation; in another
language they may read differently.

**Through the Marketplace**

1. Settings → **Marketplace** → **Add from link** (upper right), enter
   `Shadow-230/vtherm-zone-boiler-demand` and select **Add**. A repository added from its link
   needs the GitHub connection; Home Assistant asks for it the first time.
2. Open **Zone Boiler Demand for Versatile Thermostat** and install it: it offers the newest
   release. Betas and release candidates are offered only once you choose **Include pre-releases**
   in the menu on the plugin's page. While only a beta is out, do this first: without it the
   installation stops with an error.
3. Restart Home Assistant.

**By hand:** download `vtherm_zone_boiler_demand.zip` from a release. Unpack it into
`custom_components/vtherm_zone_boiler_demand/` in your Home Assistant configuration folder, then
restart Home Assistant. Updates are then up to you.

Only one entry of the plugin can exist: it serves the whole house. After the restart, follow the
[quick start](#3-quick-start). **When you choose "Create", the plugin decides about the boiler at
once**, so check VT's thresholds first: they are the fall-back.

<a id="from-the-first-beta"></a>

### 2.1 Coming from the first beta

In the first beta the plugin was called "VTherm Fine-Grained Demand". For Home Assistant the plugin
under the new name is a new integration, so the first beta cannot be updated: uninstall it and
install the plugin again.

1. Note your settings. They are not carried over.
2. Check that at least one of VT's own thresholds is on: they decide until the new plugin is set up.
   Then delete the entry "VTherm Fine-Grained Demand" in Settings → Devices & services.
3. Uninstall it in the Marketplace. If the folder `custom_components/vtherm_fine_grained_demand/` is
   still there, delete it. Restart Home Assistant.
4. Install the plugin under its new name as above, restart, and go through the
   [quick start](#3-quick-start).

Then change what used the old plugin:

- **Entity ids** in automations, scripts, templates and dashboards:
  `sensor.vtherm_fine_grained_demand_…` is now `sensor.zone_boiler_demand_…`. The old entities'
  history does not pass to the new ones.
- **"Heat unavailable":** where a regulator such as SmartPI reads it, choose the new sensor there
  ([9.1](#91-heat-unavailable-and-smartpi)).
- **Cards and tiles:** refresh the page in the browser, then add them again. The types
  `custom:vtherm-fine-grained-demand-…` no longer work.

<a id="quick-start"></a>

## 3. Quick start

1. **Prepare VT.** Set up the central boiler with its two commands, tick it in each thermostat that
   heats from the boiler, and keep at least one of its thresholds on
   ([Prerequisites](#1-prerequisites)).
2. **Add the plugin.** Settings → Devices & services → Add integration → **Zone Boiler Demand for
   Versatile Thermostat**. The first form is "General": the level of detail. "Simple" is enough to
   start.
3. **Go through the menu.** At its top the menu lists what the plugin finds in VT. Confirm
   "When to heat"; every value has a cautious default. Until every part is confirmed the last line
   reads "Configuration incomplete"; then it becomes "Create".
4. **Choose "Create".** From that moment the plugin decides about the boiler.
5. **Look at the heat call.** Its attribute "Control" says whether VT follows the plugin, and "Why"
   gives the reason for the answer ([Entities](#9-entities)). Look in Repairs too: what is missing
   is named there.
6. **After a week or two, look at the counters.** They show how long the plugin's answer and VT's own
   rule differed ([13.2](#132-a-card-with-what-the-plugin-changed)).

<a id="how-it-works"></a>

## 4. How it works

The plugin watches your house zone by zone. A zone is one [Versatile Thermostat][vt] (VT)
thermostat that VT's central boiler counts. The zone's regulator decides how much heat it
needs. The plugin decides when to start the boiler for it, and it tells VT.

**The plugin decides, VT sends the commands.** The answer is "heat" or "no heat". VT asks for it and
switches the boiler; the plugin never does. To stop the plugin, disable it or remove it
([Safety](#6-safety-who-decides-when)).

What stays with others:

- **Windows** are VT's. VT's window detection turns a zone off; the plugin reads that and counts
  the zone as skipped.
- **Boiler timers** (minimum burn time, rest time, delay before stopping) belong to the
  boiler or to what controls it. The plugin has none.
- **Heat between zones** is the zones' own regulators' work (VT's TPI, SmartPI, and so on). The
  plugin does not change how a zone regulates; it only reads how much a zone asks.
- **Pumps, heating circuits and valves** are not touched. Two thermostats in one room are two
  zones and two votes. One thermostat with two radiators is one zone and one vote.

### 4.1 When the plugin calls the boiler

Each zone that needs heat has a **vote**. A cold zone has one vote, a slightly cold zone half a vote.
The plugin adds up the votes of the zones that are really open, and starts the boiler from one
vote. So one cold zone starts the boiler, and so do two slightly cold ones; one slightly cold zone
alone does not. The settings can change all of this; their default values are in
[12](#12-options-and-risks).

**What gives a zone one vote**

- **It is below its setpoint for too long.** The zone has been 0.2 °C or more below its setpoint for 5 minutes, unless
  you set other values in "When to heat". It does not matter what its regulator says.
- **It is very cold.** A zone 2 °C or more below its setpoint for 2 minutes does not wait any
  longer.
- **Its regulator asks for almost full power.** The regulator is the part of VT that sets how hard a
  zone heats, from 0 to 100 %. From 95 % the zone asks at once. You can turn this reason off. It
  needs a regulator that works in percent; any other zone asks by its temperature alone.

**What gives a zone half a vote**

- **It is slightly cold.** The zone is 0.15 °C or more short for 2 minutes, by default. You can turn this reason off.
- **It heats weakly but steadily.** This reason is off unless you turn it on.

**When a zone stops asking.** A zone that has begun to ask goes on until it reaches its setpoint,
whatever its reason was. If it asks because of its regulator, the regulator must also want less than 30 %
by then. By default, less than 0.05 °C short counts as reached. When the zone's valve closes, its
vote stops counting; only a short break of a relay does not stop it ([4.3](#43-slow-valves-thermal-actuators-and-the-opening-threshold)).

**Only open zones count.** A zone counts once VT has reported its valve or relay open for the time
set for a valve to open, 3 minutes by default. So the boiler is not started into a house where every
valve is shut. A zone that counts goes on counting through a relay's break shorter than that time.
A short gap in the valve's reading, under 2 minutes, does not start this time again.

**The boiler stops** when no open zone asks any more.

**Power** is one more reason to start, off until you give a start value. The plugin adds up the open
zones that are short of heat, each as its power entered in VT times how hard it heats: a zone of
1000 W at 20 % adds 200 W. The sum must hold for 3 minutes by default, at the start and at the stop.
Power never blocks a start: a cold zone still starts the boiler by its vote. How to choose the value:
[12.4](#124-how-to-choose-the-power).

**Modes.** A zone in "heat", "auto" or "heat_cool" can ask. A zone that is off, or has its window
open, asks for nothing.

**Old temperatures.** A zone whose temperature is older than VT's safety delay for it asks for
nothing until a new reading comes. Where VT has no safety delay, the plugin uses 60 minutes and says
so in a repair. A long delay means that a dead sensor is trusted for longer. A delay shorter than the
gaps between a sensor's readings can leave its zone without heat; 60 minutes suits most sensors.

**A zone nothing is known about does not ask.** With no zone readable the answer is "no heat".

### 4.2 The switch for each zone

Each zone VT's central boiler counts gets a switch, "… may call the boiler" (for a zone called
"Zone A": "Zone A may call the boiler"). It is for your automations ([examples](#13-automation-examples)): a spare room nobody uses, a
guest room, an office used at set hours.

- **On** (the default): the zone is judged as the settings say.
- **Off:** the zone may not start the boiler alone. Its vote counts only while an open zone
  that may call asks too, and its power only while such a zone adds power. By itself, or beside
  other zones that are off, it neither starts nor keeps the boiler. A zone that is off still
  heats along when the boiler runs for others.
- **However cold the zone gets, it does not start the boiler alone.** Nothing makes an exception.
  A switch left off by mistake can leave the room cold, and the switch gives no frost protection
  of its own. Turn it on again when the room is needed.
- **Off wins over the double vote** in "Small zones". The "Keeps asking" check is not judged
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

**Groups of rooms.** The plugin has no groups of its own. To switch several rooms together, for
example two guest rooms, make a "Group" helper of type "Switch" in Home Assistant (Settings,
Devices and services, Helpers) and add the zones' switches to it. One switch then turns them all.
The group is Home Assistant's own; the plugin sees only the single switches.

### 4.3 Slow valves (thermal actuators) and the opening threshold

A zone starts to count for the boiler only once its valve or relay has really been open for long
enough. This keeps the boiler from being called into a house where every valve is shut.

Thermal actuators (the small heads on a manifold) take minutes to open. For such zones "Time for the
valve to open" (Advanced, "Other reasons to heat") may need to be longer than its default 3 minutes.
If it is too short, the boiler may start before the valve is open. If it is too long, a zone whose
relay switches on only briefly never counts. With thermal actuators, a longer cycle for the zone in
VT helps, because each "on" phase then lasts longer. For a fast motorised valve a shorter time suits.
At zero the zone counts as soon as its valve opens or its relay switches on, and stops as soon as it
closes.

**Which cycle to set in VT.** Each VT thermostat has a cycle of its own, 5 minutes by default:

| Heating in the zone | Cycle in VT | Why |
|---|---|---|
| Underfloor or other slow heating on a relay | 30 minutes | VT's own advice for a boiler. The breaks are long, but slow heating evens them out |
| Radiators on a relay or on thermal actuators | 30 minutes | The valve has time to open in each cycle |
| Radiators with a head that opens gradually | 5 minutes, the default | There is no relay and no breaks |

Avoid a cycle of about 10 minutes on a relay: in the simulator the boiler then started most often.

This advice comes from VT's documentation and the simulator, not from measurements in a real home. In the
simulator's frost, with Auto TPI:

- **Radiators on a relay** were 0.3 °C or more too cold for 3 % of the day with 30 minutes, and for 9 % with 5.
- **Underfloor heating on a relay** was cooler with 30 minutes: too cold for about 15 % of the day, and for
  about 8 % with 5. In mild weather there was no difference. If your floor is too cool in frost, try a
  shorter cycle.
- **With 60 minutes** both were too cold for about 20 % of the day. VT's documentation gives 30 to 60
  minutes for a boiler; start with 30.

**Why 5 minutes is short for a relay.** The relay switches on and off in every cycle:

- **To start counting,** the relay must stay on for the whole "Time for the valve to open". With 3 minutes
  of a 5-minute cycle, that takes a demand of about 60 % or more. A zone that never gets there does
  not start the boiler and may stay cool. A repair reports it.
- **Once it counts,** the zone goes on counting while the relay is off for less than that time, because an
  actuator closes about as slowly as it opens (this is assumed, not measured). So the boiler runs on
  through the breaks, instead of about 2 minutes in each cycle. On a 5-minute cycle this holds while
  the demand stays above 40 %. At 40 % and below the boiler stops, though the zone may still ask: "Stop
  below" at 30 % then has no effect ([12.5](#125-how-to-choose-stop-below)).
- **If a longer break is coming,** the zone stops counting as soon as the relay goes off. The plugin works
  that out from the demand and the cycle; it takes a cycle under 5 minutes as 5.
- **On a 10-minute cycle this helps little:** most breaks are longer than 3 minutes, so the boiler may still
  run for a few minutes only.

The price is that the boiler may heat for a moment while the valves are closing. A relay VT has lost
touch with reads as off, so its zone may also count for up to 3 minutes more.

With a longer cycle the zone reacts more slowly. For the repair to go, the zone must count for as long as
the time for the valve to open, so about twice that time after the relay switches on. A zone that needs
little heat may need a cycle longer than 30 minutes.

**Two delays add up.** VT has a delay of its own before it starts the boiler (the activation delay in
its central configuration). It comes on top of the plugin's time, and an "on" phase must outlast
both together. The plugin waits for the valves itself, so once VT asks the plugin you can set VT's
delay to 0. Then, while the plugin does not work, VT starts the boiler without a delay. A repair names
the two values; it comes only while VT follows the plugin. Where VT's own thresholds decide, leave VT's
delay as it is: it is then the only wait for the valves.

If a zone asks for heat but is not counted as open for long enough, check VT's opening threshold
for its valve as well. The repair "Zone ... asks for heat, but its valve or relay does not work long
enough" points to both.

Some other things to know: a relay that is not loaded yet when Home Assistant starts reads as
closed, so its zone waits its 3 minutes once the relay is on. A valve or an underlying climate that
is not loaded yet reads as unknown, and its zone does not count until VT reports it. One thermostat with two heads, one of them switched off by
hand with its valve left open, may count as open.

### 4.4 After a restart

Nothing is remembered: only fresh readings count. At the start nobody asks.
Each zone counts as soon as it reports fresh data, without waiting for the others. At a zone's
first reading, a valve that is already open counts as open at once. A valve that opens only after
that, as at any other time, counts after its 3 minutes.
The price is one extra start of the boiler now and then, with up to about 3 minutes of burning
before the water can flow. After a reload of VT the boiler stops for about 3 minutes, until the
valves count as open again. After a restart a zone that is only a little cool may wait longer
than usual before it asks. The sensor "Heat unavailable" ([9.1](#91-heat-unavailable-and-smartpi)) counts
its minutes from the start again, and may be unknown until VT asks the plugin.

### 4.5 In the VTherm Dashboard

If you use the VTherm Dashboard (version 0.5.2 or newer, below 1.0), the plugin adds its tiles and a
tab of its own to it. The dashboard is optional: the heating never depends on it. The tiles and
the page "Overview" only show; the page "Settings" changes the plugin's settings.

**On the dashboard's Overview**

- **The house tile** says whether heat is needed and why; whether the boiler is on, off or not ready,
  and how long its start may take. A gauge shows the votes and marks from how many the boiler starts;
  a small chart shows the votes and the plugin's call to the boiler over the last 6 hours. Below are
  the names of the zones that count, of those that ask but do not count yet, and of those that cannot
  be read; with every zone off, the tile says so. The link "More on the page “Overview”" leads to the
  reasons. The plugin's open repairs stand at its top, each a link to Repairs.
- **The tile "Zones"** takes the place of the dashboard's "Thermostats" tile. It counts the zones
  with a full vote, with half a vote and with none, and those that are off or unavailable. Under them
  it lists alerts: a zone in safety mode, a heating failure, equipment that is unavailable. Selecting
  an alert opens the thermostat.

**On each thermostat** one tile says whether this zone asks for heat, and why: how hard it heats, how
far it is below its setpoint, and from where it asks.

**The tab "Zone Boiler Demand"** has two pages. "Overview" shows:

- **Now**: the answer and why.
- **Votes of the zones**: a gauge with the point where the boiler starts.
- **The last hours**: a chart of the votes, each zone, the plugin's call to the boiler, and the power
  when it is used. Choose the last 1, 6 or 24 hours; it opens with 6. A shorter record begins where
  the data begin. Beside each row stands its last state with the time it was read; the chart is read
  again every 5 minutes. The start limit is drawn only where the plugin decided about the boiler. The
  chart shows the call, not the flame.
- **Zones**: whether each asks for heat and why, its temperature, its setpoint and how much is missing.
  A temperature older than VT's safety delay for the zone is left out, also for a zone that is off.

"Settings" holds the same settings as the plugin's options ([12](#12-options-and-risks)), for
administrators only. Each page is saved with its own "Save" and works at once. If a value cannot be
used, nothing is saved and the page says which one and why. If the settings were changed elsewhere in
the meantime, nothing is saved either: the page reads them again and lists what you had typed.
The boiler pump's entity is only shown there; change it in the plugin's options.

The tiles **replace** VT's three boiler tiles (the boiler, the boiler's power, and the thermostat's
boiler tile) while the plugin is set up. While VT's thresholds decide, the house tile says so and
names them. VT's tiles come back when the plugin is removed and the page is loaded again.

### 4.6 Cards on your own dashboard

The plugin also gives three cards for any dashboard of yours in Home Assistant. They do not need the
VTherm Dashboard. They only show, and every user may see them.

| Card | What it shows | Its settings |
|---|---|---|
| Zone Boiler Demand: boiler | whether the plugin asks for heat and why, the gauge of the votes, the names of the zones that count, the plugin's open repairs | title |
| Zone Boiler Demand: chart | the votes, each zone and the plugin's call to the boiler, as on the page "Overview" | title; "Hours shown when the card opens": 1, 6 (the default) or 24 |
| Zone Boiler Demand: zones | whether each zone asks and why, its temperature and its setpoint | title; "Hide zones that are off", off by default |

**To add one:**

1. After you install or update the plugin, refresh the page in the browser once.
2. Open your dashboard for editing and add a card. Search the list for "Zone Boiler Demand".
3. Set it in the visual editor. An empty title means the card's own title. On the chart you can still
   change the hours at any time.

In YAML the settings are `title`, `hours` and `hide_off`:

```yaml
type: custom:vtherm-zone-boiler-demand-chart-card
title: The boiler today
hours: 24
```

```yaml
type: custom:vtherm-zone-boiler-demand-zones-card
hide_off: true
```

The boiler's card is `custom:vtherm-zone-boiler-demand-boiler-card`.

- With "Hide zones that are off" and every zone off, the card says "No zone is on".
- The boiler's card links its repairs to Repairs for administrators only.
- With the plugin disabled, a page that is already open says "The plugin is not running". After a
  refresh Home Assistant does not know the cards and shows an error in their place. They come back when
  the plugin runs and the page is refreshed.

<a id="link-with-vt"></a>

## 5. The link with Versatile Thermostat

The plugin reads VT's zones and answers VT's question about the boiler. VT sends every command.

**What the plugin reads.** For each thermostat that VT's central boiler counts: its mode, its
temperature, its setpoint, its demand, whether its valve or relay is open, and its power. It reads
them through VT's plugin interface, not from the entities.

**What the plugin gives.** One answer, heat or no heat, when VT asks. After each check the plugin
asks VT to decide again if VT's last command differs from the answer.

**What the plugin writes.** Nothing to the boiler. To VT one thing only: the number of active
devices, set to one after you confirm it in the repair ([6](#6-safety-who-decides-when)).

**Automations that change VT's threshold** no longer steer the boiler while the plugin works. They
steer it again when VT's thresholds decide.

**VT's keep-alive** (a delay in VT's central boiler configuration that makes VT repeat the
boiler's command) stays VT's and goes on working. If the heat call says "Heat" and the boiler
stays off, look in VT's log, at the command and at the keep-alive.

**VT's activation delay** (in VT's central configuration) comes on top of the plugin's own time for
the valve to open ([4.3](#43-slow-valves-thermal-actuators-and-the-opening-threshold)).

**What the plugin does not see.** A switch that fails while it runs, a boiler that does not
react, a boiler switched by hand, a start held back elsewhere.
There is no repair for a boiler that did not follow: VT logs what it does with its commands. The
one case the plugin reports is VT's central boiler being turned off while the boiler was on ("The
boiler may be left on").

**Heat pumps.** In "cool only", the plugin says no heat, so a heat pump switched as VT's
central boiler gets no call to cool.

<a id="safety"></a>

## 6. Safety: who decides when

**The plugin decides** while it works: it has judged the house within the last 2 minutes. Its
answer, heat or no heat, is what VT gets whenever it asks. VT sends the commands.

**VT's own thresholds decide** (the number of active devices and the power) when the plugin does
not work:

- it is disabled, removed or being reloaded, or Home Assistant is stopping;
- VT cannot ask it (an older VT), or another plugin holds VT's one place for a decider;
- it cannot read VT's zones, or its last checks failed, and its last answer is older than
  2 minutes. After such a break it answers again once its checks have worked for 3 minutes in a
  row.

Silent sensors are not a failure: a zone with no fresh data does not ask, and with no readable
zone the answer is "no heat". If every sensor stays silent for longer than VT's safety delay, the
boiler is not called for as long as that lasts. VT opens the valves a little then, but with the
boiler off that warms nothing. Mind this where frost can reach the house.

**Why VT's thresholds should not both be off.** They are the only heating there is while the
plugin does not work, also after you disable or remove it. Both off means no heat at all. The
repair "Versatile Thermostat's thresholds are both off" can put it right: after you confirm, the
plugin sets the number of active devices to one and checks that VT took it. It never touches a
threshold that is already on, and when it cannot read the thresholds it changes nothing and
says so. It is the plugin's only write to VT. You can also set a threshold in VT yourself.

<a id="repairs"></a>

## 7. Repairs

When something needs your attention, the plugin raises a repair in Home Assistant's Repairs. Most
repairs appear only after their cause has lasted for a while, so a short blip raises nothing:
15 minutes for the ones about VT, 5 minutes for "The boiler may be left on", an hour for a zone
whose data cannot be used. At once come: a VT that cannot ask a plugin, another plugin in its
place, and "Some settings could not be used". A repair goes by itself once its cause is over;
"Zone ... keeps asking for heat" you can also close yourself
([7.1](#71-a-zone-that-keeps-asking)). A zone's repairs wait while VT is missing or does
not let the plugin read its zones, and while the plugin's own last check failed, because then
every zone would look broken for the same reason.

**Versatile Thermostat**

- "Versatile Thermostat not found": VT is not loaded. Install or enable it (13.1.0 or newer).
- "Versatile Thermostat does not follow the plugin": this VT is older than 13.1.0 and
  cannot ask a plugin about the boiler or let it read the zones, or it refused this one. VT's
  thresholds decide. The repair names your version of VT. Update VT to 13.1.0 or newer and restart
  Home Assistant: the plugin then decides at once. If yours is new enough, look in the log.
- "Another plugin already decides about the boiler": VT has one place for a decider, and another
  plugin holds it. Keep one, then restart this plugin.
- "The boiler may be left on": VT's central boiler was turned off in VT while the boiler was on.
  Nothing switches the boiler off now: turn it off by hand. It goes when the central boiler is on
  again, or when Home Assistant restarts.
- "Versatile Thermostat's central boiler does not work with the plugin": VT does not ask the
  plugin, or cannot switch the boiler. Check that the central boiler has both commands and that
  none of its entities is disabled, then reload VT.
- "Versatile Thermostat has no safety delay": the plugin does not know when to stop trusting the
  temperature of the zones it names, and uses 60 minutes. Enter the safety delay in VT's advanced
  settings, central or the zone's own.
- "The boiler's start delays add up": VT's activation delay and the plugin's time for the valve to
  open are both above zero, and VT follows the plugin ([4.3](#43-slow-valves-thermal-actuators-and-the-opening-threshold)). Set
  VT's delay to 0, or ignore the repair if you want both.
- "Versatile Thermostat's thresholds are both off": see [Safety](#6-safety-who-decides-when). Open the
  repair and confirm "Set the number of active devices": the number is then one.
- "Versatile Thermostat's central boiler counts no zone": tick the central boiler in the
  thermostats that heat from the boiler.

**Zones** (the zone's name is in the title)

- "Zone ... cannot be reached": reload VT; fix the thermostat's own entry if it shows an error.
- "Zone ... is not ready": VT has not reported it ready for a long time, often an unavailable
  device. Check its devices.
- "Zone ...: its data are too old or unknown": check its temperature sensor and its state in VT, and
  that VT's safety delay is not shorter than the gaps between the sensor's readings.
- "Zone ... is in Versatile Thermostat's safety mode": VT does not trust the zone's data. The zone
  returns once VT leaves its safety mode.

While one of these four lasts, the plugin leaves the zone out of the boiler call.

- "Zone ... keeps asking for heat": see [7.1](#71-a-zone-that-keeps-asking).
- "Zone ... asks for heat, but its valve or relay does not work long enough": the zone has asked for a
  long time, but its valve or relay was never open long enough for the boiler to heat it. With a
  relay, lengthen the zone's cycle in VT, or check "Time for the valve to open"
  ([4.3](#43-slow-valves-thermal-actuators-and-the-opening-threshold)). With a valve, check its
  opening threshold in VT. The repair goes once the zone has been open long enough without a break
  (about twice that time) or is nearly at its setpoint again.
- "Zone ... can never ask for heat": its temperature or setpoint is not known, and no rule that is
  on can make it ask. Check its sensor and setpoint in VT.

**The plugin**

- "Some settings could not be used": stored settings that could not be used are back at their
  defaults. Open the options; "Save and finish" stores the defaults and the repair goes.

### 7.1 A zone that keeps asking

This repair says that a zone keeps asking for more heat than it gets: its regulator wanted full power
for more than 70 % of the time the zone ran, over at least 40 hours. Possible causes: a setpoint too
high for the zone, a radiator that is too small, a valve that does not open (stuck shut, a failed
actuator), a sensor in a cold or draughty spot. The plugin's decision does not change.

When you have fixed the cause, open the repair and confirm: the plugin counts the zone's time again
from zero. The repair also goes by itself an hour after the share has fallen, and at once when you
turn off the zone's switch: such a zone is not judged for this.

<a id="state-diagram"></a>

## 8. State diagram of control

The diagram shows who decides about the boiler and what moves the decision from one to the other.

```mermaid
stateDiagram-v2
    state "VT's own thresholds decide" as Thresholds
    state "The plugin decides" as Plugin {
        state "No heat" as Idle
        state "Heat" as Heat
        [*] --> Idle
        Idle --> Heat: the votes of open zones reach the start level, or their power does
        Heat --> Idle: no open zone asks, or no zone can be read
    }

    [*] --> Thresholds
    Thresholds --> Plugin: VT asks the plugin and it has a fresh answer
    Plugin --> Thresholds: the last good check is older than 2 minutes
    Plugin --> Thresholds: the plugin is disabled, removed or reloaded
```

Notes on the diagram:

- With another plugin in its place, or a VT that cannot ask, the thresholds decide all the time.
- After a break of more than 2 minutes the plugin answers again once its checks have worked for
  3 minutes in a row. The first check after a start answers at once.
- "Heat" and "No heat" are the plugin's answer, not the flame: VT sends the command, and the
  boiler's own controls may hold it back.

<a id="entities"></a>

## 9. Entities

The plugin makes one device, with the plugin's name. Its sensors are written after each check, so
they are unavailable until the first check and after the plugin stops. The heat call and the
sensors only show; none of them is a command. The switches are the only entities you can change.
When the plugin's last check failed, its answer stands for 2 minutes at most. The heat call's
"Why" shows "The plugin's last check failed", the agreement shows "Not compared", and the zone
request sensors are unknown with every attribute empty. The switches stay available.

The ids below are what Home Assistant would generate from the English names for a plugin entry
and a zone called "Zone A". Check the ids in your own Home Assistant.

**Heat call** (`binary_sensor.zone_boiler_demand_heat_call`). The plugin's answer to VT:
"Heat" or "No heat". It shows unknown when the plugin has no answer it can trust, and VT's
thresholds decide then. It is what VT gets when it asks, not a signal for your automations to switch
the boiler by. While "Control" says that VT cannot ask the plugin, or that another plugin decides, it
shows only what the plugin would answer. The attributes say why:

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
- "Sum of the zones' votes" and "Power criterion" ("On", "Off", "Not used").
- The zones: "Zones asking (open)" with the rule and the vote of each, "Zones asking but not
  open", "Zones asking that may not call alone now", "Zones not readable" and "Zones counted".

**Agreement with Versatile Thermostat's rule**
(`sensor.zone_boiler_demand_agreement_with_versatile_thermostat_s_rule`). The plugin's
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

- VT acts at its zones' cycle ends. A few minutes at each change
  are therefore timing, not a wrong decision. Read the minutes together with the number of times:
  many short spells with few minutes each are timing; few long spells are real differences.
- A zone switched off with its switch makes the first counter grow where VT's thresholds still
  count it.
- A restart of Home Assistant or of the plugin keeps the totals. A crash or a power cut may lose
  the last 10 minutes of them. VT's activation delay is not counted.

**One request sensor per zone** (`sensor.zone_boiler_demand_zone_a_request`), named "Zone A
request". Its state is "None", "Partial" (half a vote), "Full" (one vote) or "Skipped (off or window open)". It is
unknown while the zone cannot be read. A zone gets its request sensor when VT's central boiler
starts counting it. When VT stops counting the zone, its sensor goes away, and it returns, with
the same id, if the zone is counted again. The attributes say why: "Rule" (which rule made it ask,
including "Very cold: asks until it has warmed up"), "In the boiler call" (for example "Counted",
"Asks, its valve has just opened: counts after a short delay", "Asks, but is closed" or "Asks, but
may not call the boiler alone now…"), "Held back by", "Problem", "May start the boiler alone",
"May call the boiler (its switch)", "Really open", "Demand (%)", "Below its setpoint" with the
"Unit of the shortfall" (°C or °F, as in your Home Assistant), "Waiting since", "Share of time at full demand (%)", "Keeps asking" and "Can never call". The
zone sensors are diagnostic entities. A zone renamed in VT keeps its sensor's name until the
plugin reloads; the entity can also be renamed by hand.

**One switch per zone** (`switch.zone_boiler_demand_zone_a_may_call_the_boiler`), named
"Zone A may call the boiler". It is described in [4.2](#42-the-switch-for-each-zone). It is a
configuration entity, on by default.

**Heat unavailable** (`binary_sensor.zone_boiler_demand_heat_unavailable`). Whether the radiators
get no heat from the boiler. "No heat from the boiler" is the sensor's "on", "Heat available" its "off".
The plugin's own decision does not depend on it.

- It turns off as soon as VT switches the boiler on.
- After VT switches the boiler off, the water still heats for a while. The sensor turns on after the
  minutes you set, 5 by default. If you chose the boiler pump's entity, it turns on once the pump has
  stood still for a minute, or after an hour if the pump never stops. The settings are in
  [12.3](#123-advanced).
- It is unknown while VT does not ask the plugin, or while the boiler's state is not known.
- "Why" gives the reason, for example "The boiler is off, the water still heats" or "The boiler is off
  and the set minutes are over". "The boiler's pump" says "Running", "Stopped", "Cannot be read" or
  "Not chosen". While the pump cannot be read, the minutes count.

A card with the change per day is among the [examples](#13-automation-examples).

### 9.1 "Heat unavailable" and SmartPI

SmartPI, a regulator for VT's thermostats, learns how each room warms up. While the boiler rests, a
valve may be open and the room still gets no heat. The sensor tells SmartPI so. In SmartPI, choose it in
the field **Heating unavailable entity**.

**What SmartPI does while the sensor is on.** It counts the heating power as zero, so it does not learn
from a radiator without heat. It also stops adding up the room's shortfall (its integral), and goes on
holding it for a while after the heat returns. A cooling zone's demand then rises more slowly, so the
zone may ask for the boiler a little later. If it gets too cold, it asks by its temperature as always.

**Calibration may not find its time.** SmartPI puts a calibration off when, at the same hours of one of the
two days before, the sensor was on for more than half an hour in a row or for more than a quarter of the
time. In mild weather a boiler rests that long in most hours. So ask for a calibration at hours when
the boiler usually runs. Taking the sensor out of SmartPI helps only if the sensor is off at that moment,
and only after three days.

**Do not give the sensor to SmartPI if anything besides VT switches the boiler on.** The plugin knows only
VT's commands: the sensor would say "no heat" while the radiators are warm, and SmartPI would learn
wrong.

<a id="data-updates"></a>

## 10. How often data updates

- The plugin checks every zone every **30 s**, and about **5 s** after a thermostat changes or VT
  ends a control cycle.
- A zone's switch is judged **1 s** after it is turned, together with the others turned meanwhile.
- Every entity is written after each check. What the plugin shows in the
  VTherm Dashboard and on its cards is refreshed every **30 s**, the chart every **5 minutes**.
- "Heat unavailable" does not wait for a check: it follows VT's command and the pump at once. SmartPI
  reads it once in each of its cycles.
- An answer is good for **2 minutes**. Without a newer one VT's thresholds decide
  ([6](#6-safety-who-decides-when)).
- A zone's temperature is too old once it passes VT's safety delay for that zone
  ([4.1](#41-when-the-plugin-calls-the-boiler)).

<a id="what-stays-local"></a>

## 11. What stays local

Everything. The plugin talks to no cloud service and sends nothing outside Home Assistant. It keeps
only its settings, the totals of its minute counters and checks, and the last 24 hours for the
dashboard's chart, in Home Assistant's own storage, and its entities go to Home Assistant's recorder like any other. A diagnostics download
removes the zones' names and every entity id before you share it
([14](#14-troubleshooting)).

<a id="options-and-risks"></a>

## 12. Options and risks

Every option has a cautious default. Its form says what it does and what a wrong value risks.

The plugin has one entry for the whole house. Adding it starts with "General" and then shows the
menu; its options show the same menu. At the top the menu lists what the plugin finds in VT: that VT
is found, its central boiler, whether VT asks the plugin, its thresholds and the zones counted.

- **When adding**, go through each part; it returns to the menu once you confirm it. The last line is
  "Configuration incomplete" until every part is confirmed, then "Create". In the options the last
  line is always "Save and finish".
- Nothing is saved before you choose that last line. Closing the window discards the changes.
- The same settings are in the VTherm Dashboard, in the plugin's tab ([4.5](#45-in-the-vtherm-dashboard)).
- Saved settings work at once. Nothing restarts, and a save does not switch the boiler off.
- Only the values you change are stored. The others follow the plugin's defaults.
- Temperatures are in the unit of your Home Assistant, °C or °F.
- The lines the plugin writes in the menu (what it found, what is left to confirm) are in Home
  Assistant's system language.

### 12.1 General

**"Level of detail"**: "Simple" shows the main settings, "Advanced" shows all. It changes only what
you see, never how the plugin decides. If you change advanced settings and go back to "Simple", they
stay active although hidden; the menu then shows "General (some hidden advanced settings are
active)". **"Restore advanced settings to their defaults"** undoes them all, with the power values and
the zones ticked in "Small zones". The boiler pump's entity stays. Risk: the changes you made there are
lost.

### 12.2 When to heat

| Setting | Default | What it does | What a wrong value risks |
|---|---|---|---|
| "How far below its setpoint a zone may be" | 0.2 °C | From this gap the plugin starts counting the time | Too small: the boiler starts often. Too large: a zone stays cool |
| "How long to wait before it calls the boiler" | 5 minutes | A zone may be below this limit for this many minutes, then the boiler starts | Too short: more starts. Too long: the zone waits in the cold |
| "End the zone's request once it is short of its setpoint by less than" (advanced level) | 0.05 °C | Where a zone that asks stops asking; 0 means exactly at the setpoint | Too small: the boiler may run longer. Too large: zones end a little cool |

The first two work together. A zone 2 °C or more below its setpoint waits only 2 minutes. If VT's
window detection misses an open window, the falling temperature makes the zone ask like any cold zone,
so keep VT's window detection on.

**If the boiler starts too often,** you can raise the first value from 0.2 to 0.3 °C, and "Slightly cold
from" in [Advanced](#123-advanced) from 0.15 to 0.25 °C. The rooms will then be cooler, most of all in frost.
In the simulator, with Auto TPI and with SmartPI, the gas used did not differ measurably on average between
the two; with the lower default values one small house used a few percent more in mild weather.

**The thermometer's step matters.** The default values suit thermometers that show steps of 0.1 or
0.2 °C. With steps of 0.5 °C, in frost in the simulator:

- **With Auto TPI, choose setpoints the thermometer can show,** such as 21 or 21.5 °C. At 21.2 °C the
  burner started about 57 times a day, at such setpoints 38. The rooms may then be a little cooler.
- **With SmartPI, a finer thermometer is better.** With steps of 0.5 °C zones were clearly too cold,
  whatever the setpoint.
- **Raising the two limits to 0.3 and 0.25 °C, as above, did not help** with Auto TPI at 21.2 °C: there were
  fewer starts, but the rooms were much cooler.

### 12.3 Advanced

Usually nothing here needs changing. The part is shown at the "Advanced" level and has four pages.
"Back" returns to the main menu.

**"Other reasons to heat"**

| Setting | Default | What it does | What a wrong value risks |
|---|---|---|---|
| "React to the regulator's request", with "Ask from" and "Stop below" | on; 95 %; 30 % | A zone whose regulator wants almost full power asks at once. It stops once it has reached its setpoint and the regulator wants less than "Stop below" | Off: the boiler starts for the zone only after the time in "When to heat", so the zone may be cooler. A low "Ask from": the boiler also starts for zones that are almost warm. A low "Stop below": the boiler heats longer for zones that are already warm. A high one: slow floor heating may be cooler in frost. If yours is, lower this value towards 10 % ([12.5](#125-how-to-choose-stop-below)) |
| "Also count weak, steady heating" and its two limits | off; 30 %; 20 % | A zone that heats weakly but steadily has half a vote | On: the boiler starts more often |
| "Count slightly cold zones" and "Slightly cold from" | on; 0.15 °C | A zone only a little short has half a vote | Off: such a zone has no vote until it is cold by "When to heat" |
| "Power": "Start from" and "Power: stop below" | empty (off) | The boiler also starts when the open, cold zones together need this much power; empty means off | Too low: the boiler starts for small loads. A stop left empty is 70 % of the start ([12.4](#124-how-to-choose-the-power)) |
| "Power": the two limits of when a zone's power counts | 0.1 °C; 0 °C | Leave out the power of zones that are warm | The first at 0: a zone right at its setpoint counts too. The second below 0: a zone counts a little above it |
| "How long a change of power must last" | 3 minutes | Shorter changes of power are ignored | Too short: starts and stops in quick turns. Too long: a slow reaction |
| "Time for the valve to open" | 3 minutes | A zone counts only once its valve has been open, or its relay on, for this long. Shorter breaks of the relay then do not stop it; 0 turns that off | Too short: the boiler starts before the water can flow. Too long: a zone with a relay may never start the boiler ([4.3](#43-slow-valves-thermal-actuators-and-the-opening-threshold)) |
| "How long a change of temperature must last" | 2 minutes | Shorter changes of temperature are ignored | Too short: more starts. Too long: a slow reaction |

**"How many votes start the boiler"**

| Setting | Default | What it does | What a wrong value risks |
|---|---|---|---|
| "Start the boiler from" | 1 vote | The votes the boiler starts from; 1 means one cold zone is enough | **More than 1: a single cold zone may get no heat at all, even a very cold one.** Above 2, not even one from "Small zones" |
| "Keep heating above" | 0 votes | The boiler heats while there are more votes than this; 0 means while any zone that counts asks | More than 0: the boiler stops while a zone still asks |

**"Small zones"**

"Zones with a double vote" are the zones you tick. When the boiler starts only from 2 votes, a ticked
cold zone starts it alone. When it starts from 1 vote, little changes: a ticked zone starts it a
little sooner, already when slightly cold. The tick has no effect while the zone's switch is off
([4.2](#42-the-switch-for-each-zone)). Tick sparingly. Risk: more short runs of the boiler.

**"Heat unavailable sensor"**

These two settings change only the sensor "Heat unavailable" ([9.1](#91-heat-unavailable-and-smartpi)), never
when the boiler heats.

| Setting | Default | What it does | What a wrong value risks |
|---|---|---|---|
| "How many minutes the water still heats after the boiler stops" | 5 minutes | How long after VT switches the boiler off the sensor waits before it says "no heat"; 0 to 60 | Too few: SmartPI is told "no heat" while the water still heats, and learns wrong. Too many: SmartPI learns from radiators that have already lost their heat, as without the sensor |
| "The boiler pump's entity (optional)" | empty | The pump decides instead of the minutes: the heat ends when the pump stops. A binary sensor, a toggle helper or a switch that is on whenever the pump runs | An entity that is not on whenever the pump runs: the sensor changes at the wrong time |

### 12.4 How to choose the power

**The advice: leave "Start from" empty.** A cold zone starts the boiler by its vote anyway. In the
simulator no value brought a repeatable gain: not in the boiler's starts, nor in gas, nor in the
temperature of the zones. Tried were 500, 1000 and 2000 W, and 50, 65 and 100 % of the largest zone's
power, nearly always with the limits of a cold and a slightly cold zone at 0.2 and 0.15 °C.

With a value the boiler may start a little sooner, when several zones are only slightly short of heat
but together can take enough of it. If you want to try:

1. **Enter each zone's power in VT,** in the thermostat's field "Device power". For a radiator take it
   from the maker's data sheet; a zone with two radiators has the sum of both. For underfloor heating
   multiply the floor's area by its watts per square metre from the design. A zone without power, or
   whose regulator does not work in percent, adds nothing.
2. **Use the same water temperature for every zone.** The data sheet usually gives the power with water
   at 75/65 °C and the room at 20 °C. With water at 55/45 °C a radiator gives about half of it.
3. **Enter about 65 % of the largest zone's power as "Start from".** For a largest zone of 1500 W that is
   about 1000 W. A share suits any house better than a fixed number of watts. Leave "Power: stop below"
   empty: it is then 70 % of the start.
4. **Watch it for a few cold days.** Once a value is set, the chart "The last hours" in the dashboard
   ([4.5](#45-in-the-vtherm-dashboard)) shows the zones' power with the start and the stop marked.
   Without the dashboard, look at the heat call's attributes "Why" and "Power criterion" ([9](#9-entities)).

| What you see | What it means | What to do |
|---|---|---|
| The boiler often starts for one small zone, with "The power criterion" as the reason, and soon stops | The value is too low: it may add starts | Raise it, or leave the field empty |
| The power never reaches the start, and "Power criterion" stays "Off" | The value is too high. It does no harm: cold zones start the boiler by their votes | Lower it, or leave the field empty |
| The power stays at zero although zones are cold and open | The zones have no power in VT, or their regulators do not work in percent | Enter the power in VT |

**An example.** The largest zone has 1500 W, so "Start from" is 1000 W and the stop 700 W. All three
zones are open:

| Zone | Power in VT | How hard it heats | Short of its setpoint | Adds |
|---|---|---|---|---|
| Living room | 1500 W | 40 % | 0.2 °C | 600 W |
| Kitchen | 1200 W | 40 % | 0.2 °C | 480 W |
| Bedroom | 1000 W | 25 % | 0 °C | nothing: it has not been too cold |

Together that is 1080 W. If it stays at 1000 W or more for 3 minutes, the boiler starts, although by
default neither zone is cold enough to ask yet. The living room alone would add 600 W, and the boiler
would wait for a zone's vote.

### 12.5 How to choose "Stop below"

A zone that asks because of its regulator stops once it has reached its setpoint and the regulator
wants less than this value, 30 % by default. A low value lets the boiler heat longer, and with Auto
TPI it starts more often. A high value ends the request sooner, and in frost the rooms are a little
cooler. The default lies between the two.

**A zone on a relay with a 5-minute cycle:** when it asks alone, the boiler stops earlier, at a demand of
about 40 % (with 3 minutes for the valve to open). Its breaks are then too long for it to count as open.
The zone goes on asking, and the heat call says that no zone is open for long enough. A value below
40 % changes nothing there; a longer cycle in VT helps
([4.3](#43-slow-valves-thermal-actuators-and-the-opening-threshold)).

These are results of the simulator, not measurements in a real home.

**The burner's starts in a day, and the hours the boiler is called:**

| Regulator and weather | 10 % | **30 % (default)** | 50 % |
|---|---|---|---|
| Auto TPI, frost | 57; 13.9 h | **37; 10.8 h** | 35; 10.6 h |
| Auto TPI, mild | 24; 5.8 h | **22; 5.1 h** | 20; 4.8 h |
| SmartPI, frost | 40; 11.4 h | **39; 11.3 h** | 38; 10.7 h |
| SmartPI, mild | 30; 7.0 h | **28; 6.5 h** | 30; 7.1 h |

**How much of the day (from 10:00 to 22:00) a zone is 0.3 °C or more too cold:**

| Regulator and weather | 10 % | **30 % (default)** | 50 % |
|---|---|---|---|
| Auto TPI, frost | 1.0 % | **1.3 %** | 1.4 % |
| Auto TPI, mild | 0.1 % | **0.1 %** | 0.1 % |
| SmartPI, frost | 0.7 % | **1.0 %** | 1.2 % |
| SmartPI, mild | 0.1 % | **0.1 %** | 0.2 % |
| Only the floor heating on a relay, Auto TPI, frost | 4.2 % | **10.1 %** | 15.2 % |
| Only the floor heating on a relay, SmartPI, frost | 7.9 % | **11.6 %** | 13.2 % |

**When to change it:**

- **Towards 10 %,** if slow floor heating is too cool in frost. The burner then starts more often,
  above all with Auto TPI.
- **Towards 50 %,** if the boiler starts too often with Auto TPI: about 2 starts a day fewer. With SmartPI
  it changes nothing worth having.

The numbers hold for the default limits: a zone asks from 0.2 °C below its setpoint, a slightly cold
one from 0.15 °C, and the regulator from 95 %. With other limits they may differ. With the limits at
0.3 and 0.25 °C, Auto TPI in frost gave 2.7, 5.0 and 5.8 % of the day instead of 1.0, 1.3 and 1.4 %,
with as many starts. So if you raise those limits, choose a value nearer to 10 %.

Except in the two rows for the floor heating, the numbers are averages over all zones of five
made-up houses for Auto TPI and four for SmartPI, five days each: frost is -8 °C on average, mild
weather 7 °C. The two rows are one small
floor in one of these houses. The thermometers showed steps of 0.1 °C. Each
house was run once for each value, so small differences may be chance. The gas used differs by less
than 1 %.

**Two other settings, tried in the same way** (with "Stop below" at 50 %):

- **"How long to wait before it calls the boiler":** with 10 minutes instead of 5, zones
  in frost were 0.3 °C or more too cold for 2.4 % of the day instead of 1.4 % (Auto TPI) and 2.2 %
  instead of 1.2 % (SmartPI). The boiler started about as often.
- **"Ask from":** 70, 80 and 95 % gave nearly the same result with Auto TPI.

<a id="automation-examples"></a>

## 13. Automation examples

### 13.1 A guest room that calls only while guests are in

Zone A is a guest room that should call the boiler only while guests are in. A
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
          entity_id: switch.zone_boiler_demand_zone_a_may_call_the_boiler
  - alias: Zone A may not call the boiler when guests are away
    triggers:
      - trigger: state
        entity_id: input_boolean.guests
        to: "off"
    actions:
      - action: switch.turn_off
        target:
          entity_id: switch.zone_boiler_demand_zone_a_may_call_the_boiler
```

To hand over from Zone A to Zone B, call both services one right after the other in one script
(Zone A off, Zone B on): the plugin judges the two changes together, one second after the first.

### 13.2 A card with what the plugin changed

The minute counters feed Home Assistant's long-term statistics. This card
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
  - sensor.zone_boiler_demand_vt_s_rule_said_heat_the_plugin_did_not
  - sensor.zone_boiler_demand_the_plugin_said_heat_vt_s_rule_did_not
```

<a id="troubleshooting"></a>

## 14. Troubleshooting

- **The boiler does not follow the plugin.** Look at the heat call's attribute "Control"
  ([9](#9-entities)). "This Versatile Thermostat cannot ask the plugin" means that VT's own
  thresholds decide, exactly as without the plugin. Update VT to 13.1.0 or newer and
  restart Home Assistant: the plugin then decides at once. If yours is new enough, it
  refused the plugin: look in the log. "Another plugin decides in Versatile Thermostat": keep one of
  them.
- **The heat call says "Heat" and the boiler stays off.** VT sends the command after its activation
  delay. After that, look in VT's log, at the command and at the keep-alive
  ([5](#5-the-link-with-versatile-thermostat)).
- **A cold zone does not start the boiler.** Its sensor "Zone … request" says why: "Rule" names what
  it waits for, "In the boiler call" whether it counts. "Asks, but is closed": see
  [slow valves](#43-slow-valves-thermal-actuators-and-the-opening-threshold). Check its switch
  too ([4.2](#42-the-switch-for-each-zone)).
- **The boiler starts for one small zone.** Any zone may do so after its wait. Turn off its switch
  "… may call the boiler", or untick it from VT's central boiler if it should never start it.
- **The plugin does not list a zone.** Tick the central boiler in that thermostat, in VT.
- **Power never starts the boiler.** Enter the zones' power in VT, or lower the start value
  ([12.4](#124-how-to-choose-the-power)).
- **A card is missing from the list, or shows an error.** Refresh the page in the browser. If that does
  not help, check that the plugin is enabled ([4.6](#46-cards-on-your-own-dashboard)).
- **A repair is open.** [Repairs](#7-repairs) says what each means and what to do.
- **Logs.** Debug logging:

  ```yaml
  logger:
    logs:
      custom_components.vtherm_zone_boiler_demand: debug
  ```

### 14.1 Diagnostics

On the integration's page, "Download diagnostics" gives a file for a bug report. It holds the
versions of the plugin, Home Assistant and VT, the plugin's settings, its last check in full, what
VT gets from the plugin and whether VT follows, the stored minute totals and the state of its
repairs. It removes the zones' names (they may name people) and every entity id. VT's entry ids
stay: they are random, and let a maintainer match them to VT's own diagnostics.

<a id="known-limitations"></a>

## 15. Known limitations

- With every temperature sensor silent for longer than VT's safety delay, there is no heat; mind frost.
- A VT safety delay shorter than the gaps between a sensor's readings can keep its zone from asking.
- Cooling is not controlled: in "cool only" the plugin says no heat.
- The plugin does not see a boiler that fails to follow VT's command.
- A zone renamed in VT keeps its sensor's name until the plugin reloads. You may rename the entity
  by hand.
- The menu's generated lines (the check list and what is left to confirm) follow Home Assistant's
  system language, not your user's.
- The chart starts empty, and a crash or a power cut leaves a gap in it.
- Each reload of the plugin restarts the repairs' waiting time.
- "Heat unavailable" follows VT's last command, not the boiler. It does not see a boiler in lockout, one
  that does not obey, or one that heats the hot water. A command VT could not send is noticed only at
  VT's next question, about two minutes later, for a start after VT's activation delay as well.
- It is one sensor for the whole house: a zone whose own valve is closed is not seen.
- Its count may start again after a restart, a reload of the plugin or a save of VT's central
  configuration.
- A pump that runs for hot water around the moment the heating stops looks like the heating's own pump,
  for an hour at most.
- If you rename the pump's entity, choose it again in the options. Until then the minutes count and the
  sensor says that the pump cannot be read. There is no repair for it.

<a id="removal"></a>

## 16. Removal

**Disabling the plugin is the off switch.** At that moment VT's thresholds decide, so check them
first ([6](#6-safety-who-decides-when)). Remove the integration on its page in Home Assistant. Its
device and entities go with it. VT keeps working on its own thresholds, as it did before you
installed the plugin.

[vt]: https://github.com/jmcollin78/versatile_thermostat
