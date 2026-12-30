// @vitest-environment happy-dom
// The chart of the tab as an element (plan J §D.4): what it draws for a record, what a
// reader who cannot see it is told, how the keyboard and a tap put a cursor on a moment, and that a
// zone's name is only ever text. Also the two step lines it draws with (`stepPath`, `stepArea`).
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { CHART_TAG, HistoryChart, defineChart, stepArea, stepPath } from "../src/chart";
import { clockText, dayClockText, historyOf, modelOf, readoutAt, readoutText, type HistoryView, type LevelSpan } from "../src/history";
import { translations } from "../src/texts";
import { AT, DAY, FROM, NOW, bothWaysRecord, busyRecord, filledRecord, recordOf, row, temperatureRecord } from "./history-support";

// The clock of the tests is Warsaw's (read when the process starts).
vi.hoisted(() => {
  process.env["TZ"] = "Europe/Warsaw";
});

beforeAll(() => {
  defineChart();
});

const mounted: HTMLElement[] = [];

// The page's "today" is the sample record's day, whatever day the tests run on.
beforeEach(() => {
  clockAt(NOW);
});

afterEach(() => {
  for (const element of mounted.splice(0)) element.remove();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

interface Props {
  language?: string;
  narrow?: boolean;
  failed?: boolean;
}

/** The chart of a record, over the whole day unless a test says otherwise (`null`: as it opens). */
async function chartOf(history: HistoryView | null, props: Props = {}, hours: 1 | 6 | 24 | null = 24): Promise<HistoryChart> {
  const element = document.createElement(CHART_TAG) as HistoryChart;
  Object.assign(element, { history, language: "en", narrow: false, failed: false, ...props });
  document.body.append(element);
  mounted.push(element);
  await element.updateComplete;
  if (hours !== null) await choose(element, hours);
  return element;
}

/** Press the button of so many hours; nothing where the chart has none (no record). */
async function choose(chart: HistoryChart, hours: 1 | 6 | 24): Promise<void> {
  const button = root(chart).querySelectorAll<HTMLButtonElement>(".ranges button")[[1, 6, 24].indexOf(hours)];
  button?.click();
  await chart.updateComplete;
}

/** The whole day's chart begins where the sample record does. */
const START = AT.first;
/** A row's name, without the words of its state beside it. */
const rowNames = (chart: HistoryChart): string[] => all(chart, ".row-label > span:first-child").map(words);

const root = (chart: HistoryChart): ShadowRoot => {
  if (chart.shadowRoot === null) throw new Error("no shadow root");
  return chart.shadowRoot;
};
const all = (chart: HistoryChart, selector: string): Element[] => [...root(chart).querySelectorAll(selector)];
const one = (chart: HistoryChart, selector: string): Element => {
  const found = root(chart).querySelector(selector);
  if (found === null) throw new Error(`nothing matches ${selector}`);
  return found;
};
const words = (element: Element | ShadowRoot): string => (element.textContent ?? "").replace(/\s+/g, " ").trim();

const viewOf = (answer = filledRecord()): HistoryView => historyOf(answer);

/** The key a reader presses on the focused chart. */
async function press(chart: HistoryChart, key: string): Promise<KeyboardEvent> {
  const event = new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true });
  one(chart, ".plot").dispatchEvent(event);
  await chart.updateComplete;
  return event;
}

/** The moment the readout says (its first line, "Fri 02:00 PM"), or `null` while there is a hint. */
const readoutTime = (chart: HistoryChart): string | null => {
  const time = root(chart).querySelector(".readout .time");
  return time === null ? null : words(time).replace(/^(The chosen moment|Wybrana chwila): /, "");
};

// ------------------------------------------------------------------------------------------ the lines

describe("stepPath", () => {
  const x = (time: number): number => time;
  const y = (value: number): number => 100 - value * 10;
  const span = (from: number, to: number, askedW: number | null): LevelSpan => ({
    from,
    to,
    gap: askedW === null,
    shortage: null,
    askedW,
    thresholdW: null,
    endW: null,
    call: null,
    decidedBy: "plugin",
  });
  const watts = (one: LevelSpan): number | null => one.askedW;

  it("holds a value across its stretch and steps at the next", () => {
    expect(stepPath([span(0, 10, 2)], watts, x, y)).toBe("M0 80H10");
    expect(stepPath([span(0, 10, 2), span(10, 20, 3)], watts, x, y)).toBe("M0 80H10V70H20");
    expect(stepPath([span(0, 10, 2), span(10, 20, 0)], watts, x, y)).toBe("M0 80H10V100H20");
  });

  it("is broken where there is no value: no line across it, and never at zero", () => {
    expect(stepPath([span(0, 10, 2), span(10, 20, null), span(20, 30, 3)], watts, x, y)).toBe("M0 80H10M20 70H30");
    expect(stepPath([span(0, 10, null)], watts, x, y)).toBe("");
    expect(stepPath([span(0, 10, null), span(10, 20, null)], watts, x, y)).toBe("");
    expect(stepPath([], watts, x, y)).toBe("");
    // a gap that opens and closes does not draw the line down to the baseline
    expect(stepPath([span(0, 10, 2), span(10, 20, null)], watts, x, y)).not.toContain("V100");
  });

  it("a known zero is drawn at the baseline, and differs from nothing", () => {
    expect(stepPath([span(0, 10, 0)], watts, x, y)).toBe("M0 100H10");
  });

  it("rounds a coordinate to a tenth", () => {
    expect(stepPath([span(0, 10 / 3, 1.23456)], watts, x, y)).toBe("M0 87.7H3.3");
  });

  it("two runs after a gap each start with a move", () => {
    const list = [span(0, 5, 1), span(5, 6, null), span(6, 9, 2), span(9, 12, 2.5)];
    expect(stepPath(list, watts, x, y)).toBe("M0 90H5M6 80H9V75H12");
  });
});

describe("stepArea", () => {
  const x = (time: number): number => time;
  const y = (value: number): number => 100 - value * 10;
  const span = (from: number, to: number, value: number | null): LevelSpan => ({
    from,
    to,
    gap: value === null,
    shortage: null,
    askedW: value,
    thresholdW: null,
    endW: null,
    call: null,
    decidedBy: "plugin",
  });
  const value = (one: LevelSpan): number | null => one.askedW;

  it("closes a shape down to the baseline at each end of an unbroken run", () => {
    expect(stepArea([span(0, 10, 2)], value, x, y, 100)).toBe("M0 100V80H10V100Z");
    expect(stepArea([span(0, 10, 2), span(10, 20, 3)], value, x, y, 100)).toBe("M0 100V80H10V70H20V100Z");
  });

  it("one shape for each run; a gap is not filled", () => {
    expect(stepArea([span(0, 10, 2), span(10, 20, null), span(20, 30, 3)], value, x, y, 100)).toBe(
      "M0 100V80H10V100ZM20 100V70H30V100Z",
    );
    expect(stepArea([span(0, 10, null), span(10, 20, 1)], value, x, y, 100)).toBe("M10 100V90H20V100Z");
  });

  it("nothing known, nothing filled", () => {
    expect(stepArea([], value, x, y, 100)).toBe("");
    expect(stepArea([span(0, 10, null)], value, x, y, 100)).toBe("");
  });
});

// ---------------------------------------------------------------------------------------- what is drawn

