// The seven alerts and the thermostats the zones tile reads from Home Assistant's own states (plan J
// §D.7). Written from the plan's table: each alert on the state Versatile Thermostat 13.0.2 publishes,
// then with every attribute it reads missing, null or of a wrong type (no alert, no crash); which
// `climate` entities are Versatile Thermostat's; what each one is doing; its entry and its name.
import type { Hass } from "@vtherm/dashboard-sdk";
import { describe, expect, it } from "vitest";
import { alertKind, alertsOf, vtThermostats, type AlertId } from "../src/alerts";

type Attributes = Record<string, unknown>;

/** The attributes of a healthy Versatile Thermostat 13.0.2 `climate` entity: every part the alerts read
 * is there, with the values it has when nothing is wrong. */
function healthy(): Attributes {
  return {
    friendly_name: "Living room",
    hvac_action: "idle",
    is_ready: true,
    configuration: { is_used_by_central_boiler: true },
    is_safety_configured: true,
    safety_manager: { safety_state: "off", safety_delay_min: 60 },
    is_heating_failure_detection_configured: true,
    heating_failure_detection_manager: { heating_failure_state: "off", cooling_failure_state: "off" },
    specific_states: {
      is_on: true,
      is_device_active: false,
      messages: [],
      unavailable_underlying_entities: [],
      inhibition: { inhibited: false },
    },
  };
}

/** `healthy()` with a path set (dot-separated), `undefined` meaning the attribute is removed. */
function with_(path: string, value: unknown, base: Attributes = healthy()): Attributes {
  const parts = path.split(".");
  let at: Attributes = base;
  for (const part of parts.slice(0, -1)) at = at[part] as Attributes;
  const last = parts[parts.length - 1] as string;
  if (value === undefined) delete at[last];
  else at[last] = value;
  return base;
}

describe("a healthy thermostat carries no alert", () => {
  it("as Versatile Thermostat 13.0.2 publishes it", () => {
    expect(alertsOf(healthy())).toEqual([]);
  });

  it("with the other states its managers have: unknown, unavailable, off", () => {
    for (const state of ["off", "unknown", "unavailable"]) {
      let attributes = with_("safety_manager.safety_state", state);
      attributes = with_("heating_failure_detection_manager.heating_failure_state", state, attributes);
      attributes = with_("heating_failure_detection_manager.cooling_failure_state", state, attributes);
      expect(alertsOf(attributes), state).toEqual([]);
    }
  });

  it("with the messages that are not alerts (the target's reasons)", () => {
    const attributes = with_("specific_states.messages", ["target_temp_power", "target_temp_window_eco", "target_temp_central_mode"]);
    expect(alertsOf(attributes)).toEqual([]);
  });
});

/** Each row of the plan's table: the id, its kind, and the states of 13.0.2 that carry it. */
const ROWS: { id: AlertId; kind: "error" | "warning"; states: [string, Attributes][] }[] = [
  {
    id: "safety_detected",
    kind: "error",
    states: [
      ["in the messages", with_("specific_states.messages", ["safety_detected"])],
      ["the safety manager on", with_("safety_manager.safety_state", "on")],
    ],
  },
  {
    id: "heating_failure",
    kind: "error",
    states: [["the heating failure detector on", with_("heating_failure_detection_manager.heating_failure_state", "on")]],
  },
  {
    id: "cooling_failure",
    kind: "error",
    states: [["the cooling failure detector on", with_("heating_failure_detection_manager.cooling_failure_state", "on")]],
  },
  {
    id: "underlying_unavailable",
    kind: "error",
    states: [
      ["in the messages", with_("specific_states.messages", ["underlying_unavailable"])],
      ["a list of unavailable entities", with_("specific_states.unavailable_underlying_entities", ["switch.some_heater"])],
    ],
  },
  {
    id: "overpowering_detected",
    kind: "warning",
    states: [["in the messages", with_("specific_states.messages", ["overpowering_detected"])]],
  },
  {
    id: "not_ready",
    kind: "warning",
    states: [
      ["`not_ready` in the messages", with_("specific_states.messages", ["not_ready"])],
      ["`not_initialized` in the messages", with_("specific_states.messages", ["not_initialized"])],
      ["`is_ready` false", with_("is_ready", false)],
    ],
  },
  {
    id: "inhibition",
    kind: "warning",
    states: [["inhibited", with_("specific_states.inhibition", { inhibited: true })]],
  },
];

