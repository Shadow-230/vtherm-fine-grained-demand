// The shared answers themselves (`tests/fixtures/*.json`): the Python tests build each house and compare
// the command's answer with the file, so each file must be whole and one the plugin can give; and what
// the panel says of each.
import { describe, expect, it } from "vitest";
import { viewOf } from "../src/answer";
import { gaugesOf } from "../src/gauge";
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
  "idle-held-off",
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

const ROLES = ["calls", "adds", "held_open", "closed", "head_off", "opening_unknown", "warm", "quiet", "unsure", "no_percent", "no_power", "unreadable", "no_way"];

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
        "asked_w", "blocked", "demand", "end_w", "fill", "holds", "id", "may_call", "member", "own_limit", "own_limit_w", "power_w",
        "problem", "role", "setpoint", "shortfall", "state", "temperature", "title", "to_end", "way",
      ]);
    }
    const house = one()["house"] as Row | null;
    if (house !== null) expect(Object.keys(house).sort()).toEqual(["asked_w", "end_w", "hysteresis_w", "ran", "shortage_fill", "threshold_w"]);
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
      for (const key of ["demand", "shortfall", "fill", "asked_w", "power_w", "own_limit", "own_limit_w", "to_end", "end_w", "temperature", "setpoint"]) {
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

  it("each zone has the figures of its own way, and none of the other", () => {
    for (const zone of zonesOf(name)) {
      const where = `${name} ${String(zone["title"])}`;
      for (const key of ["asked_w", "own_limit_w", "end_w"]) if (zone["way"] !== "percent") expect(zone[key], `${where} ${key}`).toBeNull();
      for (const key of ["fill", "own_limit", "to_end"]) if (zone["way"] !== "temperature") expect(zone[key], `${where} ${key}`).toBeNull();
      if (zone["way"] !== "percent" || zone["asked_w"] === null) continue;
      expect(zone["asked_w"], where).toBe(Math.round(((zone["demand"] as number) * (zone["power_w"] as number)) / 100));
    }
  });

  it("holds the house's two sums apart: each is that of the zones of its way, and either one starts the boiler", () => {
    const house = one()["house"] as { shortage_fill: number | null; asked_w: number | null; threshold_w: number | null; hysteresis_w: number | null; end_w: number | null; ran: boolean } | null;
    expect(house === null).toBe(one()["reason"] === "evaluation_failed");
    if (house === null) return;
    const adding = zonesOf(name).filter((zone) => ["adds", "calls", "no_power"].includes(zone["role"] as string));
    const sum = (way: string, key: string) => adding.filter((zone) => zone["way"] === way).reduce((all, zone) => all + ((zone[key] as number | null) ?? 0), 0);
    if (house.shortage_fill !== null) expect(house.shortage_fill).toBeCloseTo(sum("temperature", "fill"), 5);
    // in a call that runs, a zone whose relay rests still adds its watts
    if (house.asked_w !== null) expect(house.asked_w).toBe(sum("percent", "asked_w"));
    // the sum ends the call short of its start, and only a call has an end
    if (house.end_w !== null) {
      expect(house.end_w).toBe(Math.max((house.threshold_w ?? 0) - (house.hysteresis_w ?? 0), 0));
      expect(zonesOf(name).some((zone) => zone["member"] !== null && zone["way"] === "percent")).toBe(true);
    }
    // nobody of a way: no sum of it
    const used = (way: string) => zonesOf(name).some((zone) => zone["way"] === way);
    if (!used("percent")) expect(house.asked_w).toBeNull();
    if (!used("temperature")) expect(house.shortage_fill).toBeNull();
    if (one()["answer"] !== "idle" || one()["reason"] === "too_short" || house.ran) return;
    expect(house.shortage_fill ?? 0).toBeLessThan(1);
    if (house.threshold_w !== null) expect(house.asked_w ?? 0).toBeLessThan(house.threshold_w);
  });

  it("is consistent in each zone", () => {
    for (const zone of zonesOf(name)) {
      const where = `${name} ${String(zone["title"])}`;
      const role = zone["role"];
      if (role === "unreadable" || role === "unsure" || role === "no_percent" || role === "no_way") expect(zone["state"], where).toBeNull();
      expect(zone["state"] === "skipped", where).toBe(["zone_off", "window_open", "cooling"].includes(zone["blocked"] as string));
      if (role === "no_way") expect(zone["way"], where).toBeNull();
      if (((zone["fill"] as number | null) ?? 0) > 0) expect(zone["state"], where).toBe("asks");
      // Only a zone of the call holds it, and only it has a rest or an end.
      if (zone["holds"] === true || zone["to_end"] !== null || zone["end_w"] !== null) expect(zone["member"], where).not.toBeNull();
      for (const key of ["to_end", "end_w"]) if (zone[key] !== null) expect(zone[key] as number, where).toBeGreaterThanOrEqual(0);
    }
  });

  it("is worded in both languages, with no raw key and no {placeholder}", () => {
    for (const language of LANGUAGES) {
      const t = translator(language);
      const ids = [...zonesOf(name).map((zone) => String(zone["id"])), ...(one()["others"] as string[]), "entry-nowhere"];
      for (const control of ["active", "waiting", "unsupported", "taken", "not_configured", "from_the_future"]) {
        const shown = shownOf(name, { control });
        const cards = [houseCard(shown, vt({ state: "on", callers: ["Attic"] }), t, language), ...ids.map((id) => zoneCard(shown, id, t, language))];
        const gauges = shown.kind === "view" ? gaugesOf(shown.view, t, language) : null;
        const texts = [...cards.flatMap(textsOf), ...zoneRowsOf(shown, t, language).flatMap((row) => [row.asks, ...row.under, row.temperature]), ...(gauges?.list ?? []).flatMap((one) => [one.title, one.value, one.caption ?? "", one.label]), gauges?.why ?? ""];
        for (const text of texts) expect(text, `${language} ${control}`).not.toMatch(/\{\w*\}|^(dashboard|entity|issues)\.|undefined|NaN|\[object/);
      }
    }
  });
});

