// The shared answers themselves (`tests/fixtures/*.json`): the Python tests build each house and compare
// the command's answer with the file exactly, so each file must be whole (plan H §6.1 and §15.2) and
// must be one the plugin's own rules and default settings can give. A file that breaks these is wrong
// before it is compared with anything.
import { describe, expect, it } from "vitest";
import readme from "./fixtures/README.md?raw";
import { FIXTURES, type FixtureName } from "./fixtures";

type Row = Record<string, unknown>;
const NAMES = Object.keys(FIXTURES) as FixtureName[];
const answer = (name: FixtureName) => FIXTURES[name] as unknown as Row;
const zonesOf = (name: FixtureName) => answer(name)["zones"] as Row[];

const HOUSE_KEYS = ["vt_missing", "vt_unsupported", "control_unsupported", "control_taken", "boiler_left_on", "boiler_not_configured", "thresholds_zero", "no_zones", "settings_replaced"];

describe("the shared answers are described", () => {
  it("each file has its line in the README, and each line its file", () => {
    const described = [...readme.matchAll(/^\| `([a-z-]+)\.json` \|/gm)].map((match) => match[1]);
    expect(described.sort()).toEqual([...NAMES].sort());
  });

  it("the fixtures module holds every file of the folder and no other", () => {
    expect(NAMES).toHaveLength(21);
  });
});

