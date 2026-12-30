// What the plugin answers in each case the browser tests run (plan H §8 and §15.4), and what Versatile
// Thermostat says of its central boiler beside it. Pure data and functions, no page: the harness (in
// the browser) and the tests (in Node) both read it. Generic sample values only.
//
// An answer is the name of a shared answer (`frontend/tests/fixtures/<name>.json`, which the Python tests
// compare with what the command really sends), or `generate` for one that is not a shared file (20 zones
// with long names, every zone off, a zone that may not call alone), or `error` for a command that is refused.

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

/** The zones of the record of a case: ids and names of zones a house may have. */
const ZONES_OF_ANSWER = [
  { id: "entry-living", title: "Living room" },
  { id: "entry-bedroom", title: "Bedroom" },
  { id: "entry-hallway", title: "Hallway" },
];

/** Those of the answer in which no zone asks. */
const ZONES_OF_IDLE = [{ id: "entry-bedroom", title: "Bedroom" }, { id: "entry-living", title: "Living room" }, { id: "entry-pantry", title: "Pantry" }];

/** Those of the answer in which three zones ask, of the one with two zones, and of the one in which none is in use. */
const ZONES_OF_TOGETHER = [{ id: "entry-bedroom", title: "Bedroom" }, { id: "entry-living", title: "Living room" }, { id: "entry-kitchen", title: "Kitchen" }];
const ZONES_OF_TWO = ZONES_OF_TOGETHER.slice(0, 2);
const ZONES_OF_ALL_OFF = [{ id: "entry-office", title: "Office" }, { id: "entry-guest", title: "Guest room" }, { id: "entry-cellar", title: "Cellar" }];

/** Those of the house in which the only zone that asks may not call alone. */
const ZONES_OF_HELD_BACK = [{ id: "entry-study", title: "Study" }, { id: "entry-living", title: "Living room" }];

/** The cases. `history` and `zones`: the record beside the answer, as in the tab's cases below. `thermostat` is the thermostat whose page the tests open. */
export const CASES = {
  // The plugin asks for heat: two zones by power start the boiler only together, a third by temperature joins them.
  asking: { fixture: "heat-together", boiler: ON, thermostat: "entry-living", history: "filled", zones: ZONES_OF_ANSWER },
  // No answer now: Versatile Thermostat cannot be read, its thresholds decide.
  no_answer: { fixture: "defer-not-readable", boiler: OFF, thermostat: "entry-living", history: "filled", zones: ZONES_OF_ANSWER },
  // A thermostat Versatile Thermostat's central boiler does not count, beside a house that asks.
  not_counted: { fixture: "heat-roles", boiler: ON, thermostat: "entry-garage", history: "empty", zones: ZONES_OF_ANSWER },
  // 20 zones with long names.
  many: { generate: "many", boiler: ON, thermostat: "entry-living", history: "busy", zones: "many" },
  // Every zone switched off (a summer, a house away), after an hour and a half with short calls.
  all_off: { generate: "all_off", boiler: OFF, thermostat: "entry-living", history: "young", zones: ZONES_OF_IDLE },
  // The only zone that needs heat may not call the boiler alone: it is not called, and the zone is named.
  // All its zones are by power: nothing of the other way is on any page.
  held_back: { generate: "held_back", boiler: OFF, thermostat: "entry-study", history: "young_power", zones: ZONES_OF_HELD_BACK },
  // The plugin hands the decision over (no answer now) while a zone asks in full and control is active: the house
  // and the thermostat's tile both say that Versatile Thermostat decides (plan H §15.8 item 1).
  deferred: { fixture: "defer-active-full-zone", boiler: OFF, thermostat: "entry-living", history: "filled", zones: ZONES_OF_ANSWER },
  // The plugin is not running: Versatile Thermostat's thresholds are named.
  not_running: { error: { code: "not_running", message: "The plugin is not running" }, boiler: OFF, thermostat: "entry-living", history: { error: { code: "not_running", message: "The plugin is not running" } }, zones: ZONES_OF_ANSWER },
};

export const CASE_NAMES = Object.keys(CASES);

