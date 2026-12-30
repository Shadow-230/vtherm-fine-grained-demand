// @vitest-environment happy-dom
// The three cards for a user's own dashboard (plan "cards", written from its contract, not from the code):
// `vtherm-zone-boiler-demand-boiler-card`, `-chart-card` and `-zones-card`, mounted the way Home Assistant
// mounts a custom card: the element is created, `setConfig(config)` is called, `hass` is assigned at each
// change, the element is connected. What is read here: the settings each card takes and refuses (the visual
// editor's select gives a text, so `hours` is 1, 6, 24 and "1", "6", "24", and nothing else), the editor's
// form, the entries of the card picker (`window.customCards`), what each card asks and draws in each state,
// both languages, a zone's name as text only, two cards of a kind, a removed card, a module imported twice.
// The file after it (`cards-page.test.ts`) holds what needs a page the module has not met yet.
import type { Hass } from "@vtherm/dashboard-sdk";
import { createFakeHass, type FakeHass } from "@vtherm/dashboard-sdk/testing";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { CHART_TAG, HistoryChart } from "../src/chart";
import { translations } from "../src/texts";
import enTexts from "../translations/en.json";
import plTexts from "../translations/pl.json";
import { answerOf, zoneOf, type Answer, type SampleName } from "./samples";
import { filledRecord, recordOf } from "./history-support";

const BOILER = "vtherm-zone-boiler-demand-boiler-card";
const CHART = "vtherm-zone-boiler-demand-chart-card";
const ZONES = "vtherm-zone-boiler-demand-zones-card";
const COMMAND = "vtherm_zone_boiler_demand/dashboard";
const HISTORY = "vtherm_zone_boiler_demand/history";

/** Each card, and the one command it draws from. */
const CARDS = [
  { tag: BOILER, key: "boiler", asks: COMMAND },
  { tag: CHART, key: "chart", asks: HISTORY },
  { tag: ZONES, key: "zones", asks: COMMAND },
] as const;

type Language = "en" | "pl";
const LANGUAGES: readonly Language[] = ["en", "pl"];

// ------------------------------------------------------------------------------------------ the texts

interface Tree {
  [key: string]: string | Tree;
}

/** A text of the catalogs, as the files hold it (`dashboard.` is left out of `path`). */
function say(language: Language, path: string): string {
  let node: string | Tree = ((language === "pl" ? plTexts : enTexts) as unknown as { dashboard: Tree }).dashboard;
  for (const part of path.split(".")) {
    if (typeof node === "string") throw new Error(`No text at dashboard.${path}`);
    const next: string | Tree | undefined = node[part];
    if (next === undefined) throw new Error(`No text at dashboard.${path}`);
    node = next;
  }
  if (typeof node !== "string") throw new Error(`dashboard.${path} is no text`);
  return node;
}

/** The part of a sentence before its first placeholder: what a message must say whatever its values. */
function head(sentence: string): string {
  return sentence.split("{")[0]?.trim() ?? "";
}

