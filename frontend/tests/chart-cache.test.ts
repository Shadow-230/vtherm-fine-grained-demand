// @vitest-environment happy-dom
// The chart's drawing is kept for a record, a width, a language (and the height a narrow screen gives it,
// and whether the last refresh failed); a move of the cursor redraws only the line and the words. What
// is counted is the work the drawing asks of the record's model (the scales, the bars reduced to pixels,
// the marks of the axis): none of it is done again for a cursor that moves.
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

const calls = vi.hoisted(() => ({ votesScale: 0, reducedZone: 0, reducedCall: 0, ticksOf: 0, powerScale: 0, readoutAt: 0 }));

vi.mock("../src/history", async (original) => {
  const real = await original<typeof import("../src/history")>();
  return {
    ...real,
    votesScale: (...args: Parameters<typeof real.votesScale>) => {
      calls.votesScale += 1;
      return real.votesScale(...args);
    },
    reducedZone: (...args: Parameters<typeof real.reducedZone>) => {
      calls.reducedZone += 1;
      return real.reducedZone(...args);
    },
    reducedCall: (...args: Parameters<typeof real.reducedCall>) => {
      calls.reducedCall += 1;
      return real.reducedCall(...args);
    },
    ticksOf: (...args: Parameters<typeof real.ticksOf>) => {
      calls.ticksOf += 1;
      return real.ticksOf(...args);
    },
    powerScale: (...args: Parameters<typeof real.powerScale>) => {
      calls.powerScale += 1;
      return real.powerScale(...args);
    },
    readoutAt: (...args: Parameters<typeof real.readoutAt>) => {
      calls.readoutAt += 1;
      return real.readoutAt(...args);
    },
  };
});

import { CHART_TAG, HistoryChart, defineChart } from "../src/chart";
import { historyOf, type HistoryView } from "../src/history";
import { busyRecord, filledRecord } from "./history-support";

vi.hoisted(() => {
  process.env["TZ"] = "Europe/Warsaw";
});

beforeAll(() => {
  defineChart();
});

const mounted: HTMLElement[] = [];

afterEach(() => {
  for (const element of mounted.splice(0)) element.remove();
  vi.unstubAllGlobals();
});

beforeEach(() => {
  for (const key of Object.keys(calls) as (keyof typeof calls)[]) calls[key] = 0;
});

async function chartOf(history: HistoryView, props: Record<string, unknown> = {}): Promise<HistoryChart> {
  const element = document.createElement(CHART_TAG) as HistoryChart;
  Object.assign(element, { history, language: "en", narrow: false, failed: false, ...props });
  document.body.append(element);
  mounted.push(element);
  await element.updateComplete;
  return element;
}

const root = (chart: HistoryChart): ShadowRoot => chart.shadowRoot as ShadowRoot;
const lines = (chart: HistoryChart): Element[] => [...root(chart).querySelectorAll("line.cursor")];

async function press(chart: HistoryChart, key: string): Promise<void> {
  root(chart).querySelector(".plot")?.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
  await chart.updateComplete;
}

/** The work of the drawing, counted since the last call of `reset`. */
const drawing = (): number => calls.votesScale + calls.reducedZone + calls.reducedCall + calls.ticksOf + calls.powerScale;
const reset = (): void => {
  for (const key of Object.keys(calls) as (keyof typeof calls)[]) calls[key] = 0;
};

describe("the chart's drawing is kept while the cursor moves", () => {
  it("the first draw does the work; a cursor that moves, again and again, does none of it, and still moves the line and the words", async () => {
    const chart = await chartOf(historyOf(filledRecord(true)));
    expect(drawing()).toBeGreaterThan(0);
    reset();
    const seen = new Set<string>();
    for (const key of ["ArrowLeft", "ArrowLeft", "PageDown", "Home", "End", "ArrowRight", "ArrowLeft"]) {
      await press(chart, key);
      expect(drawing(), key).toBe(0);
      const at = lines(chart).map((line) => line.getAttribute("x1"));
      expect(at.length, key).toBeGreaterThan(0);
      expect(new Set(at).size, key).toBe(1);
      seen.add(at[0] ?? "");
      expect(root(chart).querySelector(".readout")?.textContent?.trim().length ?? 0, key).toBeGreaterThan(10);
    }
    expect(seen.size).toBeGreaterThan(2);
    expect(calls.readoutAt).toBeGreaterThan(0);
  });

  it("a tap and the mouse are cursor moves too", async () => {
    const chart = await chartOf(historyOf(filledRecord()));
    reset();
    root(chart).querySelector(".plot")?.dispatchEvent(new MouseEvent("click", { clientX: 200, bubbles: true }));
    await chart.updateComplete;
    root(chart).querySelector(".plot")?.dispatchEvent(new PointerEvent("pointermove", { clientX: 300, pointerType: "mouse", bubbles: true }));
    await chart.updateComplete;
    expect(lines(chart).length).toBeGreaterThan(0);
    expect(drawing()).toBe(0);
  });

  it("a cursor taken away (Escape) is a move too", async () => {
    const chart = await chartOf(historyOf(filledRecord()));
    await press(chart, "Home");
    reset();
    await press(chart, "Escape");
    expect(lines(chart)).toHaveLength(0);
    expect(drawing()).toBe(0);
  });

  it("a busy day's cursor moves cost no drawing work either", async () => {
    const chart = await chartOf(historyOf(busyRecord(10, 800)));
    reset();
    for (let step = 0; step < 5; step += 1) await press(chart, "ArrowLeft");
    expect(drawing()).toBe(0);
    expect(root(chart).querySelectorAll("svg").length).toBe(1 + 10 + 1 + 1 + 1);
  });
});

