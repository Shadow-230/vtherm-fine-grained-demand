// @vitest-environment happy-dom
// The tab's page "Overview" (plan J §D.4): the gauges of the two ways of calling, the list of the zones, and the page
// as the dashboard mounts it (`Object.assign(element, props)` with `hass`, `narrow`, `language`):
// repairs on top, "Now", the gauge, the chart of the last 24 hours and the zones; the two reads kept
// apart (the plugin's answer every 30 s, the record when the page opens and every 5 minutes); the
// plugin not running; a zone's name drawn as text only; both languages and both temperature units.
import type { Hass } from "@vtherm/dashboard-sdk";
import { createFakeHass, type FakeHass } from "@vtherm/dashboard-sdk/testing";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { viewOf, type Shown, type View, type Way } from "../src/answer";
import { HISTORY_REFRESH_MS, clockText } from "../src/history";
import { GAUGE_STYLES, arcPoint, gaugesOf, knownGauges, type Gauge } from "../src/gauge";
import { OVERVIEW_TAG, OverviewPage, defineOverview, zoneRowsOf } from "../src/overview";
import { REFRESH_MS } from "../src/poll";
import { formatted, languageOf, localeOf } from "../src/shared";
import { translations } from "../src/texts";
import { bedroom, living, zoneRow } from "./made-answers";
import { answerOf, shownOf, viewOfSample, type Answer, type SampleName } from "./samples";
import { AT, busyRecord, filledRecord, recordOf, row, temperatureRecord } from "./history-support";

vi.hoisted(() => {
  process.env["TZ"] = "Europe/Warsaw";
});

const DASHBOARD = "vtherm_zone_boiler_demand/dashboard";
const HISTORY = "vtherm_zone_boiler_demand/history";
const CHART_TAG = "vtherm-zone-boiler-demand-chart";

const en = (key: string, params?: Record<string, string | number>) => translations.resolve("en", key, params);
const pl = (key: string, params?: Record<string, string | number>) => translations.resolve("pl", key, params);

beforeAll(() => {
  defineOverview();
});

const mounted: HTMLElement[] = [];

afterEach(() => {
  for (const element of mounted.splice(0)) element.remove();
  vi.useRealTimers();
});

// ----------------------------------------------------------------------------------------- the gauge

type Row = Record<string, unknown>;

/** An answer with these zones and house figures, that Versatile Thermostat follows. */
const viewWith = (zones: Row[], house: Row | null, patch: Answer = {}): View => viewOf(answerOf("heat-together", { zones, house, ...patch }));

const HOUSE = { shortage_fill: null, asked_w: null, threshold_w: 1500, hysteresis_w: 50, end_w: null, ran: false };
/** Open zones by power that ask for so many watts each, of 2000 W, and call the boiler alone from none but VT's threshold. */
const watts = (...asked: unknown[]): Row[] => asked.map((asked_w, at) => bedroom({ id: `w${at}`, asked_w, power_w: 2000, own_limit_w: null }));
/** Open zones by temperature with so much of the start each. */
const shares = (...fill: unknown[]): Row[] => fill.map((one, at) => living({ id: `t${at}`, role: "adds", member: null, holds: false, fill: one }));
const total = (list: unknown[]): number => list.reduce<number>((sum, one) => sum + (typeof one === "number" && one > 0 ? one : 0), 0);

const byPower = (asked: unknown[], house: Row = {}, patch: Answer = {}): View => viewWith(watts(...asked), { ...HOUSE, asked_w: total(asked), ...house }, patch);
const byTemperature = (fill: unknown[], house: Row = {}, patch: Answer = {}): View => viewWith(shares(...fill), { ...HOUSE, shortage_fill: total(fill), ...house }, patch);

const listOf = (view: View, say = en, language = "en"): Gauge[] => gaugesOf(view, say, language)?.list ?? [];
/** The only gauge of a view. */
function gauge(view: View, say = en, language = "en"): Gauge {
  const list = listOf(view, say, language);
  expect(list).toHaveLength(1);
  return list[0] as Gauge;
}

const START = 1 / 2;
/** The least room between the two marks: 8 of the arc's length of 78 π. */
const APART = 8 / (78 * Math.PI);

describe("the gauge by power", () => {
  it("the watts asked for, the start at VT's threshold, the end short of it, and the whole gauge in words", () => {
    const one = gauge(byPower([300, 1200]));
    expect(one).toMatchObject({
      way: "percent",
      title: "By power",
      value: "1500\u00a0W",
      caption: "starts at 1500\u00a0W, stops under 1450\u00a0W",
      label: "By power: 1500\u00a0W; starts at 1500\u00a0W, stops under 1450\u00a0W",
    });
    expect(one.filled).toBeCloseTo(START);
    expect(one.start).toBeCloseTo(START);
    // 50 W are too little of the arc to tell two lines apart: the end stands a little further off than that
    expect(one.end).toBeCloseTo(START - APART);
    expect(gauge(byPower([300, 1200], { hysteresis_w: 300 })).end).toBeCloseTo((1200 / 1500) * START);
  });

  it("in Polish", () => {
    expect(gauge(byPower([300, 700]), pl, "pl")).toMatchObject({
      title: "Według mocy",
      value: "1000\u00a0W",
      caption: "rusza od 1500\u00a0W, staje poniżej 1450\u00a0W",
      label: "Według mocy: 1000\u00a0W; rusza od 1500\u00a0W, staje poniżej 1450\u00a0W",
    });
  });

  it.each([[0, 0], [1, 1 / 3000], [750, 1 / 4], [1500, 1 / 2], [2250, 3 / 4], [2999, 2999 / 3000], [3000, 1], [3001, 1], [123456, 1]])(
    "%s W are said as they are; the arc goes to twice the start and is full from there on",
    (asked, filled) => {
      const one = gauge(byPower([asked]));
      expect(one.value.replace(/\D/g, "")).toBe(String(asked));
      expect(one.filled).toBeCloseTo(filled);
      // the start never moves
      expect(one.start).toBeCloseTo(START);
    },
  );

  it("without a threshold in VT: the watts, that there is none, and no mark", () => {
    for (const threshold_w of [null, 0, Number.NaN, undefined]) {
      const one = gauge(byPower([300, 700], { threshold_w }));
      expect(one, String(threshold_w)).toMatchObject({ value: "1000\u00a0W", start: null, end: null, caption: "no power threshold in VT", label: "By power: 1000\u00a0W; no power threshold in VT" });
      // the arc is all the power of these zones
      expect(one.filled).toBeCloseTo(1000 / 4000);
    }
    expect(gauge(byPower([300], { threshold_w: null }), pl, "pl").caption).toBe("brak progu mocy w VT");
  });

  it("where a zone starts the boiler at fewer watts of its own, the threshold is said to be that of all together", () => {
    const said = (patch: Row, house: Row = {}, say = en, language = "en") => gauge(viewWith([bedroom({ power_w: 2000, asked_w: 90, ...patch }), ...watts(100)], { ...HOUSE, asked_w: 190, ...house }), say, language).caption;
    expect(said({ own_limit_w: 100 })).toBe("starts at 1500\u00a0W together, stops under 1450\u00a0W");
    expect(said({ own_limit_w: 100 }, {}, pl, "pl")).toBe("razem rusza od 1500\u00a0W, staje poniżej 1450\u00a0W");
    // the threshold itself, or a zone that may not call alone, is no other start
    for (const patch of [{ own_limit_w: 1500 }, { own_limit_w: null }, { own_limit_w: 100, may_call: false }]) {
      expect(said(patch), JSON.stringify(patch)).toBe("starts at 1500\u00a0W, stops under 1450\u00a0W");
    }
  });

  it("a zone that asks with a power VT does not give: not known, never 0 W", () => {
    const zone = bedroom({ role: "no_power", asked_w: null, power_w: null });
    expect(gauge(viewWith([zone], { ...HOUSE, asked_w: 0 }))).toMatchObject({ value: "not known", filled: null });
    // others of its way that do ask are still summed
    expect(gauge(viewWith([zone, ...watts(300)], { ...HOUSE, asked_w: 300 }))).toMatchObject({ value: "300\u00a0W" });
  });
});

/** The call by power runs: the sum holds it, down to the start less the hysteresis. */
const RUNS = { ran: true, end_w: 1450 };

