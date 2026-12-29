// @vitest-environment happy-dom
/// <reference types="node" />
// The tab's page "Settings". The page is generic: it draws what the plugin's reading command answers
// and sends what the person typed to the saving command. So the data here is built in the tests, with
// generic names and made-up keys (never the plugin's own settings); the commands' exact answers are
// `settings_api.py`'s.
//
// First the pure parts: the answers read (missing and wrong parts -> `IncompleteSettings`), the kinds of
// field, the numbers typed (decimal comma and point, minus, spaces, "1,000", "1e3", empty, text), the
// drafts, the fields shown by their conditions, what is sent, what was typed and is lost, the texts
// with `**bold**` and pictures. Then the element as the dashboard mounts it, on a hass whose commands
// the tests answer: reading, the whole page sent, success, refusals, `changed`, `bad_page`,
// `unauthorized`, `not_running`, a lost connection, one save at a time, answers that come too late,
// the warning at leaving, markup in every text, labels and errors tied to their inputs, focus, both
// languages, °F, and a guard that the page's source holds no setting of the plugin's.
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import type { Hass } from "@vtherm/dashboard-sdk";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import {
  COMMAND,
  IncompleteSettings,
  SAVE_COMMAND,
  SETTINGS_TAG,
  carryOver,
  choicesOf,
  defineSettings,
  describeValue,
  draftValueOf,
  draftsOf,
  fieldsOf,
  kindOf,
  pageChanged,
  paragraphsOf,
  parseNumber,
  sameDraft,
  saveAnswerOf,
  settingsOf,
  shownFields,
  typedLine,
  typedOf,
  unitOf,
  valuesOf,
  type DraftValue,
  type Drafts,
  type Field,
  type Page,
  type SettingsView,
  type Typed,
} from "../src/settings";
import { translations } from "../src/texts";
import { LANGUAGES, translator, type Language } from "./languages";

const here = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(here, "../..");

// ------------------------------------------------------------------------------------------ the data

type Raw = Record<string, unknown>;

const boolean = (): Raw => ({ boolean: {} });
const number = (unit = "\u00b0C"): Raw => ({ number: { mode: "box", unit_of_measurement: unit } });
const select = (options: unknown[]): Raw => ({ select: { options, mode: "list" } });

/** One setting of an answer, as `settings_api.py` builds it (`key, name, description, value, selector, when,
 * or_when`). */
function field(key: string, selector: Raw, value: unknown, patch: Raw = {}): Raw {
  return { key, name: `Name of ${key}`, description: "", value, selector, ...patch };
}

const PICKS = [
  { value: "p1", label: "First" },
  { value: "p2", label: "Second" },
];
const MARKUP = "<img src=x onerror=alert(1)><b>Bath</b>";

interface Patch {
  revision?: string;
  alpha?: unknown;
  beta?: unknown;
  unit?: string;
  /** A third page, with a tick and a choice. */
  extra?: boolean;
}

/** The pages of an answer: General (a tick), "When" with a section of three numbers, and, with `extra`,
 * a page with a tick and a choice. */
function pages(patch: Patch = {}): Raw[] {
  const unit = patch.unit ?? "\u00b0C";
  const found: Raw[] = [
    {
      id: "general",
      title: "General",
      description: "",
      sections: [{ id: null, name: "", description: "", fields: [field("ticked", boolean(), false)] }],
    },
    {
      id: "when",
      title: "When to heat",
      description: "About this page.",
      sections: [
        {
          id: "cold",
          name: "Cold zone",
          description: "About **this section** only.",
          fields: [
            field("alpha", number(unit), patch.alpha ?? 0.3, { description: "About alpha." }),
            field("beta", number("min"), patch.beta ?? 5),
            field("gamma", number("W"), 100),
          ],
        },
      ],
    },
  ];
  if (patch.extra === true) {
    found.push({
      id: "extra",
      title: "Extra",
      description: "",
      sections: [{ id: null, name: "", description: "", fields: [field("flag", boolean(), true), field("pick", select(PICKS), "p1")] }],
    });
  }
  return found;
}

/** The answer of the reading command. */
function view(patch: Patch = {}): Raw {
  return { revision: patch.revision ?? "r1", unit: patch.unit ?? "\u00b0C", pages: pages(patch) };
}

const parsed = (raw: Raw): SettingsView => settingsOf(raw);

function pageOf(raw: Raw, id: string): Page {
  const found = parsed(raw).pages.find((one) => one.id === id);
  if (found === undefined) throw new Error(`no page ${id}`);
  return found;
}

function fieldOf(raw: Raw, page: string, key: string): Field {
  const found = fieldsOf(pageOf(raw, page)).find((one) => one.key === key);
  if (found === undefined) throw new Error(`no field ${key}`);
  return found;
}

// ------------------------------------------------------------------------------ the answers, parsed

describe("the answer of the reading command", () => {
  it("is read whole: the revision, the unit, the pages with their sections and fields", () => {
    const result = parsed(view({ extra: true }));
    expect(Object.keys(result).sort()).toEqual(["pages", "revision", "unit"]);
    expect(result.revision).toBe("r1");
    expect(result.unit).toBe("°C");
    expect(result.pages.map((one) => one.id)).toEqual(["general", "when", "extra"]);
    const when = result.pages[1];
    expect(when?.title).toBe("When to heat");
    expect(when?.sections[0]?.id).toBe("cold");
    expect(when?.sections[0]?.fields.map((one) => one.key)).toEqual(["alpha", "beta", "gamma"]);
    expect(when?.sections[0]?.fields[2]).toEqual({ key: "gamma", name: "Name of gamma", description: "", value: 100, selector: number("W"), when: [], or_when: [] });
    expect(result.pages[0]?.sections[0]?.id).toBeNull();
  });

  it.each<[string, (raw: Raw) => void]>([
    ["no revision", (raw) => delete raw["revision"]],
    ["a revision that is a number", (raw) => (raw["revision"] = 7)],
    ["no pages", (raw) => delete raw["pages"]],
    ["pages that are an object", (raw) => (raw["pages"] = { 0: {} })],
    ["a page that is a text", (raw) => (raw["pages"] = ["when"])],
    ["a page that is null", (raw) => (raw["pages"] = [null])],
    ["a page with no id", (raw) => delete (raw["pages"] as Raw[])[1]?.["id"]],
    ["a page with a number as its id", (raw) => ((raw["pages"] as Raw[])[1]!["id"] = 4)],
    ["a page with no title", (raw) => delete (raw["pages"] as Raw[])[1]?.["title"]],
    ["a page with no sections", (raw) => delete (raw["pages"] as Raw[])[1]?.["sections"]],
    ["a section that is a list", (raw) => ((raw["pages"] as Raw[])[1]!["sections"] = [[]])],
    ["a section id that is a number", (raw) => (((raw["pages"] as Raw[])[1]!["sections"] as Raw[])[0]!["id"] = 3)],
    ["a section with no fields", (raw) => delete ((raw["pages"] as Raw[])[1]!["sections"] as Raw[])[0]?.["fields"]],
    ["a field with no key", (raw) => delete (fieldList(raw)[0] as Raw)["key"]],
    ["a field whose key is a number", (raw) => ((fieldList(raw)[0] as Raw)["key"] = 1)],
    ["a field with no name", (raw) => delete (fieldList(raw)[0] as Raw)["name"]],
    ["a field with no selector", (raw) => delete (fieldList(raw)[0] as Raw)["selector"]],
    ["a field whose selector is a list", (raw) => ((fieldList(raw)[0] as Raw)["selector"] = [])],
    [
      "a field that is a number",
      (raw) => {
        fieldList(raw)[0] = 5 as unknown as Raw;
      },
    ],
  ])("%s: IncompleteSettings, not a guess", (_name, damage) => {
    const raw = view();
    damage(raw);
    expect(() => settingsOf(raw)).toThrow(IncompleteSettings);
  });

  it.each([null, undefined, [], "text", 5, true])("the answer %j itself is unreadable", (answer) => {
    expect(() => settingsOf(answer)).toThrow(IncompleteSettings);
  });

  it("says which part was missing", () => {
    const raw = view();
    delete raw["revision"];
    expect(() => settingsOf(raw)).toThrow(/revision/);
  });

  it("a missing unit, description or name of a section is empty, not an error", () => {
    const raw = view();
    delete raw["unit"];
    const section = ((raw["pages"] as Raw[])[1]!["sections"] as Raw[])[0] as Raw;
    delete section["name"];
    delete section["description"];
    delete (section["fields"] as Raw[])[0]!["description"];
    const result = parsed(raw);
    expect(result.unit).toBe("");
    expect(result.pages[1]?.sections[0]?.name).toBe("");
    expect(result.pages[1]?.sections[0]?.fields[0]?.description).toBe("");
  });

  it("a value that is missing is null", () => {
    const raw = view();
    delete (fieldList(raw)[0] as Raw)["value"];
    expect(fieldsOf(pageOf(raw, "when"))[0]?.value).toBeNull();
  });
});

function fieldList(raw: Raw): Raw[] {
  return (((raw["pages"] as Raw[])[1]!["sections"] as Raw[])[0] as Raw)["fields"] as Raw[];
}

describe("the answer of the saving command", () => {
  it("saved: the view comes with it", () => {
    expect(saveAnswerOf({ saved: true, view: { a: 1 } })).toEqual({ saved: true, view: { a: 1 } });
  });

  it("not saved: the errors by field", () => {
    expect(saveAnswerOf({ saved: false, errors: { alpha: "Too high" } })).toEqual({ saved: false, errors: { alpha: "Too high" } });
  });

  it.each<[string, unknown]>([
    ["nothing", undefined],
    ["null", null],
    ["a text", "saved"],
    ["no saved", {}],
    ["saved as a text", { saved: "true" }],
    ["saved as 1", { saved: 1 }],
    ["refused without errors", { saved: false }],
    ["refused with errors that are a list", { saved: false, errors: ["x"] }],
    ["refused with errors that are a text", { saved: false, errors: "x" }],
  ])("%s is unreadable, never taken for a save", (_name, answer) => {
    expect(() => saveAnswerOf(answer)).toThrow(IncompleteSettings);
  });
});

describe("the conditions of a field (`when`)", () => {
  const whenOf = (when: unknown): Field["when"] => {
    const raw = view();
    Object.assign(fieldList(raw)[1] as Raw, { when });
    return fieldsOf(pageOf(raw, "when"))[1]!.when;
  };

  it("a list of fields and the values they must hold", () => {
    const when = [
      { field: "alpha", value: 0.3 },
      { field: "gamma", value: false },
    ];
    expect(whenOf(when)).toEqual(when);
  });

  it.each<[string, unknown]>([
    ["missing", undefined],
    ["null", null],
    ["a text", "alpha"],
    ["an object", { alpha: "x" }],
    ["a list of texts", ["alpha"]],
    ["a list with null", [null]],
    ["a pair with no field", [{ value: "x" }]],
    ["a pair whose field is a number", [{ field: 1, value: "x" }]],
    ["a pair with no value", [{ field: "alpha" }]],
    ["a pair whose value is null", [{ field: "alpha", value: null }]],
    ["a pair whose value is an object", [{ field: "alpha", value: { x: 1 } }]],
    ["a pair whose value is a list", [{ field: "alpha", value: ["x"] }]],
    ["one good pair and one bad", [{ field: "alpha", value: "x" }, 5]],
  ])("%s: none, so the field is shown", (_name, when) => {
    expect(whenOf(when)).toEqual([]);
  });
});

// -------------------------------------------------------------------------------------- the kinds

describe("the kind of a field, from its selector", () => {
  const kind = (selector: Raw): string => kindOf({ key: "k", name: "K", description: "", value: null, selector, when: [], or_when: [] });

  it("boolean, number, one choice", () => {
    expect(kind(boolean())).toBe("boolean");
    expect(kind(number())).toBe("number");
    expect(kind(select(["a", "b"]))).toBe("choice");
    expect(kind(select([{ value: "a", label: "A" }]))).toBe("choice");
  });

  it.each<[string, Raw]>([
    ["no selector at all", {}],
    ["two selectors", { boolean: {}, number: {} }],
    ["a selector the page cannot draw", { entity: { domain: "climate" } }],
    ["a time", { time: {} }],
    ["a select of many choices", { select: { options: ["a", "b"], multiple: true } }],
    ["a select without options", { select: {} }],
    ["a select whose options are a text", { select: { options: "a" } }],
    ["a select with an option that is a number", { select: { options: ["a", 3] } }],
    ["a select with an option with no value", { select: { options: [{ label: "A" }] } }],
    ["a select with an option that is null", { select: { options: [null] } }],
    ["a select that is null", { select: null }],
  ])("%s is unsupported", (_name, selector) => {
    expect(kind(selector)).toBe("unsupported");
  });

  it("the options of a select: texts, or value and label; a label that is missing is the value", () => {
    const one = { key: "k", name: "K", description: "", value: null, when: [], or_when: [], selector: select(["a", { value: "b", label: "B" }, { value: "c" }, { value: "d", label: "" }]) };
    expect(choicesOf(one)).toEqual([
      { value: "a", label: "a" },
      { value: "b", label: "B" },
      { value: "c", label: "c" },
      { value: "d", label: "d" },
    ]);
  });

  it("the unit of a number, or none", () => {
    const base = { key: "k", name: "K", description: "", value: null, when: [], or_when: [] };
    expect(unitOf({ ...base, selector: number("°F") })).toBe("°F");
    expect(unitOf({ ...base, selector: number("") })).toBe("");
    expect(unitOf({ ...base, selector: { number: { unit_of_measurement: 5 } } })).toBe("");
    expect(unitOf({ ...base, selector: { number: null } })).toBe("");
    expect(unitOf({ ...base, selector: boolean() })).toBe("");
  });
});

// -------------------------------------------------------------------------------------- numbers

