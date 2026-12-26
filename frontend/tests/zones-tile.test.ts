// @vitest-environment happy-dom
/// <reference types="node" />
// The zones tile that takes the place of the dashboard's "Thermostats" tile (plan J §D.7; its texts, B.6).
// First what it says as a pure function (`tileCard`): the votes from the plugin's answer, off and
// unavailable and the alerts from Home Assistant's states, the plugin silent, no thermostat, the Polish
// plurals, a zone's name that is markup. Then the element as the dashboard mounts it, with a fake Home
// Assistant, in both languages. The data here is built in the tests, not read from the shared answers.
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { Hass } from "@vtherm/dashboard-sdk";
import { createFakeHass, type FakeHass, type FakeHost } from "@vtherm/dashboard-sdk/testing";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { vtThermostats, type AlertId, type Condition, type Thermostat } from "../src/alerts";
import { viewOf, type Shown } from "../src/answer";
import { tileCard, type TileCard } from "../src/zones_tile";
import { hostWithNatives } from "./dashboard-host";
import { FIXTURES } from "./fixtures";
import { LANGUAGES, translator, type Language } from "./support";

const ZONES_TAG = "vtherm-fine-grained-demand-zones";
const COMMAND = "vtherm_fine_grained_demand/dashboard";

// ------------------------------------------------------------------------------------ the data

interface RowSpec {
  id: string;
  title?: string;
  state?: string | null;
  role?: string | null;
  extra?: Record<string, unknown>;
}

function zoneRow(spec: RowSpec): Record<string, unknown> {
  return {
    id: spec.id,
    title: spec.title ?? spec.id,
    state: spec.state === undefined ? "none" : spec.state,
    role: spec.role === undefined ? "quiet" : spec.role,
    rule: "none",
    blocked: null,
    problem: null,
    alone: false,
    demand: 50,
    shortfall: 0.5,
    waiting_min: null,
    ...spec.extra,
  };
}

/** An answer of the plugin with the given zones; `patch` replaces parts of it. */
function answer(rows: RowSpec[], patch: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    answer: "heat",
    reason: "requests",
    control: "active",
    unit: "°C",
    zones: rows.map(zoneRow),
    others: [],
    issues: [],
    house: { requests: 1.5, power_w: null },
    limits: {
      call_on: 1,
      call_off: 0,
      power_on_w: null,
      power_off_w: null,
      demand_on: 95,
      demand_off: 10,
      demand_rule: true,
      wait_on: 0.3,
      wait_min: 10,
      very_cold_on: 2,
      partial_on: 0.25,
    },
    ...patch,
  };
}

function viewShown(rows: RowSpec[], patch: Record<string, unknown> = {}): Shown {
  return { kind: "view", view: viewOf(answer(rows, patch)) };
}

function thermostat(entryId: string | null, condition: Condition = "idle", alerts: AlertId[] = [], title = entryId ?? "unnamed"): Thermostat {
  return { entityId: `climate.${entryId ?? "none"}`, entryId, title, condition, alerts };
}

const counted = (id: string, state: "full" | "partial", title?: string): RowSpec => ({ id, title, state, role: "counted" });

/** The tile's card for what it is given, in a language. */
function card(shown: Shown, thermostats: Thermostat[], language: Language = "en", showTotal = false): TileCard {
  return tileCard(shown, thermostats, translator(language), language, showTotal);
}

/** Every text of a card, as one list (kinds and entity ids are names, not words). */
function words(value: TileCard): string[] {
  const found: string[] = [];
  const walk = (one: unknown, key = ""): void => {
    if (typeof one === "string") {
      if (!["kind", "id", "entityId", "tone"].includes(key)) found.push(one);
    } else if (Array.isArray(one)) one.forEach((item) => walk(item, key));
    else if (typeof one === "object" && one !== null) for (const [name, item] of Object.entries(one)) walk(item, name);
  };
  walk(value);
  return found;
}

const kinds = (value: TileCard): [string, number][] => value.segments.map((one) => [one.kind, one.count]);
const labels = (value: TileCard): string[] => value.segments.map((one) => `${one.label} ${one.count}`);

const VOTE_LABELS: Record<Language, Record<string, string>> = {
  en: { full: "Full vote", half: "Half vote", none: "No vote", unknown: "Not known", heating: "Heating", idle: "Not heating", off: "Off", unavailable: "Unavailable" },
  pl: { full: "Cały głos", half: "Pół głosu", none: "Bez głosu", unknown: "Nie wiadomo", heating: "Grzeją", idle: "Nie grzeją", off: "Wyłączone", unavailable: "Niedostępne" },
};

// ----------------------------------------------------------------------------------- the votes

