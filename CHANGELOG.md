# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions are `MAJOR.MINOR.PATCH`, with
`-beta.N` and `-rc.N` for pre-releases.

## [Unreleased]

### Added
- The repository's skeleton: the integration sets up and does nothing yet; tests on the supported
  and the oldest supported Home Assistant, with the newest released Versatile Thermostat.
- The mark: icons and logos for Home Assistant and HACS, light and dark, and the README banner.
- Two diagrams in the README: one house-wide threshold against zone by zone, and where the plugin
  sits between the zones, Versatile Thermostat and the boiler.
- The decision logic, not yet connected to Home Assistant: each zone's request (its demand, a
  bounded wait for a zone short of its setpoint, larger requests for a larger shortfall) and the
  house's decision (zone weights; no minimum burn, rest or delay before stopping — those stay with
  the boiler side, Smart Boiler or the boiler itself), with "let Versatile Thermostat decide"
  whenever the plugin cannot judge.