describe("the start and the end by power stand before a call and all through it", () => {
  it.each([0, 400, 1449, 1450, 1480, 1500, 1501, 3000, 9000])("%s W: the same two marks and the same words, whether the boiler has run or not", (asked) => {
    for (const patch of [{}, RUNS]) {
      const one = gauge(byPower([asked], patch));
      expect(one.start).toBeCloseTo(START);
      expect(one.end).toBeCloseTo(START - APART);
      expect(one.caption).toBe("starts at 1500\u00a0W, stops under 1450\u00a0W");
      expect(one.label).toBe(`By power: ${asked}\u00a0W; starts at 1500\u00a0W, stops under 1450\u00a0W`);
    }
  });

  it("however small the hysteresis and however large the sum, the two marks stand apart", () => {
    for (const hysteresis_w of [1, 40, 50, 120]) {
      for (const asked of [0, 1800, 4000, 20000, 400000]) {
        const one = gauge(byPower([asked], { hysteresis_w }));
        const [start, end] = [one.start ?? 0, one.end ?? -1];
        expect(end, `${hysteresis_w} ${asked}`).toBeGreaterThan(0);
        expect(start - end).toBeGreaterThanOrEqual(APART - 1e-9);
        expect(one.captions).toEqual([
          { line: "start", text: "starts at 1500\u00a0W" },
          { line: "end", text: `stops under ${1500 - hysteresis_w}\u00a0W` },
        ]);
      }
    }
  });

  it.each<[number, number | null, string, string]>([
    [0, null, "starts at 1500\u00a0W, stops below it", "rusza od 1500\u00a0W, poniżej staje"],
    [1, 1499, "starts at 1500\u00a0W, stops under 1499\u00a0W", "rusza od 1500\u00a0W, staje poniżej 1499\u00a0W"],
    [1499, 1, "starts at 1500\u00a0W, stops under 1\u00a0W", "rusza od 1500\u00a0W, staje poniżej 1\u00a0W"],
    [1500, null, "starts at 1500\u00a0W, stops when nobody asks", "rusza od 1500\u00a0W, staje, gdy nikt nie prosi"],
    [5000, null, "starts at 1500\u00a0W, stops when nobody asks", "rusza od 1500\u00a0W, staje, gdy nikt nie prosi"],
  ])("a hysteresis of %s W", (hysteresis_w, end, english, polish) => {
    for (const ran of [false, true]) {
      const view = byPower([1800], { hysteresis_w, ran, end_w: ran ? Math.max(1500 - hysteresis_w, 0) : null });
      const one = gauge(view);
      expect(one).toMatchObject({ caption: english, label: `By power: 1800\u00a0W; ${english}` });
      expect(one.start).toBeCloseTo(START);
      if (end === null) expect(one.end).toBeNull();
      else expect(one.end).toBeCloseTo(Math.min((end / 1500) * START, START - APART));
      expect(gauge(view, pl, "pl").caption).toBe(polish);
    }
  });

  it.each([null, undefined, Number.NaN, Number.POSITIVE_INFINITY, "50"])("a hysteresis of %s is not known: only the start is said and marked", (hysteresis_w) => {
    const one = gauge(byPower([1800], { hysteresis_w, ...RUNS }));
    expect(one).toMatchObject({ end: null, caption: "starts at 1500\u00a0W" });
    expect(one.start).toBeCloseTo(START);
    expect(gauge(byPower([1800], { hysteresis_w }), pl, "pl").caption).toBe("rusza od 1500\u00a0W");
  });

  it("a deferred answer: how a call by power would end is not said", () => {
    expect(gauge(byPower([1800], {}, { answer: "defer" }))).toMatchObject({ end: null, caption: "starts at 1500\u00a0W" });
  });

  it("in a call that the sum does not hold it ends nothing: only the start is said and marked", () => {
    for (const asked of [120, 1470]) {
      const one = gauge(byPower([asked], { ran: true, end_w: null }));
      expect(one).toMatchObject({ end: null, caption: "starts at 1500\u00a0W", label: `By power: ${asked}\u00a0W; starts at 1500\u00a0W` });
      expect(one.start).toBeCloseTo(START);
    }
    // an end of 0 is one: the sum holds the call until nobody asks
    expect(gauge(byPower([120], { ran: true, end_w: 0, hysteresis_w: 1500 })).caption).toBe("starts at 1500\u00a0W, stops when nobody asks");
  });

  it("where another zone holds the call too, the boiler does not stop at that end: only the hold of the sum is said to end", () => {
    const own = bedroom({ role: "calls", member: "caller", holds: true, own_limit_w: 200, end_w: 150 });
    const warming = living({ holds: true, fill: 0.2 });
    for (const [other, starts] of [[own, "starts at 1500\u00a0W together"], [warming, "starts at 1500\u00a0W"]] as const) {
      const said = (house: Row, say = en, language = "en") =>
        listOf(viewWith([...watts(1480), other], { ...HOUSE, asked_w: 1480, shortage_fill: 0.2, ...RUNS, ...house }), say, language)[0] as Gauge;
      expect(said({}).caption).toBe(`${starts}, held together down to 1450\u00a0W`);
      expect(said({}).end).toBeCloseTo(START - APART);
      expect(said({}, pl, "pl").caption).toMatch(/, razem trzymają do 1450\u00a0W$/);
      expect(said({ hysteresis_w: 0, end_w: 1500 }).caption).toBe(`${starts}, held together down to 1500\u00a0W`);
      expect(said({ hysteresis_w: 1500, end_w: 0 }).caption).toBe(starts);
      // before the boiler has run nothing holds a call yet
      expect(said({ ran: false, end_w: null }).caption).toBe(`${starts}, stops under 1450\u00a0W`);
    }
  });

  it("the marks before the words are lines, not a background, which high contrast takes away", () => {
    const rules = GAUGE_STYLES.cssText.match(/\.gauge-caption i[^{]*\{[^}]*\}/g) ?? [];
    expect(rules).toHaveLength(3);
    expect(rules.join("")).not.toMatch(/background/);
    expect(rules.join("")).toMatch(/border: 0 solid var\(--primary-text-color\)/);
    for (const kind of ["start", "end"]) expect(rules.join("")).toMatch(new RegExp(`i\\.${kind} \\{\\s*border-inline-start-width: \\d+px`));
  });

  it("the arc is filled past the end's line from the end on, and never under it, though that line may stand too low", () => {
    for (const [threshold_w, hysteresis_w] of [[5000, 50], [1500, 1], [350, 50], [350, 300]] as const) {
      const ends = threshold_w - hysteresis_w;
      for (const asked of [1, ends - 1, ends, ends + 0.5, threshold_w, 2 * threshold_w]) {
        const one = gauge(byPower([asked], { threshold_w, hysteresis_w }));
        const [filled, end] = [one.filled ?? -1, one.end ?? -1];
        if (asked < ends) expect(filled, `${threshold_w} ${asked}`).toBeLessThanOrEqual(end);
        else expect(filled, `${threshold_w} ${asked}`).toBeGreaterThanOrEqual(end);
        expect(filled < (one.start ?? 0) - 1e-9).toBe(asked < threshold_w);
      }
    }
  });

  it("by temperature there is no end to mark", () => {
    for (const ran of [false, true]) expect(gauge(byTemperature([0.6], { ran })).end).toBeNull();
  });
});

describe("the gauge by temperature", () => {
  it("words, not a figure: enough from the whole start on", () => {
    const said = (fill: unknown[], say = en, language = "en") => gauge(byTemperature(fill), say, language).value;
    expect([[0.2], [0.5, 0.49], [0.5, 0.5], [1], [7]].map((fill) => said(fill))).toEqual(["too little", "too little", "enough", "enough", "enough"]);
    expect([[0.2], [1]].map((fill) => said(fill, pl, "pl"))).toEqual(["za mało", "dość"]);
  });

  it("the start and the whole gauge in words", () => {
    const one = gauge(byTemperature([0.3, 0.6]));
    expect(one).toMatchObject({
      way: "temperature",
      title: "By temperature",
      value: "too little",
      caption: "starts at the mark",
      label: "By temperature: too little to start the boiler",
    });
    expect(one.filled).toBeCloseTo(0.9 * START);
    expect(one.start).toBeCloseTo(START);
    expect(gauge(byTemperature([0.6, 0.6]), pl, "pl").label).toBe("Według temperatury: dość, żeby uruchomić kocioł");
  });

  it("nobody asks: said so, not 'too little'; a zone that asks behind a closed valve does ask", () => {
    const calm = zoneRow({ role: "warm", state: "none", fill: 0 });
    expect(gauge(viewWith([calm], { ...HOUSE, shortage_fill: 0 }))).toMatchObject({ value: "nobody asks", filled: 0 });
    const closed = living({ role: "closed", state: "asks", member: null, fill: 0 });
    expect(gauge(viewWith([calm, closed], { ...HOUSE, shortage_fill: 0 })).value).toBe("too little");
  });
});

describe("the two gauges stand apart", () => {
  const both = (asked: number, fill: number, house: Row = {}): View => viewWith([...shares(fill), ...watts(asked)], { ...HOUSE, asked_w: asked, shortage_fill: fill, ...house });

  it("one for each way in use, by power first; nothing of one is in the other", () => {
    const list = listOf(both(900, 0.6));
    expect(list.map((one) => [one.way, one.value])).toEqual([["percent", "900\u00a0W"], ["temperature", "too little"]]);
    // neither starts the boiler, and they are not added
    for (const one of list) expect(one.filled).toBeLessThan(START);
    expect(list[1]?.label).not.toMatch(/\d/);
    expect(list[0]?.label).not.toMatch(/temperature/);
  });

  it("a home with one way has one gauge", () => {
    for (const [view, way] of [[byPower([900]), "percent"], [byTemperature([0.6]), "temperature"]] as const) {
      expect(listOf(view).map((one) => one.way)).toEqual([way satisfies Way]);
    }
  });

  it("one way not known beside one that is: both stand, one of them as not known", () => {
    const silent = living({ role: "unsure", state: null, member: null, fill: null });
    const view = viewWith([silent, ...watts(900)], { ...HOUSE, asked_w: 900, shortage_fill: null });
    const list = listOf(view);
    expect(list.map((one) => [one.value, one.filled === null])).toEqual([["900\u00a0W", false], ["not known", true]]);
    expect(knownGauges(gaugesOf(view, en, "en"))?.list).toHaveLength(2);
  });

  it("a way whose zones are all switched off asks for nothing, which is known", () => {
    const off = bedroom({ role: "quiet", state: "skipped", blocked: "zone_off", asked_w: null });
    expect(gauge(viewWith([off], { ...HOUSE, asked_w: 0 }))).toMatchObject({ value: "0\u00a0W", filled: 0 });
  });

  it("no per cent and no points anywhere", () => {
    for (const [say, language] of [[en, "en"], [pl, "pl"]] as const) {
      for (const view of [both(900, 0.6), both(0, 0), both(4000, 3), both(900, 0.6, { ran: true }), both(900, 0.6, { threshold_w: null })]) {
        expect(JSON.stringify(gaugesOf(view, say, language))).not.toMatch(/%|\bpoints?\b|punkt|per cent|procent/i);
      }
    }
  });
});

describe("the heading over the gauges", () => {
  it("where another decides, how near a start is, whatever this plugin's own call does", () => {
    for (const control of ["waiting", "taken", "unsupported", "not_configured"]) {
      expect(gaugesOf(byPower([1800], RUNS, { control }), en, "en")?.heading, control).toBe("How near the boiler is to starting");
    }
  });

  it("how near a start is before the boiler has run, and how long the call goes on after", () => {
    for (const [say, language, near, until] of [
      [en, "en", "How near the boiler is to starting", "How long the call goes on"],
      [pl, "pl", "Jak blisko do startu kotła", "Do kiedy trwa wezwanie"],
    ] as const) {
      expect(gaugesOf(byPower([1800]), say, language)?.heading).toBe(near);
      expect(gaugesOf(byPower([1800], RUNS), say, language)?.heading).toBe(until);
    }
  });
});