/** The words each case must show in each language (a few, not the whole screen). */
export const EXPECTED = {
  asking: { house: { en: ["Heat needed", "Zones that count: 3 of 3: Bedroom (90 W), Kitchen (90 W), Living room (0.06 °C missing)"], pl: ["Ciepło potrzebne", "Strefy, które się liczą: 3 z 3: Bedroom (90 W), Kitchen (90 W), Living room (brakuje 0,06 °C)"] }, zone: { en: ["0.06 °C below its setpoint", "Starts the boiler by itself from 0.1 °C below its setpoint"], pl: ["Brakuje 0,06 °C do nastawy", "Sama uruchamia kocioł, gdy brakuje jej 0,1 °C"] } },
  no_answer: { house: { en: ["No answer now", "Versatile Thermostat's own thresholds decide now", "Heating now: Living room"], pl: ["Teraz brak odpowiedzi", "Teraz decydują progi Versatile Thermostat", "Teraz grzeją: Living room"] }, zone: { en: ["Not known now"], pl: ["Teraz nie wiadomo"] } },
  not_counted: { house: { en: ["Heat needed", "Cannot be read: Porch", "Way of calling not chosen: Loft"], pl: ["Ciepło potrzebne", "Nie da się odczytać: Porch", "Nie wybrano mechanizmu: Loft"] }, zone: { en: ["does not count this thermostat"], pl: ["nie liczy tego termostatu"] } },
  many: { house: { en: ["Heat needed", "Zones that count: 12 of 20"], pl: ["Ciepło potrzebne", "Strefy, które się liczą: 12 z 20"] }, zone: { en: ["Starts the boiler by itself"], pl: ["Sama uruchamia kocioł"] } },
  all_off: { house: { en: ["No heat needed", "All zones are off", "nobody asks", "starts at the mark", "starts at 1500 W", "stops under 1450 W", "Zones that count: 0 of 3", "More on the page"], pl: ["Ciepło niepotrzebne", "Wszystkie strefy są wyłączone", "nikt nie prosi", "start od kreski", "rusza od 1500 W", "staje poniżej 1450 W", "Strefy, które się liczą: 0 z 3", "Więcej na stronie"] }, zone: { en: ["No: the zone is off"], pl: ["Nie: strefa jest wyłączona"] } },
  held_back: { house: { en: ["The boiler is not called", "Only one zone needs heat, and it may not call the boiler alone", "May not call the boiler alone, and count towards a start for no more than the others together: Study"], pl: ["Kocioł nie jest wzywany", "Ciepła potrzebuje tylko jedna strefa, a ona nie może sama wołać kotła", "Nie mogą same wołać kotła, a do startu liczą się najwyżej za tyle, co pozostałe razem: Study"] }, zone: { en: ["Asks for 1600 W of 2000 W", "Never alone, only helps the others"], pl: ["Prosi o 1600 W z 2000 W", "Nigdy sama, tylko pomaga innym"] } },
  deferred: { house: { en: ["No answer now", "Versatile Thermostat's own thresholds decide now", "Heating now: Living room"], pl: ["Teraz brak odpowiedzi", "Teraz decydują progi Versatile Thermostat", "Teraz grzeją: Living room"] }, zone: { en: ["The plugin does not decide about the boiler now"], pl: ["Wtyczka nie decyduje teraz o kotle"] } },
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
/** What each case adds: with the plugin's answer what counts; without, why and the counts of Home Assistant's. */
const TILE_MORE = {
  asking: { en: ["Needs heat and counts"], pl: ["Potrzebuje ciepła i się liczy"] },
  no_answer: { en: ["gives no answer now, Versatile Thermostat decides", "Heating 1"], pl: ["nie daje teraz odpowiedzi, decyduje Versatile Thermostat", "Grzeją 1"] },
  not_counted: { en: ["Does not count now"], pl: ["Nie liczy się teraz"] },
  many: { en: ["Needs heat and counts"], pl: ["Potrzebuje ciepła i się liczy"] },
  held_back: { en: ["Does not count now"], pl: ["Nie liczy się teraz"] },
  all_off: { en: ["Does not count now"], pl: ["Nie liczy się teraz"] },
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

/** A zone's row as the command sends it: by temperature, warm enough, in no call. */
export function zoneRow(extra) {
  return {
    state: "none",
    role: "warm",
    way: "temperature",
    blocked: null,
    problem: null,
    may_call: true,
    member: null,
    holds: false,
    demand: 0,
    shortfall: 0,
    fill: 0,
    asked_w: null,
    power_w: 1000,
    own_limit: 0.1,
    own_limit_w: null,
    to_end: null,
    end_w: null,
    temperature: 21,
    setpoint: 21,
    ...extra,
  };
}

/** The same by power: what it adds are watts, not a share. */
export function powerRow(extra) {
  return zoneRow({ way: "percent", fill: null, asked_w: 0, own_limit: null, ...extra });
}

/** The sum of a way over the zones that count; `null` where the house has no zone of that way. */
function sumOf(zones, way, field) {
  const own = zones.filter((zone) => zone.way === way);
  if (own.length === 0) return null;
  const sum = own.filter((zone) => zone.role === "calls" || zone.role === "adds").reduce((total, zone) => total + (zone[field] ?? 0), 0);
  return Math.round(sum * 100) / 100;
}

/** A whole answer of the command around the given zones; the two sums of the house are never one. */
export function answerWith(zones, patch) {
  const house = { shortage_fill: sumOf(zones, "temperature", "fill"), asked_w: sumOf(zones, "percent", "asked_w"), threshold_w: 1500, hysteresis_w: 50, end_w: null, ran: false };
  return { answer: "heat", reason: "together", control: "active", unit: "°C", zones, others: [], issues: [], house, ...patch };
}

/** The answer for 20 zones with long names: 12 count (half by temperature, half by power), 3 are closed, 2 have an opening that is not
 * known, 3 cannot be read; some long titles carry no space a line could break at. */
export function manyAnswer() {
  const zones = [];
  const row = (n, title, extra) => {
    const shortfall = extra.shortfall === undefined ? 1.2 : extra.shortfall;
    return zoneRow({
      id: n === 1 ? "entry-living" : `entry-zone-${String(n).padStart(2, "0")}`,
      title,
      state: "asks",
      demand: 97,
      shortfall,
      temperature: shortfall === null ? null : Math.round((21 - shortfall) * 100) / 100,
      ...extra,
    });
  };
  const byPower = (asked) => ({ way: "percent", fill: null, asked_w: asked, own_limit: null, own_limit_w: null });
  for (let i = 0; i < 12; i += 1) {
    const shortfall = Math.round((2.4 - i * 0.17) * 10) / 10;
    const asked = 480 - i * 40;
    zones.push(
      row(i + 1, `${LONG[i]} number ${i + 1}`, {
        role: i === 0 ? "calls" : "adds",
        member: i === 0 ? "caller" : "joined",
        holds: true,
        shortfall,
        ...(i < 6
          ? { fill: i === 0 ? 1.2 : 0.1, own_limit: 2, to_end: Math.round((shortfall + 0.1) * 10) / 10 }
          : { ...byPower(asked), demand: asked / 10, end_w: null }),
      }),
    );
  }
  for (let i = 12; i < 15; i += 1) zones.push(row(i + 1, `${LONG[i - 12]} closed ${i + 1}`, { ...byPower(1000), role: "closed", shortfall: 0.2, demand: 100 }));
  for (let i = 15; i < 17; i += 1) zones.push(row(i + 1, `Opening not known ${"Verylongnamewithoutaspace".repeat(2)}${i + 1}`, { role: "opening_unknown", shortfall: 0.1, demand: 99 }));
  for (let i = 17; i < 20; i += 1) {
    zones.push(row(i + 1, `${LONG[i % LONG.length]} unreadable ${i + 1}`, { state: null, role: "unreadable", blocked: "stale", problem: "stale", demand: null, shortfall: null, fill: null, setpoint: null, own_limit: null }));
  }
  return answerWith(zones, {
    reason: "alone",
    issues: [
      { id: "thresholds_zero", key: "thresholds_zero", placeholders: {} },
      { id: "zone_unreadable_entry-zone-18", key: "zone_stale", placeholders: { zone: zones[17].title } },
    ],
  });
}

/** The answer of a house whose three zones, one by power and two by temperature, are all switched off. */
export function allOffAnswer() {
  const zones = ZONES_OF_IDLE.map((zone, at) =>
    (at === 0 ? powerRow : zoneRow)({ ...zone, state: "skipped", role: "quiet", blocked: "zone_off", temperature: 20.8, setpoint: 7, shortfall: null }),
  );
  return answerWith(zones, { answer: "idle", reason: "nothing" });
}

/** The answer of a house by power whose only zone that needs heat asks for enough, but may not call the boiler alone. */
export function heldBackAnswer() {
  const zones = [
    powerRow({ id: "entry-study", title: "Study", state: "asks", role: "adds", may_call: false, demand: 80, shortfall: 1, temperature: 20, asked_w: 1600, power_w: 2000 }),
    powerRow({ id: "entry-living", title: "Living room", role: "quiet" }),
  ];
  return answerWith(zones, { answer: "idle", reason: "not_alone" });
}

/** The generated answer a case names. */
export function generatedAnswer(name) {
  return { many: manyAnswer, all_off: allOffAnswer, held_back: heldBackAnswer }[name]();
}

// ------------------------------------------------------------------------------------------ the tab
//
// The plugin's own tab, "Zone Boiler Demand", and its page "Overview" (plan J §D.4). It asks two commands:
// the one of the widgets (`dashboard`, answered by the case's shared answer, as above) and `history`, the
// record of the last 24 hours, answered as the case says: a record built here for the moment the page
// asks (`historyAnswer`), an empty one, or a refusal. Generic sample values only.

/** The plugin's second websocket command (`history.py`, `COMMAND`). */
export const HISTORY_COMMAND = "vtherm_zone_boiler_demand/history";

/** The cases of the tab. `history`: `filled`, `filled_temperature`, `young`, `young_power`, `empty`, `busy` (many zones and points) or `{ error }` for a
 * refusal; `zones`: those of the record. */
export const TAB_CASES = {
  // A day with something in it: both sums change, a gap, a stretch Versatile Thermostat decided.
  tab_filled: { fixture: "heat-together", boiler: ON, history: "filled", zones: ZONES_OF_TOGETHER },
  // The same day in degrees Fahrenheit (the zones' list is in Home Assistant's unit), all zones by temperature: no watts.
  tab_fahrenheit: { fixture: "heat-fahrenheit", boiler: ON, history: "filled_temperature", zones: ZONES_OF_TWO },
  // Nothing recorded yet: the chart fills with time.
  tab_empty: { fixture: "idle-nothing", boiler: OFF, history: "empty", zones: ZONES_OF_IDLE },
  // A record that began not an hour and a half ago, with short calls: the chart begins with it.
  tab_young: { fixture: "idle-all-off", boiler: OFF, history: "young", zones: ZONES_OF_ALL_OFF },
  // 20 zones with long names and 1500 points: the layout under load.
  tab_busy: { generate: "many", boiler: ON, history: "busy", zones: "many" },
  // The plugin is not running (both commands refused): the page says so and shows nothing else.
  tab_not_running: {
    error: { code: "not_running", message: "The plugin is not running" },
    boiler: OFF,
    history: { error: { code: "not_running", message: "The plugin is not running" } },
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

/** The threshold of the shared answers' house, in watts; the records carry the same. */
const THRESHOLD_W = 150;
/** The watts under which its zones by power end a call. */
const END_W = 100;

/**
 * The record of the last 24 hours as `history.py` sends it, built for `now` (UTC seconds): `{ from, to, zones:
 * [{ id, title }], points: [[t, shortage, asked_w, threshold_w, call, decided_by, [[zone index, state]], end_w]],
 * gaps: [[from, to]] }`; the zones by temperature start the boiler at a shortage of 1, those by power at the
 * threshold, and end their call under `end_w`. `kind`: `filled`, `young`, `empty` or `busy`; `filled_temperature` and `young_power` are the
 * record of a house with one way only.
 */
export function historyAnswer(kind, now, zones) {
  const to = Math.floor(now);
  const from = to - 86400;
  const base = { from, to, zones, points: [], gaps: [] };
  if (kind === "empty") return base;
  const hour = (hours) => Math.floor(from + hours * 3600);
  const every = (state) => zones.map((_, index) => [index, state]);
  if (kind === "busy") {
    const random = seeded(7);
    const states = ["none", "full", "full_uncounted", "unknown"];
    const count = 1500;
    const points = [];
    for (let at = 0; at < count; at += 1) {
      const changes = [];
      for (let zone = 0; zone < zones.length; zone += 1) {
        if (at === 0 || random() < 0.05) changes.push([zone, states[Math.floor(random() * states.length)]]);
      }
      // A stretch Versatile Thermostat decided has no sums and no call of ours (as in the filled day).
      const vt = random() < 0.1;
      const shortage = Math.floor(random() * 200) / 100;
      const asked = Math.floor(random() * 3000);
      const call = random() < 0.5;
      const time = Math.floor(from + ((at + 1) / (count + 1)) * 86400);
      points.push([time, vt ? null : shortage, vt ? null : asked, 1500, vt ? null : call, vt ? "vt" : "plugin", changes, 1450]);
    }
    return { ...base, points, gaps: [[hour(4), hour(5)], [hour(13), hour(13.5)]] };
  }
  const placed = (marks) => marks.map((mark, index) => [index, mark]).filter(([index]) => index < zones.length);
  if (kind === "young" || kind === "young_power") {
    const both = kind === "young";
    const row = (minutes, shortage, asked, call, ...marks) => [to - minutes * 60, both ? shortage : null, asked, THRESHOLD_W, call, "plugin", placed(marks), END_W];
    return {
      ...base,
      points: [
        row(82, 0, 0, false, "none", "none", "none"),
        row(75, 0, 160, true, "full", "none", "none"),
        row(68, 0, 0, false, "none", "none", "none"),
        row(50, 0, 75, false, "full", "none", "none"),
        row(46, 0, 150, true, "full", "none", "none"),
        row(41, 0.5, 210, true, "full", "none", "full"),
        row(37, 0, 170, true, "full", "full_uncounted", "none"),
        row(31, 0, 0, false, "none", "none", "none"),
        row(12, 0, 180, true, "full", "none", "none"),
        row(7, 0, 120, true, "full", "none", "none"),
        row(3, 0, 0, false, "none", "none", "none"),
      ],
    };
  }
  // filled: the zones of the record, up to three.
  const byPower = kind !== "filled_temperature";
  const row = (hours, shortage, asked, call, by, changes) => [hour(hours), shortage, byPower ? asked : null, THRESHOLD_W, call, by, changes, END_W];
  const points = [
    row(0.5, 0, 0, false, "plugin", every("none")),
    row(5, 0.8, 165, true, "plugin", placed(["full", "full", "none"])),
    row(7, 1.4, 255, true, "plugin", placed(["full", "full", "full"])),
    row(9, 0.5, 0, false, "plugin", placed(["none", "full", "none"])),
    // from 11:00 to 12:30 nobody watched (a gap); then Versatile Thermostat decides for an hour and a half
    row(12.5, null, null, null, "vt", every("unknown")),
    row(14, 0, 0, false, "plugin", every("none")),
    row(18, 1.1, 300, true, "plugin", placed(["full", "full_uncounted", "full"])),
    row(23.5, 0.6, 180, true, "plugin", placed(["full", "full"])),
  ];
  return { ...base, points, gaps: [[hour(11), hour(12.5)]] };
}

/** What the record of a case is, for the harness at `now`: the answer, or the refusal as `{ error }`. */
export function historyOfCase(name, now) {
  const found = caseOf(name);
  if (found.history?.error) return { error: found.history.error };
  return historyAnswer(found.history, now, tabZones(name));
}

/** The words each tab case must show, in each language, on the page and in the chart (not the whole screen). */
const HEADINGS = {
  en: ["Now", "How near the boiler is to starting", "The last hours", "Zones"],
  pl: ["Teraz", "Jak blisko do startu kotła", "Ostatnie godziny", "Strefy"],
};
const CHART = {
  en: ["How near the boiler was to starting", "the boiler starts", "Boiler call (the plugin's call, not the flame)", "Needs heat and counts", "Needs heat, does not count"],
  pl: ["Jak blisko startu kotła", "kocioł rusza", "Wezwanie kotła (wezwanie wtyczki, nie płomień)", "Potrzebuje ciepła i się liczy", "Potrzebuje ciepła, ale się nie liczy"],
};
/** The names of the two ways, over the gauge's bars and in the chart's legend. */
const BOTH = { en: ["By power", "By temperature"], pl: ["Według mocy", "Według temperatury"] };
export const TAB_EXPECTED = {
  tab_filled: {
    en: [...HEADINGS.en, ...CHART.en, ...BOTH.en, "stops by power", "Living room", "Bedroom", "Kitchen", "Heat needed", "starts at 150 W", "stops under 100 W", "90 W of 1000 W", "set to 21 °C", "0.06 °C missing", "alone from 0.1 °C", "too little"],
    pl: [...HEADINGS.pl, ...CHART.pl, ...BOTH.pl, "staje według mocy", "Living room", "Bedroom", "Kitchen", "Ciepło potrzebne", "rusza od 150 W", "staje poniżej 100 W", "90 W z 1000 W", "nastawa 21 °C", "brakuje 0,06 °C", "sama od 0,1 °C", "za mało"],
  },
  tab_fahrenheit: {
    en: [...HEADINGS.en, ...CHART.en, "Living room", "Bedroom", "1.8 °F missing", "0.11 °F missing", "starts at the mark", "enough"],
    pl: [...HEADINGS.pl, ...CHART.pl, "Living room", "Bedroom", "brakuje 1,8 °F", "brakuje 0,11 °F", "start od kreski", "dość"],
  },
  tab_empty: {
    en: [...HEADINGS.en, "The chart fills with time: nothing has been recorded yet.", "No heat needed", "No zone that can call needs heat", "nobody asks"],
    pl: [...HEADINGS.pl, "Wykres wypełni się z czasem: nic jeszcze nie zapisano.", "Ciepło niepotrzebne", "Żadna strefa, która może wołać, nie potrzebuje ciepła", "nikt nie prosi"],
  },
  tab_young: { en: [...HEADINGS.en, ...CHART.en, "No zone that can call needs heat", "off"], pl: [...HEADINGS.pl, ...CHART.pl, "Żadna strefa, która może wołać, nie potrzebuje ciepła", "wyłączona"] },
  tab_busy: {
    en: [...HEADINGS.en, ...CHART.en, ...BOTH.en, "Upstairs guest bedroom above the garage number 1"],
    pl: [...HEADINGS.pl, ...CHART.pl, ...BOTH.pl, "Upstairs guest bedroom above the garage number 1"],
  },
  tab_not_running: { en: ["The plugin is not running"], pl: ["Wtyczka nie działa"] },
};

/** What the page of a house with one way must not show, as patterns: nothing of the other way. */
export const TAB_ABSENT = {
  tab_fahrenheit: { en: ["By power", "\\d W\\b"], pl: ["Według mocy", "\\d W\\b"] },
};

/** What the chart names beside that once the whole day is on it: a record's gap, and a stretch it did not decide. */
export const TAB_DAY = {
  en: ["No data", "Versatile Thermostat or another plugin decided"],
  pl: ["Brak danych", "Decydował Versatile Thermostat lub inna wtyczka"],
};

/** What the chart's words say of a moment after the reader presses the left arrow on it once (a few minutes
 * before the end of the day, where the last point of the record still holds). */
export const TAB_READOUT = {
  tab_filled: { en: ["By power: 180 W of 150 W, stops under 100 W", "By temperature: too little", "Boiler call: the plugin calls the boiler"], pl: ["Według mocy: 180 W z 150 W, staje poniżej 100 W", "Według temperatury: za mało", "Wezwanie kotła: wtyczka wzywa kocioł"] },
  tab_fahrenheit: { en: ["too little", "Boiler call: the plugin calls the boiler"], pl: ["za mało", "Wezwanie kotła: wtyczka wzywa kocioł"] },
  tab_young: { en: ["By power: ", "By temperature: no zone counts", "Boiler call: the plugin"], pl: ["Według mocy: ", "Według temperatury: żadna strefa się nie liczy", "Wezwanie kotła: wtyczka"] },
  tab_busy: { en: ["Boiler call:"], pl: ["Wezwanie kotła:"] },
};

/** Whether each tab case has a chart on the page: `chart` (drawn), `empty` (the words that it fills with
 * time), or `none`. */
export const TAB_CHART = { tab_filled: "chart", tab_fahrenheit: "chart", tab_young: "chart", tab_empty: "empty", tab_busy: "chart", tab_not_running: "none" };
