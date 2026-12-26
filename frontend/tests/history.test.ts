// @vitest-environment happy-dom
// The last 24 hours as the tab reads and models them (plan J §D.3, §D.4 and §J.4 "J2"): the answer of
// the plugin's `history` command read as a `HistoryView` (what is not whole is refused, what is not
// known is "not known"), the model the chart draws and words (a point holds until the next; a gap, the
// time before the first point and a value nobody knew are "no data", never zero; where Versatile
// Thermostat decided the plugin's call is not what was followed), the scales, the clock in the
// browser's time zone (also on a day of 23 and of 25 hours), the words of a moment, and how the
// history is asked: when the page opens and every 5 minutes, a failed refresh keeps the last record,
// and once removed nothing runs.
import type { ReactiveController } from "lit";
import { createFakeHass, type FakeHass } from "@vtherm/dashboard-sdk/testing";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { IncompleteAnswer } from "../src/answer";
import {
  HISTORY_COMMAND,
  HISTORY_REFRESH_MS,
  HistoryPoll,
  RANGES,
  callWords,
  clockText,
  dayClockText,
  durationText,
  historyOf,
  knownFrom,
  mergedGaps,
  modelOf,
  powerScale,
  readoutAt,
  readoutText,
  reducedCall,
  reducedZone,
  spanAt,
  summaryOf,
  tickStep,
  ticksOf,
  votesScale,
  windowOf,
  zoneWords,
  type CallKind,
  type HistoryModel,
  type PowerSpan,
  type Span,
  type VotesSpan,
  type ZoneKind,
} from "../src/history";
import { formatted } from "../src/shared";
import { translations } from "../src/texts";
import { AT, COMMAND, DAY, FROM, NOW, busyRecord, filledRecord, recordOf, row, seeded, viewFor, type Record_ } from "./history-support";

// The clock of the tests is Warsaw's, so a day of 23 and of 25 hours is in them (the time zone of the
// process is read when it starts, so it is set before anything is imported).
vi.hoisted(() => {
  process.env["TZ"] = "Europe/Warsaw";
});

const t = (language: string) => (key: string, params?: Record<string, string | number>) => translations.resolve(language, key, params);
const en = t("en");
const pl = t("pl");

const refused = (answer: unknown): string => {
  try {
    historyOf(answer);
  } catch (error) {
    expect(error).toBeInstanceOf(IncompleteAnswer);
    return (error as IncompleteAnswer).part;
  }
  throw new Error("the answer was read, it should have been refused");
};

describe("the clock of these tests", () => {
  it("is Warsaw's (summer time two hours after UTC, winter time one)", () => {
    expect(new Date(Date.UTC(2026, 6, 1, 12)).getHours()).toBe(14);
    expect(new Date(Date.UTC(2026, 0, 1, 12)).getHours()).toBe(13);
  });
});

// ------------------------------------------------------------------------------------------ the answer

describe("historyOf, a whole answer", () => {
  it("reads every part of what the plugin sends", () => {
    const view = viewFor(filledRecord(true));
    expect(view.from).toBe(FROM);
    expect(view.to).toBe(NOW);
    expect(view.zones).toEqual([
      { id: "entry-living", title: "Living room" },
      { id: "entry-bedroom", title: "Bedroom" },
    ]);
    expect(view.points).toHaveLength(4);
    expect(view.points[0]).toEqual({
      at: AT.first,
      votes: 1.5,
      call: true,
      callOn: 1,
      callOff: 0,
      decidedBy: "plugin",
      changes: [
        { zone: 0, mark: "full" },
        { zone: 1, mark: "half" },
      ],
    });
    expect(view.points[2]).toMatchObject({ votes: null, call: null, decidedBy: "vt" });
    expect(view.points[3]).toMatchObject({ callOn: 1.5 });
    expect(view.gaps).toEqual([[AT.gapFrom, AT.gapTo]]);
    expect(view.power).toEqual({
      onW: 1500,
      offW: 500,
      points: [
        { at: AT.first, watts: 0 },
        { at: AT.last, watts: 1800 },
      ],
    });
  });

  it("an empty record is a record: no point, no gap, no zone, no power", () => {
    const view = historyOf(recordOf({ zones: [] }));
    expect(view).toEqual({ from: FROM, to: NOW, zones: [], points: [], power: null, gaps: [] });
  });

  it("the power criterion off is `null`, not an empty chart", () => {
    expect(viewFor(recordOf()).power).toBeNull();
    expect(viewFor(recordOf({ power: { on_w: 100, off_w: 50, points: [] } })).power).toEqual({ onW: 100, offW: 50, points: [] });
  });

  it("takes a zone's name as it is, and its id where the name is empty or blank", () => {
    const view = viewFor(
      recordOf({
        zones: [
          { id: "a", title: "  Study  " },
          { id: "b", title: "" },
          { id: "c", title: "   " },
        ],
      }),
    );
    expect(view.zones.map((zone) => zone.title)).toEqual(["  Study  ", "b", "c"]);
  });

  it("takes a zone's name with markup as plain text, unchanged", () => {
    const title = `<img src=x onerror="alert(1)"> & {range}`;
    expect(viewFor(recordOf({ zones: [{ id: "a", title }] })).zones[0]?.title).toBe(title);
  });

  it("ignores what it does not know: a longer row, another key, a point at the very same time", () => {
    const view = viewFor(
      recordOf({
        extra: { anything: 1 },
        points: [
          [AT.first, 1, true, 1, 0, "plugin", [[0, "full"]], "something later"],
          [AT.first, 2, true, 1, 0, "plugin", []],
        ],
      }),
    );
    expect(view.points).toHaveLength(2);
    expect(view.points[1]?.votes).toBe(2);
  });

  it("a point before the window (the last one before it) and one on its edges are whole points", () => {
    const view = viewFor(recordOf({ points: [row(FROM - 600, 1, true, 1, 0, "plugin", [[0, "full"]]), row(NOW, 1, true)] }));
    expect(view.points.map((point) => point.at)).toEqual([FROM - 600, NOW]);
  });

  it("a gap with no length, or backwards, is left out; the others stay in order", () => {
    const view = viewFor(recordOf({ gaps: [[100, 100], [300, 200], [FROM + 10, FROM + 20]] }));
    expect(view.gaps).toEqual([[FROM + 10, FROM + 20]]);
  });
});

describe("historyOf, an answer that is not whole is refused", () => {
  it.each<[string, unknown]>([
    ["null", null],
    ["undefined", undefined],
    ["a number", 7],
    ["a text", "heat"],
    ["a list", []],
    ["a list of an answer", [recordOf()]],
  ])("%s is not an answer", (_label, answer) => {
    expect(refused(answer)).toBe("answer");
  });

  it.each(["from", "to", "zones", "points", "gaps", "power"])("without `%s`", (part) => {
    const answer = recordOf();
    delete answer[part];
    expect(refused(answer)).toBe(part);
  });

  it.each<[string, unknown]>([
    ["NaN", Number.NaN],
    ["infinity", Number.POSITIVE_INFINITY],
    ["a text", "1766750400"],
    ["null", null],
    ["a boolean", true],
    ["a list", [1]],
  ])("`from` that is %s", (_label, value) => {
    expect(refused(recordOf({ from: value }))).toBe("from");
  });

  it.each<[string, unknown]>([
    ["NaN", Number.NaN],
    ["negative infinity", Number.NEGATIVE_INFINITY],
    ["a text", "x"],
    ["null", null],
  ])("`to` that is %s", (_label, value) => {
    expect(refused(recordOf({ to: value }))).toBe("to");
  });

  it("the window must run forward: `from` equal to `to`, or after it", () => {
    expect(refused(recordOf({ from: NOW, to: NOW }))).toBe("from");
    expect(refused(recordOf({ from: NOW, to: FROM }))).toBe("from");
  });

  it.each<[string, unknown]>([
    ["an object", {}],
    ["a text", "entry"],
    ["null", null],
    ["a number", 3],
  ])("`zones` that is %s", (_label, value) => {
    expect(refused(recordOf({ zones: value }))).toBe("zones");
  });

  it.each<[string, unknown]>([
    ["a text", "entry-living"],
    ["null", null],
    ["a list", ["entry-living", "Living room"]],
    ["without an id", { title: "Living room" }],
    ["an id that is a number", { id: 7, title: "Living room" }],
    ["a title that is a number", { id: "a", title: 7 }],
    ["without a title", { id: "a" }],
  ])("a zone that is %s", (_label, zone) => {
    expect(refused(recordOf({ zones: [zone] }))).toBe("zones");
  });

  it.each<[string, unknown]>([
    ["an object", {}],
    ["a text", "none"],
    ["null", null],
  ])("`points` that is %s", (_label, value) => {
    expect(refused(recordOf({ points: value }))).toBe("points");
  });

  it.each<[string, unknown]>([
    ["null", null],
    ["a text", "row"],
    ["an object", { at: 1 }],
    ["six parts", [AT.first, 1, true, 1, 0, "plugin"]],
    ["the changes not a list", [AT.first, 1, true, 1, 0, "plugin", "full"]],
    ["the changes null", [AT.first, 1, true, 1, 0, "plugin", null]],
    ["a time that is NaN", row(Number.NaN, 1, true)],
    ["a time that is infinite", row(Number.POSITIVE_INFINITY, 1, true)],
    ["a time that is a text", row("12:00" as unknown as number, 1, true)],
    ["no time", row(null as unknown as number, 1, true)],
  ])("a point that is %s", (_label, point) => {
    expect(refused(recordOf({ points: [point] }))).toBe("points");
  });

  it.each<[string, unknown]>([
    ["a text", "0"],
    ["a pair of one", [0]],
    ["a triple", [0, "full", "x"]],
    ["an index that is a text", ["0", "full"]],
    ["a negative index", [-1, "full"]],
    ["a fractional index", [0.5, "full"]],
    ["NaN as the index", [Number.NaN, "full"]],
    ["infinity as the index", [Number.POSITIVE_INFINITY, "full"]],
    ["an index past the last zone", [2, "full"]],
    ["null", null],
  ])("a zone change that is %s: refused, a zone is never left in a state it is not in", (_label, change) => {
    expect(refused(recordOf({ points: [row(AT.first, 1, true, 1, 0, "plugin", [change])] }))).toBe("points");
  });

  it("the last zone's index is the largest that is allowed", () => {
    expect(() => historyOf(recordOf({ points: [row(AT.first, 1, true, 1, 0, "plugin", [[1, "full"]])] }))).not.toThrow();
  });

  it("with no zone at all, any change names a zone that is not there", () => {
    expect(refused(recordOf({ zones: [], points: [row(AT.first, 1, true, 1, 0, "plugin", [[0, "full"]])] }))).toBe("points");
  });

  it("points out of order", () => {
    expect(refused(recordOf({ points: [row(AT.second, 1, true), row(AT.first, 1, true)] }))).toBe("points");
    // only one second back is a point out of order too
    expect(refused(recordOf({ points: [row(AT.second, 1, true), row(AT.second - 1, 1, true)] }))).toBe("points");
  });

  it.each<[string, unknown]>([
    ["an object", {}],
    ["null", null],
    ["a text", "gap"],
    ["a row of one", [[1]]],
    ["a row that is a text", ["12:00"]],
    ["a start that is NaN", [[Number.NaN, 5]]],
    ["an end that is infinite", [[1, Number.POSITIVE_INFINITY]]],
    ["an end that is a text", [[1, "5"]]],
  ])("`gaps` that are %s", (_label, gaps) => {
    expect(refused(recordOf({ gaps }))).toBe("gaps");
  });

  it.each<[string, unknown]>([
    ["a number", 100],
    ["a text", "on"],
    ["a list", []],
    ["an object without its points", { on_w: 1, off_w: 0 }],
    ["points that are not a list", { on_w: 1, off_w: 0, points: "x" }],
    ["a power row that is a text", { on_w: 1, off_w: 0, points: ["x"] }],
    ["a power row of one", { on_w: 1, off_w: 0, points: [[AT.first]] }],
    ["a power time that is NaN", { on_w: 1, off_w: 0, points: [[Number.NaN, 1]] }],
    ["a power time that is a text", { on_w: 1, off_w: 0, points: [["1", 1]] }],
  ])("`power` that is %s", (_label, power) => {
    expect(refused(recordOf({ power }))).toBe("power");
  });
});

