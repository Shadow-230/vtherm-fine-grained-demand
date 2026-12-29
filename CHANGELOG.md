# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions are `MAJOR.MINOR.PATCH`, with
`-beta.N` and `-rc.N` for pre-releases.

## [Unreleased]

### Changed

- **After the update choose the way of calling of every zone under "Zones".** Until you do, the
  boiler is not called, VT's thresholds do not take over, and the house may get cold.
- **When the boiler starts:** every zone that needs heat and has its valve open gets points, and the
  boiler starts when the zones have 100 points together, for one zone or for several. Before: votes,
  waiting times and a request of 95 %. The guide, section
  [4.1](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#41-when-the-plugin-calls-the-boiler), explains it.
- **Two ways of calling,** chosen for each zone. Before: one rule for all.
  - **By temperature:** a zone of middle power has 100 points when it is 0.1 °C too cold, a stronger one
    sooner, a weaker one later.
  - **By per cent:** a zone's power times the request of its regulator. 100 points are the power
    threshold set in VT's central boiler. Only open zones count. A zone can have a per cent of its own:
    from it the zone calls alone; below it, it only helps others, even when its power would be enough.
- **For zones by per cent set the power threshold in VT's central boiler:** its entity "Power
  activation threshold" (VT starts with 0, off). Before, it was only VT's fall-back; now it also decides
  while the plugin works. There is no default: take the smallest zone that is to start the boiler by
  itself, its power times the request from which it should (1000 W × 35 % = 350 W). Check a threshold
  you already have. Without one, these zones start the boiler only from a per cent of their own, and a
  repair says so. While the plugin does not work, VT decides by this threshold and also counts zones
  whose valves are shut, so the boiler may run with every valve shut. VT's own guide advises against
  this threshold for valves. If that worries you, leave it at 0 and let zones call by temperature, or
  give each zone a per cent of its own.
- **When it stops:** once the boiler runs, it heats until the zones in the call have had enough:
  0.1 °C above the setpoint, a request under 5 %, or a valve that their regulator has shut. Before:
  a regulator's request ended under 30 %.
- **Power counts by itself.** Before: a separate rule that was off. Enter "Device power" in every
  thermostat in Versatile Thermostat.
- **VT's "Activation delay" is the valves' time,** and the plugin has no such time of its own. Set it to
  the time your slowest valve needs to open, about 3 minutes for many. **The advice to set it to 0 no
  longer holds.** See the guide, section
  [4.3](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#43-slow-valves-thermal-actuators-and-the-opening-threshold).
- **Relays:** give every thermostat on a relay that calls the boiler a cycle of 30 minutes, radiators
  too. With a shorter one a zone may never start the boiler.
- **The switches of the zones are gone:** "May call the boiler alone" is now a setting of the zone.
  Change the automations that used the switches, and delete those left "unavailable" by hand. After
  the update every zone may call alone; turn that off again where a switch was off.
- **New settings, "Home" and "Zones":** of the earlier ones only the boiler pump's entity and the
  minutes the water still heats stay. Open the options after the update. See the guide, section
  [12](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#options-and-risks).
- **The entities' attributes changed:** the heat call now has "points" and "vt_power_threshold", and
  each zone its way, points and own limit. Before: votes, the power rule and waiting times. Change the
  templates and automations that read them.
- **The dashboard and the cards** show the points together, each zone's way and points, and what is left
  of a running call. Before: votes and power. Refresh the page in the browser after the update.
- **The chart of the last 24 hours starts again** after the update: the old one counted votes.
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
  zone that cannot call by per cent, "No zone says whether its valve is open", "No thermometer reports any
  more", and a zone far below its setpoint that gets no heat.
- **Gone:** "The boiler's start delays add up".

### Tested, and its limits

- Tested automatically on Home Assistant 2026.11.0 and 2026.12.2 with VT 13.1.0, and in a simulator of
  several model houses. The default values have not been measured in a real house.
- On a test Home Assistant (2026.12.1, VT 13.1.0) every check that was run passed: calling by
  temperature, zones of different power, valves that open part way, the update from the second beta, and
  the tools for AI assistants. With SmartPI it ran for about two hours without an error; that is too short
  to say how well it heats.
- In the simulator, zones by per cent were as warm as with VT's own threshold of the same height, or
  warmer, with about as many starts of the boiler, a few more at a high threshold. A high threshold
  leaves rooms colder: at 350 W the smallest home was too cold, with either rule. See the
  [simulator results](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/technical/simulator-results.md#39-by-per-cent-against-vts-power-threshold).
- Not checked on a Home Assistant yet: calling by per cent against VT's power threshold, a long run, a
  thermostat that gives no per cent, VT refusing the plugin, and the AI tools with a real language model or
  by voice.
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