describe("the chart of a record", () => {
  it("draws nothing before it has a record", async () => {
    const chart = await chartOf(null);
    expect(words(root(chart))).toBe("");
    expect(all(chart, "svg")).toHaveLength(0);
  });

  it("an empty record says it fills with time, in both languages, and draws no axes", async () => {
    const empty = viewOf(recordOf());
    expect(words(root(await chartOf(empty)))).toContain("The chart fills with time: nothing has been recorded yet.");
    const chart = await chartOf(empty, { language: "pl" });
    expect(words(root(chart))).toContain("Wykres wypełni się z czasem: nic jeszcze nie zapisano.");
    expect(all(chart, "svg")).toHaveLength(0);
    expect(all(chart, ".plot")).toHaveLength(0);
  });

  it("a record: one chart of how near a start was, a bar for each zone, one for the call, the time axis", async () => {
    const chart = await chartOf(viewOf());
    const svgs = all(chart, "svg");
    expect(svgs).toHaveLength(1 + 2 + 1 + 1);
    // every one that says something is an image with its own words; the axis is decoration
    expect(svgs.filter((svg) => svg.getAttribute("role") === "img")).toHaveLength(4);
    expect(svgs[svgs.length - 1]?.getAttribute("aria-hidden")).toBe("true");
    expect(words(one(chart, ".title"))).toBe("How near the boiler was to starting");
    expect(rowNames(chart)).toEqual(["Living room", "Bedroom", "Boiler call (the plugin's call, not the flame)"]);
  });

  it("the call's row says what it is: the plugin's call, not the flame", async () => {
    const chart = await chartOf(viewOf(), { language: "pl" });
    expect(rowNames(chart)).toContain("Wezwanie kotła (wezwanie wtyczki, nie płomień)");
  });

  it("the axis ends in 'now', and no mark crowds it", async () => {
    const chart = await chartOf(viewOf());
    const axis = all(chart, "svg").at(-1) as Element;
    const texts = [...axis.querySelectorAll("text")];
    expect(words(texts[texts.length - 1] as Element)).toBe("now");
    expect(texts.length).toBeGreaterThan(2);
    const right = 640 - 12;
    for (const text of texts.slice(0, -1)) expect(Number(text.getAttribute("x"))).toBeLessThan(right - 44);
    const polish = await chartOf(viewOf(), { language: "pl" });
    const last = [...(all(polish, "svg").at(-1) as Element).querySelectorAll("text")].at(-1) as Element;
    expect(words(last)).toBe("teraz");
  });

  it.each([["en", {}], ["pl", { language: "pl" }], ["en", { failed: true }]] as const)("no mark touches the words at the axis' edge, whatever the minute (%s, %o)", async (_language, props) => {
    for (let minutes = 0; minutes < 60; minutes += 5) {
      const now = NOW + minutes * 60;
      const points = [row(now - 5 * 3600, 100, true, 1000, "plugin", [[0, "full"], [1, "none"]])];
      const chart = await chartOf(viewOf(recordOf({ to: now, points })), props, 6);
      const texts = [...(all(chart, "svg").at(-1) as Element).querySelectorAll("text")];
      const edge = texts.at(-1) as Element;
      const free = Number(edge.getAttribute("x")) - words(edge).length * 7;
      const last = texts.at(-2) as Element;
      expect(Number(last.getAttribute("x")) + (words(last).length / 2) * 7).toBeLessThan(free);
    }
  });

  it("the axis marks are the clock's own, in the language's form", async () => {
    const chart = await chartOf(viewOf(), { language: "pl" });
    const axis = all(chart, "svg").at(-1) as Element;
    const labels = [...axis.querySelectorAll("text")].slice(0, -1).map(words);
    expect(labels).toEqual(["16:00", "20:00", "00:00", "04:00", "08:00"]);
  });

  it("on a phone the chart is lower and the axis marks are further apart", async () => {
    const wide = await chartOf(viewOf());
    const narrow = await chartOf(viewOf(), { narrow: true });
    const height = (chart: HistoryChart) => Number(all(chart, "svg")[0]?.getAttribute("height"));
    expect(height(wide)).toBe(170);
    expect(height(narrow)).toBe(140);
    const marks = (chart: HistoryChart) => (all(chart, "svg").at(-1) as Element).querySelectorAll("text").length;
    expect(marks(narrow)).toBeLessThan(marks(wide));
  });

  it("the legend names every kind on the chart, in words, in both languages", async () => {
    const chart = await chartOf(viewOf());
    expect(root(chart).querySelector(".legend")?.getAttribute("aria-label")).toBe("Legend");
    expect(all(chart, ".legend li").map(words)).toEqual([
      "By power",
      "Needs heat and counts",
      "Needs heat, does not count",
      "Needs none",
      "No data",
      "Versatile Thermostat or another plugin decided",
    ]);
    const polish = await chartOf(viewOf(), { language: "pl" });
    const legend = all(polish, ".legend li").map(words);
    expect(legend).toContain("Według mocy");
    expect(legend).toContain("Brak danych");
    expect(legend).toContain("Decydował Versatile Thermostat lub inna wtyczka");
    expect(legend).toContain("Potrzebuje ciepła, ale się nie liczy");
    expect(root(polish).querySelector(".legend")?.getAttribute("aria-label")).toBe("Legenda");
  });

  it("the legend names nothing that is not on the chart", async () => {
    const points = [row(NOW - 5 * 3600, 400, false, 1000, "plugin", [[0, "full"], [1, "none"]])];
    const chart = await chartOf(viewOf(recordOf({ points })), {}, 6);
    expect(all(chart, ".legend li").map(words)).toEqual(["By power", "Needs heat and counts", "Needs none"]);
  });

  it("a legend swatch for every kind has its own look (so no meaning rests on colour alone)", async () => {
    const chart = await chartOf(viewOf());
    const swatches = all(chart, ".legend .sw").map((swatch) => swatch.getAttribute("class"));
    expect(new Set(swatches).size).toBe(swatches.length);
  });

  it("no raw key, placeholder or value anywhere, in either language", async () => {
    for (const language of ["en", "pl"]) {
      const chart = await chartOf(viewOf(filledRecord()), { language, failed: true });
      expect(words(root(chart))).not.toMatch(/\{\w+\}|dashboard\.|undefined|NaN|\bnull\b|\[object/);
      for (const element of all(chart, "[aria-label]")) {
        expect(element.getAttribute("aria-label")).not.toMatch(/\{\w+\}|dashboard\.|undefined|NaN|\bnull\b/);
      }
    }
  });

  it("every pattern has an id of its own, within the chart and from one chart to the next", async () => {
    const first = await chartOf(viewOf(filledRecord()));
    const second = await chartOf(viewOf(filledRecord()));
    const ids = [...all(first, "[id]"), ...all(second, "[id]")].map((element) => element.id);
    expect(ids.length).toBeGreaterThan(8);
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe("what the upper chart shows of a day", () => {
  it("no data is an even ground with its words, never drawn as zero: in a gap, and where nothing was known", async () => {
    const chart = await chartOf(viewOf());
    const level = all(chart, "svg")[0] as Element;
    // the gap (the stretch of Versatile Thermostat with no figure after it has its own pattern)
    expect(level.querySelectorAll("rect.nodata")).toHaveLength(1);
    // the line is never drawn there: only two runs of it (3600-14400 and 30000-end)
    const line = level.querySelector(".level-line")?.getAttribute("d") ?? "";
    expect(line.match(/M/g)).toHaveLength(2);
  });

  it("the stretch Versatile Thermostat decided is marked, and only that", async () => {
    const chart = await chartOf(viewOf());
    const level = all(chart, "svg")[0] as Element;
    expect(level.querySelectorAll("rect.band-vt")).toHaveLength(1);
    expect(level.querySelector("rect.band-vt")?.getAttribute("fill")).toMatch(/-levels-vt\)$/);
    // a record the plugin decided all day has none
    const plain = await chartOf(viewOf(recordOf({ points: [row(AT.first, 100, true, 1000, "plugin", [[0, "full"], [1, "none"]])] })));
    expect((all(plain, "svg")[0] as Element).querySelectorAll("rect.band-vt")).toHaveLength(0);
  });

  it("a day of nothing known draws no line, no area and no start at all", async () => {
    const unknown = viewOf(recordOf({ points: [row(AT.first, null, null, null, "plugin", [[0, "unknown"], [1, "unknown"]])] }));
    const chart = await chartOf(unknown);
    const level = all(chart, "svg")[0] as Element;
    for (const selector of [".level-line", ".level-area"]) expect(level.querySelector(selector), selector).toBeNull();
    expect(level.querySelector(".start")?.getAttribute("d")).toBe("");
    expect(level.querySelector(".start-text")).toBeNull();
    expect(level.querySelectorAll("rect.nodata").length).toBeGreaterThan(0);
  });

  it("the start stands at two thirds, over everything else, and names itself; with no end known there is no second line, and never a figure", async () => {
    const chart = await chartOf(viewOf());
    const level = all(chart, "svg")[0] as Element;
    const start = level.querySelector(".start")?.getAttribute("d") ?? "";
    // the scale is 0 to 1.5 of the start on 154 px: the start is at 59.3
    expect(start).toContain(" 59.3H");
    expect([...start.matchAll(/V([\d.]+)/g)].every((found) => found[1] === "59.3")).toBe(true);
    const drawn = [...level.querySelectorAll("path")].map((path) => path.getAttribute("class"));
    expect(drawn.slice(-2)).toEqual(["halo", "start"]);
    expect(words(level.querySelector(".start-text") as Element)).toBe("the boiler starts");
    for (const text of level.querySelectorAll("text")) expect(words(text), "no figure on the axis").not.toMatch(/\d/);
    const polish = await chartOf(viewOf(), { language: "pl" });
    expect(words(one(polish, ".start-text"))).toBe("kocioł rusza");
  });

  it("where Versatile Thermostat decided, the plugin's start is not drawn and nothing names it", async () => {
    const points = [row(AT.first, 100, true, 1000, "vt", [[0, "full"], [1, "none"]])];
    const level = all(await chartOf(viewOf(recordOf({ points }))), "svg")[0] as Element;
    for (const selector of [".start", ".halo"]) expect(level.querySelector(selector)?.getAttribute("d")).toBe("");
    expect(level.querySelector(".start-text")).toBeNull();
    expect(level.querySelector(".level-line")?.getAttribute("d")).not.toBe("");
  });

  it("the start's words stay on the chart when it began near its right edge", async () => {
    // Versatile Thermostat decided until ten minutes ago: the plugin's line begins there.
    const points = [
      row(NOW - 5 * 3600, null, null, 1000, "vt", [[0, "unknown"]]),
      row(NOW - 600, 50, false, 1000, "plugin", [[0, "none"]]),
    ];
    const text = one(await chartOf(viewOf(recordOf({ points })), {}, 6), ".start-text");
    expect(words(text)).toBe("the boiler starts");
    expect(text.getAttribute("text-anchor")).toBe("end");
    expect(Number(text.getAttribute("x"))).toBe(640 - 12);
  });

  it("the start's words stand where no line passes behind them", async () => {
    const at = (hours: number, asked: number) => row(NOW - hours * 3600, asked, asked >= 1000, 1000, "plugin", [[0, "full"], [1, "none"]]);
    const chart = await chartOf(viewOf(recordOf({ points: [at(6, 1100), at(4, 200)] })), {}, 6);
    // two hours just over the start of the six on 616 px: the words begin after them, over the start
    const start = Number(/ ([\d.]+)H/.exec(one(chart, ".start").getAttribute("d") ?? "")?.[1]);
    expect(start).toBeGreaterThan(0);
    expect(Number(one(chart, ".start-text").getAttribute("x"))).toBeGreaterThan(12 + 616 / 3);
    expect(Number(one(chart, ".start-text").getAttribute("y"))).toBeLessThan(start);
    // just over it all the time: under the start; far over it: over the start again
    const y = async (asked: number) => Number(one(await chartOf(viewOf(recordOf({ points: [at(6, asked)] })), {}, 6), ".start-text").getAttribute("y"));
    expect(await y(1100)).toBeGreaterThan(start);
    expect(await y(1500)).toBeLessThan(start);
    expect(await y(900)).toBeLessThan(start);
  });

  it("no hour of the time axis is cut by the chart's left edge", async () => {
    for (const minutes of [0, 5, 10, 30, 55]) {
      const to = NOW + minutes * 60;
      const points = [row(to - DAY + 60, 0, false, 1000, "plugin", [[0, "none"], [1, "none"]])];
      for (const hours of [1, 6, 24] as const) {
        const chart = await chartOf(viewOf(recordOf({ from: to - DAY, to, points })), {}, hours);
        for (const text of (all(chart, "svg").at(-1) as Element).querySelectorAll("text")) {
          const half = text.getAttribute("text-anchor") === "middle" ? (words(text).length * 7) / 2 : 0;
          expect(Number(text.getAttribute("x")) - half, `${minutes} ${hours} ${words(text)}`).toBeGreaterThanOrEqual(0);
        }
      }
    }
  });

  it.each([0, 1000, 1500, 12_000])("%s W of 1000 W stay inside the chart, more than the top at the top", async (most) => {
    const points = [row(AT.first, most, most >= 1000, 1000, "plugin", [[0, "full"], [1, "none"]])];
    const chart = await chartOf(viewOf(recordOf({ points })));
    const level = all(chart, "svg")[0] as Element;
    for (const selector of [".level-line", ".level-area", ".start"]) {
      const d = level.querySelector(selector)?.getAttribute("d") ?? "";
      expect(d, selector).not.toBe("");
      expect(d, selector).not.toMatch(/NaN|Infinity|undefined/);
      for (const found of d.matchAll(/V(-?[\d.]+)/g)) {
        expect(Number(found[1]), selector).toBeGreaterThanOrEqual(8);
        expect(Number(found[1]), selector).toBeLessThanOrEqual(162);
      }
    }
    const y = String(Math.round((162 - (Math.min(most, 1500) / 1500) * 154) * 10) / 10);
    expect(level.querySelector(".level-line")?.getAttribute("d")).toMatch(new RegExp(`^M[\\d.]+ ${y}H`));
  });

  it("the upper chart tells in words what it is, and the rows what they show", async () => {
    const chart = await chartOf(viewOf());
    const labels = all(chart, "svg[role=img]").map((svg) => svg.getAttribute("aria-label") ?? "");
    expect(labels[0]).toBe(
      "How near the open zones were to starting the boiler over the last hours. The rows below say what each zone and the boiler's call did.",
    );
    expect(labels[1]).toMatch(/^Living room: /);
    expect(labels[2]).toMatch(/^Bedroom: /);
    expect(labels[3]).toMatch(/^Boiler call \(the plugin's call, not the flame\): /);
  });
});

describe("where a call by power ends", () => {
  /** Six hours at `asked` watts of 1000, a call ending under `end`; the upper chart, 154 px for 1.5 of the start. */
  const drawn = async (end: number | null, asked = 500, shortage: number | null = null, language = "en", by = "plugin") => {
    const points = [row(NOW - 7 * 3600, asked, asked >= (end ?? 0), 1000, by, [[0, "full"], [1, "none"]], shortage, end)];
    return all(await chartOf(viewOf(recordOf({ points })), { language }, 6), "svg")[0] as Element;
  };
  const height = (level: Element, selector: string): number => Number(/ ([\d.]+)H/.exec(level.querySelector(selector)?.getAttribute("d") ?? "")?.[1]);
  const START = 59.3;
  const within = (level: Element, selector: string): Element => {
    const found = level.querySelector(selector);
    if (found === null) throw new Error(`nothing matches ${selector}`);
    return found;
  };

  it("a finer line under the start's, drawn before it, and its name under it", async () => {
    const level = await drawn(800);
    expect(height(level, ".end")).toBeCloseTo(162 - 0.8 * (154 / 1.5), 0);
    expect(height(level, ".start")).toBe(START);
    const paths = [...level.querySelectorAll("path")].map((path) => path.getAttribute("class"));
    expect(paths.slice(-4)).toEqual(["halo fine", "end", "halo", "start"]);
    const text = within(level, ".end-text");
    expect(words(text)).toBe("the boiler stops");
    expect(Number(text.getAttribute("y"))).toBeGreaterThan(height(level, ".end"));
    expect(Number(within(level, ".start-text").getAttribute("y"))).toBeLessThan(START);
    expect(words(within(await drawn(800, 500, null, "pl"), ".end-text"))).toBe("kocioł staje");
  });

  it("beside zones by temperature its name says that it is the end by power", async () => {
    expect(words(within(await drawn(800, 500, 0.5), ".end-text"))).toBe("stops by power");
    expect(words(within(await drawn(800, 500, 0.5, "pl"), ".end-text"))).toBe("staje według mocy");
  });

  it("by power alone, where a call went on under it (a zone's own watts), it is the end of the zones together", async () => {
    const at = async (asked: number, call: boolean, language = "en") => {
      const points = [row(NOW - 7 * 3600, asked, call, 1000, "plugin", [[0, "full"], [1, "none"]], null, 800)];
      return words(within(all(await chartOf(viewOf(recordOf({ points })), { language }, 6), "svg")[0] as Element, ".end-text"));
    };
    expect(await at(300, true)).toBe("held together to here");
    expect(await at(300, true, "pl")).toBe("razem trzymają dotąd");
    expect(await at(300, false)).toBe("the boiler stops");
    expect(await at(800, true)).toBe("the boiler stops");
  });

  it("a home that calls by temperature alone has none, whatever the record says", async () => {
    const points = [row(NOW - 7 * 3600, null, true, 1000, "plugin", [[0, "full"]], 0.5, 800)];
    const level = all(await chartOf(viewOf(recordOf({ points })), {}, 6), "svg")[0] as Element;
    for (const selector of [".end", ".end-text"]) expect(level.querySelector(selector), selector).toBeNull();
    expect(words(within(level, ".start-text"))).toBe("the boiler starts");
  });

  it.each([
    [999, START + 6],
    [950, START + 6],
    [900, 162 - 0.9 * (154 / 1.5)],
    [10, 162 - 5],
  ])("an end of %s W is never drawn so near the start or the ground that two lines read as one", async (end, y) => {
    expect(height(await drawn(end), ".end")).toBeCloseTo(y, 0);
  });

  it("the watts are drawn on the side of the end where they are", async () => {
    for (const end of [990, 950, 700, 30, 10]) {
      const line = height(await drawn(end), ".end");
      expect(height(await drawn(end, end), ".level-line"), `${end} at the end`).toBeLessThanOrEqual(line);
      expect(height(await drawn(end, end - 2), ".level-line"), `${end} under it`).toBeGreaterThan(line);
      expect(height(await drawn(end, 0), ".level-line")).toBe(162);
    }
  });

  it("without a hysteresis it is the start's own line, named over it and under it", async () => {
    for (const asked of [500, 1100, 1500]) {
      const level = await drawn(1000, asked);
      expect(level.querySelector(".end")).toBeNull();
      expect(Number(within(level, ".start-text").getAttribute("y"))).toBeLessThan(START);
      expect(words(within(level, ".end-text"))).toBe("the boiler stops");
      expect(Number(within(level, ".end-text").getAttribute("y"))).toBeGreaterThan(START);
    }
  });

  it.each([0, null])("an end of %s: only at nothing, or not known, has neither a line nor a name", async (end) => {
    const level = await drawn(end);
    for (const selector of [".end", ".end-text"]) expect(level.querySelector(selector), selector).toBeNull();
    expect(height(level, ".start")).toBe(START);
  });

  it("near the ground its name stands over it, inside the chart", async () => {
    const level = await drawn(60, 0);
    const y = Number(within(level, ".end-text").getAttribute("y"));
    expect(y).toBeLessThan(height(level, ".end"));
    expect(y).toBeGreaterThan(START);
  });

  it("where Versatile Thermostat decided there is none", async () => {
    const level = await drawn(800, 500, null, "en", "vt");
    for (const selector of [".end", ".end-text"]) expect(level.querySelector(selector), selector).toBeNull();
  });

  it("a new hysteresis moves the line from then on, not before", async () => {
    const at = (hours: number, end: number | null) => row(NOW - hours * 3600, 500, false, 1000, "plugin", [[0, "full"], [1, "none"]], null, end);
    const level = all(await chartOf(viewOf(recordOf({ points: [at(7, null), at(4, 800), at(2, 600)] })), {}, 6), "svg")[0] as Element;
    const [from, to] = [12 + 616 / 3, 12 + (616 * 2) / 3].map((x) => Math.round(x * 10) / 10);
    const y = (end: number) => Math.round((162 - (end / 1000) * (154 / 1.5)) * 10) / 10;
    expect(within(level, ".end").getAttribute("d")).toBe(`M${from} ${y(800)}H${to}V${y(600)}H628`);
  });

  it.each([
    [[950, 100], 2.5],
    [[950, 100], 5],
    [[100, 950], 2.5],
    [[100, 950], 5],
    [[1000, 60], 3],
  ])("ends of %o W, the second for %s hours: the two names never stand on each other or on the start's line", async ([before, after], hours) => {
    const at = (since: number, end: number | undefined) => row(NOW - since * 3600, 0, false, 1000, "plugin", [[0, "none"], [1, "none"]], null, end ?? null);
    for (const width of [240, 340, 640]) {
      const chart = await chartOf(viewOf(recordOf({ points: [at(7, before), at(hours, after)] })), {}, 6);
      (chart as unknown as { width: number }).width = width;
      await chart.updateComplete;
      const level = all(chart, "svg")[0] as Element;
      const start = height(level, ".start");
      expect(Number(within(level, ".start-text").getAttribute("y")), `${width} px`).toBe(Math.round((start - 7) * 10) / 10);
      // the letters reach ten pixels up from their foot
      expect(Number(within(level, ".end-text").getAttribute("y")) - 10, `${width} px`).toBeGreaterThan(start);
    }
  });

  const lefts = (level: Element): number[] => [".start-text", ".end-text"].map((selector) => Number(within(level, selector).getAttribute("x")));
  const levelOf = async (points: unknown[][]) => all(await chartOf(viewOf(recordOf({ points })), {}, 6), "svg")[0] as Element;

  it("its name begins at the left, right under the start's, whatever line passes there", async () => {
    const at = (hours: number, asked: number, end = 900) => row(NOW - hours * 3600, asked, true, 1000, "plugin", [[0, "full"], [1, "none"]], null, end);
    for (const points of [[at(7, 200)], [at(7, 800), at(4, 200)], [at(7, 800), at(5, 750), at(3, 820), at(1, 780)], [at(7, 200, 1000)], [at(7, 200, 60)]]) {
      expect(lefts(await levelOf(points))).toEqual([18, 18]);
    }
  });

  it("where the start's name moves off a line that passes behind it, the end's moves with it", async () => {
    const at = (hours: number, asked: number) => row(NOW - hours * 3600, asked, true, 1000, "plugin", [[0, "full"], [1, "none"]], null, 900);
    const [start, end] = lefts(await levelOf([at(7, 1100), at(4, 200)]));
    expect(start).toBeGreaterThan(12 + 616 / 3);
    expect(end).toBe(start);
  });

  it("in the hours without an end its name begins where its line does", async () => {
    // the plugin began to record the end two hours ago of the six, or stopped knowing it after one
    const at = (hours: number, end: number | null) => row(NOW - hours * 3600, 0, false, 1000, "plugin", [[0, "none"], [1, "none"]], null, end);
    const [start, end] = lefts(await levelOf([at(7, null), at(2, 900)]));
    expect(start).toBe(18);
    expect(end).toBeCloseTo(12 + (616 * 4) / 6 + 6, 0);
    expect(lefts(await levelOf([at(7, 900), at(5, null)]))).toEqual([18, 18]);
    expect(lefts(await levelOf([at(7, 900), at(5.9, null), at(3, 900)]))[1]).toBeCloseTo(12 + 616 / 2 + 6, 0);
  });
});

describe("a line for each way of calling in use", () => {
  const level = async (record: Parameters<typeof historyOf>[0], props: Props = {}) => {
    const chart = await chartOf(historyOf(record), props);
    return { chart, svg: all(chart, "svg")[0] as Element };
  };
  const heights = (path: Element | null | undefined): string[] => [...(path?.getAttribute("d") ?? "").matchAll(/(?:V|M[\d.]+ )([\d.]+)/g)].map((found) => found[1] ?? "");

  it("both: by power solid with its area, by temperature dotted, each as a share of its own start", async () => {
    const { chart, svg } = await level(bothWaysRecord());
    expect([...svg.querySelectorAll(".level-line")].map((line) => line.classList.contains("dotted"))).toEqual([false, true]);
    expect(svg.querySelectorAll(".level-area")).toHaveLength(1);
    // 1500, 500 and 2000 W of 1000 W; 0.6, 0.2 and 1.2 of the start: 154 px for 1.5
    expect(heights(svg.querySelector(".level-line:not(.dotted)"))).toEqual(["8", "110.7", "8"]);
    expect(heights(svg.querySelector(".level-line.dotted"))).toEqual(["100.4", "141.5", "38.8"]);
    expect(svg.querySelectorAll(".start")).toHaveLength(1);
    const marks = all(chart, ".legend li").slice(0, 2);
    expect(marks.map(words)).toEqual(["By power", "By temperature"]);
    expect(marks.map((mark) => mark.querySelector(".sw")?.className)).toEqual(["sw line", "sw dotted"]);
  });

  it("by temperature alone: one solid line with its area, and nothing of the other way", async () => {
    for (const language of ["en", "pl"]) {
      const { chart, svg } = await level(temperatureRecord(), { language });
      expect(svg.querySelectorAll(".level-line")).toHaveLength(1);
      expect(svg.querySelector(".level-line.dotted")).toBeNull();
      expect(svg.querySelectorAll(".level-area")).toHaveLength(1);
      expect(svg.querySelector(".start")?.getAttribute("d")).toContain(" 59.3H");
      await press(chart, "End");
      expect(words(root(chart))).not.toMatch(/\d\u00a0W\b|By power|Według mocy|threshold|próg/);
      expect(words(root(chart))).toMatch(/By temperature|Według temperatury/);
    }
  });

  it("by power alone: nothing of temperature", async () => {
    for (const language of ["en", "pl"]) {
      const { chart, svg } = await level(filledRecord(), { language });
      expect(svg.querySelectorAll(".level-line")).toHaveLength(1);
      await press(chart, "End");
      expect(words(root(chart))).not.toMatch(/temperat/i);
    }
  });

  it("while there was no threshold the line by power breaks, and the other goes on", async () => {
    const points = [
      row(AT.first, 500, false, 1000, "plugin", [[0, "full"], [1, "full"]], 0.5),
      row(AT.second, 500, false, null, "plugin", [], 0.5),
      row(AT.last, 500, false, 1000, "plugin", [], 0.5),
    ];
    const { svg } = await level(recordOf({ points }));
    expect(svg.querySelector(".level-line:not(.dotted)")?.getAttribute("d")?.match(/M/g)).toHaveLength(2);
    expect(svg.querySelector(".level-line.dotted")?.getAttribute("d")?.match(/M/g)).toHaveLength(1);
    // the start is still there: by temperature there is one all the time
    expect(svg.querySelector(".start")?.getAttribute("d")?.match(/M/g)).toHaveLength(1);
    expect(svg.querySelectorAll("rect.nodata")).toHaveLength(0);
  });

  it.each([["en", "no power threshold in VT"], ["pl", "brak progu mocy w VT"]])("by power without a threshold at all (%s): no line, no start, and the words why, not 'no data'", async (language, why) => {
    const points = [row(AT.first, 500, false, null, "plugin", [[0, "full_uncounted"], [1, "none"]])];
    const { svg } = await level(recordOf({ points }), { language });
    expect(svg.querySelector(".level-line")?.getAttribute("d")).toBe("");
    expect(svg.querySelector(".start")?.getAttribute("d")).toBe("");
    expect(svg.querySelectorAll("rect.nodata")).toHaveLength(0);
    expect([...svg.querySelectorAll("text")].map(words)).toEqual([why]);
  });

  it("the small chart of a widget names the lines only where there are two", async () => {
    const small = async (record: Parameters<typeof historyOf>[0]) => all(await chartOf(historyOf(record), { compact: true } as Props, null), ".legend li").map(words);
    expect(await small(bothWaysRecord())).toEqual(["By power", "By temperature"]);
    expect(await small(filledRecord())).toEqual([]);
    expect(await small(temperatureRecord())).toEqual([]);
  });
});

describe("what the rows tell a reader who cannot see them", () => {
  it("each bar says how long each state lasted, the longest first", async () => {
    const chart = await chartOf(viewOf());
    const label = (at: number) => all(chart, "svg[role=img]")[at]?.getAttribute("aria-label") ?? "";
    expect(label(1)).toMatch(/^Living room: needs heat and counts: 17 h 40 min; /);
    expect(label(1)).toContain("needs none: 1 h");
    expect(label(1)).toContain("no data: 1 h");
    expect(label(3)).toContain("the plugin calls the boiler: 17 h 40 min");
    expect(label(3)).toContain("Versatile Thermostat or another plugin decided: 3 h 20 min");
    expect(label(3)).toContain("the plugin does not call the boiler: 1 h");
  });

  it("in Polish, in Polish words and with the Polish form of the times", async () => {
    const chart = await chartOf(viewOf(), { language: "pl" });
    const labels = all(chart, "svg[role=img]").map((svg) => svg.getAttribute("aria-label") ?? "");
    expect(labels[1]).toMatch(/^Living room: potrzebuje ciepła i się liczy: 17 godz\. 40 min; /);
    expect(labels[3]).toContain("decydował Versatile Thermostat lub inna wtyczka: 3 godz. 20 min");
    expect(labels[3]).toContain("brak danych");
  });

  it("an empty day of a zone says nothing is known of it, not that it asked for nothing", async () => {
    const chart = await chartOf(viewOf(recordOf({ points: [row(AT.first, 100, true, 1000, "plugin", [[0, "full"]])] })));
    const bedroom = all(chart, "svg[role=img]")[2]?.getAttribute("aria-label") ?? "";
    expect(bedroom).toMatch(/^Bedroom: /);
    expect(bedroom).not.toContain("needs none");
    expect(bedroom).toContain("no data");
  });

  it("every kind of a zone looks different on the bar, with no colour needed", async () => {
    const kinds = ["none", "full", "full_uncounted", "unknown"];
    const points = kinds.map((kind, index) => row(FROM + (index + 1) * 3600, 100, true, 1000, "plugin", [[0, kind]]));
    const chart = await chartOf(viewOf(recordOf({ zones: [{ id: "a", title: "A" }], points })));
    const bar = all(chart, "svg[role=img]")[1] as Element;
    const signature = (rect: Element) =>
      [rect.getAttribute("class"), rect.getAttribute("y"), rect.getAttribute("height"), (rect.getAttribute("fill") ?? "").replace(/zbd\d+/, "zbd")].join("|");
    const rects = [...bar.querySelectorAll(":scope > rect")];
    expect(rects).toHaveLength(4);
    expect(new Set(rects.map(signature)).size).toBe(4);
    expect(rects[3]?.getAttribute("class")).toBe("nodata");
  });

  it("the call's bar tells the plugin's call, idle, VT's turn and no data apart too", async () => {
    const points = [
      row(FROM + 3600, 100, true, 1000, "plugin"),
      row(FROM + 7200, 0, false, 1000, "plugin"),
      row(FROM + 10_800, 100, true, 1000, "vt"),
      row(FROM + 14_400, 100, null, 1000, "plugin"),
    ];
    const chart = await chartOf(viewOf(recordOf({ zones: [], points })));
    const bar = all(chart, "svg[role=img]")[1] as Element;
    const signature = (rect: Element) =>
      [rect.getAttribute("class"), rect.getAttribute("y"), rect.getAttribute("height"), (rect.getAttribute("fill") ?? "").replace(/zbd\d+/, "zbd")].join("|");
    const rects = [...bar.querySelectorAll(":scope > rect")];
    expect(rects).toHaveLength(4);
    expect(new Set(rects.map(signature)).size).toBe(4);
    expect(rects[3]?.getAttribute("class")).toBe("nodata");
    expect(rects[2]?.getAttribute("fill")).toMatch(/-vt\)$/);
  });
});

/** The clock of the page (only `Date`), so that "today" is a day the test says. */
function clockAt(seconds: number): void {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date(seconds * 1000));
}

/** The right edge of the time axis: what stands where 'now' stands. */
const edge = (chart: HistoryChart): string => {
  const texts = [...(all(chart, "svg").at(-1) as Element).querySelectorAll("text")];
  return words(texts[texts.length - 1] as Element);
};

describe("a failed refresh", () => {
  it("says the record is older than it looks, with the time of its end", async () => {
    clockAt(NOW + 3600);
    const chart = await chartOf(viewOf(), { failed: true });
    expect(words(one(chart, ".note"))).toBe(`The record could not be refreshed; this is how it was at ${clockText(NOW, "en")}.`);
    const polish = await chartOf(viewOf(), { failed: true, language: "pl" });
    expect(words(one(polish, ".note"))).toBe(`Nie udało się odświeżyć zapisu; to stan z ${clockText(NOW, "pl")}.`);
  });

  it("names the day with the time when the record's end is not today", async () => {
    clockAt(NOW + 2 * DAY);
    const chart = await chartOf(viewOf(), { failed: true });
    const said = dayClockText(NOW, NOW + 2 * DAY, "en");
    expect(said).not.toBe(clockText(NOW, "en"));
    expect(words(one(chart, ".note"))).toBe(`The record could not be refreshed; this is how it was at ${said}.`);
    const polish = await chartOf(viewOf(), { failed: true, language: "pl" });
    expect(words(one(polish, ".note"))).toBe(`Nie udało się odświeżyć zapisu; to stan z ${dayClockText(NOW, NOW + 2 * DAY, "pl")}.`);
  });

  it("today: the time alone, without a day", async () => {
    clockAt(NOW + 600);
    const chart = await chartOf(viewOf(), { failed: true });
    expect(words(one(chart, ".note"))).toBe(`The record could not be refreshed; this is how it was at ${clockText(NOW, "en")}.`);
  });

  it("the right edge of the axis shows the record's time instead of 'now', in both languages", async () => {
    clockAt(NOW + 3600);
    for (const language of ["en", "pl"]) {
      const fresh = await chartOf(viewOf(), { language });
      expect(edge(fresh), language).toBe(language === "en" ? "now" : "teraz");
      const old = await chartOf(viewOf(), { failed: true, language });
      expect(edge(old), language).toContain(clockText(NOW, language));
      expect(edge(old), language).not.toBe(language === "en" ? "now" : "teraz");
    }
  });

  it("the edge on another day carries the day too", async () => {
    clockAt(NOW + 2 * DAY);
    const chart = await chartOf(viewOf(), { failed: true });
    expect(edge(chart)).toContain(clockText(NOW, "en"));
    expect(edge(chart)).not.toBe("now");
  });

  it("the edge and the note follow `failed` both ways: 'now' comes back with a good refresh", async () => {
    clockAt(NOW + 3600);
    const chart = await chartOf(viewOf());
    chart.failed = true;
    await chart.updateComplete;
    expect(edge(chart)).not.toBe("now");
    chart.failed = false;
    await chart.updateComplete;
    expect(edge(chart)).toBe("now");
    expect(all(chart, ".note")).toHaveLength(0);
  });

  it("the time at the right edge does not crowd the marks before it", async () => {
    clockAt(NOW + 3600);
    const chart = await chartOf(viewOf(), { failed: true });
    const texts = [...(all(chart, "svg").at(-1) as Element).querySelectorAll("text")];
    for (const text of texts.slice(0, -1)) expect(Number(text.getAttribute("x"))).toBeLessThan(640 - 12 - 44);
  });

  it("says nothing when the refresh worked, and draws the record all the same when it failed", async () => {
    const chart = await chartOf(viewOf());
    expect(all(chart, ".note")).toHaveLength(0);
    chart.failed = true;
    await chart.updateComplete;
    expect(all(chart, ".note")).toHaveLength(1);
    expect(all(chart, "svg")).toHaveLength(5);
    chart.failed = false;
    await chart.updateComplete;
    expect(all(chart, ".note")).toHaveLength(0);
  });

  it("an empty record needs no such note: it has nothing that could be old", async () => {
    const chart = await chartOf(viewOf(recordOf()), { failed: true });
    expect(all(chart, ".note")).toHaveLength(0);
  });
});

describe("there is one upper chart", () => {
  it("whatever else an answer carries, nothing of it is drawn", async () => {
    const answer = { ...filledRecord(), power: { on_w: 1500, off_w: 500, points: [[AT.first, 1800]] } };
    const chart = await chartOf(viewOf(answer));
    expect(all(chart, ".title").map(words)).toEqual(["How near the boiler was to starting", "Zones", "Legend"]);
    expect(all(chart, "svg")).toHaveLength(5);
    expect(all(chart, ".legend")).toHaveLength(1);
    expect(words(root(chart))).not.toMatch(/1800|\d\u00a0W\b/);
  });
});

// ------------------------------------------------------------------------------ names stay text

describe("a zone's name is only ever text", () => {
  const title = `<img src=x onerror="globalThis.pwned = 1"><script>globalThis.pwned = 2</script>&amp; {range} {state}`;
  const record = (): HistoryView =>
    viewOf(recordOf({ zones: [{ id: "a", title }], points: [row(AT.first, 100, true, 1000, "plugin", [[0, "full"]])] }));

  it("in the row, the bar's words and the legend", async () => {
    const chart = await chartOf(record());
    expect(all(chart, "img, script")).toHaveLength(0);
    expect(rowNames(chart)[0]).toBe(title);
    expect(all(chart, "svg[role=img]")[1]?.getAttribute("aria-label")).toMatch(new RegExp(`^${title.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}: `));
    expect((globalThis as Record<string, unknown>)["pwned"]).toBeUndefined();
  });

  it("in the words of a moment: it stands apart from the sentence, as a name", async () => {
    const chart = await chartOf(record());
    await press(chart, "End");
    const line = all(chart, ".readout li")[1] as Element;
    expect(line.querySelector("strong")?.textContent).toBe(`${title}:`);
    expect(all(chart, ".readout img, .readout script")).toHaveLength(0);
    expect(line.textContent).toContain("needs heat and counts");
    expect(line.textContent).not.toMatch(/needs heat and counts \{/);
    expect((globalThis as Record<string, unknown>)["pwned"]).toBeUndefined();
  });
});

// ------------------------------------------------------------------------------------ keyboard, touch

describe("a moment in words: keyboard, mouse and touch", () => {
  it("until a moment is chosen there is a hint, and no cursor", async () => {
    const chart = await chartOf(viewOf());
    expect(words(one(chart, ".hint"))).toBe("Tap the chart to read a moment in words, or focus it and use the arrow keys.");
    expect(all(chart, "line.cursor")).toHaveLength(0);
    expect(readoutTime(chart)).toBeNull();
  });

  it("the chart can be reached with the keyboard and says what it is", async () => {
    const chart = await chartOf(viewOf());
    const plot = one(chart, ".plot");
    expect(plot.getAttribute("tabindex")).toBe("0");
    expect(plot.getAttribute("role")).toBe("slider");
    expect(plot.getAttribute("aria-label")).toBe("Chart of the last hours");
  });

  it("an arrow key puts the cursor 15 minutes before the end, the first time, and the words are written out", async () => {
    const chart = await chartOf(viewOf());
    const event = await press(chart, "ArrowLeft");
    expect(event.defaultPrevented).toBe(true);
    expect(readoutTime(chart)).toBe(dayClockText(NOW - 900, NOW, "en"));
    // the cursor line is on every chart and bar, at the same place
    const lines = all(chart, "line.cursor");
    expect(lines).toHaveLength(4);
    expect(new Set(lines.map((line) => line.getAttribute("x1"))).size).toBe(1);
    expect(all(chart, ".hint")).toHaveLength(0);
  });

  it("the arrows, Page Up and Page Down, Home and End move it by a quarter of an hour, an hour, to the edges", async () => {
    const chart = await chartOf(viewOf());
    const at = (time: number) => dayClockText(time, NOW, "en");
    await press(chart, "End");
    expect(readoutTime(chart)).toBe(at(NOW));
    await press(chart, "ArrowLeft");
    await press(chart, "ArrowLeft");
    expect(readoutTime(chart)).toBe(at(NOW - 1800));
    await press(chart, "ArrowUp");
    expect(readoutTime(chart)).toBe(at(NOW - 900));
    await press(chart, "ArrowRight");
    expect(readoutTime(chart)).toBe(at(NOW));
    await press(chart, "ArrowDown");
    expect(readoutTime(chart)).toBe(at(NOW - 900));
    await press(chart, "PageDown");
    expect(readoutTime(chart)).toBe(at(NOW - 900 - 3600));
    await press(chart, "PageUp");
    expect(readoutTime(chart)).toBe(at(NOW - 900));
    await press(chart, "Home");
    expect(readoutTime(chart)).toBe(at(START));
  });

  it("it stops at the ends of the day", async () => {
    const chart = await chartOf(viewOf());
    await press(chart, "Home");
    await press(chart, "ArrowLeft");
    await press(chart, "PageDown");
    expect(readoutTime(chart)).toBe(dayClockText(START, NOW, "en"));
    await press(chart, "End");
    await press(chart, "ArrowRight");
    await press(chart, "PageUp");
    expect(readoutTime(chart)).toBe(dayClockText(NOW, NOW, "en"));
  });

  it("Escape takes the cursor away, back to the hint", async () => {
    const chart = await chartOf(viewOf());
    await press(chart, "Home");
    expect(readoutTime(chart)).not.toBeNull();
    const event = await press(chart, "Escape");
    expect(readoutTime(chart)).toBeNull();
    expect(all(chart, "line.cursor")).toHaveLength(0);
    expect(all(chart, ".hint")).toHaveLength(1);
    expect(event.defaultPrevented).toBe(false);
  });

  it("another key does nothing, and is left to the browser", async () => {
    const chart = await chartOf(viewOf());
    for (const key of ["a", "Tab", "Enter", " ", "Shift", "F5"]) {
      const event = await press(chart, key);
      expect(event.defaultPrevented, key).toBe(false);
    }
    expect(readoutTime(chart)).toBeNull();
  });

  it("the words say the watts and the threshold, each zone, the call and who decided", async () => {
    const chart = await chartOf(viewOf());
    await press(chart, "End");
    const lines = all(chart, ".readout li").map(words);
    expect(readoutTime(chart)).toBe(clockText(NOW, "en"));
    expect(lines).toHaveLength(4);
    expect(lines[0]).toMatch(/^By power: 2000\sW of 1000\sW \(/);
    expect(lines[1]).toMatch(/^Living room: needs heat and counts \(/);
    expect(lines[2]).toMatch(/^Bedroom: needs heat, does not count \(/);
    expect(lines[3]).toMatch(/^Boiler call: the plugin calls the boiler \(/);
  });

  it("at a gap, no data everywhere and no figure; where VT decided, it says so", async () => {
    const chart = await chartOf(viewOf(filledRecord()));
    // 16000 s into the day: the gap
    one(chart, ".plot").dispatchEvent(new MouseEvent("click", { clientX: 12 + ((FROM + 16_000 - START) / (NOW - START)) * 616, bubbles: true }));
    await chart.updateComplete;
    let text = words(one(chart, ".readout"));
    expect(text).toContain("By power: no data");
    expect(text).toContain("Boiler call: no data");
    expect(text).not.toMatch(/By power: \d/);
    // 20000 s into the day: Versatile Thermostat decided
    one(chart, ".plot").dispatchEvent(new MouseEvent("click", { clientX: 12 + ((FROM + 20_000 - START) / (NOW - START)) * 616, bubbles: true }));
    await chart.updateComplete;
    text = words(one(chart, ".readout"));
    expect(text).toContain("Boiler call: Versatile Thermostat or another plugin decided");
    expect(text).not.toContain("the plugin calls the boiler");
  });

  it("a tap on the chart reads the moment under it; one outside the plot is the nearest edge", async () => {
    const chart = await chartOf(viewOf());
    const plot = one(chart, ".plot");
    plot.dispatchEvent(new MouseEvent("click", { clientX: 12 + 308, bubbles: true }));
    await chart.updateComplete;
    expect(readoutTime(chart)).toBe(dayClockText((START + NOW) / 2, NOW, "en"));
    plot.dispatchEvent(new MouseEvent("click", { clientX: 5, bubbles: true }));
    await chart.updateComplete;
    expect(readoutTime(chart)).toBe(dayClockText(START, NOW, "en"));
    plot.dispatchEvent(new MouseEvent("click", { clientX: 5000, bubbles: true }));
    await chart.updateComplete;
    expect(readoutTime(chart)).toBe(dayClockText(NOW, NOW, "en"));
  });

  it("the mouse over the chart moves the cursor; a finger passing over does not", async () => {
    const chart = await chartOf(viewOf());
    const plot = one(chart, ".plot");
    const move = (pointerType: string, clientX: number) => {
      const event = new Event("pointermove", { bubbles: true });
      Object.assign(event, { pointerType, clientX });
      plot.dispatchEvent(event);
    };
    move("touch", 200);
    await chart.updateComplete;
    expect(readoutTime(chart)).toBeNull();
    move("mouse", 12 + 154);
    await chart.updateComplete;
    expect(readoutTime(chart)).toBe(dayClockText(START + (NOW - START) / 4, NOW, "en"));
  });

  it("the words follow the language, and a language change redraws them", async () => {
    const chart = await chartOf(viewOf());
    await press(chart, "End");
    chart.language = "pl";
    await chart.updateComplete;
    const text = words(one(chart, ".readout"));
    expect(text).toMatch(/Według mocy: 2000\sW z 1000\sW \(/);
    expect(text).toContain("Wezwanie kotła: wtyczka wzywa kocioł");
  });

  it("a new record keeps the chart working: the cursor stays on its time and its words are the new record's", async () => {
    const chart = await chartOf(viewOf());
    await press(chart, "End");
    chart.history = viewOf(recordOf({ points: [row(AT.first, 500, false, 1000, "plugin", [[0, "none"], [1, "full_uncounted"]])] }));
    await chart.updateComplete;
    const text = words(one(chart, ".readout"));
    expect(text).toMatch(/By power: 500\sW of 1000\sW/);
    expect(text).toContain("Bedroom: needs heat, does not count");
  });

  it("the cursor survives a record that turns empty, and a hint-less empty record does not crash", async () => {
    const chart = await chartOf(viewOf());
    await press(chart, "Home");
    chart.history = viewOf(recordOf());
    await chart.updateComplete;
    expect(words(root(chart))).toContain("The chart fills with time");
    await press(chart, "ArrowLeft").catch(() => undefined);
    expect(words(root(chart))).toContain("The chart fills with time");
  });

  it("with no record, keys do nothing and nothing is thrown", async () => {
    const chart = await chartOf(null);
    expect(() => chart.dispatchEvent(new KeyboardEvent("keydown", { key: "End", bubbles: true }))).not.toThrow();
    expect(words(root(chart))).toBe("");
  });
});

// ---------------------------------------------------------------------------------------- its place

describe("the chart for a screen reader: a slider that says its moment, no live region", () => {
  const say = (language: string) => (key: string, params?: Record<string, string | number>) => translations.resolve(language, key, params);
  const plot = (chart: HistoryChart): Element => one(chart, ".plot");
  const attr = (chart: HistoryChart, name: string): string => plot(chart).getAttribute(name) ?? "";
  const textAt = (view: HistoryView, time: number, language = "en"): string => readoutText(readoutAt(modelOf(view), time, say(language), language));

  it("the plot is a slider with its range (from where the record begins to its last second), a label, and can be focused", async () => {
    const view = viewOf();
    const model = modelOf(view);
    const chart = await chartOf(view);
    expect(plot(chart).getAttribute("role")).toBe("slider");
    expect(Number(attr(chart, "aria-valuemin"))).toBe(START);
    expect(Number(attr(chart, "aria-valuemax"))).toBe(model.to);
    expect(attr(chart, "aria-label")).toBe("Chart of the last hours");
    expect(attr(chart, "tabindex")).toBe("0");
  });

  it("before a moment is chosen it stands at the newest one, and says it in words", async () => {
    const view = viewOf();
    const chart = await chartOf(view);
    const now = Number(attr(chart, "aria-valuenow"));
    expect(Number.isFinite(now)).toBe(true);
    expect(now).toBeGreaterThanOrEqual(Number(attr(chart, "aria-valuemin")));
    expect(now).toBeLessThanOrEqual(Number(attr(chart, "aria-valuemax")));
    expect(attr(chart, "aria-valuenow")).toMatch(/^-?\d+(\.\d+)?$/);
    expect(attr(chart, "aria-valuetext")).toBe(textAt(view, now));
    expect(attr(chart, "aria-valuetext")).not.toBe("");
  });

  it("the keys move the value and its words: Home, End, an arrow, a page", async () => {
    const view = viewOf();
    const chart = await chartOf(view);
    const model = modelOf(view);
    for (const [key, time] of [["Home", START], ["End", model.to], ["ArrowLeft", model.to - 900], ["PageDown", model.to - 900 - 3600], ["ArrowRight", model.to - 3600]] as const) {
      await press(chart, key);
      expect(Number(attr(chart, "aria-valuenow")), key).toBe(time);
      expect(attr(chart, "aria-valuetext"), key).toBe(textAt(view, time));
    }
  });

  it("the words are the readout's words: what the zones ask for, the zones, the call", async () => {
    const view = viewOf();
    const chart = await chartOf(view);
    await press(chart, "Home");
    expect(attr(chart, "aria-valuetext")).toContain(readoutTime(chart) ?? "unreachable");
    await press(chart, "End");
    expect(attr(chart, "aria-valuetext")).toContain("Living room");
    expect(attr(chart, "aria-valuetext")).toContain("By power");
    expect(attr(chart, "aria-valuetext")).not.toMatch(/dashboard\.|\{\w+\}|undefined|NaN/);
  });

  it("a tap puts the value there too", async () => {
    const view = viewOf();
    const chart = await chartOf(view);
    const area = one(chart, ".plot");
    area.dispatchEvent(new MouseEvent("click", { bubbles: true, clientX: 5 }));
    await chart.updateComplete;
    expect(Number(attr(chart, "aria-valuenow"))).toBe(START);
    expect(attr(chart, "aria-valuetext")).toBe(textAt(view, START));
  });

  it("Escape takes the cursor away and the value goes back to the newest moment", async () => {
    const view = viewOf();
    const chart = await chartOf(view);
    const start = attr(chart, "aria-valuenow");
    await press(chart, "Home");
    await press(chart, "Escape");
    expect(attr(chart, "aria-valuenow")).toBe(start);
    expect(readoutTime(chart)).toBeNull();
  });

  it("in Polish, the words are Polish", async () => {
    const view = viewOf();
    const chart = await chartOf(view, { language: "pl" });
    await press(chart, "End");
    expect(attr(chart, "aria-valuetext")).toBe(textAt(view, modelOf(view).to, "pl"));
    expect(attr(chart, "aria-valuetext")).toContain("Living room");
    expect(attr(chart, "aria-valuetext")).not.toContain("By power");
  });

  it("a new record: the range and the words are the new record's", async () => {
    const chart = await chartOf(viewOf());
    const next = viewOf(recordOf({ from: FROM + 600, to: NOW + 600, points: [row(AT.first, 500, false, 1000, "plugin", [[0, "none"], [1, "full_uncounted"]])] }));
    chart.history = next;
    await chart.updateComplete;
    expect(Number(attr(chart, "aria-valuemin"))).toBe(START);
    expect(Number(attr(chart, "aria-valuemax"))).toBe(NOW + 600);
    expect(attr(chart, "aria-valuetext")).toBe(textAt(next, Number(attr(chart, "aria-valuenow"))));
  });

  it("no live region anywhere in the chart: nothing is announced by itself at each move", async () => {
    const chart = await chartOf(viewOf(), { failed: true });
    expect(all(chart, "[aria-live]")).toHaveLength(0);
    expect(all(chart, "[role=status], [role=alert], [role=log], [role=marquee], [role=timer]")).toHaveLength(0);
    await press(chart, "ArrowLeft");
    expect(all(chart, "[aria-live]")).toHaveLength(0);
    expect(all(chart, "[role=status], [role=alert], [role=log]")).toHaveLength(0);
    // the words themselves are still on the page, for those who see it
    expect(words(one(chart, ".readout")).length).toBeGreaterThan(10);
  });

  it("an empty record has no slider (nothing to move over)", async () => {
    const chart = await chartOf(viewOf(recordOf()));
    expect(all(chart, "[role=slider]")).toHaveLength(0);
  });
});

describe("the chart is as wide as its place", () => {
  /** A ResizeObserver the test drives. */
  class Observer {
    static instances: Observer[] = [];
    observed: Element[] = [];
    disconnected = false;
    constructor(readonly callback: () => void) {
      Observer.instances.push(this);
    }
    observe(element: Element): void {
      this.observed.push(element);
    }
    disconnect(): void {
      this.disconnected = true;
    }
    unobserve(): void {}
  }

  const width = (chart: HistoryChart): number => Number(all(chart, "svg")[0]?.getAttribute("width"));

  it("measures its place when it is resized, never narrower than a readable minimum, and keeps the last width when it has none", async () => {
    Observer.instances = [];
    vi.stubGlobal("ResizeObserver", Observer);
    const chart = await chartOf(viewOf());
    expect(Observer.instances).toHaveLength(1);
    expect(Observer.instances[0]?.observed).toEqual([chart]);
    expect(width(chart)).toBe(640);
    for (const [place, drawn] of [[360, 360], [100, 240], [1000, 1000], [0, 1000]] as const) {
      Object.defineProperty(chart, "clientWidth", { value: place, configurable: true });
      Observer.instances[0]?.callback();
      await chart.updateComplete;
      expect(width(chart), `a place of ${place}`).toBe(drawn);
    }
    // every svg has the one width
    expect(new Set(all(chart, "svg").map((svg) => svg.getAttribute("width"))).size).toBe(1);
    expect(all(chart, "svg")[0]?.getAttribute("viewBox")).toBe("0 0 1000 170");
  });

  it("lets the observer go when it is removed, and starts one again when it is put back", async () => {
    Observer.instances = [];
    vi.stubGlobal("ResizeObserver", Observer);
    const chart = await chartOf(viewOf());
    chart.remove();
    expect(Observer.instances[0]?.disconnected).toBe(true);
    document.body.append(chart);
    await chart.updateComplete;
    expect(Observer.instances).toHaveLength(2);
    expect(Observer.instances[1]?.disconnected).toBe(false);
  });

  it("draws at its default width where the browser cannot measure", async () => {
    vi.stubGlobal("ResizeObserver", undefined);
    const chart = await chartOf(viewOf());
    expect(width(chart)).toBe(640);
  });

  it("a narrow place keeps every text inside it: the marks leave room for 'now'", async () => {
    Observer.instances = [];
    vi.stubGlobal("ResizeObserver", Observer);
    const chart = await chartOf(viewOf(), { narrow: true });
    Object.defineProperty(chart, "clientWidth", { value: 300, configurable: true });
    Observer.instances[0]?.callback();
    await chart.updateComplete;
    const axis = all(chart, "svg").at(-1) as Element;
    for (const text of [...axis.querySelectorAll("text")].slice(0, -1)) expect(Number(text.getAttribute("x"))).toBeLessThan(300 - 12 - 44);
  });
});

// ----------------------------------------------------------------------------------------- a big day

describe("ten zones and 3000 moments", () => {
  it("are drawn within a generous time, and a bar never holds more shapes than twice its pixels", async () => {
    const view = historyOf(busyRecord(10, 3000));
    const started = performance.now();
    const chart = await chartOf(view);
    await press(chart, "End");
    const lasted = performance.now() - started;
    expect(lasted).toBeLessThan(10_000);
    const bars = all(chart, "svg[role=img]").slice(1, 12);
    expect(bars).toHaveLength(11);
    for (const bar of bars) expect(bar.querySelectorAll(":scope > rect").length).toBeLessThanOrEqual(2 * 616);
    expect(all(chart, "rect").length).toBeLessThan(40_000);
    // and the words of a moment are still exact: every zone, from the whole record
    expect(all(chart, ".readout li strong").length).toBeGreaterThanOrEqual(1 + 10 + 1);
  });

  it("the same record drawn again for the same record does no new work: the model is kept", async () => {
    const view = historyOf(busyRecord(10, 500));
    const chart = await chartOf(view);
    const before = all(chart, "svg").length;
    chart.history = view;
    chart.narrow = true;
    await chart.updateComplete;
    expect(all(chart, "svg")).toHaveLength(before);
  });
});

describe("a record with a zone's index at the edge", () => {
  it("draws as many bars as zones, none for a zone the record does not have", async () => {
    const zones = Array.from({ length: 3 }, (_, index) => ({ id: `z${index}`, title: `Zone ${index}` }));
    const chart = await chartOf(viewOf(recordOf({ zones, points: [row(AT.first, 100, true, 1000, "plugin", [[2, "full"]])] })));
    expect(rowNames(chart)).toEqual(["Zone 0", "Zone 1", "Zone 2", "Boiler call (the plugin's call, not the flame)"]);
  });

  it("no zones: only the upper chart and the call", async () => {
    const chart = await chartOf(viewOf(recordOf({ zones: [], points: [row(AT.first, 100, true)] })));
    expect(rowNames(chart)).toEqual(["Boiler call (the plugin's call, not the flame)"]);
  });
});

describe("the hours on show", () => {
  const pressed = (chart: HistoryChart): string[] => all(chart, ".ranges button[aria-pressed=true]").map(words);
  const valueMin = (chart: HistoryChart): number => Number(one(chart, ".plot").getAttribute("aria-valuemin"));

  it("opens on six hours; one, six or 24 can be chosen, and the choice says which it is", async () => {
    const chart = await chartOf(viewOf(), {}, null);
    expect(all(chart, ".ranges button").map(words)).toEqual(["1 h", "6 h", "24 h"]);
    expect(one(chart, ".ranges").getAttribute("aria-label")).toBe("Hours to show");
    expect(pressed(chart)).toEqual(["6 h"]);
    expect(valueMin(chart)).toBe(NOW - 6 * 3600);
    await choose(chart, 1);
    expect(pressed(chart)).toEqual(["1 h"]);
    expect(valueMin(chart)).toBe(NOW - 3600);
    await choose(chart, 24);
    expect(pressed(chart)).toEqual(["24 h"]);
    expect(valueMin(chart)).toBe(START);
    const polish = await chartOf(viewOf(), { language: "pl" }, null);
    expect(all(polish, ".ranges button").map(words)).toEqual(["1 godz.", "6 godz.", "24 godz."]);
  });

  it("a young record: the axis begins with it, and the chart says so", async () => {
    const view = viewOf(recordOf({ points: [row(NOW - 4800, 100, true, 1000, "plugin", [[0, "full"], [1, "none"]])] }));
    for (const hours of [6, 24] as const) {
      const chart = await chartOf(view, {}, hours);
      expect(valueMin(chart)).toBe(NOW - 4800);
      expect(words(one(chart, ".about"))).toBe(`The record begins: ${dayClockText(NOW - 4800, NOW, "en")}.`);
      expect(all(chart, "rect.nodata")).toHaveLength(0);
    }
    // a record of three minutes: the axis has a quarter of an hour, the words the record's own beginning
    const new_ = viewOf(recordOf({ points: [row(NOW - 180, 100, true, 1000, "plugin", [[0, "full"], [1, "none"]])] }));
    const newest = await chartOf(new_, {}, 6);
    expect(valueMin(newest)).toBe(NOW - 900);
    expect(words(one(newest, ".about"))).toBe(`The record begins: ${dayClockText(NOW - 180, NOW, "en")}.`);
    const hour = await chartOf(view, {}, 1);
    expect(valueMin(hour)).toBe(NOW - 3600);
    expect(all(hour, ".about")).toHaveLength(0);
  });

  it("the arrows' step fits the hours on show", async () => {
    const chart = await chartOf(viewOf(), {}, 1);
    const plot = one(chart, ".plot");
    for (const [hours, step, big] of [[1, 60, 600], [6, 300, 1800], [24, 900, 3600]] as const) {
      await choose(chart, hours);
      await press(chart, "End");
      await press(chart, "ArrowLeft");
      expect(Number(plot.getAttribute("aria-valuenow"))).toBe(NOW - step);
      await press(chart, "PageDown");
      expect(Number(plot.getAttribute("aria-valuenow"))).toBe(NOW - step - big);
    }
  });

  it("a moment that is no longer on show has no cursor; one that is keeps it", async () => {
    const chart = await chartOf(viewOf());
    await press(chart, "Home");
    await choose(chart, 1);
    expect(readoutTime(chart)).toBeNull();
    expect(all(chart, "line.cursor")).toHaveLength(0);
    await press(chart, "ArrowLeft");
    const time = readoutTime(chart);
    await choose(chart, 24);
    expect(readoutTime(chart)).toBe(time);
  });

  it("the words of a moment keep the whole stretch, though the chart shows a part of it", async () => {
    const view = viewOf();
    const chart = await chartOf(view, {}, 1);
    await press(chart, "End");
    const say = (key: string, params?: Record<string, string | number>) => translations.resolve("en", key, params);
    expect(one(chart, ".plot").getAttribute("aria-valuetext")).toBe(readoutText(readoutAt(modelOf(view), NOW, say, "en")));
  });

  it("each row says its state with the time of the record's end, and at the chosen moment", async () => {
    const chart = await chartOf(viewOf());
    const states = () => all(chart, ".row-state").map(words);
    expect(states()).toEqual(
      ["needs heat and counts", "needs heat, does not count", "the plugin calls the boiler"].map((state) => `${dayClockText(NOW, NOW, "en")}: ${state}`),
    );
    await press(chart, "Home");
    const at = dayClockText(START, NOW, "en");
    expect(states()[2]).toMatch(new RegExp(`^${at}: `));
  });

  it("each row names the day too once the record's end is not today", async () => {
    clockAt(NOW + 86_400);
    const chart = await chartOf(viewOf());
    expect(all(chart, ".row-state").map(words)).toEqual(
      ["needs heat and counts", "needs heat, does not count", "the plugin calls the boiler"].map((state) => `Sat ${clockText(NOW, "en")}: ${state}`),
    );
  });
});