describe("historyOf, a figure that is not known is not known (never zero)", () => {
  const first = (patch: unknown[]) => viewFor(recordOf({ points: [patch] })).points[0];

  it.each<[string, unknown]>([
    ["NaN", Number.NaN],
    ["infinity", Number.POSITIVE_INFINITY],
    ["negative", -0.5],
    ["a text", "2"],
    ["a boolean", true],
    ["null", null],
    ["a list", [2]],
  ])("votes that are %s", (_label, value) => {
    const point = first([AT.first, value, true, 1, 0, "plugin", []]);
    expect(point?.votes).toBeNull();
    expect(point?.votes).not.toBe(0);
  });

  it("zero votes are zero: a known value", () => {
    expect(first([AT.first, 0, false, 1, 0, "plugin", []])?.votes).toBe(0);
  });

  it.each<[string, unknown]>([
    ["NaN", Number.NaN],
    ["negative", -1],
    ["a text", "1"],
    ["null", null],
  ])("a limit that is %s", (_label, value) => {
    const point = first([AT.first, 1, true, value, value, "plugin", []]);
    expect(point?.callOn).toBeNull();
    expect(point?.callOff).toBeNull();
  });

  it.each<[string, unknown]>([
    ["a text", "yes"],
    ["a number", 1],
    ["null", null],
    ["a list", []],
  ])("a call that is %s is no answer (`null`), not a call", (_label, value) => {
    expect(first([AT.first, 1, value, 1, 0, "plugin", []])?.call).toBeNull();
  });

  it.each<[string, unknown]>([
    ["a code of a later version", "boiler"],
    ["null", null],
    ["a number", 1],
    ["another case", "VT"],
  ])("who decided: %s is `unknown`", (_label, value) => {
    expect(first([AT.first, 1, true, 1, 0, value, []])?.decidedBy).toBe("unknown");
  });

  it.each<[string, unknown]>([
    ["a state of a later version", "quarter"],
    ["a number", 1],
    ["null", null],
    ["another case", "FULL"],
  ])("a zone's state that is %s is `unknown`, not `none`", (_label, value) => {
    const point = first([AT.first, 1, true, 1, 0, "plugin", [[0, value]]]);
    expect(point?.changes).toEqual([{ zone: 0, mark: "unknown" }]);
  });

  it.each(["none", "half", "half_uncounted", "full", "full_uncounted", "unknown"])("the state %s is read as it is", (state) => {
    expect(first([AT.first, 1, true, 1, 0, "plugin", [[0, state]]])?.changes[0]?.mark).toBe(state);
  });

  it("power in watts: negative, NaN or a text is not known", () => {
    const power = viewFor(
      recordOf({ power: { on_w: -5, off_w: "x", points: [[AT.first, Number.NaN], [AT.second, -1], [AT.last, 0], [AT.last + 1, 40]] } }),
    ).power;
    expect(power?.onW).toBeNull();
    expect(power?.offW).toBeNull();
    expect(power?.points.map((one) => one.watts)).toEqual([null, null, 0, 40]);
  });
});

// ----------------------------------------------------------------------------------------------- gaps

describe("mergedGaps", () => {
  it("clips to the window and drops what is outside it or has no length", () => {
    expect(mergedGaps([[0, 50], [90, 120], [200, 300], [150, 150], [130, 120]], 100, 250)).toEqual([[100, 120], [200, 250]]);
  });

  it("puts overlapping and touching gaps together, oldest first, whatever the order they came in", () => {
    expect(mergedGaps([[40, 60], [10, 30], [30, 35], [55, 70], [100, 110]], 0, 200)).toEqual([[10, 35], [40, 70], [100, 110]]);
    expect(mergedGaps([[10, 20], [20, 30]], 0, 100)).toEqual([[10, 30]]);
    expect(mergedGaps([[10, 100], [20, 30]], 0, 100)).toEqual([[10, 100]]);
  });

  it("does not change what it was given", () => {
    const given: [number, number][] = [[40, 60], [10, 45]];
    mergedGaps(given, 0, 100);
    expect(given).toEqual([[40, 60], [10, 45]]);
  });

  it("none give none", () => {
    expect(mergedGaps([], 0, 100)).toEqual([]);
  });
});

// --------------------------------------------------------------------------------------------- the model

/** A view on a small clock (0 to 10 000 s): two zones; `points` and `gaps` as given. */
function small(points: unknown[][], gaps: [number, number][] = [], power: Record_ | null = null, zones = 2): ReturnType<typeof viewFor> {
  return historyOf({
    from: 0,
    to: 10_000,
    zones: Array.from({ length: zones }, (_, index) => ({ id: `z${index}`, title: `Zone ${index}` })),
    points,
    power,
    gaps,
  });
}

const spans = <K>(list: readonly Span<K>[]) => list.map((one) => [one.from, one.to, one.kind]);

describe("modelOf, a point holds until the next one", () => {
  const model = modelOf(
    small([
      row(2000, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]]),
      row(6000, 0.5, false, 1, 0, "plugin", [[0, "half"]]),
    ]),
  );

  it("the votes: nothing is known before the first point, then each holds until the next, the last until the end", () => {
    expect(model.votes.map((one) => [one.from, one.to, one.gap, one.votes])).toEqual([
      [0, 2000, true, null],
      [2000, 6000, false, 1],
      [6000, 10_000, false, 0.5],
    ]);
  });

  it("a zone not named by a point is as it was; the zone before the first point is `nodata`", () => {
    expect(spans(model.zones[0]?.spans ?? [])).toEqual([
      [0, 2000, "nodata"],
      [2000, 6000, "full"],
      [6000, 10_000, "half"],
    ]);
    expect(spans(model.zones[1]?.spans ?? [])).toEqual([
      [0, 2000, "nodata"],
      [2000, 10_000, "none"],
    ]);
  });

  it("the call: nothing before the first point, then what the plugin called", () => {
    expect(spans(model.call)).toEqual([
      [0, 2000, "nodata"],
      [2000, 6000, "heat"],
      [6000, 10_000, "idle"],
    ]);
  });

  it("carries the window and the zones' names, and says the record is not empty", () => {
    expect(model.from).toBe(0);
    expect(model.to).toBe(10_000);
    expect(model.empty).toBe(false);
    expect(model.zones.map((zone) => [zone.id, zone.title])).toEqual([["z0", "Zone 0"], ["z1", "Zone 1"]]);
    expect(model.power).toBeNull();
  });

  it("every list tiles the window: no hole, no overlap, neighbours differ", () => {
    for (const list of [model.votes, model.call, ...model.zones.map((zone) => zone.spans)]) {
      expect(list[0]?.from).toBe(0);
      expect(list[list.length - 1]?.to).toBe(10_000);
      for (let at = 1; at < list.length; at += 1) expect(list[at]?.from).toBe(list[at - 1]?.to);
    }
  });
});

describe("modelOf, no data is never zero", () => {
  it("an empty record: the whole day is no data, and the model says it is empty", () => {
    const model = modelOf(small([]));
    expect(model.empty).toBe(true);
    expect(model.votes).toEqual([{ from: 0, to: 10_000, gap: true, votes: null, callOn: null, callOff: null, decidedBy: "unknown" }]);
    expect(spans(model.call)).toEqual([[0, 10_000, "nodata"]]);
    for (const zone of model.zones) expect(spans(zone.spans)).toEqual([[0, 10_000, "nodata"]]);
  });

  it("a gap in the middle is no data on every row, with the limits and the call not known either", () => {
    const model = modelOf(
      small(
        [row(1000, 2, true, 1, 0, "plugin", [[0, "full"], [1, "full"]]), row(5000, 1, false, 1, 0, "plugin", [[0, "none"]])],
        [[3000, 4000]],
      ),
    );
    expect(model.votes.map((one) => [one.from, one.to, one.gap, one.votes, one.callOn, one.callOff])).toEqual([
      [0, 1000, true, null, null, null],
      [1000, 3000, false, 2, 1, 0],
      [3000, 4000, true, null, null, null],
      // the point before the gap holds again after it (until the plugin's next point)
      [4000, 5000, false, 2, 1, 0],
      [5000, 10_000, false, 1, 1, 0],
    ]);
    expect(spans(model.call)).toContainEqual([3000, 4000, "nodata"]);
    for (const zone of model.zones) expect(zone.spans.find((one) => one.from === 3000)).toMatchObject({ to: 4000, kind: "nodata" });
  });

  it("a gap wins over a point inside it; the point holds from the gap's end", () => {
    const model = modelOf(small([row(3500, 2, true, 1, 0, "plugin", [[0, "full"], [1, "full"]])], [[3000, 4000]]));
    // nothing of the point shows before the gap's end (and nothing before the point is known either)
    expect(model.votes.map((one) => [one.from, one.to, one.gap])).toEqual([[0, 4000, true], [4000, 10_000, false]]);
  });

  it("overlapping gaps are one gap; a gap outside the window changes nothing", () => {
    const model = modelOf(small([row(1000, 1, true, 1, 0, "plugin", [[0, "full"], [1, "full"]])], [[2000, 3000], [2500, 4000], [-500, 0], [11_000, 12_000], [-100, 200]]));
    expect(model.votes.filter((one) => one.gap).map((one) => [one.from, one.to])).toEqual([[0, 1000], [2000, 4000]]);
  });

  it("votes the plugin did not know (a point with no sum) are no data inside a known stretch, not 0", () => {
    const model = modelOf(small([row(1000, 2, true), row(4000, null, null, 1, 0, "plugin"), row(7000, 0, false)]));
    const middle = model.votes.find((one) => one.from === 4000);
    expect(middle).toMatchObject({ to: 7000, gap: false, votes: null });
    expect(middle?.votes).not.toBe(0);
    expect(model.votes.find((one) => one.from === 7000)?.votes).toBe(0);
    // and the call of that stretch is no data, not "does not call"
    expect(model.call.find((one) => one.from === 4000)?.kind).toBe("nodata");
  });

  it("a zone the first point does not name is not known, never `none`", () => {
    const model = modelOf(small([row(1000, 1, true, 1, 0, "plugin", [[0, "full"]])]));
    expect(spans(model.zones[1]?.spans ?? [])).toEqual([[0, 1000, "nodata"], [1000, 10_000, "unknown"]]);
  });

  it("a zone that is unknown stays unknown until the plugin names it again", () => {
    const model = modelOf(
      small([
        row(1000, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]]),
        row(3000, null, null, 1, 0, "plugin", [[0, "unknown"], [1, "unknown"]]),
        row(5000, 1, true, 1, 0, "plugin", [[1, "none"]]),
      ]),
    );
    expect(spans(model.zones[0]?.spans ?? [])).toEqual([[0, 1000, "nodata"], [1000, 3000, "full"], [3000, 10_000, "unknown"]]);
    expect(spans(model.zones[1]?.spans ?? [])).toEqual([[0, 1000, "nodata"], [1000, 3000, "none"], [3000, 5000, "unknown"], [5000, 10_000, "none"]]);
  });

  it("the power before its first record, in a gap and when it is not known is no data, never 0", () => {
    const model = modelOf(
      small(
        [row(1000, 1, true), row(5000, 1, true), row(8000, 1, true)],
        [[6000, 7000]],
        { on_w: 100, off_w: 50, points: [[1000, 0], [5000, null], [8000, 120]] },
      ),
    );
    // from 5000 to 8000 the power is not known: a record that is not known, a gap, and the stretch after
    // the gap that still holds the unknown record; they are one stretch of "no data"
    expect(model.power?.spans.map((one) => [one.from, one.to, one.watts])).toEqual([
      [0, 1000, null],
      [1000, 5000, 0],
      [5000, 8000, null],
      [8000, 10_000, 120],
    ]);
  });

  it("a zero in the power is a zero (a known value) and differs from not known", () => {
    const model = modelOf(small([row(1000, 1, true)], [], { on_w: 100, off_w: 50, points: [[1000, 0]] }));
    expect(model.power?.spans.map((one) => one.watts)).toEqual([null, 0]);
  });

  it("the power chart is off with the criterion: no `power` in the model", () => {
    expect(modelOf(small([row(1000, 1, true)])).power).toBeNull();
    expect(modelOf(small([row(1000, 1, true)], [], { on_w: 100, off_w: null, points: [] })).power).toMatchObject({ onW: 100, offW: null });
  });
});

