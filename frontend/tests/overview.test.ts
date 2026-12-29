// @vitest-environment happy-dom
// The tab's page "Overview" (plan J §D.4): the gauge of the points, the list of the zones, and the page
// as the dashboard mounts it (`Object.assign(element, props)` with `hass`, `narrow`, `language`):
// repairs on top, "Now", the gauge, the chart of the last 24 hours and the zones; the two reads kept
// apart (the plugin's answer every 30 s, the record when the page opens and every 5 minutes); the
// plugin not running; a zone's name drawn as text only; both languages and both temperature units.
import type { Hass } from "@vtherm/dashboard-sdk";
import { createFakeHass, type FakeHass } from "@vtherm/dashboard-sdk/testing";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { viewOf, type Shown } from "../src/answer";
import { HISTORY_REFRESH_MS, clockText } from "../src/history";
import { arcPoint, gaugeOf } from "../src/gauge";
import { OVERVIEW_TAG, OverviewPage, defineOverview, zoneRowsOf } from "../src/overview";
import { REFRESH_MS } from "../src/poll";
import { formatted, languageOf, localeOf } from "../src/shared";
import { translations } from "../src/texts";
import { answerOf, shownOf, viewOfSample, type Answer, type SampleName } from "./samples";
import { AT, busyRecord, filledRecord, recordOf, row } from "./history-support";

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

/** The view of a sample with its house figures replaced. */
function viewWith(house: Record<string, unknown> | null, name: SampleName = "heat-together", patch: Answer = {}) {
  return viewOf(answerOf(name, { ...patch, house }));
}

const filled = (points: unknown, ran: unknown = false, patch: Answer = {}) => viewWith({ points, ran }, "heat-together", patch);
/** A house of open zones with so many points each. */
const pieces = (points: unknown[], house: unknown = points.reduce<number>((sum, one) => sum + (typeof one === "number" ? one : 0), 0)) =>
  filled(house, false, {
    zones: points.map((one, at) => ({ ...(answerOf("heat-together")["zones"] as Record<string, unknown>[])[0], id: `z${at}`, points: one })),
  });

