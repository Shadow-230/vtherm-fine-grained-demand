// The plugin's three cards for a user's own dashboards (plan "cards"), in a browser: the built module
// (`vtherm-fine-grained-demand-cards.js`) loaded as Home Assistant's frontend loads it, on a bare page with a
// fake Home Assistant and no VTherm Dashboard (harness/cards.html, cards-host.js), each card given what a
// dashboard gives it: `setConfig(config)`, then `hass`.
//
// Each case (cards-cases.js: the plugin asks, nobody asks and one zone is off, 20 zones with long names, every
// zone off, the plugin not running) is shown with each card's default settings and with them changed (title for
// all, 24 hours for the chart, hide_off for the zones), in each look (browser.mjs `LOOKS`: 360 px Polish light,
// 1280 px English dark). Beside them: a theme with other values for the card's variables, a second zones card
// of the other settings, and the one view where every card is given a configuration it must refuse. In each:
//   - the card picker's entries (`window.customCards`): one for each card, once, with a name and a description;
//   - every command the page asked is answered; each card asks only what it draws (the plugin's command
//     for the boiler card and the zones card, the record for the chart card); a refusal only where the case is
//     the plugin that is not running; no error in the page or the console;
//   - the card is a box of the theme's variables: a background, a radius and a border or a shadow;
//   - the words the card must show, and those it must not, in the page's language;
//   - the chart opens at the hours the card says (6 where not given);
//   - the layout checks (checks.mjs): nothing wider than its box, no text cut, no raw key or placeholder;
//   - a picture into .tmp/pictures/.
//
// Home Assistant's own look is the owner's test session's.
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { LOOKS, fit, open, picture, report } from "./browser.mjs";
import { OWN_PREFIX, TEXT_INSET_PX, layoutProblems } from "./checks.mjs";
import { quiet } from "./dashboard.mjs";
import { EXPECTED } from "./harness/cases.js";
import {
  BROKEN,
  CARDS_MODULE,
  CARD_CASE_NAMES,
  CARD_KINDS,
  CARD_TAGS,
  CHANGED_TITLES,
  COMMAND,
  HISTORY_COMMAND,
  SETTINGS_NAMES,
} from "./harness/cards-cases.js";
import { PLUGIN, ROOT, pluginDeclaration } from "./server.mjs";

/** Where the page loads the module from: the plugin's served folder, as Python serves it. */
export function moduleUrl() {
  return `${pluginDeclaration().staticUrl}/${CARDS_MODULE}`;
}

/** Whether the cards can be run here, else why not: the built module and the plugin's declaration. */
export function cardsMissing() {
  if (!existsSync(join(PLUGIN, "frontend", CARDS_MODULE))) {
    return `the cards module is not built (${CARDS_MODULE}): build it (scripts/env.sh npm --prefix frontend run build)`;
  }
  try {
    pluginDeclaration();
  } catch (error) {
    return `the plugin's declaration is not there (${String(error.message).split("\n")[0]}): see custom_components/vtherm_fine_grained_demand/dashboard.py`;
  }
  return null;
}

// ------------------------------------------------------------------------------------------ the views

/** The looks of the extra views: the phone in Polish and the desktop in English. */
const [PHONE, DESKTOP] = LOOKS;

/** The views: each case with each settings in each look, then the theme, the twin and the refused ones. */
export function cardViews() {
  const views = CARD_CASE_NAMES.flatMap((caseName) =>
    SETTINGS_NAMES.flatMap((settings) =>
      LOOKS.map((look) => ({ caseName, settings, look, name: `cards-${caseName}-${settings}-${look.tag}` })),
    ),
  );
  views.push({ caseName: "asking", settings: "default", look: DESKTOP, theme: "odd", name: `cards-theme-odd-${DESKTOP.tag}` });
  for (const look of [PHONE, DESKTOP]) {
    views.push({ caseName: "zones_off", settings: "default", look, twin: true, name: `cards-twin-${look.tag}` });
  }
  for (const look of [PHONE, DESKTOP]) {
    views.push({ caseName: "asking", settings: BROKEN, look, name: `cards-refused-${look.tag}` });
  }
  return views;
}

/** The address of a view's page. */
export function cardsPath(view, url = moduleUrl()) {
  const { caseName, settings, look, theme, twin } = view;
  const query = [`case=${caseName}`, `settings=${settings}`, `lang=${look.lang}`, `module=${encodeURIComponent(url)}`];
  if (look.dark) query.push("dark=1");
  if (theme) query.push(`theme=${theme}`);
  if (twin) query.push("twin=1");
  return `/e2e/cards.html?${query.join("&")}`;
}

// ------------------------------------------------------------------------------------------ the words