describe("what the panel says of each shared answer", () => {
  const t = translator("en");
  const house = (name: FixtureName, language: Language = "en") => houseCard(shownOf(name), VT_SILENT, translator(language), language);
  const gauges = (name: FixtureName) => (gaugesOf(viewOf(answerOf(name)), t, "en")?.list ?? []).map((one) => [one.title, one.value, one.caption]);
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
    ["idle-held-off", "The boiler is not called", "held_off"],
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

  const FROM_150 = "starts at 150\u00a0W, stops under 100\u00a0W";
  const MARK = "starts at the mark";

  it.each<[FixtureName, (string | null)[][]]>([
    ["heat-together", [["By power", "180\u00a0W", FROM_150], ["By temperature", "too little", MARK]]],
    ["heat-alone", [["By temperature", "enough", MARK]]],
    ["heat-empty-title", [["By power", "990\u00a0W", FROM_150]]],
    ["heat-lasting", [["By power", "100\u00a0W", "starts at 150\u00a0W, held together down to 100\u00a0W"], ["By temperature", "heating", "starts at the mark, the call goes on"]]],
    ["heat-fahrenheit", [["By temperature", "enough", MARK]]],
    ["heat-failed", []],
    ["idle-nothing", [["By power", "0\u00a0W", FROM_150], ["By temperature", "nobody asks", MARK]]],
    ["idle-below-limit", [["By power", "90\u00a0W", FROM_150], ["By temperature", "nobody asks", MARK]]],
    ["idle-custom-limits", [["By power", "300\u00a0W", "starts at 1500\u00a0W together, stops under 1450\u00a0W"], ["By temperature", "too little", MARK]]],
    ["idle-too-short", [["By temperature", "enough", MARK]]],
    ["idle-resting", [["By temperature", "heating", "starts at the mark, the call goes on"]]],
    ["idle-held-off", [["By power", "300\u00a0W", FROM_150], ["By temperature", "enough", MARK]]],
    ["idle-no-power", [["By power", "800\u00a0W", "no power threshold in VT"], ["By temperature", "too little", MARK]]],
    ["idle-no-zones", []],
    ["idle-no-zone-data", [["By temperature", "not known", MARK]]],
    ["idle-all-silent", [["By temperature", "not known", MARK]]],
    ["defer-active-full-zone", [["By temperature", "not known", MARK]]],
    ["defer-not-readable", [["By temperature", "not known", MARK]]],
    ["defer-failed", []],
  ])("%s: the gauges, one for each way in use", (name, expected) => {
    expect(gauges(name)).toEqual(expected);
  });

  it("heat-lasting: until when the zones by power hold the call together, and the rest of the one by temperature", () => {
    expect(house("heat-lasting").limits).toEqual(["Zones by power: until they ask for less than 100\u00a0W together", "Living room: until it is 0.05\u00a0°C warmer"]);
    expect(zone("heat-lasting", "living").why[0]).toBe("0.05\u00a0°C above its setpoint");
    expect(zone("heat-lasting", "living").limits).toContain("The call goes on until it is 0.05\u00a0°C warmer");
    expect(zone("heat-lasting", "bedroom").limits).toEqual(["The zones by power hold the call together until they ask for less than 100\u00a0W"]);
  });

  it("idle-resting: by temperature the call goes on for a zone whose relay is in its pause", () => {
    expect(house("idle-resting").limits).toEqual(["Living room: until it is 0.9\u00a0°C warmer", "Bedroom: only heated along, the call does not wait for it"]);
    expect(house("idle-resting").head.icon).toBe("pause");
  });

  it("idle-held-off: nothing says that the zones are heated or how long the call goes on", () => {
    expect(house("idle-held-off").limits).toEqual([]);
    expect(house("idle-held-off").head.icon).toBe("pause");
    expect(zone("idle-held-off", "living").limits).toEqual(["Starts the boiler by itself from 0.1\u00a0°C below its setpoint"]);
    expect(zone("idle-held-off", "bedroom").limits.join()).not.toMatch(/call goes on|hold the call|Holds the call/);
    for (const name of ["living", "bedroom"]) {
      expect(zone("idle-held-off", name).note).toBe("The entity chosen in the settings holds the heating off");
    }
    expect(zone("idle-resting", "living").note).toBeNull();
    const others = viewOf(answerOf("idle-held-off", { others: ["entry-garage"] }));
    expect(zoneCard({ kind: "view", view: others }, "entry-garage", t, "en").note).toBeNull();
  });

  it.each(LANGUAGES)("idle-held-off (%s): the gauges are as before a burn, the start stays marked", (language) => {
    const words = translator(language);
    const view = viewOf(answerOf("idle-held-off"));
    const held = gaugesOf(view, words, language);
    expect(held?.heading).toBe(words("dashboard.overview.near"));
    for (const one of held?.list ?? []) {
      expect(one.start).toBe(0.5);
      for (const key of ["ran", "warming", "warming_said"]) expect(`${one.value} ${one.caption ?? ""} ${one.label}`).not.toContain(words(`dashboard.overview.gauge.${key}`));
    }
    // The same answer without the hold words the call that goes on.
    const on = gaugesOf(viewOf(answerOf("idle-held-off", { reason: "resting" })), words, language);
    expect(on?.heading).toBe(words("dashboard.overview.until"));
    expect(on?.list.map((one) => one.value)).toContain(words("dashboard.overview.gauge.warming"));
  });

  it("idle-held-off before the boiler has run: the call is said not to have started", () => {
    const house = { ...(answerOf("idle-held-off")["house"] as object), ran: false };
    const card = houseCard({ kind: "view", view: viewOf(answerOf("idle-held-off", { house })) }, VT_SILENT, t, "en");
    expect(card.limits).toEqual(["The boiler has not started yet: the call is taken back at once when the need goes."]);
  });

  it("heat-together: a call the boiler has not started yet, and each zone with what it asks for", () => {
    expect(house("heat-together").limits).toEqual(["The boiler has not started yet: the call is taken back at once when the need goes."]);
    expect(house("heat-together").zones?.counted).toEqual(["Bedroom (90\u00a0W)", "Kitchen (90\u00a0W)", "Living room (0.06\u00a0°C missing)"]);
  });

  it("heat-roles: every zone in the list its role puts it in, and each tile speaks by its role", () => {
    expect(house("heat-roles").zones).toEqual({
      counted: ["Bedroom (90\u00a0W)", "Attic (0.8\u00a0°C missing)"],
      total: 11,
      closed: ["Kitchen"],
      headOff: [],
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
    expect(zone("idle-not-alone", "attic").limits).toEqual(["Never alone, only helps the others"]);
  });

  it("idle-below-limit: the watts of the only open zone, and from how many the boiler starts", () => {
    expect(house("idle-below-limit").limits).toEqual([]);
    expect(zone("idle-below-limit", "hallway")).toMatchObject({
      why: ["Asks for 90\u00a0W of 1000\u00a0W"],
      limits: ["The boiler starts when the zones together ask for 150\u00a0W"],
    });
  });

  it("idle-no-power: the zones without a threshold are named, and the one with watts of its own still calls from them", () => {
    expect(house("idle-no-power").repairs).toEqual(["Versatile Thermostat's power threshold is off"]);
    expect(house("idle-no-power").zones).toMatchObject({ counted: ["Hallway (0.06\u00a0°C missing)"], noPower: ["Bathroom", "Bedroom"] });
    const role = t("entity.sensor.zone_request.state_attributes.role.state.no_power");
    expect(zone("idle-no-power", "bedroom")).toMatchObject({
      head: { icon: "warning", tone: "warning", text: role },
      why: ["Asks for 600\u00a0W of 1000\u00a0W"],
      limits: ["Versatile Thermostat has no power threshold"],
    });
    expect(zone("idle-no-power", "bathroom").limits).toEqual(["Starts the boiler by itself when it asks for 300\u00a0W"]);
    const rows = zoneRowsOf(shownOf("idle-no-power"), t, "en").map((row) => [row.title, row.asks, row.under, row.counts]);
    expect(rows).toEqual([
      ["Bathroom", "200\u00a0W of 1000\u00a0W", ["alone from 300\u00a0W"], false],
      ["Bedroom", "600\u00a0W of 1000\u00a0W", ["no power threshold in VT"], false],
      ["Hallway", "0.06\u00a0°C missing", ["alone from 0.1\u00a0°C"], true],
    ]);
  });

  it("idle-custom-limits: each zone's own limit in its way", () => {
    expect(zone("idle-custom-limits", "living").limits).toEqual(["Starts the boiler by itself from 0.5\u00a0°C below its setpoint"]);
    expect(zone("idle-custom-limits", "bedroom").limits).toEqual([
      "The boiler starts when the zones together ask for 1500\u00a0W",
      "Starts the boiler by itself when it asks for 600\u00a0W",
    ]);
    expect(zone("idle-custom-limits", "bedroom").why).toEqual(["Asks for 300\u00a0W of 1000\u00a0W"]);
  });

  it("heat-roles: a zone that does not count still says what it asks for, under what is in the way", () => {
    const rows = Object.fromEntries(zoneRowsOf(shownOf("heat-roles"), t, "en").map((row) => [row.title, [row.asks, ...row.under]]));
    expect(rows).toEqual({
      Attic: ["0.8\u00a0°C missing", "calls the boiler", "alone from 0.1\u00a0°C"],
      Bedroom: ["90\u00a0W of 1000\u00a0W"],
      Cellar: ["off"],
      "Garden room": ["does not say how much it asks for"],
      Hallway: ["valve open, but not asking", "0.3\u00a0°C missing"],
      Kitchen: ["valve closed", "1000\u00a0W of 1000\u00a0W"],
      Loft: ["way of calling not chosen"],
      Nursery: ["not known if open", "400\u00a0W of 1000\u00a0W"],
      Pantry: ["not asking"],
      Porch: ["cannot be read", "Not reached through Versatile Thermostat"],
      Study: ["thermometer silent", "Temperature too old"],
    });
  });

  it("heat-fahrenheit: figures in °F, never converted", () => {
    expect(zone("heat-fahrenheit", "bedroom").why[0]).toBe("0.11\u00a0°F below its setpoint");
    expect(JSON.stringify([house("heat-fahrenheit"), zoneRowsOf(shownOf("heat-fahrenheit"), t, "en")])).not.toContain("°C");
  });

  it("the answers Versatile Thermostat decides, and the one another plugin decides", () => {
    expect(house("heat-failed").zones).toBeNull();
    expect(house("defer-failed").why).toBe("The check failed");
    expect(house("defer-not-readable").why).toBe("Versatile Thermostat cannot be read");
    expect(house("defer-active-full-zone").limits).toEqual([]);
    expect(house("heat-control-taken").decides?.text).toBe("This answer is not used: another plugin decides");
    expect(house("heat-control-taken").limits).toEqual([]);
    expect(house("heat-empty-title").zones?.counted).toEqual(["entry-loft (990\u00a0W)"]);
  });
});
