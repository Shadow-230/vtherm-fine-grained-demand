// What the widgets make of the command's answer: it is read whole, and an answer that is not whole, or
// not an answer, is refused instead of drawn as a guess. A figure that is not finite is not known, and
// only an explicit value changes what a zone may do or what the call has done.
import { describe, expect, it } from "vitest";
import { IncompleteAnswer, viewOf, zoneCounts } from "../src/answer";
import { answer, bedroom, living, study, type Raw } from "./made-answers";

const NON_FINITE = [Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY];
const FIGURES = ["demand", "temperature", "setpoint", "shortfall", "fill", "asked_w", "power_w", "own_limit", "own_limit_w", "to_end", "end_w"] as const;

const first = (patch: Raw) => viewOf(answer({ zones: [living(patch)] })).zones[0];
const houseOf = (house: unknown) => viewOf(answer({ house })).house;

describe("viewOf, a whole answer", () => {
  it("is read as the plugin sent it", () => {
    const view = viewOf(answer({ zones: [living(), bedroom(), study()] }));
    expect(view).toMatchObject({ answer: "heat", reason: "together", control: "active", unit: "°C", others: ["entry-garage"], issues: [] });
    expect(view.house).toEqual({ shortage_fill: 1.2, asked_w: 240, threshold_w: 800, hysteresis_w: 50, end_w: null, ran: false });
    expect(view.zones[0]).toEqual({
      id: "entry-living",
      title: "Living room",
      state: "asks",
      role: "calls",
      way: "temperature",
      blocked: null,
      problem: null,
      may_call: true,
      member: "caller",
      demand: 0,
      temperature: 19.3,
      setpoint: 20.5,
      shortfall: 1.2,
      fill: 1.2,
      asked_w: null,
      power_w: 1000,
      own_limit: 1,
      own_limit_w: null,
      holds: true,
      to_end: 0.4,
      end_w: null,
    });
    expect(view.zones[1]).toMatchObject({ way: "percent", member: null, holds: false, demand: 24, fill: null, asked_w: 240, power_w: 1000, own_limit: null, own_limit_w: 600 });
    expect(view.zones[2]).toMatchObject({ state: null, role: "unreadable", blocked: "stale", problem: "stale", fill: null, asked_w: null, power_w: null });
  });

  it("carries no limits and nothing else it was sent besides", () => {
    const view = viewOf({ ...answer(), limits: { call_on: 1 } });
    expect(Object.keys(view).sort()).toEqual(["answer", "control", "house", "issues", "others", "reason", "unit", "zones"]);
    const row = first({ rule: "demand", alone: true, waiting_min: 3 }) as unknown as Raw;
    for (const key of ["rule", "alone", "waiting_min"]) expect(key in row, key).toBe(false);
    const house = houseOf({ shortage_fill: 1, asked_w: 2, threshold_w: 800, hysteresis_w: 50, end_w: 750, ran: true, fill: 2, power_w: 3 });
    expect(Object.keys(house as object).sort()).toEqual(["asked_w", "end_w", "hysteresis_w", "ran", "shortage_fill", "threshold_w"]);
  });

  it("takes house null (the check failed) as it is", () => {
    expect(houseOf(null)).toBeNull();
  });

  it("keeps the unit the answer names", () => {
    expect(viewOf(answer({ unit: "°F" })).unit).toBe("°F");
  });

  it("names a zone without a name by its id", () => {
    for (const title of ["", "   "]) expect(first({ title })?.title).toBe("entry-living");
  });
});

