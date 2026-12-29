// The shared answers themselves (`tests/fixtures/*.json`): the Python tests build each house and compare
// the command's answer with the file, so each file must be whole and one the plugin can give; and what
// the panel says of each.
import { describe, expect, it } from "vitest";
import { viewOf } from "../src/answer";
import { gaugeOf } from "../src/gauge";
import { zoneRowsOf } from "../src/overview";
import { houseCard, zoneCard } from "../src/wording";
import readme from "./fixtures/README.md?raw";
import { FIXTURES, answerOf, shownOf, type FixtureName } from "./fixtures";
import { LANGUAGES, VT_SILENT, textsOf, translator, vt, type Language } from "./languages";

type Row = Record<string, unknown>;
const NAMES = Object.keys(FIXTURES) as FixtureName[];
const answer = (name: FixtureName) => FIXTURES[name] as unknown as Row;
const zonesOf = (name: FixtureName) => answer(name)["zones"] as Row[];

const LIST: readonly string[] = [
  "heat-together",
  "heat-alone",
  "heat-lasting",
  "heat-roles",
  "heat-control-taken",
  "heat-empty-title",
  "heat-fahrenheit",
  "heat-failed",
  "idle-nothing",
  "idle-all-off",
  "idle-below-limit",
  "idle-too-short",
  "idle-resting",
  "idle-not-open",
  "idle-opening-unknown",
  "idle-all-silent",
  "idle-not-alone",
  "idle-no-zone-data",
  "idle-no-zones",
  "idle-custom-limits",
  "idle-no-power",
  "defer-failed",
  "defer-active-full-zone",
  "defer-not-readable",
];

const ROLES = ["calls", "adds", "held_open", "closed", "opening_unknown", "warm", "quiet", "unsure", "no_percent", "no_power", "unreadable", "no_way"];

describe("the shared answers are described", () => {
  it("each file has its line in the README, and each line its file", () => {
    const described = [...readme.matchAll(/^\| `([a-z-]+)\.json` \|/gm)].map((match) => match[1]);
    expect(described.sort()).toEqual([...NAMES].sort());
  });

  it("the files are those of the agreed list", () => {
    expect([...NAMES].sort()).toEqual([...LIST].sort());
  });
});

