// What the widgets make of the command's answer (plan H §6.1, §6.3 and §15.2): the shared answers are
// read whole, and an answer that is not whole, or not an answer, is refused instead of drawn as a guess.
import { describe, expect, it } from "vitest";
import { IncompleteAnswer, viewOf } from "../src/answer";
import { answerOf, FIXTURES, zoneOf, type Answer, type FixtureName } from "./fixtures";

const NAMES = Object.keys(FIXTURES) as FixtureName[];

describe("viewOf, the shared answers", () => {
  it.each(NAMES)("%s is read whole", (name) => {
    const view = viewOf(answerOf(name));
    const source = answerOf(name);
    expect(view.answer).toBe(source["answer"]);
    expect(view.reason).toBe(source["reason"]);
    expect(view.control).toBe(source["control"]);
    expect(view.unit).toBe(source["unit"]);
    expect(view.zones.map((zone) => zone.id)).toEqual((source["zones"] as { id: string }[]).map((zone) => zone.id));
    expect(view.others).toEqual(source["others"]);
    expect(view.issues.map((issue) => issue.key)).toEqual((source["issues"] as { key: string }[]).map((issue) => issue.key));
  });

  it("keeps a zone's figures and codes as the plugin sent them", () => {
    const view = viewOf(answerOf("heat-requests"));
    expect(view.zones[0]).toMatchObject({
      id: "entry-living",
      title: "Living room",
      state: "full",
      role: "counted",
      rule: "demand",
      blocked: null,
      problem: null,
      alone: false,
      demand: 97,
      shortfall: 1.2,
      waiting_min: 5,
    });
    const study = view.zones[4];
    expect(study).toMatchObject({ state: null, role: "unreadable", blocked: "stale", problem: "stale", demand: null, shortfall: null });
  });

  it("keeps the house, the limits and the repairs' placeholders", () => {
    const view = viewOf(answerOf("heat-power"));
    expect(view.house).toEqual({ requests: 0, power_w: 1800 });
    expect(view.limits).toEqual({
      call_on: 1,
      call_off: 0,
      power_on_w: 1500,
      power_off_w: 1000,
      demand_on: 95,
      demand_off: 10,
      // On, whether the shared answer says so or (as an older plugin's) says nothing of it.
      demand_rule: true,
      wait_on: 0.3,
      wait_min: 10,
      very_cold_on: 2,
      partial_on: 0.25,
    });
    const repairs = viewOf(answerOf("heat-requests")).issues;
    expect(repairs[1]).toEqual({ id: "zone_unreadable_entry-study", key: "zone_stale", placeholders: { zone: "Study" } });
  });

  it("takes house null (the check failed) and a limit that is off (null) as they are", () => {
    expect(viewOf(answerOf("heat-failed")).house).toBeNull();
    expect(viewOf(answerOf("idle-custom-limits")).limits.partial_on).toBeNull();
    expect(viewOf(answerOf("heat-requests")).limits.power_on_w).toBeNull();
  });

  it("keeps the unit the answer names", () => {
    expect(viewOf(answerOf("heat-fahrenheit")).unit).toBe("°F");
    expect(viewOf(answerOf("heat-requests")).unit).toBe("°C");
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
    ["a list of answers", [answerOf("heat-requests")]],
  ])("refuses %s", (_label, value) => {
    expect(() => viewOf(value)).toThrow(IncompleteAnswer);
  });

  it("refuses an empty object", () => {
    expect(() => viewOf({})).toThrow(IncompleteAnswer);
  });

  it("names the part that is wrong", () => {
    const answer = answerOf("heat-requests");
    delete answer["limits"];
    expect(() => viewOf(answer)).toThrow(/limits/);
  });
});

describe("viewOf, each key missing", () => {
  const KEYS = ["answer", "reason", "control", "unit", "zones", "others", "issues", "house", "limits"] as const;

  it.each(KEYS)("refuses an answer without %s", (key) => {
    const answer = answerOf("heat-requests");
    delete answer[key];
    expect(() => viewOf(answer)).toThrow(IncompleteAnswer);
  });

  it.each(KEYS)("refuses an answer with %s undefined", (key) => {
    expect(() => viewOf(answerOf("heat-requests", { [key]: undefined }))).toThrow(IncompleteAnswer);
  });
});