describe("modelOf, Versatile Thermostat decided", () => {
  const model = modelOf(
    small([
      row(1000, 2, true, 1, 0, "plugin", [[0, "full"], [1, "full"]]),
      // VT decided: the plugin's own call says "heat" but it is not what the boiler followed
      row(4000, 2, true, 1, 0, "vt", [[0, "full"]]),
      row(7000, 0, false, 1, 0, "plugin", [[0, "none"], [1, "none"]]),
    ]),
  );

  it("the stretch is `vt` whatever the call said, and only that stretch", () => {
    expect(spans(model.call)).toEqual([[0, 1000, "nodata"], [1000, 4000, "heat"], [4000, 7000, "vt"], [7000, 10_000, "idle"]]);
  });

  it("the votes keep who decided, so the chart can hatch it", () => {
    expect(model.votes.map((one) => one.decidedBy)).toEqual(["unknown", "plugin", "vt", "plugin"]);
    // the sum and the limits are still shown for it (the plugin's own figures)
    expect(model.votes.find((one) => one.from === 4000)).toMatchObject({ votes: 2, callOn: 1, callOff: 0, gap: false });
  });

  it("a decider this page does not know is no data for the call, not heat and not VT", () => {
    const strange = modelOf(small([row(1000, 2, true, 1, 0, "somebody")]));
    expect(spanAt(strange.call, 5000)?.kind).toBe("nodata");
  });

  it("no answer (call `null`) under the plugin is no data, not 'does not call'", () => {
    const silent = modelOf(small([row(1000, 2, null, 1, 0, "plugin")]));
    expect(spanAt(silent.call, 5000)?.kind).toBe("nodata");
  });

  it("with VT deciding and no call at all, it is still `vt`", () => {
    const vt = modelOf(small([row(1000, null, null, 1, 0, "vt")]));
    expect(vt.call.find((one) => one.from === 1000)?.kind).toBe("vt");
  });

  it("in a gap nobody decided: not `vt`", () => {
    const covered = modelOf(small([row(1000, 2, true, 1, 0, "vt")], [[2000, 3000]]));
    expect(covered.call.find((one) => one.from === 2000)?.kind).toBe("nodata");
  });
});

describe("modelOf, the limits are the ones of the time", () => {
  it("each stretch carries the start and the stop limit it was recorded with", () => {
    const model = modelOf(small([row(1000, 1, true, 1, 0), row(4000, 1, true, 2, 0.5), row(7000, 1, true, 1.5, 0.5)]));
    expect(model.votes.map((one) => [one.from, one.callOn, one.callOff])).toEqual([
      [0, null, null],
      [1000, 1, 0],
      [4000, 2, 0.5],
      [7000, 1.5, 0.5],
    ]);
  });

  it("a limit that was not known then is not known, and does not take the later value", () => {
    const model = modelOf(small([row(1000, 1, true, null, null), row(4000, 1, true, 2, 0)]));
    expect(model.votes.find((one) => one.from === 1000)).toMatchObject({ callOn: null, callOff: null });
  });

  it("points that say the same are one stretch", () => {
    const model = modelOf(small([row(1000, 1, true), row(2000, 1, true), row(3000, 1, true)]));
    expect(model.votes.map((one) => [one.from, one.to])).toEqual([[0, 1000], [1000, 10_000]]);
    expect(model.call.map((one) => [one.from, one.to])).toEqual([[0, 1000], [1000, 10_000]]);
  });
});

describe("modelOf, the edges of the window", () => {
  it("the last point before the window holds from its start: no gap at the start", () => {
    const model = modelOf(small([row(-600, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]])]));
    expect(model.votes).toHaveLength(1);
    expect(model.votes[0]).toMatchObject({ from: 0, to: 10_000, gap: false, votes: 1 });
    expect(model.zones[0]?.spans).toEqual([{ from: 0, to: 10_000, kind: "full" }]);
  });

  it("a point at the very start holds from the start", () => {
    const model = modelOf(small([row(0, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]])]));
    expect(model.votes[0]).toMatchObject({ from: 0, gap: false });
  });

  it("a point at or after the end draws nothing and changes nothing", () => {
    const model = modelOf(small([row(1000, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]]), row(10_000, 9, false, 1, 0, "plugin", [[0, "half"]]), row(12_000, 9, false)]));
    expect(model.votes.map((one) => one.votes)).toEqual([null, 1]);
    expect(model.votes[model.votes.length - 1]?.to).toBe(10_000);
  });

  it("no zones: only the votes, the call", () => {
    const model = modelOf(small([row(1000, 1, true)], [], null, 0));
    expect(model.zones).toEqual([]);
    expect(model.call.length).toBeGreaterThan(0);
  });
});

describe("modelOf, a whole sample day", () => {
  const model = modelOf(viewFor(filledRecord(true)));

  it("shows each part of the day as it was", () => {
    expect(model.votes.map((one) => [one.from - FROM, one.to - FROM, one.gap, one.votes, one.callOn, one.decidedBy])).toEqual([
      [0, 3600, true, null, null, "unknown"],
      [3600, 10_800, false, 1.5, 1, "plugin"],
      [10_800, 14_400, false, 0.5, 1, "plugin"],
      [14_400, 18_000, true, null, null, "unknown"],
      [18_000, 30_000, false, null, 1, "vt"],
      [30_000, DAY, false, 2, 1.5, "plugin"],
    ]);
    expect(spans(model.call).map(([from, to, kind]) => [Number(from) - FROM, Number(to) - FROM, kind])).toEqual([
      [0, 3600, "nodata"],
      [3600, 10_800, "heat"],
      [10_800, 14_400, "idle"],
      [14_400, 18_000, "nodata"],
      [18_000, 30_000, "vt"],
      [30_000, DAY, "heat"],
    ]);
    expect(model.zones[1]?.spans.map((one) => [one.from - FROM, one.to - FROM, one.kind])).toEqual([
      [0, 3600, "nodata"],
      [3600, 14_400, "half"],
      [14_400, 18_000, "nodata"],
      [18_000, 30_000, "unknown"],
      [30_000, DAY, "full_uncounted"],
    ]);
  });

  it("the power: no data before its first record, 0 W, no data in the gap, 0 W again, then 1800 W", () => {
    expect(model.power?.spans.map((one) => [one.from - FROM, one.to - FROM, one.watts])).toEqual([
      [0, 3600, null],
      [3600, 14_400, 0],
      [14_400, 18_000, null],
      [18_000, 30_000, 0],
      [30_000, DAY, 1800],
    ]);
  });
});

describe("modelOf, many points", () => {
  it("every list tiles the window, with neighbours that differ, whatever the record", () => {
    const random = seeded(11);
    for (let round = 0; round < 25; round += 1) {
      const points: unknown[][] = [];
      let at = -300;
      const states = ["none", "half", "full", "unknown", "full_uncounted"];
      for (let index = 0; index < 1 + Math.floor(random() * 30); index += 1) {
        at += Math.floor(random() * 700);
        const changes = [[Math.floor(random() * 3), states[Math.floor(random() * states.length)]]];
        points.push(row(at, random() < 0.2 ? null : Math.floor(random() * 5) / 2, random() < 0.2 ? null : random() < 0.5, 1, 0, random() < 0.2 ? "vt" : "plugin", changes));
      }
      const gaps: [number, number][] = [];
      for (let index = 0; index < Math.floor(random() * 5); index += 1) {
        const start = Math.floor(random() * 10_000);
        gaps.push([start, start + Math.floor(random() * 900)]);
      }
      const model = modelOf(small(points, gaps, { on_w: 10, off_w: 5, points: [[Math.max(0, at - 4000), 3]] }, 3));
      const lists: Span<string>[][] = [model.call, ...model.zones.map((zone) => zone.spans)];
      for (const list of [...lists, model.votes, model.power?.spans ?? []] as { from: number; to: number }[][]) {
        expect(list[0]?.from, `round ${round}`).toBe(0);
        expect(list[list.length - 1]?.to, `round ${round}`).toBe(10_000);
        for (let index = 1; index < list.length; index += 1) {
          expect(list[index]?.from, `round ${round}`).toBe(list[index - 1]?.to);
          expect((list[index]?.to ?? 0) > (list[index]?.from ?? 0), `round ${round}`).toBe(true);
        }
      }
      for (const list of lists) for (let index = 1; index < list.length; index += 1) expect(list[index]?.kind).not.toBe(list[index - 1]?.kind);
    }
  });
});