describe("what changes the drawing draws it again", () => {
  it("a new record", async () => {
    const chart = await chartOf(historyOf(filledRecord()));
    reset();
    chart.history = historyOf(filledRecord(true));
    await chart.updateComplete;
    expect(drawing()).toBeGreaterThan(0);
    expect(root(chart).querySelectorAll("svg").length).toBe(1 + 2 + 1 + 1 + 1);
  });

  it("the same record again (the same object) is not a new record", async () => {
    const view = historyOf(filledRecord());
    const chart = await chartOf(view);
    reset();
    chart.history = view;
    await chart.updateComplete;
    expect(drawing()).toBe(0);
  });

  it("a new width", async () => {
    class Observer {
      static last: Observer | undefined;
      constructor(readonly callback: () => void) {
        Observer.last = this;
      }
      observe(): void {}
      disconnect(): void {}
      unobserve(): void {}
    }
    vi.stubGlobal("ResizeObserver", Observer);
    const chart = await chartOf(historyOf(filledRecord()));
    reset();
    Object.defineProperty(chart, "clientWidth", { value: 900, configurable: true });
    Observer.last?.callback();
    await chart.updateComplete;
    expect(drawing()).toBeGreaterThan(0);
    expect(root(chart).querySelector("svg")?.getAttribute("width")).toBe("900");
    expect(new Set([...root(chart).querySelectorAll("svg")].map((svg) => svg.getAttribute("width"))).size).toBe(1);
  });

  it("a new language: the words and the marks are in it", async () => {
    const chart = await chartOf(historyOf(filledRecord()));
    reset();
    chart.language = "pl";
    await chart.updateComplete;
    expect(drawing()).toBeGreaterThan(0);
    expect([...root(chart).querySelectorAll("svg text")].map((one) => one.textContent).at(-1)).toBe("teraz");
  });

  it("a narrow screen: the lower chart, whatever was kept", async () => {
    const chart = await chartOf(historyOf(filledRecord()));
    await press(chart, "ArrowLeft");
    expect(root(chart).querySelector("svg")?.getAttribute("viewBox")).toBe("0 0 640 150");
    chart.narrow = true;
    await chart.updateComplete;
    expect(root(chart).querySelector("svg")?.getAttribute("viewBox")).toBe("0 0 640 120");
    chart.narrow = false;
    await chart.updateComplete;
    expect(root(chart).querySelector("svg")?.getAttribute("viewBox")).toBe("0 0 640 150");
  });

  it("a refresh that failed: the right edge and the note change, whatever was kept; the cursor stays", async () => {
    const chart = await chartOf(historyOf(filledRecord()));
    await press(chart, "ArrowLeft");
    const before = lines(chart)[0]?.getAttribute("x1");
    const edge = (): string => {
      const texts = [...(root(chart).querySelectorAll("svg[aria-hidden=true]")[0] as Element).querySelectorAll("text")];
      return texts[texts.length - 1]?.textContent ?? "";
    };
    expect(edge()).toBe("now");
    chart.failed = true;
    await chart.updateComplete;
    expect(edge()).not.toBe("now");
    expect(root(chart).querySelector(".note")).not.toBeNull();
    expect(lines(chart)[0]?.getAttribute("x1")).toBe(before);
  });

  it("after any of these the cursor still moves without drawing", async () => {
    const chart = await chartOf(historyOf(filledRecord()));
    chart.language = "pl";
    await chart.updateComplete;
    reset();
    await press(chart, "ArrowLeft");
    await press(chart, "ArrowLeft");
    expect(drawing()).toBe(0);
    expect(lines(chart).length).toBeGreaterThan(0);
  });
});