describe("the gauge shows the points", () => {
  it("the points, the start at 100, a joint between two zones, and the whole gauge in words", () => {
    expect(gaugeOf(pieces([15, 60]), en, "en")).toEqual({
      max: 150,
      value: 75,
      joints: [60],
      start: 100,
      valueText: "75",
      unitText: "points",
      caption: "the boiler starts from 100",
      label: "Now 75\u00a0points: the boiler starts from 100",
    });
  });

  it("in Polish", () => {
    const gauge = gaugeOf(filled(75), pl, "pl");
    expect(gauge).toMatchObject({ valueText: "75", unitText: "punktów", caption: "kocioł rusza od 100" });
    expect(gauge?.label).toBe("Teraz 75\u00a0punktów: kocioł rusza od 100");
  });

  it.each<[number, string, string, string]>([
    [0, "0", "points", "punktów"],
    [1, "1", "point", "punkt"],
    [2, "2", "points", "punkty"],
    [5, "5", "points", "punktów"],
    [12, "12", "points", "punktów"],
    [22, "22", "points", "punkty"],
    [99.9, "99", "points", "punktów"],
    [100, "100", "points", "punktów"],
    [250, "250", "points", "punktów"],
    [1200, "1200", "points", "punktów"],
    [123456, "123456", "points", "punktów"],
  ])("%s points read %s, as they are, on an arc that ends at 150", (points, figure, word, slowo) => {
    expect(gaugeOf(filled(points), en, "en")).toMatchObject({ max: 150, value: points, valueText: figure, unitText: word });
    expect(gaugeOf(filled(points), pl, "pl")).toMatchObject({ valueText: figure, unitText: slowo });
  });

  it("nowhere a per cent", () => {
    for (const points of [0, 75, 100, 250]) {
      for (const [say, language] of [[en, "en"], [pl, "pl"]] as const) expect(JSON.stringify(gaugeOf(filled(points), say, language))).not.toContain("%");
    }
  });

  it("one piece for each zone that has points, the largest first; none past the end of the arc", () => {
    expect(gaugeOf(pieces([40]), en, "en")?.joints).toEqual([]);
    expect(gaugeOf(pieces([10, 0, 40, 25]), en, "en")?.joints).toEqual([40, 65]);
    expect(gaugeOf(pieces([90, 100, 60]), en, "en")?.joints).toEqual([100]);
    expect(gaugeOf(pieces([300, 20]), en, "en")?.joints).toEqual([]);
    expect(gaugeOf(pieces([30, null, Number.NaN, -5, "20", 10], 40), en, "en")?.joints).toEqual([30]);
    // points that are not known have no pieces
    expect(gaugeOf(pieces([30, 10], null), en, "en")?.joints).toEqual([]);
  });

  it.each<[string, unknown]>([
    ["null", null],
    ["NaN", Number.NaN],
    ["infinity", Number.POSITIVE_INFINITY],
    ["a text", "50"],
    ["missing", undefined],
  ])("points that are %s are a dash and never 0", (_label, value) => {
    const gauge = gaugeOf(filled(value), en, "en");
    expect(gauge).toMatchObject({ value: null, valueText: "—", unitText: "", label: "How many points the zones have is not known now." });
  });

  it("no house figures, or a check that failed: nothing to show", () => {
    expect(gaugeOf(viewWith(null), en, "en")).toBeNull();
    expect(gaugeOf(viewOfSample("heat-failed"), en, "en")).toBeNull();
    expect(gaugeOf(viewOfSample("defer-failed"), en, "en")).toBeNull();
    // even where the answer still carries figures
    expect(gaugeOf(viewWith({ points: 50, ran: false }, "heat-together", { reason: "evaluation_failed" }), en, "en")).toBeNull();
  });

  it.each<[string, ReturnType<typeof viewOfSample>]>([
    ["a deferred answer, even with points in it", viewOfSample("defer-active-full-zone")],
    ["blind", viewOfSample("defer-not-readable")],
    ["no zone data with zones listed", viewWith({ points: 0, ran: false }, "idle-no-zone-data")],
  ])("%s: a dash", (_label, view) => {
    const gauge = gaugeOf(view, en, "en");
    expect(gauge).toMatchObject({ value: null, valueText: "—", label: "How many points the zones have is not known now." });
  });

  it("no zone at all (no zone data, nothing listed): the points that were sent", () => {
    expect(gaugeOf(viewWith({ points: 0, ran: false }, "idle-no-zones"), en, "en")).toMatchObject({ value: 0, valueText: "0" });
  });

  describe("the mark and 'starts from' stand only while the plugin decides", () => {
    const starts = (text: string): boolean => /starts from|rusza od/.test(text);

    it.each(["waiting", "taken", "unsupported", "not_configured", "from_a_later_version"])("control %s: no mark, and the caption says who decides", (control) => {
      for (const [say, language] of [[en, "en"], [pl, "pl"]] as const) {
        const gauge = gaugeOf(filled(50, false, { control }), say, language);
        expect(gauge?.start, control).toBeNull();
        expect(gauge?.value).toBe(50);
        expect(starts(gauge?.caption ?? "")).toBe(false);
        expect(gauge?.why).toBe(gauge?.caption);
        expect(gauge?.caption).not.toMatch(/dashboard\.|\{\w+\}|undefined|null/);
      }
    });
  });
});

describe("once the boiler has run the limit is gone", () => {
  const holding = (holds: unknown[]) =>
    holds.map((one, at) => ({ ...(answerOf("heat-together")["zones"] as Record<string, unknown>[])[0], id: `z${at}`, holds: one }));

  it("no mark, and the caption counts the zones that hold the call", () => {
    for (const [say, language, text] of [[en, "en", "the call goes on, zones: 2"], [pl, "pl", "wezwanie trwa, stref: 2"]] as const) {
      const gauge = gaugeOf(filled(40, true, { zones: holding([true, true, false, "true", 1]) }), say, language);
      expect(gauge?.start, language).toBeNull();
      expect(gauge?.caption).toBe(text);
      expect(gauge?.value).toBe(40);
    }
  });

  it("the same while the relays rest", () => {
    const gauge = gaugeOf(filled(0, true, { answer: "idle", reason: "resting" }), en, "en");
    expect(gauge?.start).toBeNull();
    expect(gauge?.caption).toMatch(/^the call goes on/);
  });

  it.each<[unknown]>([[false], ["true"], [1], [null], [undefined]])("a `ran` of %j is not true: the mark stays", (ran) => {
    expect(gaugeOf(filled(40, ran), en, "en")?.start).toBe(100);
  });

  it("idle before any call: the mark is there", () => {
    expect(gaugeOf(viewOfSample("idle-below-limit"), en, "en")?.start).toBe(100);
  });
});

