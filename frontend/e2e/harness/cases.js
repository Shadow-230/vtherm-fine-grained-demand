// What the plugin answers in each case the browser tests run (plan H §8 and §15.4), and what Versatile
// Thermostat says of its central boiler beside it. Pure data and functions, no page: the harness (in
// the browser) and the tests (in Node) both read it. Generic sample values only.
//
// An answer is the name of a shared answer (`frontend/tests/fixtures/<name>.json`, which the Python tests
// compare with what the command really sends), or `generate` for the one that is not a shared file (20
// zones with long names), or `error` for a command that is refused.

/** The thermostats the fake dashboard lists, by their configuration entry; the plugin's zones are
 * these (a zone's id is its thermostat's entry id). */
export const THERMOSTATS = [
  { id: "entry-living", name: "Living room", area: "living_room", climate: "climate.living_room", switch: "switch.living_room_heater", temperature: 20.6, target: 21.8, action: "heating", power: 97 },
  { id: "entry-garage", name: "Garage", area: "garage", climate: "climate.garage", switch: "switch.garage_heater", temperature: 12, target: 12, action: "idle", power: 0 },
  { id: "entry-kitchen", name: "Kitchen", area: "kitchen", climate: "climate.kitchen", switch: "switch.kitchen_heater", temperature: 21.8, target: 22, action: "idle", power: 0 },
  { id: "entry-study", name: "Study", area: "study", climate: "climate.study", switch: "switch.study_heater", temperature: 19, target: 20, action: "idle", power: 0 },
];

/** Versatile Thermostat's boiler as its entities say it. */
const ON = { state: "on", ready: true, count: 2, countThreshold: 2, power: 1.8, powerThreshold: 4 };
const OFF = { state: "off", ready: true, count: 1, countThreshold: 2, power: 0.7, powerThreshold: 4 };

/** The zones of the record of a case: the ids and names of the thermostats the shared answer has. */
const ZONES_OF_ANSWER = [
  { id: "entry-living", title: "Living room" },
  { id: "entry-bedroom", title: "Bedroom" },
  { id: "entry-hallway", title: "Hallway" },
];

/** Those of the answer in which no zone asks. */
const ZONES_OF_IDLE = [{ id: "entry-living", title: "Living room" }, { id: "entry-bedroom", title: "Bedroom" }, { id: "entry-pantry", title: "Pantry" }];

/** The cases. `history` and `zones`: the record beside the answer, as in the tab's cases below. `thermostat` is the thermostat whose page the tests open. */
export const CASES = {
  // The plugin asks for heat: the sample of the plan (three zones count, one is closed, one cannot be read).
  asking: { fixture: "heat-requests", boiler: ON, thermostat: "entry-living", history: "filled", zones: ZONES_OF_ANSWER },
  // No answer now: Versatile Thermostat cannot be read, its thresholds decide.
  no_answer: { fixture: "defer-not-readable", boiler: OFF, thermostat: "entry-living", history: "filled", zones: ZONES_OF_ANSWER },
  // A thermostat Versatile Thermostat's central boiler does not count, beside a house that asks.
  not_counted: { fixture: "heat-requests", boiler: ON, thermostat: "entry-garage", history: "empty", zones: ZONES_OF_ANSWER },
  // 20 zones with long names.
  many: { generate: "many", boiler: ON, thermostat: "entry-living", history: "busy", zones: "many" },
  // Every zone switched off (a summer, a house away), after an hour and a half with short calls.
  all_off: { generate: "all_off", boiler: OFF, thermostat: "entry-living", history: "young", zones: ZONES_OF_IDLE },
  // Zones held back by their switch ask, and nothing else does: the boiler is not called, they are named.
  held_back: { fixture: "idle-only-joining", boiler: OFF, thermostat: "entry-study", history: "young", zones: ZONES_OF_IDLE },
  // The plugin hands the decision over (no answer now) while a zone asks in full and control is active: the house
  // and the thermostat's tile both say that Versatile Thermostat decides (plan H §15.8 item 1).
  deferred: { fixture: "defer-active-full-zone", boiler: OFF, thermostat: "entry-living", history: "filled", zones: ZONES_OF_ANSWER },
  // The plugin is not running: Versatile Thermostat's thresholds are named.
  not_running: { error: { code: "not_running", message: "The plugin is not running" }, boiler: OFF, thermostat: "entry-living", history: { error: { code: "not_running", message: "The plugin is not running" } }, zones: ZONES_OF_ANSWER },
};

