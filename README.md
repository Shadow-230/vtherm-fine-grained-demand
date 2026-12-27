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
Decides when the boiler heats, zone by zone, from the regulators' requests, the temperatures
and the open valves.
</b></p>

> **Once set up, the plugin decides about the boiler, and Versatile Thermostat sends the commands.**
> It needs Versatile Thermostat 13.1.0 or newer: [Requirements](#requirements).
> Please report what you see: [issues][issues].
> Where it stands: [Status](#status) · what comes next: [Roadmap](#roadmap).

**Zone Boiler Demand for Versatile Thermostat** works with [Versatile Thermostat][vt] (VT). It is a
plugin, not part of VT and not made by its authors. It decides, zone by zone, whether the house needs
the boiler now. A zone is one VT thermostat that VT's central boiler counts. The aim: every zone that
needs heat gets it, and the boiler is called only while a zone can really take the heat — no cold
small zone behind a high threshold, no burn for a valve that is only a little open. VT's central
boiler stays in place: it asks the plugin and sends the boiler its commands.

It is **not** a room controller (the rooms stay with VT and its algorithms). It does not set the
boiler's water temperature, does not drive valves, pumps or heat pumps, and sends no data outside
your Home Assistant.

**One threshold fits few houses.** VT's central boiler starts the boiler on one house-wide
threshold: the number of active devices (valves, switches), or their total power. Set high, a small
zone alone never starts the boiler. Set low, every short call and every slightly open valve starts
it. The plugin looks at each zone on its own instead.

<img src="docs/images/problem-en.svg" alt="One high threshold, one low threshold, and zone by zone" width="100%">

# Requirements

| Requirement | Version |
|---|---|
| Home Assistant | 2026.11.0 or later |
| Versatile Thermostat | 13.1.0 or newer: the first release that can ask a plugin about the boiler. Its central boiler must be set up |
| `vtherm_api` | 0.15.0 or later; Home Assistant installs it with the plugin |
| SmartPI, Auto-TPI | optional; any VT zone algorithm works. A zone whose algorithm gives no demand in percent asks by its temperature alone |
| VTherm Dashboard | optional; 0.5.2 or later, before 1.0 |

Any boiler that VT's central boiler can switch will do. The plugin reads VT's zones through VT's own
plugin interface and never switches the boiler itself. What to set up in VT first:
[user guide, section 1][guide-prerequisites].

# Installation

Install the newest release from the [releases page][releases]. In short:

1. Add `Shadow-230/vtherm-zone-boiler-demand` from its link: in the Marketplace (Home Assistant
   2026.11 and later). This button opens it in your Home Assistant:

   [![Open this repository in your Home Assistant's Marketplace][marketplace-badge]][marketplace-link]
2. Install it: Home Assistant offers the newest release. While only a beta is out, first choose
   **Include pre-releases** in the menu on the plugin's page.
3. Restart Home Assistant.

Do you have the first beta, which had another name? See [the guide][guide-first-beta].

Step by step, and by hand: [user guide, section 2][guide-install]. Then the
[quick start][guide-start] takes you through the setup.

# What it does

- **Decides zone by zone.** Each zone that needs heat has a vote. A zone that stays below its
  setpoint for too long has one, and so has a zone whose regulator asks for almost full power. A zone
  far below its setpoint gets its vote almost at once. A zone that is only a little short has half a
  vote: two such zones start the boiler together, one alone does not.
- **Heats a zone to its setpoint.** A zone that has begun to ask goes on until it is there, not until
  somewhere below it.
- **Starts the boiler only for an open zone.** A zone counts once its valve or relay has been open for
  long enough, so the boiler never starts into a house where every valve is shut. After that,
  a relay's short breaks do not stop it counting. The time can be set for slow thermal actuators or
  fast motorised valves.
- **No flicker.** Every limit has a start and an end, and a change must last before the answer
  follows it.
- **A switch for each zone,** "… may call the boiler", for your automations. Off, the zone does not
  start the boiler alone; it only heats along with the others.
- **Small zones.** If you set the boiler to start only from two votes, a zone you tick has a double
  vote and still starts it alone.
- **Power as one more reason to start,** off unless you give it a value. It adds up the power times the
  demand of the open zones that are short of their setpoint.
- **Says why, in words.** The heat call gives the reason for its answer and names the zones that ask,
  that are closed and that cannot be read. Each zone has a sensor of its own: what it asks, by which
  rule, and what holds it back.
- **Shows what it changes.** It counts the minutes in which VT's own rule would have heated and the
  plugin did not, and those in which the plugin heated and VT's rule would not have. Home Assistant's
  statistics keep them day by day.
- **Through VT, not around it.** VT sends every command, and its thresholds stay the fall-back: they
  decide whenever the plugin is missing, disabled or has no fresh answer. Keep at least one of them on.
- **Careful with bad data.** A zone whose temperature is older than VT's safety delay, or that is in
  VT's safety mode, asks for nothing.
- **In the VTherm Dashboard,** if you use it: a tile for the house, one for all zones and one on each
  thermostat, and a tab with the votes and a chart of the last 24 hours.
- **On your own Home Assistant dashboards:** three cards, the boiler, the chart and the zones, from Home
  Assistant's list of cards. They do not need the VTherm Dashboard.
- **Repairs in plain words** for what needs you: VT's central boiler without commands, both its
  thresholds off, a zone that cannot be read, one that keeps asking for heat, one that never opens
  for long enough.
- **Boiler timers stay where they belong.** Minimum burn, rest and the delay before stopping are
  not this plugin's. Windows are VT's.
- **The data it makes available:** the heat call with its reason, the agreement with VT's rule, two
  minute counters, for each zone its request and its switch, and "Heat unavailable": whether the
  radiators get no heat from the boiler, for a regulator such as SmartPI.
- Every option has a cautious default and a text that says what it does and what it risks.

# How it looks

**How the parts fit together.** The plugin reads VT's zones, VT asks the plugin whether to heat, and VT
sends the commands to the boiler.

<img src="docs/images/how-en.svg" alt="The zones, the plugin, Versatile Thermostat's central boiler and the boiler" width="100%">

The pictures below show made-up zones: first the plugin in the real VTherm Dashboard, then its cards.

**The house, on the dashboard's overview.** Whether heat is needed and why, a warning when VT does
not follow the plugin, a gauge of the votes with the point where the boiler starts, a small chart of
the last hours, and the names of the zones that count. A link opens the plugin's own page, "Overview".

![The tile for the house: heat needed, the gauge of the votes, a small chart of the last hours and the zones that count](docs/images/dashboard-house-en.png)

**The last hours, on the plugin's own tab.** The answer now, the votes and the point where the boiler
starts, what each zone asked over the last 1, 6 or 24 hours, and each zone's temperature, setpoint and
reason.

![The tab's page Overview: the answer now, the gauge of the votes, the chart of the last hours and the zones with their temperatures](docs/images/dashboard-overview-en.png)

**One zone, on its thermostat's page.** Whether this zone asks for heat, why, and from where it
would.

<img src="docs/images/dashboard-zone-en.png" alt="The tile for one zone: it asks for heat, with its demand and how far it is below its setpoint" width="340">

**Three cards for your own dashboard.** The boiler, the chart of the last hours and the zones. You add
them from Home Assistant's list of cards and set them in its visual editor.

![The three cards side by side: the boiler with the gauge of the votes, the chart of the last hours and the list of the zones](docs/images/cards-en.png)

# Use cases

- **A small zone that stays cold.** A small zone alone never reaches the house-wide threshold.
  With the plugin it asks for itself, and gets the boiler.
- **A boiler that starts for every slightly open valve.** Warm zones that hold their valves a little
  open do not call the boiler; a zone that is really short of heat does.
- **A guest room, or an office used at set hours.** An automation turns off the zone's switch while
  nobody uses the room: it heats along with the others, but does not start the boiler alone.
- **Underfloor heating on slow thermal actuators.** The zone counts only once its valve has had time
  to open, so the water has somewhere to go when the boiler starts.
- **Something is wrong with a room.** A radiator that is too small, a valve that is stuck, a sensor in
  a draught: the zone keeps asking, and a repair names it.

# Documentation

Everything a user needs is in the **user guide** — 🇬🇧 [User guide][guide] ·
🇵🇱 [Przewodnik użytkownika][guide-pl]:

| What you want to know | Where in the guide |
|---|---|
| [What you need][guide-prerequisites], [how to install][guide-install], [the first setup][guide-start] | 1–3 |
| [How it works: when the boiler is called, the switch for each zone, slow valves, the dashboard, the cards][guide-how] | 4 |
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

The first beta of version 0.1 is out. What is done, in work and to do, item by item, is on one board: the [development plan][plan].

What changes, item by item: [CHANGELOG.md](CHANGELOG.md). Every release is on the
[releases page][releases].

# Roadmap

| Release | Content |
|---|---|
| 0.1 The boiler call | the decision zone by zone through VT, the switch for each zone, the entities, the repairs, the dashboard tiles and tab, the cards for your own dashboards |
| Later, in an order set when planned | limits that adjust themselves, off by default; a notice when the boiler call changes too often |

Targets are aims, not commitments.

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