describe.each(NAMES)("%s", (name) => {
  const one = (): Row => answer(name);

  it("holds every key, and no other", () => {
    expect(Object.keys(one()).sort()).toEqual(["answer", "control", "house", "issues", "limits", "others", "reason", "unit", "zones"]);
  });

  it("holds every key of every zone, of the limits and of the house", () => {
    for (const zone of zonesOf(name)) {
      expect(Object.keys(zone).sort()).toEqual(["alone", "blocked", "demand", "id", "problem", "role", "rule", "setpoint", "shortfall", "state", "temperature", "title", "waiting_min"]);
    }
    expect(Object.keys(one()["limits"] as Row).sort()).toEqual([
      "call_off", "call_on", "demand_off", "demand_on", "demand_rule", "partial_on", "power_off_w", "power_on_w", "very_cold_on", "wait_min", "wait_on",
    ]);
    const house = one()["house"] as Row | null;
    if (house !== null) expect(Object.keys(house).sort()).toEqual(["power_w", "requests"]);
  });

  it("is of the right types", () => {
    const a = one();
    expect(["heat", "idle", "defer"]).toContain(a["answer"]);
    expect(["°C", "°F"]).toContain(a["unit"]);
    expect(["active", "waiting", "unsupported", "taken", "not_configured"]).toContain(a["control"]);
    expect(typeof a["reason"]).toBe("string");
    for (const zone of zonesOf(name)) {
      expect(typeof zone["id"]).toBe("string");
      expect(typeof zone["title"]).toBe("string");
      expect(typeof zone["alone"]).toBe("boolean");
      for (const key of ["demand", "temperature", "setpoint", "shortfall", "waiting_min"]) {
        const value = zone[key];
        expect(value === null || (typeof value === "number" && Number.isFinite(value)), key).toBe(true);
      }
      for (const key of ["demand", "waiting_min"]) {
        const value = zone[key];
        if (typeof value === "number") expect(Number.isInteger(value), key).toBe(true);
      }
      // Up to two decimals (the shortfall is converted from the unrounded value: plan H §15.8 item 6).
      if (typeof zone["shortfall"] === "number") expect(Math.round(zone["shortfall"] * 100) / 100).toBe(zone["shortfall"]);
    }
  });

  it("uses invented names only", () => {
    const text = JSON.stringify(one());
    expect(text).not.toMatch(/climate\.|sensor\.|binary_sensor\.|switch\.|@|https?:/);
    for (const zone of zonesOf(name)) expect(zone["id"]).toMatch(/^entry-[a-z]+$/);
  });

  it("lists the zones as the command does: largest shortfall first, unknown last, then by title", () => {
    const zones = zonesOf(name);
    const sorted = [...zones].sort((a, b) => {
      const x = a["shortfall"] as number | null;
      const y = b["shortfall"] as number | null;
      if (x === null && y !== null) return 1;
      if (x !== null && y === null) return -1;
      if (x !== null && y !== null && x !== y) return y - x;
      return String(a["title"]).localeCompare(String(b["title"]));
    });
    expect(zones.map((zone) => zone["id"])).toEqual(sorted.map((zone) => zone["id"]));
  });

  it("has unique zone ids, and no counted zone among those Versatile Thermostat does not count", () => {
    const ids = zonesOf(name).map((zone) => zone["id"]);
    expect(new Set(ids).size).toBe(ids.length);
    for (const other of one()["others"] as string[]) expect(ids).not.toContain(other);
  });

  it("lists the house's repairs first, in their order, then the zones' by id", () => {
    const issues = one()["issues"] as { id: string; key: string; placeholders: Row }[];
    const house = issues.filter((issue) => HOUSE_KEYS.includes(issue.id));
    const zone = issues.filter((issue) => !HOUSE_KEYS.includes(issue.id));
    expect(issues).toEqual([...house, ...zone]);
    expect(house.map((issue) => HOUSE_KEYS.indexOf(issue.id))).toEqual([...house.map((issue) => HOUSE_KEYS.indexOf(issue.id))].sort((a, b) => a - b));
    expect(zone.map((issue) => issue.id)).toEqual([...zone.map((issue) => issue.id)].sort());
    for (const issue of zone) expect(issue.id).toMatch(/^zone_(unreadable|rogue|never)_entry-[a-z]+$/);
  });

  it("is what the failed check leaves, or a check that was made", () => {
    const failed = one()["reason"] === "evaluation_failed";
    expect(one()["house"] === null).toBe(failed);
    if (failed) expect(zonesOf(name)).toEqual([]);
  });

  it("holds limits the plugin's settings can give", () => {
    const limits = one()["limits"] as Record<string, number | null>;
    const get = (key: string): number => {
      const value = limits[key];
      if (value === null || value === undefined) throw new Error(`${key} is not given`);
      return value;
    };
    expect(get("call_on")).toBeGreaterThanOrEqual(1);
    expect(get("call_on")).toBeLessThanOrEqual(6);
    expect(get("call_off")).toBeGreaterThanOrEqual(0);
    expect(get("call_off")).toBeLessThan(get("call_on"));
    expect(get("demand_on")).toBeGreaterThanOrEqual(50);
    expect(get("demand_on")).toBeLessThanOrEqual(100);
    expect(get("demand_off")).toBeGreaterThanOrEqual(0);
    expect(get("demand_off")).toBeLessThanOrEqual(50);
    expect(get("demand_off")).toBeLessThan(get("demand_on"));
    expect(get("wait_min")).toBeGreaterThanOrEqual(5);
    expect(get("wait_min")).toBeLessThanOrEqual(60);
    // The power criterion is on or off as a pair.
    expect(limits["power_on_w"] === null).toBe(limits["power_off_w"] === null);
    if (limits["power_on_w"] !== null) {
      expect(get("power_off_w")).toBeLessThan(get("power_on_w"));
      expect(get("power_off_w")).toBeGreaterThanOrEqual(1);
    }
    // In degrees Fahrenheit the thresholds are the kelvin ones times 1.8: 0.2 to 2 K, then 0.1 to 2 K.
    const factor = one()["unit"] === "°F" ? 1.8 : 1;
    expect(get("wait_on")).toBeGreaterThanOrEqual(0.2 * factor - 1e-9);
    expect(get("wait_on")).toBeLessThanOrEqual(2 * factor + 1e-9);
    // The very cold level is the fixed 2.0 K (plan I §3), a difference: 2.0 in °C, 3.6 in °F, and above the wait's.
    expect(get("very_cold_on")).toBeCloseTo(2 * factor, 9);
    expect(get("very_cold_on")).toBeGreaterThan(get("wait_on"));
    if (limits["partial_on"] !== null) {
      expect(get("partial_on")).toBeGreaterThanOrEqual(0.1 * factor - 1e-9);
      expect(get("partial_on")).toBeLessThanOrEqual(2 * factor + 1e-9);
    }
  });

  it("is consistent in each zone", () => {
    for (const zone of zonesOf(name)) {
      const where = `${name} ${String(zone["title"])}`;
      const unreadable = zone["role"] === "unreadable";
      expect(zone["state"] === null, where).toBe(unreadable);
      if (unreadable) {
        expect(zone["blocked"], where).not.toBeNull();
        expect(zone["rule"], where).toBe("none");
      }
      // Skipped: off, or its window open, and nothing else.
      expect(zone["state"] === "skipped", where).toBe(zone["blocked"] === "zone_off" || zone["blocked"] === "window_open");
      // A zone asks (full or partial) with a rule, and with no rule it does not ask.
      const asks = zone["state"] === "full" || zone["state"] === "partial";
      expect(asks, where).toBe(zone["rule"] !== "none" && zone["rule"] !== undefined && !unreadable);
      if (zone["state"] === "full") expect(["demand", "waited"], where).toContain(zone["rule"]);
      if (zone["state"] === "partial") expect(["partial_shortfall", "lasting_demand"], where).toContain(zone["rule"]);
      // A zone that asks is counted, held back by its switch, closed, just opening or of unknown opening; one that does not is quiet (or only its power counts).
      if (asks) expect(["counted", "joins", "closed", "opening", "opening_unknown"], where).toContain(zone["role"]);
      // A held-back zone may also not ask (state none): it then adds only its power (plan I §12.3).
      if (zone["role"] === "joins") expect(["full", "partial", "none"], where).toContain(zone["state"]);
      if (zone["role"] === "opening") expect(asks, where).toBe(true);
      if (zone["role"] === "power_only") expect(zone["state"], where).toBe("none");
      // A zone waiting at all has been cooler than its setpoint by the wait threshold.
      const limits = answer(name)["limits"] as Record<string, number | null>;
      if (zone["waiting_min"] !== null) {
        expect(zone["shortfall"], where).not.toBeNull();
        expect(zone["shortfall"] as number, where).toBeGreaterThanOrEqual((limits["wait_on"] as number) - 1e-9);
      }
      // A request by the wait comes only after the wait.
      if (zone["rule"] === "waited") expect(zone["waiting_min"] as number, where).toBeGreaterThanOrEqual(limits["wait_min"] as number);
      if (zone["rule"] === "demand") expect(zone["demand"] as number, where).toBeGreaterThanOrEqual(limits["demand_on"] as number);
      // A problem and the data it leaves.
      if (zone["problem"] !== null) expect(zone["role"], where).toBe("unreadable");
    }
  });

  it("holds a request sum that the zones add up to", () => {
    const house = one()["house"] as { requests: number } | null;
    if (house === null) return;
    const total = zonesOf(name)
      .filter((zone) => zone["role"] === "counted")
      .reduce((sum, zone) => sum + (zone["state"] === "full" ? 1 : 0.5) * (zone["alone"] === true ? 2 : 1), 0);
    expect(house.requests).toBeCloseTo(total, 2);
  });

  it("holds an idle reason that its zones and figures can give (plan G §17.3 and §17.4)", () => {
    const a = one();
    if (a["answer"] !== "idle" || a["house"] === null) return;
    const readableAsking = zonesOf(name).filter((zone) => zone["role"] !== "unreadable" && (zone["state"] === "full" || zone["state"] === "partial"));
    const requests = (a["house"] as { requests: number }).requests;
    const callOn = (a["limits"] as Record<string, number>)["call_on"] as number;
    if (a["reason"] === "no_requests") expect(readableAsking, "nothing asks").toEqual([]);
    if (a["reason"] === "too_weak") {
      expect(readableAsking.length, "something asks").toBeGreaterThan(0);
      expect(requests, "what counts is not enough").toBeLessThan(callOn);
      // Every zone that asks counts: the call is only too weak.
      for (const zone of readableAsking) expect(zone["role"], String(zone["title"])).toBe("counted");
    }
    if (a["reason"] === "only_joining") {
      // Only zones held back by their switch ask: one at least joins, none counts, the sum is empty.
      expect(readableAsking.length, "something asks").toBeGreaterThan(0);
      for (const zone of readableAsking) expect(zone["role"], String(zone["title"])).toBe("joins");
      expect(requests).toBe(0);
    }
    if (a["reason"] === "no_opening") {
      expect(readableAsking.some((zone) => zone["role"] === "closed" || zone["role"] === "opening")).toBe(true);
      expect(requests).toBeLessThan(callOn);
    }
  });

  it("holds the role `opening` only for a zone that asks, and a reason that is not the heat", () => {
    for (const zone of zonesOf(name).filter((one) => one["role"] === "opening")) {
      expect(["full", "partial"], String(zone["title"])).toContain(zone["state"]);
      expect(answer(name)["answer"]).not.toBe("heat");
    }
  });
});

