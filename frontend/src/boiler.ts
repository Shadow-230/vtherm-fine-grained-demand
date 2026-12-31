// What Versatile Thermostat's central boiler says, as the house widget shows it beside the plugin's
// own answer. It is read in the browser from the entities of Versatile Thermostat's
// central device, found through the dashboard's SDK (`getEntryEntities`): the boiler's on/off
// sensor and its attributes, the sensor of the active devices and the sensor of their power, and,
// from the climate entities' attributes, which thermostats it counts as heating now. Only
// the entities' names and attributes are used, as Versatile Thermostat publishes them; nothing is
// written back and nothing is asked of the server.
import { getEntryEntities, type CentralContext, type Hass, type HassState } from "@vtherm/dashboard-sdk";

export interface VtBoiler {
  /** Versatile Thermostat's central boiler is there: its entity is known to the tile, whatever its
   * state. Without it Versatile Thermostat's thresholds are not named as deciding. */
  present: boolean;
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
  /** The names of the thermostats Versatile Thermostat counts as heating now (counted by its central
   * boiler, calling for it or else active, not asleep), sorted; `null` when no climate entity says whether it is counted at
   * all, so there is nothing to go by. */
  callers: string[] | null;
}

function unknown(): VtBoiler {
  return {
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
    result.present = true;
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

const BY_NAME = new Intl.Collator("en");

/** The thermostats Versatile Thermostat counts as active now, by the attributes of its climate
 * entities: `configuration.is_used_by_central_boiler` true, `specific_states.is_sleeping` not true, and
 * `specific_states.is_calling_for_boiler` true; where that is no boolean (an older Versatile Thermostat does
 * not say it), `specific_states.is_device_active` true. A name is the entity's `friendly_name` (as text), else its id. */
function readCallers(hass: Hass): string[] | null {
  if (!isRecord(hass.states)) return null;
  const names: string[] = [];
  let known = false;
  for (const [entityId, state] of Object.entries(hass.states)) {
    if (!entityId.startsWith("climate.") || !isRecord(state) || !isRecord(state.attributes)) continue;
    const configuration = state.attributes["configuration"];
    if (!isRecord(configuration) || typeof configuration["is_used_by_central_boiler"] !== "boolean") continue;
    known = true;
    if (configuration["is_used_by_central_boiler"] !== true) continue;
    const specific = state.attributes["specific_states"];
    if (!isRecord(specific) || specific["is_sleeping"] === true) continue;
    const calling = specific["is_calling_for_boiler"];
    if (typeof calling === "boolean" ? !calling : specific["is_device_active"] !== true) continue;
    const name = state.attributes["friendly_name"];
    names.push(typeof name === "string" && name.trim() !== "" ? name : entityId);
  }
  return known ? names.sort((a, b) => BY_NAME.compare(a, b) || (a < b ? -1 : a > b ? 1 : 0)) : null;
}

/** Versatile Thermostat's central boiler as its own tile reads it. Never throws: without Home
 * Assistant's state, the central context or the registries, or with a figure of a wrong type, what
 * is not known is `unknown` or `null`. */
export function vtBoiler(hass: Hass | undefined, central: CentralContext | undefined): VtBoiler {
  if (!isRecord(hass) || !isRecord(central) || typeof central.entryId !== "string" || central.entryId === "") {
    return unknown();
  }
  let result: VtBoiler;
  try {
    result = readBoiler(hass, central.entryId);
  } catch {
    // The registries are the host's. One of a shape the SDK cannot read (an entry that is not an
    // object, an entity id that is not a text) means "not known", not a reason for the widget to
    // disappear; the plugin's own answer is drawn all the same.
    result = unknown();
  }
  try {
    result.callers = readCallers(hass);
  } catch {
    // A state of a shape that cannot be read: nothing to go by for the thermostats that call.
    result.callers = null;
  }
  return result;
}