describe("viewOf, an answer that is not an answer", () => {
  it.each([
    ["null", null],
    ["undefined", undefined],
    ["a text", "heat"],
    ["a number", 42],
    ["true", true],
    ["a list", []],
    ["a list of answers", [answer()]],
    ["an empty object", {}],
  ])("refuses %s", (_label, value) => {
    expect(() => viewOf(value)).toThrow(IncompleteAnswer);
  });

  it("names the part that is wrong", () => {
    const short = answer();
    delete short["house"];
    expect(() => viewOf(short)).toThrow(/house/);
  });

  const KEYS = ["answer", "reason", "control", "unit", "zones", "others", "issues", "house"] as const;

  it.each(KEYS)("refuses an answer without %s", (key) => {
    const short = answer();
    delete short[key];
    expect(() => viewOf(short)).toThrow(IncompleteAnswer);
  });

  it.each(KEYS)("refuses an answer with %s undefined", (key) => {
    expect(() => viewOf(answer({ [key]: undefined }))).toThrow(IncompleteAnswer);
  });

  it.each<[string, unknown]>([
    ["answer", 1],
    ["answer", null],
    ["answer", ["heat"]],
    ["reason", 5],
    ["reason", null],
    ["control", 5],
    ["control", null],
    ["control", { state: "active" }],
    ["unit", 5],
    ["unit", null],
    ["zones", "none"],
    ["zones", null],
    ["zones", {}],
    ["others", "entry-garage"],
    ["others", null],
    ["others", {}],
    ["issues", "none"],
    ["issues", null],
    ["issues", {}],
    ["house", "none"],
    ["house", 3],
    ["house", []],
  ])("refuses %s as %j", (key, value) => {
    expect(() => viewOf(answer({ [key]: value }))).toThrow(IncompleteAnswer);
  });

  it.each(["maybe", "HEAT", "", "heating", "no_heat", "evaluation_failed"])("refuses the answer code %j", (code) => {
    expect(() => viewOf(answer({ answer: code }))).toThrow(IncompleteAnswer);
  });

  it.each(["heat", "idle", "defer"])("takes the answer code %s", (code) => {
    expect(viewOf(answer({ answer: code })).answer).toBe(code);
  });
});

describe("viewOf, a zone that is not whole", () => {
  it.each(["id", "title"])("refuses a zone without %s", (key) => {
    const row = living();
    delete row[key];
    expect(() => viewOf(answer({ zones: [row] }))).toThrow(IncompleteAnswer);
  });

  it.each<[string, unknown]>([
    ["id", 7],
    ["id", null],
    ["title", 7],
    ["title", null],
    ["title", ["Living room"]],
  ])("refuses a zone whose %s is %j", (key, value) => {
    expect(() => first({ [key]: value })).toThrow(IncompleteAnswer);
  });

  it.each<[string, unknown]>([
    ["a text", "Living room"],
    ["null", null],
    ["a number", 3],
    ["a list", []],
  ])("refuses a zone that is %s", (_label, value) => {
    expect(() => viewOf(answer({ zones: [value] }))).toThrow(IncompleteAnswer);
  });

  it.each(["none", "asks", "skipped"])("takes the state %s", (state) => {
    expect(first({ state })?.state).toBe(state);
  });

  it.each<[unknown]>([["full"], ["partial"], ["asking_hard"], [1], [null]])("does not take the state %j as a request", (state) => {
    expect(first({ state })?.state).toBeNull();
  });

  it("does not take a figure of a wrong type as a figure", () => {
    for (const bad of ["1", "", true, [1], {}, null, undefined]) {
      const row = first(Object.fromEntries(FIGURES.map((name) => [name, bad])));
      for (const name of FIGURES) expect(row?.[name], `${name} ${String(bad)}`).toBeNull();
    }
  });

  it.each(NON_FINITE)("a zone's figure %s is not known", (bad) => {
    const row = first(Object.fromEntries(FIGURES.map((name) => [name, bad])));
    for (const name of FIGURES) expect(row?.[name], name).toBeNull();
  });

  it("keeps a figure of zero and one below zero", () => {
    expect(first({ fill: 0, asked_w: 0, shortfall: -0.4, to_end: 0 })).toMatchObject({ fill: 0, asked_w: 0, shortfall: -0.4, to_end: 0 });
  });

  it("takes a way only when it is one of the two: nobody has chosen it otherwise", () => {
    expect(first({ way: "temperature" })?.way).toBe("temperature");
    expect(first({ way: "percent" })?.way).toBe("percent");
    for (const way of [null, undefined, "", "power", "Percent", 1]) expect(first({ way, role: "no_way" })?.way, String(way)).toBeNull();
    expect(first({ way: null, role: "no_way" })?.role).toBe("no_way");
  });

  it("takes a member only when it is one of the two", () => {
    expect(first({ member: "caller" })?.member).toBe("caller");
    expect(first({ member: "joined" })?.member).toBe("joined");
    for (const member of [null, undefined, true, "", "Caller", 1]) expect(first({ member })?.member, String(member)).toBeNull();
  });

  it("lets a zone call alone unless the answer says `false`", () => {
    expect(first({ may_call: false })?.may_call).toBe(false);
    for (const may_call of [true, null, undefined, 0, "", "false"]) expect(first({ may_call })?.may_call, String(may_call)).toBe(true);
  });

  it("holds the call only where the answer says `true`", () => {
    expect(first({ holds: true })?.holds).toBe(true);
    for (const holds of [false, null, undefined, 1, "true", {}]) expect(first({ holds })?.holds, String(holds)).toBe(false);
  });
});

