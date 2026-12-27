// @vitest-environment happy-dom
// The chart of the tab as an element (plan J §D.4): what it draws for a record, what a
// reader who cannot see it is told, how the keyboard and a tap put a cursor on a moment, and that a
// zone's name is only ever text. Also the two step lines it draws with (`stepPath`, `stepArea`).
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { CHART_TAG, HistoryChart, defineChart, stepArea, stepPath } from "../src/chart";
import { clockText, dayClockText, historyOf, modelOf, readoutAt, readoutText, type HistoryView, type VotesSpan } from "../src/history";
import { translations } from "../src/texts";
import { AT, DAY, FROM, NOW, busyRecord, filledRecord, recordOf, row } from "./history-support";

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
  const span = (from: number, to: number, votes: number | null): VotesSpan => ({
    from,
    to,
    gap: votes === null,
    votes,
    callOn: null,
    callOff: null,
    decidedBy: "plugin",
  });
  const votes = (one: VotesSpan): number | null => one.votes;

  it("holds a value across its stretch and steps at the next", () => {
    expect(stepPath([span(0, 10, 2)], votes, x, y)).toBe("M0 80H10");
    expect(stepPath([span(0, 10, 2), span(10, 20, 3)], votes, x, y)).toBe("M0 80H10V70H20");
    expect(stepPath([span(0, 10, 2), span(10, 20, 0)], votes, x, y)).toBe("M0 80H10V100H20");
  });

  it("is broken where there is no value: no line across it, and never at zero", () => {
    expect(stepPath([span(0, 10, 2), span(10, 20, null), span(20, 30, 3)], votes, x, y)).toBe("M0 80H10M20 70H30");
    expect(stepPath([span(0, 10, null)], votes, x, y)).toBe("");
    expect(stepPath([span(0, 10, null), span(10, 20, null)], votes, x, y)).toBe("");
    expect(stepPath([], votes, x, y)).toBe("");
    // a gap that opens and closes does not draw the line down to the baseline
    expect(stepPath([span(0, 10, 2), span(10, 20, null)], votes, x, y)).not.toContain("V100");
  });

  it("a known zero is drawn at the baseline, and differs from nothing", () => {
    expect(stepPath([span(0, 10, 0)], votes, x, y)).toBe("M0 100H10");
  });

  it("rounds a coordinate to a tenth", () => {
    expect(stepPath([span(0, 10 / 3, 1.23456)], votes, x, y)).toBe("M0 87.7H3.3");
  });

  it("two runs after a gap each start with a move", () => {
    const list = [span(0, 5, 1), span(5, 6, null), span(6, 9, 2), span(9, 12, 2.5)];
    expect(stepPath(list, votes, x, y)).toBe("M0 90H5M6 80H9V75H12");
  });
});