describe("modelOf, ten zones and 3000 points", () => {
  it("are read, modelled and worded within a generous time", () => {
    const answer = busyRecord(10, 3000);
    const started = performance.now();
    const view = historyOf(answer);
    const model = modelOf(view);
    const reduced = model.zones.map((zone) => reducedZone(zone.spans, model.from, model.to, 592));
    reducedCall(model.call, model.from, model.to, 592);
    for (let index = 0; index < 50; index += 1) readoutAt(model, FROM + index * 1700, en, "en");
    const lasted = performance.now() - started;
    expect(view.points).toHaveLength(3000);
    expect(model.zones).toHaveLength(10);
    expect(lasted).toBeLessThan(5000);
    // a bar of 592 pixels holds at most twice as many stretches as pixels (more are drawn by pixel columns)
    for (const one of reduced) expect(one.length).toBeLessThanOrEqual(2 * 592);
  });
});

// ---------------------------------------------------------------------------------------------- spanAt

describe("spanAt", () => {
  const list = [
    { from: 0, to: 100, kind: "a" },
    { from: 100, to: 250, kind: "b" },
    { from: 250, to: 300, kind: "c" },
  ];

  it("finds the stretch of a time; an edge belongs to the stretch that starts there", () => {
    expect(spanAt(list, 0)?.kind).toBe("a");
    expect(spanAt(list, 99.9)?.kind).toBe("a");
    expect(spanAt(list, 100)?.kind).toBe("b");
    expect(spanAt(list, 249)?.kind).toBe("b");
    expect(spanAt(list, 250)?.kind).toBe("c");
    expect(spanAt(list, 300)?.kind).toBe("c");
  });

  it("a stretch that ends on another day names both days; one within a day does not name its end's", () => {
    const view = historyOf(recordOf({ points: [row(NOW - 23 * 3600, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]])] }));
    const start = dayClockText(NOW - 23 * 3600, NOW, "pl");
    const long = readoutAt(modelOf(view), NOW, pl, "pl").lines[1]?.text ?? "";
    expect(long).toBe(`ma głos (${start}–${dayClockText(NOW, FROM, "pl")})`);
    expect(long).toMatch(/\(pt\. \d\d:\d\d–sob\. \d\d:\d\d\)$/);
    const today = historyOf(recordOf({ points: [row(NOW - 3600, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]])] }));
    expect(readoutAt(modelOf(today), NOW, pl, "pl").lines[1]?.text).toBe(`ma głos (${clockText(NOW - 3600, "pl")}–${clockText(NOW, "pl")})`);
  });

  it("a time outside the window is the nearest stretch, an empty list has none", () => {
    expect(spanAt(list, -50)?.kind).toBe("a");
    expect(spanAt(list, 9999)?.kind).toBe("c");
    expect(spanAt([], 5)).toBeUndefined();
    expect(spanAt([list[1] ?? { from: 0, to: 1 }], 5)).toBe(list[1]);
  });

  it("finds every stretch of many", () => {
    const many = Array.from({ length: 1000 }, (_, index) => ({ from: index * 10, to: index * 10 + 10 }));
    for (let at = 0; at < 1000; at += 37) expect(spanAt(many, at * 10 + 5)).toBe(many[at]);
  });
});

// -------------------------------------------------------------------------------------- reduced bars

describe("reducedZone and reducedCall: a bar of more stretches than pixels", () => {
  const flat = (kind: ZoneKind, from: number, to: number): Span<ZoneKind> => ({ from, to, kind });

  it("with few stretches, as they are", () => {
    const list = [flat("none", 0, 400), flat("full", 400, 1000)];
    expect(reducedZone(list, 0, 1000, 100)).toEqual(list);
  });

  it("a short stretch that asks is never lost, only lengthened to a pixel", () => {
    // 2000 stretches in a window of 2000 s on 100 pixels: one second of "full" among "none"
    const list: Span<ZoneKind>[] = Array.from({ length: 2000 }, (_, index) => flat(index === 777 ? "full" : index % 2 === 0 ? "none" : "unknown", index, index + 1));
    const bar = reducedZone(list, 0, 2000, 100);
    expect(bar.length).toBeLessThanOrEqual(100);
    const hit = bar.find((one) => one.kind === "full");
    expect(hit).toBeDefined();
    expect(hit?.from).toBeLessThanOrEqual(777);
    expect(hit?.to).toBeGreaterThanOrEqual(778);
    expect((hit?.to ?? 0) - (hit?.from ?? 0)).toBeLessThanOrEqual(20 + 1e-9);
  });

  it("a column keeps the kind that asks before what is not known, that before what asks for nothing", () => {
    const order: ZoneKind[] = ["full", "full_uncounted", "half", "half_uncounted", "unknown", "nodata", "none"];
    for (let at = 0; at + 1 < order.length; at += 1) {
      const winner = order[at] as ZoneKind;
      const loser = order[at + 1] as ZoneKind;
      const list: Span<ZoneKind>[] = [flat(loser, 0, 5), flat(winner, 5, 6), flat(loser, 6, 10)];
      expect(reducedZone(list, 0, 10, 1).map((one) => one.kind), `${winner} over ${loser}`).toEqual([winner]);
    }
  });

  it("the call: heat before VT before no data before idle", () => {
    const one = (kind: CallKind, from: number, to: number): Span<CallKind> => ({ from, to, kind });
    const order: CallKind[] = ["heat", "vt", "nodata", "idle"];
    for (let at = 0; at + 1 < order.length; at += 1) {
      const list = [one(order[at + 1] as CallKind, 0, 5), one(order[at] as CallKind, 5, 6), one(order[at + 1] as CallKind, 6, 10)];
      expect(reducedCall(list, 0, 10, 1).map((span) => span.kind)).toEqual([order[at]]);
    }
  });

  it("the columns cover the window and neighbours of one kind are one", () => {
    const list: Span<ZoneKind>[] = Array.from({ length: 5000 }, (_, index) => flat(index < 2500 ? "none" : "full", index, index + 1));
    const bar = reducedZone(list, 0, 5000, 50);
    expect(bar).toHaveLength(2);
    expect(bar[0]).toMatchObject({ from: 0, kind: "none" });
    expect(bar[1]).toMatchObject({ to: 5000, kind: "full" });
    expect(bar[0]?.to).toBe(bar[1]?.from);
  });

  it.each([0, -5, 0.4])("%s pixels is one column", (pixels) => {
    const list: Span<ZoneKind>[] = [flat("none", 0, 1), flat("half", 1, 2), flat("none", 2, 3), flat("none", 3, 4), flat("none", 4, 5)];
    expect(reducedZone(list, 0, 5, pixels).map((one) => one.kind)).toEqual(["half"]);
  });

  it("pixels that are not a number or are infinite do not crash", () => {
    const list: Span<ZoneKind>[] = [flat("none", 0, 1), flat("half", 1, 2)];
    expect(() => reducedZone(list, 0, 2, Number.NaN)).not.toThrow();
    expect(() => reducedZone(list, 0, 2, Number.POSITIVE_INFINITY)).not.toThrow();
  });

  it("no stretches give no bar", () => {
    expect(reducedZone([], 0, 10, 100)).toEqual([]);
  });
});

// -------------------------------------------------------------------------------------------- scales

describe("votesScale", () => {
  const span = (votes: number | null, callOn: number | null = null, callOff: number | null = null): VotesSpan => ({
    from: 0,
    to: 1,
    gap: false,
    votes,
    callOn,
    callOff,
    decidedBy: "plugin",
  });

  it("at least two votes high, whole lines from 0", () => {
    expect(votesScale([])).toEqual({ max: 2, ticks: [0, 1, 2] });
    expect(votesScale([span(0.3)])).toEqual({ max: 2, ticks: [0, 1, 2] });
  });

  it("not known is not 0 and not a size: nothing known gives the smallest scale", () => {
    expect(votesScale([span(null), span(null, null, null)])).toEqual({ max: 2, ticks: [0, 1, 2] });
  });

  it("the highest of the votes and of the two limits, rounded up to a whole vote", () => {
    expect(votesScale([span(2.1)]).max).toBe(3);
    expect(votesScale([span(1, 3.2)]).max).toBe(4);
    expect(votesScale([span(1, 1, 5)]).max).toBe(5);
    expect(votesScale([span(4)])).toEqual({ max: 4, ticks: [0, 1, 2, 3, 4] });
  });

  it("a higher scale has few lines, all whole, ascending, within the top", () => {
    for (const top of [5, 7, 10, 11, 40, 100, 1000]) {
      const scale = votesScale([span(top)]);
      expect(scale.max).toBe(top);
      expect(scale.ticks[0]).toBe(0);
      expect(scale.ticks.length).toBeLessThanOrEqual(8);
      for (let at = 0; at < scale.ticks.length; at += 1) {
        expect(Number.isInteger(scale.ticks[at])).toBe(true);
        expect(scale.ticks[at]).toBeLessThanOrEqual(top);
        if (at > 0) expect(scale.ticks[at]).toBeGreaterThan(scale.ticks[at - 1] ?? Infinity);
      }
    }
  });
});

describe("powerScale", () => {
  const span = (watts: number | null): PowerSpan => ({ from: 0, to: 1, watts });

  it("without any figure, a scale of one with lines at 0 and 1: not 0 of anything", () => {
    expect(powerScale([], null, null)).toEqual({ max: 1, ticks: [0, 1] });
    expect(powerScale([span(null)], null, null)).toEqual({ max: 1, ticks: [0, 1] });
    expect(powerScale([span(0)], 0, 0)).toEqual({ max: 1, ticks: [0, 1] });
  });

  it.each([
    [1, 1],
    [1.5, 2],
    [2, 2],
    [3, 5],
    [5, 5],
    [6, 10],
    [100, 100],
    [101, 200],
    [120, 200],
    [201, 500],
    [1800, 2000],
    [2001, 5000],
    [5001, 10_000],
  ])("a top of %s W gives a scale to %s", (top, max) => {
    expect(powerScale([span(top)], null, null).max).toBe(max);
  });

  it("takes the start and the stop limit in, even when the power never reached them", () => {
    expect(powerScale([span(10)], 1500, null).max).toBe(2000);
    expect(powerScale([span(10)], null, 600).max).toBe(1000);
    expect(powerScale([], 1500, 500).max).toBe(2000);
  });

  it("the lines are 0, the half and the top", () => {
    expect(powerScale([span(120)], null, null)).toEqual({ max: 200, ticks: [0, 100, 200] });
  });
});

// ---------------------------------------------------------------------------------------- times in words