describe("viewOf, the house", () => {
  const UNKNOWN = { shortage_fill: null, asked_w: null, threshold_w: null, hysteresis_w: null, end_w: null };

  it.each(NON_FINITE)("sums, a threshold or an end of %s are not known", (bad) => {
    expect(houseOf({ shortage_fill: bad, asked_w: bad, threshold_w: bad, hysteresis_w: bad, end_w: bad, ran: true })).toEqual({ ...UNKNOWN, ran: true });
  });

  it("sums, a threshold or an end that are a text, or missing, are not known", () => {
    expect(houseOf({ shortage_fill: "1", asked_w: "100", threshold_w: "800", hysteresis_w: "50", end_w: "750", ran: false })).toEqual({ ...UNKNOWN, ran: false });
    expect(houseOf({})).toEqual({ ...UNKNOWN, ran: false });
  });

  it("a sum, a hysteresis or an end of nothing is 0, a threshold of nothing is none", () => {
    const zeros = { shortage_fill: 0, asked_w: 0, threshold_w: 800, hysteresis_w: 0, end_w: 0, ran: true };
    expect(houseOf(zeros)).toEqual(zeros);
    for (const threshold_w of [0, -1]) expect(houseOf({ asked_w: 100, threshold_w })?.threshold_w, String(threshold_w)).toBeNull();
  });

  it("the boiler has run only where the answer says `true`", () => {
    expect(houseOf({ shortage_fill: 1, ran: true })?.ran).toBe(true);
    for (const ran of [false, null, undefined, 1, "true", [], {}]) expect(houseOf({ shortage_fill: 1, ran })?.ran, String(ran)).toBe(false);
  });
});

describe("zoneCounts, whether a zone counts now", () => {
  const counts = (patch: Raw): boolean => zoneCounts(first({ member: null, holds: false, role: "adds", ...patch })!);

  it("an open zone that adds something: a part of the start, or watts, each by its own way", () => {
    expect(counts({ fill: 0.1 })).toBe(true);
    expect(counts({ way: "percent", fill: null, asked_w: 1 })).toBe(true);
    // the other way's figure does not count for it
    expect(counts({ fill: null, asked_w: 500 })).toBe(false);
    expect(counts({ way: "percent", fill: 1, asked_w: null })).toBe(false);
  });

  it("nothing added, or not known, does not count", () => {
    for (const fill of [0, null]) expect(counts({ fill }), String(fill)).toBe(false);
    for (const asked_w of [0, null]) expect(counts({ way: "percent", fill: null, asked_w }), String(asked_w)).toBe(false);
  });

  it("a zone that is closed or cannot be judged does not count, however much it asks for", () => {
    for (const role of ["closed", "head_off", "held_open", "opening_unknown", "no_power", "unreadable", "warm"]) {
      expect(counts({ role, fill: 2 }), role).toBe(false);
      expect(counts({ role, way: "percent", fill: null, asked_w: 900 }), role).toBe(false);
    }
  });

  it("a zone of the running call counts, whatever it asks for now", () => {
    expect(counts({ role: "calls", fill: 0 })).toBe(true);
    for (const member of ["caller", "joined"]) expect(counts({ member, role: "warm", fill: 0 }), member).toBe(true);
  });
});

describe("viewOf, a code this page does not know", () => {
  it("keeps an unknown reason, control, role, blocked and problem as they are", () => {
    const view = viewOf(
      answer({
        reason: "from_the_future",
        control: "newly_added",
        zones: [living({ role: "newrole", blocked: "newblock", problem: "newproblem" })],
      }),
    );
    expect(view.reason).toBe("from_the_future");
    expect(view.control).toBe("newly_added");
    expect(view.zones[0]).toMatchObject({ role: "newrole", blocked: "newblock", problem: "newproblem" });
  });

  it("keeps a repair whose key it cannot read, as a repair", () => {
    const view = viewOf(answer({ issues: [{ id: 3, key: 4, placeholders: "x" }] }));
    expect(view.issues).toEqual([{ id: "", key: "", placeholders: {} }]);
  });

  it("drops a repair's placeholder of a type it cannot show", () => {
    const issues = [{ id: "a", key: "zone_stale", placeholders: { zone: "Study", n: 3, bad: Number.NaN, obj: {}, none: null } }];
    expect(viewOf(answer({ issues })).issues[0]?.placeholders).toEqual({ zone: "Study", n: 3 });
  });
});