describe("stepArea", () => {
  const x = (time: number): number => time;
  const y = (value: number): number => 100 - value * 10;
  const span = (from: number, to: number, value: number | null): VotesSpan => ({
    from,
    to,
    gap: value === null,
    votes: value,
    callOn: null,
    callOff: null,
    decidedBy: "plugin",
  });
  const value = (one: VotesSpan): number | null => one.votes;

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

  it("a record: one chart of the votes, a bar for each zone, one for the call, the time axis", async () => {
    const chart = await chartOf(viewOf());
    const svgs = all(chart, "svg");
    expect(svgs).toHaveLength(1 + 2 + 1 + 1);
    // every one that says something is an image with its own words; the axis is decoration
    expect(svgs.filter((svg) => svg.getAttribute("role") === "img")).toHaveLength(4);
    expect(svgs[svgs.length - 1]?.getAttribute("aria-hidden")).toBe("true");
    expect(words(one(chart, ".title"))).toBe("Votes and the boiler's start limit");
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
      const points = [row(now - 5 * 3600, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]])];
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

  it("the legend names every kind, in words, in both languages", async () => {
    const chart = await chartOf(viewOf());
    expect(root(chart).querySelector(".legend")?.getAttribute("aria-label")).toBe("Legend");
    expect(all(chart, ".legend li").map(words)).toEqual([
      "Votes",
      "The boiler starts from (the limit as it was then)",
      "The boiler heats while there are more (the limit as it was then)",
      "Has a vote",
      "Half a vote",
      "Asks, but does not count",
      "Does not ask",
      "No data",
      "Versatile Thermostat or another plugin decided",
    ]);
    const polish = await chartOf(viewOf(), { language: "pl" });
    const legend = all(polish, ".legend li").map(words);
    expect(legend).toContain("Brak danych");
    expect(legend).toContain("Decydował Versatile Thermostat lub inna wtyczka");
    expect(legend).toContain("Prosi, ale się nie liczy");
    expect(root(polish).querySelector(".legend")?.getAttribute("aria-label")).toBe("Legenda");
  });

  it("a legend swatch for every kind has its own look (so no meaning rests on colour alone)", async () => {
    const chart = await chartOf(viewOf());
    const swatches = all(chart, ".legend .sw").map((swatch) => swatch.getAttribute("class"));
    expect(new Set(swatches).size).toBe(swatches.length);
  });

  it("no raw key, placeholder or value anywhere, in either language", async () => {
    for (const language of ["en", "pl"]) {
      const chart = await chartOf(viewOf(filledRecord(true)), { language, failed: true });
      expect(words(root(chart))).not.toMatch(/\{\w+\}|dashboard\.|undefined|NaN|\bnull\b|\[object/);
      for (const element of all(chart, "[aria-label]")) {
        expect(element.getAttribute("aria-label")).not.toMatch(/\{\w+\}|dashboard\.|undefined|NaN|\bnull\b/);
      }
    }
  });

  it("every pattern has an id of its own, within the chart and from one chart to the next", async () => {
    const first = await chartOf(viewOf(filledRecord(true)));
    const second = await chartOf(viewOf(filledRecord(true)));
    const ids = [...all(first, "[id]"), ...all(second, "[id]")].map((element) => element.id);
    expect(ids.length).toBeGreaterThan(8);
    expect(new Set(ids).size).toBe(ids.length);
  });
});

describe("what the votes chart shows of a day", () => {
  it("no data is an even ground with its words, never drawn as zero: in a gap, and where the sum was not known", async () => {
    const chart = await chartOf(viewOf());
    const votes = all(chart, "svg")[0] as Element;
    // the gap (the stretch of Versatile Thermostat with no sum after it has its own pattern)
    expect(votes.querySelectorAll("rect.nodata")).toHaveLength(1);
    // the line is never drawn there: only two runs of it (3600-14400 and 30000-end)
    const line = votes.querySelector(".votes-line")?.getAttribute("d") ?? "";
    expect(line.match(/M/g)).toHaveLength(2);
  });

  it("the stretch Versatile Thermostat decided is marked, and only that", async () => {
    const chart = await chartOf(viewOf());
    const votes = all(chart, "svg")[0] as Element;
    expect(votes.querySelectorAll("rect.band-vt")).toHaveLength(1);
    expect(votes.querySelector("rect.band-vt")?.getAttribute("fill")).toMatch(/-votes-vt\)$/);
    // a record the plugin decided all day has none
    const plain = await chartOf(viewOf(recordOf({ points: [row(AT.first, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]])] })));
    expect((all(plain, "svg")[0] as Element).querySelectorAll("rect.band-vt")).toHaveLength(0);
  });

  it("a day of nothing known draws no line, no area and no limit at all", async () => {
    const unknown = viewOf(recordOf({ points: [row(AT.first, null, null, null, null, "plugin", [[0, "unknown"], [1, "unknown"]])] }));
    const chart = await chartOf(unknown);
    const votes = all(chart, "svg")[0] as Element;
    for (const selector of [".votes-line", ".votes-area", ".limit-on", ".limit-off"]) {
      expect(votes.querySelector(selector)?.getAttribute("d"), selector).toBe("");
    }
    expect(votes.querySelectorAll("rect.nodata").length).toBeGreaterThan(0);
  });

  it("the start limit is drawn as it was then: it steps where the plugin's setting changed", async () => {
    const chart = await chartOf(viewOf());
    const votes = all(chart, "svg")[0] as Element;
    const limit = votes.querySelector(".limit-on")?.getAttribute("d") ?? "";
    // the scale is 0 to 2 votes on 154 px: 1 vote is at 85, 1.5 at 46.5
    expect(limit).toContain(" 85H");
    expect(limit).toContain(" 46.5H");
    expect(votes.querySelector(".limit-off")?.getAttribute("d")).toContain(" 162H");
    // over everything else, on its halo, and with its own words
    const drawn = [...votes.querySelectorAll("path")].map((path) => path.getAttribute("class"));
    expect(drawn.slice(-2)).toEqual(["halo", "limit-on"]);
    // the words name the newest limit, not the one before it
    expect(words(votes.querySelector(".limit-text") as Element)).toBe("the boiler starts from 1.5");
  });

  it("where Versatile Thermostat decided, the plugin's limits are not drawn and nothing names them", async () => {
    const points = [row(AT.first, 1, true, 1, 0, "vt", [[0, "full"], [1, "none"]])];
    const votes = all(await chartOf(viewOf(recordOf({ points }))), "svg")[0] as Element;
    for (const selector of [".limit-on", ".limit-off", ".halo"]) expect(votes.querySelector(selector)?.getAttribute("d")).toBe("");
    expect(votes.querySelector(".limit-text")).toBeNull();
    expect(votes.querySelector(".votes-line")?.getAttribute("d")).not.toBe("");
  });

  it("the start limit's words stay on the chart when the limit began near its right edge", async () => {
    const points = [
      row(NOW - 5 * 3600, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]]),
      row(NOW - 600, 1, false, 1.5, 0, "plugin", []),
    ];
    const text = one(await chartOf(viewOf(recordOf({ points })), {}, 6), ".limit-text");
    expect(words(text)).toBe("the boiler starts from 1.5");
    expect(text.getAttribute("text-anchor")).toBe("end");
    expect(Number(text.getAttribute("x"))).toBe(640 - 12);
  });

  it("the lines across it are whole votes, in the language's own form", async () => {
    const chart = await chartOf(viewOf());
    const votes = all(chart, "svg")[0] as Element;
    expect([...votes.querySelectorAll("text[text-anchor=end]")].map(words)).toEqual(["0", "1", "2"]);
  });

  it("the votes chart tells in words what it is, and the rows what they show", async () => {
    const chart = await chartOf(viewOf());
    const labels = all(chart, "svg[role=img]").map((svg) => svg.getAttribute("aria-label") ?? "");
    expect(labels[0]).toBe(
      "Votes over the last hours, with the start limit as it was then. The rows below say what each zone and the boiler's call did.",
    );
    expect(labels[1]).toMatch(/^Living room: /);
    expect(labels[2]).toMatch(/^Bedroom: /);
    expect(labels[3]).toMatch(/^Boiler call \(the plugin's call, not the flame\): /);
  });
});

