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

/** The cases. `thermostat` is the thermostat whose page the tests open. */
export const CASES = {
  // The plugin asks for heat: the sample of the plan (three zones count, one is closed, one cannot be read).
  asking: { fixture: "heat-requests", boiler: ON, thermostat: "entry-living" },
  // No answer now: Versatile Thermostat cannot be read, its thresholds decide.
  no_answer: { fixture: "defer-not-readable", boiler: OFF, thermostat: "entry-living" },
  // A thermostat Versatile Thermostat's central boiler does not count, beside a house that asks.
  not_counted: { fixture: "heat-requests", boiler: ON, thermostat: "entry-garage" },
  // 20 zones with long names.
  many: { generate: "many", boiler: ON, thermostat: "entry-living" },
  // Zones held back by their switch ask, and nothing else does: the boiler is not called, they are named.
  held_back: { fixture: "idle-only-joining", boiler: OFF, thermostat: "entry-study" },
  // The plugin hands the decision over (no answer now) while a zone asks in full and control is active: the house
  // and the thermostat's tile both say that Versatile Thermostat decides (plan H §15.8 item 1).
  deferred: { fixture: "defer-active-full-zone", boiler: OFF, thermostat: "entry-living" },
  // The plugin is not running: Versatile Thermostat's thresholds are named.
  not_running: { error: { code: "not_running", message: "The plugin is not running" }, boiler: OFF, thermostat: "entry-living" },
};

export const CASE_NAMES = Object.keys(CASES);

/** The words each case must show in each language (a few, not the whole screen). */
export const EXPECTED = {
  asking: { house: { en: ["Heat needed", "Zones that count: 3 of 5", "Cannot be read: Study"], pl: ["Ciepło potrzebne", "Strefy, które się liczą: 3 z 5", "Nie da się odczytać: Study"] }, zone: { en: ["Yes, it asks for heat"], pl: ["Tak, prosi o ciepło"] } },
  no_answer: { house: { en: ["No answer now", "Versatile Thermostat's own thresholds decide now", "Heating now: Living room"], pl: ["Teraz brak odpowiedzi", "Teraz decydują progi Versatile Thermostat", "Teraz grzeją: Living room"] }, zone: { en: ["Not known now"], pl: ["Teraz nie wiadomo"] } },
  not_counted: { house: { en: ["Heat needed"], pl: ["Ciepło potrzebne"] }, zone: { en: ["does not count this thermostat"], pl: ["nie liczy tego termostatu"] } },
  many: { house: { en: ["Heat needed", "Zones that count: 12 of 20"], pl: ["Ciepło potrzebne", "Strefy, które się liczą: 12 z 20"] }, zone: { en: ["Yes, it asks for heat"], pl: ["Tak, prosi o ciepło"] } },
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