describe("arcPoint", () => {
  const centre = 100;
  const radius = 78;

  it("none is the left end, the whole scale the right end, half the top", () => {
    const left = arcPoint(0, 4, centre, radius);
    expect(left.x).toBeCloseTo(22);
    expect(left.y).toBeCloseTo(100);
    const right = arcPoint(4, 4, centre, radius);
    expect(right.x).toBeCloseTo(178);
    expect(right.y).toBeCloseTo(100);
    const top = arcPoint(2, 4, centre, radius);
    expect(top.x).toBeCloseTo(100);
    expect(top.y).toBeCloseTo(22);
  });

  it("a quarter is where a quarter of the half circle is", () => {
    const point = arcPoint(1, 4, centre, radius);
    expect(point.x).toBeCloseTo(centre - radius * Math.SQRT1_2);
    expect(point.y).toBeCloseTo(centre - radius * Math.SQRT1_2);
  });

  it("a value off the scale stays on the ends of it", () => {
    expect(arcPoint(-3, 4, centre, radius).x).toBeCloseTo(22);
    expect(arcPoint(9, 4, centre, radius).x).toBeCloseTo(178);
    expect(arcPoint(Number.POSITIVE_INFINITY, 4, centre, radius).x).toBeCloseTo(178);
  });

  it("every point lies on the circle", () => {
    for (let value = 0; value <= 4; value += 0.37) {
      const { x, y } = arcPoint(value, 4, centre, radius);
      expect(Math.hypot(x - centre, y - centre)).toBeCloseTo(radius);
      expect(y).toBeLessThanOrEqual(centre + 1e-9);
    }
  });
});

// -------------------------------------------------------------------------------------- the zone list