describe("clockText and dayClockText: the browser's time zone, the language's own form", () => {
  const at = Date.UTC(2026, 11, 25, 13, 32) / 1000; // 14:32 in Warsaw (winter time)

  it("Polish: 24 hours", () => {
    expect(clockText(at, "pl")).toBe("14:32");
    expect(clockText(at - 14 * 3600 - 32 * 60 + 5 * 60, "pl")).toBe("00:05");
  });

  it("English: 12 hours with AM/PM, two digits", () => {
    expect(clockText(at, "en")).toMatch(/^02:32\s?PM$/);
  });

  it("a tag Intl refuses is English, not an error", () => {
    expect(clockText(at, "not a language!")).toBe(clockText(at, "en"));
    expect(clockText(at, "")).toBe(clockText(at, "en"));
  });

  it("a time the same day as the reference has no day", () => {
    expect(dayClockText(at, at + 3600, "pl")).toBe("14:32");
    // 00:30 local on the 26th is the same day as noon on the 26th, though 23:30 UTC on the 25th
    expect(dayClockText(Date.UTC(2026, 11, 25, 23, 30) / 1000, NOW, "pl")).toBe("00:30");
  });

  it("another day has the weekday first", () => {
    expect(dayClockText(at, NOW, "pl")).toMatch(/^pt\.? 14:32$/);
    expect(dayClockText(at, NOW, "en")).toMatch(/^Fri 02:32\s?PM$/);
  });

  it("the day is the local one, not the UTC one", () => {
    // 23:30 UTC on the 25th is 00:30 on the 26th in Warsaw: for a reference on the 25th it is another day
    const late = Date.UTC(2026, 11, 25, 23, 30) / 1000;
    expect(dayClockText(late, Date.UTC(2026, 11, 25, 12) / 1000, "pl")).toMatch(/^sob\.? 00:30$/);
  });
});

describe("ticksOf, the marks of the time axis", () => {
  const stamp = (year: number, month: number, day: number, hour: number) => Date.UTC(year, month - 1, day, hour) / 1000;

  it("every 4th (or 6th) hour of the local clock, inside the window, ascending", () => {
    const to = stamp(2026, 12, 26, 11); // 12:00 in Warsaw
    const ticks = ticksOf(to - DAY, to, 4, "pl");
    expect(ticks.map((tick) => tick.label)).toEqual(["12:00", "16:00", "20:00", "00:00", "04:00", "08:00", "12:00"]);
    expect(ticks[0]?.at).toBe(to - DAY);
    expect(ticks[ticks.length - 1]?.at).toBe(to);
    for (let index = 1; index < ticks.length; index += 1) expect((ticks[index]?.at ?? 0) - (ticks[index - 1]?.at ?? 0)).toBe(4 * 3600);
    expect(ticksOf(to - DAY, to, 6, "pl").map((tick) => tick.label)).toEqual(["12:00", "18:00", "00:00", "06:00", "12:00"]);
  });

  it("a window that does not start on the hour starts at the next mark", () => {
    const to = stamp(2026, 12, 26, 11) + 25 * 60;
    expect(ticksOf(to - DAY, to, 4, "pl").map((tick) => tick.label)).toEqual(["16:00", "20:00", "00:00", "04:00", "08:00", "12:00"]);
    // no mark is before the window or after it
    for (const tick of ticksOf(to - DAY, to, 4, "pl")) {
      expect(tick.at).toBeGreaterThanOrEqual(to - DAY);
      expect(tick.at).toBeLessThanOrEqual(to);
    }
  });

  it("the labels say what the clock says there", () => {
    const to = stamp(2026, 12, 26, 11);
    for (const tick of ticksOf(to - DAY, to, 4, "en")) expect(tick.label).toBe(clockText(tick.at, "en"));
  });

  it("an hour that is not a divisor of the day, or of a day, still marks only whole hours", () => {
    const to = stamp(2026, 12, 26, 11);
    const ticks = ticksOf(to - DAY, to, 5, "pl");
    for (const tick of ticks) expect(Number(tick.label.slice(0, 2)) % 5).toBe(0);
  });

  it("the day of 23 hours (clocks forward on 29 March 2026): the marks keep to the clock, not to 4 hours of seconds", () => {
    // 12:00 summer time on the 29th, 24 real hours back: 11:00 winter time on the 28th
    const to = stamp(2026, 3, 29, 10);
    const ticks = ticksOf(to - DAY, to, 4, "pl");
    expect(ticks.map((tick) => tick.label)).toEqual(["12:00", "16:00", "20:00", "00:00", "04:00", "08:00", "12:00"]);
    // no mark at 02:00 or 03:00, the hour that does not exist; the step across the change is 3 real hours
    expect(ticks.map((tick) => tick.at - (to - DAY))).toEqual([3600, 5 * 3600, 9 * 3600, 13 * 3600, 16 * 3600, 20 * 3600, 24 * 3600]);
    for (const tick of ticks) expect(tick.label).not.toMatch(/^0[23]:/);
    expect(new Set(ticks.map((tick) => tick.at)).size).toBe(ticks.length);
  });

  it("the day of 25 hours (clocks back on 25 October 2026): the marks keep to the clock, none twice", () => {
    // 12:00 winter time on the 25th, 24 real hours back: 13:00 summer time on the 24th
    const to = stamp(2026, 10, 25, 11);
    const ticks = ticksOf(to - DAY, to, 4, "pl");
    expect(ticks.map((tick) => tick.label)).toEqual(["16:00", "20:00", "00:00", "04:00", "08:00", "12:00"]);
    // from midnight (summer time) to 04:00 (winter time) are 5 real hours
    expect(ticks.map((tick) => tick.at - (to - DAY))).toEqual([3 * 3600, 7 * 3600, 11 * 3600, 16 * 3600, 20 * 3600, 24 * 3600]);
    expect(new Set(ticks.map((tick) => tick.at)).size).toBe(ticks.length);
    // every mark is where the clock really said it
    for (const tick of ticks) expect(clockText(tick.at, "pl")).toBe(tick.label);
  });

  it("the clock's own words at the change: summer time skips 02:xx, winter time says 02:30 twice", () => {
    expect(clockText(stamp(2026, 3, 29, 0) + 59 * 60, "pl")).toBe("01:59");
    expect(clockText(stamp(2026, 3, 29, 1), "pl")).toBe("03:00");
    expect(clockText(stamp(2026, 10, 25, 0) + 30 * 60, "pl")).toBe("02:30");
    expect(clockText(stamp(2026, 10, 25, 1) + 30 * 60, "pl")).toBe("02:30");
    expect(clockText(stamp(2026, 10, 25, 2), "pl")).toBe("03:00");
  });

  it("the weekday and the day of a time just after a change are right", () => {
    // Sunday 29 March, 03:10 summer time, against a reference on Saturday
    const after = stamp(2026, 3, 29, 1) + 10 * 60;
    expect(dayClockText(after, stamp(2026, 3, 28, 12), "pl")).toMatch(/^niedz\.? 03:10$/);
    expect(dayClockText(after, stamp(2026, 3, 29, 10), "pl")).toBe("03:10");
  });

  it("a window of nothing, or one that is backwards, gives no mark and no loop", () => {
    expect(ticksOf(1000, 1000, 4, "pl")).toEqual([]);
    expect(ticksOf(2000, 1000, 4, "pl")).toEqual([]);
  });

  it("a longer window than a day stops at 26 hours of marks", () => {
    const to = stamp(2026, 12, 26, 11);
    expect(ticksOf(to - 10 * DAY, to, 1, "pl").length).toBeLessThanOrEqual(27);
  });
});

describe("a day of 23 and of 25 hours in the readout of the model", () => {
  it("words a moment after the clock went forward, with the skipped hour absent from every stretch", () => {
    const to = Date.UTC(2026, 2, 29, 10) / 1000;
    const model = modelOf(
      historyOf({
        from: to - DAY,
        to,
        zones: [{ id: "a", title: "A" }],
        points: [row(Date.UTC(2026, 2, 29, 0, 30) / 1000, 1, true, 1, 0, "plugin", [[0, "full"]]), row(Date.UTC(2026, 2, 29, 1, 20) / 1000, 0, false, 1, 0, "plugin", [[0, "none"]])],
        power: null,
        gaps: [],
      }),
    );
    // 00:30 UTC is 01:30 winter time; 01:20 UTC is 03:20 summer time
    const read = readoutText(readoutAt(model, Date.UTC(2026, 2, 29, 1, 0) / 1000, pl, "pl"));
    expect(read).toContain("03:00");
    expect(read).toContain("01:30–03:20");
    expect(read).not.toMatch(/\b02:\d\d/);
  });

  it("a moment of the 25-hour day says the hour that was repeated by the clock", () => {
    const to = Date.UTC(2026, 9, 25, 11) / 1000;
    const model = modelOf(
      historyOf({
        from: to - DAY,
        to,
        zones: [],
        points: [row(Date.UTC(2026, 9, 24, 23, 40) / 1000, 1, true), row(Date.UTC(2026, 9, 25, 0, 20) / 1000, 2, true), row(Date.UTC(2026, 9, 25, 1, 20) / 1000, 3, true)],
        power: null,
        gaps: [],
      }),
    );
    expect(readoutAt(model, Date.UTC(2026, 9, 25, 0, 30) / 1000, en, "en").time).toMatch(/^02:30\s?AM$/);
    expect(readoutAt(model, Date.UTC(2026, 9, 25, 1, 30) / 1000, en, "en").time).toMatch(/^02:30\s?AM$/);
    // the stretches are told apart by their words (the votes of each)
    expect(readoutAt(model, Date.UTC(2026, 9, 25, 0, 30) / 1000, en, "en").lines[0]?.text).toContain("2; the boiler");
    expect(readoutAt(model, Date.UTC(2026, 9, 25, 1, 30) / 1000, en, "en").lines[0]?.text).toContain("3; the boiler");
  });
});

describe("durationText, in both languages", () => {
  it.each<[number, string, string]>([
    [0, "under a minute", "mniej niż minutę"],
    [29, "under a minute", "mniej niż minutę"],
    [30, "1 min", "1 min"],
    [59, "1 min", "1 min"],
    [60, "1 min", "1 min"],
    [45 * 60, "45 min", "45 min"],
    [59 * 60 + 29, "59 min", "59 min"],
    [3600, "1 h", "1 godz."],
    [3600 + 60, "1 h 1 min", "1 godz. 1 min"],
    [3 * 3600 + 20 * 60, "3 h 20 min", "3 godz. 20 min"],
    [23 * 3600 + 59 * 60, "23 h 59 min", "23 godz. 59 min"],
    [DAY, "24 h", "24 godz."],
    [25 * 3600, "25 h", "25 godz."],
    [59 * 60 + 31, "1 h", "1 godz."],
  ])("%s s is \"%s\" and \"%s\"", (seconds, english, polish) => {
    expect(durationText(seconds, en, "en")).toBe(english);
    expect(durationText(seconds, pl, "pl")).toBe(polish);
  });

  it("a duration that is not known is not a number of minutes", () => {
    for (const bad of [Number.NaN, -10, -3600]) expect(durationText(bad, en, "en")).toBe("under a minute");
  });

  it("an infinite one does not crash", () => {
    expect(() => durationText(Number.POSITIVE_INFINITY, en, "en")).not.toThrow();
  });
});