const catalogs = {};
/** A text of the plugin's own catalogs (frontend/translations), `dashboard.` left out of `path`. */
export function say(lang, path) {
  catalogs[lang] ??= JSON.parse(readFileSync(join(ROOT, `frontend/translations/${lang}.json`), "utf8")).dashboard;
  let node = catalogs[lang];
  for (const part of path.split(".")) {
    node = node?.[part];
  }
  if (typeof node !== "string") throw new Error(`No text at dashboard.${path} in ${lang}`);
  return node;
}

/** The word on a button of the chart's choice of hours. */
export function hoursWord(lang, hours) {
  return say(lang, "chart.duration.hours").replace("{h}", String(hours));
}

/** What the chart says of a record, whatever it holds. */
const CHART_WORDS = {
  en: ["Votes and the boiler's start limit", "Boiler call (the plugin's call, not the flame)"],
  pl: ["Głosy i próg startu kotła", "Wezwanie kotła (wezwanie wtyczki, nie płomień)"],
};

/** The head of the house, in each case where the plugin answers. */
const HEAD = {
  asking: EXPECTED.asking.house,
  zones_off: { en: ["No heat needed"], pl: ["Ciepło niepotrzebne"] },
  many: EXPECTED.many.house,
  all_off: { en: ["No heat needed", "All zones are off"], pl: ["Ciepło niepotrzebne", "Wszystkie strefy są wyłączone"] },
};

/** The zones each case names, and those the zones card hides where `hide_off` is on. */
const ZONES = {
  asking: { names: ["Living room", "Bedroom", "Hallway", "Kitchen", "Study"], off: [] },
  zones_off: { names: ["Living room", "Bedroom", "Pantry", "Cellar", "Guest room"], off: ["Cellar"] },
  many: { names: ["Upstairs guest bedroom above the garage number 1"], off: [] },
  all_off: { names: ["Living room", "Bedroom", "Pantry"], off: ["Living room", "Bedroom", "Pantry"] },
};

/**
 * What a card must show and must not, for a case, its settings and a language: `shown` (each a text, or a list
 * of texts of which one must be there) and `hidden`. `settings`: `default`, `changed` or a text that is neither
 * (the other settings of a twin, given by the caller).
 */
export function expectations(caseName, kind, settings, lang) {
  const shown = [];
  const hidden = [];
  const own = say(lang, `cards.${kind}.title`);
  if (settings === "changed") {
    shown.push(CHANGED_TITLES[kind]);
    hidden.push(own);
  } else {
    shown.push(own);
  }
  if (caseName === "not_running") {
    shown.push(kind === "chart" ? [say(lang, "not_running"), say(lang, "chart.no_record")] : say(lang, "not_running"));
    return { shown, hidden: [...hidden, ...(kind === "chart" ? [] : ["Heat needed", "Ciepło potrzebne"])] };
  }
  if (kind === "boiler") shown.push(...HEAD[caseName][lang]);
  if (kind === "chart") {
    shown.push(...CHART_WORDS[lang], hoursWord(lang, 1), hoursWord(lang, 6), hoursWord(lang, 24));
  }
  if (kind === "zones") {
    const { names, off } = ZONES[caseName];
    const hideOff = settings === "changed";
    for (const name of names) (hideOff && off.includes(name) ? hidden : shown).push(name);
    if (hideOff && names.every((name) => off.includes(name))) shown.push(say(lang, "cards.zones.none_on"));
  }
  return { shown, hidden };
}

/** The problems with a card's words: what is not shown that must be, what is shown that must not. */
export function wordProblems(text, expected) {
  const problems = [];
  for (const words of expected.shown) {
    const options = [words].flat();
    if (!options.some((one) => text.includes(one))) problems.push(`${options.map((one) => `"${one}"`).join(" or ")} is not shown`);
  }
  for (const words of expected.hidden) if (text.includes(words)) problems.push(`"${words}" is shown, and must not be`);
  return problems;
}

// ------------------------------------------------------------------------------------------ in the page

/**
 * What the page holds that is not a card's words (handed to the browser whole; `options`: `{ tags, commands,
 * counts, refused, refusedConfigs }`): the picker's entries, the commands and what each card asked, that nothing
 * of the dashboard is there, and which cards `setConfig` refused. Returns the problems found, each a sentence.
 */