describe("viewOf, each key of a wrong type", () => {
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
    ["limits", "none"],
    ["limits", null],
    ["limits", 3],
    ["limits", []],
  ])("refuses %s as %j", (key, value) => {
    expect(() => viewOf(answerOf("heat-requests", { [key]: value }))).toThrow(IncompleteAnswer);
  });

  it.each(["maybe", "HEAT", "", "heating", "no_heat", "evaluation_failed"])("refuses the answer code %j", (code) => {
    expect(() => viewOf(answerOf("heat-requests", { answer: code }))).toThrow(IncompleteAnswer);
  });

  it.each(["heat", "idle", "defer"])("takes the answer code %s", (code) => {
    expect(viewOf(answerOf("heat-requests", { answer: code })).answer).toBe(code);
  });
});

describe("viewOf, a zone that is not whole", () => {
  function withZone(change: (zone: Record<string, unknown>) => void): Answer {
    const answer = answerOf("heat-requests");
    change(zoneOf(answer, "Living room"));
    return answer;
  }

  it.each(["id", "title"])("refuses a zone without %s", (key) => {
    expect(() => viewOf(withZone((zone) => delete zone[key]))).toThrow(IncompleteAnswer);
  });

  it.each<[string, unknown]>([
    ["id", 7],
    ["id", null],
    ["title", 7],
    ["title", null],
    ["title", ["Living room"]],
  ])("refuses a zone whose %s is %j", (key, value) => {
    expect(() => viewOf(withZone((zone) => (zone[key] = value)))).toThrow(IncompleteAnswer);
  });

  it.each<[string, unknown]>([
    ["a text", "Living room"],
    ["null", null],
    ["a number", 3],
    ["a list", []],
  ])("refuses a zone that is %s", (_label, value) => {
    const answer = answerOf("heat-requests");
    (answer["zones"] as unknown[])[0] = value;
    expect(() => viewOf(answer)).toThrow(IncompleteAnswer);
  });

  it("does not take a zone's request it does not know as a request", () => {
    const view = viewOf(withZone((zone) => (zone["state"] = "asking_hard")));
    expect(view.zones[0]?.state).toBeNull();
  });

  it("does not take a zone's request of a wrong type as a request", () => {
    const view = viewOf(withZone((zone) => (zone["state"] = 1)));
    expect(view.zones[0]?.state).toBeNull();
  });

  it("does not take a figure of a wrong type as a figure", () => {
    const view = viewOf(
      withZone((zone) => {
        zone["demand"] = "97";
        zone["shortfall"] = "1.2";
        zone["waiting_min"] = true;
      }),
    );
    expect(view.zones[0]).toMatchObject({ demand: null, shortfall: null, waiting_min: null });
  });

  it("does not take a flag that is not true as true", () => {
    expect(viewOf(withZone((zone) => (zone["alone"] = "yes"))).zones[0]?.alone).toBe(false);
    expect(viewOf(withZone((zone) => (zone["alone"] = 1))).zones[0]?.alone).toBe(false);
    expect(viewOf(withZone((zone) => (zone["alone"] = true))).zones[0]?.alone).toBe(true);
  });
});

describe("viewOf, a figure that is not finite is not known", () => {
  it.each([Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY])("a zone's figures: %s", (bad) => {
    const answer = answerOf("heat-requests");
    Object.assign(zoneOf(answer, "Living room"), { demand: bad, shortfall: bad, waiting_min: bad });
    expect(viewOf(answer).zones[0]).toMatchObject({ demand: null, shortfall: null, waiting_min: null });
  });

  it.each([Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY])("the house's figures: %s", (bad) => {
    const view = viewOf(answerOf("heat-power", { house: { requests: bad, power_w: bad } }));
    expect(view.house).toEqual({ requests: null, power_w: null });
  });

  it.each([Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY])("each limit: %s", (bad) => {
    const limits = {
      call_on: bad,
      call_off: bad,
      power_on_w: bad,
      power_off_w: bad,
      demand_on: bad,
      demand_off: bad,
      wait_on: bad,
      wait_min: bad,
      very_cold_on: bad,
      partial_on: bad,
    };
    const view = viewOf(answerOf("heat-requests", { limits }));
    const { demand_rule: rule, ...figures } = view.limits;
    expect(Object.values(figures)).toEqual(Array(10).fill(null));
    expect(rule).toBe(true);
  });

  it("the very cold level: kept in both units, and not known when missing, null, a text or not finite", () => {
    expect(viewOf(answerOf("heat-requests")).limits.very_cold_on).toBe(2);
    expect(viewOf(answerOf("heat-fahrenheit")).limits.very_cold_on).toBe(3.6);
    const base = answerOf("heat-requests")["limits"] as Record<string, unknown>;
    const without = { ...base };
    delete without["very_cold_on"];
    // An older answer, or a broken one: the key missing, null, a text, a list, a flag, an object.
    for (const bad of [undefined, null, "2.0", "", [2], true, { k: 2 }, Number.NaN, Number.POSITIVE_INFINITY]) {
      const limits = bad === undefined ? without : { ...base, very_cold_on: bad };
      const view = viewOf(answerOf("heat-requests", { limits }));
      expect(view.limits.very_cold_on, String(bad)).toBeNull();
      // Nothing else is touched.
      expect(view.limits.wait_on).toBe(0.3);
      expect(view.limits.partial_on).toBe(0.25);
      expect(view.zones).toHaveLength(5);
    }
  });

  it("a zone held back keeps its role, and a role this page does not know is kept as it is", () => {
    const answer = answerOf("idle-only-joining");
    expect(viewOf(answer).zones.map((zone) => zone.role)).toEqual(["joins", "joins", "quiet"]);
    Object.assign(zoneOf(answer, "Study"), { role: "held_in_the_future" });
    expect(viewOf(answer).zones[0]?.role).toBe("held_in_the_future");
  });

  it("a limit that is a text is not known either", () => {
    const limits = { ...(answerOf("heat-requests")["limits"] as object), call_on: "1.0", demand_on: [95] };
    const view = viewOf(answerOf("heat-requests", { limits }));
    expect(view.limits.call_on).toBeNull();
    expect(view.limits.demand_on).toBeNull();
    expect(view.limits.call_off).toBe(0);
  });

  it("a limit that is missing from the object is not known", () => {
    const limits = { call_on: 1.0 };
    const view = viewOf(answerOf("heat-requests", { limits }));
    expect(view.limits.call_on).toBe(1);
    expect(view.limits.demand_on).toBeNull();
    expect(view.limits.partial_on).toBeNull();
  });
});