describe("each alert of the plan's table, on the state Versatile Thermostat 13.0.2 publishes", () => {
  for (const row of ROWS) {
    for (const [how, attributes] of row.states) {
      it(`${row.id} (${row.kind}): ${how}`, () => {
        expect(alertsOf(attributes)).toEqual([row.id]);
        expect(alertKind(row.id)).toBe(row.kind);
      });
    }
  }

  it("the kinds are as the plan says: four errors, three warnings", () => {
    expect(ROWS.filter((row) => row.kind === "error").map((row) => row.id)).toEqual([
      "safety_detected",
      "heating_failure",
      "cooling_failure",
      "underlying_unavailable",
    ]);
    expect(ROWS.filter((row) => row.kind === "warning")).toHaveLength(3);
  });

  it("an alert said twice (in the messages and in its manager) is one alert", () => {
    let attributes = with_("specific_states.messages", ["safety_detected", "safety_detected"]);
    attributes = with_("safety_manager.safety_state", "on", attributes);
    expect(alertsOf(attributes)).toEqual(["safety_detected"]);
  });

  it("the alerts come errors first, in the plan's order, whatever order the messages are in", () => {
    let attributes = with_("specific_states.messages", ["not_ready", "overpowering_detected", "underlying_unavailable", "safety_detected"]);
    attributes = with_("specific_states.inhibition", { inhibited: true }, attributes);
    attributes = with_("heating_failure_detection_manager.cooling_failure_state", "on", attributes);
    expect(alertsOf(attributes)).toEqual([
      "safety_detected",
      "cooling_failure",
      "underlying_unavailable",
      "overpowering_detected",
      "not_ready",
      "inhibition",
    ]);
  });

  it("all seven at once", () => {
    let attributes = with_("specific_states.messages", ["safety_detected", "underlying_unavailable", "overpowering_detected", "not_ready"]);
    attributes = with_("heating_failure_detection_manager", { heating_failure_state: "on", cooling_failure_state: "on" }, attributes);
    attributes = with_("specific_states.inhibition", { inhibited: true }, attributes);
    expect(alertsOf(attributes)).toEqual(ROWS.map((row) => row.id));
  });
});