describe("what the rows tell a reader who cannot see them", () => {
  it("each bar says how long each state lasted, the longest first", async () => {
    const chart = await chartOf(viewOf());
    const label = (at: number) => all(chart, "svg[role=img]")[at]?.getAttribute("aria-label") ?? "";
    expect(label(1)).toMatch(/^Living room: has a vote: 17 h 40 min; /);
    expect(label(1)).toContain("does not ask: 1 h");
    expect(label(1)).toContain("no data: 1 h");
    expect(label(3)).toContain("the plugin calls the boiler: 17 h 40 min");
    expect(label(3)).toContain("Versatile Thermostat or another plugin decided: 3 h 20 min");
    expect(label(3)).toContain("the plugin does not call the boiler: 1 h");
  });

  it("in Polish, in Polish words and with the Polish form of the times", async () => {
    const chart = await chartOf(viewOf(), { language: "pl" });
    const labels = all(chart, "svg[role=img]").map((svg) => svg.getAttribute("aria-label") ?? "");
    expect(labels[1]).toMatch(/^Living room: ma głos: 17 godz\. 40 min; /);
    expect(labels[3]).toContain("decydował Versatile Thermostat lub inna wtyczka: 3 godz. 20 min");
    expect(labels[3]).toContain("brak danych");
  });

  it("an empty day of a zone says nothing is known of it, not that it asked for nothing", async () => {
    const chart = await chartOf(viewOf(recordOf({ points: [row(AT.first, 1, true, 1, 0, "plugin", [[0, "full"]])] })));
    const bedroom = all(chart, "svg[role=img]")[2]?.getAttribute("aria-label") ?? "";
    expect(bedroom).toMatch(/^Bedroom: /);
    expect(bedroom).not.toContain("does not ask");
    expect(bedroom).toContain("no data");
  });

  it("every kind of a zone looks different on the bar, with no colour needed", async () => {
    const kinds = ["none", "half", "half_uncounted", "full", "full_uncounted", "unknown"];
    const points = kinds.map((kind, index) => row(FROM + (index + 1) * 3600, 1, true, 1, 0, "plugin", [[0, kind]]));
    const chart = await chartOf(viewOf(recordOf({ zones: [{ id: "a", title: "A" }], points })));
    const bar = all(chart, "svg[role=img]")[1] as Element;
    const signature = (rect: Element) =>
      [rect.getAttribute("class"), rect.getAttribute("y"), rect.getAttribute("height"), (rect.getAttribute("fill") ?? "").replace(/fgd\d+/, "fgd")].join("|");
    const rects = [...bar.querySelectorAll(":scope > rect")];
    expect(rects).toHaveLength(6);
    expect(new Set(rects.map(signature)).size).toBe(6);
    expect(rects[5]?.getAttribute("class")).toBe("nodata");
  });

  it("the call's bar tells the plugin's call, idle, VT's turn and no data apart too", async () => {
    const points = [
      row(FROM + 3600, 1, true, 1, 0, "plugin"),
      row(FROM + 7200, 0, false, 1, 0, "plugin"),
      row(FROM + 10_800, 1, true, 1, 0, "vt"),
      row(FROM + 14_400, 1, null, 1, 0, "plugin"),
    ];
    const chart = await chartOf(viewOf(recordOf({ zones: [], points })));
    const bar = all(chart, "svg[role=img]")[1] as Element;
    const signature = (rect: Element) =>
      [rect.getAttribute("class"), rect.getAttribute("y"), rect.getAttribute("height"), (rect.getAttribute("fill") ?? "").replace(/fgd\d+/, "fgd")].join("|");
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

describe("the power chart", () => {
  it("is not there while the power criterion is off", async () => {
    const chart = await chartOf(viewOf(filledRecord(false)));
    expect(all(chart, ".title").map(words)).toEqual(["Votes and the boiler's start limit", "Requests of the zones", "Legend"]);
    expect(all(chart, "svg")).toHaveLength(5);
    expect(all(chart, ".legend")).toHaveLength(1);
  });

  it("is a second small chart with its start and stop lines, its own words and legend", async () => {
    const chart = await chartOf(viewOf(filledRecord(true)));
    expect(all(chart, ".title").map(words)).toEqual([
      "Votes and the boiler's start limit",
      "Requests of the zones",
      "Power the zones ask for",
      "Legend",
    ]);
    expect(all(chart, "svg")).toHaveLength(6);
    const power = all(chart, "svg[role=img]").at(-1) as Element;
    expect(power.getAttribute("aria-label")).toBe("Power over the last hours. The boiler starts at 1500 W and stops below 500 W.");
    expect(power.querySelector(".limit-on")).not.toBeNull();
    expect(power.querySelector(".limit-off")).not.toBeNull();
    const legend = one(chart, ".plot .legend");
    expect([...legend.querySelectorAll("li")].map(words)).toEqual(["Starts at 1500 W", "Stops below 500 W"]);
    // the scale reaches the limit: 0, 1000, 2000
    expect([...power.querySelectorAll("text[text-anchor=end]")].map(words)).toEqual(["0", "1000", "2000"]);
  });

  it("in Polish", async () => {
    const chart = await chartOf(viewOf(filledRecord(true)), { language: "pl" });
    expect(all(chart, ".title").map(words)).toContain("Moc, o którą proszą strefy");
    expect(all(chart, "svg[role=img]").at(-1)?.getAttribute("aria-label")).toBe(
      "Moc w ostatnich godzinach. Kocioł rusza od 1500 W i staje poniżej 500 W.",
    );
    expect(one(chart, ".plot .legend").textContent).toContain("Rusza od 1500 W");
  });

  it("a limit that is not known is a dash, not 0 W", async () => {
    const chart = await chartOf(viewOf(recordOf({ points: [row(AT.first, 1, true)], power: { on_w: null, off_w: null, points: [[AT.first, 20]] } })));
    expect(all(chart, "svg[role=img]").at(-1)?.getAttribute("aria-label")).toBe(
      "Power over the last hours. The boiler starts at — W and stops below — W.",
    );
    const power = all(chart, "svg").at(-2) as Element;
    expect(power.querySelectorAll(".limit-on, .limit-off")).toHaveLength(0);
  });

  it("power that is not known is no data, and where it is known it is a line (a 0 W is a line at 0)", async () => {
    const view = viewOf(
      recordOf({
        points: [row(AT.first, 1, true), row(AT.second, 1, true), row(AT.last, 1, true)],
        power: { on_w: 100, off_w: 50, points: [[AT.first, 0], [AT.second, null], [AT.last, 80]] },
      }),
    );
    const chart = await chartOf(view);
    const power = all(chart, "svg[role=img]").at(-1) as Element;
    // from 10800 to 30000
    expect(power.querySelectorAll("rect.nodata")).toHaveLength(1);
    const line = power.querySelector(".votes-line")?.getAttribute("d") ?? "";
    expect(line.match(/M/g)).toHaveLength(2);
    expect(line.startsWith("M")).toBe(true);
  });
});

// ------------------------------------------------------------------------------ names stay text

describe("a zone's name is only ever text", () => {
  const title = `<img src=x onerror="globalThis.pwned = 1"><script>globalThis.pwned = 2</script>&amp; {range} {state}`;
  const record = (): HistoryView =>
    viewOf(recordOf({ zones: [{ id: "a", title }], points: [row(AT.first, 1, true, 1, 0, "plugin", [[0, "full"]])] }));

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
    expect(line.textContent).toContain("has a vote");
    expect(line.textContent).not.toContain("{state}".replace("{state}", "has a vote") + " {");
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

  it("the words say the votes with the limits of that time, each zone, the call, who decided and the power", async () => {
    const chart = await chartOf(viewOf(filledRecord(true)));
    await press(chart, "End");
    const lines = all(chart, ".readout li").map(words);
    expect(readoutTime(chart)).toBe(clockText(NOW, "en"));
    expect(lines[0]).toMatch(/^Votes: 2; the boiler starts from 1\.5 and heats while there are more than 0 \(/);
    expect(lines[1]).toMatch(/^Living room: has a vote \(/);
    expect(lines[2]).toMatch(/^Bedroom: asks, does not count \(/);
    expect(lines[3]).toMatch(/^Boiler call: the plugin calls the boiler \(/);
    expect(lines[4]).toMatch(/^Power: 1800 W \(/);
  });

  it("at a gap, no data everywhere and no figure; where VT decided, it says so", async () => {
    const chart = await chartOf(viewOf(filledRecord(true)));
    // 16000 s into the day: the gap
    one(chart, ".plot").dispatchEvent(new MouseEvent("click", { clientX: 36 + ((FROM + 16_000 - START) / (NOW - START)) * 592, bubbles: true }));
    await chart.updateComplete;
    let text = words(one(chart, ".readout"));
    expect(text).toContain("Votes: no data");
    expect(text).toContain("Boiler call: no data");
    expect(text).not.toMatch(/Votes: \d|Power: \d/);
    // 20000 s into the day: Versatile Thermostat decided
    one(chart, ".plot").dispatchEvent(new MouseEvent("click", { clientX: 36 + ((FROM + 20_000 - START) / (NOW - START)) * 592, bubbles: true }));
    await chart.updateComplete;
    text = words(one(chart, ".readout"));
    expect(text).toContain("Boiler call: Versatile Thermostat or another plugin decided");
    expect(text).not.toContain("the plugin calls the boiler");
  });

  it("a tap on the chart reads the moment under it; one outside the plot is the nearest edge", async () => {
    const chart = await chartOf(viewOf());
    const plot = one(chart, ".plot");
    plot.dispatchEvent(new MouseEvent("click", { clientX: 36 + 296, bubbles: true }));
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
    move("mouse", 36 + 148);
    await chart.updateComplete;
    expect(readoutTime(chart)).toBe(dayClockText(START + (NOW - START) / 4, NOW, "en"));
  });

  it("the words follow the language, and a language change redraws them", async () => {
    const chart = await chartOf(viewOf());
    await press(chart, "End");
    chart.language = "pl";
    await chart.updateComplete;
    const text = words(one(chart, ".readout"));
    expect(text).toContain("Głosy: 2; kocioł rusza od 1,5");
    expect(text).toContain("Wezwanie kotła: wtyczka wzywa kocioł");
  });

  it("a new record keeps the chart working: the cursor stays on its time and its words are the new record's", async () => {
    const chart = await chartOf(viewOf());
    await press(chart, "End");
    chart.history = viewOf(recordOf({ points: [row(AT.first, 0.5, false, 1, 0, "plugin", [[0, "none"], [1, "half"]])] }));
    await chart.updateComplete;
    const text = words(one(chart, ".readout"));
    expect(text).toContain("Votes: 0.5");
    expect(text).toContain("Bedroom: half a vote");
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

  it("the words are the readout's words: the votes, the zones, the call", async () => {
    const view = viewOf();
    const chart = await chartOf(view);
    await press(chart, "Home");
    expect(attr(chart, "aria-valuetext")).toContain(readoutTime(chart) ?? "unreachable");
    await press(chart, "End");
    expect(attr(chart, "aria-valuetext")).toContain("Living room");
    expect(attr(chart, "aria-valuetext")).toContain("Votes");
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
    expect(attr(chart, "aria-valuetext")).not.toContain("Votes");
  });

  it("a new record: the range and the words are the new record's", async () => {
    const chart = await chartOf(viewOf());
    const next = viewOf(recordOf({ from: FROM + 600, to: NOW + 600, points: [row(AT.first, 0.5, false, 1, 0, "plugin", [[0, "none"], [1, "half"]])] }));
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

describe("ten zones and 3000 points", () => {
  it("are drawn within a generous time, and a bar never holds more shapes than twice its pixels", async () => {
    const view = historyOf(busyRecord(10, 3000));
    const started = performance.now();
    const chart = await chartOf(view);
    await press(chart, "End");
    const lasted = performance.now() - started;
    expect(lasted).toBeLessThan(10_000);
    const bars = all(chart, "svg[role=img]").slice(1, 12);
    expect(bars).toHaveLength(11);
    for (const bar of bars) expect(bar.querySelectorAll(":scope > rect").length).toBeLessThanOrEqual(2 * 592);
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
    const chart = await chartOf(viewOf(recordOf({ zones, points: [row(AT.first, 1, true, 1, 0, "plugin", [[2, "full"]])] })));
    expect(rowNames(chart)).toEqual(["Zone 0", "Zone 1", "Zone 2", "Boiler call (the plugin's call, not the flame)"]);
  });

  it("no zones: only the votes and the call", async () => {
    const chart = await chartOf(viewOf(recordOf({ zones: [], points: [row(AT.first, 1, true)] })));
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
    const view = viewOf(recordOf({ points: [row(NOW - 4800, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]])] }));
    for (const hours of [6, 24] as const) {
      const chart = await chartOf(view, {}, hours);
      expect(valueMin(chart)).toBe(NOW - 4800);
      expect(words(one(chart, ".about"))).toBe(`The record begins: ${dayClockText(NOW - 4800, NOW, "en")}.`);
      expect(all(chart, "rect.nodata")).toHaveLength(0);
    }
    // a record of three minutes: the axis has a quarter of an hour, the words the record's own beginning
    const new_ = viewOf(recordOf({ points: [row(NOW - 180, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]])] }));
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
      ["has a vote", "asks, does not count", "the plugin calls the boiler"].map((state) => `${dayClockText(NOW, NOW, "en")}: ${state}`),
    );
    await press(chart, "Home");
    const at = dayClockText(START, NOW, "en");
    expect(states()[2]).toMatch(new RegExp(`^${at}: `));
  });

  it("each row names the day too once the record's end is not today", async () => {
    clockAt(NOW + 86_400);
    const chart = await chartOf(viewOf());
    expect(all(chart, ".row-state").map(words)).toEqual(
      ["has a vote", "asks, does not count", "the plugin calls the boiler"].map((state) => `Sat ${clockText(NOW, "en")}: ${state}`),
    );
  });
});