describe("a number as it is typed", () => {
  const value = (text: string): number | string => {
    const result = parseNumber(text);
    return result.kind === "value" ? result.value : result.kind;
  };

  it.each<[string, number]>([
    ["0", 0],
    ["0,3", 0.3],
    ["0.3", 0.3],
    ["21", 21],
    ["21,5", 21.5],
    ["-1,5", -1.5],
    ["-1.5", -1.5],
    ["−1,5", -1.5], // the true minus sign of the keyboards of some languages
    ["+2", 2],
    [" 21 ", 21],
    ["  0,3", 0.3],
    ["0,3  ", 0.3],
    [" 21,5 ", 21.5], // spaces that do not break
    [",5", 0.5],
    [".5", 0.5],
    ["007", 7],
    ["0,05", 0.05],
    // One mark and three digits is ambiguous only after a whole part other than 0: below that it is a decimal.
    ["0,125", 0.125],
    ["0.125", 0.125],
    ["-0.125", -0.125],
    ["-0,125", -0.125],
    ["0,000", 0],
    // Two, four or more digits after the mark are never a thousands group.
    ["1,50", 1.5],
    ["1.50", 1.5],
    ["12,5", 12.5],
    ["1,5000", 1.5],
    ["1,2345", 1.2345],
    ["1,05", 1.05],
    // The Arabic decimal mark, with Latin digits.
    ["0٫3", 0.3],
    ["1٫5", 1.5],
    ["-1٫5", -1.5],
    ["٫5", 0.5],
    ["0٫125", 0.125],
  ])("%j is %d", (text, expected) => {
    expect(value(text)).toBe(expected);
  });

  it.each(["1,500", "1.500", "12,000", "12.000", "1,000", "1.000", "100,500", "9,999", "-1,500", "+1.500", "−1,500", " 1,500 "])(
    "%j is ambiguous (a thousand, or one and a half?): refused, never read as either",
    (text) => {
      expect(parseNumber(text)).toEqual({ kind: "ambiguous" });
    },
  );

  it("an ambiguous number is neither of the two numbers it might be", () => {
    const result = parseNumber("1,500");
    expect(result.kind).toBe("ambiguous");
    expect(result).not.toHaveProperty("value");
  });

  it("the same number written without the mark, or with the other digits, is fine", () => {
    expect(value("1500")).toBe(1500);
    expect(value("1,5")).toBe(1.5);
    expect(value("1.5")).toBe(1.5);
    expect(value("1500,5")).toBe(1500.5);
  });

  it.each(["1,500,000", "1.500.000", "1,500.5", "1.500,5", "1,500 °C", "1 500", "1,50x"])("%j is still not a number, never 'ambiguous'", (text) => {
    expect(parseNumber(text)).toEqual({ kind: "invalid" });
  });

  it("minus zero is zero, not a negative zero", () => {
    for (const text of ["-0", "−0", "-0,0"]) {
      const result = parseNumber(text);
      expect(result.kind).toBe("value");
      expect(Object.is(result.kind === "value" ? result.value : NaN, 0), text).toBe(true);
    }
  });

  it.each(["", " ", "   ", "\t", " "])("%j is empty", (text) => {
    expect(parseNumber(text)).toEqual({ kind: "empty" });
  });

  it.each([
    "abc",
    "x",
    "1e3",
    "1E3",
    "1e-3",
    "1 000",
    "1 0,5",
    "1,2,3",
    "1.2.3",
    "1,2.3",
    "1٫2٫3", // the Arabic mark is one mark like the others
    "1٫2,3",
    "1٫",
    "٫",
    "5.",
    "5,",
    "--1",
    "+-1",
    "-",
    "+",
    "−",
    ",",
    ".",
    "- 1",
    "0x10",
    "1_0",
    "NaN",
    "nan",
    "Infinity",
    "-Infinity",
    "∞",
    "1,5 °C",
    "1,5 min",
    "1/2",
    "(1)",
    "١٢", // Arabic-Indic digits
    "１２", // full-width digits
    "<b>1</b>",
    "1;2",
    "0,3\n0,4",
  ])("%j is not a number and is never sent", (text) => {
    expect(parseNumber(text)).toEqual({ kind: "invalid" });
  });

  it("a number too large to be finite is not a number", () => {
    expect(parseNumber(`1${"0".repeat(400)}`)).toEqual({ kind: "invalid" });
  });
});

// -------------------------------------------------------------------------------------- the drafts

describe("what a field starts from", () => {
  const f = (selector: Raw, value: unknown): Field => ({ key: "k", name: "K", description: "", value, selector, when: [], or_when: [] });

  it("a number as the language writes it: the comma in Polish, the point in English, no grouping", () => {
    expect(draftValueOf(f(number(), 0.3), "pl")).toBe("0,3");
    expect(draftValueOf(f(number(), 0.3), "en")).toBe("0.3");
    expect(draftValueOf(f(number(), 1500), "en")).toBe("1500");
    expect(draftValueOf(f(number(), -0.5), "pl")).toBe("-0,5");
    expect(draftValueOf(f(number(), 0.05), "pl")).toBe("0,05");
  });

  it("a minus zero is written without the minus", () => {
    expect(draftValueOf(f(number(), -0), "en")).toBe("0");
  });

  it.each(["ar-EG", "ar-SA", "ar", "fa", "fa-IR", "bn", "mr", "ne", "my", "ckb"])(
    "in %s the draft is written with Latin digits, so that what the page wrote it can read back",
    (language) => {
      for (const n of [0, 0.05, 0.3, 1.5, 12.25, 21, 1500, -0.9, 100.5]) {
        const text = String(draftValueOf(f(number(), n), language));
        expect(text, `${n} in ${language}`).toMatch(/^-?[0-9]+(?:[.,٫][0-9]+)?$/);
        const back = parseNumber(text);
        expect(back.kind === "value" ? back.value : back.kind, `${n} in ${language}: ${text}`).toBe(n);
      }
    },
  );

  it("a draft with a thousand-like fraction is never written so that it reads back ambiguous", () => {
    // 1.5 and 0.125 have no whole thousand, but 1500 must not become "1,500" in any language
    for (const language of ["en", "pl", "de", "fr", "ar-EG", "fa"]) {
      expect(parseNumber(String(draftValueOf(f(number(), 1500), language))), language).toEqual({ kind: "value", value: 1500 });
      expect(parseNumber(String(draftValueOf(f(number(), 1.5), language))), language).toEqual({ kind: "value", value: 1.5 });
    }
  });

  it.each<[string, unknown]>([
    ["null", null],
    ["NaN", Number.NaN],
    ["infinity", Number.POSITIVE_INFINITY],
    ["a text", "0,3"],
    ["a bool", true],
    ["a list", [1]],
  ])("a number field holding %s starts empty", (_name, value) => {
    expect(draftValueOf(f(number(), value), "en")).toBe("");
  });

  it("a number written and read back is the same number, in both languages", () => {
    for (const language of ["en", "pl"]) {
      for (const n of [0, 0.05, 0.3, 0.36, 1.5, 2, 21, 100, 0.000001, -0.9]) {
        const text = draftValueOf(f(number(), n), language);
        const back = parseNumber(String(text));
        expect(back.kind === "value" ? back.value : NaN, `${n} in ${language}`).toBe(n);
      }
    }
  });

  it("a tick is a boolean, and only true is a tick", () => {
    expect(draftValueOf(f(boolean(), true), "en")).toBe(true);
    expect(draftValueOf(f(boolean(), false), "en")).toBe(false);
    expect(draftValueOf(f(boolean(), "true"), "en")).toBe(false);
    expect(draftValueOf(f(boolean(), 1), "en")).toBe(false);
    expect(draftValueOf(f(boolean(), null), "en")).toBe(false);
  });

  it("a choice is its value, or empty", () => {
    expect(draftValueOf(f(select(["a", "b"]), "b"), "en")).toBe("b");
    expect(draftValueOf(f(select(["a", "b"]), 3), "en")).toBe("");
  });

  it("a field the page cannot draw has no draft", () => {
    expect(draftValueOf(f({ entity: {} }, "x"), "en")).toBeUndefined();
  });

  it("the drafts of an answer are by page and key; unsupported ones are not among them", () => {
    const raw = view({ extra: true });
    ((raw["pages"] as Raw[])[1]!["sections"] as Raw[])[0]!["fields"] = [...fieldList(raw), field("odd", { entity: {} }, "x")];
    const drafts = draftsOf(parsed(raw), "pl");
    expect(Object.keys(drafts)).toEqual(["general", "when", "extra"]);
    expect(drafts["general"]).toEqual({ ticked: false });
    expect(drafts["when"]).toEqual({ alpha: "0,3", beta: "5", gamma: "100" });
    expect(drafts["extra"]).toEqual({ flag: true, pick: "p1" });
  });
});

describe("the same draft", () => {
  const num = fieldOf(view(), "when", "alpha");

  it("numbers by what they read as: the comma and the point, spaces, a plus", () => {
    expect(sameDraft(num, "0,3", "0.3")).toBe(true);
    expect(sameDraft(num, " 0.30 ", "0,3")).toBe(true);
    expect(sameDraft(num, "+0,3", "0,3")).toBe(true);
    expect(sameDraft(num, "0,3", "0,4")).toBe(false);
  });

  it("an empty one is the same as an empty one, not as a number", () => {
    expect(sameDraft(num, "", "  ")).toBe(true);
    expect(sameDraft(num, "", "0")).toBe(false);
  });

  it("a text that is no number is the same only as the same text (trimmed)", () => {
    expect(sameDraft(num, "abc", "abc ")).toBe(true);
    expect(sameDraft(num, "abc", "abd")).toBe(false);
    expect(sameDraft(num, "abc", "")).toBe(false);
    expect(sameDraft(num, "abc", "0")).toBe(false);
  });

  it("a tick against a text is never the same", () => {
    expect(sameDraft(num, true, "1")).toBe(false);
    expect(sameDraft(num, true, true)).toBe(true);
  });
});

// ----------------------------------------------------------------------- the fields that stand on a page

const WAYS = [
  { value: "by_a", label: "By A" },
  { value: "by_b", label: "By B" },
];
const LIMITS = [
  { value: "auto", label: "Automatic" },
  { value: "value", label: "A value" },
];
const is = (name: string, value: unknown): Raw => ({ field: name, value });

interface Zone {
  way?: unknown;
  may?: unknown;
  by?: unknown;
}

/** The fields of one zone, as a page of zones sends them: each key is the zone's own. */
function zoneFields(zone: string, { way = null, may = true, by = "auto" }: Zone = {}): Raw[] {
  return [
    field(`${zone}.way`, select(WAYS), way),
    field(`${zone}.may`, boolean(), may),
    field(`${zone}.by`, select(LIMITS), by),
    field(`${zone}.own_a`, number(), 0.5, { when: [is(`${zone}.way`, "by_a"), is(`${zone}.by`, "value")] }),
    field(`${zone}.own_b`, number("%"), 20, { when: [is(`${zone}.way`, "by_b"), is(`${zone}.by`, "value")] }),
    field(`${zone}.keep`, select(["while", "never"]), "while", { when: [is(`${zone}.may`, false)] }),
  ];
}

/** A page of one zone with the fields and the conditions the plugin sends for it. */
function powerView(zone: { way?: string; may?: boolean; start?: string | null } = {}): Raw {
  const z = (name: string) => `one.${name}`;
  const warm = is(z("way"), "temperature");
  const power = is(z("way"), "percent");
  const fields = [
    field(z("way"), select(["temperature", "percent"]), zone.way ?? "percent"),
    field(z("may_call"), boolean(), zone.may ?? true, { when: [warm] }),
    field(z("limit_by"), select(LIMITS), "auto", { when: [warm] }),
    field(z("own_k"), number(), 0.5, { when: [warm, is(z("limit_by"), "value")] }),
    field(z("start_by"), select(["together", "alone_from", "helps"]), zone.start ?? null, { when: [power] }),
    field(z("own_w"), number("W"), 800, { when: [power, is(z("start_by"), "alone_from")] }),
    field(z("keep"), select(["while", "never"]), "while", { when: [warm, is(z("may_call"), false)], or_when: [power, is(z("start_by"), "helps")] }),
  ];
  return { ...view(), pages: [{ id: "zones", title: "Zones", description: "", sections: [{ id: "one", name: "One", description: "", fields }] }] };
}

const powerPage = (zone: Parameters<typeof powerView>[0] = {}): Page => pageOf(powerView(zone), "zones");

const zonesPage = (first: Zone = {}, second: Zone = {}): Raw => ({
  id: "zones",
  title: "Zones",
  description: "",
  sections: [
    { id: "one", name: "First zone", description: "", fields: zoneFields("one", first) },
    { id: "two", name: "Second zone", description: "", fields: zoneFields("two", second) },
  ],
});

const zonesView = (first: Zone = {}, second: Zone = {}): Raw => ({ ...view(), pages: [zonesPage(first, second)] });

const onlyZone = (first: Zone = {}, second: Zone = {}): Page => pageOf(zonesView(first, second), "zones");

const keysOf = (page: Page, draft: Record<string, DraftValue>, zone = "one"): string[] =>
  shownFields(page, draft)
    .map((one) => one.key)
    .filter((key) => key.startsWith(`${zone}.`))
    .map((key) => key.slice(zone.length + 1));

describe("only the fields whose choices fit stand on the page", () => {
  it("a way nobody has chosen shows no limit of its own", () => {
    expect(keysOf(onlyZone(), {})).toEqual(["way", "may", "by"]);
    expect(keysOf(onlyZone({ by: "value" }), {})).toEqual(["way", "may", "by"]);
  });

  it("the way and the kind of limit pick the field; both conditions must hold", () => {
    const page = onlyZone({ way: "by_a" });
    expect(keysOf(page, {})).toEqual(["way", "may", "by"]);
    expect(keysOf(page, { "one.by": "value" })).toEqual(["way", "may", "by", "own_a"]);
    expect(keysOf(page, { "one.by": "value", "one.way": "by_b" })).toEqual(["way", "may", "by", "own_b"]);
    expect(keysOf(page, { "one.by": "value", "one.way": "" })).toEqual(["way", "may", "by"]);
  });

  it("\"may call alone\" off shows what follows from it, and on again takes it away", () => {
    const page = onlyZone({ way: "by_a" });
    expect(keysOf(page, { "one.may": false })).toContain("keep");
    expect(keysOf(page, { "one.may": true })).not.toContain("keep");
    expect(keysOf(onlyZone({ may: false }), {})).toContain("keep");
  });

  it("two zones do not touch each other", () => {
    const page = onlyZone({ way: "by_a", by: "value" }, { way: "by_b" });
    expect(keysOf(page, {}, "one")).toContain("own_a");
    expect(keysOf(page, {}, "two")).toEqual(["way", "may", "by"]);
    expect(keysOf(page, { "two.by": "value" }, "two")).toEqual(["way", "may", "by", "own_b"]);
    expect(keysOf(page, { "two.by": "value" }, "one")).toContain("own_a");
  });

  it("a zone by power: what it does for the start picks the field, and what follows from a zone that only helps", () => {
    const page = powerPage({ way: "percent", start: "together" });
    expect(keysOf(page, {})).toEqual(["way", "start_by"]);
    expect(keysOf(page, { "one.start_by": "alone_from" })).toEqual(["way", "start_by", "own_w"]);
    expect(keysOf(page, { "one.start_by": "helps" })).toEqual(["way", "start_by", "keep"]);
    // the other way: its own fields, whatever is chosen or stored of this one
    expect(keysOf(page, { "one.start_by": "alone_from", "one.way": "temperature" })).toEqual(["way", "may_call", "limit_by"]);
    expect(keysOf(page, { "one.start_by": "helps", "one.way": "temperature" })).toEqual(["way", "may_call", "limit_by"]);
    expect(keysOf(powerPage({ way: "percent", start: "alone_from" }), {})).toEqual(["way", "start_by", "own_w"]);
    // watts that are not on the page are not sent, whole ones that are go as a number
    expect(valuesOf(page, {}).values).toEqual({ "one.way": "percent", "one.start_by": "together" });
    expect(valuesOf(page, { "one.start_by": "alone_from", "one.own_w": "600" }).values).toEqual({ "one.way": "percent", "one.start_by": "alone_from", "one.own_w": 600 });
  });

  it("a field with two cases stands on the page in either of them, once, and in no other", () => {
    const at = (way: string, may: boolean, start: string | null) => keysOf(powerPage({ way, may, start }), {}).filter((key) => key === "keep");
    expect(at("temperature", false, null)).toEqual(["keep"]);
    expect(at("percent", true, "helps")).toEqual(["keep"]);
    // the half of one case and the half of the other are no case
    expect(at("temperature", true, "helps")).toEqual([]);
    expect(at("percent", false, "together")).toEqual([]);
    expect(at("percent", false, null)).toEqual([]);
    expect(at("temperature", false, "helps")).toEqual(["keep"]);
    expect(valuesOf(powerPage({ way: "percent", start: "helps" }), {}).values).toHaveProperty(["one.keep"], "while");
    expect(valuesOf(powerPage({ way: "percent", start: "together", may: false }), {}).values).not.toHaveProperty(["one.keep"]);
  });

  it.each<[string, unknown]>([
    ["missing", undefined],
    ["null", null],
    ["empty", []],
    ["a text", "alpha"],
    ["a list of a text", ["alpha"]],
    ["a pair without a field", [{ value: 1 }]],
    ["a pair whose value is a list", [{ field: "alpha", value: [1] }]],
  ])("an `or_when` that is %s is no other case: `when` alone decides", (_name, other) => {
    const raw = view();
    Object.assign(fieldList(raw)[1] as Raw, { when: [is("alpha", "1")], or_when: other });
    const page = pageOf(raw, "when");
    expect(fieldsOf(page)[1]?.or_when).toEqual([]);
    expect(shownFields(page, { alpha: "1" }).map((one) => one.key)).toEqual(["alpha", "beta", "gamma"]);
    expect(shownFields(page, { alpha: "2" }).map((one) => one.key)).toEqual(["alpha", "gamma"]);
  });

  it("without a condition the field is shown, whatever its `or_when` says", () => {
    const raw = view();
    Object.assign(fieldList(raw)[1] as Raw, { when: [], or_when: [is("alpha", "never")] });
    expect(shownFields(pageOf(raw, "when"), {}).map((one) => one.key)).toContain("beta");
  });

  it("a zone stored as one way whose thermostat offers only the other keeps its way until it is changed", () => {
    const raw = zonesView({ way: "by_b", by: "value" });
    Object.assign((((raw["pages"] as Raw[])[0]!["sections"] as Raw[])[0]!["fields"] as Raw[])[0] as Raw, { selector: select([WAYS[0]]) });
    const page = pageOf(raw, "zones");
    expect(keysOf(page, {})).toContain("own_b");
    expect(valuesOf(page, {}).values["one.way"]).toBe("by_b");
  });

  it("a `when` that names no field of the page hides the field", () => {
    const raw = view();
    Object.assign(fieldList(raw)[1] as Raw, { when: [is("nowhere", "x")] });
    expect(shownFields(pageOf(raw, "when"), {}).map((one) => one.key)).toEqual(["alpha", "gamma"]);
  });

  it("a malformed `when` leaves the field shown", () => {
    const raw = view();
    Object.assign(fieldList(raw)[1] as Raw, { when: "alpha" });
    expect(shownFields(pageOf(raw, "when"), {}).map((one) => one.key)).toEqual(["alpha", "beta", "gamma"]);
  });
});

