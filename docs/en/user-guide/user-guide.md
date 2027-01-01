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
  the boiler. As long as 13.1 is only a pre-release, it is offered only once you choose **Include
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
- **The power threshold** is what zones by power need ([12.5](#125-how-to-choose-a-limit) says
  which value). Set it in VT's entity "Power activation threshold", not in VT's settings pages. VT
  starts with 0, which is off.
- **The zones** are the thermostats that heat from the boiler. Tick the central boiler in each of
  them, in VT. Those thermostats are the plugin's zones.
- **A zone that should never start the boiler**, also when the plugin does not work, is unticked
  from the central boiler in VT. A zone that only may not call the boiler alone is a different
  thing: it can still help other zones to start it ([4.2](#42-the-settings-of-each-zone)).
- **The zones' power.** Enter **Device power** in every thermostat in VT. Without it a zone by power
  never starts the boiler. The value 1 that VT enters itself does not count; for 1 kW enter 1000 W.
  A repair names the zones without a power ([12.4](#124-the-power-of-a-zone)).
- **Activation delay** of the central boiler is the time your slowest valve needs to open, never 0
  ([4.3](#43-slow-valves-thermal-actuators-and-the-opening-threshold)).
- **The safety delay** in VT's advanced settings is set. It says how old a zone's temperature may be
  before nobody trusts it, and the plugin uses the same limit. See
  [the settings of each zone](#42-the-settings-of-each-zone).
- **A temperature sensor that repeats the same value** looks old after that delay, and its zone
  no longer counts. Give the thermostat its sensor's "last seen" entity in VT.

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
   in the menu on the plugin's page. While there is no other release, do this first: without it the
   installation stops with an error.
3. Restart Home Assistant.

**By hand:** download `vtherm_zone_boiler_demand.zip` from a release. Unpack it into
`custom_components/vtherm_zone_boiler_demand/` in your Home Assistant configuration folder, then
restart Home Assistant. Updates are then up to you.

Only one entry of the plugin can exist: it serves the whole house. After the restart, follow the
[quick start](#3-quick-start). **When you choose "Create", the plugin decides about the boiler at
once**, so check VT's thresholds first: they are the fall-back.

**Updating from the second beta.** The settings start from the defaults, except the minutes the
water still heats and the boiler pump's entity. **Right after the update no zone has a way of
calling, so the boiler is not called and VT's thresholds do not take over. Open the plugin's options at
once, choose the way for every zone under "Zones", and end with "Save and finish":** without it nothing
is saved. A zone by power also needs VT's power threshold
([4.1](#41-when-the-plugin-calls-the-boiler)). Every zone may call alone again; set that anew where a switch was
off. There are no switches any more: those of the second beta stay "unavailable". Delete them by
hand and take them out of your automations.

**Later updates** keep each zone's way of calling. Zones by power need "Device power", and VT's power
threshold or an "Alone from"; a repair says what is missing.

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

1. **Prepare VT's central boiler:** its two commands, at least one of its thresholds on, and its
   tick in every thermostat that heats from the boiler ([Prerequisites](#1-prerequisites)). For zones
   that are to call by power, set the power threshold.
2. **Enter the power of every zone:** "Device power" in each thermostat.
3. **Set the boiler's "Activation delay"** to the time your slowest valve needs to open; many need about
   3 minutes. Do not leave it empty or at 0, or the pump may push against shut valves.
4. **Lengthen the relays' cycle.** Every thermostat on a relay that calls the boiler needs a cycle of
   30 minutes in Versatile Thermostat, with radiators as with floors.
5. **Add the plugin.** Settings → Devices & services → Add integration → **Zone Boiler Demand for
   Versatile Thermostat**. The menu lists at its top what the plugin finds in VT. Open "Home" and
   confirm it. Open "Zones" and choose for each zone its "Way of calling"
   ([12.3](#123-which-way-for-which-zone)); several zones can be set at once ([12.2](#122-zones)).
   Then choose "Create". From that moment the plugin decides about the boiler.
6. **Look at the heat call.** Its attribute "Control" says whether VT follows the plugin, and "Why"
   gives the reason for the answer ([Entities](#9-entities)). Look in Repairs too: what is missing
   is named there.
7. **After a week or two, look at the counters.** They show how long the plugin's answer and VT's own
   rule differed ([13.2](#132-a-card-with-what-the-plugin-changed)).

After every start of the plugin or of Home Assistant there is no heat for the time of the activation
delay.

<a id="how-it-works"></a>

## 4. How it works

The plugin watches your house zone by zone. A zone is one [Versatile Thermostat][vt] (VT)
thermostat that VT's central boiler counts.

The plugin is not a regulator. TPI, Auto TPI or SmartPI stays chosen in Versatile Thermostat; the
plugin only decides about the boiler.

**The plugin decides, VT sends the commands.** The answer is "heat" or "no heat". VT asks for it and
switches the boiler; the plugin never does. To stop the plugin, disable it or remove it
([Safety](#6-safety-who-decides-when)).

What stays with others:

- **Windows** are VT's. Where VT's window detection turns a zone off, the plugin counts it as
  skipped. Where VT only lowers the setpoint, the zone stays in use.
- **Boiler timers** (minimum burn time, rest time, delay before stopping) belong to the
  boiler or to what controls it. The plugin has none.
- **Heat between zones** is the zones' own regulators' work (VT's TPI, SmartPI, and so on). The
  plugin does not change how a zone regulates; it only reads how much a zone asks.
- **Pumps, heating circuits and valves** are not touched. Two thermostats in one room are two
  zones. One thermostat with two radiators is one zone.

### 4.1 When the plugin calls the boiler

For each zone you choose a way of calling: **by temperature** or **by power**
([12.3](#123-which-way-for-which-zone)). The boiler starts when the zones of one way are enough. The
two ways are never added. Until you choose, a zone does not call the boiler, and a repair names it.

**By temperature.** What counts is how far the zone is below its setpoint. A zone of middle power (the
median of your zones) starts the boiler alone at 0.1 °C too cold, one twice as strong at 0.05 °C, one
half as strong at 0.2 °C. Several zones need less each: two middle zones 0.05 °C too cold start it
together. A limit you enter for a zone replaces the automatic one. Less than 0.05 °C too cold counts as nothing
(0.1 °C with the end set to 0).

![By temperature: the living room, short by the whole limit, starts the boiler; the bedroom and the kitchen, half a limit each, start it together; the bedroom alone, half a limit, waits. By power with a threshold of 1500 W: the living room, 1600 W, starts it; the bedroom, 800 W, and the kitchen, 700 W, start it together; the bedroom, 600 W, and the study, 300 W, wait.](../../../custom_components/vtherm_zone_boiler_demand/frontend/start-en.svg)

**By power.** A zone asks for watts: its "Device power" times what its regulator asks for. The boiler
starts when the open zones together ask for at least the **power threshold** of VT's central boiler,
set in VT only. With 350 W:

| Which zones ask | For how much | The boiler |
|---|---|---|
| The living room | 350 W | starts |
| The bathroom, its whole 300 W | 300 W | waits |
| The living room and the bathroom | 140 W and 210 W, together 350 W | starts |

For each zone you choose "When this zone starts the boiler":

- **together with other zones:** its watts add to theirs. A zone that reaches the threshold by itself
  starts the boiler.
- **also alone, from a given power:** when it asks for at least "Alone from", it starts the boiler by
  itself. Below that, its watts add to the others'. The bathroom above never reaches 350 W by
  itself: give it, for example, 200 W.
- **never alone, only helps others.**

A zone without "Device power" in VT asks for 0 W: it never starts the boiler by power, not even with
"Alone from". With the threshold at 0, only a zone with "Alone from" starts it. While the threshold
cannot be read, the last one read counts. Repairs say what is missing ([7](#7-repairs)). VT has this
threshold without the plugin too, but it also adds what a zone asks for while its valve is shut.

**A zone that may not call alone** adds at most as much as the other zones of its own way together.

**When a zone counts.** It wants heat and VT reports its valve or relay open. It wants heat from a valve
opening of 1 % or a relay request above 0; a thermostat that gives neither, when VT reports it heating. A
valve open without a request (a bypass, a hand) does not count. By power every request of a zone that
counts adds its watts, however small. A zone that is off, has its window open, is cooling, or whose
thermometer is silent does not count ([4.2](#42-the-settings-of-each-zone)).

**The wait**, by temperature only. "How long the shortage must last" is 0 minutes by default: the call
begins at once. With more, the zones must be enough for that long, with the valve open. A break of 2
minutes or more begins the time anew, except the pause of a relay that made the start and the 2
minutes after it. By power the call begins at once. A start is taken back when neither way has enough
before the boiler has run. By power the call is then taken back only under the level where it would end.
So a sum that wavers at the threshold does not take it back.

**Who is in the call.** Every open zone that needs heat when the call begins. Others join while the
valve of a zone that called is open, or while one way has enough. A zone "called" when it had enough
to start the boiler alone, and may do so. A zone by power lets others join only while the zones by power
hold the call.

**When it stops.** The call is one for the house: once the boiler runs, it goes on while either way
holds it.

- **By temperature** each zone in the call holds it until it has had enough: 0.1 °C above the
  setpoint, or its regulator has shut the valve.
- **By power** the open zones hold it together, until they ask for less than the power threshold minus the
  **hysteresis** ([12.1](#121-home)). With a threshold of 350 W and a hysteresis of 50 W the boiler
  starts at 350 W and the call ends under 300 W. To hold a call the sum must first reach the
  threshold, and again each time it has been under the end.
- A zone "also alone, from a given power" holds the call once it has asked for that much, until it asks
  for less than that power minus the hysteresis or its valve shuts.
- By power only zones with an open valve count, at the end as at the start. A relay in its pause adds no
  watts and holds no call: see "A relay's pause" below.
- A zone by power in a call that the zones by power do not hold is heated with the others. It does not
  hold the call, lets no other zone join and does not keep the boiler burning.

- A zone is also done when for 2 minutes its regulator has asked for nothing or it could not be read,
  when its thermometer is silent, or when it is switched off.
- By temperature, a zone that joined heats to its own end too, even when the zones are no longer
  enough by then.
- A zone that may not call the boiler alone keeps the call while the valve of another zone in the call is
  open (not of one by power that is only heated with the others). After that its setting decides
  ([12.2](#122-zones)). By power this holds only while the zones by power still hold the call, and in
  their sum a zone set to "never" counts for at most as much as the others together.

**Heat only through an open valve.** A burn begins only through the open valve of a zone the call is for,
and goes on while such a valve has been open long enough. While a zone that may call alone is in the call,
the open valve of any other such zone carries it too, in a warm room as well. With all these valves shut
the boiler stops at once.

**A relay's pause.** Once a relay has been on long enough, the boiler burns through a pause shorter than the
**Activation delay**: the valve has no time to shut and counts as open. In a longer pause:

- **By temperature** the call goes on. The boiler burns if a valve that may carry the burn is open.
  Otherwise it stands still, and goes on once the relay is on again and the delay is over, without the
  zones having to be enough anew.
- **By power** the zone's watts do not count until its relay is on again. The call goes on while the other
  open zones ask for enough, or another zone holds it. Otherwise it ends, and the next one has to reach
  the start again.

### 4.2 The settings of each zone

Each zone VT's central boiler counts has its own settings on the page "Zones": its way of calling,
whether and from when it may call the boiler alone, and whether the boiler heats on for it when the
others are done. [12.2](#122-zones) explains each, and how to set the way of calling of several zones at
once. Zones are added and removed only in VT.

- **A zone that may not call the boiler alone gets no heat when only it is cold, not even in frost.**
  It only helps other zones of the same way to start the boiler. Two such zones of one way together may
  still start it.
- **The settings stay** when the zone is unticked and ticked again in VT.
- **They do nothing while VT's thresholds decide** (an older VT, a disabled plugin).

**Old temperatures.** A zone whose temperature is older than VT's safety delay for it has no say, in
either way, until a new reading comes. Where VT has no safety delay, the plugin uses 60 minutes and says
so in a repair. A long delay means that a dead sensor is trusted for longer. A delay shorter than the
gaps between a sensor's readings can leave its zone without heat; 60 minutes suits most sensors.

### 4.3 Slow valves (thermal actuators) and the opening threshold

First the water's way, then the boiler. Set the boiler's **Activation delay** in Versatile Thermostat
to the time your slowest valve needs to open; many need about 3 minutes. Do not leave it empty or at
0, or the pump may push against shut valves.

The plugin has no delay of its own, it relies on this one:

- VT counts the delay before each start of the boiler.
- Meanwhile the plugin watches that one valve stays open all that time. If it shuts, the start is
  dropped and the delay begins anew. A valve that has only begun to open does not take over.
- It is one number for the home. It has to fit the slowest valve, and every start waits for it.
- A field left empty counts as 0 in VT. With 0, nothing waits for the valve. A repair says so.
- Ignore that repair only where the valves open at once and no relay calls the boiler.

**Relays.** Every thermostat on a relay that calls the boiler needs a cycle of 30 minutes in Versatile
Thermostat, with radiators as with floors. With a short cycle:

- **The relay must be on for longer than the delay,** or the zone never starts the boiler, alone or
  with others. With a delay of 180 seconds the relay must be on for 3 minutes of a
  5-minute cycle, but only a tenth of a 30-minute one. The zone's page shows its figure.
- **Two floors whose "on" phases never meet do not add up.**
- **An "off" phase as long as the delay or longer stops the boiler in every cycle,** unless a valve in
  another room is open and, by power, the open zones still ask for enough. With VT's own values (delay 0, a cycle of 5 minutes) that is up to 12 starts
  an hour.
- **With several relays in one thermostat,** VT tells only that one of them is on, not which. An
  actuator may not have opened yet.

The price of going on through a pause, by temperature: while a floor that called takes its pause, the boiler
heats what is open, warm rooms too, for as long as the floor is short of heat.

**Which cycle to set in VT.** Each VT thermostat has a cycle of its own, 5 minutes by default:

| Heating in the zone | Cycle in VT | Why |
|---|---|---|
| Underfloor or other slow heating on a relay | 30 minutes | Longer "on" phases than the delay; slow heating evens the breaks out |
| Radiators on a relay or on thermal actuators on a relay | 30 minutes | The valve has time to open in each cycle |
| Radiators with a head that opens gradually by itself | 5 minutes, the default | There is no relay and no breaks |

If a zone asks for heat and is never open long enough, check VT's opening threshold for its valve
too. A repair names the zone.

**The plugin sees what VT reports, never the water:** a relay's state, the opening VT has set, a head
that says it heats. A stuck or slow valve looks open, and one valve a little open is enough for a
start. A valve that shuts in the last 5 seconds of VT's delay is seen only after the start. Not
covered either: a pump run by hot water, frost protection or a hand, VT's thresholds while the plugin
gives no answer, and the pump's overrun after the last valve has shut.

A relay that is not loaded yet when Home Assistant starts reads as closed. A valve or an underlying
climate that is not loaded yet reads as unknown, and its zone does not count until VT reports it. A
zone whose radiator heads are all switched off counts as closed, whatever their valves report; while it
needs heat, its tile says that the head is switched off. One thermostat with two heads, one of them switched off by hand
with its valve left open, may count as open.

### 4.4 After a restart

Nothing is remembered: only fresh readings count, and a call begins anew. Each zone counts as soon as
it reports fresh data, without waiting for the others. After every start of the plugin or of Home
Assistant a burning boiler is stopped once, and there is no heat for the activation delay. Until VT
has asked the plugin for the first time, the reason may read "Zones need heat, but the way for the water is
not ready yet", though valves are open. The sensor "Heat unavailable" ([9.1](#91-heat-unavailable-and-smartpi))
counts its minutes from the start again, and may be unknown until VT asks the plugin.

### 4.5 In the VTherm Dashboard

If you use the VTherm Dashboard (version 0.5.2 or newer, below 1.0), the plugin adds its tiles and a
tab of its own to it. The dashboard is optional: the heating never depends on it. The tiles and
the page "Overview" only show; the page "Settings" changes the plugin's settings.

**On the dashboard's Overview**

- **The house tile** says whether heat is needed and why; whether the boiler is on, off or not ready, and
  how long its start may take. A gauge for each way in use shows how near the boiler is to starting, by
  power in watts, and always where it starts, also while the boiler runs. By power it says too where it
  stops: "starts at 350 W, stops under 300 W". Where a zone starts the boiler at fewer watts of its own,
  it says "starts at 350 W together". Once the boiler has run, it says only the start in a call that the
  zones by power do not hold together, and "held together down to 300 W" where another zone holds the call
  too. The lines under the gauges then say how long the call goes on: for the zones by power together, for
  each zone that holds it with watts of its own, and by temperature how much is left for each zone. A
  small chart shows the last 6 hours. Below stand the zones by name: those that count, those that need
  heat but do not count, those that cannot be read and those without a way of calling. The link "More on
  the page “Overview”" leads to the reasons. The plugin's open repairs stand at its top, each a link to
  Repairs.
- **The tile "Zones"** takes the place of the dashboard's "Thermostats" tile. It counts the zones that
  need heat and count, those that do not count, and those that are off or unavailable. Under them it
  lists alerts: a zone in safety mode, a heating failure, equipment that is unavailable. Selecting an
  alert opens the thermostat.

**On each thermostat** one tile says what this zone does: its way of calling, how far it is below its
setpoint or how many watts it asks for, where it or its zones together start the boiler, and how much
is left before it has had enough (by power: under how many watts the call ends, for the zones together
or for its own watts).

While "Why" says that the entity chosen in the settings holds the heating off, neither the tiles nor the
tab say how long the call goes on. The gauges then show only what the zones need to start the boiler, and
the tile on each thermostat names the hold too.

**The tab "Zone Boiler Demand"** has two pages. "Overview" shows:

- **Now**: the answer and why.
- **How near the boiler is to starting**: the gauges, one for each way in use. The thick line in the
  middle marks where the boiler starts, by power a thin one beside it where it stops. The arc goes to
  twice the start; with more it is full, and by power the number says how much. Once the boiler has run,
  the heading is "How long the call goes on".
- **The last hours**: a chart of how near a start was, of each zone and of the plugin's call to the
  boiler. Choose the last 1, 6 or 24 hours; it opens with 6. A shorter record begins where the data
  begin. Beside each row stands its last state with the time it was read; the chart is read again
  every 5 minutes. Each way in use has its own line. One thick line, "the boiler starts", shows where
  the start is, and a thin one under it, "the boiler stops", where the zones by power together end a call,
  with the threshold and the hysteresis of that time. Without a hysteresis there is one line with both
  names, and with one equal to the threshold or more there is no thin line. The call goes on longer while
  a zone by temperature holds it too, or a zone with its own watts; the name is then "stops by power" or
  "held together to here". The chart shows the call, not the flame.
- **Zones**: whether each needs heat and why, its temperature, its setpoint and how much is missing.
  A temperature older than VT's safety delay for the zone is left out, also for a zone that is off.

"Settings" holds the same settings as the plugin's options ([12](#12-options-and-risks)), for
administrators only. "Many zones at once" ([12.2](#122-zones)) is only in the plugin's options. Each page
has its own "Save" and works at once. If a value cannot be used, nothing is saved and the page says why.
If the settings were changed elsewhere in the meantime, nothing is saved either: the page reads them
again and lists what you had typed. The entity that holds the heating off and the boiler pump's entity
are only shown there, each only once it is chosen; change them in the plugin's options.

The tiles **replace** VT's three boiler tiles (the boiler, the boiler's power, and the thermostat's
boiler tile) while the plugin is set up. While VT's thresholds decide, the house tile says so and
names them. VT's tiles come back when the plugin is removed and the page is loaded again.

### 4.6 Cards on your own dashboard

The plugin also gives three cards for any dashboard of yours in Home Assistant. They do not need the
VTherm Dashboard. They only show, and every user may see them.

| Card | What it shows | Its settings |
|---|---|---|
| Zone Boiler Demand: boiler | whether the plugin calls the boiler and why, how near it is, the names of the zones that count, the plugin's open repairs | title |
| Zone Boiler Demand: chart | how near a start was, each zone and the call to the boiler, as on the page "Overview" | title; "Hours shown when the card opens": 1, 6 (the default) or 24 |
| Zone Boiler Demand: zones | whether each zone needs heat and why, its temperature and its setpoint | title; "Hide zones that are off", off by default |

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

### 4.7 AI assistants (MCP)

The plugin gives AI assistants four tools. With them you can ask in your own words, for example "Why
is the boiler running?", "Which zone keeps it on?", "How often did the house call it last night?" or
"How is the plugin set up?". The tools are for:

- Home Assistant's own voice assistant, when it uses a language model and that model's settings let it
  use this set of tools;
- any AI app connected to Home Assistant through the integration "Model Context Protocol" (Home
  Assistant's MCP server).

Home Assistant calls this set of tools "Assist" or, in newer versions, "Device control".

| Tool | What it answers |
|---|---|
| Boiler demand status | whether the plugin calls the boiler and why, how near each way is to a start, VT's power threshold, where the call ends by power, for which zones it still lasts, what VT does with it, "Heat unavailable", the open repairs |
| Zones and the boiler | each zone's way of calling, what it lacks or asks for, its own limit, what holds it back, its temperature, setpoint and power |
| Boiler demand history | when the plugin called the boiler over the last 24 hours and which zones needed heat |
| Boiler demand settings | the settings of the home and of each zone, their defaults and which of the home's you changed |

The tools only read. Nothing can be changed through them, and they do not read the boiler itself.

**How to turn them on.** They are off until you expose one of the plugin's entities:

1. Open Settings → Voice assistants → Expose.
2. Choose "Expose entities", tick one of the plugin's entities, for example "Heat call", and expose it
   to Assist.

Home Assistant does not expose any of the plugin's entities by itself. If you exposed one earlier,
the tools are on as soon as you update. **To turn them off,** stop exposing all of the plugin's
entities.

**What is told, and what is not:**

- **Only what you expose.** A zone is named, with its figures and settings, only when its thermostat
  is exposed too. The other zones are only counted. Home Assistant exposes thermostats by itself while
  "Expose new entities" is on; turning that off does not take back those already exposed. To keep a
  room out of the answers, stop exposing its thermostat. This holds for the plugin's tools. Another
  set of tools, "Home Assistant", reads everything whatever you expose; only administrators get it,
  and the MCP server offers it too unless you choose otherwise in its settings.
- **The pump.** The answer names the chosen pump only when its entity is exposed; otherwise it says
  that one is set. Home Assistant exposes switches by itself too, and an assistant can turn an exposed
  pump switch on and off. If you do not want that, stop exposing it.
- **The entity that holds the heating off** is named only when it is exposed too; otherwise the answer
  says that one is set. An assistant can turn an exposed switch or helper on and off. If you do not want
  that, stop exposing it.
- **A zone without a way of calling** is told as "Not chosen".
- **No old figures.** When the plugin's answer is too old, or the house could not be judged, the tools
  give no figure of the zones together or of the call.

**One exposed entity opens all four tools,** the settings too. Every user and app that may use the
assistant gets them, not only administrators.

**Privacy.** What a tool answers goes to the AI provider you chose. It can show when your house is
heated, its temperatures and the names of its rooms.

<a id="link-with-vt"></a>

## 5. The link with Versatile Thermostat

The plugin reads VT's zones and answers VT's question about the boiler. VT sends every command.

**What the plugin reads.** For each thermostat that VT's central boiler counts: its mode, its
temperature, its setpoint, its demand, whether it says how much, whether its valve or relay
is open, a relay's cycle, and its power. It reads them through VT's plugin interface, not from the
entities. Of the central boiler it reads the commands, the activation delay and the two thresholds. The
power threshold is more than a fall-back: it starts the boiler for the zones by power.

**What the plugin gives.** One answer, heat or no heat, when VT asks. After each check the plugin
asks VT to decide again if VT's last command differs from the answer.

**What the plugin writes.** Nothing to the boiler. To VT one thing only: the number of active
devices, set to one after you confirm it in the repair ([6](#6-safety-who-decides-when)).

**Automations that change VT's thresholds.** One that changes the power threshold also changes when the
zones by power start the boiler, and where a running call ends. Raised so far that the zones ask for less
than it minus the hysteresis, or set to 0, it stops the boiler, unless a zone holds the call by
temperature or with watts of its own. The plugin notices the change at its next check, so within 30 s.
The number of active devices steers the boiler only while VT's thresholds decide.

**VT's keep-alive** (a delay in VT's central boiler configuration that makes VT repeat the
boiler's command) stays VT's and goes on working. If the heat call says "Heat" and the boiler
stays off, look in VT's log, at the command and at the keep-alive.

**VT's activation delay** (in VT's central configuration) is the time of the valves: VT counts it
before it switches the boiler on, and the plugin keeps watch that a valve stays open meanwhile
([4.3](#43-slow-valves-thermal-actuators-and-the-opening-threshold)).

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
answer, heat or no heat, is what VT gets whenever it asks. VT sends the commands. When it cannot
judge the house for a moment, its last answer stands for 2 minutes at most, and a "heat" only while
VT says the boiler runs and nothing holds the heating off.

**An entity can hold the heating off**, if you chose one on the page "Home" ([12.1](#121-home)). It only
turns "heat" into "no heat", never the other way. When VT's thresholds decide, they do so whatever the
entity says.

**VT's own thresholds decide** (the number of active devices and the power) when the plugin does
not work:

- it is disabled, removed or being reloaded, or Home Assistant is stopping;
- VT cannot ask it (an older VT), or another plugin holds VT's one place for a decider;
- it cannot read VT's zones, or its last checks failed, and its last answer is older than
  2 minutes. After such a break it answers again once its checks have worked for 3 minutes in a
  row.

**Silent thermometers.** A zone with no fresh temperature has no say, in either way. **If all
thermometers are silent, there is no heat, at once, and VT's thresholds do not take over.** A repair
says so after 15 minutes. If Versatile Thermostat's safety request is set to 0 %, it turns such zones
off, and then only VT's own safety notice tells you. When the outdoor sensor falls silent, VT asks for
only a tenth of the zone's power by default: by power often too little to start the
boiler. Mind all this where frost can reach the house.

**Why VT's thresholds should not both be off.** They are the only heating there is while the
plugin does not work, also after you disable or remove it. Both off means no heat at all. The
repair "Versatile Thermostat's thresholds are both off" can put it right: after you confirm, the
plugin sets the number of active devices to one and checks that VT took it. It is the plugin's only
write to VT. It never touches a threshold that is on, and changes nothing when it cannot read them. The
power threshold, which zones by power need, you set in VT yourself.

**The power threshold as a fall-back.** While the plugin does not work, VT decides by this threshold
and also counts zones whose valves are shut, so the boiler may run with every valve shut. VT's own guide
advises against this threshold for valves. If that worries you, leave it at 0 and let zones call by
temperature, or give each zone by power its own "Alone from".

<a id="repairs"></a>

## 7. Repairs

When something needs your attention, the plugin raises a repair in Home Assistant's Repairs. Most
repairs appear only after their cause has lasted for a while, so a short blip raises nothing:
15 minutes for the ones about VT, the zones' power, the delay and the valves, 5 minutes for "The
boiler may be left on", an hour for a zone whose data cannot be used or that stays far too cold, and for an entity that holds
the heating off and cannot be read. At once come: a VT that cannot ask a plugin, another plugin in its place, "Some settings could not be
used", "Choose how these zones call the boiler" and a power threshold that is off. A repair goes by
itself once its cause is over; "Zone ... keeps asking for heat" you can also close yourself
([7.1](#71-a-zone-that-keeps-asking)).
A zone's repairs wait while VT is missing or does not let the plugin read its zones, and while the
plugin's own last check failed, because then every zone would look broken for the same reason.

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
  none of its entities is disabled, then reload VT. Until that is right the plugin gives no new
  "Heat".
- "Versatile Thermostat has no safety delay": the plugin does not know when to stop trusting the
  temperature of the zones it names, and uses 60 minutes. Enter the safety delay in VT's advanced
  settings, central or the zone's own.
- "The boiler may start before the valves are open": VT's "Activation delay" is 0 or not given. Set
  it to the time your slowest valve needs to open, and give every thermostat with a relay a cycle of
  30 minutes ([4.3](#43-slow-valves-thermal-actuators-and-the-opening-threshold)). Ignore it only if
  you have no relays and your valves open at once.
- "Versatile Thermostat's thresholds are both off": see [Safety](#6-safety-who-decides-when). Open the
  repair and confirm "Set the number of active devices": the number is then one.
- "Versatile Thermostat's power threshold is off": the zones named call by power, and without the
  threshold they do not start the boiler. Set it in VT's central boiler, give a zone an "Alone from",
  or choose by temperature ([4.1](#41-when-the-plugin-calls-the-boiler)). If the threshold is set,
  check that its entity is not disabled: when it cannot be read at all, the repair comes after
  15 minutes.
- "Versatile Thermostat's power threshold is out of reach": the zones by power, none with an "Alone
  from", have less power together than the threshold. They never start the boiler, also in a home with
  zones by temperature. Lower the threshold and look at its unit too: VT may show the same
  number in kW instead of W. Or give a zone an "Alone from", or choose by temperature for it.
- "Versatile Thermostat's central boiler counts no zone": tick the central boiler in the
  thermostats that heat from the boiler.

**Zones** (the zone's name is in the title or in the text)

- "Choose how these zones call the boiler": no way of calling is chosen for the zones named. Until
  you choose it, they do not call the boiler and may get cold. Choose "Way of calling" on the page
  "Zones" ([12.3](#123-which-way-for-which-zone)), or set several in "Many zones at once"
  ([12.2](#122-zones)).
- "Zones without a power do not start the boiler": the zones named call by power, and without a power
  they ask for 0 W. Enter "Device power" in VT; one kilowatt has to be entered in watts
  ([12.4](#124-the-power-of-a-zone)).
- "The power of some zones is not given": such a zone by temperature counts as a middle one. Enter its
  power in the same way.
- "Zone ... cannot call the boiler by power": the zone is set to power, but its thermostat does not
  say how much it asks for. Choose by temperature for it.
- "No zone says whether its valve is open": the boiler starts only when at least one valve is known to
  be open, so now it is not called. Check the valves, relays and heads, then reload VT.
- "No thermometer reports any more": no zone in use has a fresh temperature, so the boiler is not
  called. Check the thermometers, their batteries and their connection.
- "Zone ... is far below its setpoint and gets no heat": for an hour the boiler has not run while this
  zone's valve was open, and it is 2 °C or more too cold. The zone may not call alone, it needs too
  little to start the boiler, its valve does not open or shuts before the "Activation delay" is
  over, or the entity chosen in the settings holds the heating off. The repair only tells: the plugin
  does not protect the zone from frost.
- "Zone ... is far below its setpoint while the heating is held off": the same zone, where the chosen
  entity has held the heating off for an hour or longer without a break. Check what holds the boiler off.
  If the entity is on while the boiler heats, or only because nothing calls it, it is the wrong one:
  empty the field on the page "Home" ([12.1](#121-home)). The plugin does not protect the zone from frost.
- "Zone ... cannot be reached": reload VT; fix the thermostat's own entry if it shows an error.
- "Zone ... is not ready": VT has not reported it ready for a long time, often an unavailable
  device. Check its devices.
- "Zone ...: its data are too old or unknown": check its temperature sensor and its state in VT, and
  that VT's safety delay is not shorter than the gaps between the sensor's readings. While this lasts
  the zone does not count: it calls the boiler neither alone nor with others.
- "Zone ... is in Versatile Thermostat's safety mode": VT does not trust the zone's data. The zone
  returns once VT leaves its safety mode.

While one of the last four lasts, the plugin leaves the zone out of the boiler call.

- "Zone ... keeps asking for heat": see [7.1](#71-a-zone-that-keeps-asking).
- "Zone ... asks for heat, but its valve or relay does not work long enough": the zone has asked for a
  long time (a tenth of its full power or more), but its valve or relay was never open long enough for the
  boiler to heat it. With a relay, set the zone's cycle in VT to 30 minutes, for a radiator as for a
  floor: the relay must stay on for longer than "Activation delay". With a valve, check its opening
  threshold in VT. With a radiator head, check that it is switched on.
- "Zone ... can never call the boiler": the zone is on, but VT gives no request for heat from it.
  Check the thermostat and its devices in VT.

**The plugin**

- "Some settings could not be used": stored settings that could not be used are back at their
  defaults. The repair names them, a zone by its name. Open the options; "Save and finish" stores the defaults and the repair goes.
- "The entity that holds the heating off cannot be read": for an hour the chosen entity has been missing
  or without a state. Nothing holds the heating off now: the plugin decides as without it. Choose the
  entity again on the page "Home", or empty the field.

### 7.1 A zone that keeps asking

This repair says that a zone keeps asking for more heat than it gets: its regulator wanted full power
for more than 70 % of the time the zone ran, over at least 40 hours. Possible causes: a setpoint too
high for the zone, a radiator that is too small, a valve that does not open (stuck shut, a failed
actuator), a sensor in a cold or draughty spot. The plugin's decision does not change.

When you have fixed the cause, open the repair and confirm: the plugin counts the zone's time again
from zero. The repair also goes by itself an hour after the share has fallen, and at once when you
set the zone so that it may not call the boiler alone: such a zone is not judged for this.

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
        Idle --> Heat: the open zones of one way are enough
        Heat --> Idle: nothing holds the call any more, or no open valve is left to carry the burn
        Idle --> Heat: in a call, one of its relays is on again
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
- While the chosen entity holds the heating off, the answer is "No heat" ([6](#6-safety-who-decides-when)).
- "Heat" and "No heat" are the plugin's answer, not the flame: VT sends the command, and the
  boiler's own controls may hold it back.

<a id="entities"></a>

## 9. Entities

The plugin makes one device, with the plugin's name. Its sensors are written after each check, so
they are unavailable until the first check and after the plugin stops. The heat call and the
sensors only show; none of them is a command. The plugin has no switches and no number entities.
When the plugin's last check failed, its answer stands for 2 minutes at most. The heat call's
"Why" shows "The plugin's last check failed", the agreement shows "Not compared", and the zone
request sensors are unknown with every attribute empty.

The ids below are what Home Assistant would generate from the English names for a plugin entry
and a zone called "Zone A". Check the ids in your own Home Assistant.

**Heat call** (`binary_sensor.zone_boiler_demand_heat_call`). The plugin's answer to VT:
"Heat" or "No heat". It shows unknown when the plugin has no answer it can trust, and VT's
thresholds decide then. It is what VT gets when it asks, not a signal for your automations to switch
the boiler by. While "Control" says that VT cannot ask the plugin, or that another plugin decides, it
shows only what the plugin would answer. The attributes say why:

- "Answer": "Heat", "No heat" or "Versatile Thermostat's thresholds decide".
- "Why": the reason, in words. For example "One zone calls the boiler by itself",
  "The open zones call the boiler together", "Zones need heat, but together not yet
  enough to start the boiler", "The call goes on, but the relays of its zones are off for now: no heat until one is on
  again", "Zones need heat, but the way for the water is not ready yet", "Zones need heat, but the entity
  chosen in the settings holds the heating off", "No zone that can call needs heat".
- "Control": whether VT follows the plugin: "Versatile Thermostat asks the plugin", "Waiting for
  Versatile Thermostat to ask the plugin", "This Versatile Thermostat cannot ask the plugin",
  "Another plugin decides in Versatile Thermostat" or "Versatile Thermostat's central boiler is
  not set up for the plugin".
- "What Versatile Thermostat's thresholds say" ("Heat" or "No heat") and "Boiler command before
  Versatile Thermostat's last question" ("On" or "Off"), both as they were at VT's last question.
- "Power the zones ask for (W)", for the zones by power, "Power threshold from Versatile
  Thermostat (W)" and, while the zones by power hold the call together, "Ends when the zones
  together ask for less than (W)".
- The zones: "Zones that count" with each one's way and its watts or shortfall, "Zones the call is
  still for", "Zones that count only together with others", "Zones that need heat but are not open",
  "Zones not readable" and "Zones counted".

**Agreement with Versatile Thermostat's rule**
(`sensor.zone_boiler_demand_agreement_with_versatile_thermostat_s_rule`). The plugin's
answer beside what VT's thresholds say, compared only where VT asks: "Agree", "VT's rule says
heat, the plugin does not", "The plugin says heat, VT's rule does not" or "Not compared". The
attribute "Since" says since when.

**The two minute counters.**

- "VT's rule said heat, the plugin did not": the minutes VT's thresholds said heat while the
  plugin did not. These are minutes, not gas saved: part of them is heat that comes
  later, in a slightly cooler room.
- "The plugin said heat, VT's rule did not": the minutes the plugin said heat while VT's
  thresholds did not. This is the heat a zone would otherwise have waited for.

Both keep their total across restarts. Each has the attributes "Number of times" and "Counted
since". How to read them:

- VT acts at its zones' cycle ends. A few minutes at each change
  are therefore timing, not a wrong decision. Read the minutes together with the number of times:
  many short spells with few minutes each are timing; few long spells are real differences.
- A zone that may not call the boiler alone makes the first counter grow where VT's thresholds still
  count it.
- The time the heating is held off by an entity is not compared and counts in neither counter; the
  agreement shows "Not compared". Nor does it count for a zone that keeps asking ([7.1](#71-a-zone-that-keeps-asking)).
- A restart of Home Assistant or of the plugin keeps the totals. A crash or a power cut may lose
  the last 10 minutes of them. VT's activation delay is not counted.

**One request sensor per zone** (`sensor.zone_boiler_demand_zone_a_request`), named "Zone A
request". Its state is "Needs no heat", "Needs heat" or "Skipped (off, window open or cooling)". It is
unknown while the zone cannot be read, and while no way of calling is chosen for it. A zone gets its
request sensor when VT's central boiler starts counting it. When VT stops counting the zone, its
sensor goes away, and it returns, with the same id, if the zone is counted again. The attributes say
why:

- "Way of calling": "By temperature", "By power" or "Not chosen".
- "In the boiler call": for example "Calls the boiler", "Counts together with
  the other zones", "Needs heat, but its valve is closed", "Needs heat, but its radiator head (or other
  heating device) is switched off", "Its valve is open, but not at its request: does not count", "Warm enough, does not call". "Needs heat, but the power threshold or its own
  power is missing in VT: its watts do not count" is said of a zone by power.
- By temperature: "Own limit (below the setpoint)" (this far below, it calls alone) and "Left until it has
  had enough".
- By power: "Power it asks for (W)", "The zone's power (W)", "Alone from (W)" (empty where it never
  calls alone) and "Ends when it asks for less than (W)" (only while watts of its own hold the call; 0:
  until it asks for nothing).
- "In the running call" ("Called the boiler" or "Joined"), "The call goes on for it", "May call the
  boiler alone", "Open long enough".
- "Demand (%)", "Below its setpoint (minus: above)" with the "Unit of the shortfall" (°C or °F, as in
  your Home Assistant).
- "Held back by", "Problem", "Share of time at full demand (%)", "Keeps asking" and "Can never call".

The zone sensors are diagnostic entities. A zone renamed in VT keeps its sensor's name until the
plugin reloads; the entity can also be renamed by hand.

**Heat unavailable** (`binary_sensor.zone_boiler_demand_heat_unavailable`). Whether the radiators
get no heat from the boiler. "No heat from the boiler" is the sensor's "on", "Heat available" its "off".
The plugin's own decision does not depend on it.

- It turns off as soon as VT switches the boiler on.
- While an entity holds the heating off, it turns on as after any stop.
- After VT switches the boiler off, the water still heats for a while. The sensor turns on after the
  minutes you set, 5 by default. If you chose the boiler pump's entity, it turns on once the pump has
  stood still for a minute, or after an hour if the pump never stops. The settings are in
  [12.1](#121-home).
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
holding it for a while after the heat returns. A cooling zone's demand then rises more slowly, so a
zone by power may call the boiler a little later. A zone set to call by temperature calls as
soon as it is too cold.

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

- The plugin checks every zone every **30 s**, and about **5 s** after a thermostat changes, the state
  of the entity that holds the heating off changes, or VT ends a control cycle. When that entity turns
  on, the check comes at once. A change of VT's power threshold starts no check: it counts from the next
  one.

- Every entity is written after each check. What the plugin shows in the
  VTherm Dashboard and on its cards is refreshed every **30 s**, the chart every **5 minutes**.
- "Heat unavailable" does not wait for a check: it follows VT's command and the pump at once. SmartPI
  reads it once in each of its cycles.
- An answer is good for **2 minutes**. Without a newer one VT's thresholds decide
  ([6](#6-safety-who-decides-when)).
- A zone's temperature is too old once it passes VT's safety delay for that zone
  ([4.2](#42-the-settings-of-each-zone)).

<a id="what-stays-local"></a>

## 11. What stays local

Everything, with one exception that you turn on yourself: what the tools for
[AI assistants](#47-ai-assistants-mcp) answer goes to the AI provider you chose. The plugin itself
talks to no cloud service and sends nothing outside Home Assistant. It keeps only its settings, the
totals of its minute counters and checks, and the last 24 hours for the dashboard's chart, in Home
Assistant's own storage, and its entities go to Home Assistant's recorder like any other. A
diagnostics download removes the zones' names and every entity id before you share it
([14](#14-troubleshooting)).

<a id="options-and-risks"></a>

## 12. Options and risks

Every option has a cautious default. Its form says in a sentence or two what it does and what it
risks; the details are below.

The plugin has one entry for the whole house. It has two pages, "Home" and "Zones", the same when you
add it and in its options. At the top the menu lists what the plugin finds in VT: that VT is found,
its central boiler, whether VT asks the plugin, its thresholds and the zones counted.

- **When adding**, confirm "Home" and choose a way of calling for every zone on "Zones". Until then
  the last line is "Configuration incomplete"; then it is "Create". Where no zone is known, you can finish and choose the
  ways later under "Zones"; a repair asks for them. In the options the last line is always "Save and
  finish".
- A field appears only with the choice it belongs to.
- Nothing is saved before you choose that last line. Closing the window discards the changes.
- The same settings are in the VTherm Dashboard, in the plugin's tab
  ([4.5](#45-in-the-vtherm-dashboard)), without "Many zones at once".
- Saved settings work at once. Nothing restarts, and a save does not switch the boiler off.
- Only the values you change are stored; a zone's way of calling is always stored.
- Temperatures are in the unit of your Home Assistant, °C or °F.
- The lines the plugin writes itself (what it found, what is left to do, the list of zones, the notes
  with your values) are in Home Assistant's system language. In the plugin's tab in the VTherm
  Dashboard they are in your user's language.

### 12.1 Home

| Setting | Default (range) | What it does | Too low or too high |
|---|---|---|---|
| "Limit" (zones by temperature) | 0.1 °C (0 to 2) | This much too cold, a zone of middle power starts the boiler alone | Lower: the boiler starts sooner and more often. Higher: rooms get colder before it starts. At 0 every zone that is 0.05 °C or more too cold starts it |
| "End above the setpoint by" (zones by temperature) | 0.1 °C (0 to 0.5) | The zone calls until it is this much above its setpoint | Higher: longer burns and fewer starts, a slightly warmer room. While the regulator holds the room between the start and this end, the boiler stays called |
| "How long the shortage must last" (zones by temperature) | 0 minutes (0 to 60) | The zones must be enough for this long, with the valve open | Higher: a short dip starts nothing, but every zone waits longer. VT's "Activation delay" comes on top |
| "Hysteresis" (zones by power) | 50 W (0 to 5000) | The call by power ends this many watts under where it starts: under VT's power threshold, and for a zone "also alone, from a given power" under its own watts | Larger: the boiler starts and stops less often and heats longer. Smaller: it stops sooner and may start more often. At 0 it stops as soon as the watts are under the start, as VT's own threshold does. As large as the threshold or larger: the zones hold the call until no open one asks |
| "Entity that holds the heating off" | empty: a `binary_sensor`, an `input_boolean` or a `switch` | While it is on, the plugin does not call the boiler | An entity that is on while the boiler heats, or only because nothing calls: the boiler might never start |
| "How to tell that the water still heats" | "I give the minutes": 5 (0 to 60), or "An entity says that the pump runs" | Only for the sensor "Heat unavailable" ([9.1](#91-heat-unavailable-and-smartpi)), never for the boiler | Too few minutes: SmartPI is told "no heat" while the water still heats. An entity that is not on whenever the pump runs: the sensor changes at the wrong time |

The more zones by temperature, the sooner they start the boiler together. With an end of 0 °C such a
zone calls from 0.1 °C too cold.

"How long the shortage must last" does not suit a thermostat that only switches itself on and
off: each of its pauses of 2 minutes or more begins the time anew.

**Zones by power** start the boiler at the power threshold in VT's central boiler; the page shows its
value ([4.1](#41-when-the-plugin-calls-the-boiler)). The one setting here for them is "Hysteresis",
under "Zones that call by power". With a threshold of 350 W and a hysteresis of 50 W the boiler starts
at 350 W and stops under 300 W. 50 W is only a value to begin with: raise it if the boiler starts and
stops again and again around the threshold. In a relay's pause it helps only where other open zones go on
asking ([12.3](#123-which-way-for-which-zone)).

**When something else holds the heating off.** The field is optional. It is for a boiler whose controller
at times does not let it heat: choose an entity that is on while it does not, for example a sensor of
that controller. Never pick one that is on while the boiler heats, or only because nothing calls: the
boiler might never start. Nor one that follows hot water or the boiler's own short pauses: each "no
heat" takes the call to the boiler away, and VT counts its "Activation delay" anew. If the entity is
never off for as long as that delay, the boiler does not start. The plugin's own entities cannot be
chosen.

- **Only "on" holds.** Off, or a state that cannot be read, holds nothing. One exception: when the entity
  cannot be read while it holds, the hold lasts about two minutes more, then the plugin decides as
  without it. After a restart or a reload it starts from what the entity says then.
- **The call goes on through the hold.** When it ends and the zones still need heat, the boiler starts
  once a valve is open and VT's "Activation delay" is over. Where the boiler had run for the call, this also heats zones that are a
  little past their start but not yet at their end.

### 12.2 Zones

The page lists the zones VT's central boiler counts, with a few words about each. A zone without a way
of calling stands first. Choose one to set it, or set several at once (below the table).

| Setting | What it does | What to keep in mind |
|---|---|---|
| "Way of calling" | By temperature or by power ([12.3](#123-which-way-for-which-zone)) | It has to be chosen. A thermostat that does not say how much it asks for offers temperature only |
| "May call the boiler alone" (by temperature) | Off: the zone only helps other zones by temperature | When only this zone is cold, it gets no heat, not even in frost |
| "Own limit" (by temperature) | "automatic, from the zone's power", or "a value" from 0 to 2 °C: there the zone calls alone | A higher limit: the zone calls later and helps others less |
| "When this zone starts the boiler" (by power) | "together with other zones", "also alone, from a given power" or "never alone, only helps others" ([4.1](#41-when-the-plugin-calls-the-boiler)) | It has to be chosen. A zone that is never alone gets no heat when only it is cold, not even in frost |
| "Alone from" (by power) | The watts from which the zone calls alone: at most its own power, and below VT's threshold. Its call ends under these watts minus the hysteresis | A value outside this is refused, and the message names the limit. Where VT holds every request lower (`max_on_percent`), stay under that, or the zone never gets there |
| "Heating on when the other zones are done" | Only where the zone may not call alone | "while it is still cold": the boiler heats on while the zone alone would be enough to start it (by power: while its valve is open and it asks for the threshold minus the hysteresis); with a radiator too weak for the frost, all day. "never": the zone waits until other zones start the boiler again |

A zone by power that may not call alone is never heated on alone when its power is less than the threshold
minus the hysteresis, whatever you choose here. While other zones are heated, a zone that may not call alone is heated with them. Other rooms'
valves do not keep the boiler burning through its pauses.

**Many zones at once.** With two zones or more, the list on "Zones" has the entry "Many zones at
once". It sets how a whole group calls the boiler:

1. Tick the zones of one group. Each stands with its power and what is set for it.
2. Under "How they are to call the boiler" choose "by power (TPI, Auto TPI, SmartPI), together with
   other zones", "by power (TPI, Auto TPI, SmartPI), also alone, from a given power" (then give the watts
   in "Alone from") or "by temperature".
3. Choose "Apply". The page comes back with nothing ticked and nothing chosen, for the next group.
4. When you are done, choose "Apply" with no zone ticked: you are back in the menu. Nothing is saved
   before you choose the menu's last row.

For example, with six zones:

- Tick zones 1, 2 and 3, choose by power, together with other zones, and "Apply".
- Tick zones 4 and 5, choose by temperature, and "Apply".
- Tick zone 6, choose by power, also alone from a given power, give 800 W, and "Apply".

The plugin suggests nothing: you choose for every group. The page names the zones too small to reach VT's
threshold by themselves: by power, together with other zones, such a zone gets no heat when only it is
cold, not even in frost.

The watts have to be below VT's threshold and fit every ticked zone. Where they do not fit one, they are
set for none of them, and the message names the zone and its limit; change the number or untick that
zone. By power is also refused for all while a ticked zone does not say how much it asks for.

The other settings of a zone ("never alone", "May call the boiler alone", its own limit, heating on)
stand on the zone's own page. A choice other than before removes them; "by temperature" for a zone
that already calls so keeps them.

### 12.3 Which way for which zone

Nothing is chosen for you, and both ways may be used in one home. Zones of one way do not help the zones of
the other to start the boiler. So mind a small zone by power beside a large one by temperature with a high
limit of its own: give the small one "Alone from", or it may wait for hours
([results](../technical/simulator-results.md#310-both-ways-in-one-home)).

**By temperature** fits every thermostat. In the simulator the boiler usually started less often than
with VT's own power threshold and burned longer.

- The room falls a little below its setpoint first. A regulator that heats ahead (SmartPI, TPI) does so
  in vain until its zone is too cold.
- A call may last long. Where the regulator holds the room between the start and the end, the end never
  comes, and the boiler paces itself with the valve open.
- A thermometer that shows steps of 0.1 °C acts in steps: a zone due at 0.13 °C acts at 0.2 °C.
- A thermostat that does not say how much it asks for can use only this way.

**By power** works like VT's power threshold, but only for open zones. It suits you if you want the
boiler to follow the regulators. It needs the power threshold in VT and the power of the zones, and it
takes the regulator at its word:

- The height of the threshold decides most. With a high one the boiler starts late, and the rooms cool
  first ([12.5](#125-how-to-choose-a-limit)).
- A regulator that asks for heat above its setpoint calls the boiler too: TPI does in frost, and SmartPI while
  it learns.
- A zone whose regulator steadily asks for little never reaches the threshold alone. A regulator asks
  for more as the room cools.
- A small zone may never reach the threshold, not even with all its power
  ([4.1](#41-when-the-plugin-calls-the-boiler)).
- Zones whose regulators go on asking for the threshold minus the hysteresis keep the boiler on all
  day.
- Only open valves count. So a zone on a relay that heats alone ends its call in each longer pause of the
  relay, whatever the hysteresis. If that is too often, set it to "by temperature": there the call goes on
  through the pause, and the boiler burns on while another valve that may carry the burn is open.

### 12.4 The power of a zone

Enter it in VT, in each thermostat's field "Device power". For a radiator take it from the maker's
data sheet, at your water temperature; a zone with two radiators has the sum of both. For underfloor
heating multiply the floor's area by its watts per square metre from the design.

- **By temperature** only the relation between the zones counts: a zone counts as at least half and at
  most twice a zone of the median power. Without a power it counts as a middle one. A new zone in VT, or a
  power changed there, moves every zone's automatic limit.
- **By power** the watts themselves count, against VT's power threshold. Without a power the zone asks
  for 0 W.

No power means: under 20 W, or the value 1 that VT enters itself. For 1 kW enter 1000 W. A repair names
such zones.

### 12.5 How to choose a limit

Start with the defaults for two weeks. Then, if needed, change one thing at a time:

| What you see | Zones by temperature | Zones by power |
|---|---|---|
| The boiler starts too often | A higher limit, or a higher end | A larger hysteresis, or a higher power threshold in VT |
| Rooms are too cold | A lower limit | A lower power threshold in VT |
| A small zone stays cold | A lower limit of its own | "Alone from", or a lower one |
| One zone calls too eagerly | A higher limit of its own, or it may not call alone | "never alone, only helps others" |

**Which power threshold to set.** There is no default. Think of the smallest zone that is to start the
boiler by itself, and how many watts it should ask for then, for example 350 W. If you already have a
threshold there, check it: now it also decides while the plugin works. It stays VT's fall-back, and
counts shut valves too ([6](#6-safety-who-decides-when)).

In the simulator a threshold of about one thirtieth of the power of all zones together kept the rooms
warm ([results](../technical/simulator-results.md#39-by-power-against-vts-power-threshold)). In the
smallest home 350 W was a fifth of it: in mild weather the coldest room was a little too cold for much
of the day. These runs were made with the earlier end of a call; the present one has not been simulated.
If only one small zone stays cold, give it "Alone from" instead of lowering the threshold for all. Keep
the hysteresis smaller than the threshold.

While the home's power sensor is missing, VT 13.1.0 shows the threshold in W without converting it: 1.5 kW
becomes 1.5 W. The plugin then keeps the threshold it had, until the number itself changes. If it
starts in that time, it knows no other one, and goes by 1.5 W until the sensor is back.

Never change two things at once, or you will not know which one helped.

<a id="automation-examples"></a>

## 13. Automation examples

### 13.1 A guest room that calls only while guests are in

The plugin has no switch. To keep a guest room from calling the boiler while nobody is there, let an
automation lower its setpoint in VT. A helper "guests" (an input boolean) tells it. Replace the ids
with those in your Home Assistant.

```yaml
automation:
  - alias: Zone A warm while guests are in
    triggers:
      - trigger: state
        entity_id: input_boolean.guests
        to: "on"
    actions:
      - action: climate.set_temperature
        target:
          entity_id: climate.zone_a
        data:
          temperature: 20
  - alias: Zone A lowered while guests are away
    triggers:
      - trigger: state
        entity_id: input_boolean.guests
        to: "off"
    actions:
      - action: climate.set_temperature
        target:
          entity_id: climate.zone_a
        data:
          temperature: 16
```

At the lower setpoint the zone calls less. It counts again once it needs heat for 16 °C.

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
- **A cold zone does not start the boiler.** Its sensor "Zone … request" says why: "Way of calling",
  "In the boiler call", its own limit or its watts. Check that its radiator head is switched on, that its
  valve is open long enough, that it may call alone, and that the "Activation delay" is not 0 or too long. A relay on too briefly never
  starts it: set a cycle of 30 minutes ([4.3](#43-slow-valves-thermal-actuators-and-the-opening-threshold)).
- **A zone by power does not start the boiler.** Check that VT's power threshold is not 0 and that the
  zone has a "Device power". If its power is smaller than the threshold, give it "Alone from"
  ([12.2](#122-zones)).
- **The boiler is not called and "Why" says that the entity chosen in the settings holds the heating
  off.** It is the entity on the page "Home". Check what holds the boiler off. If the entity is on while the boiler heats, or only
  because nothing calls, empty the field ([12.1](#121-home)).
- **The boiler starts too often.** Give every relay a cycle of 30 minutes, then look at the limits and at
  VT's power threshold and, for zones by power, the hysteresis ([12.1](#121-home),
  [12.5](#125-how-to-choose-a-limit)).
- **The boiler starts in a warm home.** A zone by power asks for heat above its setpoint: look at
  its regulator ([12.3](#123-which-way-for-which-zone)).
- **The heat call lasts all day.** Often a zone in it never has enough: its radiator is too weak for the
  weather, or its regulator never stops asking (by power: the zones go on asking for the threshold minus
  the hysteresis). "The call goes on for it" in the zones' sensors shows which. Look at its setpoint and
  its regulator. Or let it never call alone, and set "Heating on when the other zones are done" to "never"
  ([12.2](#122-zones)).
- **The plugin does not list a zone.** Tick the central boiler in that thermostat, in VT.
- **The zones' own limits look odd.** Enter the power of every zone in VT
  ([12.4](#124-the-power-of-a-zone)).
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
- A VT safety delay shorter than the gaps between a sensor's readings can keep its zone from counting.
- The two ways are not added: two zones each a little short, one by temperature and one by power, do
  not start the boiler together.
- VT's "Activation delay" is one number for the home. Where the last open valve shuts while another has
  only begun to open, the boiler stops and the delay begins anew.
- A pump run by hot water or a hand is not seen.
- Nothing is kept over a restart: a call begins anew.
- Cooling is not controlled: in "cool only" the plugin says no heat.
- The plugin does not see a boiler that fails to follow VT's command.
- The plugin cannot tell that the entity that holds the heating off is the wrong one.
- If you rename that entity, choose it again in the options. Until then nothing holds the heating off;
  a repair says so after an hour.
- A zone renamed in VT keeps its sensor's name until the plugin reloads. You may rename the entity
  by hand.
- On the pages of the plugin's settings, the lines it writes itself (the check list, the list of zones,
  the notes with your values) follow Home Assistant's system language, not your user's.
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
