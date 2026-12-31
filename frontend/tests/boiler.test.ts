// What Versatile Thermostat says of its central boiler, read in the browser from the entities of its
// central device (plan H §15.2): the figures as its own tile reads them, and "not known" for anything
// that is missing, unavailable or of a wrong type. Never an exception, never a guess.
import type { CentralContext, Hass } from "@vtherm/dashboard-sdk";
import { createFakeHass, type FakeHass } from "@vtherm/dashboard-sdk/testing";
import { describe, expect, it } from "vitest";
import { vtBoiler } from "../src/boiler";

const ENTRY = "central-entry";
const CENTRAL: CentralContext = { entryId: ENTRY, values: {} };

const BOILER = "binary_sensor.central_boiler_state";
const COUNT = "sensor.devices_active";
const POWER = "sensor.power_active";

const NOTHING = {
  present: false,
  state: "unknown",
  notReady: false,
  startsIn: null,
  count: null,
  countThreshold: null,
  power: null,
  powerThreshold: null,
  powerUnit: "",
  callers: null,
};

interface Setup {
  boiler?: string | null;
  attributes?: Record<string, unknown>;
  count?: string | null;
  power?: string | null;
  powerAttributes?: Record<string, unknown>;
}

/** A Home Assistant with Versatile Thermostat's central device and its three entities. A `null` is an
 * entity that is registered but has no state; an `undefined` field leaves the entity out. */
function hassWith(setup: Setup = {}): FakeHass {
  const hass = createFakeHass();
  hass.setDevice({ id: "dev-central", identifiers: [["versatile_thermostat", ENTRY]] });
  const entity = (entity_id: string, translation_key: string) =>
    hass.setEntity({ entity_id, device_id: "dev-central", platform: "versatile_thermostat", translation_key });
  if (setup.boiler !== undefined) {
    entity(BOILER, "central_boiler_state");
    if (setup.boiler !== null) hass.setState(BOILER, setup.boiler, setup.attributes ?? {});
  }
  if (setup.count !== undefined) {
    entity(COUNT, "nb_device_active_boiler");
    if (setup.count !== null) hass.setState(COUNT, setup.count);
  }
  if (setup.power !== undefined) {
    entity(POWER, "total_power_active_boiler");
    if (setup.power !== null) hass.setState(POWER, setup.power, setup.powerAttributes ?? {});
  }
  return hass;
}

const manager = (extra: Record<string, unknown> = {}) => ({
  central_boiler_manager: {
    activation_scheduled: false,
    delayed_activation_sec: 0,
    nb_active_device_for_boiler_threshold: 2,
    total_power_active_for_boiler_threshold: 1500,
    ...extra,
  },
  is_central_boiler_configured: true,
  is_central_boiler_ready: true,
});