describe("what is not known is said, never drawn as 0", () => {
  const unknown = { value: "not known", filled: null };

  it.each<[string, unknown]>([
    ["null", null],
    ["NaN", Number.NaN],
    ["infinity", Number.POSITIVE_INFINITY],
    ["a text", "50"],
    ["missing", undefined],
  ])("a sum that is %s", (_label, value) => {
    expect(gauge(byPower([300], { asked_w: value }))).toMatchObject({ ...unknown, label: "By power: not known; starts at 1500\u00a0W, stops under 1450\u00a0W" });
    expect(gauge(byTemperature([0.3], { shortage_fill: value }))).toMatchObject({ ...unknown, label: "By temperature: not known" });
    expect(gauge(byPower([300], { asked_w: value }), pl, "pl").value).toBe("nie wiadomo");
    expect(knownGauges(gaugesOf(byPower([300], { asked_w: value }), en, "en"))).toBeNull();
  });

  it("no house figures, or a check that failed: nothing to show", () => {
    expect(gaugesOf(viewWith(watts(300), null), en, "en")).toBeNull();
    expect(gaugesOf(viewOfSample("heat-failed"), en, "en")).toBeNull();
    expect(gaugesOf(viewOfSample("defer-failed"), en, "en")).toBeNull();
    // even where the answer still carries figures
    expect(gaugesOf(byPower([300], {}, { reason: "evaluation_failed" }), en, "en")).toBeNull();
    expect(knownGauges(null)).toBeNull();
  });

  it("no zone, or none with a way of calling: nothing to show", () => {
    expect(gaugesOf(viewOfSample("idle-no-zones"), en, "en")).toBeNull();
    expect(gaugesOf(viewWith([zoneRow({ role: "no_way", way: null })], { ...HOUSE, asked_w: 0, shortage_fill: 0 }), en, "en")).toBeNull();
  });

  it.each<[string, Answer]>([
    ["a deferred answer, even with a sum in it", { answer: "defer", reason: "alone" }],
    ["blind", { answer: "defer", reason: "vt_not_readable" }],
    ["no zone data with zones listed", { answer: "idle", reason: "no_zone_data" }],
  ])("%s", (_label, patch) => {
    expect(gauge(byPower([300], {}, patch))).toMatchObject(unknown);
    expect(gauge(byTemperature([0.3], {}, patch))).toMatchObject(unknown);
    // the threshold may only be not known: it is not said to be missing
    expect(gauge(byPower([300], { threshold_w: null }, { ...patch, answer: "defer" })).caption).toBeNull();
  });

  it("no zone of a way can be read: a sum of 0 is not known", () => {
    const silent = bedroom({ role: "unsure", state: null, asked_w: null });
    expect(gauge(viewWith([silent], { ...HOUSE, asked_w: 0 }))).toMatchObject(unknown);
  });
});

describe("the mark and 'starts' stand only while the plugin decides", () => {
  it.each(["waiting", "taken", "unsupported", "not_configured", "from_a_later_version"])("control %s: no mark, no caption, and a line says who decides", (control) => {
    for (const [say, language] of [[en, "en"], [pl, "pl"]] as const) {
      for (const view of [byPower([300], {}, { control }), byTemperature([0.3], {}, { control })]) {
        const gauges = gaugesOf(view, say, language);
        expect(gauges?.list[0]).toMatchObject({ start: null, end: null, caption: null });
        expect(gauges?.list[0]?.filled).toBeGreaterThan(0);
        expect(gauges?.why).not.toBeNull();
        expect(gauges?.why).not.toMatch(/dashboard\.|\{\w+\}|undefined|null/);
      }
    }
  });

  it("while it decides, no such line", () => {
    expect(gaugesOf(byPower([300]), en, "en")?.why).toBeNull();
  });
});

describe("once the boiler has run the start stays", () => {
  it("by power the watts, by temperature the zones of the call are heating, however little is missing", () => {
    for (const [say, language, starts, goes, heard, heating] of [
      [en, "en", "starts at 1500\u00a0W, stops under 1450\u00a0W", "starts at the mark, the call goes on", "the call goes on", "heating"],
      [pl, "pl", "rusza od 1500\u00a0W, staje poniżej 1450\u00a0W", "start od kreski, wezwanie trwa", "wezwanie trwa", "grzeją się"],
    ] as const) {
      expect(gauge(byPower([300], RUNS), say, language)).toMatchObject({ caption: starts, value: "300\u00a0W" });
      expect(gauge(byPower([300], RUNS), say, language).start).toBeCloseTo(START);
      const holding = viewWith([living({ fill: 0, holds: true })], { ...HOUSE, shortage_fill: 0, ran: true });
      const one = gauge(holding, say, language);
      expect(one).toMatchObject({ start: START, caption: goes, value: heating, filled: 0 });
      // the mark has its words; the rest is said of none
      expect(one.captions.map((said) => said.line)).toEqual(["start", null]);
      expect(one.label.endsWith(`; ${heard}`)).toBe(true);
    }
    // none of them holds the call: they are not said to be heating, nor that the call goes on for them
    expect(gauge(byTemperature([0.3], { ran: true }))).toMatchObject({ value: "too little", caption: "starts at the mark", label: "By temperature: too little to start the boiler" });
  });

  it("the same while the relays rest", () => {
    const one = gauge(byPower([1800], RUNS, { answer: "idle", reason: "resting" }));
    expect(one.caption).toBe("starts at 1500\u00a0W, stops under 1450\u00a0W");
    expect(one.start).toBeCloseTo(START);
  });

  it.each<[unknown]>([[false], ["true"], [1], [null], [undefined]])("a `ran` of %j is not true: the call has not run", (one) => {
    expect(gauge(byTemperature([0.3], { ran: one }))).toMatchObject({ start: START, caption: "starts at the mark" });
  });

  it("idle before any call: the mark is there on both", () => {
    const starts = listOf(viewOfSample("idle-below-limit")).map((one) => one.start);
    expect(starts).toHaveLength(2);
    for (const start of starts) expect(start).toBeCloseTo(START);
  });
});

describe("arcPoint", () => {
  const centre = 100;
  const radius = 78;

  it("0 is the left end, 1 the right end, a half the top", () => {
    const left = arcPoint(0, centre, radius);
    expect(left.x).toBeCloseTo(22);
    expect(left.y).toBeCloseTo(100);
    const right = arcPoint(1, centre, radius);
    expect(right.x).toBeCloseTo(178);
    expect(right.y).toBeCloseTo(100);
    const top = arcPoint(0.5, centre, radius);
    expect(top.x).toBeCloseTo(100);
    expect(top.y).toBeCloseTo(22);
  });

  it("a quarter is where a quarter of the half circle is", () => {
    const point = arcPoint(0.25, centre, radius);
    expect(point.x).toBeCloseTo(centre - radius * Math.SQRT1_2);
    expect(point.y).toBeCloseTo(centre - radius * Math.SQRT1_2);
  });

  it("a place off the arc stays on the ends of it", () => {
    expect(arcPoint(-3, centre, radius).x).toBeCloseTo(22);
    expect(arcPoint(9, centre, radius).x).toBeCloseTo(178);
    expect(arcPoint(Number.POSITIVE_INFINITY, centre, radius).x).toBeCloseTo(178);
  });

  it("every point lies on the circle", () => {
    for (let place = 0; place <= 1; place += 0.09) {
      const { x, y } = arcPoint(place, centre, radius);
      expect(Math.hypot(x - centre, y - centre)).toBeCloseTo(radius);
      expect(y).toBeLessThanOrEqual(centre + 1e-9);
    }
  });
});

// -------------------------------------------------------------------------------------- the zone list