describe("the fixtures of plan G §17.3 and §17.4", () => {
  it("one has the reason too_weak and one a zone with the role opening, each in the README", () => {
    expect(NAMES.filter((name) => answer(name)["reason"] === "too_weak").length).toBeGreaterThanOrEqual(1);
    expect(NAMES.filter((name) => zonesOf(name).some((zone) => zone["role"] === "opening")).length).toBeGreaterThanOrEqual(1);
    expect(readme).toContain("`too_weak`");
    expect(readme).toContain("`opening`");
  });

  it("one has the reason only_joining and zones with the role joins, in the README (plan I §5.7)", () => {
    expect(NAMES.filter((name) => answer(name)["reason"] === "only_joining").length).toBeGreaterThanOrEqual(1);
    expect(NAMES.filter((name) => zonesOf(name).some((zone) => zone["role"] === "joins")).length).toBeGreaterThanOrEqual(1);
    expect(readme).toContain("`only_joining`");
    expect(readme).toContain("`joins`");
  });

  it("no answer says no_requests while a zone that can be read asks", () => {
    for (const name of NAMES) {
      if (answer(name)["reason"] !== "no_requests") continue;
      const asking = zonesOf(name).filter((zone) => zone["role"] !== "unreadable" && (zone["state"] === "full" || zone["state"] === "partial"));
      expect(asking, name).toEqual([]);
    }
  });
});