describe("an attribute missing, null or of a wrong type: no alert, no crash", () => {
  const WRONG: [string, unknown][] = [
    ["missing", undefined],
    ["null", null],
    ["a text", "on"],
    ["a number", 1],
    ["true", true],
    ["a list", ["on"]],
    ["an empty object", {}],
  ];

  // The top-level parts the alerts read, each broken whole, on every state that carries an alert.
  it.each(["specific_states", "safety_manager", "heating_failure_detection_manager"])("%s, whole: no crash, only known ids", (name) => {
    const known = ROWS.map((row) => row.id);
    for (const [how, value] of WRONG) {
      for (const [id, sick] of ROWS.flatMap((row) => row.states.map(([, state]) => [row.id, state] as const))) {
        const attributes = structuredClone(sick);
        if (value === undefined) delete attributes[name];
        else attributes[name] = value;
        const found = alertsOf(attributes);
        for (const alert of found) expect(known, `${name} ${how} on ${id}`).toContain(alert);
      }
    }
  });

  it("the part that carries the alert broken: the alert is gone, not guessed", () => {
    for (const [how, value] of WRONG) {
      expect(alertsOf(with_("specific_states", value, with_("safety_manager.safety_state", "on"))), how).toEqual(["safety_detected"]);
      expect(alertsOf(with_("safety_manager", value, with_("specific_states.messages", ["safety_detected"]))), how).toEqual(["safety_detected"]);
      expect(alertsOf(with_("specific_states", value, with_("specific_states.messages", ["safety_detected"]))), how).toEqual([]);
      expect(alertsOf(with_("heating_failure_detection_manager", value, with_("heating_failure_detection_manager.heating_failure_state", "on"))), how).toEqual([]);
    }
  });

  it("safety_detected: the manager's state is a wrong type, and the messages are not there", () => {
    for (const [how, value] of WRONG) {
      if (value === "on") continue; // a text "on" is what it publishes
      expect(alertsOf(with_("safety_manager.safety_state", value)), how).toEqual([]);
      expect(alertsOf(with_("safety_manager", value)), `manager ${how}`).toEqual([]);
    }
    expect(alertsOf(with_("safety_manager.safety_state", true))).toEqual([]);
    expect(alertsOf(with_("safety_manager.safety_state", "ON"))).toEqual([]);
  });

  it("heating_failure and cooling_failure: the state is a wrong type", () => {
    for (const [how, value] of WRONG) {
      if (value === "on") continue;
      expect(alertsOf(with_("heating_failure_detection_manager.heating_failure_state", value)), `heating ${how}`).toEqual([]);
      expect(alertsOf(with_("heating_failure_detection_manager.cooling_failure_state", value)), `cooling ${how}`).toEqual([]);
      expect(alertsOf(with_("heating_failure_detection_manager", value)), `manager ${how}`).toEqual([]);
    }
  });

  it("heating failure does not say cooling failure, nor the other way", () => {
    expect(alertsOf(with_("heating_failure_detection_manager.heating_failure_state", "on"))).not.toContain("cooling_failure");
    expect(alertsOf(with_("heating_failure_detection_manager.cooling_failure_state", "on"))).not.toContain("heating_failure");
  });

  it("underlying_unavailable: the list is empty, missing, null or not a list", () => {
    for (const [how, value] of WRONG) {
      if (Array.isArray(value)) continue; // a list with something in it is a list of unavailable entities
      expect(alertsOf(with_("specific_states.unavailable_underlying_entities", value)), how).toEqual([]);
    }
    expect(alertsOf(with_("specific_states.unavailable_underlying_entities", "switch.heater"))).toEqual([]);
    expect(alertsOf(with_("specific_states.unavailable_underlying_entities", []))).toEqual([]);
  });

  it("the messages are missing, null, a text or a number: no alert from them", () => {
    for (const [how, value] of WRONG) {
      expect(alertsOf(with_("specific_states.messages", value)), how).toEqual([]);
    }
    // A text that merely contains an alert's id is not a list of messages.
    expect(alertsOf(with_("specific_states.messages", "safety_detected"))).toEqual([]);
    expect(alertsOf(with_("specific_states.messages", "overpowering_detected, not_ready"))).toEqual([]);
  });

  it("the messages are a list with things that are not texts in it: the texts still count, nothing crashes", () => {
    const attributes = with_("specific_states.messages", [null, 5, {}, ["safety_detected"], "overpowering_detected"]);
    expect(alertsOf(attributes)).toEqual(["overpowering_detected"]);
  });

  it("not_ready: `is_ready` is missing, null or not a flag: not an alert", () => {
    for (const [how, value] of WRONG) {
      expect(alertsOf(with_("is_ready", value)), how).toEqual([]);
    }
    expect(alertsOf(with_("is_ready", 0))).toEqual([]);
    expect(alertsOf(with_("is_ready", "false"))).toEqual([]);
    expect(alertsOf(with_("is_ready", ""))).toEqual([]);
  });

  it("inhibition: missing, null, not an object, or `inhibited` of another type", () => {
    for (const [how, value] of WRONG) {
      expect(alertsOf(with_("specific_states.inhibition", value)), how).toEqual([]);
    }
    for (const bad of [null, "true", 1, "yes", [true], {}, undefined]) {
      expect(alertsOf(with_("specific_states.inhibition", { inhibited: bad })), String(bad)).toEqual([]);
    }
  });

  it("a thermostat that is inhibited but whose `inhibited` is false is no alert", () => {
    expect(alertsOf(with_("specific_states.inhibition", { inhibited: false, reason: "plugin" }))).toEqual([]);
  });

  it.each([null, undefined, "climate", 5, true, [], ["safety_detected"], () => ({})])("attributes that are not an object: %s", (bad) => {
    expect(alertsOf(bad)).toEqual([]);
  });

  it("an empty object", () => {
    expect(alertsOf({})).toEqual([]);
  });

});

