// What Versatile Thermostat's central boiler says, as the house widget shows it beside the plugin's
// own answer (plan H §15.2). It is read in the browser from the entities of Versatile Thermostat's
// central device, found through the dashboard's SDK (`getEntryEntities`): the boiler's on/off
// sensor and its attributes, the sensor of the active devices and the sensor of their power. Only
// the entities' names and attributes are used, as Versatile Thermostat publishes them; nothing is
// written back and nothing is asked of the server.
import { getEntryEntities, type CentralContext, type Hass, type HassState } from "@vtherm/dashboard-sdk";

export interface VtBoiler {
  /** The boiler's state as Versatile Thermostat shows it; a missing or unavailable entity is `unknown`. */
  state: "on" | "off" | "unknown";
  /** Versatile Thermostat says the central boiler is not ready (`is_central_boiler_ready` is false). */
  notReady: boolean;
  /** Seconds until a scheduled start; `null` when none is scheduled. */
  startsIn: number | null;
  /** The active devices now and Versatile Thermostat's threshold for them. */
  count: number | null;
  countThreshold: number | null;
  /** The power of the active devices now, its threshold, and the unit Versatile Thermostat gives it. */
  power: number | null;
  powerThreshold: number | null;
  powerUnit: string;
}

function unknown(): VtBoiler {
  return {
    state: "unknown",
    notReady: false,
    startsIn: null,
    count: null,
    countThreshold: null,
    power: null,
    powerThreshold: null,
    powerUnit: "",
  };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** A finite number from an attribute: a number, else `null`. */
function attributeNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** A finite number from a state, which Home Assistant keeps as text; "unknown", "unavailable" and an
 * empty text are not numbers. */
function stateNumber(state: HassState | undefined): number | null {
  const value = state?.state;
  if (typeof value !== "string" || value.trim() === "") return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function stateOf(states: Record<string, unknown>, entityId: string | undefined): HassState | undefined {
  if (entityId === undefined) return undefined;
  const state = states[entityId];
  return isRecord(state) && typeof state.state === "string" ? (state as unknown as HassState) : undefined;
}

function readBoiler(hass: Hass, entryId: string): VtBoiler {
  const result = unknown();
  const states: Record<string, unknown> = isRecord(hass.states) ? hass.states : {};
  const found = getEntryEntities(
    { devices: isRecord(hass.devices) ? hass.devices : undefined, entities: isRecord(hass.entities) ? hass.entities : undefined },
    entryId,
  );
  const boiler = stateOf(states, found.byKey["central_boiler_state"]);
  if (boiler !== undefined) {
    if (boiler.state === "on" || boiler.state === "off") result.state = boiler.state;
    const attributes: Record<string, unknown> = isRecord(boiler.attributes) ? boiler.attributes : {};
    result.notReady = attributes["is_central_boiler_ready"] === false;
    const manager = isRecord(attributes["central_boiler_manager"]) ? attributes["central_boiler_manager"] : {};
    if (manager["activation_scheduled"] === true) result.startsIn = attributeNumber(manager["delayed_activation_sec"]);
    result.countThreshold = attributeNumber(manager["nb_active_device_for_boiler_threshold"]);
    result.powerThreshold = attributeNumber(manager["total_power_active_for_boiler_threshold"]);
  }
  result.count = stateNumber(stateOf(states, found.byKey["nb_device_active_boiler"]));
  const power = stateOf(states, found.byKey["total_power_active_boiler"]);
  result.power = stateNumber(power);
  const unit = isRecord(power?.attributes) ? power.attributes["unit_of_measurement"] : undefined;
  result.powerUnit = typeof unit === "string" ? unit : "";
  return result;
}

/** Versatile Thermostat's central boiler as its own tile reads it. Never throws: without Home
 * Assistant's state, the central context or the registries, or with a figure of a wrong type, what
 * is not known is `unknown` or `null`. */
export function vtBoiler(hass: Hass | undefined, central: CentralContext | undefined): VtBoiler {
  if (!isRecord(hass) || !isRecord(central) || typeof central.entryId !== "string" || central.entryId === "") {
    return unknown();
  }
  try {
    return readBoiler(hass, central.entryId);
  } catch {
    // The registries are the host's. One of a shape the SDK cannot read (an entry that is not an
    // object, an entity id that is not a text) means "not known", not a reason for the widget to
    // disappear; the plugin's own answer is drawn all the same.
    return unknown();
  }
}