const RAW = /NaN|Infinity|undefined|\[object|\bnull\b|dashboard\.cards\./;

// ------------------------------------------------------------------------------------------ the page

/** The language of the page, which is where the card picker and the editor read it (`<html lang>`, as Home
 * Assistant sets it, and the browser's own). */
function pageLanguage(language: string): void {
  document.documentElement.lang = language;
  Object.defineProperty(navigator, "language", { value: language, configurable: true });
  Object.defineProperty(navigator, "languages", { value: [language], configurable: true });
}

function resetPage(): void {
  document.documentElement.lang = "en";
  Reflect.deleteProperty(navigator, "language");
  Reflect.deleteProperty(navigator, "languages");
}

interface CardElement extends HTMLElement {
  setConfig(config: unknown): void;
  hass: Hass | undefined;
  getCardSize(): number;
  getGridOptions(): { columns?: unknown; rows?: unknown; min_columns?: unknown };
}

interface CardClass {
  new (): CardElement;
  getStubConfig(): unknown;
  getConfigForm(): {
    schema: unknown[];
    computeLabel: (item: unknown) => unknown;
    computeHelper?: (item: unknown) => unknown;
    assertConfig?: (config: unknown) => void;
  };
  styles?: unknown;
}

const classOf = (tag: string): CardClass => customElements.get(tag) as unknown as CardClass;

beforeAll(async () => {
  pageLanguage("en");
  await import("../src/cards");
});

const mounted: HTMLElement[] = [];

afterEach(() => {
  for (const element of mounted.splice(0)) element.remove();
  vi.useRealTimers();
  resetPage();
  delete (window as unknown as Record<string, unknown>)["__pwned"];
});

// ------------------------------------------------------------------------------------------ the plugin

interface Plugin {
  hass: FakeHass;
  /** How many times each command was asked, and the commands nobody should have asked. */
  asked: { dashboard: number; history: number; other: string[] };
}

interface Answers {
  dashboard?: () => unknown;
  history?: () => unknown;
  language?: string;
}

/** The plugin answering what the cards ask; anything else is refused as Home Assistant refuses it. */
function plugin(answers: Answers = {}): Plugin {
  const hass = createFakeHass(answers.language === undefined ? {} : { language: answers.language });
  const asked = { dashboard: 0, history: 0, other: [] as string[] };
  hass.setWebSocketHandler((message) => {
    if (message["type"] === COMMAND) {
      asked.dashboard += 1;
      return (answers.dashboard ?? (() => answerOf("heat-together")))();
    }
    if (message["type"] === HISTORY) {
      asked.history += 1;
      return (answers.history ?? (() => filledRecord()))();
    }
    asked.other.push(String(message["type"]));
    throw { code: "unknown_command", message: String(message["type"]) };
  });
  return { hass, asked };
}

const whole = (name: SampleName, patch: Answer = {}) => (): unknown => answerOf(name, patch);

async function settle(element: HTMLElement): Promise<void> {
  for (let i = 0; i < 30; i += 1) await Promise.resolve();
  await (element as HTMLElement & { updateComplete?: Promise<unknown> }).updateComplete;
  for (let i = 0; i < 30; i += 1) await Promise.resolve();
  const chart = element.shadowRoot?.querySelector(CHART_TAG) as (HTMLElement & { updateComplete?: Promise<unknown> }) | null;
  await chart?.updateComplete;
}

/** The text the element draws, collapsed to single spaces. */
function drawn(element: HTMLElement): string {
  return (element.shadowRoot?.textContent ?? "").replace(/\s+/g, " ").trim();
}

/** A card as Home Assistant shows it: created, configured, given its state, connected. */
async function show(tag: string, config: unknown, hass: Hass | undefined): Promise<CardElement> {
  const element = document.createElement(tag) as CardElement;
  if (config !== undefined) element.setConfig(config);
  if (hass !== undefined) element.hass = hass;
  document.body.append(element);
  mounted.push(element);
  await settle(element);
  return element;
}

const chartOf = (card: HTMLElement): HistoryChart | null => card.shadowRoot?.querySelector<HistoryChart>(CHART_TAG) ?? null;

// ------------------------------------------------------------------------------------------ what the module defines

describe("the module defines the three cards", () => {
  it.each(CARDS)("$tag is a custom element with the card's methods", ({ tag }) => {
    const constructor = customElements.get(tag);
    expect(constructor).toBeDefined();
    const element = document.createElement(tag) as CardElement;
    expect(element).toBeInstanceOf(HTMLElement);
    expect(element.setConfig).toBeTypeOf("function");
    expect(element.getCardSize).toBeTypeOf("function");
    expect(element.getGridOptions).toBeTypeOf("function");
    expect(classOf(tag).getStubConfig).toBeTypeOf("function");
    expect(classOf(tag).getConfigForm).toBeTypeOf("function");
  });

  it("the three tags are the three different elements", () => {
    const constructors = new Set(CARDS.map(({ tag }) => customElements.get(tag)));
    expect(constructors.size).toBe(3);
  });

  it("the module registers nothing with the dashboard: no registry is touched", () => {
    expect((globalThis as Record<string, unknown>)["VThermUiPluginRegistry"]).toBeUndefined();
  });
});

describe("the card picker's entries (window.customCards)", () => {
  type Entry = { type: string; name: string; description: string; preview: boolean };
  const entries = (): Entry[] => (window as unknown as { customCards: Entry[] }).customCards;

  it("one entry for each card, its type without `custom:`, preview on, never twice", () => {
    for (const { tag } of CARDS) {
      const found = entries().filter((entry) => entry.type === tag);
      expect(found, tag).toHaveLength(1);
      expect(found[0]?.preview, tag).toBe(true);
    }
    expect(entries().filter((entry) => entry.type.startsWith("custom:"))).toHaveLength(0);
  });

  it.each(LANGUAGES)("name and description are texts of the page's language (%s), read each time", (language) => {
    const first = entries().find((entry) => entry.type === BOILER);
    expect(first).toBeDefined();
    pageLanguage(language);
    for (const { tag, key } of CARDS) {
      const entry = entries().find((one) => one.type === tag) as Entry;
      expect(entry.name).toBe(say(language, `cards.${key}.title`));
      expect(entry.description).toBe(say(language, `cards.${key}.description`));
    }
  });

  it("name and description are getters: the language is read when they are, not when the module loads", () => {
    for (const { tag } of CARDS) {
      const entry = entries().find((one) => one.type === tag) as Entry;
      const name = Object.getOwnPropertyDescriptor(entry, "name");
      const description = Object.getOwnPropertyDescriptor(entry, "description");
      expect(name?.get, tag).toBeTypeOf("function");
      expect(description?.get, tag).toBeTypeOf("function");
    }
    const entry = entries().find((one) => one.type === ZONES) as Entry;
    pageLanguage("en");
    const english = entry.name;
    pageLanguage("pl");
    expect(entry.name).not.toBe(english);
    pageLanguage("en");
    expect(entry.name).toBe(english);
  });

  it.each(["de", "", "xx-YY", "pl-PL"])("a page language the plugin has no texts for falls back to English, a regional one to its own: %j", (language) => {
    pageLanguage(language);
    const entry = entries().find((one) => one.type === CHART) as Entry;
    const expected = language.startsWith("pl") ? say("pl", "cards.chart.title") : say("en", "cards.chart.title");
    expect(entry.name).toBe(expected);
    expect(entry.description).not.toBe("");
  });

  it("every entry's name and description are sentences, no raw key", () => {
    for (const language of LANGUAGES) {
      pageLanguage(language);
      for (const { tag } of CARDS) {
        const entry = entries().find((one) => one.type === tag) as Entry;
        for (const words of [entry.name, entry.description]) {
          expect(words.trim(), tag).not.toBe("");
          expect(words, tag).not.toMatch(RAW);
        }
      }
    }
  });
});

// ------------------------------------------------------------------------------------------ the settings

/** Every value the visual editor or a hand-written configuration may hold that is no `hours` of the card. */
const BAD_HOURS: readonly unknown[] = [0, 2, 5, 12, 25, 48, -1, -6, 6.5, 0.5, NaN, Infinity, -Infinity, true, false, [], [6], {}, { value: 6 }, "", " ", "6h", " 6", "6 ", "06", "6.0", "0", "2", "25", "-1", "NaN", "abc", "true", () => 6, Symbol("6")];
const GOOD_HOURS: readonly unknown[] = [1, 6, 24, "1", "6", "24"];
const BAD_BOOLEANS: readonly unknown[] = ["true", "false", "yes", "", 0, 1, NaN, [], [true], {}, () => true];
/** `title` that is no text. */
const BAD_TITLES: readonly unknown[] = [5, 0, NaN, true, false, [], ["x"], {}, { text: "x" }, () => "x"];
const NOT_OBJECTS: readonly unknown[] = [undefined, null, "", "boiler", 5, NaN, true, false, [], [{ type: "x" }], () => ({})];

describe.each(CARDS)("$tag: setConfig", ({ tag }) => {
  const card = (): CardElement => document.createElement(tag) as CardElement;

  it("takes {type} alone, and a configuration with unknown keys, and never throws on them", () => {
    expect(() => card().setConfig({ type: `custom:${tag}` })).not.toThrow();
    expect(() => card().setConfig({})).not.toThrow();
    expect(() => card().setConfig({ type: `custom:${tag}`, grid_options: { columns: 6 }, visibility: [], something: { else: [1, 2] } })).not.toThrow();
  });

  it.each(NOT_OBJECTS.map((value) => [typeof value === "function" ? "a function" : JSON.stringify(value) ?? String(value), value] as const))(
    "refuses a configuration that is no object (%s) with an Error and a sentence",
    (_label, value) => {
      let thrown: unknown;
      try {
        card().setConfig(value);
      } catch (error) {
        thrown = error;
      }
      expect(thrown).toBeInstanceOf(Error);
      const message = (thrown as Error).message;
      expect(message.trim()).not.toBe("");
      expect(message).not.toMatch(RAW);
      expect(message).toContain(head(say("en", "cards.error.config")));
    },
  );

  it.each(BAD_TITLES.map((value) => [typeof value === "function" ? "a function" : JSON.stringify(value) ?? String(value), value] as const))(
    "refuses a title that is no text (%s), saying so",
    (_label, value) => {
      let thrown: unknown;
      try {
        card().setConfig({ title: value });
      } catch (error) {
        thrown = error;
      }
      expect(thrown).toBeInstanceOf(Error);
      expect((thrown as Error).message).toContain(head(say("en", "cards.error.title")));
      expect((thrown as Error).message).not.toMatch(RAW);
    },
  );

  it.each([undefined, null, "", "   ", "\t\n", "My boiler", "<b>x</b>", "x".repeat(500), "Zażółć gęślą jaźń"])("takes a title of %j (blank or absent: the card's own)", (title) => {
    expect(() => card().setConfig({ title })).not.toThrow();
  });

  it("the messages are in the page's language", () => {
    for (const language of LANGUAGES) {
      pageLanguage(language);
      let thrown: unknown;
      try {
        card().setConfig({ title: 5 });
      } catch (error) {
        thrown = error;
      }
      expect((thrown as Error).message).toContain(head(say(language, "cards.error.title")));
      try {
        card().setConfig(null);
      } catch (error) {
        thrown = error;
      }
      expect((thrown as Error).message).toContain(head(say(language, "cards.error.config")));
    }
  });
});

describe(`${CHART}: hours`, () => {
  const card = (): CardElement => document.createElement(CHART) as CardElement;

  it.each(GOOD_HOURS.map((value) => [JSON.stringify(value), value] as const))("accepts %s", (_label, value) => {
    expect(() => card().setConfig({ hours: value })).not.toThrow();
  });

  it.each([undefined, null])("takes %s as not given", (value) => {
    expect(() => card().setConfig({ hours: value })).not.toThrow();
  });

  it.each(BAD_HOURS.map((value) => [typeof value === "function" ? "a function" : typeof value === "symbol" ? "a symbol" : (JSON.stringify(value) ?? String(value)), value] as const))(
    "refuses %s with an Error that says which hours are meant",
    (_label, value) => {
      let thrown: unknown;
      try {
        card().setConfig({ hours: value });
      } catch (error) {
        thrown = error;
      }
      expect(thrown).toBeInstanceOf(Error);
      const message = (thrown as Error).message;
      expect(message).toContain(head(say("en", "cards.error.hours")));
      expect(message).not.toMatch(RAW);
    },
  );

  it("says it in Polish for a Polish page", () => {
    pageLanguage("pl");
    expect(() => card().setConfig({ hours: 3 })).toThrow(head(say("pl", "cards.error.hours")));
  });

  it("a wrong hours beside a right title is still refused, and the other way round", () => {
    expect(() => card().setConfig({ title: "Fine", hours: 7 })).toThrow(Error);
    expect(() => card().setConfig({ title: 7, hours: 6 })).toThrow(Error);
  });
});

describe(`${ZONES}: hide_off`, () => {
  const card = (): CardElement => document.createElement(ZONES) as CardElement;

  it.each([true, false, undefined, null])("accepts %s", (value) => {
    expect(() => card().setConfig({ hide_off: value })).not.toThrow();
  });

  it.each(BAD_BOOLEANS.map((value) => [typeof value === "function" ? "a function" : (JSON.stringify(value) ?? String(value)), value] as const))(
    "refuses %s with an Error that says it must be on or off",
    (_label, value) => {
      let thrown: unknown;
      try {
        card().setConfig({ hide_off: value });
      } catch (error) {
        thrown = error;
      }
      expect(thrown).toBeInstanceOf(Error);
      expect((thrown as Error).message).toContain(head(say("en", "cards.error.hide_off")));
      expect((thrown as Error).message).not.toMatch(RAW);
    },
  );
});

describe("a setting of another card is left alone", () => {
  it("the boiler card takes hours and hide_off whatever they hold: it has neither", () => {
    const element = document.createElement(BOILER) as CardElement;
    expect(() => element.setConfig({ hours: 99, hide_off: "never" })).not.toThrow();
  });

  it("the chart card does not judge hide_off, the zones card does not judge hours", () => {
    expect(() => (document.createElement(CHART) as CardElement).setConfig({ hide_off: "x" })).not.toThrow();
    expect(() => (document.createElement(ZONES) as CardElement).setConfig({ hours: 99 })).not.toThrow();
  });
});

// ------------------------------------------------------------------------------------------ the editor

interface Field {
  name: string;
  selector?: { select?: { options?: unknown[] }; boolean?: unknown; text?: unknown };
}

/** The named fields of a schema, whatever the groups they stand in. */
function fieldsOf(schema: unknown[]): Field[] {
  const found: Field[] = [];
  for (const item of schema) {
    if (typeof item !== "object" || item === null) continue;
    const one = item as { name?: unknown; schema?: unknown };
    if (typeof one.name === "string") found.push(one as Field);
    if (Array.isArray(one.schema)) found.push(...fieldsOf(one.schema));
  }
  return found;
}

describe("the visual editor's form", () => {
  it.each(CARDS)("$tag: getStubConfig is an empty configuration, a new one each time", ({ tag }) => {
    const stub = classOf(tag).getStubConfig();
    expect(stub).toEqual({});
    expect(classOf(tag).getStubConfig()).not.toBe(stub);
    expect(() => document.createElement(tag) as CardElement).not.toThrow();
    (document.createElement(tag) as CardElement).setConfig(stub);
  });

  const NAMES: Record<string, string[]> = { [BOILER]: ["title"], [CHART]: ["title", "hours"], [ZONES]: ["title", "hide_off"] };

  it.each(CARDS)("$tag: the schema has the card's settings, title first, and no other", ({ tag }) => {
    const form = classOf(tag).getConfigForm();
    expect(Array.isArray(form.schema)).toBe(true);
    expect(fieldsOf(form.schema).map((field) => field.name)).toEqual(NAMES[tag]);
    expect(form.computeLabel).toBeTypeOf("function");
  });

  it.each(CARDS)("$tag: the title is a text field", ({ tag }) => {
    const title = fieldsOf(classOf(tag).getConfigForm().schema).find((field) => field.name === "title");
    expect(title?.selector?.text).toBeDefined();
  });

  it("the hours are a choice of exactly 1, 6 and 24, as texts (a select gives a text)", () => {
    const hours = fieldsOf(classOf(CHART).getConfigForm().schema).find((field) => field.name === "hours");
    const options = hours?.selector?.select?.options;
    expect(Array.isArray(options)).toBe(true);
    const values = (options as unknown[]).map((option) => String(typeof option === "object" && option !== null ? (option as { value: unknown }).value : option));
    expect(values).toEqual(["1", "6", "24"]);
    for (const value of values) expect(() => (document.createElement(CHART) as CardElement).setConfig({ hours: value })).not.toThrow();
  });

  it("hide_off is an on-off switch", () => {
    const field = fieldsOf(classOf(ZONES).getConfigForm().schema).find((one) => one.name === "hide_off");
    expect(field?.selector?.boolean).toBeDefined();
  });

  it("every choice's label is a sentence, in the page's language", () => {
    for (const language of LANGUAGES) {
      pageLanguage(language);
      const hours = fieldsOf(classOf(CHART).getConfigForm().schema).find((field) => field.name === "hours");
      for (const option of hours?.selector?.select?.options ?? []) {
        if (typeof option !== "object" || option === null) continue;
        const label = String((option as { label?: unknown }).label ?? "");
        expect(label.trim()).not.toBe("");
        expect(label).not.toMatch(RAW);
      }
    }
  });

  it.each(LANGUAGES)("labels in the page's language (%s)", (language) => {
    pageLanguage(language);
    const wanted: Record<string, string> = {
      title: say(language, "cards.form.title"),
      hours: say(language, "cards.form.hours"),
      hide_off: say(language, "cards.form.hide_off"),
    };
    for (const { tag } of CARDS) {
      const form = classOf(tag).getConfigForm();
      for (const field of fieldsOf(form.schema)) {
        expect(form.computeLabel(field), `${tag} ${field.name}`).toBe(wanted[field.name]);
      }
    }
  });

  it.each(LANGUAGES)("the title has its help, the others none or a sentence (%s)", (language) => {
    pageLanguage(language);
    for (const { tag } of CARDS) {
      const form = classOf(tag).getConfigForm();
      if (form.computeHelper === undefined) continue;
      for (const field of fieldsOf(form.schema)) {
        const help = form.computeHelper(field);
        if (field.name === "title") expect(help, tag).toBe(say(language, "cards.form.title_help"));
        else if (help !== undefined && help !== null && help !== "") expect(String(help), tag).not.toMatch(RAW);
      }
    }
  });

  it("the title's help is there for each card (the form says what a blank title does)", () => {
    for (const { tag } of CARDS) {
      const form = classOf(tag).getConfigForm();
      expect(form.computeHelper, tag).toBeTypeOf("function");
    }
  });

  it("a field the form does not know gets a label that is a text, and no throw (a newer editor, a mixed-up schema)", () => {
    for (const { tag } of CARDS) {
      const form = classOf(tag).getConfigForm();
      for (const odd of [{ name: "nothing_of_ours" }, { name: "" }, {}, { name: 5 }, null, undefined]) {
        let label: unknown;
        expect(() => {
          label = form.computeLabel(odd);
        }, `${tag} ${JSON.stringify(odd)}`).not.toThrow();
        expect(typeof label === "string" || label === undefined, tag).toBe(true);
        expect(String(label ?? ""), tag).not.toMatch(/undefined|\[object|dashboard\.cards\./);
        if (form.computeHelper !== undefined) expect(() => form.computeHelper?.(odd), tag).not.toThrow();
      }
    }
  });

  it("each call gives a form of its own: changing one changes nothing of the next", () => {
    const first = classOf(CHART).getConfigForm();
    first.schema.length = 0;
    expect(fieldsOf(classOf(CHART).getConfigForm().schema).map((field) => field.name)).toEqual(["title", "hours"]);
  });

  it.each(CARDS)("$tag: the form has assertConfig, the same check as setConfig", ({ tag }) => {
    const assert = classOf(tag).getConfigForm().assertConfig;
    expect(assert).toBeTypeOf("function");
    if (assert === undefined) return;
    expect(() => assert({ type: `custom:${tag}` }), tag).not.toThrow();
    expect(() => assert({ type: `custom:${tag}`, title: "Fine" }), tag).not.toThrow();
    expect(() => assert({ type: `custom:${tag}`, title: 5 }), tag).toThrow(Error);
    for (const odd of NOT_OBJECTS) expect(() => assert(odd), JSON.stringify(odd) ?? "a function").toThrow(Error);
  });

  it("assertConfig of the chart card takes and refuses the same hours as setConfig", () => {
    const assert = classOf(CHART).getConfigForm().assertConfig as (config: unknown) => void;
    for (const good of GOOD_HOURS) expect(() => assert({ hours: good }), String(good)).not.toThrow();
    for (const bad of BAD_HOURS) {
      let thrown: unknown;
      try {
        assert({ hours: bad });
      } catch (error) {
        thrown = error;
      }
      expect(thrown, String(typeof bad === "symbol" ? "a symbol" : bad)).toBeInstanceOf(Error);
      expect((thrown as Error).message).toContain(head(say("en", "cards.error.hours")));
    }
  });

  it("assertConfig of the zones card takes and refuses the same hide_off as setConfig", () => {
    const assert = classOf(ZONES).getConfigForm().assertConfig as (config: unknown) => void;
    for (const good of [true, false, undefined, null]) expect(() => assert({ hide_off: good })).not.toThrow();
    for (const bad of BAD_BOOLEANS) expect(() => assert({ hide_off: bad }), String(bad)).toThrow(head(say("en", "cards.error.hide_off")));
  });
});

describe("the size a card asks for", () => {
  it.each(CARDS)("$tag: getCardSize is a whole number of rows, at least one, before and after it has data", async ({ tag }) => {
    const bare = document.createElement(tag) as CardElement;
    expect(Number.isInteger(bare.getCardSize())).toBe(true);
    expect(bare.getCardSize()).toBeGreaterThanOrEqual(1);
    const { hass } = plugin();
    const element = await show(tag, {}, hass);
    expect(Number.isInteger(element.getCardSize())).toBe(true);
    expect(element.getCardSize()).toBeGreaterThanOrEqual(1);
  });

  it.each(CARDS)("$tag: getGridOptions has its rows automatic and at least six columns", ({ tag }) => {
    const options = (document.createElement(tag) as CardElement).getGridOptions();
    expect(options.rows).toBe("auto");
    expect(options.min_columns).toBe(6);
    const columns = options.columns;
    expect(columns === "full" || (typeof columns === "number" && Number.isInteger(columns) && columns >= 6 && columns <= 12), String(columns)).toBe(true);
  });

  it.each(CARDS)("$tag: both ask the same whatever the configuration", ({ tag }) => {
    const element = document.createElement(tag) as CardElement;
    element.setConfig({ title: "A card" });
    expect(element.getGridOptions().min_columns).toBe(6);
    expect(element.getCardSize()).toBeGreaterThanOrEqual(1);
  });
});

// ------------------------------------------------------------------------------------------ the look

function cssOf(styles: unknown): string {
  if (Array.isArray(styles)) return styles.map(cssOf).join("\n");
  if (typeof styles === "object" && styles !== null && "cssText" in styles) return String((styles as { cssText: unknown }).cssText);
  return String(styles ?? "");
}

describe("the look of a card box", () => {
  it.each(CARDS)("$tag: the theme's own variables for background, radius, border and shadow", ({ tag }) => {
    const css = cssOf(classOf(tag).styles);
    expect(css).toMatch(/var\(--ha-card-background|var\(--card-background-color/);
    expect(css).toMatch(/var\(--ha-card-border-radius/);
    expect(css).toMatch(/var\(--ha-card-border-width|var\(--ha-card-border-color|var\(--divider-color/);
    expect(css).toMatch(/var\(--ha-card-box-shadow/);
  });

  it.each(CARDS)("$tag: no colour of its own, none written as a number", ({ tag }) => {
    const css = cssOf(classOf(tag).styles);
    // a colour is a variable (with a fallback allowed), never a fixed one
    const fixed = [...css.matchAll(/(?:^|[;{\s])(?:color|background(?:-color)?)\s*:\s*([^;}]+)/g)].map((one) => (one[1] ?? "").trim());
    for (const value of fixed) expect(value, `${tag}: ${value}`).toMatch(/var\(|inherit|transparent|none|currentColor/);
  });
});

// ------------------------------------------------------------------------------------------ what each card asks and draws

describe("the boiler card", () => {
  it("asks the plugin's command once, nothing else, and draws the head, the gauges and the zones that count", async () => {
    const { hass, asked } = plugin();
    const element = await show(BOILER, {}, hass);
    expect(asked.dashboard).toBe(1);
    expect(asked.history).toBe(0);
    expect(asked.other).toEqual([]);
    const text = drawn(element);
    expect(text).toContain(say("en", "cards.boiler.title"));
    expect(text).toContain("Heat needed");
    expect(text).toContain(translations.resolve("en", "entity.binary_sensor.heat_call.state_attributes.reason.state.together"));
    expect(text).toContain("Zones that count: 3 of 5: Bedroom (240 W), Living room (1.2 °C missing), Hallway (0.4 °C missing)");
    expect(element.shadowRoot?.querySelectorAll("svg.gauge")).toHaveLength(2);
    expect(chartOf(element)).toBeNull();
    expect(text).not.toMatch(RAW);
  });

  it("over the gauges: how near the start is, and once the boiler has run how long the call goes on", async () => {
    const heading = async (ran: boolean) => {
      const house = { shortage_fill: 1, asked_w: 780, threshold_w: 800, hysteresis_w: 50, end_w: ran ? 750 : null, ran };
      const { hass } = plugin({ dashboard: whole("heat-together", { house }) });
      return (await show(BOILER, {}, hass)).shadowRoot?.querySelector(".gauge-block h4")?.textContent;
    };
    expect([await heading(false), await heading(true)]).toEqual(["How near the boiler is to starting", "How long the call goes on"]);
  });

  it("draws it in Polish where Home Assistant's profile is Polish", async () => {
    const { hass } = plugin({ language: "pl" });
    const text = drawn(await show(BOILER, {}, hass));
    expect(text).toContain(say("pl", "cards.boiler.title"));
    expect(text).toContain("Ciepło potrzebne");
    expect(text).not.toContain("Heat needed");
  });

  it("where it is not known what the zones ask for there is no gauge, and the head says why", async () => {
    const { hass } = plugin({ dashboard: whole("defer-active-full-zone") });
    const element = await show(BOILER, {}, hass);
    expect(element.shadowRoot?.querySelector("svg.gauge")).toBeNull();
    expect(drawn(element)).toContain("No answer now");
  });

  it("a check that failed claims nothing of the zones", async () => {
    const { hass } = plugin({ dashboard: whole("heat-failed") });
    const text = drawn(await show(BOILER, {}, hass));
    expect(text).toContain("Zones not checked now");
    expect(text).not.toContain("Zones that count");
  });

  it("is not troubled by a history that is refused: it never asks for it", async () => {
    const { hass, asked } = plugin({
      history: () => {
        throw { code: "not_running" };
      },
    });
    const element = await show(BOILER, {}, hass);
    expect(asked.history).toBe(0);
    expect(drawn(element)).toContain("Heat needed");
  });
});

describe("the chart card", () => {
  it("asks the record once, nothing else, and draws the chart at six hours", async () => {
    const { hass, asked } = plugin();
    const element = await show(CHART, {}, hass);
    expect(asked.history).toBe(1);
    expect(asked.dashboard).toBe(0);
    expect(asked.other).toEqual([]);
    const chart = chartOf(element);
    expect(chart).not.toBeNull();
    expect(chart?.hours).toBe(6);
    expect(drawn(element)).toContain(say("en", "cards.chart.title"));
    expect(element.shadowRoot?.querySelector("svg.gauge")).toBeNull();
  });

  it.each([
    [1, 1],
    [6, 6],
    [24, 24],
    ["1", 1],
    ["6", 6],
    ["24", 24],
  ])("hours %j: the chart opens at %i hours, as a number", async (given, expected) => {
    const { hass } = plugin();
    const chart = chartOf(await show(CHART, { hours: given }, hass));
    expect(chart?.hours).toBe(expected);
    const pressed = [...(chart?.shadowRoot?.querySelectorAll(".ranges button[aria-pressed=true]") ?? [])].map((one) => (one.textContent ?? "").trim());
    expect(pressed).toEqual([`${expected} h`]);
  });

  it("hours not given, or null, open at six", async () => {
    for (const config of [{}, { hours: null }, { hours: undefined }]) {
      const { hass } = plugin();
      expect(chartOf(await show(CHART, config, hass))?.hours).toBe(6);
    }
  });

  it("the reader's own choice of hours stays: a press moves it, and the chart takes it", async () => {
    const { hass } = plugin();
    const element = await show(CHART, { hours: 1 }, hass);
    const chart = chartOf(element) as HistoryChart;
    const buttons = chart.shadowRoot?.querySelectorAll<HTMLButtonElement>(".ranges button") as NodeListOf<HTMLButtonElement>;
    buttons[2]?.click();
    await chart.updateComplete;
    expect([...(chart.shadowRoot?.querySelectorAll(".ranges button[aria-pressed=true]") ?? [])].map((one) => (one.textContent ?? "").trim())).toEqual(["24 h"]);
  });

  it("a new configuration of an element already on show moves where the chart opens", async () => {
    const { hass } = plugin();
    const element = await show(CHART, { hours: 6 }, hass);
    element.setConfig({ hours: "24" });
    await settle(element);
    expect(chartOf(element)?.hours).toBe(24);
    element.setConfig({});
    await settle(element);
    expect(chartOf(element)?.hours).toBe(6);
  });

  it("says in Polish, in the user's language", async () => {
    const { hass } = plugin({ language: "pl" });
    const element = await show(CHART, { hours: 24 }, hass);
    expect(drawn(element)).toContain(say("pl", "cards.chart.title"));
    expect(chartOf(element)?.language).toBe("pl");
  });

  it("an empty record says so in the chart's own words, no crash", async () => {
    const { hass } = plugin({ history: () => recordOf() });
    const element = await show(CHART, {}, hass);
    expect(drawn(chartOf(element) as HTMLElement)).toContain(say("en", "chart.empty"));
  });

  it("after a read that failed it asks again in half a minute, not only at the next five", async () => {
    vi.useFakeTimers();
    try {
      let down = true;
      const { hass, asked } = plugin({
        history: () => {
          if (down) throw { code: "not_running" };
          return filledRecord();
        },
      });
      const element = await show(CHART, {}, hass);
      expect(chartOf(element)).toBeNull();
      await vi.advanceTimersByTimeAsync(30_000);
      expect(asked.history).toBe(2);
      down = false;
      await vi.advanceTimersByTimeAsync(30_000);
      await settle(element);
      expect(chartOf(element)).not.toBeNull();
      expect(asked.history).toBe(3);
      await vi.advanceTimersByTimeAsync(120_000);
      expect(asked.history).toBe(3);
      down = true;
      await vi.advanceTimersByTimeAsync(180_000);
      const before = asked.history;
      element.remove();
      await vi.advanceTimersByTimeAsync(600_000);
      expect(asked.history).toBe(before);
    } finally {
      vi.useRealTimers();
    }
  });

  it("is not troubled by the plugin's own command failing: it never asks for it", async () => {
    const { hass, asked } = plugin({
      dashboard: () => {
        throw new Error("down");
      },
    });
    const element = await show(CHART, {}, hass);
    expect(asked.dashboard).toBe(0);
    expect(chartOf(element)).not.toBeNull();
  });
});

describe("the zones card", () => {
  it("asks the plugin's command once, nothing else, and lists every zone by name with what it does", async () => {
    const { hass, asked } = plugin();
    const element = await show(ZONES, {}, hass);
    expect(asked.dashboard).toBe(1);
    expect(asked.history).toBe(0);
    expect(asked.other).toEqual([]);
    const text = drawn(element);
    for (const name of ["Living room", "Bedroom", "Hallway", "Kitchen", "Study"]) expect(text).toContain(name);
    expect(text).toContain(say("en", "cards.zones.title"));
    expect(chartOf(element)).toBeNull();
    expect(element.shadowRoot?.querySelector("svg.gauge")).toBeNull();
    expect(text).not.toMatch(RAW);
  });

  it("lists the same zones with the same words as the Overview's list (both draw one list)", async () => {
    const { hass } = plugin();
    const text = drawn(await show(ZONES, {}, hass));
    const { zoneRowsOf } = await import("../src/overview");
    const { translator } = await import("./support");
    const { shownOf } = await import("./samples");
    for (const row of zoneRowsOf(shownOf("heat-together"), translator("en"), "en")) {
      expect(text).toContain(row.title);
      for (const said of [row.asks, ...row.under]) expect(text).toContain(said.replace(/\s+/g, " "));
      expect(text).toContain(row.temperature.replace(/\s+/g, " "));
    }
  });

  it("the zones are drawn in Polish, with Polish words for what they do", async () => {
    const { hass } = plugin({ language: "pl" });
    const text = drawn(await show(ZONES, {}, hass));
    expect(text).toContain(say("pl", "cards.zones.title"));
    expect(text).toContain("Living room");
    expect(text).not.toContain(say("en", "cards.zones.title"));
  });

  it("hide_off false (and absent) shows the zone that is switched off; true hides it, and only it", async () => {
    for (const config of [{}, { hide_off: false }, { hide_off: null }]) {
      const { hass } = plugin({ dashboard: whole("idle-nothing") });
      const text = drawn(await show(ZONES, config, hass));
      expect(text, JSON.stringify(config)).toContain("Cellar");
      expect(text).toContain("Bedroom");
    }
    const { hass } = plugin({ dashboard: whole("idle-nothing") });
    const text = drawn(await show(ZONES, { hide_off: true }, hass));
    expect(text).not.toContain("Cellar");
    for (const name of ["Bedroom", "Living room", "Pantry", "Guest room"]) expect(text).toContain(name);
  });

  it("hide_off follows a new configuration of the same element, asking nothing", async () => {
    const { hass, asked } = plugin({ dashboard: whole("idle-nothing") });
    const element = await show(ZONES, { hide_off: true }, hass);
    expect(drawn(element)).not.toContain("Cellar");
    element.setConfig({ hide_off: false });
    await settle(element);
    expect(drawn(element)).toContain("Cellar");
    element.setConfig({ hide_off: true });
    await settle(element);
    expect(drawn(element)).not.toContain("Cellar");
    expect(asked.dashboard).toBe(1);
  });

  it("hide_off hides a zone that is skipped because it is off, and only that: not one skipped for an open window, not one merely blocked", async () => {
    const answer = answerOf("idle-nothing");
    // Pantry: blocked as off but not skipped (as the plugin did not judge it so): it stays.
    Object.assign(zoneOf(answer, "Pantry"), { blocked: "zone_off", state: "none" });
    const { hass } = plugin({ dashboard: () => answer });
    const text = drawn(await show(ZONES, { hide_off: true }, hass));
    expect(text).not.toContain("Cellar");
    expect(text).toContain("Guest room"); // skipped for its open window
    expect(text).toContain("Pantry");
    expect(text).toContain("Bedroom");
    expect(text).toContain("Living room");
  });

  it.each(LANGUAGES)("with every zone off and hide_off on, no zone is named and the card says no zone is on (%s)", async (language) => {
    const answer = answerOf("idle-nothing");
    for (const row of answer["zones"] as Record<string, unknown>[]) Object.assign(row, { blocked: "zone_off", state: "skipped" });
    const { hass } = plugin({ dashboard: () => answer, language });
    const element = await show(ZONES, { hide_off: true }, hass);
    const text = drawn(element);
    for (const name of ["Cellar", "Bedroom", "Living room", "Pantry", "Guest room"]) expect(text).not.toContain(name);
    expect(text).toContain(say(language, "cards.zones.none_on"));
    expect(text).not.toContain(say(language, "overview.no_zones"));
    expect(text).not.toMatch(RAW);
  });

  it("the same houses with hide_off off still list every zone, and never say no zone is on", async () => {
    const answer = answerOf("idle-nothing");
    for (const row of answer["zones"] as Record<string, unknown>[]) Object.assign(row, { blocked: "zone_off", state: "skipped" });
    const { hass } = plugin({ dashboard: () => answer });
    const text = drawn(await show(ZONES, {}, hass));
    expect(text).toContain("Cellar");
    expect(text).not.toContain(say("en", "cards.zones.none_on"));
  });

  it("with hide_off on and no zone at all, it says there is no zone, not that none is on", async () => {
    const { hass } = plugin({ dashboard: whole("idle-no-zones") });
    const text = drawn(await show(ZONES, { hide_off: true }, hass));
    expect(text).toContain(say("en", "overview.no_zones"));
    expect(text).not.toContain(say("en", "cards.zones.none_on"));
  });

  it("zoneRowsOf, which both the Overview and the card draw, hides off zones only when told to", async () => {
    const { zoneRowsOf } = await import("../src/overview");
    const { translator } = await import("./support");
    const { shownOf } = await import("./samples");
    const shown = shownOf("idle-nothing");
    const names = (rows: { title: string }[]): string[] => rows.map((row) => row.title);
    expect(names(zoneRowsOf(shown, translator("en"), "en"))).toContain("Cellar");
    expect(names(zoneRowsOf(shown, translator("en"), "en", false))).toContain("Cellar");
    const hidden = names(zoneRowsOf(shown, translator("en"), "en", true));
    expect(hidden).not.toContain("Cellar");
    expect(hidden).toContain("Guest room");
    expect(hidden).toHaveLength(names(zoneRowsOf(shown, translator("en"), "en")).length - 1);
    expect(zoneRowsOf({ kind: "loading" }, translator("en"), "en", true)).toEqual([]);
    expect(zoneRowsOf({ kind: "not_running" }, translator("en"), "en", true)).toEqual([]);
  });

  it("no zone at all: the Overview's own words for it", async () => {
    const { hass } = plugin({ dashboard: whole("idle-no-zones") });
    expect(drawn(await show(ZONES, {}, hass))).toContain(say("en", "overview.no_zones"));
  });

  it("a check that failed says the zones were not checked, not that there are none", async () => {
    const { hass } = plugin({ dashboard: whole("heat-failed") });
    const text = drawn(await show(ZONES, {}, hass));
    expect(text).toContain(say("en", "house.zones.not_checked"));
    expect(text).not.toContain(say("en", "overview.no_zones"));
  });

  it("figures that are no figures (NaN, infinity, a text) are shown as not known, never as themselves", async () => {
    const answer = answerOf("heat-together");
    const living = zoneOf(answer, "Living room");
    Object.assign(living, { temperature: NaN, setpoint: Infinity, shortfall: "warm", demand: -Infinity, waiting_min: NaN });
    const hallway = zoneOf(answer, "Hallway");
    Object.assign(hallway, { temperature: "20", setpoint: null, shortfall: null });
    const { hass } = plugin({ dashboard: () => answer });
    const text = drawn(await show(ZONES, {}, hass));
    expect(text).toContain("Living room");
    expect(text).not.toMatch(/NaN|Infinity|undefined|\[object/);
  });

  it("a zone whose name is empty is named by its id; a name that is only spaces does not break the list", async () => {
    const { hass } = plugin({ dashboard: whole("heat-empty-title") });
    const text = drawn(await show(ZONES, {}, hass));
    expect(text).toContain("entry-loft");
    const answer = answerOf("heat-together");
    zoneOf(answer, "Bedroom")["title"] = "   ";
    const other = plugin({ dashboard: () => answer });
    expect(() => show(ZONES, {}, other.hass)).not.toThrow();
  });
});

// ------------------------------------------------------------------------------------------ the title

describe.each(CARDS)("$tag: the title", ({ tag, key }) => {
  const asking = (): Hass => plugin().hass;

  it("is the card's own, translated, where it is not given", async () => {
    for (const config of [{}, { title: undefined }, { title: null }, { title: "" }, { title: "   " }, { title: "\n\t" }]) {
      const text = drawn(await show(tag, config, asking()));
      expect(text, JSON.stringify(config)).toContain(say("en", `cards.${key}.title`));
    }
  });

  it("is the card's own in Polish for a Polish user", async () => {
    const { hass } = plugin({ language: "pl" });
    const text = drawn(await show(tag, {}, hass));
    expect(text).toContain(say("pl", `cards.${key}.title`));
    expect(text).not.toContain(say("en", `cards.${key}.title`));
  });

  it("is the user's own where one is given, and then the card's own is not drawn", async () => {
    const text = drawn(await show(tag, { title: "Downstairs heating" }, asking()));
    expect(text).toContain("Downstairs heating");
    expect(text).not.toContain(say("en", `cards.${key}.title`));
  });

  it("a title that is not blank is shown as given", async () => {
    for (const title of ["  Padded title  ", "Ünïcode ✓ title", "A & B < C"]) {
      const element = await show(tag, { title }, asking());
      expect(drawn(element)).toContain(title.trim());
      expect(drawn(element)).not.toContain(say("en", `cards.${key}.title`));
    }
  });

  it("is drawn as text, never as markup", async () => {
    const markup = `<img src=x onerror="window.__pwned=1"><b>bold</b><script>window.__pwned=2</script>`;
    const element = await show(tag, { title: markup }, asking());
    expect(drawn(element)).toContain(markup);
    expect(element.shadowRoot?.querySelector("img, b, script, [onerror]")).toBeNull();
    expect((window as unknown as Record<string, unknown>)["__pwned"]).toBeUndefined();
  });

  it("a long one with no space in it does not break the card", async () => {
    const title = "W".repeat(300);
    const element = await show(tag, { title }, asking());
    expect(drawn(element)).toContain(title);
  });

  it("a refused configuration after a good one leaves the good one on show", async () => {
    const element = await show(tag, { title: "First title" }, asking());
    expect(() => element.setConfig({ title: 5 })).toThrow(Error);
    await settle(element);
    expect(drawn(element)).toContain("First title");
    element.setConfig({ title: "Second title" });
    await settle(element);
    expect(drawn(element)).toContain("Second title");
    expect(drawn(element)).not.toContain("First title");
  });

  it("changes with the language of Home Assistant's profile when it changes, asking nothing more", async () => {
    const { hass, asked } = plugin();
    const element = await show(tag, {}, hass);
    expect(drawn(element)).toContain(say("en", `cards.${key}.title`));
    const polish = plugin({ language: "pl" }).hass;
    element.hass = polish;
    await settle(element);
    expect(drawn(element)).toContain(say("pl", `cards.${key}.title`));
    element.hass = hass;
    await settle(element);
    expect(drawn(element)).toContain(say("en", `cards.${key}.title`));
    expect(asked.dashboard + asked.history).toBe(1);
  });
});

// ------------------------------------------------------------------------------------------ states

/** What each card says where the thing it draws is not there, as the existing words. */
describe.each(CARDS)("$tag: the states", ({ tag, key, asks }) => {
  const answers = (failing: () => unknown): Answers => (asks === COMMAND ? { dashboard: failing } : { history: failing });
  const notRunning = (): never => {
    throw { code: "not_running", message: "The plugin is not running" };
  };
  /** The words of the states: for the chart the record has its own, beside the common ones. */
  const wordsOf = (language: Language, ...paths: string[]): RegExp =>
    new RegExp(paths.map((path) => say(language, path).replace(/[.*+?^${}()|[\]\\…]/g, "\\$&")).join("|"));

  it("before the first answer: loading, and no claim about heat", async () => {
    const { hass } = plugin(answers(() => new Promise(() => undefined)));
    const element = await show(tag, {}, hass);
    const text = drawn(element);
    expect(text).toContain(say("en", "loading"));
    expect(text).not.toMatch(/Heat needed|No heat needed|asks for heat/);
    expect(chartOf(element)).toBeNull();
  });

  it.each(["not_running", "unknown_command"])("the plugin not running (%s): says so, claims nothing", async (code) => {
    const { hass } = plugin(
      answers(() => {
        throw { code };
      }),
    );
    const element = await show(tag, {}, hass);
    const text = drawn(element);
    const expected = key === "chart" ? wordsOf("en", "not_running", "chart.no_record") : wordsOf("en", "not_running");
    expect(text).toMatch(expected);
    expect(text).not.toMatch(/Heat needed|No heat needed/);
    expect(chartOf(element)).toBeNull();
    expect(text).not.toMatch(RAW);
  });

  it("the plugin not running, in Polish", async () => {
    const { hass } = plugin({ ...answers(notRunning), language: "pl" });
    const expected = key === "chart" ? wordsOf("pl", "not_running", "chart.no_record") : wordsOf("pl", "not_running");
    expect(drawn(await show(tag, {}, hass))).toMatch(expected);
  });

  it("cannot be read (the connection fails): says so, keeps trying, claims nothing", async () => {
    const { hass } = plugin(
      answers(() => {
        throw new Error("connection lost");
      }),
    );
    const element = await show(tag, {}, hass);
    const text = drawn(element);
    expect(text).toMatch(key === "chart" ? wordsOf("en", "unreadable", "chart.unreadable") : wordsOf("en", "unreadable"));
    expect(text).not.toMatch(/Heat needed|No heat needed/);
    expect(chartOf(element)).toBeNull();
  });

  it.each([
    ["null", null],
    ["a text", "heat"],
    ["a number", 7],
    ["a list", []],
    ["an empty object", {}],
    ["an object of other keys", { hello: "world" }],
  ])("an answer that is %s is not drawn: cannot be read", async (_label, answer) => {
    const { hass } = plugin(answers(() => answer));
    const element = await show(tag, {}, hass);
    expect(drawn(element)).toMatch(key === "chart" ? wordsOf("en", "unreadable", "chart.unreadable") : wordsOf("en", "unreadable"));
    expect(drawn(element)).not.toMatch(/Heat needed|No heat needed/);
    expect(chartOf(element)).toBeNull();
  });

  it("a hass with no connection and none at all is no crash", async () => {
    const element = await show(tag, {}, undefined);
    expect(drawn(element)).not.toMatch(/Heat needed|No heat needed/);
    expect(() => {
      element.hass = undefined;
      element.hass = {} as unknown as Hass;
    }).not.toThrow();
    await settle(element);
    expect(drawn(element)).not.toMatch(/Heat needed|No heat needed/);
    expect(drawn(element)).not.toMatch(RAW);
  });

  it("a connection that throws at once, not in a promise, is the same as one that fails", async () => {
    const hass = createFakeHass();
    hass.callWS = (() => {
      throw new Error("synchronous");
    }) as typeof hass.callWS;
    const element = await show(tag, {}, hass);
    expect(drawn(element)).toMatch(key === "chart" ? wordsOf("en", "unreadable", "chart.unreadable") : wordsOf("en", "unreadable"));
  });
});

describe("one command failing does not take the other card's picture", () => {
  it("the history refused: the chart card says so, the other two cards draw as ever", async () => {
    const { hass } = plugin({
      history: () => {
        throw { code: "not_running" };
      },
    });
    const chart = await show(CHART, {}, hass);
    expect(chartOf(chart)).toBeNull();
    expect(drawn(await show(BOILER, {}, hass))).toContain("Heat needed");
    expect(drawn(await show(ZONES, {}, hass))).toContain("Living room");
  });

  it("the history alone refused with the plugin running: the chart card does not claim the plugin is not running when the record is merely not there", async () => {
    const { hass } = plugin({
      history: () => {
        throw new Error("history failed");
      },
    });
    const text = drawn(await show(CHART, {}, hass));
    expect(text).not.toMatch(/Heat needed|No heat needed/);
    expect(text.length).toBeGreaterThan(0);
  });

  it("the plugin's command refused: the chart card still draws its record", async () => {
    const { hass } = plugin({
      dashboard: () => {
        throw { code: "not_running" };
      },
    });
    expect(chartOf(await show(CHART, {}, hass))).not.toBeNull();
    expect(drawn(await show(BOILER, {}, hass))).toContain(say("en", "not_running"));
  });

  it("a record with a part of the wrong type is not drawn", async () => {
    for (const patch of [{ points: "none" }, { zones: 5 }, { from: "yesterday" }, { to: NaN }, { gaps: {} }]) {
      const { hass } = plugin({ history: () => recordOf(patch) });
      const element = await show(CHART, {}, hass);
      expect(chartOf(element), JSON.stringify(patch)).toBeNull();
      expect(drawn(element)).not.toMatch(RAW);
    }
  });
});

// ------------------------------------------------------------------------------------------ names as text

describe("a zone's name is text, never markup", () => {
  const MARKUP = `<img src=x onerror="window.__pwned=1"><b>Loud</b> room`;

  it.each([BOILER, ZONES])("%s: a name with tags is shown as the characters it is", async (tag) => {
    const answer = answerOf("heat-together");
    zoneOf(answer, "Living room")["title"] = MARKUP;
    const { hass } = plugin({ dashboard: () => answer });
    const element = await show(tag, {}, hass);
    expect(drawn(element)).toContain(MARKUP);
    expect(element.shadowRoot?.querySelector("img, b, script, [onerror]")).toBeNull();
    expect((window as unknown as Record<string, unknown>)["__pwned"]).toBeUndefined();
  });

  it("the chart card: a zone's name in the record is only read out as text", async () => {
    const record = filledRecord();
    (record["zones"] as { id: string; title: string }[])[0]!.title = MARKUP;
    const { hass } = plugin({ history: () => record });
    const element = await show(CHART, { hours: 24 }, hass);
    const chart = chartOf(element) as HistoryChart;
    await chart.updateComplete;
    expect(chart.shadowRoot?.querySelector("img, b, script, [onerror]")).toBeNull();
    expect((window as unknown as Record<string, unknown>)["__pwned"]).toBeUndefined();
  });

  it("a name that is a lone surrogate, a very long word or all spaces does not break the card", async () => {
    const answer = answerOf("heat-together");
    zoneOf(answer, "Living room")["title"] = "\ud800 " + "x".repeat(400);
    zoneOf(answer, "Bedroom")["title"] = "      ";
    const { hass } = plugin({ dashboard: () => answer });
    for (const tag of [BOILER, ZONES]) {
      const element = await show(tag, {}, hass);
      expect(drawn(element)).toContain("x".repeat(400));
    }
  });
});

// ------------------------------------------------------------------------------------------ the hass

describe.each(CARDS)("$tag: the hass setter and the order Home Assistant works in", ({ tag, asks }) => {
  const total = (asked: Plugin["asked"]): number => (asks === COMMAND ? asked.dashboard : asked.history);

  it("a change of hass asks nothing and changes nothing drawn", async () => {
    const { hass, asked } = plugin();
    const element = await show(tag, {}, hass);
    const before = drawn(element);
    for (let i = 0; i < 5; i += 1) {
      const next = createFakeHass();
      next.setWebSocketHandler(() => {
        throw new Error("a state change must not ask");
      });
      element.hass = next;
    }
    await settle(element);
    expect(total(asked)).toBe(1);
    expect(drawn(element)).toBe(before);
  });

  it("asks once whatever the order: configured then given hass, given hass then configured, connected first", async () => {
    const first = plugin();
    await show(tag, {}, first.hass);
    expect(total(first.asked)).toBe(1);

    const second = plugin();
    const element = document.createElement(tag) as CardElement;
    element.hass = second.hass;
    element.setConfig({});
    document.body.append(element);
    mounted.push(element);
    await settle(element);
    expect(total(second.asked)).toBe(1);

    const third = plugin();
    const late = document.createElement(tag) as CardElement;
    document.body.append(late);
    mounted.push(late);
    late.setConfig({});
    late.hass = third.hass;
    await settle(late);
    expect(total(third.asked)).toBe(1);
  });

  it("asks nothing before it is connected and has a hass", async () => {
    const { hass, asked } = plugin();
    const element = document.createElement(tag) as CardElement;
    element.setConfig({});
    element.hass = hass;
    // (an element that is not connected never says its update is complete)
    for (let i = 0; i < 30; i += 1) await Promise.resolve();
    expect(total(asked)).toBe(0);
    document.body.append(element);
    mounted.push(element);
    await settle(element);
    expect(total(asked)).toBe(1);
  });

  it("a configuration given again asks nothing more", async () => {
    const { hass, asked } = plugin();
    const element = await show(tag, { title: "One" }, hass);
    element.setConfig({ title: "Two" });
    element.setConfig({ title: "Three" });
    await settle(element);
    expect(total(asked)).toBe(1);
  });
});

// ------------------------------------------------------------------------------------------ removal, two of a kind

describe("a user who may not open Home Assistant's settings", () => {
  const repairs = whole("heat-together");

  it.each([[true, 1], [undefined, 1], [false, 0]])("is_admin %s: the repairs are named, and lead there only where they may", async (admin, links) => {
    const { hass } = plugin({ dashboard: repairs });
    Object.assign(hass, { user: { ...hass.user, is_admin: admin } });
    const element = await show(BOILER, {}, hass);
    const root = element.shadowRoot as ShadowRoot;
    expect(Math.min(1, root.querySelectorAll("a").length)).toBe(links);
    expect(drawn(element)).toContain("Study");
  });
});

describe.each(CARDS)("$tag: removed", ({ tag, asks }) => {
  const total = (asked: Plugin["asked"]): number => (asks === COMMAND ? asked.dashboard : asked.history);

  it("asks nothing any more, and no timer is left", async () => {
    vi.useFakeTimers();
    const { hass, asked } = plugin();
    const element = await show(tag, {}, hass);
    expect(total(asked)).toBe(1);
    element.remove();
    mounted.splice(mounted.indexOf(element), 1);
    await vi.advanceTimersByTimeAsync(24 * 60 * 60 * 1000);
    expect(total(asked)).toBe(1);
    expect(vi.getTimerCount()).toBe(0);
  });

  it("an answer still on its way when it is removed is dropped, and nothing throws", async () => {
    let release: (value: unknown) => void = () => undefined;
    const late = new Promise((resolve) => {
      release = resolve;
    });
    const { hass } = plugin(asks === COMMAND ? { dashboard: () => late } : { history: () => late });
    const element = await show(tag, {}, hass);
    element.remove();
    mounted.splice(mounted.indexOf(element), 1);
    release(asks === COMMAND ? answerOf("heat-together") : filledRecord());
    await settle(element);
    expect(() => {
      element.hass = hass;
    }).not.toThrow();
    await settle(element);
  });

  it("a card removed and added again asks again, once", async () => {
    const { hass, asked } = plugin();
    const element = await show(tag, {}, hass);
    element.remove();
    document.body.append(element);
    await settle(element);
    expect(total(asked)).toBe(2);
  });

});

describe("two cards of a kind on one page", () => {
  it("two zones cards: each its own settings, its own title, none of the other's", async () => {
    const { hass } = plugin({ dashboard: whole("idle-nothing") });
    const all = await show(ZONES, { title: "All zones" }, hass);
    const some = await show(ZONES, { title: "Awake zones", hide_off: true }, hass);
    expect(drawn(all)).toContain("All zones");
    expect(drawn(all)).toContain("Cellar");
    expect(drawn(all)).not.toContain("Awake zones");
    expect(drawn(some)).toContain("Awake zones");
    expect(drawn(some)).not.toContain("Cellar");
    expect(drawn(some)).not.toContain("All zones");
  });

  it("two chart cards: each opens at its own hours, and a press in one moves nothing in the other", async () => {
    const { hass } = plugin();
    const one = await show(CHART, { hours: 1 }, hass);
    const day = await show(CHART, { hours: 24 }, hass);
    expect(chartOf(one)?.hours).toBe(1);
    expect(chartOf(day)?.hours).toBe(24);
    const buttons = chartOf(one)?.shadowRoot?.querySelectorAll<HTMLButtonElement>(".ranges button");
    buttons?.[1]?.click();
    await settle(one);
    const pressed = (card: CardElement): string[] =>
      [...(chartOf(card)?.shadowRoot?.querySelectorAll(".ranges button[aria-pressed=true]") ?? [])].map((each) => (each.textContent ?? "").trim());
    expect(pressed(one)).toEqual(["6 h"]);
    expect(pressed(day)).toEqual(["24 h"]);
  });

  it("two boiler cards on two different Home Assistant states do not mix their answers", async () => {
    const asking = plugin({ dashboard: whole("heat-together") });
    const quiet = plugin({ dashboard: whole("idle-nothing") });
    const heat = await show(BOILER, {}, asking.hass);
    const idle = await show(BOILER, {}, quiet.hass);
    expect(drawn(heat)).toContain("Heat needed");
    expect(drawn(heat)).not.toContain("No heat needed");
    expect(drawn(idle)).not.toContain("Heat needed");
    expect(drawn(idle)).toContain("No heat needed");
  });

  it("the three kinds side by side on the same state each ask only what they draw", async () => {
    const { hass, asked } = plugin();
    await show(BOILER, {}, hass);
    await show(CHART, {}, hass);
    await show(ZONES, {}, hass);
    expect(asked.dashboard).toBe(2);
    expect(asked.history).toBe(1);
    expect(asked.other).toEqual([]);
  });

  it("removing one leaves the other asking and drawing", async () => {
    vi.useFakeTimers();
    const { hass, asked } = plugin();
    const one = await show(ZONES, {}, hass);
    const two = await show(ZONES, {}, hass);
    one.remove();
    mounted.splice(mounted.indexOf(one), 1);
    const before = asked.dashboard;
    await vi.advanceTimersByTimeAsync(30_000);
    expect(asked.dashboard).toBe(before + 1);
    expect(drawn(two)).toContain("Living room");
  });
});

// ------------------------------------------------------------------------------------------ the chart's own property

describe("HistoryChart.hours (where a card opens it)", () => {
  async function chartAt(hours: unknown): Promise<HistoryChart> {
    if (customElements.get(CHART_TAG) === undefined) throw new Error("the chart element is not defined");
    const chart = document.createElement(CHART_TAG) as HistoryChart;
    Object.assign(chart, { history: (await import("./history-support")).viewFor(), language: "en", narrow: false, failed: false });
    if (hours !== undefined) (chart as unknown as { hours: unknown }).hours = hours;
    document.body.append(chart);
    mounted.push(chart);
    await chart.updateComplete;
    return chart;
  }
  const pressed = (chart: HistoryChart): string[] =>
    [...(chart.shadowRoot?.querySelectorAll(".ranges button[aria-pressed=true]") ?? [])].map((one) => (one.textContent ?? "").trim());

  it("is six where it is not given", async () => {
    const chart = await chartAt(undefined);
    expect(chart.hours).toBe(6);
    expect(pressed(chart)).toEqual(["6 h"]);
  });

  it.each([1, 6, 24])("is writable, and %i opens the chart at that many hours", async (hours) => {
    const chart = await chartAt(hours);
    expect(chart.hours).toBe(hours);
    expect(pressed(chart)).toEqual([`${hours} h`]);
  });

  it("can be set again when the chart is on show, and the picture follows", async () => {
    const chart = await chartAt(24);
    chart.hours = 1;
    await chart.updateComplete;
    expect(pressed(chart)).toEqual(["1 h"]);
    chart.hours = 6;
    await chart.updateComplete;
    expect(pressed(chart)).toEqual(["6 h"]);
  });

  it.each([0, 2, 25, -1, NaN, Infinity, "24", "x", null, true, [], {}])("a value that is no choice (%j) reads as six, and opens the chart at six, no crash", async (value) => {
    const chart = await chartAt(value);
    expect(chart.hours).toBe(6);
    expect(pressed(chart)).toEqual(["6 h"]);
  });

  it("a value that is no choice, set on a chart that shows 24 hours, brings it back to six", async () => {
    const chart = await chartAt(24);
    (chart as unknown as { hours: unknown }).hours = 7;
    await chart.updateComplete;
    expect(chart.hours).toBe(6);
    expect(pressed(chart)).toEqual(["6 h"]);
  });

  it("the tab's chart, which sets nothing, opens as before: at six", async () => {
    const chart = await chartAt(undefined);
    expect(chart).toBeInstanceOf(HistoryChart);
    expect(chart.hours).toBe(6);
  });
});

// ------------------------------------------------------------------------------------------ the module imported again

describe("the module imported again", () => {
  type Entry = { type: string; name: string; description: string; preview: boolean };
  const list = (): unknown => (window as unknown as { customCards?: unknown }).customCards;
  const ours = (): Entry[] => (list() as Entry[]).filter((entry) => CARDS.some(({ tag }) => tag === entry.type));

  it("defines nothing twice and throws nothing: the elements are the same ones", async () => {
    const before = CARDS.map(({ tag }) => customElements.get(tag));
    vi.resetModules();
    await expect(import("../src/cards")).resolves.toBeDefined();
    expect(CARDS.map(({ tag }) => customElements.get(tag))).toEqual(before);
  });

  it("lists each card once however many times it is imported", async () => {
    for (let i = 0; i < 3; i += 1) {
      vi.resetModules();
      await import("../src/cards");
    }
    expect(ours()).toHaveLength(3);
    expect(new Set(ours().map((entry) => entry.type)).size).toBe(3);
  });

  it("other cards' entries stay as they are, in their place, untouched", async () => {
    const other = { type: "some-other-card", name: "Another card", description: "Not ours", preview: false, extra: { nested: [1, 2] } };
    const second = { type: "custom:yet-another", name: "Yet another" };
    const mine = [other, second];
    (window as unknown as { customCards: unknown }).customCards = mine;
    vi.resetModules();
    await import("../src/cards");
    const now = list() as unknown[];
    expect(now[0]).toBe(other);
    expect(now[1]).toBe(second);
    expect(other).toEqual({ type: "some-other-card", name: "Another card", description: "Not ours", preview: false, extra: { nested: [1, 2] } });
    expect(second).toEqual({ type: "custom:yet-another", name: "Yet another" });
    expect(ours()).toHaveLength(3);
    vi.resetModules();
    await import("../src/cards");
    expect(ours()).toHaveLength(3);
    expect((list() as unknown[]).filter((entry) => entry === other)).toHaveLength(1);
  });

  it("an entry of ours already in the list is not added again", async () => {
    const present = { type: BOILER, name: "Old name", description: "Old", preview: true };
    (window as unknown as { customCards: unknown }).customCards = [present];
    vi.resetModules();
    await import("../src/cards");
    expect((list() as Entry[]).filter((entry) => entry.type === BOILER)).toHaveLength(1);
    expect(ours()).toHaveLength(3);
  });

  it.each([
    ["a text", "not a list"],
    ["an object", { type: "x" }],
    ["null", null],
    ["a number", 7],
  ])("a customCards that is %s is no reason to throw, and the cards still work", async (_label, odd) => {
    (window as unknown as { customCards: unknown }).customCards = odd;
    vi.resetModules();
    await expect(import("../src/cards")).resolves.toBeDefined();
    const now = list();
    // either the plugin made a list of its own, or it left what it could not use alone
    if (Array.isArray(now)) expect(ours().length).toBe(3);
    else expect(now).toBe(odd);
    const { hass } = plugin();
    expect(drawn(await show(ZONES, {}, hass))).toContain("Living room");
  });

});

// ------------------------------------------------------------------------------------------ what the cards module may be made of

describe("the source of the cards module", () => {
  /** What a source file imports or re-exports from, leaving out what is only types (`import type`, or braces
   * of `type` names alone). */
  async function valueImports(file: string): Promise<string[]> {
    const { readFileSync } = await import("node:fs");
    const body = readFileSync(file, "utf8");
    const found: string[] = [];
    for (const match of body.matchAll(/^\s*(?:import|export)\s+(type\s+)?([^;]*?)\s+from\s+["']([^"']+)["']/gms)) {
      if (match[1] !== undefined) continue;
      const names = match[2] ?? "";
      const braces = names.match(/^\{([^}]*)\}$/)?.[1];
      if (braces !== undefined && braces.split(",").every((one) => one.trim() === "" || /^type\s/.test(one.trim()))) continue;
      found.push(match[3] ?? "");
    }
    for (const match of body.matchAll(/^\s*import\s+["']([^"']+)["']/gm)) found.push(match[1] ?? "");
    return found;
  }

  it("imports neither dashboard.ts nor settings.ts, nor a value of the dashboard's SDK, however deep", async () => {
    const { existsSync } = await import("node:fs");
    const { dirname, join, resolve } = await import("node:path");
    const { fileURLToPath } = await import("node:url");
    const src = resolve(dirname(fileURLToPath(import.meta.url)), "../src");
    const seen = new Set<string>();
    const problems: string[] = [];
    const walk = async (name: string, via: string): Promise<void> => {
      if (seen.has(name)) return;
      seen.add(name);
      const file = join(src, `${name}.ts`);
      if (!existsSync(file)) {
        problems.push(`${via} imports ${name}, which is not a file of src/`);
        return;
      }
      for (const target of await valueImports(file)) {
        if (target.startsWith("@vtherm/dashboard-sdk")) problems.push(`${name}.ts imports a value of ${target}`);
        else if (target.startsWith("./")) {
          const next = target.slice(2).replace(/\.ts$/, "");
          if (next === "dashboard" || next === "settings") problems.push(`${name}.ts imports ${next}.ts`);
          else await walk(next, `${name}.ts`);
        }
      }
    };
    await walk("cards", "the module");
    expect(problems).toEqual([]);
  });
});