describe("zoneRowsOf", () => {
  const rowsOf = (answer: Answer, say = en, language = "en") => zoneRowsOf({ kind: "view", view: viewOf(answer) }, say, language);
  const named = (name: SampleName, say = en, language = "en") => Object.fromEntries(zoneRowsOf(shownOf(name), say, language).map((one) => [one.title, one]));
  /** The row of one zone, with the parts of the answer replaced. */
  const only = (zone: Row, patch: Answer = {}, say = en, language = "en") => rowsOf(answerOf("heat-together", { zones: [zone], ...patch }), say, language)[0];

  it("every zone with its name, what it asks for in its own way or why it does not count, and its temperature", () => {
    const rows = zoneRowsOf(shownOf("heat-together"), en, "en");
    expect(rows.map((one) => one.title)).toEqual(["Bedroom", "Hallway", "Kitchen", "Living room", "Study"]);
    const byName = named("heat-together");
    expect(byName["Living room"]).toEqual({
      id: "entry-living",
      title: "Living room",
      asks: "1.2\u00a0°C missing",
      counts: true,
      under: ["calls the boiler", "alone from 1\u00a0°C"],
      temperature: "19.8\u00a0°C, set\u00a0to\u00a021\u00a0°C",
    });
    expect(byName["Bedroom"]).toMatchObject({ asks: "240\u00a0W of 1000\u00a0W", counts: true, under: ["alone from 600\u00a0W"], temperature: "20.4\u00a0°C, set\u00a0to\u00a021\u00a0°C" });
    // its valve is closed: it asks, and does not count
    expect(byName["Kitchen"]).toMatchObject({ asks: "valve closed", counts: false, under: ["0.3\u00a0°C missing"] });
    // a zone that cannot be read has no figure, not a 0
    expect(byName["Study"]).toMatchObject({ asks: "cannot be read", counts: false, under: ["Temperature too old"], temperature: "temperature not known" });
  });

  it("in Polish", () => {
    const rows = named("heat-together", pl, "pl");
    expect(rows["Living room"]).toMatchObject({
      asks: "brakuje 1,2\u00a0°C",
      under: ["woła kocioł", "sama od 1\u00a0°C"],
      temperature: "19,8\u00a0°C, nastawa\u00a021\u00a0°C",
    });
    expect(rows["Bedroom"]).toMatchObject({ asks: "240\u00a0W z 1000\u00a0W", under: ["sama od 600\u00a0W"] });
    expect(rows["Kitchen"]?.asks).toBe("zawór zamknięty");
  });

  it("a zone whose radiator head is switched off says so beside its name, and under it what it asks for", () => {
    const off = living({ role: "head_off", state: "asks", member: null, holds: false, fill: 0 });
    expect(only(off)).toMatchObject({ asks: "head or device switched off", counts: false, under: ["1.2\u00a0°C missing"] });
    expect(only(off, {}, pl, "pl")).toMatchObject({ asks: "głowica lub urządzenie wyłączone", counts: false, under: ["brakuje 1,2\u00a0°C"] });
  });

  it("a zone that does not ask, is off or has its window open says so in a word", () => {
    const quiet = named("idle-nothing");
    expect(Object.fromEntries(Object.entries(quiet).map(([title, one]) => [title, [one.asks, one.under, one.counts]]))).toEqual({
      Bedroom: ["not asking", [], false],
      Cellar: ["off", [], false],
      "Guest room": ["window open", [], false],
      "Living room": ["not asking", [], false],
      Pantry: ["not asking", [], false],
    });
  });

  it("by power: its own watts only where they are fewer than the threshold, and that the threshold is missing", () => {
    const under = (patch: Row, house: Row = {}) => only(bedroom(patch), { house: { ...HOUSE, asked_w: 240, threshold_w: 800, ...house } })?.under;
    expect(under({ own_limit_w: 800 })).toEqual([]);
    expect(under({ own_limit_w: 799 })).toEqual(["alone from 799\u00a0W"]);
    expect(under({ may_call: false, own_limit_w: null })).toEqual(["never alone"]);
    expect(under({ own_limit_w: null }, { threshold_w: null })).toEqual(["no power threshold in VT"]);
    // with watts of its own it does not need the threshold
    expect(under({ own_limit_w: 600 }, { threshold_w: null })).toEqual(["alone from 600\u00a0W"]);
  });

  it("by power: a power VT does not give is said, a request that is not known is not 0 W", () => {
    expect(only(bedroom({ role: "no_power", power_w: null, asked_w: null, own_limit_w: null }), { house: { ...HOUSE, threshold_w: null } })).toMatchObject({ asks: "no power in VT", counts: false, under: [] });
    expect(only(bedroom({ asked_w: null }))).toMatchObject({ asks: "not known", counts: false });
    expect(only(bedroom({ role: "no_percent", state: null, asked_w: null }))).toMatchObject({ asks: "does not say how much it asks for", counts: false });
  });

  it("at the setpoint it says so, and a setpoint passed is not 'missing'", () => {
    for (const [shortfall, expected] of [[0.04, "0.04\u00a0°C missing"], [0.54, "0.54\u00a0°C missing"], [0.3, "0.3\u00a0°C missing"], [0, "at its setpoint"], [-0.4, "0.4\u00a0°C above setpoint"]] as const) {
      expect(only(living({ shortfall }))?.asks, String(shortfall)).toBe(expected);
    }
  });

  it("in Home Assistant's unit: degrees Fahrenheit are shown as they are, never converted", () => {
    const rows = named("heat-fahrenheit");
    expect(rows["Living room"]).toMatchObject({ temperature: "68\u00a0°F, set\u00a0to\u00a069.8\u00a0°F", asks: "1.8\u00a0°F missing" });
    expect(rows["Bedroom"]?.temperature).toBe("68.9\u00a0°F, set\u00a0to\u00a069.8\u00a0°F");
    expect(JSON.stringify(rows)).not.toContain("°C");
    expect(named("heat-fahrenheit", pl, "pl")["Living room"]?.asks).toBe("brakuje 1,8\u00a0°F");
  });

  it("a zone that is off: its temperature, and no word of its setpoint", () => {
    expect(named("idle-nothing", pl, "pl")["Cellar"]).toMatchObject({ asks: "wyłączona", temperature: "16\u00a0°C" });
  });

  it("an open window: the temperature and the setpoint, not judged", () => {
    expect(only(living({ state: "skipped", role: "quiet", blocked: "window_open" }))).toMatchObject({ asks: "window open", temperature: "19.3\u00a0°C, set\u00a0to\u00a020.5\u00a0°C" });
  });

  it.each([undefined, null, "20", Number.NaN])("a temperature and a setpoint of %s are left out: only what is known is said", (wrong) => {
    expect(only(living({ temperature: wrong }))?.temperature).toBe("set\u00a0to\u00a020.5\u00a0°C");
    expect(only(living({ setpoint: wrong }))?.temperature).toBe("19.3\u00a0°C");
    expect(only(living({ temperature: wrong, setpoint: wrong }))).toMatchObject({ temperature: "temperature not known", asks: "1.2\u00a0°C missing" });
    expect(only(living({ shortfall: wrong }))?.asks).toBe("not known");
  });

  it("a home with one way: nothing of the other in any row", () => {
    const said = (zones: Row[], language: "en" | "pl") => JSON.stringify(rowsOf(answerOf("heat-together", { zones }), language === "en" ? en : pl, language).map((one) => [one.asks, one.under]));
    for (const language of ["en", "pl"] as const) {
      expect(said([...shares(0.4, 1.2), living({ role: "closed", member: null })], language)).not.toMatch(/\d\u00a0W\b|threshold|próg|power|moc/);
      expect(said([...watts(400, 1200), bedroom({ id: "c", role: "closed" })], language)).not.toMatch(/°|missing|brakuje|setpoint|nastaw/);
    }
  });

  it("a role this page does not know gets a general text, never a raw key", () => {
    const answer = answerOf("heat-together");
    Object.assign((answer["zones"] as object[])[0] as object, { role: "from_the_future" });
    const text = JSON.stringify(zoneRowsOf({ kind: "view", view: viewOf(answer) }, en, "en").find((one) => one.id === "entry-living"));
    expect(text).not.toMatch(/entity\.|dashboard\.|from_the_future/);
  });

  it("a check that failed: every zone's temperature is not known, not the last one", () => {
    const answer = answerOf("heat-together", { reason: "evaluation_failed" });
    const rows = zoneRowsOf({ kind: "view", view: viewOf(answer) }, en, "en");
    expect(rows).toHaveLength(5);
    for (const one of rows) expect(one.temperature).toBe("temperature not known");
  });

  it.each<[string, Shown]>([
    ["nothing asked yet", { kind: "loading" }],
    ["the plugin not running", { kind: "not_running" }],
    ["an answer that cannot be read", { kind: "unreadable" }],
  ])("%s: no rows", (_label, shown) => {
    expect(zoneRowsOf(shown, en, "en")).toEqual([]);
  });

  it("no zone, no row", () => {
    expect(zoneRowsOf(shownOf("idle-no-zones"), en, "en")).toEqual([]);
  });

  it("by name, as the language sorts: capitals do not come first, 'Ł' and 'Ż' stand where Polish puts them", () => {
    const names = ["zebra", "Żaba", "apple", "Banana", "Łazienka", "Zielona", "Hall"];
    const answer = answerOf("heat-together");
    const zone = (answer["zones"] as Record<string, unknown>[])[0] as Record<string, unknown>;
    answer["zones"] = names.map((title, index) => ({ ...zone, id: `z${index}`, title }));
    const shown: Shown = { kind: "view", view: viewOf(answer) };
    expect(zoneRowsOf(shown, pl, "pl").map((one) => one.title)).toEqual(["apple", "Banana", "Hall", "Łazienka", "zebra", "Zielona", "Żaba"]);
  });

  it("the language's own order: 'Ćma' stands after 'Czapka' in Polish and before it in English", () => {
    const answer = answerOf("heat-together");
    const zone = (answer["zones"] as Record<string, unknown>[])[0] as Record<string, unknown>;
    answer["zones"] = [
      { ...zone, id: "a", title: "Ćma" },
      { ...zone, id: "b", title: "Czapka" },
    ];
    const shown: Shown = { kind: "view", view: viewOf(answer) };
    expect(zoneRowsOf(shown, pl, "pl").map((one) => one.title)).toEqual(["Czapka", "Ćma"]);
    expect(zoneRowsOf(shown, en, "en").map((one) => one.title)).toEqual(["Ćma", "Czapka"]);
  });

  it("two zones of one name keep a steady order, by their identifiers", () => {
    const answer = answerOf("heat-together");
    const zone = (answer["zones"] as Record<string, unknown>[])[0] as Record<string, unknown>;
    answer["zones"] = [
      { ...zone, id: "z-b", title: "Same" },
      { ...zone, id: "z-a", title: "Same" },
    ];
    const rows = zoneRowsOf({ kind: "view", view: viewOf(answer) }, en, "en");
    expect(rows.map((one) => one.id)).toEqual(["z-a", "z-b"]);
  });

  it("a name with markup is the name, as it is", () => {
    const answer = answerOf("heat-together");
    const zone = (answer["zones"] as Record<string, unknown>[])[0] as Record<string, unknown>;
    answer["zones"] = [{ ...zone, id: "a", title: "<b>Bad</b> {n} & more" }];
    expect(zoneRowsOf({ kind: "view", view: viewOf(answer) }, en, "en")[0]?.title).toBe("<b>Bad</b> {n} & more");
  });

  it("a name that is empty is the zone's id", () => {
    expect(zoneRowsOf(shownOf("heat-empty-title"), en, "en").every((one) => one.title !== "")).toBe(true);
  });
});

describe("the helpers of the language", () => {
  it("the language of the user's profile first, then the dashboard's property, then the catalogs'", () => {
    const hass = createFakeHass({ language: "pl" });
    expect(languageOf("en", hass)).toBe("pl");
    expect(languageOf("fr", undefined)).toBe("fr");
    expect(languageOf(undefined, undefined)).toBe(translations.language);
  });

  it("a tag Intl refuses is English", () => {
    expect(localeOf("pl")).toBe("pl");
    expect(localeOf("pt-BR")).toBe("pt-BR");
    expect(localeOf("not a tag")).toBe("en");
    expect(localeOf("")).toBe("en");
  });

  it("numbers in the language's own form", () => {
    expect(formatted(0.05, "pl", 2)).toBe("0,05");
    expect(formatted(12.345, "en", 2)).toBe("12.35");
    expect(formatted(3, "pl", 2, 1)).toBe("3,0");
    expect(formatted(-0, "pl", 1)).toBe("0");
  });
});

// ---------------------------------------------------------------------------------------- the page