// -------------------------------------------------------------------------------------- what is sent

describe("the values of a page for the saving command", () => {
  const raw = view({ extra: true });
  const when = pageOf(raw, "when");
  const extra = pageOf(raw, "extra");

  it("numbers are sent as numbers, however they were typed", () => {
    const { values, problems } = valuesOf(when, { alpha: " −0,45 ", beta: "12.5", gamma: "3" });
    expect(values).toEqual({ alpha: -0.45, beta: 12.5, gamma: 3 });
    expect(problems).toEqual({});
  });

  it("an ambiguous number (one mark, three digits) is a problem of its own: named, nothing sent for it, the other fields untouched", () => {
    for (const bad of ["1,500", "1.500", "12,000"]) {
      const { values, problems } = valuesOf(when, { alpha: bad, beta: "5", gamma: "7" });
      expect(Object.keys(problems), bad).toEqual(["alpha"]);
      expect(problems["alpha"], bad).not.toBe("not_a_number");
      expect(problems["alpha"], bad).not.toBe("empty");
      expect(values, bad).not.toHaveProperty("alpha");
      expect(values["beta"], bad).toBe(5);
    }
    // the unambiguous neighbours go through
    expect(valuesOf(when, { alpha: "1,50", beta: "0,125", gamma: "7" })).toEqual({ values: { alpha: 1.5, beta: 0.125, gamma: 7 }, problems: {} });
  });

  it("a text, an exponent, a thousand mark: no value, the field named, nothing sent for it", () => {
    for (const bad of ["abc", "1e3", "1 000", "12 °C", "NaN", "Infinity"]) {
      const { values, problems } = valuesOf(when, { alpha: bad, beta: "5", gamma: "7" });
      expect(problems, bad).toEqual({ alpha: "not_a_number" });
      expect(values, bad).not.toHaveProperty("alpha");
      expect(values["beta"], bad).toBe(5);
    }
  });

  it("an empty number is named and nothing is sent for it", () => {
    const { values, problems } = valuesOf(when, { alpha: "", beta: "  ", gamma: "" });
    expect(problems).toEqual({ alpha: "empty", beta: "empty", gamma: "empty" });
    expect(values).toEqual({});
  });

  it("a field with no draft is sent as the answer holds it", () => {
    const { values } = valuesOf(when, {});
    expect(values).toEqual({ alpha: 0.3, beta: 5, gamma: 100 });
  });

  it("a choice that is empty is named; a field the page cannot draw is never sent", () => {
    const odd = settingsOf({
      ...view(),
      pages: [
        {
          id: "p",
          title: "P",
          description: "",
          sections: [{ id: null, name: "", description: "", fields: [field("pick", select(["a", "b"]), "a"), field("odd", { entity: {} }, "x"), field("mixed", { boolean: {}, number: {} }, 1)] }],
        },
      ],
    }).pages[0] as Page;
    expect(valuesOf(odd, { pick: "b" })).toEqual({ values: { pick: "b" }, problems: {} });
    expect(valuesOf(odd, { pick: "" })).toEqual({ values: {}, problems: { pick: "empty" } });
  });

  it("a draft of the wrong kind is not a number: a text in place of a tick is a tick off", () => {
    const { values, problems } = valuesOf(extra, { flag: "yes" as unknown as DraftValue });
    expect(values).toEqual({ flag: false, pick: "p1" });
    expect(problems).toEqual({});
    const numeric = valuesOf(when, { alpha: true as unknown as DraftValue, beta: 5 as unknown as DraftValue, gamma: "1" });
    expect(numeric.problems).toEqual({ alpha: "empty", beta: "empty" });
  });

  it("a choice nobody has made is not sent and is no problem", () => {
    const page = onlyZone();
    const { values, problems } = valuesOf(page, { "one.way": "" });
    expect(problems).toEqual({});
    expect(values).not.toHaveProperty(["one.way"]);
    expect(values).not.toHaveProperty(["two.way"]);
    expect(values["one.may"]).toBe(true);
    expect(valuesOf(page, { "one.way": "by_a" }).values["one.way"]).toBe("by_a");
  });

  it("only the fields that stand on the page are sent: a number typed into a field now hidden is not", () => {
    const page = onlyZone({ way: "by_a", by: "value" });
    expect(valuesOf(page, { "one.own_a": "0,7" }).values["one.own_a"]).toBe(0.7);
    const hidden = valuesOf(page, { "one.own_a": "nonsense", "one.by": "auto" });
    expect(hidden.values).not.toHaveProperty(["one.own_a"]);
    expect(hidden.problems).toEqual({});
  });

  it("a page saved with a pump stored sends neither the pump nor a choice between pump and minutes", () => {
    const raw = view();
    fieldList(raw).push(field("pump", { entity: {} }, "binary_sensor.sample_pump"));
    expect(Object.keys(valuesOf(pageOf(raw, "when"), {}).values).sort()).toEqual(["alpha", "beta", "gamma"]);
  });
});

// ----------------------------------------------------------------- what was typed, kept and lost

describe("what was typed", () => {
  const whole = parsed(view({ extra: true }));
  const baseline = draftsOf(whole, "en");
  const edited = (patch: Drafts): Drafts => Object.fromEntries(Object.entries(baseline).map(([id, mine]) => [id, { ...mine, ...(patch[id] ?? {}) }]));

  it("nothing typed: nothing is listed, no page changed", () => {
    expect(typedOf(whole, baseline, baseline)).toEqual([]);
    for (const page of whole.pages) expect(pageChanged(page, baseline, baseline)).toBe(false);
  });

  it("typed values are listed with their page and field; 0.30 over 0,3 is no change", () => {
    const drafts = edited({ when: { alpha: "0.30", beta: "6" }, extra: { pick: "p2" } });
    const typed = typedOf(whole, drafts, baseline);
    expect(typed.map((one) => [one.page, one.field.key, one.pageTitle])).toEqual([
      ["when", "beta", "When to heat"],
      ["extra", "pick", "Extra"],
    ]);
  });

  it("a page changes only by its own typed values", () => {
    const drafts = edited({ when: { beta: "6" } });
    expect(pageChanged(whole.pages[1] as Page, drafts, baseline)).toBe(true);
    expect(pageChanged(whole.pages[2] as Page, drafts, baseline)).toBe(false);
  });

  it("an ambiguous number typed over a value is a change (the page is not quietly left as it was), also from one to another", () => {
    const drafts = edited({ when: { alpha: "1,500" } });
    expect(typedOf(whole, drafts, baseline).map((one) => one.field.key)).toEqual(["alpha"]);
    expect(pageChanged(whole.pages[1] as Page, drafts, baseline)).toBe(true);
    const field = fieldOf(view(), "when", "alpha");
    expect(sameDraft(field, "1,500", "2,500")).toBe(false);
    expect(sameDraft(field, "1,500", "1,500")).toBe(true);
    expect(sameDraft(field, "1,500", "1500")).toBe(false);
  });

  it("a number typed into a field that is hidden now is no change and is not listed", () => {
    const zones = parsed(zonesView({ way: "by_a", by: "value" }));
    const before = draftsOf(zones, "en");
    const typed: Drafts = { zones: { ...before["zones"], "one.own_a": "0,7" } };
    expect(typedOf(zones, typed, before).map((one) => one.field.key)).toEqual(["one.own_a"]);
    const hidden: Drafts = { zones: { ...typed["zones"], "one.by": "auto" } };
    expect(typedOf(zones, hidden, before).map((one) => one.field.key)).toEqual(["one.by"]);
    const back: Drafts = { zones: { ...typed["zones"], "one.may": true } };
    expect(typedOf(zones, back, before).map((one) => one.field.key)).toEqual(["one.own_a"]);
    expect(pageChanged(zones.pages[0] as Page, { zones: { ...before["zones"], "one.own_b": "9" } }, before)).toBe(false);
  });

  it("a field the page cannot draw is never typed", () => {
    const raw = view();
    fieldList(raw).push(field("odd", { entity: {} }, "x"));
    const one = parsed(raw);
    const drafts = { ...draftsOf(one, "en"), when: { alpha: "0,3", beta: "5", gamma: "100", odd: "changed" } };
    expect(typedOf(one, drafts, draftsOf(one, "en"))).toEqual([]);
  });

  it("a new answer with what was typed laid over it", () => {
    const typed = typedOf(whole, edited({ when: { alpha: "0,9" }, extra: { flag: false } }), baseline);
    const next = parsed(view({ extra: true, revision: "r2", alpha: 0.4 }));
    const { drafts, baseline: base, lost } = carryOver(next, typed, "en");
    expect(lost).toEqual([]);
    expect(drafts["when"]).toEqual({ alpha: "0,9", beta: "5", gamma: "100" });
    expect(base["when"]).toEqual({ alpha: "0.4", beta: "5", gamma: "100" });
    expect(drafts["extra"]?.["flag"]).toBe(false);
  });

  it("a new answer in another unit of temperature: what was typed in a temperature field is not carried, and is listed as lost; the rest is carried", () => {
    const typed = typedOf(whole, edited({ when: { alpha: "0,9", beta: "6" }, extra: { flag: false } }), baseline);
    const next = parsed(view({ extra: true, revision: "r2", unit: "\u00b0F", alpha: 0.54 }));
    const result = carryOver(next, typed, "en", "\u00b0C");
    expect(result.drafts["when"]?.["alpha"]).toBe("0.54");
    expect(result.drafts["when"]?.["beta"]).toBe("6");
    expect(result.drafts["extra"]?.["flag"]).toBe(false);
    expect(result.lost.map((one) => [one.page, one.field.key, one.value])).toEqual([["when", "alpha", "0,9"]]);
  });

  it("the same unit, or no unit before (the first read): everything typed is carried, nothing is lost", () => {
    const typed = typedOf(whole, edited({ when: { alpha: "0,9", beta: "6" } }), baseline);
    const same = parsed(view({ extra: true, revision: "r2" }));
    for (const before of ["\u00b0C", undefined]) {
      const result = carryOver(same, typed, "en", before);
      expect(result.drafts["when"]).toEqual({ alpha: "0,9", beta: "6", gamma: "100" });
      expect(result.lost).toEqual([]);
    }
    expect(carryOver(same, typed, "en").lost).toEqual([]);
  });

  it("a new unit with nothing typed loses nothing", () => {
    const next = parsed(view({ revision: "r2", unit: "\u00b0F" }));
    expect(carryOver(next, [], "en", "\u00b0C").lost).toEqual([]);
  });

  it("what was typed in a setting that is not in the new answer is listed as lost, never dropped", () => {
    const typed = typedOf(whole, edited({ extra: { flag: false, pick: "p2" }, when: { beta: "9" } }), baseline);
    const fewer = parsed(view());
    const { drafts, lost } = carryOver(fewer, typed, "en");
    expect(lost.map((one) => one.field.key)).toEqual(["flag", "pick"]);
    expect(drafts["when"]?.["beta"]).toBe("9");
    expect(drafts).not.toHaveProperty("extra");
  });

  it("a typed value of another kind than the field now has is listed as lost, not forced", () => {
    const typed: Typed[] = [{ page: "when", pageTitle: "When to heat", section: "", field: fieldOf(view(), "when", "alpha"), value: true }];
    const { drafts, lost } = carryOver(parsed(view()), typed, "en");
    expect(lost).toHaveLength(1);
    expect(drafts["when"]?.["alpha"]).toBe("0.3");
  });

  it("the words of a typed value: a number as typed, a choice by its label, a tick on or off, the empty as a word", () => {
    const t = translator("en");
    const pl = translator("pl");
    expect(describeValue(fieldOf(view(), "when", "alpha"), " 0,9 ", t)).toBe("0,9");
    expect(describeValue(fieldOf(view(), "when", "alpha"), "  ", t)).toBe("empty");
    expect(describeValue(fieldOf(view(), "when", "alpha"), "  ", pl)).toBe("puste");
    expect(describeValue(fieldOf(view({ extra: true }), "extra", "flag"), true, t)).toBe("on");
    expect(describeValue(fieldOf(view({ extra: true }), "extra", "flag"), false, pl)).toBe("wy\u0142\u0105czone");
    const pick = fieldOf(view({ extra: true }), "extra", "pick");
    expect(describeValue(pick, "p2", t)).toBe("Second");
    expect(describeValue(pick, "unknown", t)).toBe("unknown");
    expect(describeValue(pick, "", t)).toBe("empty");
  });

  it("a line of the list names the page, the setting and the value, in the language", () => {
    const item: Typed = { page: "when", pageTitle: "When to heat", section: "", field: fieldOf(view(), "when", "alpha"), value: "0,9" };
    expect(typedLine(item, translator("en"))).toBe("When to heat: Name of alpha: 0,9");
    expect(typedLine(item, translator("pl"))).toBe("When to heat: Name of alpha: 0,9");
    // the section tells apart fields of one name
    for (const language of ["en", "pl"] as const) {
      expect(typedLine({ ...item, section: "Cold zone" }, translator(language))).toBe("When to heat: Cold zone: Name of alpha: 0,9");
    }
  });
});

// -------------------------------------------------------------------------------------- the texts

describe("the texts of the answer", () => {
  it("plain text stays one piece; `**bold**` is marked", () => {
    expect(paragraphsOf("Just words.")).toEqual([[{ text: "Just words.", bold: false }]]);
    expect(paragraphsOf("A **word** here")).toEqual([
      [
        { text: "A ", bold: false },
        { text: "word", bold: true },
        { text: " here", bold: false },
      ],
    ]);
    expect(paragraphsOf("**All**")).toEqual([[{ text: "All", bold: true }]]);
  });

  it("paragraphs are split at an empty line; empty ones are left out", () => {
    expect(paragraphsOf("One.\n\nTwo.\n \n\n\nThree.")).toHaveLength(3);
    expect(paragraphsOf("")).toEqual([]);
    expect(paragraphsOf("  \n\n  ")).toEqual([]);
  });

  it("markup is only text, in and out of the bold", () => {
    const pieces = paragraphsOf("<b>no</b> and **<i>yes</i>** <img src=x onerror=alert(1)>")[0] ?? [];
    expect(pieces.map((one) => one.text).join("")).toBe("<b>no</b> and <i>yes</i> <img src=x onerror=alert(1)>");
    expect(pieces.filter((one) => one.bold).map((one) => one.text)).toEqual(["<i>yes</i>"]);
  });

  it("a bold that is not closed, or empty, stays as written", () => {
    expect(paragraphsOf("a **b")).toEqual([[{ text: "a **b", bold: false }]]);
    expect(paragraphsOf("a **** b")[0]?.every((one) => !one.bold)).toBe(true);
  });
});