export const CASE_NAMES = Object.keys(CASES);

/** The words each case must show in each language (a few, not the whole screen). */
export const EXPECTED = {
  asking: { house: { en: ["Heat needed", "Zones that count: 3 of 5", "Cannot be read: Study"], pl: ["Ciepło potrzebne", "Strefy, które się liczą: 3 z 5", "Nie da się odczytać: Study"] }, zone: { en: ["Yes, it asks for heat"], pl: ["Tak, prosi o ciepło"] } },
  no_answer: { house: { en: ["No answer now", "Versatile Thermostat's own thresholds decide now", "Heating now: Living room"], pl: ["Teraz brak odpowiedzi", "Teraz decydują progi Versatile Thermostat", "Teraz grzeją: Living room"] }, zone: { en: ["Not known now"], pl: ["Teraz nie wiadomo"] } },
  not_counted: { house: { en: ["Heat needed"], pl: ["Ciepło potrzebne"] }, zone: { en: ["does not count this thermostat"], pl: ["nie liczy tego termostatu"] } },
  many: { house: { en: ["Heat needed", "Zones that count: 12 of 20"], pl: ["Ciepło potrzebne", "Strefy, które się liczą: 12 z 20"] }, zone: { en: ["Yes, it asks for heat"], pl: ["Tak, prosi o ciepło"] } },
  all_off: { house: { en: ["No heat needed", "All zones are off", "the boiler starts from 1", "Zones that count: 0 of 3", "Votes and the boiler's start limit", "More on the page"], pl: ["Ciepło niepotrzebne", "Wszystkie strefy są wyłączone", "kocioł rusza od 1", "Strefy, które się liczą: 0 z 3", "Głosy i próg startu kotła", "Więcej na stronie"] }, zone: { en: ["No: the zone is off"], pl: ["Nie: strefa jest wyłączona"] } },
  held_back: { house: { en: ["The boiler is not called", "Only zones that may not call the boiler alone now ask", "Ask, but may not call the boiler alone now: Study, Attic"], pl: ["Kocioł nie jest wzywany", "Proszą tylko strefy, które teraz nie mogą same wzywać kotła", "Proszą, ale teraz nie mogą same wzywać kotła: Study, Attic"] }, zone: { en: ["Asks, but may not call the boiler alone now"], pl: ["Prosi o ciepło, ale teraz nie może sama wzywać kotła"] } },
  deferred: { house: { en: ["No answer now", "Versatile Thermostat's own thresholds decide now", "Heating now: Living room"], pl: ["Teraz brak odpowiedzi", "Teraz decydują progi Versatile Thermostat", "Teraz grzeją: Living room"] }, zone: { en: ["Yes, it asks for heat", "The plugin does not decide about the boiler now"], pl: ["Tak, prosi o ciepło", "Wtyczka nie decyduje teraz o kotle"] } },
  not_running: { house: { en: ["The plugin is not running", "Versatile Thermostat's own thresholds decide now", "Heating now: Living room"], pl: ["Wtyczka nie działa", "Teraz decydują progi Versatile Thermostat", "Teraz grzeją: Living room"] }, zone: { en: ["The plugin is not running"], pl: ["Wtyczka nie działa"] } },
};

/** What Home Assistant says of the thermostats in every case, beyond what they do (`THERMOSTATS`): the zones
 * tile reads it, whatever the plugin answers. The kitchen is off; the study carries Versatile
 * Thermostat's alert for its safety mode. */
export const STATE_TWEAKS = {
  "entry-kitchen": { state: "off" },
  "entry-study": { messages: ["safety_detected"] },
};

/** What the zones tile must show on the Overview, in every case: its title, how many thermostats there
 * are and how many heat (the living room only), one off, and the study's alert (plan J §D.7). */