/** The plugin, answering what the page asks, and counting each question. */
class Backend {
  dashboard: () => unknown = () => answerOf("heat-together");
  history: () => unknown = () => filledRecord();
  asked = { dashboard: 0, history: 0, other: [] as string[] };
  readonly hass: FakeHass;
  constructor(language = "en") {
    this.hass = this.hassFor(language);
  }
  /** Home Assistant's state as it is handed at each change: a new object, answering through this plugin. */
  hassFor(language: string): FakeHass {
    const hass = createFakeHass({ language });
    hass.setWebSocketHandler((message) => {
      if (message["type"] === DASHBOARD) {
        this.asked.dashboard += 1;
        return this.dashboard();
      }
      if (message["type"] === HISTORY) {
        this.asked.history += 1;
        return this.history();
      }
      this.asked.other.push(String(message["type"]));
      throw { code: "unknown_command", message: String(message["type"]) };
    });
    return hass;
  }
}

async function settle(element: HTMLElement): Promise<void> {
  for (let index = 0; index < 30; index += 1) await Promise.resolve();
  await (element as OverviewPage).updateComplete;
  const chart = element.shadowRoot?.querySelector(CHART_TAG) as (HTMLElement & { updateComplete?: Promise<unknown> }) | null;
  await chart?.updateComplete;
  for (let index = 0; index < 30; index += 1) await Promise.resolve();
}

interface Props {
  language?: string;
  narrow?: boolean;
}

/** The page as the dashboard shows it: the properties are assigned, then the element is connected. */
async function page(backend: Backend, props: Props = {}): Promise<OverviewPage> {
  const element = document.createElement(OVERVIEW_TAG) as OverviewPage;
  Object.assign(element, { hass: backend.hass as Hass, narrow: false, language: "en", ...props });
  document.body.append(element);
  mounted.push(element);
  await settle(element);
  return element;
}

const shadow = (element: Element): ShadowRoot => {
  if (element.shadowRoot === null) throw new Error("no shadow root");
  return element.shadowRoot;
};
const words = (node: Node | null): string => (node?.textContent ?? "").replace(/\s+/g, " ").trim();
const chartOf = (element: OverviewPage): HTMLElement | null => shadow(element).querySelector(CHART_TAG);
const chartRoot = (element: OverviewPage): ShadowRoot => shadow(chartOf(element) as HTMLElement);
const headings = (element: OverviewPage): string[] => [...shadow(element).querySelectorAll("section.card h3")].map(words);
/** Every element of the page, the chart's shadow tree included. */
function everything(element: OverviewPage, selector: string): Element[] {
  return [...shadow(element).querySelectorAll(selector), ...(chartOf(element) === null ? [] : [...chartRoot(element).querySelectorAll(selector)])];
}