const OWN = "/vtherm_zone_boiler_demand_frontend/";

describe("a picture is drawn only from the plugin's folder", () => {
  const paragraph = (address: string): ReturnType<typeof paragraphsOf> => paragraphsOf(`![What it shows.](${address})`);

  it("its own path, with its words as the text", () => {
    const [pieces] = paragraph(`${OWN}one.svg`);
    expect(pieces).toEqual([{ text: "What it shows.", bold: false, picture: `${OWN}one.svg` }]);
  });

  it.each([
    "http://example.com/a.svg",
    `https://example.com${OWN}a.svg`,
    `//example.com${OWN}a.svg`,
    "javascript:alert(1)",
    `${OWN}../a.svg`,
    `${OWN}a..b.svg`,
    "/local/a.svg",
    "/another_frontend/a.svg",
    `${OWN}a.png`,
    `${OWN}a.svg?x=1`,
    "a.svg",
  ])("%s stays text", (address) => {
    const found = paragraph(address);
    expect(found.flat().some((piece) => piece.picture !== undefined)).toBe(false);
    expect(found.flat().map((piece) => piece.text).join("")).toContain("What it shows.");
  });

  it("inside a sentence it stays text", () => {
    const text = `See ![it](${OWN}one.svg) here.`;
    expect(paragraphsOf(text)).toEqual([[{ text, bold: false }]]);
  });

  it("a paragraph of its own among others is a picture", () => {
    const found = paragraphsOf(`Before.\n\n![It.](${OWN}one.svg)\n\nAfter.`);
    expect(found.map((pieces) => pieces[0]?.picture)).toEqual([undefined, `${OWN}one.svg`, undefined]);
  });
});

// ------------------------------------------------------------------------------------- the element

interface Message extends Record<string, unknown> {
  type: string;
}

/** What answers a command: a value, a promise, or a throw (a refusal is `{ code }`). */
type Answering = (message: Message) => unknown;

interface Deferred<T> {
  promise: Promise<T>;
  resolve: (value: T) => void;
  reject: (error: unknown) => void;
}

function deferred<T>(): Deferred<T> {
  let resolve!: (value: T) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise<T>((yes, no) => {
    resolve = yes;
    reject = no;
  });
  return { promise, resolve, reject };
}

/** Home Assistant with the plugin's two commands answered by the test; every message is kept. */
function plugin(options: { read?: Answering; save?: Answering; language?: string } = {}): { hass: Hass; log: Message[]; reads: () => Message[]; saves: () => Message[] } {
  const log: Message[] = [];
  const read = options.read ?? (() => view());
  const save = options.save ?? (() => ({ saved: true, view: view() }));
  const hass = {
    language: options.language ?? "en",
    callWS: async (message: Message): Promise<unknown> => {
      log.push(message);
      if (message.type === COMMAND) return read(message);
      if (message.type === SAVE_COMMAND) return save(message);
      throw { code: "unknown_command", message: String(message.type) };
    },
  } as unknown as Hass;
  return { hass, log, reads: () => log.filter((one) => one.type === COMMAND), saves: () => log.filter((one) => one.type === SAVE_COMMAND) };
}

beforeAll(() => {
  defineSettings();
});

const mounted: HTMLElement[] = [];

afterEach(() => {
  for (const element of mounted.splice(0)) element.remove();
  vi.useRealTimers();
});

async function settle(element: HTMLElement): Promise<void> {
  for (let i = 0; i < 30; i += 1) await Promise.resolve();
  await (element as HTMLElement & { updateComplete?: Promise<unknown> }).updateComplete;
  for (let i = 0; i < 30; i += 1) await Promise.resolve();
}

/** The page as the dashboard mounts it: its props assigned, then the element connected. */
async function show(hass: Hass, props: Record<string, unknown> = {}): Promise<HTMLElement> {
  const element = document.createElement(SETTINGS_TAG);
  Object.assign(element, { hass, narrow: false, language: hass.language, ...props });
  document.body.append(element);
  mounted.push(element);
  await settle(element);
  return element;
}

const root = (element: HTMLElement): ShadowRoot => element.shadowRoot as ShadowRoot;
const drawn = (element: HTMLElement): string => (root(element).textContent ?? "").replace(/\s+/g, " ").trim();

function card(element: HTMLElement, id: string): HTMLElement {
  const found = [...root(element).querySelectorAll<HTMLElement>("section.card")].find((one) => one.dataset["page"] === id);
  if (found === undefined) throw new Error(`no card ${id}; there are: ${[...root(element).querySelectorAll<HTMLElement>("section.card")].map((one) => one.dataset["page"]).join(", ")}`);
  return found;
}

const hasCard = (element: HTMLElement, id: string): boolean => [...root(element).querySelectorAll<HTMLElement>("section.card")].some((one) => one.dataset["page"] === id);

function input(element: HTMLElement, key: string): HTMLInputElement {
  const found = root(element).querySelector<HTMLInputElement>(`[data-field="${key}"] input`);
  if (found === null) throw new Error(`no input ${key}`);
  return found;
}

function button(element: HTMLElement, page: string, action: string): HTMLButtonElement {
  const found = card(element, page).querySelector<HTMLButtonElement>(`button[data-action="${action}"]`);
  if (found === null) throw new Error(`no ${action} button in ${page}`);
  return found;
}

async function type(element: HTMLElement, key: string, text: string): Promise<void> {
  const box = input(element, key);
  box.value = text;
  box.dispatchEvent(new Event("input", { bubbles: true }));
  await settle(element);
}

async function tick(element: HTMLElement, key: string, on: boolean): Promise<void> {
  const box = input(element, key);
  box.checked = on;
  box.dispatchEvent(new Event("change", { bubbles: true }));
  await settle(element);
}

async function press(element: HTMLElement, page: string, action: string): Promise<void> {
  button(element, page, action).click();
  await settle(element);
}

/** The i-th choice of a field. */
const radio = (element: HTMLElement, key: string, at: number): HTMLInputElement => {
  const found = root(element).querySelectorAll<HTMLInputElement>(`[data-field="${key}"] input`)[at];
  if (found === undefined) throw new Error(`no choice ${at} of ${key}`);
  return found;
};

async function choose(element: HTMLElement, key: string, at: number): Promise<void> {
  radio(element, key, at).click();
  await settle(element);
}

/** Home Assistant in another language: the page reads again, keeping what was typed. */
async function speak(element: HTMLElement, server: { hass: Hass }, language: string): Promise<void> {
  (element as unknown as { hass: Hass }).hass = { ...(server.hass as object), language } as unknown as Hass;
  await settle(element);
}

const T = (language: Language = "en") => translator(language);
const S = (key: string, language: Language = "en"): string => T(language)(`dashboard.settings.${key}`);

/** A save the person's way: type, press Save. */
async function save(element: HTMLElement, page: string): Promise<void> {
  await press(element, page, "save");
}

describe("reading", () => {
  it("asks once, with the language alone, and draws the pages in order", async () => {
    const server = plugin();
    const element = await show(server.hass);
    expect(server.reads()).toEqual([{ type: COMMAND, language: "en" }]);
    expect([...root(element).querySelectorAll<HTMLElement>("section.card")].map((one) => one.dataset["page"])).toEqual(["general", "when"]);
    const text = drawn(element);
    for (const part of ["General", "When to heat", "About this page.", "Cold zone", "Name of alpha", "About alpha.", "Name of beta", "°C", "min", "W"]) expect(text).toContain(part);
    expect(input(element, "alpha").value).toBe("0.3");
    expect(input(element, "beta").value).toBe("5");
    expect(input(element, "gamma").value).toBe("100");
  });

  it("shows its own words while it waits, and nothing else", async () => {
    const wait = deferred<unknown>();
    const element = await show(plugin({ read: () => wait.promise }).hass);
    expect(drawn(element)).toBe(T()("dashboard.loading"));
    expect(root(element).querySelector("section.card")).toBeNull();
    wait.resolve(view());
    await settle(element);
    expect(hasCard(element, "when")).toBe(true);
  });

  it("asks nothing before it has Home Assistant, then once", async () => {
    const server = plugin();
    const element = document.createElement(SETTINGS_TAG);
    document.body.append(element);
    mounted.push(element);
    await settle(element);
    expect(server.log).toEqual([]);
    (element as unknown as { hass: Hass }).hass = server.hass;
    await settle(element);
    expect(server.reads()).toHaveLength(1);
    expect(hasCard(element, "when")).toBe(true);
  });

  it("reads nothing on a timer, nor at each state Home Assistant hands it", async () => {
    vi.useFakeTimers();
    const server = plugin();
    const element = await show(server.hass);
    await vi.advanceTimersByTimeAsync(60 * 60 * 1000);
    (element as unknown as { hass: Hass }).hass = { ...(server.hass as object), states: {} } as unknown as Hass;
    (element as unknown as { hass: Hass }).hass = { ...(server.hass as object), states: { a: 1 } } as unknown as Hass;
    await settle(element);
    expect(server.reads()).toHaveLength(1);
  });

  it("draws in Polish with the decimal comma, from the profile's language", async () => {
    const server = plugin({ language: "pl" });
    const element = await show(server.hass, { language: "en" }); // the dashboard's own `language` is only one it has texts in
    expect(server.reads()).toEqual([{ type: COMMAND, language: "pl" }]);
    expect(input(element, "alpha").value).toBe("0,3");
    expect(drawn(element)).toContain("Zapisz");
    expect(drawn(element)).not.toContain("Save");
  });

  it("a change of language reads again, in the new one, and what was typed stays", async () => {
    const server = plugin();
    const element = await show(server.hass);
    await type(element, "beta", "12");
    (element as unknown as { hass: Hass }).hass = { ...(server.hass as object), language: "pl" } as unknown as Hass;
    await settle(element);
    expect(server.reads().map((one) => one["language"])).toEqual(["en", "pl"]);
    expect(input(element, "beta").value).toBe("12");
    expect(input(element, "alpha").value).toBe("0,3");
    expect(drawn(element)).toContain("Zapisz");
  });
});

describe("a read that goes wrong", () => {
  it.each<[string, unknown]>([
    ["an answer that is null", null],
    ["an answer that is a text", "no"],
    ["an answer with no pages", { revision: "r", unit: "°C" }],
    ["a page with no id", { ...view(), pages: [{ title: "x", sections: [] }] }],
  ])("%s: the page says it cannot read the settings, offers to try again, draws no field", async (_name, answer) => {
    const server = plugin({ read: () => answer });
    const element = await show(server.hass);
    expect(drawn(element)).toContain(S("unreadable"));
    expect(root(element).querySelector("input")).toBeNull();
    expect(root(element).querySelector('button[data-action="retry"]')).not.toBeNull();
    expect(root(element).querySelector('button[data-action="save"]')).toBeNull();
  });

  it("a lost connection, or any refusal that is no code of ours: the same, and trying again reads again", async () => {
    let broken = true;
    const server = plugin({
      read: () => {
        if (broken) throw new Error("connection lost");
        return view();
      },
    });
    const element = await show(server.hass);
    expect(drawn(element)).toContain(S("unreadable"));
    broken = false;
    root(element).querySelector<HTMLButtonElement>('button[data-action="retry"]')?.click();
    await settle(element);
    expect(server.reads()).toHaveLength(2);
    expect(hasCard(element, "when")).toBe(true);
    expect(drawn(element)).not.toContain(S("unreadable"));
  });

  it("the plugin not running: it says so, and trying again reads again", async () => {
    let running = false;
    const server = plugin({
      read: () => {
        if (!running) throw { code: "not_running", message: "The plugin is not running" };
        return view();
      },
    });
    const element = await show(server.hass);
    expect(drawn(element)).toContain(T()("dashboard.not_running"));
    expect(root(element).querySelector("input")).toBeNull();
    running = true;
    root(element).querySelector<HTMLButtonElement>('button[data-action="retry"]')?.click();
    await settle(element);
    expect(hasCard(element, "when")).toBe(true);
  });

  it("a command Home Assistant does not know (the plugin older or not loaded) is as if it were not running", async () => {
    const server = plugin({
      read: () => {
        throw { code: "unknown_command", message: "Unknown command." };
      },
    });
    const element = await show(server.hass);
    expect(drawn(element)).toContain(T()("dashboard.not_running"));
  });

  it("the code may come in the result around it", async () => {
    const server = plugin({
      read: () => {
        throw { error: { code: "not_running" } };
      },
    });
    expect(drawn(await show(server.hass))).toContain(T()("dashboard.not_running"));
  });

  it.each(LANGUAGES)("a person who is no administrator (reading): told so in %s, no field, no way to save, no loop of asking", async (language) => {
    const server = plugin({
      language,
      read: () => {
        throw { code: "unauthorized", message: "Unauthorized" };
      },
    });
    const element = await show(server.hass);
    expect(drawn(element)).toContain(S("unauthorized", language));
    expect(root(element).querySelector("input")).toBeNull();
    expect(root(element).querySelector("button")).toBeNull();
    expect(server.reads()).toHaveLength(1);
  });

  it("the plugin stops after the first answer: a failed read leaves what is shown and says so", async () => {
    let fail = false;
    const server = plugin({
      read: () => {
        if (fail) throw new Error("lost");
        return view();
      },
    });
    const element = await show(server.hass);
    await type(element, "beta", "7");
    fail = true;
    await speak(element, server, "pl");
    expect(drawn(element)).toContain(S("reread_failed", "pl"));
    expect(hasCard(element, "when")).toBe(true);
    expect(input(element, "beta").value).toBe("7");
  });
});

