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
- The decision logic, not yet connected to Home Assistant: each zone asks fully on its demand or
  after a bounded wait, and partly on a lasting demand or a moderate shortfall; a zone may be
  allowed to start the boiler alone. A zone counts only while its valve or relay is really open,
  so the boiler is never called with every zone shut. Every limit has an on and an off value and a
  short persistence. The house calls at one full request and stops only when no open zone asks.
  Versatile Thermostat's power criterion is kept, counting only open zones short of their
  setpoint. Whenever the plugin cannot judge (also when it cannot tell whether an asking zone is
  open), it lets Versatile Thermostat decide. Minimum burn, rest and the delay before stopping
  stay with Smart Boiler or the boiler itself.