describe("an alert this page does not know", () => {
  it("a message it has no row for is not an alert, whatever it is called", () => {
    const attributes = with_("specific_states.messages", ["something_new_in_a_later_version", "target_temp_power"]);
    expect(alertsOf(attributes)).toEqual([]);
  });

  it("an unknown message beside a known one: only the known one", () => {
    const attributes = with_("specific_states.messages", ["something_new", "overpowering_detected"]);
    expect(alertsOf(attributes)).toEqual(["overpowering_detected"]);
  });

  it("an attribute a later version adds is not read", () => {
    const attributes = healthy();
    attributes["window_failure_manager"] = { window_failure_state: "on" };
    attributes["specific_states"] = { ...(attributes["specific_states"] as Attributes), new_alert: true };
    expect(alertsOf(attributes)).toEqual([]);
  });

  it("the result is only ever among the seven ids", () => {
    const attributes = with_("specific_states.messages", ["safety_detected", "x", "y"]);
    for (const id of alertsOf(attributes)) expect(ROWS.map((row) => row.id)).toContain(id);
  });
});

// ---------------------------------------------------------------------------------- the thermostats

interface Spec {
  state?: string;
  attributes?: Attributes;
  platform?: string | null;
  device?: string | null;
}

/** A `hass` with the given `climate` (or other) entities. `platform: null` leaves the entity out of the registry. */
function hassOf(entities: Record<string, Spec>, options: { registry?: boolean; devices?: Record<string, unknown> } = {}): Hass {
  const states: Record<string, unknown> = {};
  const registry: Record<string, unknown> = {};
  for (const [id, spec] of Object.entries(entities)) {
    states[id] = { entity_id: id, state: spec.state ?? "heat", attributes: spec.attributes ?? healthy() };
    if (spec.platform !== null) {
      registry[id] = { entity_id: id, platform: spec.platform ?? "versatile_thermostat", device_id: spec.device ?? null };
    }
  }
  const hass: Record<string, unknown> = { states, language: "en" };
  if (options.registry !== false) hass["entities"] = registry;
  if (options.devices !== undefined) hass["devices"] = options.devices;
  return hass as unknown as Hass;
}

describe("which climate entities are Versatile Thermostat's", () => {
  it("those the entity registry gives to `versatile_thermostat`", () => {
    const found = vtThermostats(hassOf({ "climate.a": {}, "climate.b": {} }));
    expect(found.map((one) => one.entityId)).toEqual(["climate.a", "climate.b"]);
  });

  it("not a climate entity of another integration, however it looks", () => {
    const found = vtThermostats(
      hassOf({
        "climate.mine": {},
        "climate.generic": { platform: "generic_thermostat", attributes: { friendly_name: "Other", hvac_action: "heating" } },
        // The attributes only Versatile Thermostat publishes, on an entity another integration owns.
        "climate.imitation": { platform: "demo" },
      }),
    );
    expect(found.map((one) => one.entityId)).toEqual(["climate.mine"]);
  });

  it("not another kind of entity of Versatile Thermostat's own", () => {
    const found = vtThermostats(
      hassOf({
        "climate.mine": {},
        "sensor.mine_power": { state: "12" },
        "binary_sensor.central_boiler": { state: "on" },
        "switch.mine_heater": { platform: "versatile_thermostat", state: "on" },
        "select.central_mode": { state: "Auto" },
      }),
    );
    expect(found.map((one) => one.entityId)).toEqual(["climate.mine"]);
  });

  it("where the registry says nothing of the entity, by the attributes only Versatile Thermostat publishes", () => {
    const found = vtThermostats(hassOf({ "climate.known": { platform: null }, "climate.other": { platform: null, attributes: { friendly_name: "Other" } } }));
    expect(found.map((one) => one.entityId)).toEqual(["climate.known"]);
  });

  it("where Home Assistant gives no registry at all, by the same attributes", () => {
    const hass = hassOf({ "climate.known": {}, "climate.other": { attributes: { hvac_action: "heating" } } }, { registry: false });
    expect(vtThermostats(hass).map((one) => one.entityId)).toEqual(["climate.known"]);
  });

  it("attributes that are nearly Versatile Thermostat's are not enough", () => {
    const noFlag = healthy();
    noFlag["configuration"] = {};
    const flagText = healthy();
    flagText["configuration"] = { is_used_by_central_boiler: "true" };
    const noSpecific = healthy();
    delete noSpecific["specific_states"];
    const found = vtThermostats(
      hassOf(
        { "climate.a": { platform: null, attributes: noFlag }, "climate.b": { platform: null, attributes: flagText }, "climate.c": { platform: null, attributes: noSpecific } },
        { registry: false },
      ),
    );
    expect(found).toEqual([]);
  });

  it("a thermostat outside the boiler's control is Versatile Thermostat's all the same", () => {
    const attributes = healthy();
    attributes["configuration"] = { is_used_by_central_boiler: false };
    expect(vtThermostats(hassOf({ "climate.outside": { attributes } })).map((one) => one.entityId)).toEqual(["climate.outside"]);
  });

  it("the registry's platform of a wrong type is as no platform", () => {
    const hass = hassOf({ "climate.a": {} });
    (hass.entities as unknown as Record<string, Record<string, unknown>>)["climate.a"]!["platform"] = 5;
    expect(vtThermostats(hass).map((one) => one.entityId)).toEqual(["climate.a"]);
  });
});