describe("vtBoiler, what Versatile Thermostat says", () => {
  it("reads the boiler on, with its counts, power and thresholds", () => {
    const hass = hassWith({
      boiler: "on",
      attributes: manager(),
      count: "3",
      power: "1800.5",
      powerAttributes: { unit_of_measurement: "W" },
    });
    expect(vtBoiler(hass, CENTRAL)).toEqual({
      present: true,
      state: "on",
      notReady: false,
      startsIn: null,
      count: 3,
      countThreshold: 2,
      power: 1800.5,
      powerThreshold: 1500,
      powerUnit: "W",
      callers: null,
    });
  });

  it("reads the boiler off", () => {
    expect(vtBoiler(hassWith({ boiler: "off", attributes: manager() }), CENTRAL).state).toBe("off");
  });

  it("says the boiler is not ready only when Versatile Thermostat says so", () => {
    const notReady = vtBoiler(hassWith({ boiler: "off", attributes: { ...manager(), is_central_boiler_ready: false } }), CENTRAL);
    expect(notReady.notReady).toBe(true);
    expect(vtBoiler(hassWith({ boiler: "off", attributes: manager() }), CENTRAL).notReady).toBe(false);
    expect(vtBoiler(hassWith({ boiler: "off", attributes: {} }), CENTRAL).notReady).toBe(false);
  });

  it("gives the start delay only while a start is scheduled", () => {
    const scheduled = hassWith({ boiler: "off", attributes: manager({ activation_scheduled: true, delayed_activation_sec: 45 }) });
    expect(vtBoiler(scheduled, CENTRAL).startsIn).toBe(45);
    const idle = hassWith({ boiler: "off", attributes: manager({ activation_scheduled: false, delayed_activation_sec: 45 }) });
    expect(vtBoiler(idle, CENTRAL).startsIn).toBeNull();
  });

  it("reads a threshold of 0 as 0, not as unknown", () => {
    const hass = hassWith({ boiler: "on", attributes: manager({ nb_active_device_for_boiler_threshold: 0, total_power_active_for_boiler_threshold: 0 }) });
    expect(vtBoiler(hass, CENTRAL)).toMatchObject({ countThreshold: 0, powerThreshold: 0 });
  });

  it("reads the unit of the power as Versatile Thermostat gives it", () => {
    const hass = hassWith({ boiler: "on", power: "1.8", powerAttributes: { unit_of_measurement: "kW" } });
    expect(vtBoiler(hass, CENTRAL)).toMatchObject({ power: 1.8, powerUnit: "kW" });
  });

  it("follows the entities when they change", () => {
    const hass = hassWith({ boiler: "off", attributes: manager(), count: "0" });
    expect(vtBoiler(hass, CENTRAL)).toMatchObject({ state: "off", count: 0 });
    hass.setState(BOILER, "on", manager());
    hass.setState(COUNT, "4");
    expect(vtBoiler(hass, CENTRAL)).toMatchObject({ state: "on", count: 4 });
  });

  it("reads only the central device of the entry it is given", () => {
    const hass = hassWith({ boiler: "off", attributes: manager() });
    hass.setDevice({ id: "dev-other", identifiers: [["versatile_thermostat", "another-entry"]] });
    hass.setEntity({ entity_id: "binary_sensor.other_boiler", device_id: "dev-other", translation_key: "central_boiler_state" });
    hass.setState("binary_sensor.other_boiler", "on", manager());
    expect(vtBoiler(hass, CENTRAL).state).toBe("off");
    expect(vtBoiler(hass, { entryId: "another-entry", values: {} }).state).toBe("on");
  });

  it("does not take a device of another integration for Versatile Thermostat's", () => {
    const hass = createFakeHass();
    hass.setDevice({ id: "dev-x", identifiers: [["some_other_integration", ENTRY]] });
    hass.setEntity({ entity_id: BOILER, device_id: "dev-x", translation_key: "central_boiler_state" });
    hass.setState(BOILER, "on", manager());
    expect(vtBoiler(hass, CENTRAL)).toEqual(NOTHING);
  });
});