describe("summaryOf", () => {
  const words = (kind: string) => `<${kind}>`;

  it("tells how long each kind lasted, the longest first", () => {
    const list: Span<string>[] = [
      { from: 0, to: 3600, kind: "none" },
      { from: 3600, to: 3600 + 7200, kind: "full" },
      { from: 10_800, to: 14_400, kind: "none" },
      { from: 14_400, to: 14_400 + 900, kind: "half" },
    ];
    expect(summaryOf(list, words, en, "en")).toBe("<none>: 2 h; <full>: 2 h; <half>: 15 min");
    expect(summaryOf(list, words, pl, "pl")).toBe("<none>: 2 godz.; <full>: 2 godz.; <half>: 15 min");
  });

  it("equal times keep the order they first came in", () => {
    const list: Span<string>[] = [
      { from: 0, to: 600, kind: "b" },
      { from: 600, to: 1200, kind: "a" },
    ];
    expect(summaryOf(list, words, en, "en")).toBe("<b>: 10 min; <a>: 10 min");
  });

  it("nothing gives nothing, and uses the words of the kinds", () => {
    expect(summaryOf([], words, en, "en")).toBe("");
    const model = modelOf(viewFor(filledRecord()));
    const said = summaryOf(model.call, (kind) => callWords(kind, en), en, "en");
    expect(said).toContain("Versatile Thermostat or another plugin decided: 3 h 20 min");
    expect(said).toContain("no data");
    expect(said).not.toMatch(/undefined|NaN|dashboard\./);
  });
});

// -------------------------------------------------------------------------------------------- words

describe("zoneWords and callWords", () => {
  it("every kind has its words in both languages, and none is the key", () => {
    const kinds: ZoneKind[] = ["none", "half", "half_uncounted", "full", "full_uncounted", "unknown", "nodata"];
    for (const kind of kinds) {
      for (const say of [en, pl]) expect(zoneWords(kind, say), kind).not.toMatch(/^dashboard\./);
    }
    const calls: CallKind[] = ["heat", "idle", "vt", "nodata"];
    for (const kind of calls) {
      for (const say of [en, pl]) expect(callWords(kind, say), kind).not.toMatch(/^dashboard\./);
    }
  });

  it("no data is said as no data, and never as 'does not ask' or 'does not call'", () => {
    expect(zoneWords("nodata", en)).toBe("no data");
    expect(zoneWords("nodata", pl)).toBe("brak danych");
    expect(zoneWords("unknown", pl)).toBe("brak danych");
    expect(callWords("nodata", pl)).toBe("brak danych");
    expect(zoneWords("none", pl)).toBe("nie prosi");
    expect(callWords("idle", pl)).toBe("wtyczka nie wzywa kotła");
  });

  it("Versatile Thermostat's stretch is worded as the plan says", () => {
    expect(callWords("vt", pl)).toBe("decydował Versatile Thermostat lub inna wtyczka");
    expect(callWords("vt", en)).toBe("Versatile Thermostat or another plugin decided");
  });

  it("an uncounted zone is not a counted one", () => {
    expect(zoneWords("full_uncounted", pl)).not.toBe(zoneWords("full", pl));
    expect(zoneWords("full_uncounted", pl)).toBe("prosi, ale się nie liczy");
    expect(zoneWords("half_uncounted", pl)).toBe("prosi o pół głosu, ale się nie liczy");
  });

  it("a kind of a later version is 'no data', not a key and not a state", () => {
    expect(zoneWords("quarter" as ZoneKind, pl)).toBe("brak danych");
    expect(zoneWords(undefined as unknown as ZoneKind, en)).toBe("no data");
  });
});

describe("knownFrom and windowOf", () => {
  const recordFrom = (offset: number) =>
    modelOf(historyOf(recordOf({ points: [row(FROM + offset, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]])] })));

  it("the record begins where anything is first known", () => {
    expect(knownFrom(recordFrom(3600))).toBe(FROM + 3600);
    const unknown = row(FROM + 100, null, null, null, null, "unknown", [[0, "unknown"], [1, "unknown"]]);
    const later = modelOf(historyOf(recordOf({ points: [unknown, row(FROM + 7200, null, null, null, null, "unknown", [[1, "none"]])] })));
    expect(knownFrom(later)).toBe(FROM + 7200);
    expect(knownFrom(modelOf(historyOf(recordOf({ points: [unknown] }))))).toBe(FROM);
  });

  it("the window is the last hours, or begins with a younger record", () => {
    expect(windowOf(recordFrom(3600), 6).from).toBe(NOW - 6 * 3600);
    expect(windowOf(recordFrom(3600), 24).from).toBe(FROM + 3600);
    expect(windowOf(recordFrom(DAY - 7200), 6).from).toBe(NOW - 7200);
  });

  it("a record of a minute still has a quarter of an hour", () => {
    expect(windowOf(recordFrom(DAY - 60), 6).from).toBe(NOW - 900);
  });

  it("every list tiles the window, and the model itself is left as it was", () => {
    const whole = modelOf(historyOf(filledRecord(true)));
    const before = JSON.stringify(whole);
    for (const hours of RANGES) {
      const part = windowOf(whole, hours);
      for (const spans of [part.votes, part.call, part.power?.spans ?? [], ...part.zones.map((zone) => zone.spans)]) {
        expect(spans[0]?.from).toBe(part.from);
        expect(spans.at(-1)?.to).toBe(whole.to);
      }
    }
    expect(JSON.stringify(whole)).toBe(before);
  });
});

describe("tickStep and the marks of a part of an hour", () => {
  it.each([[900, 6, 1 / 12], [3600, 6, 1 / 6], [3600, 4, 1 / 4], [6 * 3600, 6, 1], [6 * 3600, 4, 2], [DAY, 6, 4], [DAY, 4, 6]])(
    "%s s with at most %s marks: every %s h",
    (length, most, step) => expect(tickStep(0, length, most)).toBeCloseTo(step),
  );

  it("marks stand on the clock's own quarters", () => {
    const labels = ticksOf(FROM + 60, FROM + 3600, 1 / 4, "pl").map((tick) => tick.label);
    expect(labels).toHaveLength(4);
    expect(labels.map((label) => label.slice(-2))).toEqual(["15", "30", "45", "00"]);
  });
});