describe("zoneRowsOf", () => {
  it("every zone with its name, what it does, what else is said of it, and its temperature", () => {
    const rows = zoneRowsOf(shownOf("heat-together"), en, "en");
    expect(rows.map((one) => one.title)).toEqual(["Bedroom", "Hallway", "Kitchen", "Living room", "Study"]);
    const byName = Object.fromEntries(rows.map((one) => [one.title, one]));
    expect(byName["Living room"]).toMatchObject({ id: "entry-living", temperature: "19.8\u00a0°C, set to 21\u00a0°C, 1.2\u00a0°C missing" });
    expect(byName["Bedroom"]?.temperature).toBe("20.4\u00a0°C, set to 21\u00a0°C, 0.6\u00a0°C missing");
    expect(byName["Hallway"]?.temperature).toBe("20.6\u00a0°C, set to 21\u00a0°C, 0.4\u00a0°C missing");
    // a zone that cannot be read has no figure, not a 0
    expect(byName["Study"]?.temperature).toBe("not known");
    for (const one of rows) expect(one.reason).not.toBe("");
  });

  it("the reason is the zone widget's own wording, with its figures beside it", () => {
    const rows = zoneRowsOf(shownOf("heat-together"), en, "en");
    const living = rows.find((one) => one.title === "Living room");
    expect(living?.reason).toBe("Calls the boiler until it has had enough");
    expect(living?.detail).toContain("By temperature: 1.2\u00a0°C below its setpoint");
    expect(living?.detail).not.toContain("points");
    expect(rows.find((one) => one.title === "Study")?.reason).toBe("Not known now");
  });

  it("in Polish", () => {
    const rows = zoneRowsOf(shownOf("heat-together"), pl, "pl");
    expect(rows.find((one) => one.title === "Living room")).toMatchObject({
      reason: "Woła kocioł, aż będzie miała dość",
      temperature: "19,8\u00a0°C, nastawa 21\u00a0°C, brakuje 1,2\u00a0°C",
    });
  });

  it("each zone's points, short, with what stands behind them; none for a zone that cannot be read or is off", () => {
    const of = (say: typeof en, language: string, name: SampleName = "heat-together") =>
      Object.fromEntries(zoneRowsOf(shownOf(name), say, language).map((one) => [one.title, one]));
    const rows = of(en, "en");
    expect(rows["Living room"]).toMatchObject({ points: "100\u00a0pts", some: true });
    expect(rows["Bedroom"]).toMatchObject({ points: "30\u00a0pts", some: true });
    expect(rows["Bedroom"]?.detail).toContain("By per cent: asks for 24% of 1000\u00a0W");
    // its valve is closed: it asks and gives nothing
    expect(rows["Kitchen"]).toMatchObject({ points: "0\u00a0pts", some: false });
    expect(rows["Study"]?.points).toBeNull();
    expect(of(pl, "pl")["Bedroom"]).toMatchObject({ points: "30\u00a0pkt", some: true });
    const quiet = of(en, "en", "idle-nothing");
    expect(quiet["Pantry"]?.points).toBe("0\u00a0pts");
    expect(quiet["Cellar"]?.points).toBeNull();
    expect(quiet["Guest room"]?.points).toBeNull();
  });

  it("at the setpoint it says so, and a setpoint passed is not 'below'", () => {
    const answer = answerOf("heat-together");
    const zones = answer["zones"] as Record<string, unknown>[];
    (zones[0] as Record<string, unknown>)["shortfall"] = 0;
    (zones[1] as Record<string, unknown>)["shortfall"] = -0.4;
    const rows = zoneRowsOf({ kind: "view", view: viewOf(answer) }, en, "en");
    expect(rows.find((one) => one.id === "entry-living")?.temperature).toContain("nothing missing");
    expect(rows.find((one) => one.id === "entry-bedroom")?.temperature).toContain("nothing missing");
  });

  it("in Home Assistant's unit: degrees Fahrenheit are shown as they are, never converted", () => {
    const rows = zoneRowsOf(shownOf("heat-fahrenheit"), en, "en");
    expect(rows.find((one) => one.title === "Living room")?.temperature).toBe("68\u00a0°F, set to 69.8\u00a0°F, 1.8\u00a0°F missing");
    expect(rows.find((one) => one.title === "Bedroom")?.temperature).toBe("68.9\u00a0°F, set to 69.8\u00a0°F, 0.9\u00a0°F missing");
    expect(JSON.stringify(rows)).not.toContain("°C");
    expect(zoneRowsOf(shownOf("heat-fahrenheit"), pl, "pl").find((one) => one.title === "Living room")?.temperature).toContain("brakuje 1,8\u00a0°F");
  });

  it("a zone that is off: why it does not ask, its temperature, and no word of its setpoint", () => {
    const rows = zoneRowsOf(shownOf("idle-nothing"), pl, "pl");
    const off = rows.find((one) => one.reason === "Nie: strefa jest wyłączona");
    expect(off?.temperature).toMatch(/^[\d,]+\u00a0°C$/);
  });

  it("an open window: the temperature and the setpoint, not judged", () => {
    const answer = answerOf("heat-together");
    Object.assign((answer["zones"] as object[])[0] as object, { state: "skipped", role: "quiet", blocked: "window_open" });
    const rows = zoneRowsOf({ kind: "view", view: viewOf(answer) }, en, "en");
    expect(rows.find((one) => one.id === "entry-living")?.temperature).toBe("19.8\u00a0°C, set to 21\u00a0°C");
  });

  it.each([undefined, null, "20", Number.NaN])("a temperature and a setpoint of %s are left out: only what is known is said", (wrong) => {
    const answer = answerOf("heat-together");
    Object.assign((answer["zones"] as object[])[0] as object, { temperature: wrong, setpoint: wrong });
    const rows = zoneRowsOf({ kind: "view", view: viewOf(answer) }, en, "en");
    expect(rows.find((one) => one.id === "entry-living")?.temperature).toBe("1.2\u00a0°C missing");
  });

  it.each([[0.04, "0.04\u00a0°C missing"], [0.54, "0.54\u00a0°C missing"], [0.3, "0.3\u00a0°C missing"], [0, "nothing missing"], [-0.4, "nothing missing"]])(
    "what is missing, %s, is never rounded to nothing",
    (shortfall, expected) => {
      const answer = answerOf("heat-together");
      Object.assign((answer["zones"] as object[])[0] as object, { temperature: null, setpoint: null, shortfall });
      const rows = zoneRowsOf({ kind: "view", view: viewOf(answer) }, en, "en");
      expect(rows.find((one) => one.id === "entry-living")?.temperature).toBe(expected);
    },
  );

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
    for (const one of rows) expect(one.temperature).toBe("not known");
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

  it("the gauge says the points and where the boiler starts, in words for a screen reader too", async () => {
    const element = await page(new Backend());
    const gauge = shadow(element).querySelector("svg.gauge") as Element;
    expect(gauge.getAttribute("role")).toBe("img");
    expect(gauge.getAttribute("aria-label")).toBe("Now 150\u00a0points: the boiler starts from 100");
    expect(words(gauge.querySelector(".big"))).toBe("150");
    expect(words(gauge.querySelector(".unit"))).toBe("points");
    expect(words(gauge.querySelector(".small"))).toBe("the boiler starts from 100");
    // the filled arc, a line between two zones and the mark at 100 with its figure are there
    expect(gauge.querySelectorAll("line.joint")).toHaveLength(2);
    expect(words(gauge.querySelector(".mark"))).toBe("100");
    expect(gauge.querySelector("path.filled")).not.toBeNull();
    expect(gauge.querySelector("line.start")).not.toBeNull();
  });

  it("no points draw no filled arc, but the gauge and its mark stay", async () => {
    const backend = new Backend();
    backend.dashboard = () => answerOf("idle-nothing", { control: "active" });
    const element = await page(backend);
    const gauge = shadow(element).querySelector("svg.gauge") as Element;
    expect(gauge.querySelector("path.filled")).toBeNull();
    expect(gauge.querySelector("path.track")).not.toBeNull();
    expect(gauge.querySelector("line.start")).not.toBeNull();
    expect(words(gauge.querySelector(".big"))).toBe("0");
  });

  it("once the boiler has run: no mark, and under the gauge what is left for the zone that holds the call", async () => {
    const backend = new Backend();
    backend.dashboard = () => answerOf("heat-together", { reason: "lasting", house: { points: 40, ran: true } });
    const element = await page(backend);
    const gauge = shadow(element).querySelector("svg.gauge") as Element;
    expect(gauge.querySelector("line.start")).toBeNull();
    expect(words(gauge.querySelector(".small"))).toBe("the call goes on, zones: 1");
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
    ["a deferred answer that still has points", "defer-active-full-zone"],
  ] as const)("%s: the gauge says it is not known, a dash, no arc filled", async (_label, fixture) => {
    const backend = new Backend();
    backend.dashboard = () => answerOf(fixture);
    const element = await page(backend);
    const gauge = shadow(element).querySelector("svg.gauge") as Element;
    expect(words(gauge.querySelector(".big"))).toBe("—");
    expect(gauge.querySelector("path.filled")).toBeNull();
    expect(gauge.getAttribute("aria-label")).toBe("How many points the zones have is not known now.");
    // the rest of the page still says what it says
    expect(headings(element)).toHaveLength(4);
  });

  it("control not active: the gauge does not say where the boiler starts, the points stay", async () => {
    const backend = new Backend();
    backend.dashboard = () => answerOf("heat-together", { control: "taken" });
    const element = await page(backend);
    const gauge = shadow(element).querySelector("svg.gauge") as Element;
    expect(words(gauge.querySelector(".big"))).toBe("150");
    expect(gauge.querySelector("line.start")).toBeNull();
    expect(gauge.querySelector(".mark")).toBeNull();
    expect(words(gauge.parentElement?.querySelector("p.why") ?? null)).toBe("This answer is not used: another plugin decides");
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

  it("the zones, by name, each with its reason and its temperature", async () => {
    const element = await page(new Backend());
    const rows = [...shadow(element).querySelectorAll(".zones li")];
    expect(rows.map((one) => words(one.querySelector(".name")))).toEqual(["Bedroom", "Hallway", "Kitchen", "Living room", "Study"]);
    expect(words(rows[3]?.querySelector(".temperature") ?? null)).toBe("19.8 °C, set to 21 °C, 1.2 °C missing");
    expect(words(rows[3]?.querySelector(".reason") ?? null)).toContain("Calls the boiler until it has had enough");
    expect(words(rows[4]?.querySelector(".temperature") ?? null)).toBe("not known");
  });

  it("each zone's points beside its name, and under the gauge the zones that count and why the sum is what it is", async () => {
    const element = await page(new Backend());
    const rows = [...shadow(element).querySelectorAll(".zones li")];
    expect(rows.map((one) => words(one.querySelector(".points")))).toEqual(["30 pts", "20 pts", "0 pts", "100 pts", ""]);
    expect(rows[2]?.querySelector(".points")?.classList.contains("zero")).toBe(true);
    expect(words(shadow(element).querySelector(".counted"))).toBe("Zones that count: 3 of 5: Living room (100 pts), Bedroom (30 pts), Hallway (20 pts)");
    // what is not known names nobody
    const backend = new Backend();
    backend.dashboard = () => answerOf("defer-active-full-zone");
    expect(shadow(await page(backend)).querySelector(".counted")).toBeNull();
  });

  it("°F: Home Assistant's own unit is the page's", async () => {
    const backend = new Backend();
    backend.dashboard = () => answerOf("heat-fahrenheit");
    const element = await page(backend);
    const lacks = [...shadow(element).querySelectorAll(".zones .temperature")].map(words);
    expect(lacks).toEqual(["68.9 °F, set to 69.8 °F, 0.9 °F missing", "68 °F, set to 69.8 °F, 1.8 °F missing"]);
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
    backend.history = () => recordOf({ zones: [{ id: "entry-living", title }], points: [row(AT.first, 100, true, 100, null, "plugin", [[0, "full"]])] });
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
      recordOf({ points: [row(AT.first, 100, true, 100, null, "plugin", [[9, "full"]])] }),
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