describe("saving", () => {
  it("sends the whole page, with the revision and the numbers as numbers, and nothing else", async () => {
    const server = plugin();
    const element = await show(server.hass);
    await type(element, "alpha", "0,45");
    await save(element, "when");
    expect(server.saves()).toEqual([
      {
        type: SAVE_COMMAND,
        language: "en",
        revision: "r1",
        page: "when",
        values: { alpha: 0.45, beta: 5, gamma: 100 },
      },
    ]);
  });

  it("a page with a tick and a choice sends both, the choice by its value", async () => {
    const server = plugin({ read: () => view({ extra: true }), save: () => ({ saved: true, view: view({ extra: true }) }) });
    const element = await show(server.hass);
    await tick(element, "flag", false);
    await choose(element, "pick", 1);
    await save(element, "extra");
    expect(server.saves()[0]).toEqual({ type: SAVE_COMMAND, language: "en", revision: "r1", page: "extra", values: { flag: false, pick: "p2" } });
  });

  it("a number that is typed with the point, the comma, the minus, spaces: each sent as the number it is", async () => {
    const sent: unknown[] = [];
    const server = plugin({
      save: (message) => {
        sent.push((message["values"] as Raw)["alpha"]);
        return { saved: false, errors: {} };
      },
    });
    const element = await show(server.hass);
    for (const text of ["0.45", "0,45", " 0,45 ", "-0,45", "−0,45", "0,125", "1,50", "1500", "+3", "0٫45"]) {
      await type(element, "alpha", text);
      await save(element, "when");
    }
    expect(sent).toEqual([0.45, 0.45, 0.45, -0.45, -0.45, 0.125, 1.5, 1500, 3, 0.45]);
  });

  it.each(["1,500", "1.500", "12,000", "-1,500"])("%j typed at a field: ambiguous, never sent, said at the field with its own words, in both languages", async (text) => {
    for (const language of LANGUAGES) {
      const server = plugin({ language });
      const element = await show(server.hass);
      await type(element, "alpha", text);
      await save(element, "when");
      expect(server.saves(), language).toEqual([]);
      const error = card(element, "when").querySelector('[data-field="alpha"] .error');
      expect(error?.textContent?.trim(), language).toBe(
        language === "en" ? "Write this without a thousands mark: 1500, or 1.5" : "Wpisz bez znaku tysięcy: 1500 albo 1,5",
      );
      expect(error?.textContent?.trim()).not.toBe(S("not_a_number", language));
      expect(input(element, "alpha").getAttribute("aria-invalid")).toBe("true");
      expect(root(element).activeElement).toBe(input(element, "alpha"));
      expect(drawn(element)).not.toContain(S("saved", language));
      expect(drawn(element)).toContain(S("page_refused", language));
      // What was typed stays as it is, to be corrected.
      expect(input(element, "alpha").value).toBe(text);
      // Written the other way the same page is sent.
      await type(element, "alpha", "1500");
      await save(element, "when");
      expect(server.saves().map((one) => (one["values"] as Raw)["alpha"])).toEqual([1500]);
    }
  });

  it("an ambiguous number counts as typed: the page is changed, the warning at leaving is on", async () => {
    const element = await show(plugin().hass);
    await type(element, "alpha", "1,500");
    expect(card(element, "when").textContent).toContain(S("unsaved"));
    expect(button(element, "when", "undo").disabled).toBe(false);
  });

  it("a wrong word and an ambiguous number on one page: each at its own field with its own words", async () => {
    const element = await show(plugin().hass);
    await type(element, "alpha", "abc");
    await type(element, "beta", "1,500");
    await save(element, "when");
    const text = (key: string): string | undefined => card(element, "when").querySelector(`[data-field="${key}"] .error`)?.textContent?.trim();
    expect(text("alpha")).toBe(S("not_a_number"));
    expect(text("beta")).toBe("Write this without a thousands mark: 1500, or 1.5");
  });

  it.each(["abc", "1e3", "1 000", "NaN", "Infinity", "1,5 °C", "--1", "0x1"])("%j typed at a field: not sent, said at the field, which has the focus", async (text) => {
    const server = plugin();
    const element = await show(server.hass);
    await type(element, "alpha", text);
    await save(element, "when");
    expect(server.saves()).toEqual([]);
    const error = card(element, "when").querySelector('[data-field="alpha"] .error');
    expect(error?.textContent?.trim()).toBe(S("not_a_number"));
    expect(input(element, "alpha").getAttribute("aria-invalid")).toBe("true");
    expect(root(element).activeElement).toBe(input(element, "alpha"));
    expect(drawn(element)).not.toContain(S("saved"));
    expect(drawn(element)).toContain(S("page_refused"));
    // The typed text stays as it is, to be corrected.
    expect(input(element, "alpha").value).toBe(text);
  });

  it("an empty number field is named and the page is not sent", async () => {
    const server = plugin();
    const element = await show(server.hass);
    await type(element, "beta", "");
    await save(element, "when");
    expect(server.saves()).toEqual([]);
    expect(card(element, "when").querySelector('[data-field="beta"] .error')?.textContent?.trim()).toBe(S("empty"));
    expect(card(element, "when").querySelector('[data-field="gamma"] .error')).toBeNull();
    await type(element, "beta", "6");
    await save(element, "when");
    expect(server.saves()[0]?.["values"]).toEqual({ alpha: 0.3, beta: 6, gamma: 100 });
  });

  it("two wrong fields: both named, the first in the page has the focus; typing in one clears its message only", async () => {
    const server = plugin();
    const element = await show(server.hass);
    await type(element, "beta", "x");
    await type(element, "alpha", "y");
    await save(element, "when");
    expect(card(element, "when").querySelectorAll('[aria-invalid="true"]')).toHaveLength(2);
    expect(root(element).activeElement).toBe(input(element, "alpha"));
    await type(element, "alpha", "1");
    expect(input(element, "alpha").getAttribute("aria-invalid")).toBe("false");
    expect(input(element, "beta").getAttribute("aria-invalid")).toBe("true");
  });

  it("success: the plugin's new view replaces the page, the page is marked saved, nothing to lose is left", async () => {
    const server = plugin({ save: () => ({ saved: true, view: view({ revision: "r2", alpha: 0.45 }) }) });
    const element = await show(server.hass);
    await type(element, "alpha", "0,45");
    expect(card(element, "when").textContent).toContain(S("unsaved"));
    await save(element, "when");
    expect(card(element, "when").textContent).toContain(S("saved"));
    expect(card(element, "when").textContent).not.toContain(S("unsaved"));
    expect(input(element, "alpha").value).toBe("0.45");
    // The next save is against the revision the plugin returned.
    await type(element, "beta", "9");
    await save(element, "when");
    expect(server.saves()[1]?.["revision"]).toBe("r2");
    // The answer of a save is no read: nothing was asked again.
    expect(server.reads()).toHaveLength(1);
  });

  it("success: what was typed on another page stays, typed over the new view; the saved page shows what is stored", async () => {
    const server = plugin({
      read: () => view({ extra: true }),
      save: () => ({ saved: true, view: view({ extra: true, revision: "r2", beta: 8 }) }),
    });
    const element = await show(server.hass);
    await tick(element, "flag", false);
    await type(element, "beta", "8");
    await save(element, "when");
    expect(input(element, "flag").checked).toBe(false);
    expect(card(element, "extra").textContent).toContain(S("unsaved"));
    expect(card(element, "when").textContent).not.toContain(S("unsaved"));
    expect(input(element, "beta").value).toBe("8");
  });

  it("a save the plugin says it made but whose view cannot be read: marked saved, the page read again", async () => {
    let reads = 0;
    const server = plugin({
      read: () => {
        reads += 1;
        return reads === 1 ? view() : view({ revision: "r3", alpha: 0.45 });
      },
      save: () => ({ saved: true, view: { nonsense: true } }),
    });
    const element = await show(server.hass);
    await type(element, "alpha", "0,45");
    await save(element, "when");
    expect(server.reads()).toHaveLength(2);
    expect(card(element, "when").textContent).toContain(S("saved"));
    expect(card(element, "when").textContent).not.toContain(S("unsaved"));
    expect(input(element, "alpha").value).toBe("0.45");
  });

  it("an answer of a save that is neither saved nor refused is not taken for a save", async () => {
    const server = plugin({ save: () => ({ saved: "yes" }) });
    const element = await show(server.hass);
    await type(element, "alpha", "0,45");
    await save(element, "when");
    expect(drawn(element)).not.toContain(S("saved"));
    expect(card(element, "when").textContent).toContain(S("save_failed"));
    expect(card(element, "when").textContent).toContain(S("unsaved"));
    expect(input(element, "alpha").value).toBe("0,45");
  });

  it("refused with errors: each at its field, one the page has no field for on top, none of it marked saved", async () => {
    const server = plugin({
      save: () => ({
        saved: false,
        errors: { beta: "Beta must be more than 1.", alpha: "Alpha is too high.", elsewhere: "A key that is not on this page.", base: "The pair does not fit." },
      }),
    });
    const element = await show(server.hass);
    await type(element, "alpha", "9");
    await save(element, "when");
    const when = card(element, "when");
    expect(when.querySelector('[data-field="alpha"] .error')?.textContent?.trim()).toBe("Alpha is too high.");
    expect(when.querySelector('[data-field="beta"] .error')?.textContent?.trim()).toBe("Beta must be more than 1.");
    const top = [...when.querySelectorAll(":scope > p.error")].map((one) => one.textContent?.trim());
    expect(top).toEqual([S("page_refused"), "A key that is not on this page.", "The pair does not fit."]);
    expect(when.textContent).not.toContain(S("saved"));
    expect(when.textContent).toContain(S("unsaved"));
    expect(input(element, "alpha").value).toBe("9");
    expect(root(element).activeElement).toBe(input(element, "alpha"));
    // The page is not marked as saved on any other card either.
    expect(drawn(element)).not.toContain(S("saved"));
  });

  it("an error at a field that is hidden now goes on top of the card, where it can be seen", async () => {
    const server = plugin({ read: () => zonesView(), save: () => ({ saved: false, errors: { "one.own_a": "The limit cannot be used." } }) });
    const element = await show(server.hass);
    await tick(element, "one.may", false);
    await save(element, "zones");
    const zones = card(element, "zones");
    expect(zones.querySelector('[data-field="one.own_a"]')).toBeNull();
    const top = [...zones.querySelectorAll(":scope > p.error")].map((one) => one.textContent?.trim());
    expect(top).toEqual([S("page_refused"), "The limit cannot be used."]);
  });

  it.each<[Language, string]>([
    ["en", "\u201cHow does it start the boiler?\u201d: choose one of the options."],
    ["pl", "\u201eJak uruchamia kocioł?\u201d: wybierz jedną z możliwości."],
  ])("a choice that has to be made and is not (%s): nothing of it is sent, and the plugin's own words stand at it until it is made", async (language, words) => {
    const chosen = (values: unknown) => (values as Raw)["one.start_by"] !== undefined;
    const server = plugin({
      language,
      read: () => powerView(),
      save: (message) => (chosen(message["values"]) ? { saved: true, view: { ...powerView({ start: "together" }), revision: "r2" } } : { saved: false, errors: { "one.start_by": words } }),
    });
    const element = await show(server.hass);
    const start = () => card(element, "zones").querySelector('[data-field="one.start_by"]') as HTMLElement;
    // none of the three is marked for the person
    expect([...start().querySelectorAll<HTMLInputElement>("input")].map((one) => one.checked)).toEqual([false, false, false]);
    await save(element, "zones");
    expect(server.saves()[0]?.["values"]).toEqual({ "one.way": "percent" });
    expect(start().querySelector(".error")?.textContent?.trim()).toBe(words);
    expect(drawn(element)).not.toContain(S("saved", language));
    await choose(element, "one.start_by", 0);
    expect(start().querySelector(".error")).toBeNull();
    await save(element, "zones");
    expect(server.saves()[1]?.["values"]).toEqual({ "one.way": "percent", "one.start_by": "together" });
    expect(drawn(element)).toContain(S("saved", language));
  });

  it("refused with an error text that is empty or no text: a sentence of the page's own", async () => {
    const server = plugin({ save: () => ({ saved: false, errors: { alpha: "", beta: 5, base: null } }) });
    const element = await show(server.hass);
    await type(element, "alpha", "9");
    await save(element, "when");
    const when = card(element, "when");
    expect(when.querySelector('[data-field="alpha"] .error')?.textContent?.trim()).toBe(S("page_error"));
    expect(when.querySelector('[data-field="beta"] .error')?.textContent?.trim()).toBe(S("page_error"));
    expect(when.textContent).not.toContain("null");
  });

  it("refused with no error at all: the page still says nothing was saved", async () => {
    const server = plugin({ save: () => ({ saved: false, errors: {} }) });
    const element = await show(server.hass);
    await type(element, "alpha", "9");
    await save(element, "when");
    expect(card(element, "when").textContent).toContain(S("page_refused"));
    expect(drawn(element)).not.toContain(S("saved"));
  });

  it("a refusal clears when the person types again, and a new save is asked as it was typed", async () => {
    let refuse = true;
    const server = plugin({ save: () => (refuse ? { saved: false, errors: { alpha: "Too high." } } : { saved: true, view: view({ revision: "r2", alpha: 0.5 }) }) });
    const element = await show(server.hass);
    await type(element, "alpha", "9");
    await save(element, "when");
    expect(card(element, "when").querySelector('[data-field="alpha"] .error')).not.toBeNull();
    refuse = false;
    await type(element, "alpha", "0,5");
    expect(card(element, "when").querySelector('[data-field="alpha"] .error')).toBeNull();
    await save(element, "when");
    expect(server.saves()[1]?.["values"]).toMatchObject({ alpha: 0.5 });
    expect(card(element, "when").textContent).toContain(S("saved"));
  });

  it("a saved note goes when the person types again", async () => {
    const server = plugin();
    const element = await show(server.hass);
    await save(element, "when");
    expect(card(element, "when").textContent).toContain(S("saved"));
    await type(element, "alpha", "1");
    expect(card(element, "when").textContent).not.toContain(S("saved"));
  });

  it("undo gives back what the plugin said, on this page only, and clears its messages", async () => {
    const server = plugin({ read: () => view({ extra: true }), save: () => ({ saved: false, errors: { alpha: "Too high." } }) });
    const element = await show(server.hass);
    await type(element, "alpha", "9");
    await tick(element, "flag", false);
    await save(element, "when");
    await press(element, "when", "undo");
    expect(input(element, "alpha").value).toBe("0.3");
    expect(card(element, "when").querySelector(".error")).toBeNull();
    expect(input(element, "flag").checked).toBe(false);
    expect(button(element, "when", "undo").disabled).toBe(true);
  });
});

