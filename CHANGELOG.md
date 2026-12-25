# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions are `MAJOR.MINOR.PATCH`, with
`-beta.N` and `-rc.N` for pre-releases.

## [Unreleased]

### Added
- The repository's skeleton: the integration sets up; tests on the supported
  and the oldest supported Home Assistant, with the newest released Versatile Thermostat.
- HACS installs a release's zip file, `vtherm_fine_grained_demand.zip`, not the branch's files.
- The mark: icons and logos for Home Assistant and HACS, light and dark, and the README banner.
- Two diagrams in the README: one house-wide threshold against zone by zone, and where the plugin
  sits between the zones, Versatile Thermostat and the boiler.
- The plugin decides about the boiler as soon as it is set up; Versatile Thermostat still sends
  the commands, and the plugin never does. It needs a Versatile Thermostat release that can ask a
  plugin about the boiler: none up to 13.0.2 can. With an older one the plugin says so in
  Repairs, and Versatile Thermostat's own thresholds go on deciding. Whenever the plugin does not
  work (disabled, removed, failing, or not asked), Versatile Thermostat's thresholds decide, so
  they should not both be off.
- How a zone asks: fully on its demand, or after a bounded wait below its setpoint; partly on a
  moderate shortfall; a zone 2 K or more below its setpoint for 2 minutes asks fully at once. A
  zone may be allowed to start the boiler alone. A zone counts only after its valve or relay has
  been reported open for 3 minutes (Versatile Thermostat's activation delay comes on top); a
  short gap in its reading does not restart this. The boiler is called at one full request and
  the call ends when no open zone asks. Versatile Thermostat's power criterion is kept, off unless
  a start value is given. A zone in "heat", "auto" or "heat_cool" can ask. Minimum burn, rest and
  the delay before stopping stay with Smart Boiler or the boiler itself.
- After a restart nothing is remembered: only fresh readings count, each zone as soon as it
  reports; an open valve counts as open at its first reading. One extra start of the boiler can
  follow.
- A switch for each zone, "… may call the boiler", for automations. Off, the zone does not start
  the boiler alone, however cold it gets, and counts only beside an open zone that may call. Several
  switches turned together are judged together. A switch left off can leave a room cold.
- A repair for both thresholds of Versatile Thermostat being off has a button that, once
  confirmed, sets the number of active devices to one. Non-zero thresholds are never touched.
- Settings, when adding the integration and in its options: a menu with General (the level of
  detail), Zones (the zones that may start the boiler alone), When to heat (a cold zone's
  shortfall and wait; Versatile Thermostat's power criterion, off unless a start value is given)
  and, at the advanced level, the requests and hysteresis, the boiler call, and stale data. The
  menu shows what the plugin finds in Versatile Thermostat, including whether it asks the plugin.
  Nothing is saved before "Create" or "Save and finish"; saved settings apply at once, and nothing
  restarts. Only the values you change are stored: the others follow the plugin's defaults.
- Entities: the heat call (the plugin's answer to Versatile Thermostat, unknown while Versatile
  Thermostat's thresholds decide, with the reason, whether Versatile Thermostat follows, the zones
  asking and the rule for each), the agreement with Versatile Thermostat's rule, the minutes the
  plugin and that rule differed (kept across restarts, with daily sums in Home Assistant's
  statistics), a request sensor for each zone (none, partial, full or skipped, and why) and the
  zone switch. A diagnostics download, with entity ids and zone names removed.
- Tiles in the VTherm Dashboard (tested with 0.5.2), if it is installed: one for the house and
  one for each thermostat. They replace Versatile Thermostat's three boiler tiles while the
  plugin is set up, show what the plugin decides and why, and change nothing.
- Repairs in Home Assistant's Repairs: Versatile Thermostat not found, not letting the plugin read
  its zones, not following the plugin, or with another plugin deciding; its central boiler not
  working with the plugin, turned off while the boiler was on, or counting no zone; both its
  thresholds off; a zone that cannot be reached, is not ready, has stale data or is in safety
  mode; a zone that keeps asking for heat, a zone that asks but is not open long enough and a zone
  that can never ask; stored settings replaced by defaults. Most appear only after their cause has
  lasted, and go once it is over. For a zone that keeps asking, the repair's confirm step, once you
  have fixed the cause, starts counting its time again from zero.
- The default values come from ASHRAE Guideline 36 and from thermal actuator makers' data where
  they give one. Where the literature is silent, they come from the plugin's own simulator, run
  against Versatile Thermostat's thresholds on several model houses.
- The user guide, in English and Polish: what the plugin does and does not, when it calls the
  boiler, who decides when, what Versatile Thermostat needs, the settings, the zone switch and
  groups of rooms, the entities, the dashboard tiles, the repairs, diagnostics, Smart Boiler, known
  limitations.