const TILE = {
  en: ["Zones", "4 thermostats, heating: 1", "Off 1", "Study: safety mode"],
  pl: ["Strefy", "4 termostaty, grzeją: 1", "Wyłączone 1", "Study: tryb bezpieczny"],
};
/** What each case adds: with the plugin's answer its votes; without, why and the counts of Home Assistant's. */
const TILE_MORE = {
  asking: { en: ["Full vote"], pl: ["Cały głos"] },
  no_answer: { en: ["gives no answer now, Versatile Thermostat decides", "Heating 1"], pl: ["nie daje teraz odpowiedzi, decyduje Versatile Thermostat", "Grzeją 1"] },
  not_counted: { en: ["Full vote"], pl: ["Cały głos"] },
  many: { en: ["Full vote"], pl: ["Cały głos"] },
  held_back: { en: ["No vote"], pl: ["Bez głosu"] },
  all_off: { en: ["No vote"], pl: ["Bez głosu"] },
  deferred: { en: ["gives no answer now, Versatile Thermostat decides", "Heating 1"], pl: ["nie daje teraz odpowiedzi, decyduje Versatile Thermostat", "Grzeją 1"] },
  not_running: { en: ["The plugin is not running, Versatile Thermostat decides", "Heating 1"], pl: ["Wtyczka nie działa, decyduje Versatile Thermostat", "Grzeją 1"] },
};
for (const [name, more] of Object.entries(TILE_MORE)) {
  EXPECTED[name].zones = { en: [...TILE.en, ...more.en], pl: [...TILE.pl, ...more.pl] };
}

const LONG = [
  "Upstairs guest bedroom above the garage",
  "Ground floor west wing corridor",
  "Children's playroom with the sloping ceiling",
  "Home office behind the staircase",
  "Utility room next to the boiler cupboard",
  "Master bedroom with the dressing room",
  "Winter garden facing the orchard",
  "Cellar workshop and wine store",
  "Guest bathroom, second floor, east",
  "Reading room over the porch",
  "Attic studio under the north gable",
  "Entrance hall and cloakroom",
];

/** The answer for 20 zones with long names: 12 count (full and partial), 3 are closed, 2 have an
 * opening that is not known, 3 cannot be read; some long titles carry no space a line could break at. */
export function manyAnswer() {
  const zones = [];
  const row = (n, title, extra) => ({
    id: n === 1 ? "entry-living" : `entry-zone-${String(n).padStart(2, "0")}`,
    title,
    state: "full",
    role: "counted",
    rule: "demand",
    blocked: null,
    problem: null,
    alone: false,
    demand: 97,
    shortfall: 1.2,
    waiting_min: null,
    setpoint: 21,
    temperature: Math.round((21 - (extra.shortfall ?? 1.2)) * 100) / 100,
    ...extra,
  });
  for (let i = 0; i < 12; i += 1) {
    const kind = i % 3;
    zones.push(
      row(i + 1, `${LONG[i]} number ${i + 1}`, {
        state: kind === 2 ? "partial" : "full",
        rule: ["demand", "waited", "partial_shortfall"][kind],
        shortfall: Math.round((2.4 - i * 0.17) * 10) / 10,
        demand: kind === 0 ? 97 : 40,
        waiting_min: kind === 0 ? null : 12,
      }),
    );
  }
  for (let i = 12; i < 15; i += 1) zones.push(row(i + 1, `${LONG[i - 12]} closed ${i + 1}`, { role: "closed", shortfall: 0.2, demand: 100 }));
  for (let i = 15; i < 17; i += 1) zones.push(row(i + 1, `Opening not known ${"Verylongnamewithoutaspace".repeat(2)}${i + 1}`, { role: "opening_unknown", shortfall: 0.1, demand: 99 }));
  for (let i = 17; i < 20; i += 1) {
    zones.push(row(i + 1, `${LONG[i % LONG.length]} unreadable ${i + 1}`, { state: null, role: "unreadable", rule: "none", blocked: "stale", problem: "stale", demand: null, shortfall: null }));
  }
  const requests = zones.filter((zone) => zone.role === "counted").reduce((sum, zone) => sum + (zone.state === "full" ? 1 : 0.5), 0);
  return {
    answer: "heat",
    reason: "requests",
    control: "active",
    unit: "°C",
    zones,
    others: [],
    issues: [
      { id: "thresholds_zero", key: "thresholds_zero", placeholders: {} },
      { id: "zone_unreadable_entry-zone-18", key: "zone_stale", placeholders: { zone: zones[17].title } },
    ],
    house: { requests, power_w: null },
    limits: {
      call_on: 1.0,
      call_off: 0.0,
      power_on_w: null,
      power_off_w: null,
      demand_on: 95,
      demand_off: 10,
      wait_on: 0.3,
      wait_min: 10,
      very_cold_on: 2.0,
      partial_on: 0.25,
    },
  };
}