describe("vtBoiler, what is not known", () => {
  it.each(["unknown", "unavailable", "", "ON", "heating", "1"])("takes the boiler state %j as not known", (state) => {
    expect(vtBoiler(hassWith({ boiler: state, attributes: manager() }), CENTRAL).state).toBe("unknown");
  });

  it("knows nothing without Home Assistant's state, the central context or both", () => {
    expect(vtBoiler(undefined, undefined)).toEqual(NOTHING);
    expect(vtBoiler(hassWith({ boiler: "on" }), undefined)).toEqual(NOTHING);
    expect(vtBoiler(undefined, CENTRAL)).toEqual(NOTHING);
  });

  it.each<[string, unknown]>([
    ["an empty entry id", ""],
    ["an entry id that is a number", 7],
    ["an entry id that is null", null],
    ["no entry id", undefined],
  ])("knows nothing with %s", (_label, entryId) => {
    const central = { entryId, values: {} } as unknown as CentralContext;
    expect(vtBoiler(hassWith({ boiler: "on", attributes: manager() }), central)).toEqual(NOTHING);
  });

  it("knows nothing of an entry that has no device", () => {
    expect(vtBoiler(hassWith({ boiler: "on", attributes: manager() }), { entryId: "no-such-entry", values: {} })).toEqual(NOTHING);
  });

  it("knows nothing without the registries", () => {
    const bare = createFakeHass();
    bare.setState(BOILER, "on", manager());
    expect(vtBoiler(bare, CENTRAL)).toEqual(NOTHING);
    const noEntities = createFakeHass();
    noEntities.setDevice({ id: "dev-central", identifiers: [["versatile_thermostat", ENTRY]] });
    expect(vtBoiler(noEntities, CENTRAL)).toEqual(NOTHING);
  });

  it("knows nothing when the central device has none of the three entities", () => {
    expect(vtBoiler(hassWith(), CENTRAL)).toEqual(NOTHING);
  });

  it("knows nothing of an entity that is in the registry but has no state", () => {
    expect(vtBoiler(hassWith({ boiler: null, count: null, power: null }), CENTRAL)).toEqual(NOTHING);
  });

  // Whether Versatile Thermostat's boiler is there (plan H §15.8 item 3): its entity is known to the tile,
  // whatever its state says. Only then may the page name Versatile Thermostat's thresholds as deciding.
  it.each(["on", "off", "unknown", "unavailable"])("takes the boiler as there when its state is %j", (state) => {
    expect(vtBoiler(hassWith({ boiler: state, attributes: manager() }), CENTRAL).present).toBe(true);
  });

  it("does not take the boiler as there when only the count and the power are", () => {
    const hass = hassWith({ count: "2", power: "100", powerAttributes: { unit_of_measurement: "W" } });
    expect(vtBoiler(hass, CENTRAL)).toMatchObject({ present: false, count: 2, power: 100 });
  });

  it("does not take the boiler as there when its entity has no state, or its state is not a text", () => {
    expect(vtBoiler(hassWith({ boiler: null }), CENTRAL).present).toBe(false);
    const base = hassWith({ boiler: "on", attributes: manager() });
    const broken = { ...base, states: { [BOILER]: { state: 1, attributes: {} } } } as unknown as Hass;
    expect(vtBoiler(broken, CENTRAL).present).toBe(false);
  });

  it("does not take the boiler of another entry or of another integration as there", () => {
    const hass = hassWith({ boiler: "on", attributes: manager() });
    expect(vtBoiler(hass, { entryId: "another-entry", values: {} }).present).toBe(false);
    expect(vtBoiler(undefined, CENTRAL).present).toBe(false);
  });

  it("takes an unavailable count and power as not known", () => {
    const hass = hassWith({ boiler: "on", attributes: manager(), count: "unavailable", power: "unavailable" });
    expect(vtBoiler(hass, CENTRAL)).toMatchObject({ count: null, power: null });
  });

  it.each(["unknown", "unavailable", "", "  ", "abc", "NaN", "Infinity", "-Infinity", "1,5"])("takes the count and power %j as not known", (value) => {
    expect(vtBoiler(hassWith({ count: value, power: value }), CENTRAL)).toMatchObject({ count: null, power: null });
  });

  it("takes attributes that are missing as not known, and keeps the state", () => {
    const hass = hassWith({ boiler: "on", attributes: {} });
    expect(vtBoiler(hass, CENTRAL)).toEqual({ ...NOTHING, present: true, state: "on" });
  });

  it.each<[string, unknown]>([
    ["null", null],
    ["a text", "x"],
    ["a number", 3],
    ["a list", [1, 2]],
  ])("takes the manager's attributes as %s for not known", (_label, value) => {
    const hass = hassWith({ boiler: "on", attributes: { is_central_boiler_ready: true, central_boiler_manager: value } });
    expect(vtBoiler(hass, CENTRAL)).toEqual({ ...NOTHING, present: true, state: "on" });
  });

  it.each<[string, unknown]>([
    ["a text", "2"],
    ["NaN", Number.NaN],
    ["infinity", Number.POSITIVE_INFINITY],
    ["null", null],
    ["a list", [2]],
    ["an object", { n: 2 }],
    ["true", true],
  ])("takes a threshold that is %s as not known", (_label, value) => {
    const attributes = manager({
      nb_active_device_for_boiler_threshold: value,
      total_power_active_for_boiler_threshold: value,
      activation_scheduled: true,
      delayed_activation_sec: value,
    });
    expect(vtBoiler(hassWith({ boiler: "on", attributes }), CENTRAL)).toMatchObject({
      countThreshold: null,
      powerThreshold: null,
      startsIn: null,
    });
  });

  it.each<[string, unknown]>([
    ["a text", "true"],
    ["1", 1],
    ["null", null],
  ])("does not take a schedule flag that is %s for a scheduled start", (_label, flag) => {
    const attributes = manager({ activation_scheduled: flag, delayed_activation_sec: 30 });
    expect(vtBoiler(hassWith({ boiler: "off", attributes }), CENTRAL).startsIn).toBeNull();
  });

  it.each<[string, unknown]>([
    ["a text", "false"],
    ["0", 0],
    ["null", null],
  ])("does not take a ready flag that is %s for not ready", (_label, flag) => {
    const attributes = { ...manager(), is_central_boiler_ready: flag };
    expect(vtBoiler(hassWith({ boiler: "off", attributes }), CENTRAL).notReady).toBe(false);
  });

  it("takes a unit that is not a text as no unit", () => {
    const hass = hassWith({ power: "10", powerAttributes: { unit_of_measurement: 5 } });
    expect(vtBoiler(hass, CENTRAL)).toMatchObject({ power: 10, powerUnit: "" });
  });

  it("takes attributes that are not an object as none", () => {
    const hass = hassWith({ boiler: "on", power: "10" });
    hass.setState(BOILER, "on", null as unknown as Record<string, unknown>);
    hass.setState(POWER, "10", "kW" as unknown as Record<string, unknown>);
    expect(vtBoiler(hass, CENTRAL)).toMatchObject({ state: "on", notReady: false, power: 10, powerUnit: "" });
  });
});