describe("no thermostat, or no usable states", () => {
  it.each([undefined, null, {}, { states: null }, { states: "none" }, { states: [] }, { states: {} }, { states: { "climate.a": null } }])("hass: %j", (bad) => {
    expect(vtThermostats(bad as unknown as Hass)).toEqual([]);
  });

  it("states of a wrong shape are passed over, the right ones kept", () => {
    const hass = hassOf({ "climate.good": {} });
    const states = hass.states as unknown as Record<string, unknown>;
    states["climate.null"] = null;
    states["climate.text"] = "heat";
    states["climate.list"] = [];
    states["climate.noattr"] = { entity_id: "climate.noattr", state: "heat" };
    states["climate.attr_null"] = { entity_id: "climate.attr_null", state: "heat", attributes: null };
    expect(vtThermostats(hass).map((one) => one.entityId)).toEqual(["climate.good"]);
  });

  it("an entities registry that is not an object, or devices that are not", () => {
    const hass = hassOf({ "climate.a": {} }, { registry: false });
    (hass as unknown as Record<string, unknown>)["entities"] = "oops";
    (hass as unknown as Record<string, unknown>)["devices"] = 5;
    const found = vtThermostats(hass);
    expect(found).toHaveLength(1);
    expect(found[0]?.entryId).toBeNull();
  });
});

describe("what each thermostat is doing", () => {
  const doing = (state: string, attributes: Attributes = {}): string | undefined =>
    vtThermostats(hassOf({ "climate.a": { state, attributes: { ...healthy(), ...attributes } } }))[0]?.condition;

  it("heating: it is on and its action is heating", () => {
    expect(doing("heat", { hvac_action: "heating" })).toBe("heating");
    expect(doing("auto", { hvac_action: "heating" })).toBe("heating");
  });

  it("not heating: on, but its action is anything else", () => {
    for (const action of ["idle", "cooling", "off", "fan", "drying", null, 5, undefined]) {
      expect(doing("heat", { hvac_action: action }), String(action)).toBe("idle");
    }
    expect(doing("cool", { hvac_action: "cooling" })).toBe("idle");
  });

  it("off, whatever its action says", () => {
    expect(doing("off", { hvac_action: "heating" })).toBe("off");
    expect(doing("off", { hvac_action: "off" })).toBe("off");
  });

  it("unavailable or unknown: unavailable, whatever its action says", () => {
    expect(doing("unavailable", { hvac_action: "heating" })).toBe("unavailable");
    expect(doing("unknown", { hvac_action: "heating" })).toBe("unavailable");
  });

  it("a state that is not a text is unavailable, not guessed", () => {
    const hass = hassOf({ "climate.a": {} });
    (hass.states["climate.a"] as unknown as Record<string, unknown>)["state"] = null;
    expect(vtThermostats(hass)[0]?.condition).toBe("unavailable");
  });

  it("an unavailable thermostat has no alert, however its last attributes read", () => {
    const sick = with_("specific_states.messages", ["safety_detected", "underlying_unavailable"]);
    const found = vtThermostats(hassOf({ "climate.a": { state: "unavailable", attributes: sick }, "climate.b": { state: "unknown", attributes: sick } }));
    expect(found.map((one) => one.condition)).toEqual(["unavailable", "unavailable"]);
    expect(found.map((one) => one.alerts)).toEqual([[], []]);
  });

  it("an off thermostat keeps its alerts", () => {
    const sick = with_("specific_states.messages", ["not_ready"]);
    expect(vtThermostats(hassOf({ "climate.a": { state: "off", attributes: sick } }))[0]?.alerts).toEqual(["not_ready"]);
  });

  it("carries the alerts of its own attributes, in the plan's order", () => {
    const sick = with_("specific_states.messages", ["not_ready", "safety_detected"]);
    expect(vtThermostats(hassOf({ "climate.a": { attributes: sick } }))[0]?.alerts).toEqual(["safety_detected", "not_ready"]);
  });
});