describe.each(LANGUAGES)("the votes from the plugin's answer (%s)", (language) => {
  const say = VOTE_LABELS[language];

  /** The plan's sketch: five thermostats, three of them heating, one off, one unavailable. */
  const sketch = (): { shown: Shown; thermostats: Thermostat[] } => ({
    shown: viewShown([counted("a", "full"), counted("b", "partial"), { id: "c" }]),
    thermostats: [
      thermostat("a", "heating"),
      thermostat("b", "heating"),
      thermostat("c", "heating"),
      thermostat("d", "off"),
      thermostat("e", "unavailable"),
    ],
  });

  it("the plan's sketch: a full vote, a half, none, one off, one unavailable, in that order", () => {
    const { shown, thermostats } = sketch();
    const result = card(shown, thermostats, language);
    expect(kinds(result)).toEqual([["full", 1], ["half", 1], ["none", 1], ["off", 1], ["unavailable", 1]]);
    expect(labels(result)).toEqual([`${say["full"]} 1`, `${say["half"]} 1`, `${say["none"]} 1`, `${say["off"]} 1`, `${say["unavailable"]} 1`]);
    expect(result.note).toBeNull();
    expect(result.alerts).toEqual([]);
  });

  it("the head counts the thermostats and, from Home Assistant's states, those that heat", () => {
    const { shown, thermostats } = sketch();
    expect(card(shown, thermostats, "en").head).toBe("5 thermostats, heating: 3");
    expect(card(shown, thermostats, "pl").head).toBe("5 termostatów, grzeją: 3");
  });

  it("the heating count is Home Assistant's, not the votes': a vote of a thermostat that is not heating is not heating", () => {
    const shown = viewShown([counted("a", "full"), counted("b", "full")]);
    const result = card(shown, [thermostat("a", "idle"), thermostat("b", "idle")], language);
    expect(result.head).toBe(language === "en" ? "2 thermostats, heating: 0" : "2 termostaty, grzeją: 0");
    expect(kinds(result)).toEqual([["full", 2]]);
  });

  it("the bar's words for a reader who cannot see it name every part with its count", () => {
    const { shown, thermostats } = sketch();
    const result = card(shown, thermostats, language);
    expect(result.barLabel).not.toBeNull();
    for (const kind of ["full", "half", "none", "off", "unavailable"]) expect(result.barLabel).toContain(`${say[kind]}: 1`);
    expect(result.barLabel).not.toContain(say["unknown"]);
  });

  it("only the parts that have a thermostat in them", () => {
    const shown = viewShown([counted("a", "full"), counted("b", "full")]);
    const result = card(shown, [thermostat("a", "heating"), thermostat("b", "heating")], language);
    expect(kinds(result)).toEqual([["full", 2]]);
  });

  it("a zone that asks but does not count has no vote: closed, still opening, opening not known, held back", () => {
    for (const role of ["closed", "opening", "opening_unknown", "joins"]) {
      const shown = viewShown([{ id: "a", state: "full", role }]);
      expect(kinds(card(shown, [thermostat("a", "heating")], language)), role).toEqual([["none", 1]]);
    }
  });

  it("a zone the plugin skips, or that is quiet, has no vote", () => {
    for (const [state, role] of [["skipped", "skipped"], ["none", "quiet"], ["none", "counted"], ["skipped", "counted"]] as const) {
      const shown = viewShown([{ id: "a", state, role }]);
      expect(kinds(card(shown, [thermostat("a", "idle")], language)), `${state} ${role}`).toEqual([["none", 1]]);
    }
  });

  it("a thermostat outside the boiler's control has no vote: the plugin names it among the others", () => {
    const shown = viewShown([counted("a", "full")], { others: ["outside"] });
    const result = card(shown, [thermostat("a", "heating"), thermostat("outside", "heating")], language);
    expect(kinds(result)).toEqual([["full", 1], ["none", 1]]);
    expect(result.head).toBe(language === "en" ? "2 thermostats, heating: 2" : "2 termostaty, grzeją: 2");
  });

  it("a thermostat the answer does not name at all (no row, not among the others) is not known, never 'no vote'", () => {
    const shown = viewShown([counted("a", "full")], { others: ["outside"] });
    const result = card(shown, [thermostat("a", "heating"), thermostat("outside", "heating"), thermostat("stranger", "heating")], language);
    expect(kinds(result)).toEqual([["full", 1], ["none", 1], ["unknown", 1]]);
    expect(labels(result)).toEqual([`${say["full"]} 1`, `${say["none"]} 1`, `${say["unknown"]} 1`]);
    expect(result.barLabel).toContain(`${say["unknown"]}: 1`);
  });

  it("a thermostat whose entry is not known (no registry) is not known, never a vote and never 'no vote'", () => {
    const shown = viewShown([counted("a", "full")]);
    expect(kinds(card(shown, [thermostat(null, "heating")], language))).toEqual([["unknown", 1]]);
    expect(kinds(card(viewShown([counted("a", "full")], { others: [""] }), [thermostat(null, "heating")], language))).toEqual([["unknown", 1]]);
  });

  it("a thermostat that is off or unavailable is that, named by the answer or not", () => {
    const shown = viewShown([counted("a", "full")]);
    expect(kinds(card(shown, [thermostat("stranger", "off"), thermostat(null, "unavailable")], language))).toEqual([["off", 1], ["unavailable", 1]]);
  });

  it("a thermostat with a row that says nothing is asked is still 'no vote': the row says so", () => {
    const shown = viewShown([{ id: "a", state: "none", role: "quiet" }]);
    expect(kinds(card(shown, [thermostat("a", "idle")], language))).toEqual([["none", 1]]);
  });

  it("a zone the plugin has and Home Assistant has no thermostat for is not counted", () => {
    const shown = viewShown([counted("a", "full"), counted("ghost", "full")]);
    expect(kinds(card(shown, [thermostat("a", "heating")], language))).toEqual([["full", 1]]);
  });

  it("a row that cannot be read counts as not known, never as a vote", () => {
    const shown = viewShown([
      { id: "a", state: null, role: "unreadable", extra: { problem: "stale" } },
      { id: "b", state: "from_a_later_version", role: "counted" },
      { id: "c", state: 5, role: "counted" } as unknown as RowSpec,
    ]);
    const result = card(shown, [thermostat("a"), thermostat("b"), thermostat("c")], language);
    expect(kinds(result)).toEqual([["unknown", 3]]);
    expect(labels(result)).toEqual([`${say["unknown"]} 3`]);
  });

  it("a thermostat that is off or unavailable is that, whatever the plugin has for it", () => {
    const shown = viewShown([counted("a", "full"), counted("b", "partial"), { id: "c", state: null, role: "unreadable" }]);
    const result = card(shown, [thermostat("a", "off"), thermostat("b", "unavailable"), thermostat("c", "off")], language);
    expect(kinds(result)).toEqual([["off", 2], ["unavailable", 1]]);
  });

  it("a role this page does not know is no vote, and it does not crash", () => {
    const shown = viewShown([{ id: "a", state: "full", role: "invented_later" }, { id: "b", state: "full", role: null }]);
    expect(kinds(card(shown, [thermostat("a"), thermostat("b")], language))).toEqual([["none", 2]]);
  });

  it("two thermostats of one entry (a registry gone wrong) are both read, nothing crashes", () => {
    const shown = viewShown([counted("a", "full")]);
    expect(kinds(card(shown, [thermostat("a", "heating"), thermostat("a", "heating")], language))).toEqual([["full", 2]]);
  });

  it("a plugin row that repeats an id: the later one is read, nothing crashes", () => {
    const shown = viewShown([counted("a", "full"), counted("a", "partial")]);
    const result = card(shown, [thermostat("a", "heating")], language);
    expect(result.segments).toHaveLength(1);
  });

  it("control not active: the votes are shown, and a line says the boiler does not use them", () => {
    const note = language === "en" ? "The boiler does not use these votes now" : "Kocioł nie używa teraz tych głosów";
    for (const control of ["taken", "unsupported", "not_configured", "from_a_later_version"]) {
      const result = card(viewShown([counted("a", "full")], { control }), [thermostat("a", "heating")], language);
      expect(kinds(result), control).toEqual([["full", 1]]);
      expect(result.note?.text, control).toContain(note);
      expect(result.note?.tone, control).toBe("warning");
    }
  });

  it("control active: no such line", () => {
    expect(card(viewShown([counted("a", "full")], { control: "active" }), [thermostat("a", "heating")], language).note).toBeNull();
  });

  it("control waiting (Versatile Thermostat has not asked yet): the votes are shown, a note of its own says they do not decide, no total", () => {
    const text =
      language === "en"
        ? "Versatile Thermostat has not asked the plugin yet, so these votes do not decide"
        : "Versatile Thermostat jeszcze nie zapytał wtyczki, więc te głosy nie decydują";
    const shown = viewShown([counted("a", "full")], { control: "waiting" });
    const result = card(shown, [thermostat("a", "heating")], language, true);
    expect(kinds(result)).toEqual([["full", 1]]);
    expect(result.note?.text).toBe(text);
    expect(result.note?.text).not.toBe(card(viewShown([counted("a", "full")], { control: "taken" }), [thermostat("a", "heating")], language).note?.text);
    expect(result.total).toBeNull();
    expect(words(result).join(" ")).not.toMatch(/dashboard\.|\{\w+\}/);
  });

  it("the other controls keep their own line, not the waiting one", () => {
    for (const control of ["taken", "unsupported", "not_configured", "from_a_later_version"]) {
      const result = card(viewShown([counted("a", "full")], { control }), [thermostat("a", "heating")], language);
      expect(result.note?.text, control).not.toContain(language === "en" ? "has not asked the plugin yet" : "jeszcze nie zapytał");
    }
  });
});

