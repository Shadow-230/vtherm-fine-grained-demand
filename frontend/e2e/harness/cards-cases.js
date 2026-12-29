// What the plugin answers in each case the browser runs for the cards (plan "cards"), and the settings each card
// is given. Pure data and functions, no page: the harness (in the browser, cards-host.js) and the tests (in
// Node) both read it. Generic sample values only. The answers are those of the dashboard's suite (cases.js):
// the shared answers of the plugin's command (`frontend/tests/fixtures/`), the generated ones, and the record of the last 24 hours built for the moment the page asks.
import { HISTORY_COMMAND, generatedAnswer as dashboardAnswer, historyAnswer, manyAnswer } from "./cases.js";

export { HISTORY_COMMAND };

/** The widgets' command (src/poll.ts `COMMAND`), which the boiler card and the zones card ask. */
export const COMMAND = "vtherm_zone_boiler_demand/dashboard";

/** The three cards' tags (src/cards.ts) and the file that defines them. */
export const CARD_TAGS = {
  boiler: "vtherm-zone-boiler-demand-boiler-card",
  chart: "vtherm-zone-boiler-demand-chart-card",
  zones: "vtherm-zone-boiler-demand-zones-card",
};
export const CARD_KINDS = Object.keys(CARD_TAGS);
export const CARDS_MODULE = "vtherm-zone-boiler-demand-cards.js";

/** The zones of the records, as the shared answers name them. */
const ZONES_OF_ANSWER = [
  { id: "entry-living", title: "Living room" },
  { id: "entry-bedroom", title: "Bedroom" },
  { id: "entry-hallway", title: "Hallway" },
];
const ZONES_OF_IDLE = [
  { id: "entry-living", title: "Living room" },
  { id: "entry-bedroom", title: "Bedroom" },
  { id: "entry-pantry", title: "Pantry" },
];

/** A house in which nobody asks, with one zone switched off and one with its window open. */
function zonesOffAnswer() {
  const zone = (id, title, extra) => ({
    id, title, state: "none", role: "warm", way: "temperature", blocked: null, problem: null, may_call: true,
    member: null, holds: false, demand: 0, shortfall: 0, points: 0, power_w: 1000, own_limit: 0.1, to_end: null,
    temperature: 21, setpoint: 21, ...extra,
  });
  return {
    ...dashboardAnswer("all_off"),
    zones: [
      zone("entry-bedroom", "Bedroom", {}),
      zone("entry-living", "Living room", {}),
      zone("entry-pantry", "Pantry", {}),
      zone("entry-cellar", "Cellar", { state: "skipped", role: "quiet", blocked: "zone_off", shortfall: null }),
      zone("entry-guest", "Guest room", { state: "skipped", role: "quiet", blocked: "window_open", shortfall: null }),
    ],
  };
}

/** The cases. `fixture`: the name of a shared answer; `generate`: `many` (20 zones with long names) or
 * `all_off` or `zones_off`; `error`: the command is refused; `history`: `filled`, `young`, `busy` or `{ error }`. */
export const CARD_CASES = {
  // The plugin asks for heat; a day with something in it.
  asking: { fixture: "heat-together", history: "filled", zones: ZONES_OF_ANSWER },
  // Nobody asks; one zone is off, one has its window open; a young record. The cards' settings show here.
  zones_off: { generate: "zones_off", history: "young", zones: ZONES_OF_IDLE },
  // 20 zones with long names and 1500 points: the layout under load.
  many: { generate: "many", history: "busy", zones: "many" },
  // Every zone off: the list the zones card hides is all of it.
  all_off: { generate: "all_off", history: "young", zones: ZONES_OF_IDLE },
  // The plugin is not running: both commands refused.
  not_running: {
    error: { code: "not_running", message: "The plugin is not running" },
    history: { error: { code: "not_running", message: "The plugin is not running" } },
    zones: ZONES_OF_ANSWER,
  },
};
export const CARD_CASE_NAMES = Object.keys(CARD_CASES);

/** The settings a view gives the cards: none beyond the type (the defaults), or each card's changed. */
export const SETTINGS_NAMES = ["default", "changed"];
/** The one view where every card is given a configuration it must refuse (`?settings=broken`). */
export const BROKEN = "broken";

/** The titles a changed card carries: the user's own words. */
export const CHANGED_TITLES = {
  boiler: "Downstairs heating",
  chart: "The boiler, the whole day",
  zones: "Rooms that are on",
};

/** The configuration of a card in a view, as Home Assistant hands it to `setConfig`. */
export function configOf(kind, settings) {
  const base = { type: `custom:${CARD_TAGS[kind]}` };
  if (settings === "default") return base;
  // Settings of the wrong type or value, as a hand-written configuration may hold them: each card refuses its own.
  if (settings === "broken") {
    if (kind === "boiler") return { ...base, title: 5 };
    if (kind === "chart") return { ...base, hours: 7 };
    return { ...base, hide_off: "yes" };
  }
  if (kind === "boiler") return { ...base, title: CHANGED_TITLES.boiler };
  if (kind === "chart") return { ...base, title: CHANGED_TITLES.chart, hours: 24 };
  return { ...base, title: CHANGED_TITLES.zones, hide_off: true };
}

/** The zones of a case's record. */
export function recordZones(caseName) {
  const found = CARD_CASES[caseName];
  if (found.zones === "many") return manyAnswer().zones.map((zone) => ({ id: zone.id, title: zone.title }));
  return found.zones;
}

/** The record of a case at `now` (UTC seconds): the answer, or the refusal as `{ error }`. */
export function recordOf(caseName, now) {
  const found = CARD_CASES[caseName];
  if (found.history?.error) return { error: found.history.error };
  return historyAnswer(found.history, now, recordZones(caseName));
}

/** The generated answers of the cases that have one. */
export function generatedAnswer(name) {
  return name === "zones_off" ? zonesOffAnswer() : dashboardAnswer(name);
}
