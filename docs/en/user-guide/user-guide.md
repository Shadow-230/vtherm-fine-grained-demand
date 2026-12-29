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
- **The power threshold** is what zones by per cent need ([12.5](#125-how-to-choose-a-limit) says
  which value). Set it in VT's entity "Power activation threshold", not in VT's settings pages. VT
  starts with 0, which is off.
- **The zones** are the thermostats that heat from the boiler. Tick the central boiler in each of
  them, in VT. Those thermostats are the plugin's zones.
- **A zone that should never start the boiler**, also when the plugin does not work, is unticked
  from the central boiler in VT. A zone that only may not call the boiler alone is a different
  thing: it can still help other zones to start it ([4.2](#42-the-settings-of-each-zone)).
- **The zones' power.** Enter **Device power** in every thermostat in VT. A zone with more power
  calls the boiler sooner. The value 1 that VT enters itself does not count; for 1 kW enter 1000 W.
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
   in the menu on the plugin's page. While only a beta is out, do this first: without it the
   installation stops with an error.
3. Restart Home Assistant.

**By hand:** download `vtherm_zone_boiler_demand.zip` from a release. Unpack it into
`custom_components/vtherm_zone_boiler_demand/` in your Home Assistant configuration folder, then
restart Home Assistant. Updates are then up to you.

Only one entry of the plugin can exist: it serves the whole house. After the restart, follow the
[quick start](#3-quick-start). **When you choose "Create", the plugin decides about the boiler at
once**, so check VT's thresholds first: they are the fall-back.

**Updating from an earlier beta.** The settings start from the defaults, except the minutes the
water still heats and the boiler pump's entity. **Right after the update no zone has a way of
calling, so the boiler is not called and VT's thresholds do not take over. Open "Zones" at once and
choose the way for every zone.** A zone by per cent also needs VT's power threshold
([4.1](#41-when-the-plugin-calls-the-boiler)). Every zone may call alone again; set that anew where a switch was
off. There are no switches any more: those of the earlier beta stay "unavailable". Delete them by
hand and take them out of your automations.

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
   that are to call by per cent, set the power threshold.
2. **Enter the power of every zone:** "Device power" in each thermostat.
3. **Set the boiler's "Activation delay"** to the time your slowest valve needs to open; many need about
   3 minutes. Do not leave it empty or at 0, or the pump may push against shut valves.
4. **Lengthen the relays' cycle.** Every thermostat on a relay that calls the boiler needs a cycle of
   30 minutes in Versatile Thermostat, with radiators as with floors.
5. **Add the plugin.** Settings → Devices & services → Add integration → **Zone Boiler Demand for
   Versatile Thermostat**. The menu lists at its top what the plugin finds in VT. Open "Home" and
   confirm it. Open "Zones" and choose for each zone its "Way of calling"
   ([12.3](#123-which-way-for-which-zone)). Then choose "Create". From that moment the plugin
   decides about the boiler.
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

Every zone that needs heat and has its valve open gets points. The boiler starts when the zones have
**100 points together**: one zone that is clearly too cold, or several that are each a little short.

For each zone you choose what gives it points: **the temperature** or **the per cent** its regulator
asks for ([12.3](#123-which-way-for-which-zone)). Until you choose, the zone does not call the boiler,
and a repair names it.

**By temperature.** What counts is how far the zone is below its setpoint. A zone of middle power (the
median of your zones) has 100 points at 0.1 °C too cold, one twice as strong at 0.05 °C, one half as
strong at 0.2 °C.

![Zones that are each 0.05 °C too cold. The living room, 2000 W, has 100 points by itself: the boiler starts. The bedroom and the kitchen, 1000 W each, have 50 each, 100 together: the boiler starts. The bedroom, 1000 W, and the bathroom, 500 W, have 50 and 25, 75 together: the boiler waits.](../../../custom_components/vtherm_zone_boiler_demand/frontend/points-en.svg)

A limit of its own replaces this one. Less than 0.05 °C too cold gives no points (0.1 °C with the end set
to 0).

**By per cent.** What counts is the zone's power times its regulator's request. 100 points are the
**power threshold** of VT's central boiler, set in VT only. An example with 350 W:

| Which zones ask | How much heat | Points | The boiler |
|---|---|---|---|
| The living room, 1000 W, asks for 35 % | 350 W | 100 | starts |
| The bathroom, 300 W, asks for 100 % | 300 W | 85 | waits |
| The living room asks for 14 %, the bathroom for 70 % | 140 W and 210 W | 40 and 60, together 100 | starts |

This bathroom can never start the boiler alone. If it should, give it a per cent of its own, for example
30 %. A per cent of its own works both ways: from that request the zone starts the boiler alone; below it,
it only helps the others, even when its power would be enough.

VT has this threshold without the plugin too, but it also adds what a zone asks for while its valve is
shut. A request under 7 % gives no points (2 percentage points above the end, which is 5 %).

With the threshold at 0, or without the zone's "Device power", a zone by per cent gets no points. It
starts the boiler only from a per cent of its own, and is otherwise heated along with other zones.
Repairs say so ([7](#7-repairs)). While the threshold cannot be read, the last one read counts.

**For both ways:**

- Points only add up, from both ways. One more zone never makes the sum smaller.
- A zone can have more than 100 points: a middle zone 0.3 °C too cold has 300. More than 100 changes
  nothing.
- A zone that may not call the boiler alone, or asks for less than its own per cent, adds at most as
  many points as all the others together.

**When a zone counts.** It wants heat and VT reports its valve or relay open. It wants heat from a
request of 1 % (a valve) or above 0 (a relay); without a per cent, when VT reports it heating. A valve
open without a request (a bypass, a hand) gives no points. Nor does a zone that is off, has its window
open, is cooling, or whose thermometer is silent ([4.2](#42-the-settings-of-each-zone)).

**The wait.** "How long the need must last" is 0 minutes by default: the call begins at once. With more,
there must be 100 points for that long, with the valve open. A break of 2 minutes or more begins the
time anew, except the pause of a relay that made the start and the 2 minutes after it. The start is
taken back when the zones fall under 100 points before the boiler has run.

**Who is in the call.** Every open zone that needs heat when the call begins, also one by per cent
without points. Others join while the valve of a zone that called is open or the zones have 100 points.
A zone "called" when it had enough to start the boiler alone, and may do so.

**When it stops.** Once the boiler runs, it heats until each zone in the call has had enough: 0.1 °C
above the setpoint, a request under 5 %, or a valve that its regulator has shut.

- A zone is also done when for 2 minutes its regulator has asked for nothing or it could not be read,
  when its thermometer is silent, or when it is switched off.
- A zone that joined heats to its own end too, even when the zones are under 100 points by then.
- A zone that may not call the boiler alone keeps the call while the valve of another zone in the call
  is open. After that its setting decides ([12.2](#122-zones)).

**Heat only through an open valve.** A burn begins only through the open valve of a zone the call is for,
and goes on while such a valve has been open long enough. While a zone that may call alone is in the call,
the open valve of any other such zone carries it too, in a warm room as well. With all these valves shut
the boiler stops at once.

**A relay's pause.** Once a relay has been on long enough, the boiler burns through its pause if the
pause is shorter than the **Activation delay**, or if a valve that may carry the burn is open. Otherwise
it stands still, and goes on once the relay is on again and the delay is over, without a new 100 points.

### 4.2 The settings of each zone

Each zone VT's central boiler counts has its own settings on the page "Zones": what gives it points,
whether and from when it may call the boiler alone, and whether the boiler heats on for it when the
others are done. [12.2](#122-zones) explains each. Zones are added and removed only in VT.

- **A zone that may not call the boiler alone gets no heat when only it is cold, not even in frost.**
  It only helps other zones to start the boiler. Two such zones together may still start it.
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
  with others. With a delay of 180 seconds that means a request of 60 % or more on
  a cycle of 5 minutes, and of 10 % or more on a cycle of 30 minutes. The zone's page shows its figure.
- **Two floors whose "on" phases never meet do not add up.**
- **An "off" phase as long as the delay or longer stops the boiler in every cycle,** unless a valve in
  another room is open. With VT's own values (delay 0, a cycle of 5 minutes) that is up to 12 starts
  an hour.
- **With several relays in one thermostat,** VT tells only that one of them is on, not which. An
  actuator may not have opened yet.

The price of going on through a pause: while a floor that called takes its pause, the boiler heats
what is open, warm rooms too, for as long as the floor is short of heat.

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
climate that is not loaded yet reads as unknown, and its zone does not count until VT reports it. One
thermostat with two heads, one of them switched off by hand with its valve left open, may count as
open.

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

- **The house tile** says whether heat is needed and why; whether the boiler is on, off or not ready,
  and how long its start may take. One gauge shows the points of the open zones together; the boiler
  starts at 100. Once the boiler has run, it shows instead for which zones the call goes on and how much
  is left for each. A small chart shows the last 6 hours. Below stand the zones by name: those that
  count, those that need heat but do not count, those that cannot be read and those without a way of
  calling. The link "More on the page “Overview”" leads to the reasons. The plugin's open repairs stand
  at its top, each a link to Repairs.
- **The tile "Zones"** takes the place of the dashboard's "Thermostats" tile. It counts the zones that
  need heat and count, those that do not count, and those that are off or unavailable. Under them it
  lists alerts: a zone in safety mode, a heating failure, equipment that is unavailable. Selecting an
  alert opens the thermostat.

**On each thermostat** one tile says what this zone does: its way of calling, how far it is below its
setpoint or how much it asks for, its points, from what it calls the boiler alone (or that it does
not), and how much is left before it has had enough.

**The tab "Zone Boiler Demand"** has two pages. "Overview" shows:

- **Now**: the answer and why.
- **How near the boiler is to starting**: the gauge with the points, up to 100 and above.
- **The last hours**: a chart of how near a start was, of each zone and of the plugin's call to the
  boiler. Choose the last 1, 6 or 24 hours; it opens with 6. A shorter record begins where the data
  begin. Beside each row stands its last state with the time it was read; the chart is read again
  every 5 minutes. The line of 100 points is drawn only where the plugin decided about the boiler. The
  chart shows the call, not the flame.
- **Zones**: whether each needs heat and why, its temperature, its setpoint and how much is missing.
  A temperature older than VT's safety delay for the zone is left out, also for a zone that is off.

"Settings" holds the same settings as the plugin's options ([12](#12-options-and-risks)), for
administrators only. Each page has its own "Save" and works at once. If a value cannot be used, nothing
is saved and the page says why. If the settings were changed elsewhere in the meantime, nothing is saved
either: the page reads them again and lists what you had typed. The boiler pump's entity is only shown
there; change it in the plugin's options.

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
| Boiler demand status | whether the plugin calls the boiler and why, the points of the zones together, VT's power threshold, for which zones the call still lasts, what VT does with it, "Heat unavailable", the open repairs |
| Zones and the boiler | each zone's way of calling, what it lacks, its points, from what it calls alone, what holds it back, its temperature, setpoint and power |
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
temperature, its setpoint, its demand, whether it gives one in per cent, whether its valve or relay
is open, a relay's cycle, and its power. It reads them through VT's plugin interface, not from the
entities. Of the central boiler it reads the commands, the activation delay and the two thresholds. The
power threshold is more than a fall-back: it is the 100 points of the zones by per cent.

**What the plugin gives.** One answer, heat or no heat, when VT asks. After each check the plugin
asks VT to decide again if VT's last command differs from the answer.

**What the plugin writes.** Nothing to the boiler. To VT one thing only: the number of active
devices, set to one after you confirm it in the repair ([6](#6-safety-who-decides-when)).

**Automations that change VT's thresholds.** One that changes the power threshold also changes, at
once, when the zones by per cent start the boiler. The number of active devices steers the boiler only
while VT's thresholds decide.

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
VT says the boiler runs.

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
only 10 % by default: by per cent that is a tenth of the zone's power, often too little to start the
boiler. Mind all this where frost can reach the house.

**Why VT's thresholds should not both be off.** They are the only heating there is while the
plugin does not work, also after you disable or remove it. Both off means no heat at all. The
repair "Versatile Thermostat's thresholds are both off" can put it right: after you confirm, the
plugin sets the number of active devices to one and checks that VT took it. It is the plugin's only
write to VT. It never touches a threshold that is on, and changes nothing when it cannot read them. The
power threshold, which zones by per cent need, you set in VT yourself.

**The power threshold as a fall-back.** While the plugin does not work, VT decides by this threshold
and also counts zones whose valves are shut, so the boiler may run with every valve shut. VT's own guide
advises against this threshold for valves. If that worries you, leave it at 0 and let zones call by
temperature, or give each zone a per cent of its own.

<a id="repairs"></a>

## 7. Repairs

When something needs your attention, the plugin raises a repair in Home Assistant's Repairs. Most
repairs appear only after their cause has lasted for a while, so a short blip raises nothing:
15 minutes for the ones about VT, the zones' power, the delay and the valves, 5 minutes for "The
boiler may be left on", an hour for a zone whose data cannot be used or that stays far too cold. At
once come: a VT that cannot ask a plugin, another plugin in its place, "Some settings could not be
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
- "Versatile Thermostat's power threshold is off": the zones named call by per cent, and without the
  power threshold they do not start the boiler. Set it in VT's central boiler, give a zone that may call
  alone a per cent of its own, or choose by temperature ([4.1](#41-when-the-plugin-calls-the-boiler)). If
  the threshold is set, check that its entity is not disabled: when it cannot be read at all, the repair
  comes after 15 minutes.
- "Versatile Thermostat's power threshold is out of reach": every zone that could start the boiler calls by
  per cent, without a per cent of its own, and all of them together have too little power for the threshold. Lower the threshold
  and look at its unit too: VT may show the same number in kW instead of W. Or give a zone a per cent of
  its own, or choose by temperature for one.
- "Versatile Thermostat's central boiler counts no zone": tick the central boiler in the
  thermostats that heat from the boiler.

**Zones** (the zone's name is in the title or in the text)

- "Choose how these zones call the boiler": no way of calling is chosen for the zones named. Until
  you choose it, they do not call the boiler and may get cold. Choose "Way of calling" on the page
  "Zones" ([12.3](#123-which-way-for-which-zone)).
- "Zones without a power do not start the boiler": the zones named call by per cent, and without a power
  they get no points. Enter "Device power" in VT; one kilowatt has to be entered in watts
  ([12.4](#124-the-power-of-a-zone)). Or give the zone a per cent of its own, if it may call alone.
- "The power of some zones is not given": by temperature such a zone counts as a middle one, and by per
  cent it adds no points to the others'. Enter its power in the same way.
- "Zone ... cannot call the boiler by per cent": the zone is set to per cent, but its thermostat
  gives none. Choose by temperature for it.
- "No zone says whether its valve is open": the boiler starts only when at least one valve is known to
  be open, so now it is not called. Check the valves, relays and heads, then reload VT.
- "No thermometer reports any more": no zone in use has a fresh temperature, so the boiler is not
  called. Check the thermometers, their batteries and their connection.
- "Zone ... is far below its setpoint and gets no heat": for an hour the boiler has not run while this
  zone's valve was open, and it is 2 °C or more too cold. The zone may not call alone, it has too few
  points to start the boiler, or its valve does not open or shuts before the "Activation delay" is
  over. The repair only tells: the plugin does not protect the zone from frost.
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
  long time (a request of 10 % or more), but its valve or relay was never open long enough for the
  boiler to heat it. With a relay, set the zone's cycle in VT to 30 minutes, for a radiator as for a
  floor: the relay must stay on for longer than "Activation delay". With a valve, check its opening
  threshold in VT.
- "Zone ... can never call the boiler": the zone is on, but VT gives no request for heat from it.
  Check the thermostat and its devices in VT.

**The plugin**

- "Some settings could not be used": stored settings that could not be used are back at their
  defaults. The repair names them, a zone by its name. Open the options; "Save and finish" stores the defaults and the repair goes.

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
        Idle --> Heat: the open zones have 100 points together
        Heat --> Idle: the zones in the call have had enough, or no open valve is left to carry the burn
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
- "Why": the reason, in words. For example "One zone has enough points and calls the boiler by itself",
  "The open zones have enough points together", "Zones need heat, but have fewer than 100 points
  together", "The call goes on, but the relays of its zones are off for now: no heat until one is on
  again", "Zones need heat, but the way for the water is not ready yet", "No zone that can call needs
  heat".
- "Control": whether VT follows the plugin: "Versatile Thermostat asks the plugin", "Waiting for
  Versatile Thermostat to ask the plugin", "This Versatile Thermostat cannot ask the plugin",
  "Another plugin decides in Versatile Thermostat" or "Versatile Thermostat's central boiler is
  not set up for the plugin".
- "What Versatile Thermostat's thresholds say" ("Heat" or "No heat") and "Boiler command before
  Versatile Thermostat's last question" ("On" or "Off"), both as they were at VT's last question.
- "Points (the boiler starts at 100)": the points of the open zones together, and "Power threshold from
  Versatile Thermostat (W)": what 100 points are for the zones by per cent.
- The zones: "Zones that count" with each one's way and points, "Zones the call is still for", "Zones
  that count only together with others", "Zones that need heat but are not open", "Zones not
  readable" and "Zones counted".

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
- A restart of Home Assistant or of the plugin keeps the totals. A crash or a power cut may lose
  the last 10 minutes of them. VT's activation delay is not counted.

**One request sensor per zone** (`sensor.zone_boiler_demand_zone_a_request`), named "Zone A
request". Its state is "Needs no heat", "Needs heat" or "Skipped (off, window open or cooling)". It is
unknown while the zone cannot be read, and while no way of calling is chosen for it. A zone gets its
request sensor when VT's central boiler starts counting it. When VT stops counting the zone, its
sensor goes away, and it returns, with the same id, if the zone is counted again. The attributes say
why:

- "Way of calling": "By temperature", "By VT's per cent" or "Not chosen".
- "In the boiler call": for example "Calls the boiler until it has had enough", "Counts together with
  the other zones", "Needs heat, but its valve is closed", "Its valve is open, but not at its
  request: does not count", "Warm enough, does not call". "Needs heat, but the power threshold or its own
  power is missing in VT: does not start the boiler by itself" is said of a zone by per cent.
- "The zone's points", "Own limit" (from where it calls alone, in the zone's way; empty where a zone by
  per cent never does; for one by per cent that may not call alone, the request from which it is "still
  cold"), "Left until it has had enough".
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
zone set to per cent may call the boiler a little later. A zone set to call by temperature calls as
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

- The plugin checks every zone every **30 s**, and about **5 s** after a thermostat changes or VT
  ends a control cycle.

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
- The same settings are in the VTherm Dashboard, in the plugin's tab ([4.5](#45-in-the-vtherm-dashboard)).
- Saved settings work at once. Nothing restarts, and a save does not switch the boiler off.
- Only the values you change are stored; a zone's way of calling is always stored.
- Temperatures are in the unit of your Home Assistant, °C or °F.
- The lines the plugin writes in the menu (what it found, what is left to do) are in Home
  Assistant's system language.

### 12.1 Home

| Setting | Default (range) | What it does | Too low or too high |
|---|---|---|---|
| "Limit" (zones by temperature) | 0.1 °C (0 to 2) | This much too cold, a zone of middle power starts the boiler alone | Lower: the boiler starts sooner and more often. Higher: rooms get colder before it starts. At 0 every zone that is 0.05 °C or more too cold starts it |
| "End above the setpoint by" | 0.1 °C (0 to 0.5) | The zone calls until it is this much above its setpoint | Higher: longer burns and fewer starts, a slightly warmer room. While the regulator holds the room between the start and this end, the boiler stays called |
| "End when the request falls below" (zones by per cent) | 5 % (0 to 50) | The zone calls until it asks for less than this; a new request counts from 2 percentage points more | Higher: the boiler stops sooner. At 0 the zone calls until it asks for nothing |
| "How long the need must last" | 0 minutes (0 to 60) | There must be 100 points for this long, with the valve open | Higher: a short dip starts nothing, but every zone waits longer. VT's "Activation delay" comes on top |
| "How to tell that the water still heats" | "I give the minutes": 5 (0 to 60), or "An entity says that the pump runs" | Only for the sensor "Heat unavailable" ([9.1](#91-heat-unavailable-and-smartpi)), never for the boiler | Too few minutes: SmartPI is told "no heat" while the water still heats. An entity that is not on whenever the pump runs: the sensor changes at the wrong time |

**What starts the boiler for the zones by per cent** is not set here. It is the power threshold in VT's
central boiler; the page shows its value ([4.1](#41-when-the-plugin-calls-the-boiler)).

The more zones, the sooner they start the boiler together: in a home of ten, two rooms short by one step
of the thermometer may be enough.

**The start and the end stay apart by themselves.** With an end of 0 °C a zone calls from 0.1 °C too
cold. By per cent the end must be below every per cent you give for a zone; else the page is not saved.

"How long the need must last" does not suit a thermostat without a per cent that switches itself on and
off: each of its pauses of 2 minutes or more begins the time anew.

### 12.2 Zones

The page lists the zones VT's central boiler counts, with a few words about each. A zone without a way
of calling stands first. Choose one to set it.

| Setting | What it does | What to keep in mind |
|---|---|---|
| "Way of calling" | By temperature or by per cent ([12.3](#123-which-way-for-which-zone)) | It has to be chosen. A thermostat that gives no per cent offers temperature only |
| "May call the boiler alone" | Off: the zone only helps other zones, and adds at most as many points as they have | When only this zone is cold, it gets no heat, not even in frost |
| "Own limit" (by temperature) | "automatic, from the zone's power", or "a value" from 0 to 2 °C: there the zone has 100 points | A higher limit: the zone calls later and adds fewer points |
| "When it calls alone" (by per cent) | "when it reaches VT's power threshold by itself", or "from a per cent you give", 1 to 100 % | The page says from what request the zone reaches the threshold by itself, or that it never does ([4.1](#41-when-the-plugin-calls-the-boiler)) |
| "Heating on when the other zones are done" | Only where the zone may not call alone | "while it is still cold": the boiler heats on while the zone alone would have 100 points; with a radiator too weak for the frost, all day. "never": the zone waits until other zones start the boiler again |

For a zone by per cent that is too small to reach the threshold alone, "still cold" means a request of
100 %. While other zones are heated, a zone that may not call alone is heated with them. Other rooms'
valves do not keep the boiler burning through its pauses.

### 12.3 Which way for which zone

Nothing is chosen for you, and the two ways work together in one home.

**By temperature** fits every thermostat. In the simulator the boiler usually started less often than
with VT's own power threshold and burned longer.

- The room falls a little below its setpoint first. A regulator that heats ahead (SmartPI, TPI) does so
  in vain until its zone is too cold.
- A call may last long. Where the regulator holds the room between the start and the end, the end never
  comes, and the boiler paces itself with the valve open.
- A thermometer that shows steps of 0.1 °C acts in steps: a zone due at 0.13 °C acts at 0.2 °C.
- A thermostat without a per cent can use only this way.

**By per cent** works like VT's power threshold, but only for open zones. It suits you if you want the
boiler to follow the regulators. It needs the power threshold in VT and the power of the zones, and it
takes the regulator at its word:

- The height of the threshold decides most. With a high one the boiler starts late, and the rooms cool
  first ([12.5](#125-how-to-choose-a-limit)).
- A regulator that asks for heat above its setpoint calls the boiler too: TPI does in frost, and SmartPI while
  it learns.
- A zone whose regulator steadily asks for little never starts the boiler alone. A regulator raises its
  request as the room cools.
- A small zone may never reach the threshold alone, not even when it asks for 100 %
  ([4.1](#41-when-the-plugin-calls-the-boiler)).
- One whose request never falls under the end keeps the boiler on all day.

### 12.4 The power of a zone

Enter it in VT, in each thermostat's field "Device power". For a radiator take it from the maker's
data sheet, at your water temperature; a zone with two radiators has the sum of both. For underfloor
heating multiply the floor's area by its watts per square metre from the design.

- **By temperature** only the relation between the zones counts: a zone counts as at least half and at
  most twice a zone of the median power. Without a power it counts as a middle one. A new zone in VT, or a
  power changed there, moves every zone's automatic limit.
- **By per cent** the watts themselves count, against VT's power threshold. Without a power the zone gets
  no points.

No power means: under 20 W, or the value 1 that VT enters itself. For 1 kW enter 1000 W. A repair names
such zones.

### 12.5 How to choose a limit

Start with the defaults for two weeks. Then, if needed, change one thing at a time:

| What you see | Zones by temperature | Zones by per cent |
|---|---|---|
| The boiler starts too often | A higher limit, or a higher end | A higher power threshold in VT |
| Rooms are too cold | A lower limit | A lower power threshold in VT |
| A small zone stays cold | A lower limit of its own | A per cent of its own, for example 30 % |
| One zone calls too eagerly | A higher limit of its own, or it may not call alone | A higher per cent of its own, or it may not call alone |

**Which power threshold to set.** There is no default. Take the smallest zone that is to start the
boiler by itself: its power times the request from which it should, for example 1000 W × 35 % = 350 W.
If you already have a threshold there, check it: now it also decides while the plugin works. It stays
VT's fall-back, and counts shut valves too ([6](#6-safety-who-decides-when)).

Then compare it with the power of all zones together. In the simulator a threshold of about 3 % of that
power kept the rooms warm ([results](../technical/simulator-results.md#39-by-per-cent-against-vts-power-threshold)).
In the smallest home 350 W was 20 % of it, and in mild weather the coldest room was a little too cold for up
to about 70 % of the day. If only one small zone stays cold, give it a per cent of its own instead of lowering the
threshold for all.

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

At the lower setpoint the zone calls less. It gets points again once it needs heat for 16 °C.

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
  "In the boiler call", its points and its own limit. Check that its valve is open long enough, that it
  may call alone, and that the "Activation delay" is not 0 or too long. A relay on too briefly never
  starts it: set a cycle of 30 minutes ([4.3](#43-slow-valves-thermal-actuators-and-the-opening-threshold)).
- **A zone by per cent does not start the boiler.** Check that VT's power threshold is not 0 and that the
  zone has a "Device power". If its power is smaller than the threshold, it never starts the boiler
  alone: give it a per cent of its own ([12.2](#122-zones)).
- **The boiler starts too often.** Give every relay a cycle of 30 minutes, then look at the limits and
  at VT's power threshold ([12.5](#125-how-to-choose-a-limit)).
- **The boiler starts in a warm home.** A zone set to per cent asks for heat above its setpoint: look at
  its regulator ([12.3](#123-which-way-for-which-zone)).
- **The heat call lasts all day.** Often a zone in it never has enough: its radiator is too weak for the
  weather, or its regulator never stops asking. "The call goes on for it" in the zones' sensors shows
  which. Look at its setpoint and its regulator. Or switch off its "May call the boiler alone" and set
  "Heating on when the other zones are done" to "never" ([12.2](#122-zones)).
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
- In a home with zones of both ways a shortage of temperature and a request for heat add up, though they
  are unlike things. The panel shows the points of each zone.
- VT's "Activation delay" is one number for the home. Where the last open valve shuts while another has
  only begun to open, the boiler stops and the delay begins anew.
- A pump run by hot water or a hand is not seen.
- Nothing is kept over a restart: a call begins anew.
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