// ----------------------------------------------------------------------------- the plugin silent

describe.each(LANGUAGES)("the plugin gives no answer that can be used (%s)", (language) => {
  const say = VOTE_LABELS[language];
  const thermostats = (): Thermostat[] => [
    thermostat("a", "heating"),
    thermostat("b", "heating"),
    thermostat("c", "idle"),
    thermostat("d", "off"),
    thermostat("e", "unavailable"),
  ];
  /** An answer that asks for votes: it must not be shown as votes while the plugin does not decide. */
  const asking = [counted("a", "full"), counted("b", "partial"), { id: "c" }];

  const silent: [string, Shown][] = [
    ["not running", { kind: "not_running" }],
    ["not readable", { kind: "unreadable" }],
    ["still loading", { kind: "loading" }],
    ["a deferred answer", viewShown(asking, { answer: "defer", reason: "not_readable", house: null })],
    ["a deferred answer that still has zones asking", viewShown(asking, { answer: "defer", reason: "no_zone_data" })],
    ["a failed evaluation", viewShown(asking, { answer: "defer", reason: "evaluation_failed", house: null })],
    ["a failed evaluation whose answer says heat", viewShown(asking, { answer: "heat", reason: "evaluation_failed", house: null })],
  ];

  it.each(silent)("%s: heating, not heating, off, unavailable, from Home Assistant, and no votes", (_name, shown) => {
    const result = card(shown, thermostats(), language);
    expect(kinds(result)).toEqual([["heating", 2], ["idle", 1], ["off", 1], ["unavailable", 1]]);
    expect(labels(result)).toEqual([`${say["heating"]} 2`, `${say["idle"]} 1`, `${say["off"]} 1`, `${say["unavailable"]} 1`]);
    const all = words(result).join(" ");
    for (const vote of ["full", "half", "none", "unknown"]) expect(all).not.toContain(`${say[vote]}: `);
    expect(result.barLabel).not.toContain(say["full"]);
    expect(result.head).toBe(language === "en" ? "5 thermostats, heating: 2" : "5 termostatów, grzeją: 2");
  });

  it.each(silent)("%s: no total line, even where it is asked for", (_name, shown) => {
    expect(card(shown, thermostats(), language, true).total).toBeNull();
  });

  it.each(silent)("%s: says why, in words, and the counts are marked as Home Assistant's", (_name, shown) => {
    const result = card(shown, thermostats(), language);
    expect(result.note).not.toBeNull();
    expect(result.note?.text).not.toBe("");
    expect(result.note?.text).not.toMatch(/^dashboard\./);
  });

  it("not running: Versatile Thermostat decides, said so", () => {
    const text = card({ kind: "not_running" }, thermostats(), language).note?.text;
    expect(text).toBe(
      language === "en"
        ? "The plugin is not running, Versatile Thermostat decides. The counts are from Home Assistant"
        : "Wtyczka nie działa, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta",
    );
  });

  it("a deferred answer: the plugin gives no answer, Versatile Thermostat decides", () => {
    const text = card(silent[3]![1], thermostats(), language).note?.text;
    expect(text).toContain(language === "en" ? "gives no answer now, Versatile Thermostat decides" : "nie daje teraz odpowiedzi, decyduje Versatile Thermostat");
  });

  it("a failed evaluation: the answer cannot be read, whatever code it has", () => {
    const text = card(silent[5]![1], thermostats(), language).note?.text;
    expect(text).toContain(language === "en" ? "cannot be read now" : "Nie da się teraz odczytać");
    expect(card(silent[6]![1], thermostats(), language).note?.text).toBe(text);
  });

  it("while it loads, the note says so and the counts are Home Assistant's", () => {
    expect(card({ kind: "loading" }, thermostats(), language).note?.text).toBe(language === "en" ? "Loading…" : "Ładowanie…");
  });

  it("the alerts and the off and unavailable counts do not wait for the plugin", () => {
    const sick = [thermostat("a", "heating", ["safety_detected"], "Zone A"), thermostat("b", "unavailable")];
    for (const [, shown] of silent) {
      const result = card(shown, sick, language);
      expect(result.alerts.map((one) => [one.zone, one.id]), JSON.stringify(shown)).toEqual([["Zone A", "safety_detected"]]);
      expect(kinds(result)).toEqual([["heating", 1], ["unavailable", 1]]);
    }
  });
});