/** The answer of a house whose three zones are all switched off. */
export function allOffAnswer() {
  const zones = ZONES_OF_IDLE.map((zone) => ({
    ...zone, state: "skipped", role: "quiet", rule: "none", blocked: "zone_off", problem: null, alone: false,
    demand: 0, temperature: 20.8, setpoint: 7, shortfall: -13.8, waiting_min: null,
  }));
  return { ...manyAnswer(), answer: "idle", reason: "no_requests", zones, issues: [], house: { requests: 0, power_w: null } };
}

// ------------------------------------------------------------------------------------------ the tab
//
// The plugin's own tab, "Fine-Grained Demand", and its page "Overview" (plan J §D.4). It asks two commands:
// the one of the widgets (`dashboard`, answered by the case's shared answer, as above) and `history`, the
// record of the last 24 hours, answered as the case says: a record built here for the moment the page
// asks (`historyAnswer`), an empty one, or a refusal. Generic sample values only.

/** The plugin's second websocket command (`history.py`, `COMMAND`). */
export const HISTORY_COMMAND = "vtherm_fine_grained_demand/history";

/** The cases of the tab. `history`: `filled`, `young`, `empty`, `busy` (many zones and points) or `{ error }` for a
 * refusal; `power`: the power criterion is on in the record; `zones`: those of the record. */
export const TAB_CASES = {
  // A day with something in it: the votes change, a gap, a stretch Versatile Thermostat decided, the start limit
  // changes once, the power criterion on.
  tab_filled: { fixture: "heat-requests", boiler: ON, history: "filled", power: true, zones: ZONES_OF_ANSWER },
  // The same day in degrees Fahrenheit (the zones' list is in Home Assistant's unit), the power criterion off.
  tab_fahrenheit: { fixture: "heat-fahrenheit", boiler: ON, history: "filled", power: false, zones: ZONES_OF_ANSWER.slice(0, 2) },
  // Nothing recorded yet: the chart fills with time.
  tab_empty: {
    fixture: "idle-no-requests",
    boiler: OFF,
    history: "empty",
    power: false,
    zones: ZONES_OF_IDLE,
  },
  // A record that began not an hour and a half ago, with short calls: the chart begins with it. One zone is off.
  tab_young: { fixture: "idle-no-requests", boiler: OFF, history: "young", power: false, zones: ZONES_OF_IDLE },
  // 20 zones with long names and 1500 points: the layout under load.
  tab_busy: { generate: "many", boiler: ON, history: "busy", power: true, zones: "many" },
  // The plugin is not running (both commands refused): the page says so and shows nothing else.
  tab_not_running: {
    error: { code: "not_running", message: "The plugin is not running" },
    boiler: OFF,
    history: { error: { code: "not_running", message: "The plugin is not running" } },
    power: false,
    zones: ZONES_OF_ANSWER,
  },
};

export const TAB_CASE_NAMES = Object.keys(TAB_CASES);

/** The case of either kind, by name. */
export function caseOf(name) {
  return CASES[name] ?? TAB_CASES[name];
}

/** The zones of a case's record. */
export function tabZones(name) {
  const found = caseOf(name);
  if (found.zones === "many") return manyAnswer().zones.map((zone) => ({ id: zone.id, title: zone.title }));
  return found.zones;
}

