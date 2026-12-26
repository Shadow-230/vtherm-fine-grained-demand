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
- The decision logic, not yet connected to Home Assistant: each zone asks fully on its demand or
  after a bounded wait, and partly on a moderate shortfall and, when that option is on, on a
  lasting demand; a zone may be allowed to start the boiler alone. A zone counts only while its
  valve or relay is really open, so the boiler is never called with every zone shut. Every limit
  has an on and an off value and a short persistence. The house calls at one full request and
  stops only when no open zone asks.
  Versatile Thermostat's power criterion is kept, counting only open zones short of their
  setpoint. Whenever the plugin cannot judge (also when it cannot tell whether an asking zone is
  open), it lets Versatile Thermostat decide. After a restart it does the same until every zone
  has reported for one of its cycles. After a spell in which it cannot judge, it waits a short
  time before answering again, so a short flap of the data does not make its answer alternate.
  Each answer names the zones counted and the rule for each. A zone whose regulator asks for
  its valve fully open most of the time over days (ASHRAE Guideline 36's "rogue zone") and a zone
  that can never start the boiler are flagged; the flags change no decision. Minimum burn, rest and the delay before
  stopping are not the plugin's.
- Observing in Home Assistant: the plugin reads Versatile Thermostat's zones — the thermostats
  its central boiler counts — through Versatile Thermostat's plugin interface, with Versatile
  Thermostat's own boiler state and central mode, and works out its answer every 30 seconds and
  whenever a zone changes. It only observes: it sends nothing to Versatile Thermostat or the
  boiler. A zone counts as known only once Versatile Thermostat is ready and the zone's
  temperature sensor has reported recently; a zone in Versatile Thermostat's safety mode counts as
  unknown. With the central mode stopped and every zone following it, the answer is no heat.
- Settings, when adding the integration and in its options: a menu with General (the level of
  detail), Zones (the zones that may start the boiler alone), When to heat (a cold zone's
  shortfall and wait; Versatile Thermostat's power criterion, off unless a start value is given)
  and, at the advanced level, the requests and hysteresis, the boiler call and start-up, and stale
  data. The menu shows what the plugin finds in Versatile Thermostat: that it is found, its
  central boiler, its thresholds and the zones counted. Nothing is saved before "Create" or "Save
  and finish"; saving restarts the plugin once, and a change of the level alone restarts nothing.
  Only the values you change are stored: the others follow the plugin's defaults.
- Entities: the heat call (whether the plugin would heat now, unknown while it lets Versatile
  Thermostat decide, with the zones asking, the rule for each and Versatile Thermostat's boiler
  beside it; it is an observation, not a command), the agreement with Versatile Thermostat, the
  minutes Versatile Thermostat heated when the plugin would not and the minutes a zone waited
  while the plugin would have heated (kept across restarts, with daily sums in Home Assistant's
  statistics), and a request sensor for each zone (none, partial, full or skipped, and why). A
  diagnostics download, with entity ids and zone names removed.
- Repairs in Home Assistant's Repairs: Versatile Thermostat not found or too old for the plugin;
  its central boiler's sensor not found; its central boiler without a command; both its thresholds
  off; no zone counted by its central boiler; a zone that cannot be reached, is not ready, has
  stale data or is in safety mode; a zone that keeps asking for heat, a zone that asks but is not open
  long enough and a zone that can never ask; a start-up that takes too long; stored settings replaced by
  defaults. Most appear only after their cause has lasted, and go once it is over. When the boiler
  sensor is not found, the repair lets you pick the entity that shows when the boiler heats; a pick
  that is later lost brings the repair back and can be replaced. For a zone that keeps asking, the
  repair's confirm step, once you have fixed the cause, starts counting its time again from zero.
- The default values come from ASHRAE Guideline 36 and from thermal actuator makers' data where
  they give one. Where the literature is silent, they come from the plugin's own simulator, run
  against Versatile Thermostat's thresholds on several model houses.
- The documentation, in English and Polish: a README with what the plugin does, what it needs, how it
  looks and where it stands; a user guide in sixteen chapters, from the prerequisites and a quick
  start to troubleshooting and removal; a technical document on how the plugin is built; a map of
  every document; and a board of what is done, in work and to do.
