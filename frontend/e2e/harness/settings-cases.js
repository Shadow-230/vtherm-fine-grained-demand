// What the plugin's two settings commands answer in the browser tests of the tab's page "Settings" (plan J
// §D.5, §D.6, J.2 "J3"; the commands themselves are `settings_api.py`'s). Pure data and functions, no
// page: the harness (in the browser) and the tests (in Node) both read it. Generic sample values only:
// the settings here are made up for the page, which is generic and knows none of the plugin's own.
//
// The harness hands each message of the two commands to `settingsCommand` with the `state` of the page
// load (`newSettingsState`), and keeps the whole message (see `settings.mjs`, "What the harness must do").

export const SETTINGS_COMMAND = "vtherm_fine_grained_demand/settings";
export const SETTINGS_SAVE_COMMAND = "vtherm_fine_grained_demand/settings/save";

/** The cases the browser runs (`?settings=<name>` of the harness page). */
export const SETTINGS_CASE_NAMES = ["plain", "unauthorized", "not_running", "changed"];

/** The sample's texts, as the server would send them in each language (the names are not the plugin's). */
const TEXTS = {
  en: {
    general: "General",
    level: "Level",
    levelHelp: "How many settings to show.",
    simple: "Simple",
    advanced: "Advanced",
    restore: "Restore the advanced settings to their defaults",
    restoreHelp: "Ticked and saved, it sets them all back.",
    when: "Sample page",
    whenHelp: "About this sample page, with a **bold** word.",
    section: "Sample section",
    sectionHelp: "A section's text, long enough to wrap on a narrow screen: it says what the next two settings do together.",
    alpha: "A difference to start from",
    alphaHelp: "For example 0.3. The page does not know what it is for.",
    beta: "How long to wait",
    betaHelp: "Whole minutes.",
    gamma: "A limit that may be left empty",
    gammaHelp: "Empty means: no limit.",
    extra: "Sample advanced page",
    flag: "A switch that is on or off",
    zones: "Sample choices",
    zonesHelp: "Those ticked count; the others do not.",
    zoneA: "First sample zone",
    zoneB: "Second sample zone",
    tooHigh: "“{field}” must be at most 1 {unit}.",
  },
  pl: {
    general: "Ogólne",
    level: "Poziom",
    levelHelp: "Ile ustawień pokazać.",
    simple: "Prosty",
    advanced: "Zaawansowany",
    restore: "Przywróć ustawienia zaawansowane do domyślnych",
    restoreHelp: "Zaznaczone i zapisane, cofa je wszystkie.",
    when: "Strona przykładowa",
    whenHelp: "O tej stronie przykładowej, z **pogrubionym** słowem.",
    section: "Sekcja przykładowa",
    sectionHelp: "Tekst sekcji, na tyle długi, by zawinąć się na wąskim ekranie: mówi, co dwa następne ustawienia robią razem.",
    alpha: "Różnica, od której zaczyna",
    alphaHelp: "Na przykład 0,3. Strona nie wie, do czego służy.",
    beta: "Jak długo czekać",
    betaHelp: "Pełne minuty.",
    gamma: "Granica, którą można zostawić pustą",
    gammaHelp: "Puste oznacza: bez granicy.",
    extra: "Zaawansowana strona przykładowa",
    flag: "Przełącznik włączony lub wyłączony",
    zones: "Przykładowe wybory",
    zonesHelp: "Zaznaczone się liczą; pozostałe nie.",
    zoneA: "Pierwsza strefa przykładowa",
    zoneB: "Druga strefa przykładowa",
    tooHigh: "„{field}” może wynosić najwyżej 1 {unit}.",
  },
};

const field = (key, name, description, selector, value, optional = false) => ({ key, name, description, value, selector, optional });
const numberBox = (unit) => ({ number: { mode: "box", unit_of_measurement: unit } });

/**
 * The answer of the reading command at `level`, in `language`; `state` holds what is stored
 * (`revision`, `storedLevel`, `alpha`, `beta`, `unit`).
 */