describe("viewOf, the regulator rule's flag (plan J §J.1)", () => {
  const base = (): Record<string, unknown> => answerOf("heat-requests")["limits"] as Record<string, unknown>;

  it("true and false are read as they are, and the thresholds beside them are kept", () => {
    const off = viewOf(answerOf("heat-requests", { limits: { ...base(), demand_rule: false } })).limits;
    expect(off.demand_rule).toBe(false);
    expect(off.demand_on).toBe(95);
    expect(off.demand_off).toBe(10);
    expect(viewOf(answerOf("heat-requests", { limits: { ...base(), demand_rule: true } })).limits.demand_rule).toBe(true);
  });

  it("missing (an older plugin): the rule counts as on", () => {
    const limits = base();
    delete limits["demand_rule"];
    expect(viewOf(answerOf("heat-requests", { limits })).limits.demand_rule).toBe(true);
  });

  it("a flag of a wrong type does not break the read, and says a boolean", () => {
    for (const bad of [null, "false", "", 0, 1, [], {}, Number.NaN]) {
      const view = viewOf(answerOf("heat-requests", { limits: { ...base(), demand_rule: bad } }));
      expect(view.limits.demand_rule, String(bad)).toBeTypeOf("boolean");
      expect(view.limits.call_on).toBe(1);
      expect(view.zones).toHaveLength(5);
    }
  });

  it("demand figures stay known with the rule off: only the line changes, not the data", () => {
    const view = viewOf(answerOf("heat-requests", { limits: { ...base(), demand_rule: false } }));
    expect(view.zones[0]?.demand).toBe(97);
  });
});

describe("viewOf, a code this page does not know", () => {
  it("keeps an unknown reason, control, role, rule, blocked and problem as they are", () => {
    const answer = answerOf("heat-requests", { reason: "from_the_future", control: "newly_added" });
    Object.assign(zoneOf(answer, "Living room"), {
      role: "newrole",
      rule: "newrule",
      blocked: "newblock",
      problem: "newproblem",
    });
    const view = viewOf(answer);
    expect(view.reason).toBe("from_the_future");
    expect(view.control).toBe("newly_added");
    expect(view.zones[0]).toMatchObject({ role: "newrole", rule: "newrule", blocked: "newblock", problem: "newproblem" });
  });

  it("keeps a repair whose key it cannot read, as a repair", () => {
    const view = viewOf(answerOf("heat-requests", { issues: [{ id: 3, key: 4, placeholders: "x" }] }));
    expect(view.issues).toHaveLength(1);
    expect(view.issues[0]?.placeholders).toEqual({});
  });

  it("drops a repair's placeholder of a type it cannot show", () => {
    const issues = [{ id: "a", key: "zone_stale", placeholders: { zone: "Study", n: 3, bad: Number.NaN, obj: {}, none: null } }];
    const view = viewOf(answerOf("heat-requests", { issues }));
    expect(view.issues[0]?.placeholders).toEqual({ zone: "Study", n: 3 });
  });
});