describe("vtBoiler never throws", () => {
  it.each<[string, (hass: FakeHass) => unknown]>([
    ["states is null", () => ({ states: null })],
    ["states is a text", () => ({ states: "x" })],
    ["devices is a text", () => ({ devices: "x" })],
    ["entities is a list", () => ({ entities: [] })],
    ["a device is null", () => ({ devices: { a: null } })],
    ["a device is a number", () => ({ devices: { a: 1 } })],
    ["a device's identifiers is a text", () => ({ devices: { a: { id: "a", identifiers: "versatile_thermostat" } } })],
    ["a device's identifiers hold a null", () => ({ devices: { a: { id: "a", identifiers: [null] } } })],
    ["an entity is null", (hass) => ({ devices: hass.devices, entities: { a: null } })],
    ["an entity's id is a number", (hass) => ({ devices: hass.devices, entities: { a: { entity_id: 5, device_id: "dev-central" } } })],
    ["a state is null", (hass) => ({ devices: hass.devices, entities: hass.entities, states: { [BOILER]: null } })],
    ["a state's state is a number", (hass) => ({ devices: hass.devices, entities: hass.entities, states: { [BOILER]: { state: 1, attributes: {} } } })],
  ])("when %s", (_label, damage) => {
    const base = hassWith({ boiler: "on", attributes: manager(), count: "1", power: "1" });
    const broken = { ...base, ...(damage(base) as object) } as unknown as Hass;
    expect(() => vtBoiler(broken, CENTRAL)).not.toThrow();
    const result = vtBoiler(broken, CENTRAL);
    expect(["on", "off", "unknown"]).toContain(result.state);
  });
});

// Who calls when Versatile Thermostat decides (plan H §15.7): the thermostats its central boiler counts
// as heating now, read from the attributes of its climate entities.
interface Thermostat {
  name?: unknown;
  counted?: unknown;
  active?: unknown;
  sleeping?: unknown;
  calling?: unknown;
}

