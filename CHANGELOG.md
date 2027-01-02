# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions are `MAJOR.MINOR.PATCH`, with
`-beta.N` and `-rc.N` for pre-releases.

## [Unreleased]

The first full release. These notes describe the whole plugin; if you have a beta or a release candidate,
read "Updating" and "Changed since the second release candidate" too.

### What it is

Zone Boiler Demand for Versatile Thermostat works with
[Versatile Thermostat](https://github.com/jmcollin78/versatile_thermostat) (VT). It decides, zone by
zone, whether the house needs the boiler now. A zone is one VT thermostat that VT's central boiler
counts. The aim: every zone that needs heat gets it, and the boiler is called only while a zone can
really take the heat. VT still sends the boiler its commands. It is not a room controller, it does not
set the boiler's water temperature, and it sends no data outside your Home Assistant, unless you let an
AI assistant read it.

### What it does

- **Decides zone by zone.** Only zones that need heat and have an open valve count. One zone that is
  clearly short of heat starts the boiler, or several that are each a little short.
- **Two ways of calling,** chosen for each zone; the two are never added.
  - **By temperature:** how far the zone is below its setpoint. One of middle power starts the boiler alone
    when it is 0.1 °C too cold, a stronger one sooner, a weaker one later.
  - **By power:** the watts it asks for. The open zones together must reach the power threshold set in VT's
    central boiler, or one zone the watts you give it.
- **Heats until the zones have had enough:** by temperature 0.1 °C above the setpoint; by power until the
  open zones ask for less than the threshold minus a hysteresis (50 W to begin with).
- **Not every zone has to start the boiler.** One that may not call it alone only helps others, and gets no
  heat when only it is cold, not even in frost.
- **Something else can hold the heating off:** while an entity you choose is on, the plugin does not call
  the boiler. Never choose one that is on while the boiler heats, or only because nothing calls it: the
  boiler might never start.
- **Says why:** the heat call gives its reason, each zone has a sensor of its own, and counters show how
  long the plugin and VT's own rule differed.
- **"Heat unavailable":** a sensor that tells a regulator such as SmartPI when the radiators get no heat
  from the boiler.
- **VT's thresholds stay as the reserve:** they decide whenever the plugin is disabled or does not work.
- **On your dashboards:** tiles and a tab in the VTherm Dashboard, where it is installed, and three cards
  for Home Assistant's own dashboards.
- **For AI assistants,** if you turn it on: four tools that only read the plugin's answer, zones, history
  and settings.
- **Repairs in plain words** for what needs you.
- In English and Polish; every option has a cautious default and a text that says what it does and what
  it risks.

### How it looks

Made-up zones: the plugin's tab in the VTherm Dashboard, and the three cards.

![The plugin's tab: the answer now, the two gauges, the chart of the last hours and the zones](https://raw.githubusercontent.com/Shadow-230/vtherm-zone-boiler-demand/v0.1.0/docs/images/dashboard-overview-en.png)

![The three cards: the boiler with the two gauges, the chart of the last hours and the list of the zones](https://raw.githubusercontent.com/Shadow-230/vtherm-zone-boiler-demand/v0.1.0/docs/images/cards-en.png)

More in the [README](https://github.com/Shadow-230/vtherm-zone-boiler-demand#how-it-looks).

### Requirements

- Home Assistant 2026.11.0 or later.
- Versatile Thermostat 14.0.0 or newer, the first regular release that can ask a plugin about the boiler,
  with its central boiler set up. With an older regular release the plugin does not control the boiler, and a
  repair says so.
- The VTherm Dashboard, where you use it: 0.6.0 or later, as VT 14 asks, before 1.0.
- `vtherm_api` 0.15.0 or later: Home Assistant installs it with the plugin.

### Installing

1. In VT:
   - keep at least one of the central boiler's thresholds on;
   - for zones that are to call by power set the entity "Power activation threshold": it starts at 0, which
     is off, and then such a zone starts the boiler only with an "Alone from" of its own;
   - set the **Activation delay** to the time your slowest valve needs to open, never 0;
   - enter **Device power** in every thermostat;
   - give every thermostat on a relay a cycle of 30 minutes. With a shorter one the zone may never start the
     boiler: the guide, section
     [4.3](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#43-slow-valves-thermal-actuators-and-the-opening-threshold).
2. Add `Shadow-230/vtherm-zone-boiler-demand` in the Marketplace, install it and restart Home Assistant.
3. Add the integration. Confirm the page "Home", choose under "Zones" how each zone calls the boiler, and
   then "Create". From that moment the plugin decides about the boiler.

Step by step: the user guide, sections [2 (installation)](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#installation) and
[3 (quick start)](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#quick-start).

### Updating

- **Update Versatile Thermostat to 14.0.0 too,** and the VTherm Dashboard, where you use it, to 0.6.0.
  Install all the updates, then restart Home Assistant once.
- **From a release candidate or the third beta:** your settings stay. What the candidates changed is in the
  notes of the [first](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-rc.1) and the
  [second](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-rc.2). From the third
  beta look once at the new hysteresis on the page "Home".
- **From the second beta:** no zone has a way of calling after the update, so the boiler is not called and
  VT's thresholds do not take over. At once open the plugin's options, choose the way of every zone under
  "Zones", and end with "Save and finish". Much else changed, the "Activation delay" and the zones' switches
  among it: read the [notes of the third beta](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-beta.3)
  first.
- **From the first beta,** which had another name: uninstall it and install the plugin again. The guide,
  section [2.1](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#from-the-first-beta), gives the steps.

### Changed since the second release candidate

- **Versatile Thermostat 14.0.0 or newer is needed,** a regular release. Before: 13.1.0, which came out only
  as a pre-release.
- **Something else can hold the heating off:** a new optional field on the page "Home", for a
  `binary_sensor`, an `input_boolean` or a `switch`. While that entity is on, the plugin does not call the
  boiler, and where zones need heat "Why" says so. Two repairs tell of an entity that cannot be read for an
  hour and of a zone far too cold while the heating is held off. Before: nothing could hold it. It is empty
  by default, so there is nothing to do after the update.
- **A zone that needs heat with its radiator head switched off says so.** The zone's tile, the house tile
  and the page "Overview" name the head, also where its valve still reports open or the head goes off while
  the boiler heats for the zone. Before: "Needs heat, but its valve is closed", or "Calls the boiler". What
  the plugin decides does not change: the boiler is not called for such a zone, and stops unless another zone
  keeps it running.
- **By temperature a zone says that it is not known whether its valve is open** also when its radiator head or
  valve becomes unavailable while the boiler heats for it. Before, until it left the call: "Calls the boiler".
  The boiler stops after 2 minutes, as before, unless another zone keeps it running.
- **The line "Heating now" on the house tile,** shown while the plugin does not decide, follows VT's own
  mark, so a thermostat whose valve is merely open is not listed. Before, with VT 14: every thermostat with
  an open valve.

### Tested, and its limits

- Tested automatically on Home Assistant 2026.11.0 and 2026.12.2 with VT 14.0.0, and in a
  simulator of several model houses. The present end of a call by power was not simulated, and the default
  values have not been measured in a real house.
- On a test Home Assistant (2026.12.1) the boiler was called and stopped as it should be in every check that
  was run, most of them with VT 13.1.0, a pre-release. With VT 14.0.0 these passed:
  - a radiator head that is switched off, or becomes unavailable (a state set by hand), while the boiler heats
    for its zone: the boiler stops, after 2 seconds and after about 2 minutes, and the texts say why;
  - a `binary_sensor` and a `switch` that hold the heating off: the boiler stops within a second, and comes
    back after VT's own start delay;
  - the entity that holds the heating off while it is unavailable, and a restart of Home Assistant during the
    hold: the boiler did not come on in that restart;
  - the house's tile, the thermostat's tile and the plugin's "Overview" in the VTherm Dashboard 0.6.0.
- **A run of 24 hours by power with SmartPI and VT 14.0.0 is still going on.** It is too early to say how
  often the boiler starts, so 50 W is only a value to begin with. What the run finds will be mended in a later
  version.
- Not checked on a Home Assistant yet:
  - a long run by power with Auto TPI;
  - the plugin's "Settings" page in the VTherm Dashboard 0.6.0;
  - zones by power without "Device power", a home's power sensor in kW, and temperatures in °F;
  - a thermostat that does not say how much it asks for, and VT refusing the plugin;
  - clicking through all the settings in a browser;
  - the tools for AI assistants with watts, with a real language model or by voice.
- If the boiler does not do what you expect, disable the plugin: VT's thresholds take over. Please
  [report it](https://github.com/Shadow-230/vtherm-zone-boiler-demand/issues).
- If every temperature sensor is silent for longer than VT's safety delay, the boiler is not called.
  Mind this where frost can reach the house.

## [0.1.0-rc.2] - 2026-12-31

### Changed

- **By power only zones with an open valve hold a call,** as only they start one. While a relay is in its
  pause, its zone's watts count neither in the sum nor for its own "Alone from", and "Power the zones ask
  for" leaves them out. Before: they held the call through the pause, so the boiler could heat on for a zone
  whose valve was shut. A pause shorter than VT's **Activation delay** still counts as open. By temperature
  nothing changes.
  - **After the update** the boiler may stop, and start again, more often where zones by power are on relays.
    A larger hysteresis helps where other zones with open valves go on asking. For a zone on a relay that
    mostly heats alone choose "by temperature": there the call goes on through the pause.
  - A zone by power that may not call alone is heated on "while it is still cold" only until its valve shuts.
  - Where the open zones ask for too little and only shut ones would make it enough, "Why" now says so:
    "Zones need heat, but together not yet enough to start the boiler". Before: "… the way for the water is
    not ready yet".

## [0.1.0-rc.1] - 2026-12-30

### Changed

- **Updating from the second beta?** Read the
  [notes of the third](https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases/tag/v0.1.0-beta.3)
  first: until you choose how every zone calls the boiler, it is not called. From the third beta the
  update keeps your settings.
- **By power the call now ends in watts.** The zones hold it until together they ask for less than VT's
  power threshold minus a hysteresis, a new setting on the page "Home" (50 W to begin with, 0 for none).
  With a threshold of 350 W the boiler starts at 350 W and stops under 300 W. A zone "also alone, from a
  given power" ends the same way under its own watts. Before: each zone was heated until it asked for less
  than 5 % of its power. By temperature nothing changes.
  - **After the update** look at the hysteresis once. With a threshold, or an "Alone from", of 50 W or
    less set a smaller one, or the call goes on until the zones ask for nothing. If the boiler starts and
    stops often near the threshold, set a larger one.
  - By power the boiler may stop earlier than before, and with a low threshold later.
- **By power every request counts,** however small, and "Alone from" can be any whole number of watts from
  1 on. Before: both only from 7 % of the zone's power.
- **Many zones can be set at once.** Under "Zones" open "Many zones at once", tick a group, choose how it
  calls the boiler, and "Apply"; then take the next group. Before: each zone only on its own page. See the
  guide, section
  [12.2](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#122-zones).
- **The chart of the last hours shows where a call by power ends,** as a thin line under the start. The
  hours before the update have none. Before: only the start.
- **The zones' attribute `to_end_w` is gone.** `end_w` is the level under which the call ends, not the
  watts left: a zone has it while its own watts hold the call, the heat call has it for the zones
  together. Change the templates and automations that used the old one.

### Fixed

- **The gauge always shows where the boiler starts,** also while it runs, and by power also under how many
  watts it stops. The start stands in the middle, and the arc has one colour. Before: the mark was gone
  once the boiler had run. Refresh the page in the browser after the update.
- **A zone whose radiator heads are all off does not start the boiler, with VT 14 too.** Where VT drives
  the heads' valves, its first beta of 14 goes by the valves alone, so a head that was off or
  unavailable, with its valve still reported open, could start the boiler. With VT 13.1 nothing changes.

### Tested, and its limits

- **VT 13.1.0 or newer is needed, so far only a pre-release:** choose **Include pre-releases** for VT too.
  With VT 13.0.2, the newest regular release, the plugin installs but does not decide about the boiler:
  VT's own thresholds do, as without it, and a repair says so.
- Tested automatically on Home Assistant 2026.11.0 and 2026.12.2 with VT 13.1.0; the tests beside the real
  VT passed with 13.1.1 too. On a test Home Assistant every check of these changes passed, the update from
  the third beta too: it keeps the settings and the chart.
- VT 14 is only a first beta: with it the automatic tests beside the real VT were run, but not a test
  Home Assistant.
- Not checked yet: a long run by power with SmartPI or Auto TPI. So 50 W is only a value to begin with, not
  a measured one.

## [0.1.0-beta.3] - 2026-12-29

### Changed

- **After the update from the second beta open the plugin's options, choose the way of calling of every
  zone under "Zones", and end with "Save and finish".** Until you do, the boiler is not called, VT's
  thresholds do not take over, and the house may get cold.
- **When the boiler starts:** each zone calls in one of two ways, and the boiler starts when the open
  zones of one way are enough. The two are never added. Before: votes, waiting times and a request of
  95 %. The guide, section
  [4.1](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#41-when-the-plugin-calls-the-boiler), explains it.
  - **By temperature:** a zone of middle power starts the boiler alone when it is 0.1 °C too cold, a
    stronger one sooner, a weaker one later; several zones need less each.
  - **By power:** the open zones together ask for at least VT's power threshold, in watts (a zone's
    "Device power" times what its regulator asks for). For each zone choose: together with others, also
    alone from watts you give, or never alone.
- **Enter "Device power" in every thermostat in Versatile Thermostat.** Without it a zone by power never
  starts the boiler; a zone by temperature counts as one of middle power. Before, power counted only by a
  separate rule that was off.
- **For zones by power set the power threshold in VT's central boiler:** its entity "Power activation
  threshold" (VT starts with 0, off). Check one you already have: before, it was only VT's fall-back, now
  it also decides while the plugin works. There is no default: take the watts the smallest zone that is
  to start the boiler by itself should ask for. A zone with less power than the threshold never starts
  the boiler by itself: give it "Alone from". With the threshold off only zones with "Alone from" start
  the boiler by power, and a repair says so. A change of it is noticed within 30 seconds. While the
  plugin does not work, VT decides by it and counts shut valves too: see the guide, section
  [6](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#6-safety-who-decides-when).
- **When it stops:** once the boiler runs, it heats until the zones in the call have had enough: by
  temperature 0.1 °C above the setpoint, by power a regulator that asks for almost nothing; either way
  also a valve that the regulator has shut. Before: a request under 30 % in a zone that had reached its
  setpoint.
- **VT's "Activation delay" is the valves' time.** Set it to the time your slowest valve needs to open,
  about 3 minutes for many. **The advice to set it to 0 no longer holds.** See the guide, section
  [4.3](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#43-slow-valves-thermal-actuators-and-the-opening-threshold).
- **Relays:** give every thermostat on a relay that calls the boiler a cycle of 30 minutes, radiators
  too. With a shorter one a zone may never start the boiler.
- **The switches of the zones are gone:** whether a zone may call the boiler alone is now one of its
  settings. Where a switch was off, turn "May call the boiler alone" off, or by power choose "never
  alone, only helps others". Such a zone helps only zones of its own way, and while it is still cold the
  boiler heats on for it when the others are done; "Heating on when the other zones are done" changes
  that. Change the automations that used the switches, and delete those left "unavailable" by hand.
- **New settings, "Home" and "Zones":** of the earlier ones only the boiler pump's entity and the
  minutes the water still heats stay. See the guide, section
  [12](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#options-and-risks).
- **The entities' attributes changed:** the heat call now has "asked_w" and "vt_power_threshold", and
  each zone its way and, by power, its watts. Before: votes, the power rule and waiting times. Change the
  templates and automations that read them.
- **The dashboard and the cards** show how near each way is to a start, each zone's watts or shortfall,
  and what is left of a running call. Before: votes and power. Refresh the page in the browser after the
  update. The chart of the last 24 hours starts again: the old one counted votes.
- **For AI assistants:** four tools that only read the plugin's answer, zones, history and settings,
  also through Home Assistant's MCP server. Before: none. They are off until you expose one of the
  plugin's entities (if you already did, they are on after the update); a zone is named only where
  its thermostat is exposed, and what a tool answers goes to the AI provider you chose. See the guide,
  section
  [4.7](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#47-ai-assistants-mcp).

### Diagnostics

- **New repairs:** "Choose how these zones call the boiler", "Versatile Thermostat's power threshold is
  off", "Versatile Thermostat's power threshold is out of reach", "Zones without a power do not start the
  boiler", "The power of some zones is not given", "The boiler may start before the valves are open", a
  zone that cannot call by power, "No zone says whether its valve is open", "No thermometer reports any
  more", and a zone far below its setpoint that gets no heat.
- **Gone:** "The boiler's start delays add up".

### Tested, and its limits

- Tested automatically on Home Assistant 2026.11.0 and 2026.12.2 with VT 13.1.0, and in a simulator of
  several model houses. The default values have not been measured in a real house.
- On a test Home Assistant (2026.12.1, VT 13.1.0) every check that was run passed: calling by power
  (together, alone from given watts, never alone), both ways in one home, a power threshold that is off,
  out of reach or changed, the limits of the settings, and the panel with its cards. Valves that open
  part way, the update from the second beta and the tools for AI assistants passed there in an earlier
  form of the rule. These were short checks, of an hour or two.
- **Not checked on a Home Assistant yet:**
  - calling by power over a longer time with SmartPI or Auto TPI: with SmartPI there was one start only;
  - zones by power without "Device power", and a home's power sensor in kW;
  - the tools for AI assistants with watts, with a real language model or by voice;
  - temperatures in °F, and clicking through the settings in a browser;
  - a thermostat that does not say how much it asks for, and VT refusing the plugin.
- In the simulator, zones by power were as warm as with VT's own threshold of the same height, or
  warmer, with about as many starts of the boiler, a few more at a high threshold. A high threshold
  leaves rooms colder: at 350 W the smallest home was too cold, with either rule
  ([results](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/technical/simulator-results.md#39-by-power-against-vts-power-threshold)).
- In a home with both ways a room just short of its limit usually waits 3 to 25 minutes longer, and a small
  room by power up to 3 hours where a large zone by temperature has a high limit of its own: give the
  small one "Alone from" ([results](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/technical/simulator-results.md#310-both-ways-in-one-home)).
- If the boiler does not do what you expect, disable the plugin: VT's thresholds take over. Please
  [report it](https://github.com/Shadow-230/vtherm-zone-boiler-demand/issues).

## [0.1.0-beta.2] - 2026-12-27

These notes describe the whole plugin. It is a beta: it passed its checks on a test Home Assistant,
but has not run for long yet.

### A new name

The first beta was called "VTherm Fine-Grained Demand". For Home Assistant the new name is a new
integration, so the first beta cannot be updated: uninstall it, install the plugin and set it up again.
Check VT's thresholds first: they decide in between. The entities and the cards have new ids. The steps
are in the guide, section [2.1](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#from-the-first-beta).

### What it is

Zone Boiler Demand for Versatile Thermostat works with
[Versatile Thermostat](https://github.com/jmcollin78/versatile_thermostat) (VT). It decides, zone by
zone, whether the house needs the boiler now. A zone is one VT thermostat that VT's central boiler
counts. The aim: every zone that needs heat gets it, and the boiler is called only while a zone can
really take the heat. VT still sends the boiler its commands. It is not a room controller, it does not
set the boiler's water temperature, and it sends no data outside your Home Assistant.

### What it does

- **Decides zone by zone.** A zone asks when it stays too cold or when its regulator wants almost full
  power, and goes on until it has reached its setpoint.
- **Starts the boiler only for an open zone:** a valve or relay must have been open long enough for the
  water to flow.
- **A switch for each zone,** "… may call the boiler": off, the zone does not start the boiler alone.
  A switch left off can leave a room cold.
- **Says why:** the heat call gives its reason, each zone has a sensor of its own, and counters show how
  long the plugin and VT's own rule differed.
- **"Heat unavailable":** a sensor that tells a regulator such as SmartPI when the radiators get no heat
  from the boiler.
- **VT's thresholds stay as the reserve:** they decide whenever the plugin is disabled or does not work.
- **On your dashboards:** tiles and a tab in the VTherm Dashboard, where it is installed, and three cards
  for Home Assistant's own dashboards.
- **Repairs in plain words** for what needs you.
- In English and Polish; every option has a cautious default and a text that says what it does and what
  it risks.

### How it looks

Made-up zones: the plugin's tab in the VTherm Dashboard, and the three cards.

![The plugin's tab: the answer now, the votes, the chart of the last hours and the zones](https://raw.githubusercontent.com/Shadow-230/vtherm-zone-boiler-demand/v0.1.0-beta.2/docs/images/dashboard-overview-en.png)

![The three cards: the boiler with the votes, the chart of the last hours and the list of the zones](https://raw.githubusercontent.com/Shadow-230/vtherm-zone-boiler-demand/v0.1.0-beta.2/docs/images/cards-en.png)

More in the [README](https://github.com/Shadow-230/vtherm-zone-boiler-demand#how-it-looks).

### Requirements

- Home Assistant 2026.11.0 or later.
- Versatile Thermostat 13.1.0 or newer, with its central boiler set up. As long as 13.1.0 is a
  pre-release, choose **Include pre-releases** for it in the Marketplace. With an older VT the plugin
  does not control the boiler, and a repair says so.
- The VTherm Dashboard, where you use it: 0.5.2 or later, before 1.0.

### Installing

1. In VT, keep at least one of the central boiler's thresholds on. For a zone on a relay, set a cycle of 30
   minutes: the guide, section [4.3](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#43-slow-valves-thermal-actuators-and-the-opening-threshold), says why.
2. Add `Shadow-230/vtherm-zone-boiler-demand` in the Marketplace, choose **Include pre-releases** in the
   menu on the plugin's page, install it and restart Home Assistant.
3. Add the integration and go through its menu. Once you choose "Create", the plugin decides about the
   boiler.

Step by step: the user guide, sections [2 (installation)](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#installation) and
[3 (quick start)](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#quick-start).

### Tested, and its limits

- Tested automatically on Home Assistant 2026.11.0 and 2026.12.2 with VT 13.1.0, and in a simulator of
  several model houses. The default values have not been measured in a real house.
- On a test Home Assistant (2026.12.1, with VT 13.0.2 and 13.1.0) every check that was run passed. Not
  checked there yet: a long run, control with SmartPI, a request that ends at exactly 30 %, and VT
  refusing the plugin.
- If the boiler does not do what you expect, disable the plugin: VT's thresholds take over. Please
  [report it](https://github.com/Shadow-230/vtherm-zone-boiler-demand/issues).
- If every temperature sensor is silent for longer than VT's safety delay, the boiler is not called.
  Mind this where frost can reach the house.