describe.each(NAMES)("%s", (name) => {
  const one = (): Row => answer(name);

  it("holds every key of the answer, of each zone and of the house, and no other", () => {
    expect(Object.keys(one()).sort()).toEqual(["answer", "control", "house", "issues", "others", "reason", "unit", "zones"]);
    for (const zone of zonesOf(name)) {
      expect(Object.keys(zone).sort()).toEqual([
        "blocked", "demand", "holds", "id", "may_call", "member", "own_limit", "points", "power_w", "problem", "role",
        "setpoint", "shortfall", "state", "temperature", "title", "to_end", "way",
      ]);
    }
    const house = one()["house"] as Row | null;
    if (house !== null) expect(Object.keys(house).sort()).toEqual(["points", "ran", "threshold_w"]);
  });

  it("is of the right types, with known codes", () => {
    expect(["heat", "idle", "defer"]).toContain(one()["answer"]);
    expect(["°C", "°F"]).toContain(one()["unit"]);
    expect(["active", "waiting", "unsupported", "taken", "not_configured"]).toContain(one()["control"]);
    for (const zone of zonesOf(name)) {
      expect([null, "none", "asks", "skipped"]).toContain(zone["state"]);
      expect(ROLES).toContain(zone["role"]);
      expect([null, "temperature", "percent"]).toContain(zone["way"]);
      expect([null, "caller", "joined"]).toContain(zone["member"]);
      expect(typeof zone["may_call"]).toBe("boolean");
      expect(typeof zone["holds"]).toBe("boolean");
      for (const key of ["demand", "shortfall", "points", "power_w", "own_limit", "to_end", "temperature", "setpoint"]) {
        const value = zone[key];
        expect(value === null || (typeof value === "number" && Number.isFinite(value)), key).toBe(true);
      }
    }
  });

  it("is read whole by the page", () => {
    const view = viewOf(answerOf(name));
    expect(view.zones.map((zone) => zone.id)).toEqual(zonesOf(name).map((zone) => zone["id"]));
    expect(view.house).toEqual(one()["house"]);
  });

  it("uses invented names only", () => {
    expect(JSON.stringify(one())).not.toMatch(/climate\.|sensor\.|binary_sensor\.|switch\.|https?:/);
    for (const zone of zonesOf(name)) expect(zone["id"]).toMatch(/^entry-[a-z]+$/);
  });

  it("lists the zones largest shortfall first, unknown last, then by title, none twice", () => {
    const zones = zonesOf(name);
    const sorted = [...zones].sort((a, b) => {
      const x = a["shortfall"] as number | null;
      const y = b["shortfall"] as number | null;
      if ((x === null) !== (y === null)) return x === null ? 1 : -1;
      if (x !== null && y !== null && x !== y) return y - x;
      return String(a["title"]).localeCompare(String(b["title"]));
    });
    expect(zones.map((zone) => zone["id"])).toEqual(sorted.map((zone) => zone["id"]));
    const ids = zones.map((zone) => zone["id"]);
    expect(new Set(ids).size).toBe(ids.length);
    for (const other of one()["others"] as string[]) expect(ids).not.toContain(other);
  });

  it("holds points only where they are judged, whole ones, that add up to the house's", () => {
    const house = one()["house"] as { points: number | null; ran: boolean } | null;
    expect(house === null).toBe(one()["reason"] === "evaluation_failed");
    for (const zone of zonesOf(name)) expect(Number.isInteger(zone["points"]) && (zone["points"] as number) >= 0, String(zone["title"])).toBe(true);
    if (house === null) return;
    // An answer of `defer` after a gap still judges the zones: the number stays, and the panel draws a dash.
    const blind = ["vt_not_readable", "no_zone_data"].includes(one()["reason"] as string);
    expect(house.points === null, "points are not known only while the zones cannot be judged").toBe(blind);
    if (house.points === null) return;
    expect(Number.isInteger(house.points)).toBe(true);
    // each is rounded down by itself, so the zones may come to a little less
    const sum = zonesOf(name).reduce((all, zone) => all + (zone["points"] as number), 0);
    expect(house.points - sum).toBeGreaterThanOrEqual(0);
    expect(house.points - sum).toBeLessThan(Math.max(1, zonesOf(name).length));
    // 100 points start the boiler
    if (one()["answer"] === "idle" && one()["reason"] !== "too_short" && !house.ran) expect(house.points).toBeLessThan(100);
  });

  it("a zone by per cent: its points are its request, its power and the threshold, unless it is held back", () => {
    const house = one()["house"] as { threshold_w: number | null } | null;
    for (const zone of zonesOf(name)) {
      if (zone["way"] !== "percent" || zone["state"] !== "asks") continue;
      const where = `${name} ${String(zone["title"])}`;
      const known = house !== null && house.threshold_w !== null && zone["power_w"] !== null;
      if (zone["role"] === "no_power") expect([known, zone["points"]], where).toEqual([false, 0]);
      if (!known || zone["role"] !== "adds" || (zone["points"] as number) === 0) continue;
      const whole = Math.floor(((zone["demand"] as number) * (zone["power_w"] as number)) / (house.threshold_w as number) + 1e-6);
      expect(zone["points"] as number, where).toBeLessThanOrEqual(whole);
      if (zone["own_limit"] === 15) expect(zone["points"], where).toBe(whole);
    }
  });

  it("is consistent in each zone", () => {
    for (const zone of zonesOf(name)) {
      const where = `${name} ${String(zone["title"])}`;
      const role = zone["role"];
      if (role === "unreadable" || role === "unsure" || role === "no_percent" || role === "no_way") expect(zone["state"], where).toBeNull();
      expect(zone["state"] === "skipped", where).toBe(["zone_off", "window_open", "cooling"].includes(zone["blocked"] as string));
      if (role === "no_way") expect(zone["way"], where).toBeNull();
      if ((zone["points"] as number | null) !== null && (zone["points"] as number) > 0) expect(zone["state"], where).toBe("asks");
      // Only a zone of the call holds it, and only it has a rest.
      if (zone["holds"] === true || zone["to_end"] !== null) expect(zone["member"], where).not.toBeNull();
      if (zone["to_end"] !== null) expect(zone["to_end"] as number, where).toBeGreaterThanOrEqual(0);
    }
  });

  it("is worded in both languages, with no raw key and no {placeholder}", () => {
    for (const language of LANGUAGES) {
      const t = translator(language);
      const ids = [...zonesOf(name).map((zone) => String(zone["id"])), ...(one()["others"] as string[]), "entry-nowhere"];
      for (const control of ["active", "waiting", "unsupported", "taken", "not_configured", "from_the_future"]) {
        const shown = shownOf(name, { control });
        const cards = [houseCard(shown, vt({ state: "on", callers: ["Attic"] }), t, language), ...ids.map((id) => zoneCard(shown, id, t, language))];
        const gauge = shown.kind === "view" ? gaugeOf(shown.view, t, language) : null;
        const texts = [...cards.flatMap(textsOf), ...zoneRowsOf(shown, t, language).flatMap((row) => [row.reason, row.detail ?? "", row.points ?? "", row.temperature]), gauge?.caption ?? "", gauge?.label ?? ""];
        for (const text of texts) expect(text, `${language} ${control}`).not.toMatch(/\{\w*\}|^(dashboard|entity|issues)\.|undefined|NaN|\[object/);
      }
    }
  });
});

describe("what the panel says of each shared answer", () => {
  const t = translator("en");
  const house = (name: FixtureName, language: Language = "en") => houseCard(shownOf(name), VT_SILENT, translator(language), language);
  const gauge = (name: FixtureName) => gaugeOf(viewOf(answerOf(name)), t, "en");
  const zone = (name: FixtureName, id: string) => zoneCard(shownOf(name), `entry-${id}`, t, "en");
  const reason = (code: string) => t(`entity.binary_sensor.heat_call.state_attributes.reason.state.${code}`);

  it.each<[FixtureName, string, string]>([
    ["heat-together", "Heat needed", "together"],
    ["heat-alone", "Heat needed", "alone"],
    ["heat-lasting", "Heat needed", "lasting"],
    ["heat-roles", "Heat needed", "alone"],
    ["heat-empty-title", "Heat needed", "alone"],
    ["heat-fahrenheit", "Heat needed", "alone"],
    ["idle-nothing", "No heat needed", "nothing"],
    ["idle-below-limit", "The boiler is not called", "below_limit"],
    ["idle-custom-limits", "The boiler is not called", "below_limit"],
    ["idle-no-power", "The boiler is not called", "below_limit"],
    ["idle-too-short", "The boiler is not called", "too_short"],
    ["idle-resting", "The boiler is not called", "resting"],
    ["idle-not-open", "The boiler is not called", "not_open"],
    ["idle-opening-unknown", "The boiler is not called", "opening_unknown"],
    ["idle-all-silent", "The boiler is not called", "all_silent"],
    ["idle-no-zone-data", "The boiler is not called", "no_zone_data"],
  ])("%s: the head and the reason", (name, head, code) => {
    expect(house(name).head.text).toBe(head);
    expect(house(name).why).toBe(reason(code));
  });

  it("all off, the only cold zone that may not call alone, and no zone: their own words", () => {
    // "All zones are off" only where each is switched off: here one has its window open, one cools.
    expect(house("idle-all-off").why).toBe(reason("nothing"));
    expect(house("idle-not-alone").why).toBe("Only one zone needs heat, and it may not call the boiler alone");
    expect(house("idle-no-zones").why).toBe("No zone to ask. Tick the zones that heat from the boiler in Versatile Thermostat");
  });

  it.each<[FixtureName, string | null, number | null]>([
    ["heat-together", "120", 100],
    ["heat-alone", "800", 100],
    ["heat-lasting", "66", null],
    ["heat-fahrenheit", "1060", 100],
    ["idle-below-limit", "60", 100],
    ["idle-too-short", "1200", 100],
    ["idle-resting", "0", null],
    ["idle-no-power", "60", 100],
    ["idle-no-zone-data", "—", 100],
    ["defer-active-full-zone", "—", 100],
    ["defer-not-readable", "—", 100],
  ])("%s: the gauge reads %s", (name, text, start) => {
    const one = gauge(name);
    expect(one?.valueText).toBe(text);
    expect(one?.start).toBe(start);
  });

  it("heat-lasting: each zone of the call with its rest", () => {
    expect(house("heat-lasting").limits).toEqual(["Bedroom: until its request falls by 5%", "Living room: until it is 0.05\u00a0°C warmer"]);
    expect(zone("heat-lasting", "living").why[0]).toBe("By temperature: 0.05\u00a0°C above its setpoint");
    expect(zone("heat-lasting", "living").limits).toContain("The call goes on until it is 0.05\u00a0°C warmer");
    expect(zone("heat-lasting", "bedroom").limits).toContain("The call goes on until its request falls by 5%");
  });

  it("idle-resting: the call goes on for the caller, the other zone only heated along", () => {
    expect(house("idle-resting").limits).toEqual([
      "Living room: until its request falls by 35%",
      "Bedroom: only heated along, the call does not wait for it",
    ]);
    expect(house("idle-resting").head.icon).toBe("pause");
  });

  it("heat-together: a call the boiler has not started yet", () => {
    expect(house("heat-together").limits).toEqual(["The boiler has not started yet: the call is taken back at once when the need goes."]);
    expect(house("heat-together").zones?.counted).toEqual(["Bedroom (60\u00a0pts)", "Living room (60\u00a0pts)"]);
  });

  it("heat-roles: every zone in the list its role puts it in, and each tile speaks by its role", () => {
    expect(house("heat-roles").zones).toEqual({
      counted: ["Attic (800\u00a0pts)", "Bedroom (60\u00a0pts)"],
      total: 11,
      closed: ["Kitchen"],
      openingUnknown: ["Nursery"],
      heldOpen: ["Hallway"],
      silent: ["Study"],
      noWay: ["Loft"],
      noPercent: ["Garden room"],
      noPower: [],
      notAlone: [],
      unreadable: ["Porch"],
    });
    expect(house("heat-roles").repairs).toHaveLength(2);
    for (const [id, role] of [
      ["attic", "calls"],
      ["bedroom", "adds"],
      ["kitchen", "closed"],
      ["nursery", "opening_unknown"],
      ["hallway", "held_open"],
      ["pantry", "warm"],
      ["loft", "no_way"],
      ["garden", "no_percent"],
      ["study", "unsure"],
    ]) {
      expect(zone("heat-roles", id!).head.text, id).toBe(t(`entity.sensor.zone_request.state_attributes.role.state.${role}`));
    }
    expect(zone("heat-roles", "cellar").head.text).toBe("No: the zone is off");
    expect(zone("heat-roles", "porch").head.text).toBe("Not known now");
  });

  it("idle-all-off: each tile says why its zone is skipped", () => {
    expect(zone("idle-all-off", "guest").head.text).toBe("No: its window is open");
    expect(zone("idle-all-off", "office").head.text).toBe("No: the zone is cooling");
    expect(zone("idle-all-off", "cellar").head.text).toBe("No: the zone is off");
  });

  it("idle-not-alone: the cold zone that may not call alone is still listed", () => {
    expect(house("idle-not-alone").zones?.notAlone).toEqual(["Attic"]);
    expect(house("idle-not-alone").zones?.counted).toEqual([]);
    expect(zone("idle-not-alone", "attic").limits).toEqual(["May not call the boiler alone (set in the plugin)"]);
  });

  it("idle-below-limit: the points of the only open zone, what 100 of them are, and what stands behind them", () => {
    expect(house("idle-below-limit").limits).toEqual([
      "The points of the open zones add up.",
      "For the zones by per cent, 100 points are 150\u00a0W: Versatile Thermostat's power threshold.",
    ]);
    expect(zone("idle-below-limit", "hallway")).toMatchObject({
      why: ["By per cent: asks for 9% of 1000\u00a0W"],
      part: "Gives 60\u00a0points; the boiler starts from\u00a0100",
      limits: ["Starts the boiler by itself from a request of 15%"],
    });
  });

  it("idle-no-power: the zones without a threshold are named, and the one with a request of its own still calls from it", () => {
    expect(house("idle-no-power").repairs).toEqual(["Versatile Thermostat's power threshold is off"]);
    expect(house("idle-no-power").zones).toMatchObject({ counted: ["Hallway (60\u00a0pts)"], noPower: ["Bathroom", "Bedroom"] });
    expect(house("idle-no-power").limits).toEqual(["The points of the open zones add up."]);
    const role = t("entity.sensor.zone_request.state_attributes.role.state.no_power");
    expect(zone("idle-no-power", "bedroom")).toMatchObject({
      head: { icon: "warning", tone: "warning", text: role },
      why: ["By per cent: asks for 60% of 1000\u00a0W"],
      part: null,
      limits: [],
    });
    expect(zone("idle-no-power", "bathroom").limits).toEqual(["Starts the boiler by itself from a request of 30%"]);
    const rows = zoneRowsOf(shownOf("idle-no-power"), t, "en").map((row) => [row.title, row.points, row.some]);
    expect(rows).toEqual([["Bathroom", "0\u00a0pts", false], ["Bedroom", "0\u00a0pts", false], ["Hallway", "60\u00a0pts", true]]);
  });

  it("idle-custom-limits: each zone's own limit in its way", () => {
    expect(zone("idle-custom-limits", "living").limits).toEqual(["Starts the boiler by itself from 0.5\u00a0°C below its setpoint"]);
    expect(zone("idle-custom-limits", "bedroom").limits).toEqual(["Starts the boiler by itself from a request of 60%"]);
    // it asks for 30 %, 200 points of 150 W, but under its 60 % it has no more than the others
    expect(zone("idle-custom-limits", "bedroom").why).toEqual([
      "By per cent: asks for 30% of 1000\u00a0W",
      "Under 60% it has at most as many points as the other zones together",
    ]);
  });

  it("heat-fahrenheit: figures in °F, never converted", () => {
    expect(zone("heat-fahrenheit", "bedroom").why[0]).toBe("By temperature: 0.11\u00a0°F below its setpoint");
    expect(JSON.stringify([house("heat-fahrenheit"), zoneRowsOf(shownOf("heat-fahrenheit"), t, "en")])).not.toContain("°C");
  });

  it("the answers Versatile Thermostat decides, and the one another plugin decides", () => {
    expect(house("heat-failed").zones).toBeNull();
    expect(house("defer-failed").why).toBe("The check failed");
    expect(house("defer-not-readable").why).toBe("Versatile Thermostat cannot be read");
    expect(house("defer-active-full-zone").limits).toEqual([]);
    expect(house("heat-control-taken").decides?.text).toBe("This answer is not used: another plugin decides");
    expect(house("heat-control-taken").limits).toEqual([]);
    expect(house("heat-empty-title").zones?.counted).toEqual([expect.stringMatching(/^entry-loft \(\d+\spts\)$/)]);
  });
});