// ------------------------------------------------------------------------------------- the total

describe.each(LANGUAGES)("the line with the sum of the votes (%s)", (language) => {
  const rows = [counted("a", "full"), counted("b", "partial")];
  const both = (): Thermostat[] => [thermostat("a", "heating"), thermostat("b", "heating")];
  const text = (requests: string): string =>
    language === "en" ? `Together ${requests} votes, the boiler starts from 1` : `Razem głosów: ${requests}, kocioł rusza od 1`;

  it("is off by default: the house tile gives it", () => {
    expect(card(viewShown(rows), both(), language).total).toBeNull();
  });

  it("asked for, with the plugin deciding: the sum and where the boiler starts", () => {
    expect(card(viewShown(rows), both(), language, true).total).toBe(text(language === "en" ? "1.5" : "1,5"));
  });

  it("a sum of nothing is 0, not nothing", () => {
    const shown = viewShown(rows, { house: { requests: 0, power_w: null } });
    expect(card(shown, both(), language, true).total).toBe(text("0"));
  });

  it("not where the answer is not the one the boiler follows", () => {
    for (const control of ["taken", "unsupported", "not_configured"]) {
      expect(card(viewShown(rows, { control }), both(), language, true).total, control).toBeNull();
    }
  });

  it("not where the sum is not known: the check failed, a figure that is not a number, no start threshold", () => {
    expect(card(viewShown(rows, { house: null }), both(), language, true).total).toBeNull();
    for (const bad of [null, "1.5", Number.NaN, Number.POSITIVE_INFINITY]) {
      expect(card(viewShown(rows, { house: { requests: bad, power_w: null } }), both(), language, true).total, String(bad)).toBeNull();
    }
    const limits = { ...(answer(rows)["limits"] as object), call_on: null };
    expect(card(viewShown(rows, { limits }), both(), language, true).total).toBeNull();
  });

  it("never shows NaN, null or undefined", () => {
    const shown = viewShown(rows, { house: { requests: Number.NaN, power_w: null } });
    expect(words(card(shown, both(), language, true)).join(" ")).not.toMatch(/NaN|null|undefined|\{/);
  });
});

// ----------------------------------------------------------------------------- no thermostat

describe.each(LANGUAGES)("no thermostat (%s)", (language) => {
  const none = language === "en" ? "No Versatile Thermostat thermostat found" : "Nie znaleziono termostatów Versatile Thermostat";

  it.each([
    ["with an answer", viewShown([counted("a", "full")])],
    ["without one", { kind: "not_running" } as Shown],
    ["loading", { kind: "loading" } as Shown],
  ])("%s: it says so, with no bar and no alert", (_name, shown) => {
    const result = card(shown, [], language);
    expect(result.head).toBe(none);
    expect(result.segments).toEqual([]);
    expect(result.barLabel).toBeNull();
    expect(result.alerts).toEqual([]);
    expect(result.total).toBeNull();
  });

  it("says no count of thermostats and no 'heating'", () => {
    expect(card(viewShown([]), [], language).head).not.toMatch(/\d/);
  });
});

// -------------------------------------------------------------------------------- the plurals

describe("the count of thermostats in the language's own plural", () => {
  const heads = (count: number, language: Language): string =>
    card({ kind: "not_running" }, Array.from({ length: count }, (_, i) => thermostat(`z${i}`, "idle")), language).head;

  it.each([
    [1, "1 termostat"],
    [2, "2 termostaty"],
    [3, "3 termostaty"],
    [4, "4 termostaty"],
    [5, "5 termostatów"],
    [12, "12 termostatów"],
    [14, "14 termostatów"],
    [21, "21 termostatów"],
    [22, "22 termostaty"],
    [24, "24 termostaty"],
    [25, "25 termostatów"],
    [112, "112 termostatów"],
  ])("Polish %i: %s", (count, expected) => {
    expect(heads(count, "pl")).toBe(`${expected}, grzeją: 0`);
  });

  it.each([
    [1, "1 thermostat"],
    [2, "2 thermostats"],
    [5, "5 thermostats"],
    [22, "22 thermostats"],
  ])("English %i: %s", (count, expected) => {
    expect(heads(count, "en")).toBe(`${expected}, heating: 0`);
  });

  it("a language the catalogs lack, or a tag Intl refuses: English forms, no crash", () => {
    for (const language of ["xx", "de", "", "not a tag!", "pl_PL", "en-GB"]) {
      const result = tileCard({ kind: "not_running" }, [thermostat("a"), thermostat("b")], translator("en"), language);
      expect(result.head, language).toContain("2");
      expect(result.head, language).not.toMatch(/undefined|NaN|\{/);
    }
  });
});

// ---------------------------------------------------------------------------------- the alerts

const ALERT_WORDS: Record<AlertId, Record<Language, string>> = {
  safety_detected: { en: "safety mode", pl: "tryb bezpieczny" },
  heating_failure: { en: "heating failure", pl: "awaria grzania" },
  cooling_failure: { en: "cooling failure", pl: "awaria chłodzenia" },
  underlying_unavailable: { en: "equipment unavailable", pl: "niedostępne urządzenie" },
  overpowering_detected: { en: "too much power drawn", pl: "za duży pobór mocy" },
  not_ready: { en: "thermostat not ready", pl: "termostat niegotowy" },
  inhibition: { en: "control withdrawn by a plugin", pl: "wtyczka wstrzymała sterowanie" },
};
const IDS = Object.keys(ALERT_WORDS) as AlertId[];

describe.each(LANGUAGES)("the alerts (%s)", (language) => {
  const quiet: Shown = { kind: "not_running" };

  it.each(IDS)("%s: the zone's name, a link to its thermostat, the words of the plan's table", (id) => {
    const result = card(quiet, [thermostat("a", "idle", [id], "Hall")], language);
    expect(result.alerts).toHaveLength(1);
    expect(result.alerts[0]).toMatchObject({ entityId: "climate.a", id, zone: "Hall", alert: ALERT_WORDS[id][language] });
    expect(result.alerts[0]?.kind).toBe(["safety_detected", "heating_failure", "cooling_failure", "underlying_unavailable"].includes(id) ? "error" : "warning");
  });

  it("errors first, then warnings; within a kind by the zone's name", () => {
    const thermostats = [
      thermostat("w1", "idle", ["not_ready"], "Attic"),
      thermostat("e1", "idle", ["heating_failure"], "Zebra room"),
      thermostat("w2", "idle", ["inhibition"], "Bath"),
      thermostat("e2", "idle", ["safety_detected"], "Garage"),
    ];
    expect(card(quiet, thermostats, language).alerts.map((one) => [one.kind, one.zone])).toEqual([
      ["error", "Garage"],
      ["error", "Zebra room"],
      ["warning", "Attic"],
      ["warning", "Bath"],
    ]);
  });

  it("a zone with an error and a warning is listed twice, the error first", () => {
    const result = card(quiet, [thermostat("a", "idle", ["safety_detected", "not_ready"], "Hall"), thermostat("b", "idle", ["inhibition"], "Aaa")], language);
    expect(result.alerts.map((one) => [one.zone, one.id])).toEqual([["Hall", "safety_detected"], ["Aaa", "inhibition"], ["Hall", "not_ready"]]);
  });

  it("the zone is named as the plugin names it where it has the zone, else as Home Assistant does", () => {
    const shown = viewShown([{ id: "a", title: "Living room (plugin)" }]);
    const result = card(shown, [thermostat("a", "idle", ["not_ready"], "Living room (entity)"), thermostat("b", "idle", ["not_ready"], "Entity only")], language);
    expect(result.alerts.map((one) => one.zone).sort()).toEqual(["Entity only", "Living room (plugin)"]);
  });

  it("never says that there is no alert: with none, the list is empty and no text mentions it", () => {
    for (const shown of [quiet, viewShown([counted("a", "full")])]) {
      const result = card(shown, [thermostat("a", "heating")], language);
      expect(result.alerts).toEqual([]);
      expect(words(result).join(" ")).not.toMatch(/no alert|brak alert|bez alert|no problem|brak problem/i);
    }
  });

  it("an alert this page has no words for is left out, the others stay, nothing crashes", () => {
    const sick = thermostat("a", "idle", ["safety_detected", "from_a_later_version" as AlertId, "not_ready"], "Hall");
    const result = card(quiet, [sick], language);
    expect(result.alerts.map((one) => one.id)).toEqual(["safety_detected", "not_ready"]);
  });

  it("an unavailable thermostat is counted, not alerted", () => {
    const result = card(quiet, [thermostat("a", "unavailable", [], "Hall")], language);
    expect(result.alerts).toEqual([]);
    expect(kinds(result)).toEqual([["unavailable", 1]]);
  });

  it("the counts do not change with alerts: a thermostat in alert is counted as it is", () => {
    const plain = card(quiet, [thermostat("a", "heating")], language);
    const sick = card(quiet, [thermostat("a", "heating", ["safety_detected"])], language);
    expect(sick.head).toBe(plain.head);
    expect(kinds(sick)).toEqual(kinds(plain));
  });
});

describe("a zone's name that is markup", () => {
  const MARKUP = "<img src=x onerror=alert(1)>Bath <b>& \"co\"</b> {zone} {0}";

  it("stays text in the card, and is in no translated sentence", () => {
    const result = card({ kind: "not_running" }, [thermostat("a", "idle", ["safety_detected"], MARKUP)], "en");
    expect(result.alerts[0]?.zone).toBe(MARKUP);
    expect(result.alerts[0]?.alert).toBe("safety mode");
    for (const text of [result.title, result.head, result.barLabel ?? "", result.note?.text ?? "", ...result.segments.map((one) => one.label)]) {
      expect(text).not.toContain("<img");
    }
  });

  it("the name of the plugin's own row is as safe", () => {
    const shown = viewShown([{ id: "a", title: MARKUP }]);
    const result = card(shown, [thermostat("a", "idle", ["not_ready"], "x")], "pl");
    expect(result.alerts[0]?.zone).toBe(MARKUP);
  });
});

// ------------------------------------------------------------------------------- the element

let host: FakeHost;

beforeAll(async () => {
  host = hostWithNatives();
  await import("../src/dashboard");
});

const mounted: HTMLElement[] = [];

afterEach(() => {
  for (const element of mounted.splice(0)) element.remove();
  vi.useRealTimers();
});

interface Entry {
  id: string;
  name: string;
  state?: string;
  action?: string;
  attributes?: Record<string, unknown>;
}

/** Versatile Thermostat's `climate` entities as it publishes them, each with its device and entry. */
function house(entries: Entry[], language = "en"): FakeHass {
  const hass = createFakeHass({ language });
  for (const entry of entries) {
    const entity = `climate.${entry.id}`;
    hass.setDevice({ id: `dev-${entry.id}`, identifiers: [["versatile_thermostat", entry.id]] });
    hass.setEntity({ entity_id: entity, platform: "versatile_thermostat", device_id: `dev-${entry.id}` });
    hass.setState(entity, entry.state ?? "heat", {
      friendly_name: entry.name,
      hvac_action: entry.action ?? "idle",
      is_ready: true,
      configuration: { is_used_by_central_boiler: true },
      safety_manager: { safety_state: "off" },
      heating_failure_detection_manager: { heating_failure_state: "off", cooling_failure_state: "off" },
      specific_states: { messages: [], unavailable_underlying_entities: [], inhibition: { inhibited: false } },
      ...entry.attributes,
    });
  }
  return hass;
}

function plugin(hass: FakeHass, respond: () => unknown): { asked: () => number } {
  let asked = 0;
  hass.setWebSocketHandler((message) => {
    if (message["type"] !== COMMAND) throw { code: "unknown_command", message: String(message["type"]) };
    asked += 1;
    return respond();
  });
  return { asked: () => asked };
}

async function settle(element: HTMLElement): Promise<void> {
  for (let i = 0; i < 30; i += 1) await Promise.resolve();
  await (element as HTMLElement & { updateComplete?: Promise<unknown> }).updateComplete;
  for (let i = 0; i < 30; i += 1) await Promise.resolve();
}

async function show(hass: Hass, props: Record<string, unknown> = {}): Promise<HTMLElement> {
  const element = document.createElement(ZONES_TAG);
  Object.assign(element, { hass, narrow: false, language: hass.language, ...props });
  document.body.append(element);
  mounted.push(element);
  await settle(element);
  return element;
}

const drawn = (element: HTMLElement): string => (element.shadowRoot?.textContent ?? "").replace(/\s+/g, " ").trim();

const ENTRIES: Entry[] = [
  { id: "a", name: "Living room", action: "heating" },
  { id: "b", name: "Bath", action: "heating" },
  { id: "c", name: "Garage" },
  { id: "d", name: "Study", state: "off" },
  { id: "e", name: "Attic", state: "unavailable" },
];

describe("the element", () => {
  it("is defined, and the dashboard's tile for it is the one that took the summary's place", () => {
    expect(customElements.get(ZONES_TAG)).toBeDefined();
    expect(host.resolved("global_widget").map((entry) => entry.id)).toContain("vtherm_fine_grained_demand.widget.zones");
  });

  it("draws the votes from the plugin and the rest from Home Assistant, in English", async () => {
    const hass = house(ENTRIES);
    plugin(hass, () => answer([counted("a", "full"), counted("b", "partial"), { id: "c" }]));
    const text = drawn(await show(hass));
    expect(text).toContain("Zones");
    expect(text).toContain("5 thermostats, heating: 2");
    for (const part of ["Full vote 1", "Half vote 1", "No vote 1", "Off 1", "Unavailable 1"]) expect(text).toContain(part);
  });

  it("draws it in Polish, in the profile's language", async () => {
    const hass = house(ENTRIES, "pl");
    plugin(hass, () => answer([counted("a", "full"), counted("b", "partial"), { id: "c" }]));
    const text = drawn(await show(hass));
    expect(text).toContain("Strefy");
    expect(text).toContain("5 termostatów, grzeją: 2");
    for (const part of ["Cały głos 1", "Pół głosu 1", "Bez głosu 1", "Wyłączone 1", "Niedostępne 1"]) expect(text).toContain(part);
  });

  it("draws no total by default, and the sum where it is asked for", async () => {
    const hass = house(ENTRIES);
    plugin(hass, () => answer([counted("a", "full"), counted("b", "partial"), { id: "c" }]));
    expect(drawn(await show(hass))).not.toContain("Together");
    expect(drawn(await show(hass, { showTotal: true }))).toContain("Together 1.5 votes, the boiler starts from 1");
  });

  it("says that there is no alert in no case, with alerts or without", async () => {
    const hass = house(ENTRIES);
    plugin(hass, () => answer([counted("a", "full")]));
    expect(drawn(await show(hass))).not.toMatch(/no alert/i);
    expect(drawn(await show(hass))).not.toContain("Alerts");
  });

  it("lists the alerts of the thermostats, errors first, each a link that opens the thermostat's dialog", async () => {
    const hass = house([
      { id: "a", name: "Living room", attributes: { is_ready: false } },
      { id: "b", name: "Bath", attributes: { safety_manager: { safety_state: "on" } } },
    ]);
    plugin(hass, () => answer([counted("a", "full", "Living room"), counted("b", "partial", "Bath")]));
    const element = await show(hass);
    const buttons = [...(element.shadowRoot?.querySelectorAll("button.alert") ?? [])] as HTMLButtonElement[];
    expect(buttons.map((one) => one.textContent?.replace(/\s+/g, " ").trim())).toEqual(["Bath: safety mode", "Living room: thermostat not ready"]);
    expect(buttons[0]?.classList.contains("error")).toBe(true);
    expect(buttons[1]?.classList.contains("warning")).toBe(true);
    const opened: unknown[] = [];
    document.body.addEventListener("hass-more-info", (event) => opened.push((event as CustomEvent).detail));
    buttons[0]?.click();
    buttons[1]?.click();
    expect(opened).toEqual([{ entityId: "climate.b" }, { entityId: "climate.a" }]);
  });

  it("a zone's name that is markup is drawn as text: no element comes of it", async () => {
    const markup = "<img src=x onerror=alert(1)><b>Bath</b>";
    const hass = house([{ id: "a", name: markup, attributes: { is_ready: false } }]);
    plugin(hass, () => answer([counted("a", "full", markup)]));
    const element = await show(hass);
    const root = element.shadowRoot as ShadowRoot;
    expect(root.querySelector("img")).toBeNull();
    expect(root.querySelector("b")).toBeNull();
    expect(root.textContent).toContain(markup);
    expect(root.innerHTML).not.toContain("<img");
  });

  it("the plugin is not running: the counts are Home Assistant's and say so, in both languages", async () => {
    for (const [language, note, head] of [
      ["en", "The plugin is not running, Versatile Thermostat decides", "5 thermostats, heating: 2"],
      ["pl", "Wtyczka nie działa, decyduje Versatile Thermostat", "5 termostatów, grzeją: 2"],
    ] as const) {
      const hass = house(ENTRIES, language);
      plugin(hass, () => {
        throw { code: "not_running", message: "off" };
      });
      const text = drawn(await show(hass));
      expect(text, language).toContain(note);
      expect(text, language).toContain(head);
    }
  });

  it("an answer that cannot be read, or the command refused another way: the same counts, another line", async () => {
    const hass = house(ENTRIES);
    plugin(hass, () => ({ nothing: "useful" }));
    const text = drawn(await show(hass));
    expect(text).toContain("5 thermostats, heating: 2");
    expect(text).toContain("cannot be read now");
    expect(text).not.toContain("Full vote");
  });

  it("a plugin that defers: no votes, the counts are Home Assistant's", async () => {
    const hass = house(ENTRIES);
    plugin(hass, () => answer([counted("a", "full")], { answer: "defer", reason: "not_readable", house: null }));
    const text = drawn(await show(hass));
    expect(text).toContain("gives no answer now, Versatile Thermostat decides");
    expect(text).not.toContain("Full vote");
    expect(text).toContain("Heating 2");
  });

  it("no thermostat: it says so, and draws no bar", async () => {
    const hass = createFakeHass();
    plugin(hass, () => answer([]));
    const element = await show(hass);
    expect(drawn(element)).toContain("No Versatile Thermostat thermostat found");
    expect(element.shadowRoot?.querySelector(".bar")).toBeNull();
  });

  it("a climate entity of another integration is not counted", async () => {
    const hass = house([{ id: "a", name: "Mine" }]);
    hass.setEntity({ entity_id: "climate.other", platform: "generic_thermostat" });
    hass.setState("climate.other", "heat", { friendly_name: "Other", hvac_action: "heating" });
    plugin(hass, () => answer([counted("a", "full")]));
    expect(drawn(await show(hass))).toContain("1 thermostat, heating: 0");
  });

  it("follows the states without asking the plugin again, and draws what changed", async () => {
    const hass = house([{ id: "a", name: "Living room" }]);
    const server = plugin(hass, () => answer([counted("a", "full", "Living room")]));
    const element = await show(hass);
    expect(drawn(element)).toContain("1 thermostat, heating: 0");
    expect(server.asked()).toBe(1);
    hass.setState("climate.a", "heat", { friendly_name: "Living room", hvac_action: "heating", configuration: { is_used_by_central_boiler: true }, specific_states: { messages: ["not_ready"] } });
    (element as unknown as { hass: Hass }).hass = { ...hass, states: { ...hass.states } } as unknown as Hass;
    await settle(element);
    expect(drawn(element)).toContain("1 thermostat, heating: 1");
    expect(drawn(element)).toContain("Living room: thermostat not ready");
    expect(server.asked()).toBe(1);
  });

  it("an unavailable thermostat is counted, not alerted, though its last attributes held an alert", async () => {
    const hass = house([{ id: "a", name: "Living room", state: "unavailable", attributes: { is_ready: false } }]);
    plugin(hass, () => answer([counted("a", "full")]));
    const element = await show(hass);
    expect(drawn(element)).toContain("Unavailable 1");
    expect(element.shadowRoot?.querySelectorAll("button.alert").length).toBe(0);
  });

  it("a hass without states or registries does not stop it drawing", async () => {
    const hass = createFakeHass();
    plugin(hass, () => answer([]));
    const element = await show(hass);
    (element as unknown as { hass: unknown }).hass = { language: "en", callWS: hass.callWS } as unknown;
    await settle(element);
    expect(drawn(element)).toContain("No Versatile Thermostat thermostat found");
  });

  it("colours come from the theme's variables only", async () => {
    const hass = house([{ id: "a", name: "Hall" }]);
    plugin(hass, () => answer([counted("a", "full")]));
    const element = await show(hass);
    const styles = (element.constructor as unknown as { styles: { cssText: string } }).styles.cssText;
    expect(styles).toContain("var(--");
    expect(styles).not.toMatch(/#[0-9a-fA-F]{3,8}\b/);
    expect(styles).not.toMatch(/\brgba?\(/);
  });
});

// ------------------------------------------------------------------------ the browser test's words

describe("what the browser test expects of the tile is what the tile says", () => {
  it("each case's words for the zones tile, in both languages, on the harness's thermostats", async () => {
    const here = dirname(fileURLToPath(import.meta.url));
    const { CASES, CASE_NAMES, EXPECTED, STATE_TWEAKS, THERMOSTATS, allOffAnswer, manyAnswer } = await import(/* @vite-ignore */ join(here, "../e2e/harness/cases.js"));
    // Home Assistant as the harness builds it: each thermostat's climate, its device and the entity registry.
    const states: Record<string, unknown> = {};
    const entities: Record<string, unknown> = {};
    const devices: Record<string, unknown> = {};
    for (const t of THERMOSTATS as { id: string; name: string; climate: string; action: string }[]) {
      const tweak = (STATE_TWEAKS[t.id] ?? {}) as { state?: string; messages?: string[] };
      states[t.climate] = {
        entity_id: t.climate,
        state: tweak.state ?? "heat",
        attributes: {
          friendly_name: t.name,
          hvac_action: t.action,
          configuration: { is_used_by_central_boiler: t.id !== "entry-garage" },
          specific_states: { messages: tweak.messages ?? [] },
        },
      };
      entities[t.climate] = { entity_id: t.climate, platform: "versatile_thermostat", device_id: `device_${t.id}` };
      devices[`device_${t.id}`] = { id: `device_${t.id}`, identifiers: [["versatile_thermostat", t.id]] };
    }
    const found = vtThermostats({ states, entities, devices, language: "en" } as unknown as Hass);
    expect(found).toHaveLength(4);
    for (const name of CASE_NAMES as string[]) {
      const one = CASES[name];
      const shown: Shown =
        one.error !== undefined
          ? { kind: "not_running" }
          : { kind: "view", view: viewOf(one.generate === "many" ? manyAnswer() : one.generate === "all_off" ? allOffAnswer() : FIXTURES[one.fixture as keyof typeof FIXTURES]) };
      for (const language of ["en", "pl"] as const) {
        const result = card(shown, found, language);
        const said = [result.title, result.head, ...result.segments.map((part) => `${part.label} ${part.count}`), result.note?.text ?? "", ...result.alerts.map((line) => `${line.zone}: ${line.alert}`)].join(" | ");
        for (const words of EXPECTED[name].zones[language] as string[]) expect(said, `${name} ${language}`).toContain(words);
      }
    }
  });
});
