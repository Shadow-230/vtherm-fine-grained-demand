// A bare page with a fake Home Assistant for the plugin's cards, for the browser tests only (plan "cards"): no
// VTherm Dashboard, no Home Assistant frontend; only what a dashboard hands a custom card. It loads the
// built cards module as the frontend does (a module address), then does what a dashboard does with each
// card it shows: creates the element, calls `setConfig(config)`, gives it `hass`, puts it on the page.
//
// What the tests read from `window.harness`: the commands asked (`asked`), those nobody answers (`unknown`),
// those the plugin's command refused (`refused`), what `setConfig` threw (`configErrors`), how many answers
// are still awaited (`pending`). Generic sample values only.
import { CARD_CASES, CARD_KINDS, CARD_TAGS, COMMAND, HISTORY_COMMAND, configOf, generatedAnswer, recordOf } from "./cards-cases.js";

function refuse(code, message) {
  return Promise.reject({ code, message });
}

/** The fake Home Assistant: the language and the unit of the profile, a connection that answers the two
 * commands as the case says. It holds nothing of Versatile Thermostat: the cards know nothing of it. */
function fakeHass({ lang, dark, caseName, harness }) {
  const found = CARD_CASES[caseName];
  if (found === undefined) throw new Error(`No such case: ${caseName}`);
  const plugin = async () => {
    if (found.error) return refuse(found.error.code, found.error.message);
    if (found.generate) return generatedAnswer(found.generate);
    const response = await fetch(`/e2e/fixtures/${found.fixture}.json`);
    if (!response.ok) {
      harness.unknown.push(`${COMMAND} (no shared answer ${found.fixture}.json)`);
      return refuse("unknown_command", `No shared answer: ${found.fixture}`);
    }
    return response.json();
  };
  const answer = async (message) => {
    const type = String(message.type);
    harness.asked.push(type);
    if (type === COMMAND) {
      try {
        return await plugin();
      } catch (error) {
        harness.refused.push(String(error?.code ?? error));
        throw error;
      }
    }
    if (type === HISTORY_COMMAND) {
      const record = recordOf(caseName, Math.floor(Date.now() / 1000));
      if (record.error) {
        harness.refused.push(String(record.error.code));
        return refuse(record.error.code, record.error.message);
      }
      return record;
    }
    harness.unknown.push(type);
    return refuse("unknown_command", `Unknown command: ${type}`);
  };
  return {
    states: {},
    entities: {},
    devices: {},
    areas: {},
    language: lang,
    locale: { language: lang, number_format: "language", time_format: "language", first_weekday: "language" },
    selectedLanguage: lang,
    themes: { darkMode: dark },
    config: { state: "RUNNING", version: "2026.11.3", unit_system: { temperature: "°C" }, components: ["frontend"] },
    user: { id: "harness", name: "Harness", is_admin: true, is_owner: true },
    connection: { addEventListener() {}, removeEventListener() {} },
    callWS: async (message) => {
      harness.pending += 1;
      try {
        return await answer(message);
      } finally {
        harness.pending -= 1;
      }
    },
    callService: async () => undefined,
  };
}

/** One card, as a dashboard shows it: created, configured, given its state, put on the page. A refused
 * configuration is kept for the tests and the card is left out, as the dashboard shows its error card. */
function showCard(grid, kind, config, hass, harness) {
  const element = document.createElement(CARD_TAGS[kind]);
  try {
    element.setConfig(config);
  } catch (error) {
    harness.configErrors.push(`${kind}: ${error?.message ?? error}`);
    return null;
  }
  element.hass = hass;
  grid.append(element);
  return element;
}

/** Mounts the page: the module is loaded, then each of the three cards (and, with `twin`, a second zones card
 * of the other settings) is shown. */
export async function mount({ lang, dark, caseName, settings, moduleUrl, twin }) {
  const harness = (window.harness = { unknown: [], asked: [], refused: [], configErrors: [], pending: 0, cards: {} });
  const hass = fakeHass({ lang, dark, caseName, harness });
  await import(/* @vite-ignore */ moduleUrl);
  const grid = document.getElementById("grid");
  for (const kind of CARD_KINDS) harness.cards[kind] = showCard(grid, kind, configOf(kind, settings), hass, harness) !== null;
  if (twin) {
    const other = settings === "default" ? "changed" : "default";
    harness.cards.twin = showCard(grid, "zones", configOf("zones", other), hass, harness) !== null;
  }
  // `window.harness.ready` is for the tests to wait on: the module is loaded and the cards are on the page.
  harness.ready = true;
}
