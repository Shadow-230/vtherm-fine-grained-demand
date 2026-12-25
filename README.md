# VTherm Fine-Grained Demand

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png">
  <img src="docs/images/banner-light.png" alt="VTherm Fine-Grained Demand" width="600">
</picture>

Decides when the boiler heats, zone by zone, for [Versatile Thermostat][vt].

[Polski](README.pl.md)

> **Status: in development.** Once set up, the plugin decides about the boiler, but it needs a
> Versatile Thermostat release that can ask it; none up to 13.0.2 does. Until then Versatile
> Thermostat's own thresholds decide.

## What it is for

Versatile Thermostat's central boiler starts the boiler on one house-wide threshold: the number of
active heating devices (valves, switches), or their total power. One threshold fits few houses: set high, a small
zone never starts the boiler; set low, every short call and small valve opening starts it.

VTherm Fine-Grained Demand looks at each zone, that is, one Versatile Thermostat
thermostat that Versatile Thermostat counts for the central boiler. It decides, zone by zone,
whether the house needs the boiler — so that every zone that needs heat gets it, and the boiler
runs only when a zone really takes heat.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/problem-en-dark.svg">
  <img src="docs/images/problem-en-light.svg" alt="One high threshold, one low threshold, and zone by zone" width="100%">
</picture>

## How it works with Versatile Thermostat

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-en-dark.svg">
  <img src="docs/images/how-en-light.svg" alt="The zones, the plugin, Versatile Thermostat's central boiler and the boiler" width="100%">
</picture>

- **Through Versatile Thermostat, not around it.** Versatile Thermostat's central boiler stays in
  place and keeps working without this plugin. The plugin gives its decision to Versatile
  Thermostat, which still sends the boiler its commands. The plugin never switches the boiler
  itself.
- If the plugin is missing, disabled, fails or does not answer in time, Versatile Thermostat falls
  back on its own thresholds — so keep them set.
- It needs a Versatile Thermostat release with an extension point for the central boiler. No
  release up to 13.0.2 has one. With an older one the plugin says so in Repairs and Versatile
  Thermostat's thresholds go on deciding.
- A switch for each zone, "… may call the boiler", keeps a zone from starting the boiler alone,
  for your automations.
- Its tiles show in the VTherm Dashboard, if you use it.
- It works with [Smart Boiler][sb] and without it: Smart Boiler keeps following Versatile
  Thermostat's central boiler.

## Installation

The plugin is installed from its [releases](https://github.com/Shadow-230/vtherm-fine-grained-demand/releases);
while that page is empty, there is nothing to install. It needs Home Assistant 2026.11.0 or newer
and Versatile Thermostat with its central boiler configured.

- Through HACS, as a custom repository. Betas and release candidates are listed only with HACS's
  switch for pre-releases on for this repository.
- Pick a release, not the branch `main`: the branch has no zip file, and the download stops with an
  error.
- By hand: unpack `vtherm_fine_grained_demand.zip` from a release into
  `custom_components/vtherm_fine_grained_demand/`, then restart Home Assistant.

The steps are in the [user guide](docs/en/user-guide.md#installation).

## Documentation

The [user guide](docs/en/user-guide.md): what the plugin does and does not, what Versatile
Thermostat needs, who decides when, the settings, the entities, the dashboard tiles, the repairs
and the known limitations.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[GNU Affero General Public License v3.0 only](LICENSE) (AGPL-3.0-only).

[vt]: https://github.com/jmcollin78/versatile_thermostat
[sb]: https://github.com/Shadow-230/vtherm-smart-boiler
