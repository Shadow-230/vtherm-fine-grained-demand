[Polska wersja](../../pl/technical/simulator-results.md)

# Zone Boiler Demand for Versatile Thermostat — simulator results

Status: current.

What the plugin's simulator has shown so far, grouped by question: what was tried and where the values come
from. The [technical documentation](technical.md#7-testing) describes the simulator itself.

## 1. How to read the numbers

- **A simulator** is a program that works out how made-up rooms warm and cool, how regulators and relays act and
  when the boiler runs. It can run the same days again with another rule, so rules can be compared. It is not a
  house, a boiler or a measurement, and it knows nothing of yours.
- **These are calculations, not measurements,** and no promise for a real home. Trust the order of the variants
  and the rough size of a difference, not the single number.
- **Too cold** is the share of the time from 10:00 to 22:00 in which a zone is below its setpoint by 0.3 °C or
  more, in the series of 2026-12-28 by 0.1 °C or more. **Mean** is the average of all zones, **coldest** the
  worst zone of each house. **Shortfall** is how many °C a zone is below its setpoint on average. **Starts** are
  the burner's starts in a day, **gas** is in kWh a day.
- **The earlier beta** means the rule of the plugin's earlier beta, with the default values of that day: there
  the zones had votes. The way by temperature as it is now is in 3.8; 3.9 (by power) and 3.10 (both in one home) are of the third beta. **VT's threshold** is
  VT's own power threshold, set to 2.8 % of the power of all zones together unless the text says otherwise; its
  activation delay is 0 in the series of 2026-12-27 and 2 minutes in those of 2026-12-28.
- **Series** is the name of the raw results, with the date in front. They are not in the repository.
- **Chance:** each run has a seed, the number from which its random noise is made. With SmartPI, on the average
  of five houses, a new seed alone changes the difference between two rules by 3 to 4 points (mean), 5 to 12
  points (coldest), 1 to 4 starts and about 0.2 kWh. With TPI it is about 0.5 points, 1.8 points, 1.5 starts and
  0.15 kWh. Smaller differences prove nothing.

## 2. What was simulated

- **Houses:** all made up. From 1 to 14 zones; radiators, slow floors, or both; a small bathroom; radiators
  that are too small; a boiler that can only switch on and off.
- **Weather:** made up, with an average of -14, -8, 0, 7, 14 or 17.5 °C outside.
- **Regulators:** a simple TPI, VT's Auto TPI (VT 13.0.2) and SmartPI 1.2.0. The last two mostly learned for
  10 to 14 days before the measured days.

## 3. Results

### 3.1 The default values of the earlier beta

**First values** (six houses, -8 and 7 °C). Against VT's own count of open valves (one is enough), the chosen
set used 0 to 4.9 % less gas and started the burner 23 to 70 % less often (in one house at -8 °C as often).
The price: zones were 0.1 °C or more too cold for longer. It missed 10 of 108 checks, values taken straight
from the literature 59. Series: `2026-12-18-p3-sim`, `2026-12-18-literature-values`.

**A zone's request ends at its setpoint** (shortfall; starts; gas). About half as many starts and 1 to 4 %
less gas, with rooms a few hundredths of a degree cooler. Weak heating warms little and costs starts, so it
stays off. Series: `2026-12-26-hold-sim`.

| Outside | VT's count of open valves | The earlier beta | The earlier beta with weak heating on |
|---|---|---|---|
| -14 °C | 0.24 °C; 86; 103.9 | 0.27 °C; 50; 102.8 | 0.25 °C; 63; 103.3 |
| -8 °C | 0.12 °C; 100; 84.0 | 0.16 °C; 43; 82.2 | 0.13 °C; 61; 83.0 |
| 7 °C | 0.01 °C; 50; 40.8 | 0.05 °C; 19; 39.3 | 0.04 °C; 20; 39.5 |

**"How far below its setpoint a zone may be" 0.2 instead of 0.3 °C, "Slightly cold from" 0.15 instead of 0.25
°C.** Zones were too cold by 0.3 °C (mean) for 0.6 instead of 2.7 % with Auto TPI at -8 °C and 0.1 instead of
0.9 % at 7 °C, for 0.3 instead of 4.5 % and 0.1 instead of 1.4 % with SmartPI. The price was 1 to 4 starts; gas
changed by less than 0.3 kWh, which is chance. These became the defaults of the earlier beta; the present rule
has other settings (3.8). In severe frost they help little: at -14 °C about 75 % of the shortfall came from
radiators that are too small, and VT alone left those rooms as cold. Series: `2026-12-26-real-regulators`,
`2026-12-26-cold-sim`.

### 3.2 Short runs and the cycle of relays

- **Short runs:** four radiator zones on relays with a 5-minute cycle started the boiler 281 times a day at -8
  °C and 161 times at 7 °C, mostly for half a minute, because a zone lost its vote in every break of its relay.
  When the zone kept the vote through a break shorter than the time the earlier beta allowed for the valve to
  open, there were 29 and 32 starts, and the coldest zone's shortfall fell from 0.74 to 0.42 °C and from 0.89 to
  0.44 °C. A 10-minute cycle stayed as bad: 144 and 131 starts. Series: `2026-12-26-short-runs`.
- **A boiler too strong for a small house,** which can only switch on and off, starts 62 to 72 times a day under
  every rule that waits for a cold zone. Series: `2026-12-27-combos`.
- **The cycle** (Auto TPI, four zones, mostly one run for each number; starts; too cold by 0.3 °C, mean):
  radiators do best with 30 minutes, floors in frost with 5, and 10 minutes gives the most starts. The two runs
  of radiators at 5 minutes show how large chance is. Advice:
  [4.3](../user-guide/user-guide.md#43-slow-valves-thermal-actuators-and-the-opening-threshold) of the user
  guide. Series: `2026-12-27-relay-hold`.

| Cycle in VT | Radiators, -8 °C | Radiators, 7 °C | Floors, -8 °C | Floors, 7 °C |
|---|---|---|---|---|
| 5 minutes | 36; 8.7 % (second run 24; 4.5 %) | 10 to 12 | 61 to 64; 6.5 to 9.5 % | 22 |
| 10 minutes | 69; 6.9 % | 29 | 72; 9.0 % | 32 |
| 30 minutes | 32; 3.2 % | 14 | 61 to 62; 15.0 to 15.9 % | 22 |
| 60 minutes | 16; 20.8 % | 14 | 57; 20.0 % | 19 |

### 3.3 Slow floors, small zones, thermometers

- **With slow floors, waiting longer costs warmth and saves nothing.** Floors only, on relays, TPI, -8 °C, too
  cold by 0.3 °C: 0.3 % when any open valve calls the boiler; 18.9, 27.1 and 36.9 % when one zone must be 0.2,
  0.3 or 0.5 °C too cold; 3.7 % when several slightly cold zones may also start it together. Series:
  `2026-12-27-floors`.
- **With SmartPI part of a floor's cold comes from SmartPI itself:** after a warm spell it asks for little. In
  one run the coldest zone was too cold for 72 % of the time under every rule tried, though the boiler was
  called for 22 to 24 hours a day. Series: `2026-12-27-combos`.
- **A small zone that calls alone** (TPI, 7 °C, seven houses) caused 1.0 of the 2.6 runs a day shorter than 5
  minutes; with VT's threshold 1.7 of 10.4. A limit of 0.5 °C for 30 minutes gave 0.5 to 0.9, but the zone was
  too cold for 6 to 9 % of the time instead of 1.3 to 1.7 %. So the earlier beta kept 0.2 °C for 5 minutes.
  Series: `2026-12-27-small-room`.
- **Steps of the thermometer** (TPI, three houses with radiators, one seed, coldest zone too cold by 0.3 °C,
  7 °C): 0 % with steps of 0.1 °C, about 1 % with 0.2 °C, 0.1 to 0.2 % when rounded to 0.5 °C, but 13 to 14 %
  when it reports only after a change of a whole 0.5 °C (at -8 °C 36 %, with steps of 0.1 °C 10 to 16 %). So
  choose steps of 0.1 or 0.2 °C. Which real thermometers wait like that was not checked. Series:
  `2026-12-27-combos`.

### 3.4 VT's own thresholds and the earlier beta

Coldest zone too cold by 0.3 °C; starts; gas; hours in which the boiler is called. Series:
`2026-12-27-combos`.

| Regulator, outside | VT's threshold | The earlier beta |
|---|---|---|
| SmartPI, 7 °C | 3.1 %; 30.5; 44.2; 11.1 h | 9.1 %; 24.8; 43.3; 6.3 h |
| SmartPI, -8 °C | 12.3 %; 42.3; 102.2; 17.5 h | 10.1 %; 30.2; 101.2; 12.0 h |
| TPI, 7 °C | 2.7 %; 25.9; 47.2; 9.7 h | 0.0 %; 16.3; 47.0; 5.1 h |
| TPI, 0 °C | 2.0 %; 41.0; 78.1; 16.9 h | 4.4 %; 20.7; 76.2; 7.8 h |
| TPI, -8 °C | 5.9 %; 42.1; 111.7; 19.9 h | 11.5 %; 29.9; 110.2; 11.7 h |

- **The earlier beta** called the boiler for far fewer hours, started it 19 to 50 % less often and used 0.4 to
  2.4 % less gas. With SmartPI the differences in warmth were within chance.
- **Part of that gas is a slightly cooler house.** Measured at 0.1 °C (TPI, 24 runs), zones were too cold for
  2.5 % (mean) and 6.9 % (coldest) with VT's threshold, 12.1 and 22.6 % with the earlier beta. Series:
  `2026-12-28-above-setpoint`.
- **VT's best power threshold depends on the weather:** in one house 25 to 27 % of the power at -8 °C, 10 % at 7
  °C. VT's temperature thresholds for TPI suit radiators, but left the worst floor too cold for 25 % of the time
  at -8 °C. Series: `2026-12-27-vt-alone`.

### 3.5 Studies: a sum of requests or votes

**The series in 3.5 to 3.7 compare rules that could be built. They do not describe how the plugin works,
and their values are not its settings.** SmartPI, six houses, coldest zone too cold by 0.3 °C; starts; gas:

| What calls the boiler | -8 °C | 7 °C |
|---|---|---|
| any open valve | 9.3 %; 74; 121.1 | 4.4 %; 44; 50.3 |
| VT's threshold | 10.9 %; 74; 121.1 | 5.1 %; 42; 50.1 |
| votes: the rule of the earlier beta | 14.8 %; 56; 119.8 | 15.5 %; 36; 49.0 |
| the regulators' requests added up, by power, without zones that are too warm | 14.0 %; 57; 119.8 | 14.6 %; 36; 49.0 |
| the missing degrees of all zones added up | 10.6 %; 56; 119.8 | 7.2 %; 34; 49.2 |

At 7 °C one house, with floors on relays that switch together, makes nearly the whole difference; without it
every rule gives 0.8 to 3.6 %. How large the sum had to be hardly mattered; whether a zone had to be too cold
first did. Series: `2026-12-27-campaign`. A second simulator, written separately, gave the same order: the
sooner a rule calls, the warmer the house and the more gas, by about 1 %. It did not confirm the size, which
depends on how fast the air in a room cools. Series: `2026-12-27-second-model`.

### 3.6 Studies: power as a weight, VT's activation delay

- **Power gains nothing.** Larger radiators counted up to twice, against every zone counted alike: with SmartPI
  at 7 °C (15 runs) 0.1 point less (mean), 0.2 point more (coldest), the same starts, 0.05 kWh more; with TPI no
  difference. The present rule does use the power, for each zone's own limit; this series did not try it in that
  form. When small radiators counted for less, the small zone of a two-zone house was too cold for 34 points
  more. Series: `2026-12-28-above-setpoint`.
- **VT's delay costs a little warmth in mild weather.** The rule of the earlier beta itself already waited 3
  minutes for the valve. With VT's delay cut from 2 minutes to 0, zones were too cold by 0.1 °C for 5.2 instead
  of 6.2 % (mean) and 13.2 instead of 17.0 % (coldest), for 1.1 starts more (SmartPI, 7 °C, 15 runs). A house
  with floors on relays gained most: 4.1 instead of 7.5 % and 13.1 instead of 24.2 %. The third seed gave only
  0.1 point, and its coldest zones got worse. No gain at -8 °C, hardly any with TPI (0.1 point). The present
  rule has no such wait of its own: it needs VT's activation delay set to the time of the slowest valve, so
  these figures are no reason to set it to 0. Series: `2026-12-28-above-setpoint`.

### 3.7 Studies: missing temperature or the regulator's request

Too cold by 0.1 °C, mean and coldest; starts; gas. Series: `2026-12-28-above-setpoint`.

| Regulator, outside | A zone 0.2 °C too cold calls | The regulators' requests added up call | VT's threshold |
|---|---|---|---|
| SmartPI, 7 °C | 9.7 and 23.0 %; 31.6; 40.0 | 7.1 and 19.3 %; 36.0; 40.4 | 7.1 and 17.7 %; 35.9; 40.4 |
| SmartPI, -8 °C | 10.6 and 21.2 %; 37.0; 90.3 | 5.8 and 17.7 %; 53.7; 91.2 | 6.2 and 19.8 %; 52.8; 91.2 |
| TPI, 7 °C | 3.1 and 9.0 %; 17.8; 47.0 | 0.5 and 1.5 %; 26.8; 47.4 | 1.4 and 7.9 %; 26.2; 47.4 |
| TPI, 0 °C | 5.9 and 14.2 %; 21.8; 76.8 | 1.6 and 2.8 %; 41.1; 78.0 | 2.3 and 4.7 %; 41.5; 78.0 |
| TPI, -8 °C | 9.4 and 24.9 %; 26.0; 110.5 | 3.4 and 7.1 %; 41.8; 111.7 | 3.8 and 7.9 %; 41.2; 111.6 |

- **Requests against missing temperature:** a warmer house (with SmartPI at 7 °C within chance), 4 to 19 more
  starts and about 1 % more gas, most of it for starts and hot water in the boiler, not for the rooms.
- **Requests against VT's threshold:** about level in warmth, starts and gas. The boiler is called with all
  valves shut for 1 to 2 minutes a day, with VT's threshold for 8 to 55.

### 3.8 The two ways of calling

The first series tried the rule before it was built, the second the plugin's own code. Each zone calls by
temperature (how far it is below its setpoint) or by its regulator's request, and only open zones count.
**By temperature is as it is now. Two things were different then:** by request a zone of middle power started
the boiler alone at 15 % of its power, whatever VT's threshold, and in a mixed home the zones of both ways
were added together. The plugin has neither any more: see 3.9 and 3.10. The
[user guide](../user-guide/user-guide.md#41-when-the-plugin-calls-the-boiler) describes the present rule. By
temperature was tried with a limit of 0.1, 0.15 and 0.2 °C, by request with a start at 15 % and an end at 5 %,
and mixed with every second zone by request and the others by temperature at 0.1 °C. VT's activation delay was
3 minutes, for the runs with VT's own threshold 2 minutes.

Too cold by 0.1 °C, mean and coldest; starts; gas. Series: `2026-12-28-two-ways`.

| What calls the boiler | SmartPI, 7 °C | SmartPI, -8 °C | TPI, 7 °C | TPI, 0 °C | TPI, -8 °C |
|---|---|---|---|---|---|
| VT's threshold | 6.2 and 15.9 %; 36.7; 39.9 | 6.2 and 19.8 %; 52.8; 91.2 | 1.4 and 7.9 %; 26.2; 47.4 | 2.3 and 4.7 %; 41.5; 78.0 | 3.8 and 7.9 %; 41.2; 111.6 |
| By temperature, 0.1 °C | 7.1 and 21.1 %; 31.7; 39.4 | 10.3 and 22.6 %; 39.5; 90.4 | 2.0 and 7.1 %; 17.9; 47.1 | 5.6 and 13.6 %; 21.7; 76.7 | 11.7 and 25.9 %; 26.1; 110.3 |
| By temperature, 0.15 °C | 8.2 and 20.7 %; 30.2; 39.4 | 12.9 and 23.8 %; 40.5; 90.5 | 3.4 and 10.0 %; 17.2; 47.2 | 6.9 and 16.5 %; 20.8; 76.5 | 13.5 and 28.0 %; 25.9; 110.3 |
| By temperature, 0.2 °C | 10.3 and 26.1 %; 30.0; 39.3 | 13.6 and 24.0 %; 38.1; 90.4 | 4.0 and 12.7 %; 16.5; 47.0 | 7.7 and 17.3 %; 20.4; 76.4 | 14.6 and 28.4 %; 25.8; 110.3 |
| By request, 15 % | 6.4 and 15.8 %; 35.8; 39.8 | 6.1 and 19.4 %; 53.2; 91.2 | 1.9 and 7.4 %; 26.1; 47.3 | 2.0 and 3.3 %; 39.8; 77.9 | 3.5 and 7.0 %; 41.0; 111.6 |
| Mixed | 7.8 and 18.0 %; 33.4; 39.5 | 8.7 and 24.0 %; 48.5; 90.9 | 1.8 and 6.4 %; 23.1; 47.3 | 3.2 and 6.8 %; 32.0; 77.5 | 4.1 and 7.8 %; 37.6; 111.4 |

- **By temperature at 0.1 °C** the boiler started 5 to 20 times a day less often than with VT's threshold and
  used 0.3 to 1.3 kWh less gas a day. The price is warmth: on average a zone was short for 0.6 to 8 points of
  the time longer, most in frost with TPI.
- **A higher limit** (0.15 or 0.2 °C) saves few further starts and leaves the rooms colder. The limit of the
  present rule is 0.1 °C.
- **By request** the rooms, the starts and the gas were nearly the same as with VT's threshold.
- **Mixed** lies between the two in starts. In warmth it was never more than about 1.5 points worse than the worse of them.
- **For the house and the boiler:** by temperature the boiler runs less in small pieces and the rooms stay a
  little cooler, above all in frost; by request the house behaves much as with VT's threshold. The choice is
  made for each zone.

**The plugin's own code.** The same cases again, with the built plugin instead of the trial rule, at the
default values of that day: by temperature 0.1 °C, by request 15 %. Series: `2026-12-28-gate`.

| What calls the boiler | SmartPI, 7 °C | SmartPI, -8 °C | TPI, 7 °C | TPI, 0 °C | TPI, -8 °C |
|---|---|---|---|---|---|
| By temperature | 7.4 and 20.8 %; 31.9; 39.4 | 9.8 and 21.9 %; 40.1; 90.5 | 1.9 and 6.8 %; 17.8; 47.1 | 5.6 and 14.0 %; 22.0; 76.8 | 11.8 and 26.0 %; 25.9; 110.3 |
| By request | 6.3 and 15.3 %; 35.1; 39.8 | 5.5 and 18.4 %; 52.9; 91.2 | 1.9 and 7.5 %; 25.7; 47.3 | 1.9 and 3.3 %; 40.0; 77.9 | 3.5 and 7.0 %; 41.0; 111.6 |
| Mixed | 7.8 and 18.1 %; 34.0; 39.5 | 8.3 and 24.4 %; 48.6; 90.9 | 1.8 and 6.3 %; 23.2; 47.3 | 3.1 and 6.6 %; 32.1; 77.6 | 4.1 and 7.8 %; 37.3; 111.4 |

- **The averages repeat the trials.** Only two houses, both with floors, differed noticeably from the trial: in
  their coldest zone by up to 11 points with SmartPI, up or down, and by 2.4 at most with TPI. The plugin says
  "no heat" once when it starts, and from there the runs drift apart. With that one answer put into the trial
  rule, both gave the same figures.
- **What must never happen did not** in 333 runs, 186 of them with unusual homes: relays only, one zone, twenty
  zones, silent thermometers, zones that may not call alone, VT's delay from 0 to 10 minutes. The boiler never
  started with every valve shut, nor on a valve that had not been open for VT's whole delay (a relay's pauses
  apart). No call began without a zone that needs heat, and none went on after its last zone had had enough.
- **A call may last all day.** At -8 °C in the same two houses it ran up to 22 hours a day by temperature and
  about 23 by request; by request some runs had no break for the whole week. The boiler then switches itself
  off and on by the temperature of its water.
- **In homes with relays only the boiler stands still in the relays' pauses** (cycles of 5, 10 and 30
  minutes): for 2.3 hours a day by temperature and 5.4 by request. It burned for less than 10 minutes 29 and
  60 times a day.

### 3.9 By power against VT's power threshold

The way by power of the third beta: a zone asked for its power times its regulator's request, in watts, and the boiler
started when the open zones asked for VT's power threshold together. These are the homes and days of 3.8 with the
plugin's own code for the decision, every zone by power, beside VT's own rule. Each home had two thresholds:
2.8 % of the power of all its zones (48 to 398 W), and 350 W (2.5 to 20 % of it). VT's activation delay was
3 minutes, for VT's rule at 2.8 % it was 2 minutes. Series: `2026-12-29-watts`. These runs, and those of
3.10, were made with the ends of that time (a zone counted from 7 % of its power and was done under
5 %); the rule since then has not been simulated.

Too cold by 0.1 °C, mean and coldest; starts; gas.

| What calls the boiler | SmartPI, 7 °C | SmartPI, -8 °C | TPI, 7 °C | TPI, 0 °C | TPI, -8 °C |
|---|---|---|---|---|---|
| VT's rule, 2.8 % | 6.2 and 15.9 %; 36.7; 39.9 | 6.2 and 19.8 %; 52.8; 91.2 | 1.4 and 7.9 %; 26.2; 47.4 | 2.3 and 4.7 %; 41.5; 78.0 | 3.8 and 7.9 %; 41.2; 111.6 |
| By power, 2.8 % | 5.7 and 15.2 %; 35.5; 39.8 | 6.0 and 18.5 %; 52.2; 91.2 | 1.3 and 7.3 %; 24.7; 47.3 | 2.1 and 3.7 %; 39.5; 77.9 | 3.6 and 7.1 %; 41.0; 111.6 |
| VT's rule, 350 W | 14.4 and 38.1 %; 29.4; 39.1 | 11.1 and 31.9 %; 48.2; 90.8 | 3.9 and 12.7 %; 21.6; 47.0 | 5.7 and 14.5 %; 34.8; 77.6 | 6.0 and 12.4 %; 36.2; 111.4 |
| By power, 350 W | 13.4 and 29.8 %; 30.8; 39.2 | 7.5 and 21.4 %; 49.3; 91.0 | 3.9 and 13.4 %; 21.9; 47.3 | 4.1 and 10.5 %; 33.4; 77.5 | 4.0 and 7.2 %; 39.0; 111.5 |
| The same, the smallest zone also alone, from 30 % of its power | 10.6 and 25.0 %; 32.0; 39.4 | 7.0 and 20.7 %; 49.7; 91.0 | 2.8 and 9.9 %; 22.4; 47.2 | 3.1 and 6.2 %; 34.1; 77.6 | 3.5 and 7.1 %; 39.5; 111.5 |

- **The height of the threshold decides most.** At 2.8 % of the power the rooms were as warm as with VT's rule. At 350 W the boiler started 2 to 6 times a day less often, but in mild weather
  the rooms were colder. Worst was the smallest home, where 350 W is 20 % of the power: its coldest zone was too
  cold for 31 to 73 % of the time (SmartPI, 7 °C, three seeds).
- **At the same threshold the rooms were as warm as with VT's rule or warmer.** At 350 W the coldest zone was too
  cold for 4 to 11 points less in four of the five columns, and the same in the fifth. In extra runs at 700 W,
  not in the table, it was 13 to 24 points less, for 2 to 7 more starts a day (not tried with SmartPI at -8 °C).
- **With radiator valves alone the calls are longer and fewer,** because each zone was then heated to its own end and the call did not stop when
  the sum fell under the threshold. The burner starts about as often: in a long call the boiler paces itself.
- **Every valve shut:** VT's rule still called the boiler for up to 0.9 hours a day, the plugin for 0.03 at most
  (the averages of the columns).
- **Watts of its own for the smallest zone** ("Alone from") help in mild weather, for about one more start a day.
- **Gas** differed by 2 % at most, and less was used where the rooms were colder. No saving is shown.
- **What stays cold,** as with VT's rule alone (-8 °C, TPI): with a threshold above the power of all zones, or
  with none, nothing started the boiler, and the house cooled down. A room of 257 W, heated alone against a
  threshold of 350 W, fell to 14 °C in three days. With an "Alone from" of 30 % of its power the rooms stayed at 21 °C.
- **What must never happen did not,** in 718 runs, 260 of them with unusual homes and thresholds: off, not
  readable, moving, very low, out of reach. Besides the points of 3.8 this now also covers that no call begins
  under the threshold, and that none fails to begin when the open zones reach it.

### 3.10 Both ways in one home

The two ways are never added: the boiler starts when the zones by temperature are enough, or the zones by power.
This was compared with a rule that adds them, with the largest zone, the smallest one or every second zone by
temperature and the others by power, against 48 to 398 W, 350 W and 1500 W. The other days and homes are those
of 3.8. Series: `2026-12-29-watts-only`.

- **The price is a little warmth.** With the smallest zone or every second one by temperature the coldest zone was
  too cold for 0.4 and 0.8 points longer with TPI, 1 and 2 points with SmartPI. A zone just short of its limit
  waits until its own way is enough, usually 3 to 25 minutes. Starts and gas were the same.
- **With the largest zone by temperature nothing changed:** its automatic limit is so low that it calls alone at the
  first step of its thermometer.
- **A high own limit for a large zone can leave a small one cold.** In a home of two rooms the large one called by
  temperature only at 0.5 °C, and the small one, 515 W, by power against 350 W. The small room was 0.5 °C too cold
  for 22 % of the time instead of 7: for up to 3 hours each was nearly enough in its own way, and nobody called.
  Give such a small zone an "Alone from", or the large one a lower limit.
- **A home with one way alone** gave the same figures as before in every run.
- **What must never happen did not,** in 695 runs: no start of one way with the other's help, none without enough,
  none with every valve shut.

## 4. What the simulator cannot tell

- **The real saving of gas.** The water always flows at 60 °C and the boiler's efficiency never changes: no
  condensing gain, no weather curve.
- **The pipes and the boiler's own pauses.** A valve that is open alone gets its full flow, and the boiler's
  minimum pause is mostly left out, so a real boiler probably starts less often.
- **Life in the house and long learning.** Every day has the same people, sun and airing, and no window opened
  by surprise. SmartPI learned for two weeks at most.
- **Thermal actuators** close as slowly as they open. This is assumed, not measured.

## 5. Tried and dropped

| What | Why | Series |
|---|---|---|
| Keeping the call while the need passes from zone to zone | nothing with a 30-minute relay cycle (72.5 starts instead of 73.9); it helped only at 10 to 15 minutes, a cycle better avoided | `2026-12-25-p8-sim` |
| Keeping the call through every break of a relay | the boiler was called with its valves shut for up to 324 minutes a day | `2026-12-25-p8-sim` |
| Keeping a relay's vote through longer breaks, 5-minute cycle (earlier beta) | 53 starts instead of 33 and no warmer | `2026-12-27-relay-hold` |
| A minimum of open radiators before a start | no gain | `2026-12-27-combos` |
| Ending the call when less than one whole zone is open (earlier beta) | floors too cold for 10.5 points more | `2026-12-27-combos` |
| A later call for a zone that is cold alone (0.3 °C, 15 minutes) | about one start a day fewer, no gas saved, colder | `2026-12-27-combos` |
| Collecting the requests over time before a start | 2 to 4 starts a day fewer, no warmer | `2026-12-28-above-setpoint` |
| A lower end for the sum of requests | **chance:** two seeds gave 1.3 and 1.2 points less cold, a new one 0.7 more | `2026-12-28-above-setpoint` |
| Ending the call early when only small zones that joined are left | at most half a start a day fewer, up to 2 points colder in the coldest room | `2026-12-28-two-ways` |
| Only the valves of the zones that called carry a burn on | with floors and radiators on relays the boiler stopped in every pause: coldest zone too cold by 0.1 °C for 27.9 instead of 20.1 % (SmartPI, 7 °C) | `2026-12-28-two-ways` |
