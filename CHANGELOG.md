# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions are `MAJOR.MINOR.PATCH`, with
`-beta.N` and `-rc.N` for pre-releases.

## [Unreleased]

These notes describe the whole plugin. It is a beta: it passed its checks on a test Home Assistant,
but has not run for long yet.

### A new name

The plugin was called "VTherm Fine-Grained Demand" in the first beta. Home Assistant sees the new
name as a new integration, so the first beta is not updated. If you have it: note its settings, delete
its entry under Settings → Devices & services, uninstall it in the Marketplace, restart, install the
plugin under the new name and set it up again. Entities, cards and the tab have new ids: change them in
your automations and dashboards. The old history stays with the old entities. In between, VT's own
thresholds decide. Steps: the guide, [Coming from the first
beta](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#from-the-first-beta).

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