describe("readoutAt and readoutText", () => {
  const model: HistoryModel = modelOf(viewFor(filledRecord(true)));
  const at = (offset: number, say = en, language = "en") => readoutAt(model, FROM + offset, say, language);

  it("in a gap: no data for the votes, the zones and the call, and no figure of any of them", () => {
    const readout = at(16_000);
    const text = readoutText(readout);
    expect(readout.lines[0]?.text).toMatch(/^no data \(/);
    expect(readout.lines.filter((line) => ["Living room", "Bedroom"].includes(line.label ?? "")).map((line) => line.text.split(" (")[0])).toEqual(["no data", "no data"]);
    expect(text).toContain("Boiler call: no data");
    expect(text).toContain("Power: no data");
    expect(text).not.toMatch(/Votes: 0|Power: 0 W/);
  });

  it("before the first point: no data, as in a gap", () => {
    expect(at(100).lines[0]?.text).toMatch(/^no data/);
    expect(readoutText(at(100))).toContain("Power: no data");
  });

  it("with data: the votes with the limits of that time, each zone and the call, each with its stretch", () => {
    const readout = at(5000);
    expect(readout.lines[0]?.text).toMatch(/^1\.5; the boiler starts from 1 and heats while there are more than 0 \(.+–.+\)$/);
    expect(readout.lines.map((line) => line.label)).toEqual(["Votes", "Living room", "Bedroom", "Boiler call", "Power"]);
    expect(readout.lines[1]?.text).toMatch(/^has a vote \(/);
    expect(readout.lines[2]?.text).toMatch(/^half a vote \(/);
    expect(readout.lines[3]?.text).toMatch(/^the plugin calls the boiler \(/);
    expect(readout.lines[4]?.text).toMatch(/^0 W \(/);
    // the other limit, after the change
    expect(at(40_000).lines[0]?.text).toMatch(/^2; the boiler starts from 1\.5 and heats/);
  });

  it("in Polish: the decimal comma and the Polish sentences", () => {
    const readout = at(5000, pl, "pl");
    expect(readout.lines[0]?.text).toMatch(/^1,5; kocioł rusza od 1 i grzeje, dopóki jest więcej niż 0 \(/);
    expect(readout.lines[3]?.text).toMatch(/^wtyczka wzywa kocioł \(/);
    expect(readoutText(at(16_000, pl, "pl"))).toContain("Głosy: brak danych");
  });

  it("a limit that was not known is a dash, not 0", () => {
    const view = historyOf(recordOf({ points: [row(FROM + 100, 1, true, null, null, "plugin", [[0, "full"], [1, "none"]])] }));
    const text = readoutAt(modelOf(view), FROM + 500, en, "en").lines[0]?.text ?? "";
    expect(text).toMatch(/^1; the boiler starts from — and heats while there are more than —/);
  });

  it("where Versatile Thermostat decided it says so, once, and the call is not the plugin's", () => {
    const readout = at(20_000);
    const vt = en("dashboard.chart.legend.vt");
    expect(readout.lines.filter((line) => line.text === vt)).toHaveLength(1);
    expect(readoutText(readout)).toContain("Boiler call: Versatile Thermostat or another plugin decided");
    expect(readoutText(readout)).not.toContain("the plugin calls the boiler");
    expect(readoutText(at(20_000, pl, "pl"))).toContain("Wezwanie kotła: decydował Versatile Thermostat lub inna wtyczka");
    // and nothing of the sort where the plugin decided
    expect(readoutText(at(5000))).not.toContain(vt);
  });

  it("votes the plugin did not know are no data, with its limit not shown as 0", () => {
    const readout = at(20_000);
    expect(readout.lines[0]?.text).toMatch(/^no data/);
    expect(readoutText(readout)).toContain("no data (");
    expect(readout.lines.filter((line) => ["Living room", "Bedroom"].includes(line.label ?? "")).map((line) => line.text.split(" (")[0])).toEqual(["no data", "no data"]);
  });

  it("power: its watts, or no data", () => {
    expect(at(40_000).lines.at(-1)?.text).toMatch(/^1800 W/);
    expect(at(40_000, pl, "pl").lines.at(-1)?.text).toMatch(/^1800 W/);
    expect(readoutAt(modelOf(viewFor(filledRecord(false))), FROM + 5000, en, "en").lines.some((line) => line.label === "Power")).toBe(false);
  });

  it("a stretch that ends on another day names both days; one within a day does not name its end's", () => {
    const view = historyOf(recordOf({ points: [row(NOW - 23 * 3600, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]])] }));
    const start = dayClockText(NOW - 23 * 3600, NOW, "pl");
    const long = readoutAt(modelOf(view), NOW, pl, "pl").lines[1]?.text ?? "";
    expect(long).toBe(`ma głos (${start}–${dayClockText(NOW, FROM, "pl")})`);
    expect(long).toMatch(/\(pt\. \d\d:\d\d–sob\. \d\d:\d\d\)$/);
    const today = historyOf(recordOf({ points: [row(NOW - 3600, 1, true, 1, 0, "plugin", [[0, "full"], [1, "none"]])] }));
    expect(readoutAt(modelOf(today), NOW, pl, "pl").lines[1]?.text).toBe(`ma głos (${clockText(NOW - 3600, "pl")}–${clockText(NOW, "pl")})`);
  });

  it("a time outside the window is the nearest edge", () => {
    expect(readoutAt(model, FROM - 5000, en, "en")).toEqual(readoutAt(model, FROM, en, "en"));
    expect(readoutAt(model, NOW + 5000, en, "en")).toEqual(readoutAt(model, NOW, en, "en"));
  });

  it("a time that is not a number does not crash and says nothing false", () => {
    expect(() => readoutAt(model, Number.NaN, en, "en")).not.toThrow();
    expect(() => readoutAt(model, Number.POSITIVE_INFINITY, en, "en")).not.toThrow();
  });

  it("the time heads the readout; another day than the end of the window carries its weekday", () => {
    expect(at(0).time).toMatch(/^(Fri|Sat) /);
    expect(at(DAY).time).toBe(clockText(NOW, "en"));
    expect(readoutText(at(5000)).startsWith(at(5000).time + ". ")).toBe(true);
  });

  it("a zone's name stands apart from the sentence: markup stays text and a placeholder is not filled in", () => {
    const title = `<b>{state}</b> & {range}`;
    const view = historyOf(recordOf({ zones: [{ id: "a", title }], points: [row(FROM + 100, 1, true, 1, 0, "plugin", [[0, "full"]])] }));
    const readout = readoutAt(modelOf(view), FROM + 500, en, "en");
    const line = readout.lines[1];
    expect(line?.label).toBe(title);
    expect(line?.text).toMatch(/^has a vote \(/);
    expect(line?.text).not.toContain("<b>");
    expect(readoutText(readout)).toContain(`${title}: has a vote`);
  });

  it("no raw key, placeholder or value in any words, in either language", () => {
    for (const offset of [100, 5000, 12_000, 16_000, 20_000, 40_000, DAY]) {
      for (const [say, language] of [[en, "en"], [pl, "pl"]] as const) {
        const text = readoutText(readoutAt(model, FROM + offset, say, language));
        expect(text).not.toMatch(/\{\w+\}|dashboard\.|undefined|NaN|null|\[object/);
      }
    }
  });
});

// ------------------------------------------------------------------------------- how it is asked

/** Just enough of a Lit element for the controller. */
class FakeElement {
  hass: FakeHass | undefined;
  updates = 0;
  readonly controllers: ReactiveController[] = [];
  readonly updateComplete = Promise.resolve(true);
  constructor(hass: FakeHass | undefined) {
    this.hass = hass;
  }
  addController(controller: ReactiveController): void {
    this.controllers.push(controller);
  }
  removeController(controller: ReactiveController): void {
    this.controllers.splice(this.controllers.indexOf(controller), 1);
  }
  requestUpdate(): void {
    this.updates += 1;
  }
}

/** A plugin whose answer a test sets and whose questions it counts. */
class Plugin {
  asked: Record<string, unknown>[] = [];
  next: () => unknown = () => filledRecord();
  readonly hass: FakeHass;
  constructor() {
    this.hass = createFakeHass();
    this.hass.setWebSocketHandler((message) => {
      this.asked.push({ ...message });
      return this.next();
    });
  }
}

async function settle(): Promise<void> {
  for (let index = 0; index < 20; index += 1) await Promise.resolve();
}

/** The few parts of `document` the controller uses: the page's visibility and its listeners. */
class FakeDocument {
  visibilityState: "visible" | "hidden" = "visible";
  private readonly listeners = new Map<string, Set<() => void>>();
  addEventListener(type: string, listener: () => void): void {
    const set = this.listeners.get(type) ?? new Set<() => void>();
    set.add(listener);
    this.listeners.set(type, set);
  }
  removeEventListener(type: string, listener: () => void): void {
    this.listeners.get(type)?.delete(listener);
  }
  count(type: string): number {
    return this.listeners.get(type)?.size ?? 0;
  }
  become(state: "visible" | "hidden"): void {
    this.visibilityState = state;
    for (const listener of [...(this.listeners.get("visibilitychange") ?? [])]) listener();
  }
}

describe("HistoryPoll", () => {
  let plugin: Plugin;
  let element: FakeElement;
  let poll: HistoryPoll;
  let page: FakeDocument;

  function made(withHass = true): void {
    plugin = new Plugin();
    element = new FakeElement(withHass ? plugin.hass : undefined);
    poll = new HistoryPoll(element as never);
  }
  function connected(withHass = true): void {
    made(withHass);
    poll.hostConnected();
  }
  /** Connected while the plugin answers as `next` says from the very first question. */
  function connectedWith(next: () => unknown): void {
    made();
    plugin.next = next;
    poll.hostConnected();
  }

  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-26T12:00:00Z"));
    page = new FakeDocument();
    vi.stubGlobal("document", page);
    made();
  });

  afterEach(() => {
    poll.hostDisconnected();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  /** A command whose answers a test releases one by one. */
  function held() {
    const waiting: { resolve: (value: unknown) => void; reject: (error: unknown) => void }[] = [];
    plugin.next = () =>
      new Promise((resolve, reject) => {
        waiting.push({ resolve, reject });
      });
    return waiting;
  }

  it("the command's name and the 5 minutes are the plan's", () => {
    expect(HISTORY_COMMAND).toBe(COMMAND);
    expect(HISTORY_REFRESH_MS).toBe(300_000);
  });

  it("is registered with its host and shows nothing before the first answer", () => {
    connected(false);
    expect(element.controllers).toContain(poll);
    expect(poll.shown).toEqual({ kind: "loading" });
  });

  it("asks once, when the page opens, with the command and nothing else", async () => {
    connected();
    await settle();
    expect(plugin.asked).toEqual([{ type: COMMAND }]);
    expect(poll.shown.kind).toBe("view");
    expect(poll.shown).toMatchObject({ kind: "view", failed: false });
    expect(element.updates).toBeGreaterThan(0);
  });

  it("the record shown is the record read", async () => {
    connected();
    await settle();
    expect(poll.shown).toMatchObject({ view: { from: FROM, to: NOW, points: expect.any(Array) } });
    if (poll.shown.kind === "view") expect(poll.shown.view).toEqual(historyOf(filledRecord()));
  });

  it("does not ask before it has Home Assistant's state, then asks once when it has it", async () => {
    connected(false);
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS - 1);
    expect(poll.shown).toEqual({ kind: "loading" });
    expect(plugin.asked).toHaveLength(0);
    element.hass = plugin.hass;
    poll.hostUpdate();
    poll.hostUpdate();
    poll.hostUpdate();
    await settle();
    expect(plugin.asked).toHaveLength(1);
    expect(poll.shown.kind).toBe("view");
  });

  it("asks again every 5 minutes, not before", async () => {
    connected();
    await settle();
    expect(plugin.asked).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS - 1);
    expect(plugin.asked).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(plugin.asked).toHaveLength(2);
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS * 10);
    expect(plugin.asked).toHaveLength(12);
  });

  it("asks nothing at a change of Home Assistant's state, however often", async () => {
    connected();
    await settle();
    for (let index = 0; index < 20; index += 1) {
      element.hass = createFakeHass();
      poll.hostUpdate();
    }
    await settle();
    expect(plugin.asked).toHaveLength(1);
  });

  it("does not ask at a tick without Home Assistant's state", async () => {
    connected();
    await settle();
    element.hass = undefined;
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS * 2);
    expect(plugin.asked).toHaveLength(1);
  });

  it("shows what the plugin answers next", async () => {
    connected();
    await settle();
    plugin.next = () => recordOf();
    await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS);
    expect(poll.shown).toMatchObject({ kind: "view", failed: false, view: { points: [] } });
  });

  it("never rejects, whatever the plugin does", async () => {
    connected();
    plugin.next = () => {
      throw new Error("boom");
    };
    await expect(poll.ask()).resolves.toBeUndefined();
    plugin.next = () => Promise.reject(new Error("boom"));
    await expect(poll.ask()).resolves.toBeUndefined();
    plugin.next = () => {
      throw undefined;
    };
    await expect(poll.ask()).resolves.toBeUndefined();
  });

  describe("no doubled reads, nothing left running", () => {
    it("connecting twice without a removal in between keeps one timer and one first read", async () => {
      connected();
      poll.hostConnected();
      poll.hostConnected();
      await settle();
      expect(vi.getTimerCount()).toBe(1);
      expect(plugin.asked).toHaveLength(1);
      await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS);
      expect(plugin.asked).toHaveLength(2);
    });

    it("removed: no timer, no listener, no more questions, however long it waits", async () => {
      connected();
      await settle();
      expect(vi.getTimerCount()).toBe(1);
      expect(page.count("visibilitychange")).toBe(1);
      poll.hostDisconnected();
      expect(vi.getTimerCount()).toBe(0);
      expect(page.count("visibilitychange")).toBe(0);
      await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS * 12);
      expect(plugin.asked).toHaveLength(1);
      await poll.ask();
      poll.hostUpdate();
      poll.begin();
      await settle();
      expect(plugin.asked).toHaveLength(1);
    });

    it("removed and put back: one timer, one new first read, the rhythm goes on from there", async () => {
      connected();
      await settle();
      poll.hostDisconnected();
      await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS * 3);
      poll.hostConnected();
      await settle();
      expect(vi.getTimerCount()).toBe(1);
      expect(page.count("visibilitychange")).toBe(1);
      expect(plugin.asked).toHaveLength(2);
      await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS);
      expect(plugin.asked).toHaveLength(3);
    });

    it("removed and put back several times: never more than one rhythm, one read and one listener", async () => {
      connected();
      for (let index = 0; index < 5; index += 1) {
        poll.hostDisconnected();
        poll.hostConnected();
        expect(vi.getTimerCount()).toBe(2); // the rhythm, and the give-up of the one read in flight
        expect(page.count("visibilitychange")).toBe(1);
      }
      await settle();
      expect(plugin.asked).toHaveLength(6);
    });

    it("an answer that arrives after the removal is dropped: nothing is drawn", async () => {
      made();
      const waiting = held();
      poll.hostConnected();
      await settle();
      expect(waiting).toHaveLength(1);
      poll.hostDisconnected();
      const updates = element.updates;
      waiting[0]?.resolve(filledRecord());
      await settle();
      expect(poll.shown).toEqual({ kind: "loading" });
      expect(element.updates).toBe(updates);
    });

    it("a failure that arrives after the removal is dropped too", async () => {
      made();
      const waiting = held();
      poll.hostConnected();
      await settle();
      poll.hostDisconnected();
      const updates = element.updates;
      waiting[0]?.reject({ code: "not_running" });
      await settle();
      expect(poll.shown).toEqual({ kind: "loading" });
      expect(element.updates).toBe(updates);
    });

    it("an answer of the first connection does not show after the page was put back; the new one does", async () => {
      made();
      const waiting = held();
      poll.hostConnected();
      await settle();
      poll.hostDisconnected();
      poll.hostConnected();
      await settle();
      expect(waiting).toHaveLength(2);
      waiting[1]?.resolve(recordOf());
      await settle();
      waiting[0]?.resolve(filledRecord());
      await settle();
      expect(poll.shown).toMatchObject({ kind: "view", view: { points: [] } });
    });
  });

  describe("the page becomes visible again", () => {
    it("after 5 minutes without a good answer: asks at once", async () => {
      connected();
      await settle();
      expect(plugin.asked).toHaveLength(1);
      // the browser paused the timers of a hidden page: no tick came
      vi.setSystemTime(new Date(Date.now() + HISTORY_REFRESH_MS + 1));
      page.become("visible");
      await settle();
      expect(plugin.asked).toHaveLength(2);
    });

    it("sooner than that: nothing", async () => {
      connected();
      await settle();
      vi.setSystemTime(new Date(Date.now() + HISTORY_REFRESH_MS - 1000));
      page.become("visible");
      await settle();
      expect(plugin.asked).toHaveLength(1);
    });

    it("hidden: nothing, however long", async () => {
      connected();
      await settle();
      vi.setSystemTime(new Date(Date.now() + HISTORY_REFRESH_MS * 5));
      page.become("hidden");
      await settle();
      expect(plugin.asked).toHaveLength(1);
    });

    it("with no good answer yet: asks", async () => {
      connectedWith(() => {
        throw new Error("down");
      });
      await settle();
      expect(poll.shown.kind).toBe("unreadable");
      page.become("visible");
      await settle();
      expect(plugin.asked).toHaveLength(2);
    });

    it("after the removal it does not ask", async () => {
      connected();
      await settle();
      poll.hostDisconnected();
      vi.setSystemTime(new Date(Date.now() + HISTORY_REFRESH_MS * 5));
      page.become("visible");
      await settle();
      expect(plugin.asked).toHaveLength(1);
    });
  });

  describe("the plugin not running", () => {
    it.each<[string, unknown]>([
      ["a code not_running", { code: "not_running", message: "x" }],
      ["a code unknown_command", { code: "unknown_command", message: "x" }],
      ["the result around it", { error: { code: "not_running" } }],
      ["a bare code", "not_running"],
      ["a bare unknown_command", "unknown_command"],
    ])("%s", async (_label, error) => {
      connected();
      plugin.next = () => {
        throw error;
      };
      await poll.ask();
      expect(poll.shown).toEqual({ kind: "not_running" });
    });

    it.each<[string, unknown]>([
      ["another code", { code: "home_assistant_error" }],
      ["a numeric code", { code: 500 }],
      ["an Error", new Error("socket closed")],
      ["null", null],
      ["a text that is not a code of ours", "timeout"],
      ["undefined", undefined],
    ])("%s is a failure, not 'not running'", async (_label, error) => {
      connectedWith(() => {
        throw error;
      });
      await settle();
      expect(poll.shown).toEqual({ kind: "unreadable" });
    });

    it("after a good record: not running at once, the old record is not kept", async () => {
      connected();
      await settle();
      plugin.next = () => {
        throw { code: "not_running" };
      };
      await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS);
      expect(poll.shown).toEqual({ kind: "not_running" });
      // a plain failure after that is not the old record
      plugin.next = () => {
        throw new Error("network");
      };
      await poll.ask();
      expect(poll.shown).toEqual({ kind: "unreadable" });
    });

    it("comes back to the record when the plugin runs again", async () => {
      connected();
      plugin.next = () => {
        throw { code: "not_running" };
      };
      await poll.ask();
      plugin.next = () => filledRecord();
      await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS);
      expect(poll.shown).toMatchObject({ kind: "view", failed: false });
    });
  });

  describe("a failed refresh keeps the last record", () => {
    it("with no record before: cannot be read", async () => {
      connectedWith(() => {
        throw new Error("connection lost");
      });
      await settle();
      expect(poll.shown).toEqual({ kind: "unreadable" });
    });

    it("with a record before: the same record, marked as not refreshed, for as long as it fails", async () => {
      connected();
      await settle();
      const good = poll.shown;
      expect(good).toMatchObject({ kind: "view", failed: false });
      plugin.next = () => {
        throw new Error("connection lost");
      };
      for (let index = 0; index < 13; index += 1) {
        await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS);
        expect(poll.shown).toMatchObject({ kind: "view", failed: true });
        if (poll.shown.kind === "view" && good.kind === "view") expect(poll.shown.view).toBe(good.view);
      }
    });

    it("the next good record takes its place and the mark goes", async () => {
      connected();
      await settle();
      plugin.next = () => {
        throw new Error("connection lost");
      };
      await poll.ask();
      expect(poll.shown).toMatchObject({ failed: true });
      plugin.next = () => recordOf();
      await poll.ask();
      expect(poll.shown).toMatchObject({ kind: "view", failed: false, view: { points: [] } });
    });

    it.each<[string, () => unknown]>([
      ["null", () => null],
      ["a text", () => "heat"],
      ["a list", () => []],
      ["points out of order", () => recordOf({ points: [row(AT.second, 1, true), row(AT.first, 1, true)] })],
      ["a zone change for a zone that is not there", () => recordOf({ points: [row(AT.first, 1, true, 1, 0, "plugin", [[5, "full"]])] })],
      ["a time that is NaN", () => recordOf({ from: Number.NaN })],
      ["no power part", () => {
        const answer = recordOf();
        delete answer["power"];
        return answer;
      }],
    ])("an answer that is %s is a failed refresh, never drawn", async (_label, answer) => {
      connectedWith(answer);
      await settle();
      expect(poll.shown).toEqual({ kind: "unreadable" });
      plugin.next = () => filledRecord();
      await poll.ask();
      const good = poll.shown;
      plugin.next = answer;
      await poll.ask();
      expect(poll.shown).toMatchObject({ kind: "view", failed: true });
      if (poll.shown.kind === "view" && good.kind === "view") expect(poll.shown.view).toBe(good.view);
    });

  });

  describe("answers that arrive out of order", () => {
    it("drops an answer overtaken by a newer one", async () => {
      connected();
      const waiting = held();
      const first = poll.ask();
      const second = poll.ask();
      waiting[1]?.resolve(recordOf());
      await second;
      expect(poll.shown).toMatchObject({ kind: "view", view: { points: [] } });
      waiting[0]?.resolve(filledRecord());
      await first;
      expect(poll.shown).toMatchObject({ kind: "view", view: { points: [] } });
    });

    it("drops a failure and a 'not running' overtaken by a newer answer", async () => {
      connected();
      const waiting = held();
      const first = poll.ask();
      const second = poll.ask();
      const third = poll.ask();
      waiting[2]?.resolve(filledRecord());
      await third;
      waiting[0]?.reject(new Error("late"));
      waiting[1]?.reject({ code: "not_running" });
      await first;
      await second;
      expect(poll.shown).toMatchObject({ kind: "view", failed: false });
    });

    it("takes the newer answer when it arrives after the older one", async () => {
      connected();
      const waiting = held();
      const first = poll.ask();
      const second = poll.ask();
      waiting[0]?.resolve(filledRecord());
      await first;
      waiting[1]?.resolve(recordOf());
      await second;
      expect(poll.shown).toMatchObject({ kind: "view", view: { points: [] } });
    });
  });

  describe("an answer that never comes: given up after 60 seconds", () => {
    const GIVE_UP = 60_000;

    it("with no record before: 'loading' for 60 seconds, then 'cannot be read'; a later answer is shown", async () => {
      made();
      const waiting = held();
      poll.hostConnected();
      await settle();
      await vi.advanceTimersByTimeAsync(GIVE_UP - 1);
      expect(poll.shown).toEqual({ kind: "loading" });
      await vi.advanceTimersByTimeAsync(1);
      expect(poll.shown).toEqual({ kind: "unreadable" });
      // the next ask, 5 minutes after the first, is a new request, and its answer is shown
      await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS - GIVE_UP);
      expect(waiting).toHaveLength(2);
      waiting[1]?.resolve(recordOf());
      await settle();
      expect(poll.shown).toMatchObject({ kind: "view", failed: false });
    });

    it("with a record before: it stays, marked as not refreshed, once the request is given up (not before)", async () => {
      connected();
      await settle();
      const good = poll.shown;
      held();
      await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS);
      await vi.advanceTimersByTimeAsync(GIVE_UP - 1);
      expect(poll.shown).toMatchObject({ kind: "view", failed: false });
      await vi.advanceTimersByTimeAsync(1);
      expect(poll.shown).toMatchObject({ kind: "view", failed: true });
      if (poll.shown.kind === "view" && good.kind === "view") expect(poll.shown.view).toBe(good.view);
    });

    it("an answer that comes in time is not given up on, and nothing is left to give up", async () => {
      connected();
      await settle();
      expect(vi.getTimerCount()).toBe(1); // only the five-minute timer
      const waiting = held();
      await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS);
      waiting[0]?.resolve(recordOf());
      await settle();
      expect(poll.shown).toMatchObject({ kind: "view", failed: false });
      expect(vi.getTimerCount()).toBe(1);
      await vi.advanceTimersByTimeAsync(GIVE_UP * 2);
      expect(poll.shown).toMatchObject({ kind: "view", failed: false });
    });

    it("a failure that comes in time is a failure at once, and leaves no timer behind", async () => {
      connectedWith(() => {
        throw new Error("down");
      });
      await settle();
      expect(poll.shown).toEqual({ kind: "unreadable" });
      expect(vi.getTimerCount()).toBe(1);
    });

    it("a request given up on, whose answer comes late, does not bring the page back to an older state", async () => {
      connected();
      await settle();
      const waiting = held();
      await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS + GIVE_UP);
      expect(poll.shown).toMatchObject({ failed: true });
      await vi.advanceTimersByTimeAsync(HISTORY_REFRESH_MS - GIVE_UP);
      // a newer request is out; the older one answers after it
      expect(waiting).toHaveLength(2);
      waiting[1]?.resolve(recordOf());
      await settle();
      expect(poll.shown).toMatchObject({ kind: "view", failed: false, view: { points: [] } });
      waiting[0]?.resolve(filledRecord());
      await settle();
      expect(poll.shown).toMatchObject({ kind: "view", failed: false, view: { points: [] } });
    });

    it("a page removed while a request is out: no timer is left running", async () => {
      made();
      held();
      poll.hostConnected();
      await settle();
      poll.hostDisconnected();
      expect(vi.getTimerCount()).toBe(0);
      await vi.advanceTimersByTimeAsync(GIVE_UP * 3);
      expect(poll.shown).toEqual({ kind: "loading" });
    });

    it("the plugin not running is still 'not running' at once, with no wait", async () => {
      connectedWith(() => {
        throw { code: "not_running" };
      });
      await settle();
      expect(poll.shown).toEqual({ kind: "not_running" });
    });
  });
});

// -------------------------------------------------------------------------------------- shared words

describe("what the model's words use of the shared helpers", () => {
  it("numbers come in the language's own form, with no minus sign before a zero", () => {
    expect(formatted(1.5, "pl", 2)).toBe("1,5");
    expect(formatted(1.5, "en", 2)).toBe("1.5");
    expect(formatted(-0.001, "pl", 2)).toBe("0");
    expect(formatted(1234.5, "pl", 1)).toBe("1234,5");
  });
});