describe("the page, with the plugin running", () => {
  it("is defined once, with its chart", () => {
    expect(customElements.get(OVERVIEW_TAG)).toBe(OverviewPage);
    expect(customElements.get(CHART_TAG)).toBeDefined();
    expect(() => defineOverview()).not.toThrow();
  });

  it("shows 'Now', the gauge, the day and the zones, in this order", async () => {
    const element = await page(new Backend());
    expect(headings(element)).toEqual(["Now", "How near the boiler is to starting", "The last hours", "Zones"]);
    expect(words(shadow(element).querySelector(".head"))).toBe("Heat needed");
  });

  it("the same in Polish, as the user's profile says", async () => {
    const element = await page(new Backend("pl"), { language: "pl" });
    expect(headings(element)).toEqual(["Teraz", "Jak blisko do startu kotła", "Ostatnie godziny", "Strefy"]);
    expect(words(shadow(element).querySelector(".head"))).toBe("Ciepło potrzebne");
  });

  it("the profile's language wins over the dashboard's property, which is English for a Polish user", async () => {
    const element = await page(new Backend("pl"), { language: "en" });
    expect(headings(element)[0]).toBe("Teraz");
  });

  it("a gauge for each way of calling: what is asked for and where the boiler starts, in words for a screen reader too", async () => {
    const element = await page(new Backend());
    const gauges = [...shadow(element).querySelectorAll("svg.gauge")];
    expect(gauges.map((one) => one.getAttribute("role"))).toEqual(["img", "img"]);
    expect(gauges.map((one) => one.getAttribute("aria-label"))).toEqual([
      "By power: 240\u00a0W; starts at 800\u00a0W together, stops under 750\u00a0W",
      "By temperature: enough to start the boiler",
    ]);
    expect(gauges.map((one) => words(one.querySelector(".big")))).toEqual(["240 W", "enough"]);
    expect([...shadow(element).querySelectorAll(".gauge-title")].map(words)).toEqual(["By power", "By temperature"]);
    expect([...shadow(element).querySelectorAll(".gauge-caption")].map(words)).toEqual(["starts at 800 W together stops under 750 W", "starts at the mark"]);
    // what is drawn beside the pictures is in their labels: a screen reader hears it once
    for (const one of shadow(element).querySelectorAll(".gauge-title, .gauge-caption")) expect(one.getAttribute("aria-hidden")).toBe("true");
    // the filled arcs, each one piece in one colour however many zones ask, and the marks
    for (const one of gauges) {
      expect([...one.querySelectorAll("path")].map((path) => path.getAttribute("class"))).toEqual(["track", "filled"]);
      expect(one.querySelectorAll("line.start")).toHaveLength(1);
      for (const text of one.querySelectorAll("text")) expect(text.classList.contains("big")).toBe(true);
    }
    // each mark stands before what is said of it
    expect([...shadow(element).querySelectorAll(".gauge-caption i")].map((one) => one.getAttribute("class"))).toEqual(["start", "end", "start"]);
    // only by power there is an end to mark
    expect(gauges.map((one) => one.querySelectorAll("line.end").length)).toEqual([1, 0]);
  });

  it("the filled arc and the two lines are drawn where the figures put them, the start's line the longer and the thicker one", async () => {
    const backend = new Backend();
    backend.dashboard = () => answerOf("heat-together", { house: { shortage_fill: 1, asked_w: 1200, threshold_w: 800, hysteresis_w: 400, end_w: null, ran: false } });
    const drawing = shadow(await page(backend)).querySelector("svg.gauge") as Element;
    const at = (place: number) => arcPoint(place, 100, 78);
    // from the left end to three quarters: 1200 W of twice 800 W
    const [x, y] = (drawing.querySelector("path.filled")?.getAttribute("d") ?? "").split(" ").slice(-2).map(Number);
    expect(x).toBeCloseTo(at(3 / 4).x);
    expect(y).toBeCloseTo(at(3 / 4).y);
    const line = (kind: string) => {
      const one = drawing.querySelector(`line.${kind}`) as Element;
      const [x1, y1, x2, y2] = ["x1", "y1", "x2", "y2"].map((name) => Number(one.getAttribute(name))) as [number, number, number, number];
      return { x: (x1 + x2) / 2, y: (y1 + y2) / 2, length: Math.hypot(x2 - x1, y2 - y1) };
    };
    for (const [kind, place] of [["start", 1 / 2], ["end", 1 / 4]] as const) {
      expect(line(kind).x, kind).toBeCloseTo(at(place).x);
      expect(line(kind).y, kind).toBeCloseTo(at(place).y);
    }
    expect(line("start").length).toBeGreaterThan(line("end").length);
    const width = (kind: string) => Number(new RegExp(`\\.gauge \\.${kind} \\{\\s*stroke-width: ([\\d.]+)`).exec(GAUGE_STYLES.cssText.replace(/\.gauge \.start,\s*\.gauge \.end \{\s*stroke: [^;]+;/, ".gauge .start {"))?.[1]);
    expect(width("start")).toBeGreaterThan(width("end"));
  });

  it("nobody asks: no filled arc, but the gauge and its mark stay", async () => {
    const backend = new Backend();
    backend.dashboard = () => answerOf("idle-nothing", { control: "active" });
    const element = await page(backend);
    const gauges = shadow(element).querySelectorAll("svg.gauge");
    expect(gauges).toHaveLength(1);
    const gauge = gauges[0] as Element;
    expect(gauge.querySelector("path.filled")).toBeNull();
    expect(gauge.querySelector("path.track")).not.toBeNull();
    expect(gauge.querySelector("line.start")).not.toBeNull();
    expect(words(gauge.querySelector(".big"))).toBe("nobody asks");
  });

  it("the text in the middle is smaller the longer it is, so that it stays inside the arc", async () => {
    const size = async (asked: number): Promise<string> => {
      const backend = new Backend();
      backend.dashboard = () => answerOf("heat-together", { zones: watts(asked), house: { ...HOUSE, asked_w: asked } });
      return shadow(await page(backend)).querySelector("svg.gauge text")?.getAttribute("class") ?? "";
    };
    expect([await size(90), await size(900), await size(1820), await size(123456789)]).toEqual(["big", "big", "big words", "big longest"]);
  });

  it("in a running call only the start and the end are lines across the band, the start clearly longer", async () => {
    const backend = new Backend();
    backend.dashboard = () => answerOf("heat-together", { zones: watts(1300, 700, 200), house: { ...HOUSE, asked_w: 2200, end_w: 1450, ran: true } });
    const gauge = shadow(await page(backend)).querySelector("svg.gauge") as Element;
    const lines = [...gauge.querySelectorAll("line")];
    expect(lines.map((one) => one.getAttribute("class"))).toEqual(["end-halo", "end", "halo", "start"]);
    const long = Object.fromEntries(
      lines.map((one) => {
        const at = (name: string) => Number(one.getAttribute(name));
        return [one.getAttribute("class"), Math.hypot(at("x2") - at("x1"), at("y2") - at("y1"))];
      }),
    );
    // the band is 14 wide: the end stands just past it, the start clearly
    expect(long["end"]).toBeCloseTo(18);
    expect(long["start"]).toBeCloseTo(26);
  });

  it("once the boiler has run: the marks stay, and under the gauges until when the zones hold the call", async () => {
    const backend = new Backend();
    const house = { shortage_fill: 0.4, asked_w: 780, threshold_w: 800, hysteresis_w: 50, end_w: 750, ran: true };
    backend.dashboard = () => answerOf("heat-together", { reason: "lasting", house });
    const element = await page(backend);
    expect(headings(element)).toEqual(["Now", "How long the call goes on", "The last hours", "Zones"]);
    expect(shadow(element).querySelectorAll("line.start")).toHaveLength(2);
    expect([...shadow(element).querySelectorAll(".gauge-caption")].map(words)).toEqual(["starts at 800 W together held together down to 750 W", "starts at the mark the call goes on"]);
    expect([...shadow(element).querySelectorAll("svg.gauge .big")].map(words)).toEqual(["780 W", "heating"]);
    expect(words(shadow(element))).toContain("Zones by power: until they ask for less than 750 W together");
    expect(words(shadow(element))).toContain("Living room: until it is 1.3 °C warmer");
  });

  it("a check that failed: no gauge, and it says so; the rest of the page stays", async () => {
    const backend = new Backend();
    backend.dashboard = () => answerOf("heat-failed");
    const element = await page(backend);
    expect(shadow(element).querySelector("svg.gauge")).toBeNull();
    expect(words(shadow(element))).toContain("Nothing to show now.");
    expect(chartOf(element)).not.toBeNull();
  });

  it.each([
    ["a zone that cannot be read (no zone data)", "idle-no-zone-data"],
    ["blind (Versatile Thermostat cannot be read)", "defer-not-readable"],
    ["a deferred answer that still has a sum", "defer-active-full-zone"],
  ] as const)("%s: the gauge says in words that it is not known, no arc filled", async (_label, fixture) => {
    const backend = new Backend();
    // the zones that cannot be read keep the way chosen for them
    const answer = answerOf(fixture);
    for (const zone of answer["zones"] as Row[]) zone["way"] = "temperature";
    backend.dashboard = () => answer;
    const element = await page(backend);
    const gauge = shadow(element).querySelector("svg.gauge") as Element;
    expect(words(gauge.querySelector(".big"))).toBe("not known");
    expect(gauge.querySelector("path.filled")).toBeNull();
    expect(gauge.getAttribute("aria-label")).toBe("By temperature: not known");
    // the rest of the page still says what it says
    expect(headings(element)).toHaveLength(4);
  });

  it("control not active: the gauges do not say where the boiler starts, what is asked for stays", async () => {
    const backend = new Backend();
    backend.dashboard = () => answerOf("heat-together", { control: "taken" });
    const element = await page(backend);
    expect([...shadow(element).querySelectorAll("svg.gauge .big")].map(words)).toEqual(["240 W", "enough"]);
    expect(shadow(element).querySelector("line.start, line.end")).toBeNull();
    expect(shadow(element).querySelector(".gauge-caption")).toBeNull();
    expect(words(shadow(element).querySelector(".gauges + p.why"))).toBe("This answer is not used: another plugin decides");
  });

  it("draws the record in the chart, with the language and the narrowness it was given", async () => {
    const element = await page(new Backend(), { narrow: true });
    const chart = chartOf(element) as HTMLElement & { history: { points: unknown[] }; language: string; narrow: boolean; failed: boolean };
    expect(chart.history.points).toHaveLength(4);
    expect(chart.language).toBe("en");
    expect(chart.narrow).toBe(true);
    expect(chart.failed).toBe(false);
    expect(chartRoot(element).querySelectorAll("svg").length).toBeGreaterThan(3);
  });

  it("an empty record: the chart says it fills with time, and the rest is the page's", async () => {
    const backend = new Backend();
    backend.history = () => recordOf();
    const element = await page(backend);
    expect(words(chartRoot(element))).toBe("The chart fills with time: nothing has been recorded yet.");
    expect(shadow(element).querySelector("svg.gauge")).not.toBeNull();
    expect(shadow(element).querySelectorAll(".zones li")).toHaveLength(5);
  });

  it("the zones, by name, each with what it asks for beside it and its temperature under it", async () => {
    const element = await page(new Backend());
    const rows = [...shadow(element).querySelectorAll(".zones li")];
    expect(rows.map((one) => words(one.querySelector(".name")))).toEqual(["Bedroom", "Hallway", "Kitchen", "Living room", "Study"]);
    expect(rows.map((one) => words(one.querySelector(".asks")))).toEqual(["240 W of 1000 W", "0.4 °C missing", "valve closed", "1.2 °C missing", "cannot be read"]);
    // those that count are told apart by more than their words
    expect(rows.map((one) => one.querySelector(".asks")?.classList.contains("counts"))).toEqual([true, true, false, true, false]);
    expect(words(rows[3]?.querySelector(".temperature") ?? null)).toBe("19.8 °C, set to 21 °C");
    expect([...(rows[3]?.querySelectorAll(".under > span") ?? [])].map(words)).toEqual(["calls the boiler", "alone from 1 °C"]);
    expect(words(rows[4]?.querySelector(".temperature") ?? null)).toBe("temperature not known");
  });

  it("under the gauges the zones that count, each with what it asks for", async () => {
    const element = await page(new Backend());
    expect(words(shadow(element).querySelector(".counted"))).toBe("Zones that count: 3 of 5: Bedroom (240 W), Living room (1.2 °C missing), Hallway (0.4 °C missing)");
    // what is not known names nobody
    const backend = new Backend();
    backend.dashboard = () => answerOf("defer-active-full-zone");
    expect(shadow(await page(backend)).querySelector(".counted")).toBeNull();
  });

  it("a home with one way of calling shows nothing of the other, chart included", async () => {
    const said = async (zones: Row[], house: Row, record: unknown, language: string): Promise<string> => {
      const backend = new Backend(language);
      backend.dashboard = () => answerOf("heat-together", { zones, house: { ...HOUSE, ...house }, issues: [] });
      backend.history = () => record;
      const element = await page(backend, { language });
      const labels = everything(element, "[aria-label]").map((one) => one.getAttribute("aria-label") ?? "");
      return [shadow(element).textContent ?? "", chartRoot(element).textContent ?? "", ...labels].join(" ");
    };
    for (const language of ["en", "pl"]) {
      const warm = await said(shares(1.2, 0.4), { shortage_fill: 1.6 }, temperatureRecord(), language);
      expect(warm).toMatch(/By temperature|Według temperatury/);
      expect(warm).not.toMatch(/\d\u00a0W\b|[Bb]y power|[Ww]edług mocy|threshold|próg/);
      const power = await said(watts(1200, 400), { asked_w: 1600 }, filledRecord(), language);
      expect(power).toMatch(/By power|Według mocy/);
      expect(power).not.toMatch(/[Bb]y temperature|[Ww]edług temperatury|missing|brakuje|at the mark|od kreski/);
    }
  });

  it("°F: Home Assistant's own unit is the page's", async () => {
    const backend = new Backend();
    backend.dashboard = () => answerOf("heat-fahrenheit");
    const element = await page(backend);
    const lacks = [...shadow(element).querySelectorAll(".zones .temperature")].map(words);
    expect(lacks).toEqual(["68.9 °F, set to 69.8 °F", "68 °F, set to 69.8 °F"]);
    expect(words(shadow(element))).not.toContain("°C");
  });

  it("no zone: says so", async () => {
    const backend = new Backend();
    backend.dashboard = () => answerOf("idle-no-zones");
    const element = await page(backend);
    expect(words(shadow(element).querySelectorAll("section.card")[3] ?? null)).toBe("Zones No zone to show");
  });

  it("the repairs stand on top, each a link to Repairs; with none, there is no such block", async () => {
    const element = await page(new Backend());
    const repairs = shadow(element).querySelector("section[aria-label]") as Element;
    expect(repairs.getAttribute("aria-label")).toBe("Problems the plugin reports");
    const links = [...repairs.querySelectorAll("a.repair")];
    expect(links).toHaveLength(2);
    for (const link of links) expect(link.getAttribute("href")).toBe("/config/repairs");
    // on top: before the first card
    expect(repairs.nextElementSibling?.classList.contains("top")).toBe(true);
    const quiet = new Backend();
    quiet.dashboard = () => answerOf("idle-nothing");
    expect(shadow(await page(quiet)).querySelector("section[aria-label]")).toBeNull();
  });

  it("one column on a phone, and says so in the page's class", async () => {
    expect(shadow(await page(new Backend())).querySelector(".page")?.className).toBe("page");
    expect(shadow(await page(new Backend(), { narrow: true })).querySelector(".page")?.className).toBe("page narrow");
  });

  it("a change of the dashboard's `narrow` redraws, and a change of the profile's language after it", async () => {
    const backend = new Backend();
    const element = await page(backend);
    element.narrow = true;
    await settle(element);
    expect(shadow(element).querySelector(".page")?.className).toBe("page narrow");
    element.hass = backend.hassFor("pl");
    await settle(element);
    expect(headings(element)[0]).toBe("Teraz");
    element.hass = backend.hassFor("en");
    await settle(element);
    expect(headings(element)[0]).toBe("Now");
  });

  it("no raw key, placeholder or value anywhere on the page, in either language", async () => {
    for (const language of ["en", "pl"]) {
      const element = await page(new Backend(language), { language });
      const text = [words(shadow(element)), words(chartRoot(element))].join(" ");
      expect(text).not.toMatch(/\{\w+\}|dashboard\.|\bundefined\b|NaN|\bnull\b|\[object/);
      for (const label of everything(element, "[aria-label]")) {
        expect(label.getAttribute("aria-label")).not.toMatch(/\{\w+\}|dashboard\.|undefined|NaN|\bnull\b/);
      }
    }
  });

  it("every part has words for a screen reader: headings, images with labels, lists", async () => {
    const element = await page(new Backend());
    expect(shadow(element).querySelectorAll("section.card h3")).toHaveLength(4);
    for (const image of everything(element, "svg[role=img]")) expect(image.getAttribute("aria-label")?.length ?? 0).toBeGreaterThan(5);
    expect(shadow(element).querySelectorAll("ul.zones")).toHaveLength(1);
    expect(chartRoot(element).querySelector(".plot")?.getAttribute("tabindex")).toBe("0");
  });
});

describe("a zone's name is only ever text, on the page", () => {
  const title = `<img src=x onerror="globalThis.pwned = 1"><script>globalThis.pwned = 2</script> {n} &amp;`;

  it("in the list of zones, the chart and the words of a moment", async () => {
    const backend = new Backend();
    const answer = answerOf("heat-together");
    (answer["zones"] as Record<string, unknown>[])[0]!["title"] = title;
    backend.dashboard = () => answer;
    backend.history = () => recordOf({ zones: [{ id: "entry-living", title }], points: [row(AT.first, 100, true, 1000, "plugin", [[0, "full"]])] });
    const element = await page(backend);
    expect(everything(element, "img, script")).toHaveLength(0);
    expect([...shadow(element).querySelectorAll(".zones .name")].map(words)).toContain(title);
    expect([...chartRoot(element).querySelectorAll(".row-label > span:first-child")].map(words)).toContain(title);
    // and no zone's name is built into a sentence of the page's wording
    expect(words(shadow(element).querySelector(".zones"))).not.toContain("onerror=\"globalThis.pwned = 1\"> ");
    expect((globalThis as Record<string, unknown>)["pwned"]).toBeUndefined();
  });
});

describe("the page, when it is not whole", () => {
  it("the plugin is not running: only that is said, and no chart", async () => {
    const backend = new Backend();
    backend.dashboard = () => {
      throw { code: "not_running" };
    };
    const element = await page(backend);
    expect(words(shadow(element))).toBe("The plugin is not running");
    expect(shadow(element).querySelectorAll("section.card")).toHaveLength(0);
    expect(chartOf(element)).toBeNull();
  });

  it.each([
    ["not_running", { code: "not_running" }],
    ["unknown_command (an older plugin)", { code: "unknown_command" }],
  ])("the plugin's answer says %s: that is said for the whole page, and nothing else is drawn", async (_label, error) => {
    const backend = new Backend();
    backend.dashboard = () => {
      throw error;
    };
    const element = await page(backend);
    expect(words(shadow(element))).toBe("The plugin is not running");
    expect(shadow(element).querySelector("svg.gauge")).toBeNull();
    expect(chartOf(element)).toBeNull();
  });

  it.each([
    ["not_running", { code: "not_running" }],
    ["unknown_command (an older plugin)", { code: "unknown_command" }],
    ["the result around a code", { error: { code: "not_running" } }],
  ])("the record alone says %s: the page is whole, and the chart's card says there is no record to show", async (_label, error) => {
    const backend = new Backend();
    backend.history = () => {
      throw error;
    };
    const element = await page(backend);
    expect(words(shadow(element))).not.toContain("The plugin is not running");
    expect(headings(element)).toEqual(["Now", "How near the boiler is to starting", "The last hours", "Zones"]);
    expect(words(shadow(element).querySelector(".head"))).toBe("Heat needed");
    expect(shadow(element).querySelector("svg.gauge")).not.toBeNull();
    expect(shadow(element).querySelectorAll(".zones li")).toHaveLength(5);
    expect(chartOf(element)).toBeNull();
    const day = words(shadow(element).querySelectorAll("section.card")[2] ?? null);
    expect(day).toMatch(/^The last hours .*no record to show/i);
    expect(day).not.toContain("Loading");
    expect(day).not.toMatch(/dashboard\.|\{\w+\}/);
  });

  it("the same in Polish: the page stays, the chart's card says it in Polish", async () => {
    const backend = new Backend("pl");
    backend.history = () => {
      throw { code: "not_running" };
    };
    const element = await page(backend, { language: "pl" });
    expect(words(shadow(element))).not.toContain("Wtyczka nie działa");
    expect(headings(element)).toEqual(["Teraz", "Jak blisko do startu kotła", "Ostatnie godziny", "Strefy"]);
    const day = words(shadow(element).querySelectorAll("section.card")[2] ?? null);
    expect(day.startsWith("Ostatnie godziny ")).toBe(true);
    expect(day).not.toMatch(/no record|Loading|dashboard\./);
    expect(day.length).toBeGreaterThan("Ostatnie godziny ".length + 5);
  });

  it("in Polish, the plugin's answer says it: 'Wtyczka nie działa'", async () => {
    const backend = new Backend("pl");
    backend.dashboard = () => {
      throw { code: "not_running" };
    };
    const element = await page(backend, { language: "pl" });
    expect(words(shadow(element))).toBe("Wtyczka nie działa");
  });

  it("the record that is only not readable (not a missing command) still says it cannot be read, as before", async () => {
    const backend = new Backend();
    backend.history = () => {
      throw new Error("down");
    };
    const element = await page(backend);
    expect(words(shadow(element).querySelectorAll("section.card")[2] ?? null)).toBe(
      "The last hours The record of the last 24 hours cannot be read now; trying again.",
    );
  });

  it("the plugin's answer cannot be read: it says so in the zones, and the record is still drawn", async () => {
    const backend = new Backend();
    backend.dashboard = () => ({ answer: "maybe" });
    const element = await page(backend);
    expect(words(shadow(element).querySelectorAll("section.card")[3] ?? null)).toBe("Zones Cannot be read now; trying again");
    expect(shadow(element).querySelector("svg.gauge")).toBeNull();
    expect(words(shadow(element).querySelector(".head"))).toBe("Cannot be read now; trying again");
    expect(chartOf(element)).not.toBeNull();
  });

  it("the record cannot be read: it says so where the chart would be, and the rest is there", async () => {
    const backend = new Backend();
    backend.history = () => ({ from: 1 });
    const element = await page(backend);
    expect(words(shadow(element).querySelectorAll("section.card")[2] ?? null)).toBe(
      "The last hours The record of the last 24 hours cannot be read now; trying again.",
    );
    expect(chartOf(element)).toBeNull();
    expect(shadow(element).querySelector("svg.gauge")).not.toBeNull();
    expect(shadow(element).querySelectorAll(".zones li")).toHaveLength(5);
  });

  it("a record that is not whole is never drawn: out of order, a zone that is not there, a figure of a wrong type", async () => {
    for (const bad of [
      recordOf({ points: [row(AT.second, 100, true), row(AT.first, 100, true)] }),
      recordOf({ points: [row(AT.first, 100, true, 1000, "plugin", [[9, "full"]])] }),
      recordOf({ from: "x" }),
      null,
      "text",
    ]) {
      const backend = new Backend();
      backend.history = () => bad;
      const element = await page(backend);
      expect(chartOf(element), JSON.stringify(bad)?.slice(0, 40)).toBeNull();
      expect(words(shadow(element).querySelectorAll("section.card")[2] ?? null)).toContain("cannot be read now");
    }
  });

  it("before anything answers, both say 'Loading…'", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    backend.dashboard = () => new Promise(() => undefined);
    backend.history = () => new Promise(() => undefined);
    const element = await page(backend);
    expect(words(shadow(element).querySelectorAll("section.card")[2] ?? null)).toBe("The last hours Loading…");
    expect(words(shadow(element).querySelectorAll("section.card")[3] ?? null)).toBe("Zones Loading…");
  });

  it("a record that was good and whose refresh failed is still drawn, with the note", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    const element = await page(backend);
    expect(chartRoot(element).querySelector(".note")).toBeNull();
    backend.history = () => {
      throw new Error("down");
    };
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS);
    await settle(element);
    expect(chartRoot(element).querySelector(".note")).not.toBeNull();
    expect(chartRoot(element).querySelectorAll("svg").length).toBeGreaterThan(3);
  });

  it("the plugin comes back: the page is whole again", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    backend.dashboard = () => {
      throw { code: "not_running" };
    };
    const element = await page(backend);
    expect(words(shadow(element))).toBe("The plugin is not running");
    backend.dashboard = () => answerOf("heat-together");
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    await settle(element);
    expect(headings(element)).toHaveLength(4);
  });

  it("the plugin stops running while the page is open: the page says so at the next read", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    const element = await page(backend);
    expect(headings(element)).toHaveLength(4);
    backend.dashboard = () => {
      throw { code: "not_running" };
    };
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    await settle(element);
    expect(words(shadow(element))).toBe("The plugin is not running");
  });
});