describe("a save that does not go through", () => {
  async function typedAt(server: ReturnType<typeof plugin>): Promise<HTMLElement> {
    const element = await show(server.hass);
    await type(element, "alpha", "0,45");
    return element;
  }

  it("`changed`: nothing saved, every typed value listed with its page and name, the new values drawn and used", async () => {
    let reads = 0;
    const server = plugin({
      read: () => {
        reads += 1;
        return reads === 1 ? view({ extra: true }) : view({ extra: true, revision: "r2", alpha: 0.9, beta: 6 });
      },
      save: () => {
        throw { code: "changed", message: "The settings changed meanwhile" };
      },
    });
    const element = await show(server.hass);
    await type(element, "alpha", "0,45");
    await tick(element, "flag", false);
    await save(element, "when");
    const text = drawn(element);
    expect(text).toContain(S("changed"));
    expect(text).not.toContain(S("saved"));
    const items = [...root(element).querySelectorAll(".note.warning li")].map((one) => one.textContent?.trim());
    expect(items).toEqual(["When to heat: Cold zone: Name of alpha: 0,45", "Extra: Name of flag: off"]);
    // What is stored now is what is drawn; nothing typed over it; nothing left to lose.
    expect(input(element, "alpha").value).toBe("0.9");
    expect(input(element, "beta").value).toBe("6");
    expect(input(element, "flag").checked).toBe(true);
    expect(root(element).querySelector(".unsaved")).toBeNull();
    // The next save is against the new revision.
    await save(element, "when");
    expect(server.saves()[1]?.["revision"]).toBe("r2");
  });

  it("`changed` with nothing typed (the unit changed): the page is read again and says so, with no list", async () => {
    let reads = 0;
    const server = plugin({
      read: () => {
        reads += 1;
        return reads === 1 ? view() : view({ revision: "r2", unit: "°F", alpha: 0.54 });
      },
      save: () => {
        throw { code: "changed", message: "x" };
      },
    });
    const element = await show(server.hass);
    await save(element, "when");
    expect(drawn(element)).toContain(S("changed"));
    expect(root(element).querySelector(".note.warning li")).toBeNull();
    expect(input(element, "alpha").value).toBe("0.54");
  });

  it("`changed` and the read after it fails: it says both, keeps what is shown, and nothing is marked saved", async () => {
    let reads = 0;
    const server = plugin({
      read: () => {
        reads += 1;
        if (reads > 1) throw new Error("lost");
        return view();
      },
      save: () => {
        throw { code: "changed", message: "x" };
      },
    });
    const element = await typedAt(server);
    await save(element, "when");
    expect(drawn(element)).toContain(S("changed"));
    expect(drawn(element)).toContain(S("reread_failed"));
    expect(drawn(element)).not.toContain(S("saved"));
    expect(hasCard(element, "when")).toBe(true);
    expect(input(element, "alpha").value).toBe("0,45");
  });

  it("`bad_page`: the page is read again, what was typed stays, the person is told", async () => {
    const server = plugin({
      save: () => {
        throw { code: "bad_page", message: "This page is not offered" };
      },
    });
    const element = await typedAt(server);
    await save(element, "when");
    expect(server.reads()).toHaveLength(2);
    expect(drawn(element)).toContain(S("bad_page"));
    expect(drawn(element)).not.toContain(S("saved"));
    expect(input(element, "alpha").value).toBe("0,45");
  });

  it("`bad_page` for a page that is gone: the page goes, what was typed in it is listed", async () => {
    let reads = 0;
    const server = plugin({
      read: () => {
        reads += 1;
        return reads === 1 ? view({ extra: true }) : view();
      },
      save: () => {
        throw { code: "bad_page", message: "x" };
      },
    });
    const element = await show(server.hass);
    await tick(element, "flag", false);
    await save(element, "extra");
    expect(hasCard(element, "extra")).toBe(false);
    expect(drawn(element)).toContain("Extra: Name of flag: off");
  });

  it("not an administrator (saving): said at the page, nothing marked saved, what was typed stays", async () => {
    const server = plugin({
      save: () => {
        throw { code: "unauthorized", message: "Unauthorized" };
      },
    });
    const element = await typedAt(server);
    await save(element, "when");
    expect(card(element, "when").textContent).toContain(S("unauthorized"));
    expect(drawn(element)).not.toContain(S("saved"));
    expect(card(element, "when").textContent).toContain(S("unsaved"));
    expect(input(element, "alpha").value).toBe("0,45");
    expect(button(element, "when", "save").disabled).toBe(false);
  });

  it("the plugin stopped: the page says it is not running", async () => {
    const server = plugin({
      save: () => {
        throw { code: "not_running", message: "x" };
      },
    });
    const element = await typedAt(server);
    await save(element, "when");
    expect(drawn(element)).toContain(T()("dashboard.not_running"));
    expect(drawn(element)).not.toContain(S("saved"));
  });

  it.each([new Error("socket closed"), { code: "timeout" }, "boom", undefined, 42])("a lost connection (%j): said, nothing marked saved, what was typed stays, the page can save again", async (failure) => {
    let fail = true;
    const server = plugin({
      save: () => {
        if (fail) throw failure;
        return { saved: true, view: view({ revision: "r2", alpha: 0.45 }) };
      },
    });
    const element = await typedAt(server);
    await save(element, "when");
    const when = card(element, "when");
    expect(when.textContent).toContain(S("save_failed"));
    expect(when.textContent).not.toContain(S("saved"));
    expect(when.textContent).toContain(S("unsaved"));
    expect(input(element, "alpha").value).toBe("0,45");
    expect(button(element, "when", "save").disabled).toBe(false);
    fail = false;
    await save(element, "when");
    expect(server.saves()).toHaveLength(2);
    expect(card(element, "when").textContent).toContain(S("saved"));
  });
});

describe("one save at a time", () => {
  it("two clicks send one save; the buttons and the fields are shut while it runs, and say so", async () => {
    const wait = deferred<unknown>();
    const server = plugin({ save: () => wait.promise });
    const element = await show(server.hass);
    await type(element, "alpha", "0,45");
    const saveButton = button(element, "when", "save");
    saveButton.click();
    saveButton.click();
    saveButton.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    await settle(element);
    expect(server.saves()).toHaveLength(1);
    expect(button(element, "when", "save").textContent?.trim()).toBe(S("saving"));
    expect(button(element, "when", "save").disabled).toBe(true);
    expect(button(element, "general", "save").disabled).toBe(true);
    expect(input(element, "alpha").disabled).toBe(true);
    wait.resolve({ saved: true, view: view({ revision: "r2", alpha: 0.45 }) });
    await settle(element);
    expect(server.saves()).toHaveLength(1);
    expect(button(element, "when", "save").textContent?.trim()).toBe(S("save"));
    expect(button(element, "when", "save").disabled).toBe(false);
    expect(input(element, "alpha").disabled).toBe(false);
  });

  it("a save of another page while one runs is not sent", async () => {
    const wait = deferred<unknown>();
    const server = plugin({ save: () => wait.promise });
    const element = await show(server.hass);
    await save(element, "when");
    button(element, "general", "save").click();
    await settle(element);
    expect(server.saves()).toHaveLength(1);
    wait.resolve({ saved: true, view: view() });
    await settle(element);
  });

  it("after a failed save the page is free again", async () => {
    let fail = true;
    const server = plugin({
      save: () => {
        if (fail) throw new Error("x");
        return { saved: true, view: view() };
      },
    });
    const element = await show(server.hass);
    await save(element, "when");
    fail = false;
    await save(element, "when");
    expect(server.saves()).toHaveLength(2);
  });
});

describe("an answer that comes too late", () => {
  it("a read answered after the page was removed is dropped: nothing drawn, nothing thrown", async () => {
    const wait = deferred<unknown>();
    const server = plugin({ read: () => wait.promise });
    const element = await show(server.hass);
    element.remove();
    wait.resolve(view());
    await settle(element);
    expect(root(element).querySelector("section.card")).toBeNull();
    expect(drawn(element)).toBe(T()("dashboard.loading"));
  });

  it("a read refused after the page was removed does not turn the page into a refusal", async () => {
    const wait = deferred<unknown>();
    const server = plugin({ read: () => wait.promise });
    const element = await show(server.hass);
    element.remove();
    wait.reject({ code: "not_running" });
    await settle(element);
    expect(drawn(element)).not.toContain(T()("dashboard.not_running"));
    expect(drawn(element)).toBe(T()("dashboard.loading"));
  });

  it("a read answered after a newer read was begun is dropped, in either order", async () => {
    for (const lateFirst of [true, false]) {
      const first = deferred<unknown>();
      const second = deferred<unknown>();
      let reads = 0;
      const server = plugin({
        read: () => {
          reads += 1;
          return reads === 1 ? first.promise : second.promise;
        },
      });
      const element = await show(server.hass);
      // The page is taken out and put back (the dashboard does so when its tab is left and entered again).
      element.remove();
      document.body.append(element);
      await settle(element);
      expect(server.reads()).toHaveLength(2);
      const old = { ...view(), pages: [{ id: "old", title: "Old page", description: "", sections: [] }] };
      const fresh = { ...view(), pages: [{ id: "new", title: "New page", description: "", sections: [] }] };
      if (lateFirst) {
        second.resolve(fresh);
        await settle(element);
        first.resolve(old);
      } else {
        first.resolve(old);
        await settle(element);
        second.resolve(fresh);
      }
      await settle(element);
      expect(hasCard(element, "new"), `late first: ${lateFirst}`).toBe(true);
      expect(hasCard(element, "old"), `late first: ${lateFirst}`).toBe(false);
    }
  });

  it("a save answered after the page was removed marks nothing and changes nothing", async () => {
    const wait = deferred<unknown>();
    const server = plugin({ save: () => wait.promise });
    const element = await show(server.hass);
    await type(element, "alpha", "0,45");
    await save(element, "when");
    element.remove();
    wait.resolve({ saved: true, view: view({ revision: "r2", alpha: 0.45 }) });
    await settle(element);
    document.body.append(element);
    await settle(element);
    expect(drawn(element)).not.toContain(S("saved"));
    expect(input(element, "alpha").value).toBe("0,45");
    expect(button(element, "when", "save").disabled).toBe(false);
  });

  it("a save refused after the page was removed draws nothing, a lost one marks nothing", async () => {
    const endings: ((wait: Deferred<unknown>) => void)[] = [
      (wait) => wait.resolve({ saved: false, errors: { alpha: "No." } }),
      (wait) => wait.reject(new Error("x")),
      (wait) => wait.reject({ code: "changed" }),
    ];
    for (const end of endings) {
      const wait = deferred<unknown>();
      const server = plugin({ save: () => wait.promise });
      const element = await show(server.hass);
      await type(element, "alpha", "0,45");
      await save(element, "when");
      element.remove();
      end(wait);
      await settle(element);
      document.body.append(element);
      await settle(element);
      expect(drawn(element)).not.toContain("No.");
      expect(drawn(element)).not.toContain(S("save_failed"));
      expect(server.reads()).toHaveLength(1);
      element.remove();
    }
  });
});

describe("the warning at leaving", () => {
  /** Whether the page asks the browser to stop the page from being left. */
  function asks(): boolean {
    const event = new Event("beforeunload", { cancelable: true });
    globalThis.dispatchEvent(event);
    return event.defaultPrevented;
  }

  it("is not there while nothing is unsaved", async () => {
    const element = await show(plugin().hass);
    expect(asks()).toBe(false);
    await tick(element, "ticked", true);
    await tick(element, "ticked", false);
    expect(asks()).toBe(false);
  });

  it("is there once something is typed, and goes with Undo", async () => {
    const element = await show(plugin().hass);
    await type(element, "alpha", "0,45");
    expect(asks()).toBe(true);
    await press(element, "when", "undo");
    expect(asks()).toBe(false);
  });

  it("goes with a save, and does not come back by a refused one that leaves something typed", async () => {
    let refuse = true;
    const server = plugin({ save: () => (refuse ? { saved: false, errors: { alpha: "No." } } : { saved: true, view: view({ revision: "r2", alpha: 0.45 }) }) });
    const element = await show(server.hass);
    await type(element, "alpha", "0,45");
    await save(element, "when");
    expect(asks()).toBe(true);
    refuse = false;
    await save(element, "when");
    expect(asks()).toBe(false);
  });

  it("sets the browser's own question: the event is stopped and its return value is empty", async () => {
    const element = await show(plugin().hass);
    await type(element, "alpha", "0,45");
    const event = new Event("beforeunload", { cancelable: true }) as Event & { returnValue?: unknown };
    globalThis.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(true);
    expect(event.returnValue).toBe("");
  });

  it("is taken away with the element, and only one is ever added", async () => {
    const element = await show(plugin().hass);
    await type(element, "alpha", "0,45");
    await type(element, "alpha", "0,46");
    await type(element, "beta", "6");
    expect(asks()).toBe(true);
    element.remove();
    expect(asks()).toBe(false);
  });

  it("two pages that are removed leave none behind", async () => {
    const first = await show(plugin().hass);
    const second = await show(plugin().hass);
    await type(first, "alpha", "1");
    await type(second, "alpha", "2");
    first.remove();
    expect(asks()).toBe(true);
    second.remove();
    expect(asks()).toBe(false);
  });
});

describe("texts that are markup", () => {
  /** An answer in which every text of the plugin's carries markup. */
  function hostile(): Raw {
    return {
      ...view(),
      pages: [
        {
          id: "p",
          title: `Title ${MARKUP}`,
          description: `Description ${MARKUP}`,
          sections: [
            {
              id: "s",
              name: `Section ${MARKUP}`,
              description: `Text ${MARKUP} and **${MARKUP}** and <script>alert(1)</script>`,
              fields: [
                field("alpha", number(), 1, { name: `Name ${MARKUP}`, description: `Help ${MARKUP}` }),
                field("zones", select([{ value: "z1", label: `Zone ${MARKUP}` }, { value: "z2", label: "Plain" }]), "z1", { name: `Zones ${MARKUP}` }),
                field("pick", select([{ value: "a", label: `Pick ${MARKUP}` }]), "a"),
                field("flag", boolean(), true, { name: `Flag ${MARKUP}` }),
                field("odd", { entity: {} }, `Value ${MARKUP}`, { name: `Odd ${MARKUP}` }),
              ],
            },
          ],
        },
      ],
    };
  }

  function expectOnlyText(element: HTMLElement, where: string): void {
    const found = root(element);
    for (const tag of ["img", "b", "script", "i"]) expect(found.querySelector(tag), `${tag} ${where}`).toBeNull();
    expect(found.innerHTML, where).not.toContain("<img");
    expect(found.innerHTML, where).not.toContain("<script");
    expect(found.innerHTML, where).not.toContain("onerror=alert(1)>");
  }

  it("a page's title, description, section, setting, description and a zone's title are drawn as text", async () => {
    const element = await show(plugin({ read: () => hostile() }).hass);
    expectOnlyText(element, "in the answer");
    const text = root(element).textContent ?? "";
    for (const part of ["Title ", "Description ", "Section ", "Name ", "Help ", "Zone ", "Pick ", "Flag ", "Odd ", "Value "]) expect(text, part).toContain(`${part}${MARKUP}`);
    expect(root(element).textContent).toContain("<script>alert(1)</script>");
  });

  it("`**bold**` is an element, and what is inside it is text", async () => {
    const element = await show(plugin({ read: () => hostile() }).hass);
    const strong = [...root(element).querySelectorAll("strong")];
    expect(strong.map((one) => one.textContent)).toEqual([MARKUP]);
    expect(strong[0]?.children).toHaveLength(0);
    const plain = await show(plugin().hass);
    expect([...root(plain).querySelectorAll("strong")].map((one) => one.textContent)).toEqual(["this section"]);
  });

  it("an error of the plugin, on a field or on top, is text", async () => {
    const server = plugin({ read: () => hostile(), save: () => ({ saved: false, errors: { alpha: `At ${MARKUP}`, nowhere: `Top ${MARKUP}` } }) });
    const element = await show(server.hass);
    await type(element, "alpha", "2");
    await save(element, "p");
    expectOnlyText(element, "in the errors");
    expect(root(element).textContent).toContain(`At ${MARKUP}`);
    expect(root(element).textContent).toContain(`Top ${MARKUP}`);
  });

  it("the list of what was lost, with a zone's title and a name that are markup, is text", async () => {
    let reads = 0;
    const server = plugin({
      read: () => {
        reads += 1;
        return hostile();
      },
      save: () => {
        throw { code: "changed" };
      },
    });
    const element = await show(server.hass);
    await type(element, "alpha", "2");
    await choose(element, "zones", 1);
    await save(element, "p");
    expect(reads).toBe(2);
    expectOnlyText(element, "in the list");
    const items = [...root(element).querySelectorAll(".note li")].map((one) => one.textContent);
    expect(items[0]).toBe(`Title ${MARKUP}: Section ${MARKUP}: Name ${MARKUP}: 2`);
    expect(items[1]).toBe(`Title ${MARKUP}: Section ${MARKUP}: Zones ${MARKUP}: Plain`);
  });

  it("a setting the page cannot draw is shown as text and never sent", async () => {
    const server = plugin({ read: () => hostile() });
    const element = await show(server.hass);
    const odd = root(element).querySelector('[data-field="odd"]');
    expect(odd?.querySelector("input")).toBeNull();
    expect(odd?.textContent).toContain(S("read_only"));
    await save(element, "p");
    expect(Object.keys(server.saves()[0]?.["values"] as object).sort()).toEqual(["alpha", "flag", "pick", "zones"]);
  });

  it("a setting that is not drawn is no change: nothing is unsaved", async () => {
    const element = await show(plugin({ read: () => hostile() }).hass);
    expect(root(element).querySelector(".unsaved")).toBeNull();
  });
});