/** A small generator with a fixed seed, so a record is the same at every run. */
function seeded(seed) {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

/**
 * The record of the last 24 hours as `history.py` sends it, built for `now` (UTC seconds): `{ from, to, zones:
 * [{ id, title }], points: [[t, votes, call, call_on, call_off, decided_by, [[zone index, state]]]], power:
 * null | { on_w, off_w, points: [[t, w]] }, gaps: [[from, to]] }`. `kind`: `filled`, `young`, `empty` or `busy`.
 */
export function historyAnswer(kind, now, zones, power) {
  const to = Math.floor(now);
  const from = to - 86400;
  const base = { from, to, zones, points: [], power: null, gaps: [] };
  if (kind === "empty") return base;
  const hour = (hours) => Math.floor(from + hours * 3600);
  const every = (state) => zones.map((_, index) => [index, state]);
  if (kind === "busy") {
    const random = seeded(7);
    const states = ["none", "half", "half_uncounted", "full", "full_uncounted", "unknown"];
    const count = 1500;
    const points = [];
    for (let at = 0; at < count; at += 1) {
      const changes = [];
      for (let zone = 0; zone < zones.length; zone += 1) {
        if (at === 0 || random() < 0.05) changes.push([zone, states[Math.floor(random() * states.length)]]);
      }
      // A stretch Versatile Thermostat decided has no votes and no call of ours (as in the filled day).
      const vt = random() < 0.1;
      const votes = Math.round(random() * 40) / 10;
      const call = random() < 0.5;
      points.push([Math.floor(from + ((at + 1) / (count + 1)) * 86400), vt ? null : votes, vt ? null : call, 1, 0, vt ? "vt" : "plugin", changes]);
    }
    return {
      ...base,
      points,
      gaps: [[hour(4), hour(5)], [hour(13), hour(13.5)]],
      power: { on_w: 1500, off_w: 500, points: points.filter((_, at) => at % 5 === 0).map((one) => [one[0], Math.floor(random() * 2000)]) },
    };
  }
  if (kind === "young") {
    const row = (minutes, votes, call, ...marks) => [to - minutes * 60, votes, call, 1, 0, "plugin", marks.map((mark, index) => [index, mark])];
    return {
      ...base,
      points: [
        row(82, 0, false, "none", "none", "none"),
        row(75, 1, true, "full", "none", "none"),
        row(68, 0, false, "none", "none", "none"),
        row(50, 0.5, false, "half", "none", "none"),
        row(46, 1, true, "full", "none", "none"),
        row(41, 2, true, "full", "none", "full"),
        row(37, 1.5, true, "full", "half", "none"),
        row(31, 0, false, "none", "none", "none"),
        row(12, 1, true, "full", "none", "none"),
        row(7, 0.5, true, "half", "none", "none"),
        row(3, 0, false, "none", "none", "none"),
      ],
    };
  }
  // filled: the votes of the three zones of the sample answer (the third is `Hallway`).
  const state = (...marks) => marks.map((mark, index) => [index, mark]).filter(([index]) => index < zones.length);
  const points = [
    [hour(0.5), 0, false, 1, 0, "plugin", every("none")],
    [hour(5), 1.5, true, 1, 0, "plugin", state("full", "half", "none")],
    [hour(7), 2.5, true, 1, 0, "plugin", state("full", "half", "full")],
    [hour(9), 0.5, false, 1, 0, "plugin", state("none", "half", "none")],
    // from 11:00 to 12:30 nobody watched (a gap); then Versatile Thermostat decides for an hour and a half
    [hour(12.5), null, null, 1, 0, "vt", every("unknown")],
    [hour(14), 0, false, 1, 0, "plugin", every("none")],
    [hour(18), 3, true, 1.5, 0, "plugin", state("full", "full_uncounted", "half")],
    [hour(23.5), 2, true, 1.5, 0, "plugin", state("full", "none")],
  ];
  return {
    ...base,
    points,
    gaps: [[hour(11), hour(12.5)]],
    power: power
      ? { on_w: 1500, off_w: 500, points: [[hour(0.5), 0], [hour(7), 1800], [hour(9), 300], [hour(18), 2200]] }
      : null,
  };
}

/** What the record of a case is, for the harness at `now`: the answer, or the refusal as `{ error }`. */
export function historyOfCase(name, now) {
  const found = caseOf(name);
  if (found.history?.error) return { error: found.history.error };
  return historyAnswer(found.history, now, tabZones(name), found.power === true);
}

/** The words each tab case must show, in each language, on the page and in the chart (not the whole screen). */
const HEADINGS = {
  en: ["Now", "Votes of the zones", "The last hours", "Zones"],
  pl: ["Teraz", "Głosy stref", "Ostatnie godziny", "Strefy"],
};
const CHART = {
  en: ["Votes and the boiler's start limit", "Boiler call (the plugin's call, not the flame)", "No data", "Versatile Thermostat or another plugin decided", "Asks, but does not count"],
  pl: ["Głosy i próg startu kotła", "Wezwanie kotła (wezwanie wtyczki, nie płomień)", "Brak danych", "Decydował Versatile Thermostat lub inna wtyczka", "Prosi, ale się nie liczy"],
};
export const TAB_EXPECTED = {
  tab_filled: {
    en: [...HEADINGS.en, ...CHART.en, "Power the zones ask for", "Starts at 1500 W", "Stops below 500 W", "Living room", "Bedroom", "Hallway", "Heat needed", "set to 21 °C, 1.2 °C missing"],
    pl: [...HEADINGS.pl, ...CHART.pl, "Moc, o którą proszą strefy", "Rusza od 1500 W", "Staje poniżej 500 W", "Living room", "Bedroom", "Hallway", "Ciepło potrzebne", "nastawa 21 °C, brakuje 1,2 °C"],
  },
  tab_fahrenheit: {
    en: [...HEADINGS.en, ...CHART.en, "Living room", "Bedroom", "1.8 °F missing", "0.9 °F missing"],
    pl: [...HEADINGS.pl, ...CHART.pl, "Living room", "Bedroom", "brakuje 1,8 °F", "brakuje 0,9 °F"],
  },
  tab_empty: {
    en: [...HEADINGS.en, "The chart fills with time: nothing has been recorded yet.", "No heat needed", "No zone asks for heat"],
    pl: [...HEADINGS.pl, "Wykres wypełni się z czasem: nic jeszcze nie zapisano.", "Ciepło niepotrzebne", "Żadna strefa nie prosi o ciepło"],
  },
  tab_young: { en: [...HEADINGS.en, ...CHART.en, "No: the zone is off"], pl: [...HEADINGS.pl, ...CHART.pl, "Nie: strefa jest wyłączona"] },
  tab_busy: {
    en: [...HEADINGS.en, ...CHART.en, "Power the zones ask for", "Upstairs guest bedroom above the garage number 1"],
    pl: [...HEADINGS.pl, ...CHART.pl, "Moc, o którą proszą strefy", "Upstairs guest bedroom above the garage number 1"],
  },
  tab_not_running: { en: ["The plugin is not running"], pl: ["Wtyczka nie działa"] },
};

/** What the chart's words say of a moment after the reader presses the left arrow on it once (a few minutes
 * before the end of the day, where the last point of the record still holds). */
export const TAB_READOUT = {
  tab_filled: { en: ["Votes: 2; the boiler starts from 1.5", "Boiler call: the plugin calls the boiler"], pl: ["Głosy: 2; kocioł rusza od 1,5", "Wezwanie kotła: wtyczka wzywa kocioł"] },
  tab_fahrenheit: { en: ["Votes: 2; the boiler starts from 1.5"], pl: ["Głosy: 2; kocioł rusza od 1,5"] },
  tab_young: { en: ["the boiler starts from 1 ", "Boiler call: the plugin"], pl: ["kocioł rusza od 1 ", "Wezwanie kotła: wtyczka"] },
  tab_busy: { en: ["Boiler call:"], pl: ["Wezwanie kotła:"] },
};

/** Whether each tab case has a chart on the page: `chart` (drawn), `empty` (the words that it fills with
 * time), or `none`. */
export const TAB_CHART = { tab_filled: "chart", tab_fahrenheit: "chart", tab_young: "chart", tab_empty: "empty", tab_busy: "chart", tab_not_running: "none" };