export function settingsView(state, level, language) {
  const t = TEXTS[language] ?? TEXTS.en;
  const pages = [
    {
      id: "sample_general",
      title: t.general,
      description: "",
      sections: [
        {
          id: null,
          name: "",
          description: "",
          fields: [
            field("level", t.level, t.levelHelp, { select: { options: [{ value: "simple", label: t.simple }, { value: "advanced", label: t.advanced }], mode: "list" } }, state.storedLevel),
            field("restore_defaults", t.restore, t.restoreHelp, { boolean: {} }, false),
          ],
        },
      ],
    },
    {
      id: "sample_when",
      title: t.when,
      description: t.whenHelp,
      sections: [
        {
          id: "sample_section",
          name: t.section,
          description: t.sectionHelp,
          fields: [
            field("alpha", t.alpha, t.alphaHelp, numberBox(state.unit), state.alpha),
            field("beta", t.beta, t.betaHelp, numberBox("min"), state.beta),
            field("gamma", t.gamma, t.gammaHelp, numberBox("W"), null, true),
          ],
        },
      ],
    },
  ];
  if (level === "advanced") {
    pages.push({
      id: "sample_extra",
      title: t.extra,
      description: "",
      sections: [
        {
          id: null,
          name: "",
          description: "",
          fields: [
            field("flag", t.flag, "", { boolean: {} }, true),
            field("zones", t.zones, t.zonesHelp, { select: { options: [{ value: "zone_a", label: t.zoneA }, { value: "zone_b", label: t.zoneB }], multiple: true, mode: "list" } }, ["zone_a"], true),
          ],
        },
      ],
    });
  }
  return { revision: state.revision, level, stored_level: state.storedLevel, unit: state.unit, pages };
}

/** The state of one page load: what the sample plugin holds. */
export function newSettingsState() {
  return { revision: "rev-1", storedLevel: "simple", alpha: 0.3, beta: 5, unit: "°C" };
}

/** A refusal as Home Assistant sends it: the promise's rejection carries the code. */
const refuse = (code, message) => Promise.reject({ code, message });

/**
 * One message of the two commands, answered as the case says. `case` is one of `SETTINGS_CASE_NAMES`;
 * `state` is changed by a save that is kept. A save is checked as the server checks: the revision, the
 * level, the page, the kind of each value, a range (alpha at most 1).
 */
export function settingsCommand(message, state, caseName, language) {
  if (caseName === "unauthorized") return refuse("unauthorized", "Unauthorized");
  if (caseName === "not_running") return refuse("not_running", "The plugin is not running");
  const t = TEXTS[language] ?? TEXTS.en;
  if (message.type === SETTINGS_COMMAND) {
    const level = message.level === "advanced" || message.level === "simple" ? message.level : state.storedLevel;
    return Promise.resolve(settingsView(state, level, language));
  }
  if (message.type !== SETTINGS_SAVE_COMMAND) return refuse("unknown_command", `Unknown command: ${message.type}`);
  if (caseName === "changed" || message.revision !== state.revision) return refuse("changed", "The settings changed meanwhile");
  const offered = settingsView(state, message.level, language).pages.map((page) => page.id);
  if (!offered.includes(message.page)) return refuse("bad_page", "This page is not offered");
  const values = message.values ?? {};
  const errors = {};
  if (message.page === "sample_when") {
    for (const key of Object.keys(values)) if (!["alpha", "beta", "gamma"].includes(key)) errors[key] = `Not on this page: ${key}`;
    if (typeof values.alpha !== "number" || !Number.isFinite(values.alpha)) errors.alpha = "Not a number";
    else if (values.alpha > 1) errors.alpha = t.tooHigh.replace("{field}", t.alpha).replace("{unit}", state.unit);
    if (typeof values.beta !== "number" || !Number.isFinite(values.beta)) errors.beta = "Not a number";
  }
  if (Object.keys(errors).length > 0) return Promise.resolve({ saved: false, errors });
  if (message.page === "sample_when") {
    state.alpha = values.alpha;
    state.beta = values.beta;
  }
  if (message.page === "sample_general") state.storedLevel = message.level;
  state.revision = `rev-${Number(state.revision.slice(4)) + 1}`;
  return Promise.resolve({ saved: true, view: settingsView(state, state.storedLevel, language) });
}
