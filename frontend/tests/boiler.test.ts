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
  state: "unknown",
  notReady: false,
  startsIn: null,
  count: null,
  countThreshold: null,
  power: null,
  powerThreshold: null,
  powerUnit: "",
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
      state: "on",
      notReady: false,
      startsIn: null,
      count: 3,
      countThreshold: 2,
      power: 1800.5,
      powerThreshold: 1500,
      powerUnit: "W",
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

  it("takes an unavailable count and power as not known", () => {
    const hass = hassWith({ boiler: "on", attributes: manager(), count: "unavailable", power: "unavailable" });
    expect(vtBoiler(hass, CENTRAL)).toMatchObject({ count: null, power: null });
  });

  it.each(["unknown", "unavailable", "", "  ", "abc", "NaN", "Infinity", "-Infinity", "1,5"])("takes the count and power %j as not known", (value) => {
    expect(vtBoiler(hassWith({ count: value, power: value }), CENTRAL)).toMatchObject({ count: null, power: null });
  });

  it("takes attributes that are missing as not known, and keeps the state", () => {
    const hass = hassWith({ boiler: "on", attributes: {} });
    expect(vtBoiler(hass, CENTRAL)).toEqual({ ...NOTHING, state: "on" });
  });

  it.each<[string, unknown]>([
    ["null", null],
    ["a text", "x"],
    ["a number", 3],
    ["a list", [1, 2]],
  ])("takes the manager's attributes as %s for not known", (_label, value) => {
    const hass = hassWith({ boiler: "on", attributes: { is_central_boiler_ready: true, central_boiler_manager: value } });
    expect(vtBoiler(hass, CENTRAL)).toEqual({ ...NOTHING, state: "on" });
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