describe("the two reads of the page", () => {
  it("each is asked once, when the page opens, with its own command, and nothing else is asked", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    await page(backend);
    expect(backend.asked).toEqual({ dashboard: 1, history: 1, other: [] });
  });

  it("the plugin's answer every 30 s, the record every 5 minutes", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    const element = await page(backend);
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS - 1);
    expect(backend.asked.dashboard).toBe(1 + 9);
    expect(backend.asked.history).toBe(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(backend.asked.dashboard).toBe(1 + 10);
    expect(backend.asked.history).toBe(2);
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS * 3);
    expect(backend.asked.history).toBe(5);
    expect(backend.asked.dashboard).toBe(1 + 40);
    expect(backend.asked.other).toEqual([]);
    element.remove();
  });

  it("a change of Home Assistant's state asks nothing, however often it comes, and the page is still whole", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    const element = await page(backend);
    for (let index = 0; index < 30; index += 1) element.hass = createFakeHass();
    element.hass = backend.hass;
    await settle(element);
    expect(backend.asked.dashboard).toBe(1);
    expect(backend.asked.history).toBe(1);
  });

  it("removed: no timer, no question, however long it waits", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    const element = await page(backend);
    expect(vi.getTimerCount()).toBe(2);
    element.remove();
    expect(vi.getTimerCount()).toBe(0);
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS * 3);
    expect(backend.asked.dashboard).toBe(1);
    expect(backend.asked.history).toBe(1);
  });

  it("put back: its two timers again, and each read once more, none doubled", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    const element = await page(backend);
    element.remove();
    document.body.append(element);
    await settle(element);
    expect(vi.getTimerCount()).toBe(2);
    expect(backend.asked.dashboard).toBe(2);
    expect(backend.asked.history).toBe(2);
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(backend.asked.dashboard).toBe(3);
    expect(backend.asked.history).toBe(2);
  });

  it("many pages open at once do not share their timers or answers", async () => {
    vi.useFakeTimers();
    const first = new Backend();
    const second = new Backend();
    second.history = () => recordOf();
    const one = await page(first);
    const two = await page(second);
    expect(vi.getTimerCount()).toBe(4);
    expect(chartRoot(one).querySelectorAll("svg").length).toBeGreaterThan(3);
    expect(words(chartRoot(two))).toContain("The chart fills with time");
    two.remove();
    expect(vi.getTimerCount()).toBe(2);
  });

  it("without Home Assistant's state it asks nothing and says 'Loading…'", async () => {
    vi.useFakeTimers();
    const element = document.createElement(OVERVIEW_TAG) as OverviewPage;
    document.body.append(element);
    mounted.push(element);
    await settle(element);
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS);
    expect(words(shadow(element).querySelectorAll("section.card")[3] ?? null)).toBe("Zones Loading…");
    expect(element.hass).toBeUndefined();
  });

  it("answers that come after the page was removed draw nothing and throw nothing", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    const waiting: ((value: unknown) => void)[] = [];
    backend.dashboard = () => new Promise((resolve) => waiting.push(resolve));
    backend.history = () => new Promise((resolve) => waiting.push(resolve));
    const element = await page(backend);
    element.remove();
    waiting[0]?.(answerOf("heat-together"));
    waiting[1]?.(filledRecord());
    await settle(element);
    expect(words(shadow(element).querySelectorAll("section.card")[3] ?? null)).toBe("Zones Loading…");
  });
});