function pageProblems(options) {
  const problems = [];
  const harness = window.harness;
  if (harness === undefined) return ["the page has no harness: the module did not load"];
  // The card picker's entries.
  const list = window.customCards;
  if (!Array.isArray(list)) problems.push("window.customCards is not a list");
  for (const [kind, tag] of Object.entries(options.tags)) {
    const found = Array.isArray(list) ? list.filter((entry) => entry?.type === tag) : [];
    if (found.length !== 1) {
      problems.push(`${found.length} picker entries for ${tag}, one expected`);
      continue;
    }
    const [entry] = found;
    if (entry.preview !== true) problems.push(`the picker's entry for ${kind} has no preview`);
    for (const field of ["name", "description"]) {
      if (typeof entry[field] !== "string" || entry[field].trim() === "") problems.push(`the picker's ${field} for ${kind} is not a text`);
      else if (/^dashboard\.|\{\w+\}|undefined/.test(entry[field])) problems.push(`the picker's ${field} for ${kind} is raw: ${entry[field]}`);
    }
  }
  // What was refused and what was asked.
  const unknown = [...new Set(harness.unknown)];
  if (unknown.length) problems.push(`commands the harness does not answer: ${unknown.join(", ")}`);
  if (options.refusedConfigs) {
    if (harness.configErrors.length !== options.refusedConfigs) {
      problems.push(`${harness.configErrors.length} configurations refused, ${options.refusedConfigs} expected: ${harness.configErrors.join(" | ")}`);
    }
    for (const said of harness.configErrors) {
      if (said.replace(/^\w+:\s*/, "").trim() === "") problems.push(`a refusal without a sentence: ${said}`);
      if (/dashboard\.cards\.|undefined|\[object/.test(said)) problems.push(`a refusal that is raw: ${said}`);
    }
  } else if (harness.configErrors.length) {
    problems.push(`configurations refused: ${harness.configErrors.join(" | ")}`);
  }
  const count = (command) => harness.asked.filter((one) => one === command).length;
  if (count(options.commands.dashboard) !== options.counts.dashboard) {
    problems.push(`the plugin's command was asked ${count(options.commands.dashboard)} times, ${options.counts.dashboard} expected (each card asks only what it draws)`);
  }
  if (count(options.commands.history) !== options.counts.history) {
    problems.push(`the record was asked ${count(options.commands.history)} times, ${options.counts.history} expected (each card asks only what it draws)`);
  }
  if (harness.asked.length !== count(options.commands.dashboard) + count(options.commands.history)) {
    problems.push("a command beside the plugin's two was asked");
  }
  if (options.refused) {
    if (!harness.refused.includes("not_running")) problems.push("the plugin is not running, yet no command was refused as that");
  } else if (harness.refused.length) {
    problems.push(`commands the plugin refused: ${[...new Set(harness.refused)].join(", ")}`);
  }
  // Nothing of the VTherm Dashboard is here, and the module did not bring any.
  if (globalThis.VThermUiPluginRegistry !== undefined) problems.push("the page holds the dashboard's registry: the module registered with it");
  if (document.querySelector("vtherm-contribution")) problems.push("a dashboard contribution is on the page");
  // The cards that are there: each defined, and the number the case shows.
  const found = {};
  for (const [kind, tag] of Object.entries(options.tags)) {
    if (customElements.get(tag) === undefined) problems.push(`${tag} is not defined`);
    found[kind] = document.querySelectorAll(tag).length;
  }
  for (const [kind, expected] of Object.entries(options.shown)) {
    if (found[kind] !== expected) problems.push(`${found[kind]} ${kind} card(s) on the page, ${expected} expected`);
  }
  return problems;
}

/** The text a card shows, shadow trees below it included, for each card of a tag in the page, in order. */
function cardTexts(tag) {
  const textOf = (root) => {
    let found = (root.textContent ?? "").replace(/\s+/g, " ");
    for (const el of root.querySelectorAll("*")) if (el.shadowRoot) found += ` | ${textOf(el.shadowRoot)}`;
    return found.replace(/\s+/g, " ").trim();
  };
  return [...document.querySelectorAll(tag)].map((card) => (card.shadowRoot ? textOf(card.shadowRoot) : ""));
}

/** The words of the buttons that are pressed in the chart of each chart card, in order. */
function pressedHours(tag) {
  return [...document.querySelectorAll(tag)].map((card) => {
    const chart = card.shadowRoot?.querySelector("vtherm-fine-grained-demand-chart");
    return [...(chart?.shadowRoot?.querySelectorAll(".ranges button[aria-pressed=true]") ?? [])].map((one) => (one.textContent ?? "").trim());
  });
}

/**
 * How each card of a tag looks (handed to the browser whole): the box with a background — the card itself or the
 * first thing inside it that has one — and its radius, border and shadow, as computed.
 */
function lookOf(tag) {
  const clear = (colour) => colour === "transparent" || /rgba\(.*,\s*0\)$/.test(colour);
  return [...document.querySelectorAll(tag)].map((card) => {
    const candidates = [card, ...[...(card.shadowRoot?.children ?? [])].filter((el) => !["style", "script", "link"].includes(el.localName))];
    const box = candidates.find((el) => !clear(getComputedStyle(el).backgroundColor));
    if (box === undefined) return null;
    const style = getComputedStyle(box);
    return {
      background: style.backgroundColor,
      radius: style.borderTopLeftRadius,
      border: style.borderTopWidth,
      borderStyle: style.borderTopStyle,
      shadow: style.boxShadow,
    };
  });
}

/** The problems with a card's look in the default theme and, where `theme` says so, in the odd one. */
export function lookProblems(looks, kind, theme) {
  const problems = [];
  for (const look of looks) {
    if (look === null) {
      problems.push(`the ${kind} card has no box with a background: it does not take the theme's card background`);
      continue;
    }
    if (theme === "odd") {
      if (look.background !== "rgb(10, 20, 30)") problems.push(`the ${kind} card's background is ${look.background}, the theme's is rgb(10, 20, 30)`);
      if (look.radius !== "3px") problems.push(`the ${kind} card's radius is ${look.radius}, the theme's is 3px`);
      if (look.border !== "4px") problems.push(`the ${kind} card's border is ${look.border}, the theme's is 4px`);
      if (!look.shadow.includes("rgb(1, 2, 3)")) problems.push(`the ${kind} card's shadow is "${look.shadow}", the theme's has rgb(1, 2, 3)`);
      continue;
    }
    if (!(parseFloat(look.radius) > 0)) problems.push(`the ${kind} card has no rounded corners (${look.radius})`);
    const bordered = parseFloat(look.border) > 0 && look.borderStyle !== "none";
    if (!bordered && look.shadow === "none") problems.push(`the ${kind} card has neither a border nor a shadow`);
  }
  return problems;
}

// ------------------------------------------------------------------------------------------ the suite

/** Runs the suite; resolves to the number of views with problems. */
export async function runCards(browser, origin) {
  const url = moduleUrl();
  let failed = 0;
  for (const view of cardViews()) {
    const { caseName, settings, look, theme, twin, name } = view;
    const { width, lang, dark } = look;
    const refusedView = settings === BROKEN;
    const { page, errors } = await open(browser, width);
    const problems = [];
    let shot = null;
    try {
      await page.goto(`${origin}${cardsPath(view, url)}`);
      if (refusedView) {
        await page.waitForFunction(() => window.harness?.ready === true, null, { timeout: 15000 });
        await page.waitForTimeout(500);
      } else {
        await quiet(page, Object.values(CARD_TAGS));
      }
      await fit(page, width);
      const shown = refusedView ? { boiler: 0, chart: 0, zones: 0 } : { boiler: 1, chart: 1, zones: twin ? 2 : 1 };
      problems.push(
        ...(await page.evaluate(pageProblems, {
          tags: CARD_TAGS,
          commands: { dashboard: COMMAND, history: HISTORY_COMMAND },
          counts: refusedView ? { dashboard: 0, history: 0 } : { dashboard: shown.zones + 1, history: 1 },
          refused: caseName === "not_running",
          refusedConfigs: refusedView ? 3 : 0,
          shown,
        })),
      );
      if (!refusedView) {
        for (const kind of CARD_KINDS) {
          const tag = CARD_TAGS[kind];
          const texts = await page.evaluate(cardTexts, tag);
          // A twin zones card is the second, with the other settings.
          const wanted = texts.map((_, at) => expectations(caseName, kind, at === 1 ? "changed" : settings, lang));
          texts.forEach((text, at) => problems.push(...wordProblems(text, wanted[at]).map((one) => `${kind}${twin ? ` #${at + 1}` : ""}: ${one}`)));
          problems.push(...lookProblems(await page.evaluate(lookOf, tag), kind, theme));
          problems.push(...(await page.evaluate(layoutProblems, { prefix: tag, inset: TEXT_INSET_PX, expect: null })));
        }
        // The chart opens at the hours the card says: 6 where it says nothing.
        if (caseName !== "not_running") {
          const [pressed] = await page.evaluate(pressedHours, CARD_TAGS.chart);
          const hours = settings === "changed" ? 24 : 6;
          if (pressed?.length !== 1 || pressed[0] !== hoursWord(lang, hours)) {
            problems.push(`the chart should open at ${hours} hours; the pressed button is ${JSON.stringify(pressed)}`);
          }
        }
      } else {
        // Refused: no card of ours is drawn, nothing is asked, and the page is still a page.
        const left = await page.evaluate((prefix) => [...document.querySelectorAll("*")].filter((el) => el.localName.startsWith(prefix)).length, OWN_PREFIX);
        if (left !== 0) problems.push(`${left} element(s) of the plugin are on the page, though every configuration was refused`);
      }
      shot = await picture(page, name);
      problems.push(...errors);
    } catch (error) {
      problems.push(`the view could not be run: ${String(error?.message ?? error).split("\n")[0]}`);
    } finally {
      await page.close();
    }
    report(name, problems, shot);
    if (problems.length) failed += 1;
  }
  return failed;
}