/** The attributes of one of Versatile Thermostat's climate entities. An `undefined` part is left out. */
function climate(one: Thermostat = {}): Record<string, unknown> {
  const attributes: Record<string, unknown> = {};
  if (one.name !== undefined) attributes["friendly_name"] = one.name;
  const configuration: Record<string, unknown> = {};
  if (one.counted !== undefined) configuration["is_used_by_central_boiler"] = one.counted;
  attributes["configuration"] = configuration;
  const specific: Record<string, unknown> = {};
  if (one.active !== undefined) specific["is_device_active"] = one.active;
  if (one.sleeping !== undefined) specific["is_sleeping"] = one.sleeping;
  if (one.calling !== undefined) specific["is_calling_for_boiler"] = one.calling;
  attributes["specific_states"] = specific;
  return attributes;
}

/** A Home Assistant with these climate entities (by id) and nothing else. */
function climates(entities: Record<string, Record<string, unknown>>): FakeHass {
  const hass = createFakeHass();
  for (const [entityId, attributes] of Object.entries(entities)) hass.setState(entityId, "heat", attributes);
  return hass;
}

const HEATING: Thermostat = { counted: true, active: true };

describe("vtBoiler, who calls when Versatile Thermostat decides", () => {
  it("names a thermostat that its central boiler counts, that is active and not asleep", () => {
    const hass = climates({ "climate.a": climate({ ...HEATING, name: "Living room" }) });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["Living room"]);
  });

  it("names them sorted by name, whatever the order of the states", () => {
    const hass = climates({
      "climate.z": climate({ ...HEATING, name: "Study" }),
      "climate.a": climate({ ...HEATING, name: "Bedroom" }),
      "climate.m": climate({ ...HEATING, name: "Attic" }),
    });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["Attic", "Bedroom", "Study"]);
  });

  it("sorts by the name, not by the entity id", () => {
    const hass = climates({
      "climate.a": climate({ ...HEATING, name: "Zeta" }),
      "climate.z": climate({ ...HEATING, name: "Alpha" }),
    });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["Alpha", "Zeta"]);
  });

  it("uses the entity id where there is no friendly name", () => {
    const hass = climates({ "climate.no_name": climate(HEATING) });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["climate.no_name"]);
  });

  it.each<[string, unknown]>([
    ["a number", 5],
    ["null", null],
    ["a list", ["Living room"]],
    ["an object", { name: "x" }],
    ["an empty text", ""],
  ])("uses the entity id where the friendly name is %s", (_label, name) => {
    const hass = climates({ "climate.odd": climate({ ...HEATING, name }) });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["climate.odd"]);
  });

  it("an empty list when thermostats are known but none is heating", () => {
    const hass = climates({
      "climate.a": climate({ counted: true, active: false, name: "Living room" }),
      "climate.b": climate({ counted: true, active: false, name: "Bedroom" }),
    });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual([]);
  });

  it("does not name a thermostat the central boiler does not count, and an empty list is still known", () => {
    const hass = climates({ "climate.a": climate({ counted: false, active: true, name: "Garage" }) });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual([]);
  });

  it("does not name one that is not active", () => {
    const hass = climates({
      "climate.a": climate({ counted: true, active: false, name: "Quiet" }),
      "climate.b": climate({ counted: true, name: "Active unknown" }),
      "climate.c": climate({ ...HEATING, name: "Heating" }),
    });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["Heating"]);
  });

  it("does not name one that is asleep, and does when it is not", () => {
    const hass = climates({
      "climate.a": climate({ ...HEATING, sleeping: true, name: "Asleep" }),
      "climate.b": climate({ ...HEATING, sleeping: false, name: "Awake" }),
      "climate.c": climate({ ...HEATING, name: "Never said" }),
    });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["Awake", "Never said"]);
  });

  it("does not take an entity that is not a climate, whatever its attributes say", () => {
    const hass = climates({
      "sensor.a": climate({ ...HEATING, name: "A sensor" }),
      "switch.b": climate({ ...HEATING, name: "A switch" }),
      "climate_x.c": climate({ ...HEATING, name: "Almost a climate" }),
      "climate.d": climate({ ...HEATING, name: "A climate" }),
    });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["A climate"]);
  });

  it("a climate that is not Versatile Thermostat's (no such attributes) is not counted and not known", () => {
    const hass = climates({ "climate.other": { friendly_name: "Not VT's", hvac_action: "heating" } });
    expect(vtBoiler(hass, CENTRAL).callers).toBeNull();
  });

  it("a climate that is not Versatile Thermostat's does not hide the ones that are", () => {
    const hass = climates({
      "climate.other": { friendly_name: "Not VT's", hvac_action: "heating" },
      "climate.vt": climate({ ...HEATING, name: "Bedroom" }),
    });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["Bedroom"]);
  });

  it("nothing to go by: null with no states, with no climate and with climates that say nothing of the boiler", () => {
    expect(vtBoiler(createFakeHass(), CENTRAL).callers).toBeNull();
    expect(vtBoiler(climates({ "sensor.a": climate(HEATING) }), CENTRAL).callers).toBeNull();
    expect(vtBoiler(climates({ "climate.a": {} }), CENTRAL).callers).toBeNull();
    expect(vtBoiler(climates({ "climate.a": { configuration: {}, specific_states: { is_device_active: true } } }), CENTRAL).callers).toBeNull();
  });

  it("is null, not an empty list, when nothing says whether a thermostat is counted", () => {
    const hass = climates({ "climate.a": { friendly_name: "A", specific_states: { is_device_active: true } } });
    expect(vtBoiler(hass, CENTRAL).callers).toBeNull();
  });

  it.each<[string, unknown]>([
    ["a text", "true"],
    ["1", 1],
    ["null", null],
    ["a list", [true]],
  ])("does not count a thermostat whose 'counted' is %s", (_label, counted) => {
    const hass = climates({ "climate.a": climate({ counted, active: true, name: "Odd" }) });
    expect(vtBoiler(hass, CENTRAL).callers ?? []).toEqual([]);
  });

  it.each<[string, unknown]>([
    ["a text", "true"],
    ["1", 1],
    ["null", null],
    ["a list", [true]],
  ])("does not take 'active' that is %s for active", (_label, active) => {
    const hass = climates({ "climate.a": climate({ counted: true, active, name: "Odd" }) });
    expect(vtBoiler(hass, CENTRAL).callers ?? []).toEqual([]);
  });

  it.each<[string, unknown]>([
    ["a text", "true"],
    ["1", 1],
    ["null", null],
  ])("does not take 'asleep' that is %s for asleep (only a true says so)", (_label, sleeping) => {
    const hass = climates({ "climate.a": climate({ ...HEATING, sleeping, name: "Odd" }) });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["Odd"]);
  });

  it("keeps a name as it is: markup is text for the widget to draw as text", () => {
    const hass = climates({
      "climate.a": climate({ ...HEATING, name: "<img src=x onerror=alert(1)>" }),
      "climate.b": climate({ ...HEATING, name: "<b>bold</b> & {braces}" }),
    });
    const callers = vtBoiler(hass, CENTRAL).callers;
    expect(callers).toHaveLength(2);
    expect(callers).toContain("<img src=x onerror=alert(1)>");
    expect(callers).toContain("<b>bold</b> & {braces}");
  });

  it.each<[string, Thermostat, string[]]>([
    ["calls with its device off", { counted: true, active: false, calling: true }, ["Zone"]],
    ["calls and says nothing of its device", { counted: true, calling: true }, ["Zone"]],
    ["does not call with its valve open", { counted: true, active: true, calling: false }, []],
    ["calls but sleeps", { counted: true, active: true, calling: true, sleeping: true }, []],
    ["calls but is not counted", { counted: false, active: true, calling: true }, []],
  ])("by Versatile Thermostat's own word where it gives one: a thermostat that %s", (_label, one, names) => {
    const hass = climates({ "climate.a": climate({ ...one, name: "Zone" }) });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(names);
  });

  it.each<[string, unknown]>([
    ["a text", "false"],
    ["0", 0],
    ["null", null],
    ["missing", undefined],
  ])("goes by the device where that word is %s", (_label, calling) => {
    const hass = climates({
      "climate.a": climate({ counted: true, active: true, calling, name: "Open" }),
      "climate.b": climate({ counted: true, active: false, calling: calling === "false" ? "true" : calling, name: "Shut" }),
    });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["Open"]);
  });

  it("follows the entities when they change", () => {
    const hass = climates({
      "climate.a": climate({ counted: true, active: false, name: "Bedroom" }),
      "climate.b": climate({ counted: true, active: false, name: "Attic" }),
    });
    expect(vtBoiler(hass, CENTRAL).callers).toEqual([]);
    hass.setState("climate.a", "heat", climate({ ...HEATING, name: "Bedroom" }));
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["Bedroom"]);
    hass.setState("climate.b", "heat", climate({ ...HEATING, name: "Attic" }));
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["Attic", "Bedroom"]);
    hass.setState("climate.a", "heat", climate({ ...HEATING, sleeping: true, name: "Bedroom" }));
    expect(vtBoiler(hass, CENTRAL).callers).toEqual(["Attic"]);
  });

  it("does not depend on the boiler's own entities", () => {
    const hass = hassWith({ boiler: "on", attributes: manager() });
    hass.setState("climate.a", "heat", climate({ ...HEATING, name: "Bedroom" }));
    expect(vtBoiler(hass, CENTRAL)).toMatchObject({ state: "on", callers: ["Bedroom"] });
  });

  it("a thermostat's own state ('off', 'unavailable') does not decide: the attributes do", () => {
    const hass = createFakeHass();
    hass.setState("climate.a", "unavailable", climate({ ...HEATING, name: "Gone" }));
    hass.setState("climate.b", "off", climate({ ...HEATING, name: "Off" }));
    const callers = vtBoiler(hass, CENTRAL).callers;
    expect(callers).not.toBeNull();
    expect(callers).toBeInstanceOf(Array);
  });

  it.each<[string, (hass: FakeHass) => Record<string, unknown>]>([
    ["a state is null", () => ({ "climate.a": null })],
    ["a state is a text", () => ({ "climate.a": "heat" })],
    ["attributes are null", () => ({ "climate.a": { state: "heat", attributes: null } })],
    ["attributes are a text", () => ({ "climate.a": { state: "heat", attributes: "x" } })],
    ["attributes are a list", () => ({ "climate.a": { state: "heat", attributes: [1] } })],
    ["configuration is a text", () => ({ "climate.a": { state: "heat", attributes: { configuration: "x" } } })],
    ["configuration is a list", () => ({ "climate.a": { state: "heat", attributes: { configuration: [true] } } })],
    [
      "specific_states is null",
      () => ({ "climate.a": { state: "heat", attributes: { configuration: { is_used_by_central_boiler: true }, specific_states: null } } }),
    ],
    [
      "specific_states is a number",
      () => ({ "climate.a": { state: "heat", attributes: { configuration: { is_used_by_central_boiler: true }, specific_states: 3 } } }),
    ],
  ])("never throws when %s, and names nobody from it", (_label, states) => {
    const base = createFakeHass();
    const broken = { ...base, states: states(base) } as unknown as Hass;
    expect(() => vtBoiler(broken, CENTRAL)).not.toThrow();
    expect(vtBoiler(broken, CENTRAL).callers ?? []).toEqual([]);
  });

  it("never throws when the states are not an object, and knows nobody", () => {
    for (const states of [null, "x", 3, [], undefined]) {
      const broken = { ...createFakeHass(), states } as unknown as Hass;
      expect(() => vtBoiler(broken, CENTRAL)).not.toThrow();
      expect(vtBoiler(broken, CENTRAL).callers).toBeNull();
    }
  });

  it("a broken thermostat does not hide the others", () => {
    const base = createFakeHass();
    const states = {
      "climate.broken": null,
      "climate.also": { state: "heat", attributes: { configuration: "x" } },
      "climate.good": { state: "heat", attributes: climate({ ...HEATING, name: "Good" }) },
    };
    const broken = { ...base, states } as unknown as Hass;
    expect(vtBoiler(broken, CENTRAL).callers).toEqual(["Good"]);
  });
});
