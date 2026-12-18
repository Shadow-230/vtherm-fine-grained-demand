# VTherm Fine-Grained Demand

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.png">
  <img src="docs/images/banner-light.png" alt="VTherm Fine-Grained Demand" width="600">
</picture>

Decides when the boiler heats, zone by zone, for [Versatile Thermostat][vt].

[Polski](README.pl.md)

> **Status: in development — nothing to install yet.** No version has been released. The first
> beta will only observe: it will show what it would decide beside what Versatile Thermostat did,
> and control nothing.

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
- If the plugin is missing, fails or does not answer in time, Versatile Thermostat falls back on
  its own thresholds — so keep them set.
- Control needs a Versatile Thermostat release with an extension point for the central boiler,
  being built upstream. Until it is released, the plugin observes only.
- It works with [Smart Boiler][sb] and without it: Smart Boiler keeps following Versatile
  Thermostat's central boiler.

## Installation

Not yet: the first beta will be published as a GitHub pre-release and installed through HACS as a
custom repository. It will need Home Assistant 2026.11.0 or newer and Versatile Thermostat with
its central boiler configured.

## Documentation

The [user guide](docs/en/user-guide.md): what the plugin does and does not, what Versatile
Thermostat needs, the settings, the entities, the repairs and the known limitations.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[GNU Affero General Public License v3.0 only](LICENSE) (AGPL-3.0-only).

[vt]: https://github.com/jmcollin78/versatile_thermostat
[sb]: https://github.com/Shadow-230/vtherm-smart-boiler