describe("the zones' card after a check that failed", () => {
  const zonesCard = (element: OverviewPage): string => words(shadow(element).querySelectorAll("section.card")[3] ?? null);

  it.each(["heat-failed", "defer-failed"] as const)("%s: it says the zones were not checked, not that there is no zone", async (fixture) => {
    const backend = new Backend();
    backend.dashboard = () => answerOf(fixture);
    const element = await page(backend);
    expect(zonesCard(element)).toBe("Zones Zones not checked now");
    expect(shadow(element).querySelector(".zones")).toBeNull();
    expect(zonesCard(element)).not.toContain("No zone to show");
  });

  it("in Polish", async () => {
    const backend = new Backend("pl");
    backend.dashboard = () => answerOf("heat-failed");
    const element = await page(backend, { language: "pl" });
    expect(zonesCard(element)).toBe("Strefy Strefy teraz niesprawdzone");
  });

  it("a house with no zone to count still says so, and a house whose zones are listed lists them", async () => {
    const none = new Backend();
    none.dashboard = () => answerOf("idle-no-zones");
    expect(zonesCard(await page(none))).toBe("Zones No zone to show");
    const listed = new Backend();
    listed.dashboard = () => answerOf("idle-no-zone-data");
    const element = await page(listed);
    expect(shadow(element).querySelectorAll(".zones li")).toHaveLength(2);
    expect(zonesCard(element)).not.toContain("not checked");
  });

  it("a check that works again brings the list back", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    backend.dashboard = () => answerOf("heat-failed");
    const element = await page(backend);
    expect(zonesCard(element)).toBe("Zones Zones not checked now");
    backend.dashboard = () => answerOf("heat-together");
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    await settle(element);
    expect(shadow(element).querySelectorAll(".zones li")).toHaveLength(5);
  });
});

describe("the record asked again when the page can be trusted again", () => {
  it("the plugin's answer comes back after a failure: the record is asked again at once, not 5 minutes later", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    let down: unknown = { code: "not_running" };
    backend.dashboard = () => {
      if (down !== undefined) throw down;
      return answerOf("heat-together");
    };
    const element = await page(backend);
    expect(words(shadow(element))).toBe("The plugin is not running");
    expect(backend.asked.history).toBe(1);
    down = undefined;
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    await settle(element);
    expect(backend.asked.dashboard).toBe(2);
    expect(backend.asked.history).toBe(2);
    expect(headings(element)).toHaveLength(4);
    expect(chartOf(element)).not.toBeNull();
  });

  it("the same after a failure that is not 'not running'", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    let down = true;
    backend.dashboard = () => {
      if (down) throw new Error("down");
      return answerOf("heat-together");
    };
    const element = await page(backend);
    down = false;
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    await settle(element);
    expect(backend.asked.history).toBe(2);
  });

  it("the record that failed (a missing command, a lost connection) is asked again when the plugin's answer works, and the chart comes", async () => {
    for (const error of [{ code: "unknown_command" }, new Error("down")]) {
      vi.useFakeTimers();
      const backend = new Backend();
      let broken = true;
      backend.history = () => {
        if (broken) throw error;
        return filledRecord();
      };
      const element = await page(backend);
      expect(chartOf(element)).toBeNull();
      broken = false;
      await vi.advanceTimersByTimeAsync(REFRESH_MS);
      await settle(element);
      expect(backend.asked.history, JSON.stringify(error)).toBe(2);
      expect(chartOf(element), JSON.stringify(error)).not.toBeNull();
      element.remove();
      vi.useRealTimers();
    }
  });

  it("while the plugin's answer keeps failing, the record is not asked more than its own 5 minutes allow", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    backend.dashboard = () => {
      throw { code: "not_running" };
    };
    await page(backend);
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS - 1);
    expect(backend.asked.history).toBe(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(backend.asked.history).toBe(2);
  });

  it("when nothing failed, the answer's every 30 s does not ask the record (it keeps its 5 minutes)", async () => {
    vi.useFakeTimers();
    const backend = new Backend();
    await page(backend);
    await vi.advanceTimersByTimeAsync(REFRESH_MS * 5);
    expect(backend.asked.dashboard).toBe(6);
    expect(backend.asked.history).toBe(1);
  });
});

describe("a record that is older than it looks", () => {
  const SAME_DAY = (NOW_S: number): Date => new Date((NOW_S + 60) * 1000);
  const NOW_S = Date.UTC(2026, 11, 26, 12, 0, 0) / 1000;
  const axisEdge = (element: OverviewPage): string => {
    const texts = [...(chartRoot(element).querySelector("svg[aria-hidden=true]")?.querySelectorAll("text") ?? [])];
    return words(texts[texts.length - 1] ?? null);
  };
  const hang = (): Promise<never> => new Promise(() => undefined);

  it("a record whose refresh hangs: after 60 seconds the note says how old it is and the right edge shows its time, not 'now'", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(SAME_DAY(NOW_S));
    const backend = new Backend();
    const element = await page(backend);
    expect(axisEdge(element)).toBe("now");
    expect(chartRoot(element).querySelector(".note")).toBeNull();
    backend.history = hang;
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS + 59_000);
    await settle(element);
    expect(chartRoot(element).querySelector(".note"), "not yet: the request may still answer").toBeNull();
    expect(axisEdge(element)).toBe("now");
    await vi.advanceTimersByTimeAsync(2_000);
    await settle(element);
    expect(words(chartRoot(element).querySelector(".note"))).toBe(`The record could not be refreshed; this is how it was at ${clockText(NOW_S, "en")}.`);
    expect(axisEdge(element)).not.toBe("now");
    expect(axisEdge(element)).toContain(clockText(NOW_S, "en"));
    // the record is still drawn
    expect(chartRoot(element).querySelectorAll("svg").length).toBeGreaterThan(3);
  });

  it("the same in Polish: 'teraz' becomes the time", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(SAME_DAY(NOW_S));
    const backend = new Backend("pl");
    const element = await page(backend, { language: "pl" });
    expect(axisEdge(element)).toBe("teraz");
    backend.history = hang;
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS + 61_000);
    await settle(element);
    expect(axisEdge(element)).toContain(clockText(NOW_S, "pl"));
    expect(words(chartRoot(element).querySelector(".note"))).toContain(clockText(NOW_S, "pl"));
  });

  it("a refresh that works again brings 'now' back and takes the note away", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(SAME_DAY(NOW_S));
    const backend = new Backend();
    const element = await page(backend);
    backend.history = hang;
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS + 61_000);
    await settle(element);
    expect(chartRoot(element).querySelector(".note")).not.toBeNull();
    backend.history = () => filledRecord();
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS);
    await settle(element);
    expect(chartRoot(element).querySelector(".note")).toBeNull();
    expect(axisEdge(element)).toBe("now");
  });

  it("a refresh that fails with an error does the same at once", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(SAME_DAY(NOW_S));
    const backend = new Backend();
    const element = await page(backend);
    backend.history = () => {
      throw new Error("down");
    };
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS);
    await settle(element);
    expect(chartRoot(element).querySelector(".note")).not.toBeNull();
    expect(axisEdge(element)).toContain(clockText(NOW_S, "en"));
  });

  it("a page that slept for a quarter of an hour (no timer ran) and wakes with the record's read pending: it does not pretend the record is now", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(SAME_DAY(NOW_S));
    const backend = new Backend();
    const element = await page(backend);
    backend.history = hang;
    vi.setSystemTime(new Date(Date.now() + 15 * 60_000));
    document.dispatchEvent(new Event("visibilitychange"));
    await settle(element);
    expect(chartRoot(element).querySelector(".note")).not.toBeNull();
    expect(axisEdge(element)).not.toBe("now");
  });

  it("a record that is only a few minutes old, and read fine, is 'now'", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(SAME_DAY(NOW_S));
    const backend = new Backend();
    const element = await page(backend);
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS * 2);
    await settle(element);
    expect(chartRoot(element).querySelector(".note")).toBeNull();
    expect(axisEdge(element)).toBe("now");
  });
});

describe("ten zones and 3000 points on the page", () => {
  it("are drawn within a generous time", async () => {
    const backend = new Backend();
    const answer = answerOf("heat-together");
    const zone = (answer["zones"] as Record<string, unknown>[])[0] as Record<string, unknown>;
    answer["zones"] = Array.from({ length: 10 }, (_, index) => ({ ...zone, id: `entry-zone-${index}`, title: `Zone number ${index + 1}` }));
    backend.dashboard = () => answer;
    backend.history = () => busyRecord(10, 3000);
    const started = performance.now();
    const element = await page(backend);
    expect(performance.now() - started).toBeLessThan(10_000);
    expect(shadow(element).querySelectorAll(".zones li")).toHaveLength(10);
    expect(chartRoot(element).querySelectorAll(".row-label")).toHaveLength(11);
  });
});

describe("no text of the page is missing from either language", () => {
  it("every text the page draws exists in English and Polish, whatever state it is in", async () => {
    for (const language of ["en", "pl"]) {
      for (const change of [
        (backend: Backend) => backend,
        (backend: Backend) => { backend.dashboard = () => answerOf("heat-failed"); },
        (backend: Backend) => { backend.dashboard = () => answerOf("idle-no-zones"); },
        (backend: Backend) => { backend.history = () => recordOf(); },
        (backend: Backend) => { backend.history = () => busyRecord(3, 40); },
        (backend: Backend) => { backend.history = () => { throw new Error("x"); }; },
      ]) {
        const backend = new Backend(language);
        change(backend);
        const element = await page(backend, { language });
        void element;
      }
    }
    // a key nobody has, a placeholder nobody filled, a key English has and the user's language lacks:
    // the catalogs record each once, since they were made (the whole file's pages included)
    // (`from_the_future` is the role a test above makes up)
    const wrong = translations.warnings.filter((warning) => ["missing_key", "missing_param", "fallback"].includes(warning.code));
    expect(wrong.filter((warning) => !warning.key.endsWith(".from_the_future"))).toEqual([]);
  });
});
