# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions are `MAJOR.MINOR.PATCH`, with
`-beta.N` and `-rc.N` for pre-releases.

## [Unreleased]

The first beta. It has been tested automatically against Versatile Thermostat 13.1.0 and in a simulator;
the tests on a live Home Assistant are still running. Before you install it, check Versatile
Thermostat's own thresholds: they decide whenever the plugin does not work. If the boiler does not do
what you expect, disable the plugin, and they take over at once.

### Added
- The plugin decides about the boiler zone by zone as soon as it is set up; Versatile Thermostat
  still sends the commands. It needs Versatile Thermostat 13.1.0 or newer, the first that can ask a
  plugin about the boiler (as long as it is a pre-release, switch pre-releases on for it in the
  Marketplace), and `vtherm_api` 0.15.0 or later: with an older Versatile Thermostat a
  repair names your version and the one needed, and Versatile Thermostat's own thresholds go on
  deciding. When to
  call the boiler, and who decides when, are in the [user guide](https://github.com/Shadow-230/vtherm-fine-grained-demand/blob/main/docs/en/user-guide/user-guide.md).
- A switch for each zone, "… may call the boiler": off, the zone does not start the boiler alone,
  however cold it gets, and counts only beside an open zone that may call. A switch left off can
  leave a room cold.
- A zone's request ends only when the zone has reached its setpoint, or is as near to it as the
  tolerance you set (0.05 °C, 0 allowed); a zone slightly too cold asks after 5 minutes.
- By default a zone counts as too cold from 0.2 °C below its setpoint and as slightly cold from
  0.15 °C (0.3 and 0.25 °C in the earlier test versions). In the simulator, with
  Versatile Thermostat's Auto TPI and with SmartPI, rooms were less often 0.3 °C or more too cold. On
  average the gas used did not differ measurably; one small house used a few percent more in mild
  weather.
- A zone that asks because its regulator wants almost full power stops once it has reached its setpoint
  and the regulator wants less than 30 % (10 % in the earlier test versions). The user guide
  shows the simulator's results for 10, 30 and 50 %.
- An installed test version takes these new values by itself, except where you had set your own. An own
  "End the zone's request" of 0.15 °C or more may no longer fit them: it then goes back to its
  default and a repair says so.
- A zone on a relay counts once the relay has been on for the "Time for the valve to open" (3 minutes),
  and stays counted while the relay is off for less than that. On Versatile Thermostat's 5-minute cycle
  the boiler then runs on through the relay's short breaks instead of stopping at each of them.
- Settings in the integration's menu, applied at once without a restart and in Home Assistant's
  temperature unit: when a cold zone asks, Versatile Thermostat's power criterion, and, at the
  advanced level, the limits, the boiler call and stale data.
- Entities: the heat call (the plugin's answer and why), the agreement with Versatile Thermostat's
  rule, the minutes the two differed, and a request sensor for each zone.
- A sensor "Heat unavailable": on when the radiators get no heat from the boiler, some minutes after
  Versatile Thermostat has switched it off (5, set at the advanced level) or, if you choose an entity
  that says when the pump runs, once the pump has stopped. A regulator such as SmartPI can use it to
  stop learning then; the heat call does not depend on it.
- Tiles in the VTherm Dashboard (0.5.2 or newer), if it is installed: they replace Versatile
  Thermostat's boiler tiles with what the plugin decides and why, and change nothing.
- A tab of its own in the VTherm Dashboard: the boiler and every zone at a glance, with its
  temperature and setpoint, a chart of the last 1, 6 or 24 hours, and, for administrators, the
  plugin's settings.
- Three cards for your own Home Assistant dashboards, in the card picker as "Fine-Grained Demand":
  the boiler with the votes, the chart of the last hours and the list of the zones. Each has a title of
  its own if you wish; the chart opens at 1, 6 or 24 hours, and the list can hide the zones that are
  off. They do not need the VTherm Dashboard and change nothing.
- Repairs for what needs attention: Versatile Thermostat missing or not following the plugin, its
  central boiler or thresholds not set up as the plugin needs, two start delays that add up, zones
  without a safety delay, and zones that cannot be read, keep asking or never get heat. When both
  thresholds are off, the repair's button sets the number of active devices to one once you
  confirm.
- Where the default values come from: the 95 % at which a regulator's request begins is ASHRAE
  Guideline 36's, and the 3 minutes for a valve to open are from thermal actuator makers' data. The
  0.2 °C, the 0.15 °C and the 30 % at which that request may end come from the plugin's own simulator
  alone, on several model houses; for the last, the guideline has 10 %. They have not been measured in a
  real house.
- HACS installs a release's zip file, `vtherm_fine_grained_demand.zip`, not the branch's files.
- The mark: icons and logos for Home Assistant and HACS, light and dark, and the README banner.
- The documentation, in English and Polish: a README with what the plugin does, what it needs, how it
  looks and where it stands; a user guide in sixteen chapters, from the prerequisites and a quick
  start to troubleshooting and removal; a technical document on how the plugin is built; a map of
  every document; and a board of what is done, in work and to do.
