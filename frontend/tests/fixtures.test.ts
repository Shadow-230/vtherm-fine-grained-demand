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
  "defer-failed",
  "defer-active-full-zone",
  "defer-not-readable",
];

const ROLES = ["calls", "adds", "held_open", "closed", "opening_unknown", "warm", "quiet", "unsure", "no_percent", "unreadable", "no_way"];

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
        "blocked", "demand", "holds", "id", "may_call", "member", "own_limit", "part", "problem", "role",
        "setpoint", "shortfall", "state", "temperature", "title", "to_end", "way",
      ]);
    }
    const house = one()["house"] as Row | null;
    if (house !== null) expect(Object.keys(house).sort()).toEqual(["fill", "ran"]);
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
      for (const key of ["demand", "shortfall", "part", "own_limit", "to_end", "temperature", "setpoint"]) {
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

  it("holds a fill only where it is judged, and parts that add up to it", () => {
    const house = one()["house"] as { fill: number | null } | null;
    expect(house === null).toBe(one()["reason"] === "evaluation_failed");
    if (house === null) return;
    // An answer of `defer` after a gap still judges the zones: the number stays, and the panel draws a dash.
    const blind = ["vt_not_readable", "no_zone_data"].includes(one()["reason"] as string);
    expect(house.fill === null, "fill is not known only while the zones cannot be judged").toBe(blind);
    if (house.fill === null) return;
    const parts = zonesOf(name).reduce((sum, zone) => sum + ((zone["part"] as number | null) ?? 0), 0);
    expect(Math.abs(house.fill - parts)).toBeLessThanOrEqual(0.1 * zonesOf(name).length + 1e-9);
    // 100% starts the boiler
    if (one()["answer"] === "idle" && one()["reason"] !== "too_short" && !(house as { ran?: boolean }).ran) {
      expect(house.fill).toBeLessThan(100);
    }
  });

  it("is consistent in each zone", () => {
    for (const zone of zonesOf(name)) {
      const where = `${name} ${String(zone["title"])}`;
      const role = zone["role"];
      if (role === "unreadable" || role === "unsure" || role === "no_percent" || role === "no_way") expect(zone["state"], where).toBeNull();
      expect(zone["state"] === "skipped", where).toBe(["zone_off", "window_open", "cooling"].includes(zone["blocked"] as string));
      if (role === "no_way") expect(zone["way"], where).toBeNull();
      if ((zone["part"] as number | null) !== null && (zone["part"] as number) > 0) expect(zone["state"], where).toBe("asks");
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
        const texts = [...cards.flatMap(textsOf), ...zoneRowsOf(shown, t, language).flatMap((row) => [row.reason, row.detail ?? "", row.temperature]), gauge?.caption ?? "", gauge?.label ?? ""];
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
    ["heat-together", "120%", 100],
    ["heat-alone", "800%", 100],
    ["heat-lasting", "66%", null],
    ["heat-fahrenheit", "over 999%", 100],
    ["idle-below-limit", "60%", 100],
    ["idle-too-short", "over 999%", 100],
    ["idle-resting", "0%", null],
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
    expect(house("heat-together").zones?.counted).toEqual(["Bedroom", "Living room"]);
  });

  it("heat-roles: every zone in the list its role puts it in, and each tile speaks by its role", () => {
    expect(house("heat-roles").zones).toEqual({
      counted: ["Attic", "Bedroom"],
      total: 11,
      closed: ["Kitchen"],
      openingUnknown: ["Nursery"],
      heldOpen: ["Hallway"],
      silent: ["Study"],
      noWay: ["Loft"],
      noPercent: ["Garden room"],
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

  it("idle-custom-limits: each zone's own limit in its way", () => {
    expect(zone("idle-custom-limits", "living").limits).toEqual(["Starts the boiler by itself from 0.5\u00a0°C below its setpoint"]);
    expect(zone("idle-custom-limits", "bedroom").limits).toEqual(["Starts the boiler by itself from a request of 60%"]);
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
    expect(house("heat-empty-title").zones?.counted).toEqual(["entry-loft"]);
  });
});
