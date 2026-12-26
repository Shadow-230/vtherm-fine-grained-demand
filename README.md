[Polska wersja](README.pl.md)

[![Commit activity on qas][commits-shield]][commits]
[![License][license-shield]][license]
[![HACS][hacs-shield]](#installation)
[![Buy me a coffee][bmc-shield]][bmc]

# VTherm Fine-Grained Demand

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png">
    <img src="docs/images/banner-light.png" alt="VTherm Fine-Grained Demand" width="600">
  </picture>
</p>

<p align="center"><b>
Decides when the boiler heats, zone by zone, from what Versatile Thermostat's zones really need.
</b></p>

> **For now the plugin only observes.**
> It shows what it would decide beside what Versatile Thermostat does, and controls nothing:
> your heating goes on as before. Control is built and waits for a Versatile Thermostat release
> that can ask a plugin about the boiler; none up to 13.0.2 can.
> Please report what you see: [issues][issues].
> Where it stands: [Status](#status) · what comes next: [Roadmap](#roadmap).

**VTherm Fine-Grained Demand** is a plugin for [Versatile Thermostat][vt] (VT) — not part of VT and
not made by its authors — that works out, zone by zone, whether the house needs the boiler now. A
zone is one VT thermostat that VT's central boiler counts. The aim: every zone that needs heat gets
it, and the boiler is called only while a zone can really take the heat — no cold small zone behind
a high threshold, no burn for a valve that is only a little open. VT's central boiler stays in
place: it sends the boiler its commands, today on its own thresholds, later on the plugin's answer.

It is **not** a room controller (the rooms stay with VT and its algorithms). It does not set the
boiler's water temperature, does not drive valves, pumps or heat pumps, and sends no data outside
your Home Assistant.

**One threshold fits few houses.** VT's central boiler starts the boiler on one house-wide
threshold: the number of active devices (valves, switches), or their total power. Set high, a small
zone alone never starts the boiler. Set low, every short call and every slightly open valve starts
it. The plugin judges each zone instead.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/problem-en-dark.svg">
  <img src="docs/images/problem-en-light.svg" alt="One high threshold, one low threshold, and zone by zone" width="100%">
</picture>

# Requirements

| Requirement | Version |
|---|---|
| Home Assistant | 2026.11.0 or later — the newest VT (13.0.2) needs it |
| Versatile Thermostat | with its central boiler set up; the plugin is tested on the newest VT, now 13.0.2. For control, a release that can ask a plugin about the boiler: none up to 13.0.2 can |
| `vtherm_api` | 0.14.1 or later, installed with VT and the plugin |
| SmartPI, Auto-TPI | optional; any VT zone algorithm works. A zone whose algorithm gives no demand in percent asks by its temperature alone |
| VTherm Dashboard | optional; the plugin's tiles for it come with control (0.5.2 or later, before 1.0) |
| Smart Boiler | optional; the plugin works with [Smart Boiler][sb] and without it |

Any boiler that VT's central boiler can switch will do. The plugin reads VT's zones through VT's own
plugin interface and writes nothing. What to set up in VT first:
[user guide, section 1][guide-prerequisites].

# Installation

Install the newest release from the [releases page][releases]; while that page is empty, there is
nothing to install. In short:

1. Add `Shadow-230/vtherm-fine-grained-demand` from its link: in the Marketplace (Home Assistant
   2026.11 and later). This button opens it in your Home Assistant:

   [![Open this repository in your Home Assistant's Marketplace][marketplace-badge]][marketplace-link]
2. Install it: Home Assistant offers the newest release.
3. Restart Home Assistant.

Step by step, and by hand: [user guide, section 2][guide-install]. Then the
[quick start][guide-start] takes you through the setup.

# What it does

- **Observes, before it decides anything.** It puts its answer beside what VT's central boiler
  does, says whether the two agree, and counts the minutes in which they did not: those in which VT
  heated and the plugin would not have, and those in which a zone waited and the plugin would have
  heated. Home Assistant's statistics keep them day by day, so you can judge the plugin on your own
  house first.
- **Judges zone by zone.** A zone asks for the boiler in full when its regulator asks for nearly
  full heat, or when it stays below its setpoint for a while, whatever its regulator says. A zone
  that is only a little short asks for half: two such zones call the boiler together, one alone does
  not.
- **Calls only for an open zone.** A zone counts once its valve or relay has been open for long
  enough, so the boiler is never called into a house where every valve is shut. The delay can be
  set for slow thermal actuators or fast motorised valves.
- **No flicker.** Every limit has a start and a lower end, and a change must last before the answer
  follows it.
- **Small zones served.** A zone you tick may start the boiler alone, even with a partial request.
- **VT's power criterion kept,** off unless you give it a start value. It adds up the power times
  the demand of the open zones that are short of their setpoint.
- **Says why, in words.** The heat call gives the reason for its answer and names the zones that ask,
  that are closed and that cannot be read. Each zone has a sensor of its own: what it asks, by which
  rule, and what holds it back.
- **Through VT, not around it.** VT's central boiler keeps working without the plugin. The plugin
  never switches the boiler itself, now or later, and VT's thresholds stay the fall-back.
- **Careful with bad data.** A zone with an old temperature, or in VT's safety mode, is left out.
  When the plugin cannot judge, it leaves the decision to VT.
- **Repairs in plain words** for what needs you: VT's central boiler without commands, both its
  thresholds off, a zone that cannot be read, one that keeps asking for heat, one that never opens
  for long enough.
- **Boiler timers stay where they belong.** Minimum burn, rest and the delay before stopping are
  [Smart Boiler's][sb] or the boiler's own. Windows are VT's.
- Every option has a cautious default and a text that says what it does and what it risks.

**Built, and coming with control:** the plugin's answer decides instead of VT's thresholds; a zone
far below its setpoint asks almost at once; a switch for each zone, "… may call the boiler", for
your automations; and the two tiles in the VTherm Dashboard shown below.

# How it looks

**How the parts fit together.** The plugin reads VT's zones; VT sends the commands to the
boiler. With control, VT asks the plugin first.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-en-dark.svg">
  <img src="docs/images/how-en-light.svg" alt="The zones, the plugin, Versatile Thermostat's central boiler and the boiler" width="100%">
</picture>

The two pictures below show what comes with control: the plugin's tiles in the real VTherm Dashboard,
with made-up zones.

**The house, on the dashboard's overview.** Whether heat is needed and why, whether VT follows the
plugin, where the boiler starts and stops, and the zones that count, each with its reason and how far
it is below its setpoint.

![The tile for the house: heat needed, the reason, the boiler and the zones that count](docs/images/dashboard-house-en.png)

**One zone, on its thermostat's page.** Whether this zone asks for heat, why, and from where it
would.

<img src="docs/images/dashboard-zone-en.png" alt="The tile for one zone: it asks for heat, with its demand and how far it is below its setpoint" width="340">

# Use cases

- **Would it help in my house?** Install it and leave the heating as it is. After a week or two the
  counters say how long VT heated without need, and how long a zone waited in the cold. Nothing is
  sent to the boiler.
- **A small zone that stays cold.** A small zone alone never reaches the house-wide threshold.
  The plugin shows when it asks and why; with control, it gets the boiler.
- **A boiler that starts for every slightly open valve.** Warm zones that hold their valves a little
  open do not call the boiler in the plugin's judgement; a zone that is really short of heat does.
- **Underfloor heating on slow thermal actuators.** The zone counts only once its valve has had time
  to open, so the water has somewhere to go when the boiler starts.
- **Something is wrong with a room.** A radiator that is too small, a valve that is stuck, a sensor in
  a draught: the zone keeps asking, and a repair names it.
- **Together with Smart Boiler.** This plugin says when the house needs heat; Smart Boiler looks
  after the water temperature and the boiler's timers.

# Documentation

Everything a user needs is in the **user guide** — 🇬🇧 [User guide][guide] ·
🇵🇱 [Przewodnik użytkownika][guide-pl]:

| What you want to know | Where in the guide |
|---|---|
| [What you need][guide-prerequisites], [how to install][guide-install], [the first setup][guide-start] | 1–3 |
| [How it works: when the boiler would be called, slow valves, with Smart Boiler][guide-how] | 4 |
| [The link with Versatile Thermostat: what is read, and the boiler pick][guide-link] | 5 |
| [Safety: who decides when, and the fall-back][guide-safety] | 6 |
| [What each repair means][guide-repairs] | 7 |
| [The states of the plugin's answer in a diagram][guide-states] | 8 |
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

| Stage | State |
|---|---|
| The rules | built, from the literature (ASHRAE Guideline 36) and valve makers' data |
| The simulator | built; the rules compared with VT's thresholds on model houses |
| Observing in Home Assistant: the settings, the entities, the repairs | built |
| Control, the switch for each zone, the dashboard tiles | built on a branch of its own; joins once a VT release can ask the plugin |
| Tests on a test Home Assistant, then the first beta | after that VT release |

What changes, item by item: [CHANGELOG.md](CHANGELOG.md). Every release will be on the
[releases page][releases].

# Roadmap

| Release | Content |
|---|---|
| 0.1 The boiler call | the decision zone by zone through VT, the switch for each zone, the entities, the repairs and the dashboard tiles |
| Later, in an order set when planned | limits that adjust themselves, off by default; a notice when the boiler call changes too often |

Targets are aims, not commitments. What is done, in work and to do, item by item: the
[development plan][plan].

# Contributing

Contributions are welcome — open pull requests against `qas`. Read
[`CONTRIBUTING.md`][contributing] first: this integration decides when a home's boiler heats, so
every change is small, tested and reviewed.

# ☕ Support

If VTherm Fine-Grained Demand is useful to you, you can support its development here:

<a href="https://buymeacoffee.com/shadow23"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy me a coffee" height="50"></a>

# Authors

[@Shadow-230](https://github.com/Shadow-230)

# License

[GNU Affero General Public License v3.0][license] (AGPL-3.0-only): anyone may use,
change and share it for free, and whoever builds it into their own software or offers it over a
network shares their source under the same license.

[vt]: https://github.com/jmcollin78/versatile_thermostat
[sb]: https://github.com/Shadow-230/vtherm-smart-boiler
[qas]: https://github.com/Shadow-230/vtherm-fine-grained-demand/tree/qas
[contributing]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/CONTRIBUTING.md
[license]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/LICENSE
[releases]: https://github.com/Shadow-230/vtherm-fine-grained-demand/releases
[issues]: https://github.com/Shadow-230/vtherm-fine-grained-demand/issues
[commits]: https://github.com/Shadow-230/vtherm-fine-grained-demand/commits/qas
[plan]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/development/plan.md
[marketplace-link]: https://my.home-assistant.io/redirect/marketplace_repository/?owner=Shadow-230&repository=vtherm-fine-grained-demand&category=integration
[bmc]: https://buymeacoffee.com/shadow23
[guide]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md
[guide-prerequisites]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#prerequisites
[guide-install]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#installation
[guide-start]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#quick-start
[guide-how]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#how-it-works
[guide-link]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#link-with-vt
[guide-safety]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#safety
[guide-repairs]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#repairs
[guide-states]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#state-diagram
[guide-entities]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#entities
[guide-updates]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#data-updates
[guide-local]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#what-stays-local
[guide-options]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#options-and-risks
[guide-automations]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#automation-examples
[guide-troubleshooting]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#troubleshooting
[guide-limitations]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#known-limitations
[guide-removal]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md#removal
[guide-pl]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/pl/user-guide/user-guide.md
[docs-map]: https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/README.md
[commits-shield]: https://img.shields.io/github/commit-activity/m/Shadow-230/vtherm-fine-grained-demand/qas.svg?style=for-the-badge
[license-shield]: https://img.shields.io/badge/license-AGPL--3.0-blue.svg?style=for-the-badge
[hacs-shield]: https://img.shields.io/badge/HACS-custom%20repository-orange.svg?style=for-the-badge
[marketplace-badge]: https://my.home-assistant.io/badges/marketplace_repository.svg
[bmc-shield]: https://img.shields.io/badge/buy%20me%20a%20coffee-shadow23-ffdd00.svg?style=for-the-badge&logo=buymeacoffee&logoColor=black