describe("what a person with a screen reader or a keyboard gets", () => {
  it("every input has its label, its description, its unit and its error tied to it", async () => {
    const server = plugin({ save: () => ({ saved: false, errors: { alpha: "Too high." } }) });
    const element = await show(server.hass);
    await type(element, "alpha", "9");
    await save(element, "when");
    const box = input(element, "alpha");
    const label = root(element).querySelector<HTMLLabelElement>(`label[for="${box.id}"]`);
    expect(label?.textContent?.trim()).toBe("Name of alpha");
    const described = (box.getAttribute("aria-describedby") ?? "").split(" ");
    const texts = described.map((id) => root(element).getElementById?.(id)?.textContent?.trim() ?? root(element).querySelector(`[id="${id}"]`)?.textContent?.trim());
    expect(texts).toEqual(["About alpha.", "°C", "Too high."]);
    expect(root(element).querySelector(`[id="${described[2]}"]`)?.getAttribute("role")).toBe("alert");
    expect(box.getAttribute("aria-invalid")).toBe("true");
    // A field without an error says it is not wrong; one with no description names no description.
    const beta = input(element, "beta");
    expect(beta.getAttribute("aria-invalid")).toBe("false");
    expect((beta.getAttribute("aria-describedby") ?? "").split(" ")).toHaveLength(1);
  });

  it("the ids are unique in the page, and each card is named by its heading", async () => {
    const element = await show(plugin({ read: () => view({ extra: true }) }).hass);
    const ids = [...root(element).querySelectorAll("[id]")].map((one) => one.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const one of root(element).querySelectorAll<HTMLElement>("section.card")) {
      const heading = root(element).querySelector(`[id="${one.getAttribute("aria-labelledby")}"]`);
      expect(heading?.textContent?.trim()).toBe(one.querySelector("h3")?.textContent?.trim());
    }
  });

  it("the ticks are switches inside their label; the choices are a group with its legend", async () => {
    const element = await show(plugin({ read: () => view({ extra: true }) }).hass);
    const flag = input(element, "flag");
    expect(flag.getAttribute("role")).toBe("switch");
    expect(flag.closest("label")?.textContent).toContain("Name of flag");
    const group = root(element).querySelector('[data-field="pick"] fieldset');
    expect(group?.querySelector("legend")?.textContent?.trim()).toBe("Name of pick");
    expect(group?.querySelectorAll('input[type="radio"]')).toHaveLength(2);
    expect(group?.querySelectorAll("label")).toHaveLength(2);
  });

  it("numbers are typed as text with a decimal keypad, not as a number box that reads its own way", async () => {
    const element = await show(plugin().hass);
    expect(input(element, "alpha").getAttribute("type")).toBe("text");
    expect(input(element, "alpha").getAttribute("inputmode")).toBe("decimal");
  });

  it("an error stands where a screen reader announces it", async () => {
    const element = await show(plugin().hass);
    await type(element, "alpha", "x");
    await save(element, "when");
    expect(card(element, "when").querySelector('[data-field="alpha"] [role="alert"]')).not.toBeNull();
  });

  it("the focus goes to the first wrong field also when the plugin names two, in the order of the page", async () => {
    const server = plugin({ save: () => ({ saved: false, errors: { beta: "Beta wrong.", alpha: "Alpha wrong." } }) });
    const element = await show(server.hass);
    await save(element, "when");
    expect(root(element).activeElement).toBe(input(element, "alpha"));
  });

  it("an error that stands on no field leaves the focus where it was", async () => {
    const server = plugin({ save: () => ({ saved: false, errors: { base: "The pair does not fit." } }) });
    const element = await show(server.hass);
    await save(element, "when");
    expect(root(element).activeElement?.hasAttribute("aria-invalid") ?? false).toBe(false);
  });
});

describe("a setting the page cannot draw", () => {
  it("stands beside the others as text and is not offered, sent or counted as typed", async () => {
    const raw = view();
    fieldList(raw).push(field("odd", { entity: { domain: "climate" } }, "x"));
    const server = plugin({ read: () => raw });
    const element = await show(server.hass);
    const odd = root(element).querySelector('[data-field="odd"]');
    expect(odd?.textContent).toContain("Name of odd");
    expect(odd?.textContent).toContain("x");
    expect(odd?.querySelector("input, select, button")).toBeNull();
    await save(element, "when");
    expect(server.saves()[0]?.["values"]).toEqual({ alpha: 0.3, beta: 5, gamma: 100 });
  });

  it("a value that is not a text, a number or a boolean is a dash", async () => {
    const raw = view();
    fieldList(raw).push(field("odd", { entity: {} }, { nested: 1 }));
    const element = await show(plugin({ read: () => raw }).hass);
    expect(root(element).querySelector('[data-field="odd"] .value')?.textContent).toBe("—");
  });
});

// ---------------------------------------------------------------- the dashboard's review of 2026-12-26

/** A page with no field: one section with none, or no section at all. */
const emptyPage = (id: string, sections: Raw[] = [{ id: null, name: "", description: "", fields: [] }]): Raw => ({ id, title: `Title of ${id}`, description: "", sections });

describe("a card with no field to change", () => {
  it("has no Save and no Undo (there is nothing to save), and still shows what it says", async () => {
    const raw = view();
    (raw["pages"] as Raw[]).push(emptyPage("bare"), emptyPage("hollow", []));
    const element = await show(plugin({ read: () => raw }).hass);
    for (const id of ["bare", "hollow"]) {
      expect(hasCard(element, id), id).toBe(true);
      expect(card(element, id).querySelector("h3")?.textContent?.trim()).toBe(`Title of ${id}`);
      expect(card(element, id).querySelector("button"), id).toBeNull();
      expect(card(element, id).querySelector('button[data-action="save"]'), id).toBeNull();
      expect(card(element, id).querySelector('button[data-action="undo"]'), id).toBeNull();
    }
  });

  it("the cards that have a field keep both buttons", async () => {
    const raw = view({ extra: true });
    (raw["pages"] as Raw[]).push(emptyPage("bare"));
    const element = await show(plugin({ read: () => raw }).hass);
    for (const id of ["general", "when", "extra"]) {
      expect(button(element, id, "save").textContent?.trim(), id).toBe(S("save"));
      expect(button(element, id, "undo").textContent?.trim(), id).toBe(S("undo"));
    }
  });

  it("a card of fields the page cannot draw only is not a card without fields: it keeps its buttons as before", async () => {
    const raw = view();
    (raw["pages"] as Raw[]).push(emptyPage("odd", [{ id: null, name: "", description: "", fields: [field("odd", { entity: {} }, "x")] }]));
    const element = await show(plugin({ read: () => raw }).hass);
    expect(card(element, "odd").querySelector('[data-field="odd"]')).not.toBeNull();
    expect(card(element, "odd").querySelector('button[data-action="save"]')).not.toBeNull();
  });
});

// ----------------------------------------------------------- the choice decides what stands on the page

describe("a page whose fields depend on a choice", () => {
  const shownKeys = (element: HTMLElement): string[] => [...root(element).querySelectorAll<HTMLElement>("[data-field]")].map((one) => one.dataset["field"] ?? "");

  it("the field appears and goes with the choice, at once, before any save", async () => {
    const server = plugin({ read: () => zonesView() });
    const element = await show(server.hass);
    expect(shownKeys(element)).not.toContain("one.own_a");
    await choose(element, "one.way", 0);
    await choose(element, "one.by", 1);
    expect(shownKeys(element)).toContain("one.own_a");
    expect(shownKeys(element)).not.toContain("one.own_b");
    expect(shownKeys(element)).not.toContain("two.own_a");
    await choose(element, "one.way", 1);
    expect(shownKeys(element)).toContain("one.own_b");
    expect(shownKeys(element)).not.toContain("one.own_a");
    await tick(element, "one.may", false);
    expect(shownKeys(element)).toContain("one.keep");
    await tick(element, "one.may", true);
    expect(shownKeys(element)).not.toContain("one.keep");
    expect(server.saves()).toEqual([]);
    expect(server.reads()).toHaveLength(1);
  });

  it("a choice with nothing stored starts empty and says to choose; left so it is not sent and blocks no save", async () => {
    const server = plugin({ read: () => zonesView({}, { way: "by_a" }), save: () => ({ saved: true, view: zonesView({}, { way: "by_a" }) }) });
    const element = await show(server.hass);
    const legend = (key: string): string => root(element).querySelector(`[data-field="${key}"] legend`)?.textContent ?? "";
    expect(radio(element, "one.way", 0).checked).toBe(false);
    expect(radio(element, "one.way", 1).checked).toBe(false);
    expect(legend("one.way")).toContain(S("choose"));
    expect(legend("two.way")).not.toContain(S("choose"));
    await save(element, "zones");
    const values = server.saves()[0]?.["values"] as Raw;
    expect(values).not.toHaveProperty(["one.way"]);
    expect(values["two.way"]).toBe("by_a");
    expect(root(element).querySelector(".error")).toBeNull();
    expect(drawn(element)).toContain(S("saved"));
  });

  it("what was typed into a field that is hidden again is not sent", async () => {
    const server = plugin({ read: () => zonesView({ way: "by_a", by: "value" }), save: () => ({ saved: false, errors: {} }) });
    const element = await show(server.hass);
    await type(element, "one.own_a", "abc");
    await choose(element, "one.by", 0);
    await save(element, "zones");
    expect(server.saves()).toHaveLength(1);
    expect(server.saves()[0]?.["values"]).not.toHaveProperty(["one.own_a"]);
  });

  it("a number typed into a field now hidden is no change: nothing is unsaved", async () => {
    const element = await show(plugin({ read: () => zonesView({ way: "by_a", by: "value" }) }).hass);
    await type(element, "one.own_a", "0,9");
    expect(root(element).querySelector(".unsaved")).not.toBeNull();
    await choose(element, "one.by", 0);
    await choose(element, "one.by", 1);
    expect(input(element, "one.own_a").value).toBe("0,9");
  });

  it("a picture of the plugin's is an image with its words; any other address stays text", async () => {
    const raw = view();
    (raw["pages"] as Raw[])[1]!["description"] = `![What it shows.](${OWN}one.svg)\n\n![Elsewhere.](http://example.com/a.svg)`;
    const element = await show(plugin({ read: () => raw }).hass);
    const images = [...root(element).querySelectorAll("img")];
    expect(images.map((one) => [one.getAttribute("src"), one.getAttribute("alt"), one.getAttribute("loading")])).toEqual([[`${OWN}one.svg`, "What it shows.", "lazy"]]);
    expect(drawn(element)).toContain("![Elsewhere.](http://example.com/a.svg)");
  });
});

describe("a change of the unit between two reads", () => {
  /** The answer in the unit the test holds now, the temperature's number as that unit writes it. */
  function inUnit(state: { unit: string }) {
    return (): unknown => view({ unit: state.unit, alpha: state.unit === "\u00b0F" ? 0.54 : 0.3 });
  }

  it("what was typed in a temperature field is not carried to the new unit: the plugin's number is drawn, the typed one listed as lost", async () => {
    const state = { unit: "\u00b0C" };
    const server = plugin({ read: inUnit(state) });
    const element = await show(server.hass);
    await type(element, "alpha", "0,4");
    await type(element, "beta", "12");
    state.unit = "\u00b0F";
    await speak(element, server, "en-GB");
    expect(drawn(element)).toContain("\u00b0F");
    expect(input(element, "alpha").value).toBe("0.54");
    expect(drawn(element)).toContain("When to heat: Cold zone: Name of alpha: 0,4");
    // what is not a temperature goes on as typed, and is not listed as lost
    expect(input(element, "beta").value).toBe("12");
    expect(drawn(element)).not.toContain("Name of beta: 12");
  });

  it("the number typed in the old unit does not come back by a later read, once the unit is the same again", async () => {
    const state = { unit: "\u00b0C" };
    const server = plugin({ read: inUnit(state) });
    const element = await show(server.hass);
    await type(element, "alpha", "0,4");
    state.unit = "\u00b0F";
    await speak(element, server, "en-GB");
    await speak(element, server, "en");
    await speak(element, server, "en-GB");
    expect(input(element, "alpha").value).toBe("0.54");
    // and a save sends what is shown, not what was typed in the other unit
    await save(element, "when");
    expect((server.saves()[0]?.["values"] as Raw)["alpha"]).toBe(0.54);
  });

  it("also from \u00b0F to \u00b0C", async () => {
    const state = { unit: "\u00b0F" };
    const server = plugin({ read: inUnit(state) });
    const element = await show(server.hass);
    await type(element, "alpha", "0,9");
    state.unit = "\u00b0C";
    await speak(element, server, "en-GB");
    expect(input(element, "alpha").value).toBe("0.3");
    expect(drawn(element)).toContain("When to heat: Cold zone: Name of alpha: 0,9");
  });

  it("the same unit: what was typed is carried, as before", async () => {
    const server = plugin({ read: inUnit({ unit: "\u00b0C" }) });
    const element = await show(server.hass);
    await type(element, "alpha", "0,4");
    await speak(element, server, "en-GB");
    expect(input(element, "alpha").value).toBe("0,4");
    expect(drawn(element)).not.toContain("Name of alpha: 0,4");
  });

  it("nothing typed: nothing is listed as lost, whatever the unit does", async () => {
    const state = { unit: "\u00b0C" };
    const server = plugin({ read: inUnit(state) });
    const element = await show(server.hass);
    state.unit = "\u00b0F";
    await speak(element, server, "en-GB");
    expect(input(element, "alpha").value).toBe("0.54");
    expect(root(element).querySelector(".note.warning")).toBeNull();
  });
});

describe("a change of language while the page is reading", () => {
  interface Gate {
    message: Message;
    open: Deferred<unknown>;
  }

  /** A plugin whose reads wait for the test; each answer is titled in the language it was asked in. */
  function gated(save?: Answering): { server: ReturnType<typeof plugin>; gates: Gate[] } {
    const gates: Gate[] = [];
    const server = plugin({
      ...(save === undefined ? {} : { save }),
      read: (message) => {
        const open = deferred<unknown>();
        gates.push({ message, open });
        return open.promise;
      },
    });
    return { server, gates };
  }

  const titled = (message: Message): Raw => {
    const raw = view();
    (raw["pages"] as Raw[])[1]!["title"] = message["language"] === "pl" ? "Kiedy grzać" : "When to heat";
    return raw;
  };

  /** Answer every read that is waiting, in the order asked, until no new one comes. */
  async function drain(element: HTMLElement, gates: Gate[]): Promise<void> {
    let done = 0;
    for (let round = 0; round < 6; round += 1) {
      while (done < gates.length) {
        const gate = gates[done] as Gate;
        done += 1;
        gate.open.resolve(titled(gate.message));
        await settle(element);
      }
      await settle(element);
    }
  }

  const switchTo = async (element: HTMLElement, server: ReturnType<typeof plugin>, language: string): Promise<void> => {
    (element as unknown as { hass: Hass }).hass = { ...(server.hass as object), language } as unknown as Hass;
    await settle(element);
  };

  it("during the very first read: the answer in the old language is not the last word, one more read follows in the new one", async () => {
    const { server, gates } = gated();
    const element = await show(server.hass);
    await switchTo(element, server, "pl");
    await drain(element, gates);
    expect(server.reads().at(-1)?.["language"]).toBe("pl");
    expect(card(element, "when").querySelector("h3")?.textContent?.trim()).toBe("Kiedy grzać");
    expect(drawn(element)).toContain(S("save", "pl"));
  });

  const gone: Answering = () => {
    throw { code: "bad_page", message: "x" };
  };

  it("during a read that follows the person's own act: one more read follows, in the new language, what was typed staying", async () => {
    const { server, gates } = gated(gone);
    const element = await show(server.hass);
    await drain(element, gates);
    await type(element, "beta", "12");
    await save(element, "when"); // a read waits
    await switchTo(element, server, "pl"); // the language changes under it
    await drain(element, gates);
    const reads = server.reads();
    expect(reads.map((one) => one["language"])).toContain("en");
    expect(reads.at(-1)?.["language"]).toBe("pl");
    expect(card(element, "when").querySelector("h3")?.textContent?.trim()).toBe("Kiedy grzać");
    expect(input(element, "beta").value).toBe("12");
    expect(drawn(element)).toContain(S("save", "pl"));
  });

  it("a new state of Home Assistant in the same language during a read asks nothing more", async () => {
    const { server, gates } = gated(gone);
    const element = await show(server.hass);
    await drain(element, gates);
    await save(element, "when");
    const asked = server.reads().length;
    await switchTo(element, server, "en");
    await switchTo(element, server, "en");
    await drain(element, gates);
    expect(server.reads()).toHaveLength(asked);
    expect(card(element, "when").querySelector("h3")?.textContent?.trim()).toBe("When to heat");
  });

  it("with no read in flight it is as before: one read in the new language", async () => {
    const { server, gates } = gated();
    const element = await show(server.hass);
    await drain(element, gates);
    await switchTo(element, server, "pl");
    await drain(element, gates);
    expect(server.reads().map((one) => one["language"])).toEqual(["en", "pl"]);
  });
});

