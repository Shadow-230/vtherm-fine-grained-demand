[Polska wersja](README.pl.md)

[![Commit activity on qas][commits-shield]][commits]
[![License][license-shield]][license]
[![HACS][hacs-shield]](#installation)
[![Buy me a coffee][bmc-shield]][bmc]

# Zone Boiler Demand for Versatile Thermostat

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png">
    <img src="docs/images/banner-light.png" alt="Zone Boiler Demand for Versatile Thermostat" width="600">
  </picture>
</p>

<p align="center"><b>
Decides when the boiler heats, zone by zone, from the temperatures or the regulators' requests,
and from the open valves.
</b></p>

> **Once set up, the plugin decides about the boiler, and Versatile Thermostat sends the commands.**
> It needs Versatile Thermostat 13.1.0 or newer: [Requirements](#requirements).
> Please report what you see: [issues][issues].
> Where it stands: [Status](#status) · what comes next: [Roadmap](#roadmap).

**Zone Boiler Demand for Versatile Thermostat** works with [Versatile Thermostat][vt] (VT). It is a
plugin, not part of VT and not made by its authors. It decides, zone by zone, whether the house needs
the boiler now. A zone is one VT thermostat that VT's central boiler counts. The aim: every zone that
needs heat gets it, and the boiler is called only while a zone can really take the heat — no cold
small zone behind a high threshold, no burn while every valve is shut. VT's central
boiler stays in place: it asks the plugin and sends the boiler its commands.

It is **not** a room controller (the rooms stay with VT and its algorithms). It does not set the
boiler's water temperature, does not drive valves, pumps or heat pumps, and sends no data outside
your Home Assistant, unless you let an AI assistant read it.

**One threshold fits few houses.** VT's central boiler starts the boiler on one house-wide
threshold: the number of active devices (valves, switches), or their total power. Set high, a small
zone alone never starts the boiler. Set low, every short call and every slightly open valve starts
it. The plugin looks at each zone on its own: you choose how each one calls, and only open zones count.

<img src="docs/images/problem-en.svg" alt="One high threshold, one low threshold, and zone by zone" width="100%">

# Requirements

| Requirement | Version |
|---|---|
| Home Assistant | 2026.11.0 or later |
| Versatile Thermostat | 13.1.0 or newer: the first release that can ask a plugin about the boiler. As long as 13.1 is only a pre-release, choose **Include pre-releases** for it too. Its central boiler must be set up |
| `vtherm_api` | 0.15.0 or later; Home Assistant installs it with the plugin |
| SmartPI, Auto-TPI | optional; any VT zone algorithm works. A zone whose algorithm does not say how much it asks for calls by temperature only |
| VTherm Dashboard | optional; 0.5.2 or later, before 1.0 |

Any boiler that VT's central boiler can switch will do. The plugin reads VT's zones through VT's own
plugin interface and never switches the boiler itself. What to set up in VT first:
[user guide, section 1][guide-prerequisites].

# Installation

Install the newest release from the [releases page][releases]. In short:

1. Add `Shadow-230/vtherm-zone-boiler-demand` from its link: in the Marketplace (Home Assistant
   2026.11 and later). This button opens it in your Home Assistant:

   [![Open this repository in your Home Assistant's Marketplace][marketplace-badge]][marketplace-link]
2. Install it: Home Assistant offers the newest release. While only betas and release candidates
   are out, first choose **Include pre-releases** in the menu on the plugin's page.
3. Restart Home Assistant.

Do you have the first beta, which had another name? See [the guide][guide-first-beta].

Step by step, and by hand: [user guide, section 2][guide-install]. Then the
[quick start][guide-start] takes you through the setup.

# What it does

- **Decides zone by zone.** Only zones that need heat and have an open valve count. One zone that is
  clearly short of heat starts the boiler, or several that are each a little short.
- **Two ways of calling,** chosen for each zone. **By temperature:** how far it is below its setpoint; a
  zone of middle power starts the boiler alone at 0.1 °C too cold. **By power:** the watts it asks for;
  the open zones together must reach the power threshold set in VT's central boiler, or one zone the
  watts you give it. The boiler starts
  when one way is enough; the two are never added. Until you choose, a zone does not call the boiler,
  and a repair names it.
- **Power counts by itself.** By temperature a stronger zone calls sooner.
- **Heats until the zones have had enough.** Once the boiler runs, it heats until the zones in the
  call have had enough. By temperature: 0.1 °C above the setpoint, or a valve the regulator has shut.
  By power: the open zones together ask for less than the power threshold minus a hysteresis you set (50 W
  to begin with), so with 350 W it starts at 350 W and stops under 300 W.
- **Something else can hold the heating off,** if you choose it: while an entity of yours is on, the plugin
  does not call the boiler.
- **Heat only with an open valve:** the plugin does not call the boiler while VT reports every valve
  shut. Set VT's **Activation delay** to the time the valves need to open.
- **Not every zone has to start the boiler:** a setting for each zone. One that may not call the boiler
  alone gets no heat when only it is cold, not even in frost.
- **A call does not end at its own start.** It is taken back only before the boiler has run, and it
  ends a little past where it began. A relay with a short cycle may make the boiler stop and
  start in every cycle: see [relays in the
  guide](https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#43-slow-valves-thermal-actuators-and-the-opening-threshold).
- **Says why, in words.** The heat call gives the reason for its answer and names the zones that count,
  that are closed and that cannot be read. Each zone has a sensor of its own: what it needs, what it asks
  for and what holds it back.
- **Shows what it changes.** It counts the minutes in which VT's own rule would have heated and the
  plugin did not, and those in which the plugin heated and VT's rule would not have. Home Assistant's
  statistics keep them day by day.
- **Through VT, not around it.** VT sends every command, and its thresholds stay the fall-back: they
  decide whenever the plugin is missing, disabled or has no fresh answer. Keep at least one of them on.
- **Careful with bad data.** A zone whose temperature is older than VT's safety delay does not count.
  When every thermometer is silent, there is no heat.
- **In the VTherm Dashboard,** if you use it: a tile for the house, one for all zones and one on each
  thermostat, and a tab with a gauge for each way and a chart of the last 24 hours. The gauge
  shows where the boiler starts and, by power, where it stops.
- **On your own Home Assistant dashboards:** three cards, the boiler, the chart and the zones, from Home
  Assistant's list of cards. They do not need the VTherm Dashboard.
- **Repairs in plain words** for what needs you: VT's central boiler without commands, both its
  thresholds off, no power threshold for the zones by power, a zone without a way of calling or
  without a power, an Activation delay of 0, a zone far below its setpoint that gets no heat.
- **Boiler timers stay where they belong.** Minimum burn, rest and the delay before stopping are
  not this plugin's. Windows are VT's.
- **The data it makes available:** the heat call with its reason, the agreement with VT's rule, two
  minute counters, for each zone its request, and "Heat unavailable": whether the radiators get no heat
  from the boiler, for a regulator such as SmartPI.
- **For AI assistants,** if you turn it on: four tools that only read the plugin's answer, zones,
  history and settings, also through Home Assistant's MCP server.
- Every option has a cautious default and a text that says what it does and what it risks.

# How it looks

**How the parts fit together.** The plugin reads VT's zones, VT asks the plugin whether to heat, and VT
sends the commands to the boiler.

<img src="docs/images/how-en.svg" alt="The zones, the plugin, Versatile Thermostat's central boiler and the boiler" width="100%">

The pictures below show made-up zones: first the plugin in the real VTherm Dashboard, then its cards.

**Two tiles in the dashboard: the house and one zone.** On the overview: whether heat is needed and why,
a warning when VT does not follow the plugin, how near the boiler is to starting, a small chart of the
last hours, and the zones that count. On a thermostat's page: how much this zone lacks or asks for,
and when the boiler starts.

![The tile for the house with two gauges, one by power and one by temperature, the small chart and the zones, and beside it the tile for one zone](docs/images/dashboard-tiles-en.png)

**The last hours, on the plugin's own tab.** The answer now, how near the boiler is to starting, what
each zone needed over the last 1, 6 or 24 hours, and each zone's temperature, setpoint and reason.

![The tab's page Overview: the answer now, two gauges of how near the boiler is to starting, by power and by temperature, the chart of the last hours and the zones with their temperatures](docs/images/dashboard-overview-en.png)

**Three cards for your own dashboard.** The boiler, the chart of the last hours and the zones. You add
them from Home Assistant's list of cards and set them in its visual editor.

![The three cards side by side: the boiler with two gauges of how near it is to starting, by power and by temperature, the chart of the last hours and the list of the zones](docs/images/cards-en.png)

# Use cases

- **A small zone that stays cold.** A small zone alone never reaches the house-wide threshold. Called by
  temperature, or from watts of its own, it is heated for itself.
- **Two zones that need a little.** Two of one way, each a little short, start the boiler together.
- **A boiler that starts for every slightly open valve.** A valve held open without a request does not
  call the boiler; a zone that is short of heat does.
- **A guest room,** set so that it warms along with the others: it does not start the boiler alone, but
  helps them.
- **Underfloor heating on slow thermal actuators.** VT's **Activation delay** gives the valve time to
  open, and the plugin watches that it stays open, so the water has somewhere to go when the boiler
  starts.
- **Something is wrong with a room.** A radiator that is too small, a valve that is stuck, a sensor in
  a draught: the zone keeps asking, and a repair names it.

# Documentation

Everything a user needs is in the **user guide** — 🇬🇧 [User guide][guide] ·
🇵🇱 [Przewodnik użytkownika][guide-pl]:

| What you want to know | Where in the guide |
|---|---|
| [What you need][guide-prerequisites], [how to install][guide-install], [the first setup][guide-start] | 1–3 |
| [How it works: when the boiler is called, the settings of each zone, slow valves, the dashboard, the cards, AI assistants][guide-how] | 4 |
| [The link with Versatile Thermostat][guide-link] | 5 |
| [Safety: who decides when, and the fall-back][guide-safety] | 6 |
| [What each repair means][guide-repairs] | 7 |
| [The states of control in a diagram][guide-states] | 8 |
| [The entities][guide-entities] | 9 |
| [How often data updates][guide-updates], and [what stays local][guide-local] | 10, 11 |
| [The options and what each one risks][guide-options] | 12 |
| [Automation examples][guide-automations] | 13 |
| [Troubleshooting][guide-troubleshooting] | 14 |
| [Known limitations][guide-limitations] | 15 |
| [Removal][guide-removal] | 16 |

The plans of each release and every other document are listed in the [documentation map][docs-map].

`main` holds the code ready for a release and these documents; the code under development lives
on the [`qas`][qas] branch.

# Status

A release candidate of version 0.1 is out. What is done, in work and to do, item by item, is on one board: the [development plan][plan].

What changes, item by item: [CHANGELOG.md](CHANGELOG.md). Every release is on the
[releases page][releases].

# Roadmap

| Release | Content |
|---|---|
| 0.1 The boiler call | the decision zone by zone through VT, the settings of each zone, the entities, the repairs, the dashboard tiles and tab, the cards for your own dashboards, the data for AI assistants |

No new functions are planned after 0.1. What comes later depends on what you [report][issues]; the ideas
that were dropped, and why, are in the [development plan][plan]. Targets are aims, not commitments.

# Contributing

Contributions are welcome — open pull requests against `qas`. Read
[`CONTRIBUTING.md`][contributing] first: this integration decides when a home's boiler heats, so
every change is small, tested and reviewed.

# ☕ Support

If this plugin is useful to you, you can support its development here:

<a href="https://buymeacoffee.com/shadow23"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy me a coffee" height="50"></a>

# Authors

[@Shadow-230](https://github.com/Shadow-230)

# License

[GNU Affero General Public License v3.0][license] (AGPL-3.0-only): anyone may use,
change and share it for free, and whoever builds it into their own software or offers it over a
network shares their source under the same license.

[vt]: https://github.com/jmcollin78/versatile_thermostat
[qas]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/tree/qas
[contributing]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/CONTRIBUTING.md
[license]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/LICENSE
[releases]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/releases
[issues]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/issues
[commits]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/commits/qas
[plan]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/development/plan.md
[marketplace-link]: https://my.home-assistant.io/redirect/marketplace_repository/?owner=Shadow-230&repository=vtherm-zone-boiler-demand&category=integration
[bmc]: https://buymeacoffee.com/shadow23
[guide]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md
[guide-prerequisites]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#prerequisites
[guide-install]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#installation
[guide-start]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#quick-start
[guide-how]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#how-it-works
[guide-link]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#link-with-vt
[guide-safety]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#safety
[guide-repairs]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#repairs
[guide-states]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#state-diagram
[guide-entities]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#entities
[guide-updates]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#data-updates
[guide-local]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#what-stays-local
[guide-options]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#options-and-risks
[guide-automations]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#automation-examples
[guide-troubleshooting]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#troubleshooting
[guide-limitations]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#known-limitations
[guide-first-beta]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#from-the-first-beta
[guide-removal]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/user-guide/user-guide.md#removal
[guide-pl]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/pl/user-guide/user-guide.md
[docs-map]: https://github.com/Shadow-230/vtherm-zone-boiler-demand/blob/main/docs/en/README.md
[commits-shield]: https://img.shields.io/github/commit-activity/m/Shadow-230/vtherm-zone-boiler-demand/qas.svg?style=for-the-badge
[license-shield]: https://img.shields.io/badge/license-AGPL--3.0-blue.svg?style=for-the-badge
[hacs-shield]: https://img.shields.io/badge/HACS-custom%20repository-orange.svg?style=for-the-badge
[marketplace-badge]: https://my.home-assistant.io/badges/marketplace_repository.svg
[bmc-shield]: https://img.shields.io/badge/buy%20me%20a%20coffee-shadow23-ffdd00.svg?style=for-the-badge&logo=buymeacoffee&logoColor=black