describe("a thermostat's name and its configuration entry", () => {
  it("the name is the entity's friendly name, else its id", () => {
    const named = vtThermostats(hassOf({ "climate.a": { attributes: { ...healthy(), friendly_name: "Hall" } } }))[0];
    expect(named?.title).toBe("Hall");
    for (const bad of [undefined, null, "", "   ", 5, ["Hall"], {}]) {
      const found = vtThermostats(hassOf({ "climate.a": { attributes: { ...healthy(), friendly_name: bad } } }))[0];
      expect(found?.title, String(bad)).toBe("climate.a");
    }
  });

  it("the name is kept as it is: markup in it stays markup text", () => {
    const name = "<img src=x onerror=alert(1)> & \"Zone\"";
    expect(vtThermostats(hassOf({ "climate.a": { attributes: { ...healthy(), friendly_name: name } } }))[0]?.title).toBe(name);
  });

  it("sorted by name, then by id, whatever order the states come in", () => {
    const hass = hassOf({
      "climate.z": { attributes: { ...healthy(), friendly_name: "Attic" } },
      "climate.b": { attributes: { ...healthy(), friendly_name: "Garage" } },
      "climate.a": { attributes: { ...healthy(), friendly_name: "Garage" } },
      "climate.c": { attributes: { ...healthy(), friendly_name: "Bath" } },
    });
    expect(vtThermostats(hass).map((one) => one.entityId)).toEqual(["climate.z", "climate.c", "climate.a", "climate.b"]);
  });

  it("the entry is the one the device's Versatile Thermostat identifier names", () => {
    const hass = hassOf(
      { "climate.a": { device: "dev-a" }, "climate.b": { device: "dev-b" }, "climate.c": { device: null }, "climate.d": { device: "dev-missing" } },
      {
        devices: {
          "dev-a": { id: "dev-a", identifiers: [["other", "x"], ["versatile_thermostat", "entry-a"]] },
          "dev-b": { id: "dev-b", identifiers: [["other", "entry-b"]] },
        },
      },
    );
    const entries = Object.fromEntries(vtThermostats(hass).map((one) => [one.entityId, one.entryId]));
    expect(entries).toEqual({ "climate.a": "entry-a", "climate.b": null, "climate.c": null, "climate.d": null });
  });

  it("identifiers of a wrong shape give no entry, and no crash", () => {
    for (const identifiers of [undefined, null, "versatile_thermostat", [null], [["versatile_thermostat"]], [["versatile_thermostat", 5]], [[]]]) {
      const hass = hassOf({ "climate.a": { device: "dev-a" } }, { devices: { "dev-a": { id: "dev-a", identifiers } } });
      expect(vtThermostats(hass)[0]?.entryId, JSON.stringify(identifiers)).toBeNull();
    }
  });

  it("without the device registry (an older Home Assistant) there is no entry, and the thermostat is still there", () => {
    const found = vtThermostats(hassOf({ "climate.a": { device: "dev-a" } }));
    expect(found).toHaveLength(1);
    expect(found[0]?.entryId).toBeNull();
  });
});