describe("a refused save reads nothing", () => {
  it("the plugin's refusal of a page is shown at its fields and no read follows", async () => {
    const server = plugin({ save: () => ({ saved: false, errors: { alpha: "Too high." } }) });
    const element = await show(server.hass);
    await type(element, "alpha", "9");
    await save(element, "when");
    expect(server.reads()).toHaveLength(1);
  });
});

describe("the unit of temperature", () => {
  it("the unit written after a number is the plugin's: °F stays °F, no °C anywhere", async () => {
    const raw = view({ unit: "°F", alpha: 0.54 });
    const element = await show(plugin({ read: () => raw }).hass);
    const text = drawn(element);
    expect(text).toContain("°F");
    expect(text).not.toContain("°C");
    expect(input(element, "alpha").value).toBe("0.54");
  });

  it("what is typed is sent as typed, in the unit shown: no conversion, no 32 added", async () => {
    const raw = view({ unit: "°F", alpha: 0.54 });
    const server = plugin({ read: () => raw });
    const element = await show(server.hass);
    await type(element, "alpha", "0,9");
    await save(element, "when");
    await type(element, "alpha", "0");
    await save(element, "when");
    await type(element, "alpha", "-0,9");
    await save(element, "when");
    expect(server.saves().map((one) => (one["values"] as Raw)["alpha"])).toEqual([0.9, 0, -0.9]);
  });

  it("after the unit changed (a save refused as `changed`) the page is drawn in the new unit and what was typed is listed as typed", async () => {
    let reads = 0;
    const server = plugin({
      read: () => {
        reads += 1;
        return reads === 1 ? view() : view({ revision: "r2", unit: "°F", alpha: 0.54 });
      },
      save: () => {
        throw { code: "changed" };
      },
    });
    const element = await show(server.hass);
    await type(element, "alpha", "0,4");
    await save(element, "when");
    expect(input(element, "alpha").value).toBe("0.54");
    expect(drawn(element)).toContain("°F");
    expect(drawn(element)).not.toContain("°C");
    expect([...root(element).querySelectorAll(".note li")].map((one) => one.textContent)).toEqual(["When to heat: Cold zone: Name of alpha: 0,4"]);
  });
});

describe.each(LANGUAGES)("both languages (%s)", (language) => {
  it("the page's own words are translated: nothing is a key, nothing is another language's", async () => {
    const element = await show(plugin({ language }).hass);
    await type(element, "alpha", "abc");
    await save(element, "when");
    const text = drawn(element);
    for (const key of ["save", "undo", "not_a_number", "page_refused"]) expect(text, key).toContain(S(key, language));
    expect(text).not.toMatch(/dashboard\.settings\.|\{[a-z_]+\}/);
    const other: Language = language === "en" ? "pl" : "en";
    for (const key of ["save", "undo", "not_a_number"]) expect(text, key).not.toContain(S(key, other));
  });

  it("every sentence the page may say exists, with its placeholders put in", () => {
    for (const key of ["choose", "unauthorized", "unreadable", "retry", "save", "saving", "undo", "unsaved", "saved", "page_refused", "page_error", "save_failed", "reread_failed", "not_a_number", "ambiguous", "empty", "read_only", "empty_value", "on", "off", "changed", "bad_page", "lost"]) {
      const text = S(key, language);
      expect(text, key).not.toBe(`dashboard.settings.${key}`);
      expect(text.trim(), key).not.toBe("");
    }
    expect(T(language)("dashboard.settings.lost_item", { page: "P", name: "N", value: "V" })).toBe("P: N: V");
  });

  it("a number is shown as the language writes it, and typed either way it is sent the same", async () => {
    const server = plugin({ language, save: () => ({ saved: false, errors: {} }) });
    const element = await show(server.hass);
    expect(input(element, "alpha").value).toBe(language === "pl" ? "0,3" : "0.3");
    for (const text of ["0,35", "0.35"]) {
      await type(element, "alpha", text);
      await save(element, "when");
    }
    expect(server.saves().map((one) => (one["values"] as Raw)["alpha"])).toEqual([0.35, 0.35]);
  });

  it("the lost values are listed in the language of the words around them", async () => {
    let reads = 0;
    const server = plugin({
      language,
      read: () => {
        reads += 1;
        return view({ revision: `r${reads}` });
      },
      save: () => {
        throw { code: "changed" };
      },
    });
    const element = await show(server.hass);
    await tick(element, "ticked", true);
    await type(element, "alpha", "0,45");
    // The tick stands on another page; the refusal comes on the "when" page: every typed value is listed.
    await save(element, "when");
    expect(drawn(element)).toContain(S("changed", language));
    const items = [...root(element).querySelectorAll(".note li")].map((one) => one.textContent);
    expect(items).toContain("General: Name of ticked: " + S("on", language));
    expect(items).toContain("When to heat: Cold zone: Name of alpha: 0,45");
  });
});

// -------------------------------------------------------------- the page's source, what it must not hold

describe("the page's source knows no setting of the plugin's", () => {
  const source = readFileSync(join(here, "../src/settings.ts"), "utf8");
  /** The code, without its comments (they may name what the page does not hold) and its style sheet
   * (`font-weight`, `min-width` are CSS, not settings). */
  const code = source
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/(^|[^:"'`])\/\/.*$/gm, "$1")
    .replace(/css`[\s\S]*?`/g, "");

  /** The keys of the plugin's settings: the fields of its parameters and those the form adds. */
  function keys(): string[] {
    const params = readFileSync(join(ROOT, "custom_components/vtherm_zone_boiler_demand/core/params.py"), "utf8");
    const found = ["HouseParams", "ZoneSettings", "HeatParams"].flatMap((name) => {
      const body = new RegExp(`^class ${name}\\b[\\s\\S]*?(?=^\\S)`, "m").exec(params)?.[0] ?? "";
      return [...body.matchAll(/^    ([a-z][a-z0-9_]*): /gm)].map((one) => one[1] as string);
    });
    return [...new Set([...found, "own_k", "own_w", "start_by", "lasts_min", "limit_by", "overrun_by"])];
  }

  it("the keys are read (so the check below checks something)", () => {
    expect(keys().length).toBeGreaterThan(10);
    expect(keys()).toEqual(expect.arrayContaining(["limit_k", "end_k", "way", "may_call", "keep", "overrun_s", "start_by"]));
  });

  it("no key of a setting stands in the page's code", () => {
    // A name with an underscore is looked for as a word; a plain word ("way", "keep", "own") only as a
    // text or a property, since the page's own code may use the word.
    const found = keys().filter((key) =>
      key.includes("_")
        ? new RegExp(`(?<![A-Za-z0-9_])${key}(?![A-Za-z0-9_])`).test(code)
        : new RegExp(`["'\`]${key}["'\`]`).test(code),
    );
    expect(found).toEqual([]);
  });

  it("the commands' vocabulary is the one the plugin's commands use", () => {
    const api = readFileSync(join(ROOT, "custom_components/vtherm_zone_boiler_demand/settings_api.py"), "utf8");
    const [domain, command] = COMMAND.split("/");
    expect(SAVE_COMMAND).toBe(`${domain}/${command}/save`);
    expect(api).toContain(`COMMAND: Final = f"{DOMAIN}/${command}"`);
    expect(api).toContain(`SAVE_COMMAND: Final = f"{DOMAIN}/${command}/save"`);
    expect(readFileSync(join(ROOT, "custom_components/vtherm_zone_boiler_demand/const.py"), "utf8")).toContain(`DOMAIN: Final = "${domain}"`);
    expect(api).toContain('CHANGED: Final = "changed"');
    expect(api).toContain('BAD_PAGE: Final = "bad_page"');
    expect(api).toContain(`_BASE: Final = "base"`);
  });

  it("no temperature unit, no range and no default is written in it", () => {
    expect(code).not.toMatch(/°[CF]|kelvin/i);
    expect(code).not.toMatch(/\b(?:min|max|step)\b\s*[:=]/);
    expect(code).not.toMatch(/\bdefault(?:s)?\s*[:=]\s*[0-9]/i);
  });

  it("its opening comment does not list a refused save among the things that read again (it reads nothing)", () => {
    const opening = source.slice(0, source.indexOf("\nimport "));
    const reads = /the only things that read again[\s\S]*?;/.exec(opening)?.[0] ?? "";
    expect(reads).not.toMatch(/refused save/i);
  });

  it("every text it asks for exists in both languages", () => {
    const asked = new Set([...code.matchAll(/["'`](dashboard\.[a-z_.]+)["'`]/g)].map((one) => one[1] as string));
    expect(asked.size).toBeGreaterThan(20);
    for (const key of asked) {
      for (const language of LANGUAGES) {
        expect(translations.resolve(language, key), `${key} in ${language}`).not.toBe(key);
      }
    }
  });
});

// ------------------------------------------------------------ the browser test's data and module

// The browser tests cannot run here (they need a build, Chromium and the dashboard); what can be checked
// without them is that the data they give the page is what the page reads, and that the module loads.
const E2E = resolve(here, "../e2e");
// A computed specifier: the modules are plain JavaScript, outside the type check.
const loadE2e = async (file: string): Promise<any> => import(/* @vite-ignore */ join(E2E, file));

describe("the browser test of the page", () => {
  it("the module loads and exports what run.mjs would use, and its views are each case in each look", async () => {
    const module = await loadE2e("settings.mjs");
    const cases = await loadE2e("harness/settings-cases.js");
    expect(module.runSettings).toBeTypeOf("function");
    expect(module.settingsViews()).toHaveLength(cases.SETTINGS_CASE_NAMES.length * 2);
    expect(module.SETTINGS_TAG).toBe(SETTINGS_TAG);
    expect(cases.SETTINGS_COMMAND).toBe(COMMAND);
    expect(cases.SETTINGS_SAVE_COMMAND).toBe(SAVE_COMMAND);
  });

  it("the sentences it looks for are in both languages' files", async () => {
    const module = await loadE2e("settings.mjs");
    for (const language of LANGUAGES) {
      for (const key of ["unauthorized", "choose", "save", "undo", "changed", "saved"]) {
        expect(module.sentence(language, `dashboard.settings.${key}`), `${key} in ${language}`).toBe(S(key, language));
      }
      expect(module.sentence(language, "dashboard.not_running")).toBe(T(language)("dashboard.not_running"));
    }
    expect(() => module.sentence("en", "dashboard.settings.no_such_text")).toThrow();
  });

  it("the sample answers are read by the page's own parsing, in both languages", async () => {
    const { settingsView, newSettingsState } = await loadE2e("harness/settings-cases.js");
    for (const language of LANGUAGES) {
      const result = settingsOf(settingsView(newSettingsState(), language));
      const all = result.pages.flatMap((one) => fieldsOf(one));
      expect([...new Set(all.map((item) => kindOf(item)))].sort(), language).toEqual(["boolean", "choice", "number"]);
      expect(result.pages.map((one) => one.id)).toEqual(["sample_general", "sample_when"]);
      expect(all.some((item) => item.when.length > 0)).toBe(true);
      expect(all.some((item) => kindOf(item) === "choice" && item.value === null)).toBe(true);
    }
  });

  it("the sample plugin answers as the commands do: revisions, refusals, the codes", async () => {
    const { settingsCommand, newSettingsState, SETTINGS_COMMAND, SETTINGS_SAVE_COMMAND } = await loadE2e("harness/settings-cases.js");
    const state = newSettingsState();
    const ask = (message: Raw, caseName = "plain"): Promise<any> => settingsCommand(message, state, caseName, "en");
    expect((await ask({ type: SETTINGS_COMMAND })).pages).toHaveLength(2);
    const whole = { type: SETTINGS_SAVE_COMMAND, revision: "rev-1", page: "sample_when", values: { alpha: 0.45, beta: 5 } };
    expect(await ask({ ...whole, values: { ...whole.values, alpha: 9 } })).toMatchObject({ saved: false, errors: { alpha: expect.any(String) } });
    expect(await ask({ ...whole, values: { ...whole.values, stray: 1 } })).toMatchObject({ saved: false, errors: { stray: expect.any(String) } });
    expect(await ask({ ...whole, page: "sample_extra" }).catch((error: unknown) => error)).toMatchObject({ code: "bad_page" });
    expect(await ask({ ...whole, revision: "old" }).catch((error: unknown) => error)).toMatchObject({ code: "changed" });
    expect(state.revision).toBe("rev-1");
    const done = await ask(whole);
    expect(done.saved).toBe(true);
    expect(done.view.revision).toBe("rev-2");
    expect(done.view.pages[1].sections[0].fields[0].value).toBe(0.45);
    expect(await ask(whole).catch((error: unknown) => error)).toMatchObject({ code: "changed" });
    expect(await ask(whole, "unauthorized").catch((error: unknown) => error)).toMatchObject({ code: "unauthorized" });
    expect(await ask({ type: SETTINGS_COMMAND }, "not_running").catch((error: unknown) => error)).toMatchObject({ code: "not_running" });
    expect(await ask({ ...whole, revision: "rev-2" }, "changed").catch((error: unknown) => error)).toMatchObject({ code: "changed" });
  });

  it.each(LANGUAGES)("the page and the sample plugin together (%s): typed, refused, corrected, saved; a choice; the codes", async (language) => {
    const { settingsCommand, newSettingsState } = await loadE2e("harness/settings-cases.js");
    for (const caseName of ["plain", "unauthorized", "not_running", "changed"]) {
      const state = newSettingsState();
      const messages: Message[] = [];
      const hass = {
        language,
        callWS: async (message: Message): Promise<unknown> => {
          messages.push(message);
          return settingsCommand(message, state, caseName, language);
        },
      } as unknown as Hass;
      const element = await show(hass);
      if (caseName === "unauthorized") {
        expect(drawn(element)).toContain(S("unauthorized", language));
        continue;
      }
      if (caseName === "not_running") {
        expect(drawn(element)).toContain(T(language)("dashboard.not_running"));
        continue;
      }
      await type(element, "alpha", "9");
      await save(element, "sample_when");
      if (caseName === "changed") {
        expect(drawn(element)).toContain(S("changed", language));
        expect(drawn(element)).not.toContain(S("saved", language));
        continue;
      }
      expect(card(element, "sample_when").querySelector('[data-field="alpha"] .error')?.textContent?.trim()).not.toBe("");
      expect(card(element, "sample_when").querySelector('[data-field="alpha"] .error')).not.toBeNull();
      await type(element, "alpha", "0,45");
      await save(element, "sample_when");
      expect(drawn(element)).toContain(S("saved", language));
      expect(messages.filter((one) => one.type === SAVE_COMMAND).at(-1)).toMatchObject({ revision: "rev-1", page: "sample_when", values: { alpha: 0.45, beta: 5 } });
      expect(root(element).querySelector('[data-field="own"]')).toBeNull();
      await choose(element, "choice", 1);
      expect(root(element).querySelector('[data-field="own"]')).not.toBeNull();
    }
  });
});
