// Versatile Thermostat's thermostats as the zones tile reads them from Home Assistant's own states
// (plan J §D.7): which `climate` entities are Versatile Thermostat's, what each is doing now, and
// which of the seven alerts it carries. Nothing here is asked of the server, and nothing is written.
//
// The dashboard's SDK gives no function for the alerts, so they are read here from the attributes
// Versatile Thermostat publishes on its `climate` entity (as released in 13.0.2), each by the
// table of the plan. Rules of this file:
// - A missing, null or wrongly typed attribute gives no alert, never a crash; a state of an
//   unavailable thermostat has no alert (it is counted under "unavailable").
// - Only the alerts listed here are known. A message this page does not know is simply not there;
//   nothing here ever says that there is "no alert".
// - Errors come before warnings, in the order of `ALERTS`.
import { VTHERM_DOMAIN, type Hass, type HassState } from "@vtherm/dashboard-sdk";

export type AlertKind = "error" | "warning";

/** The seven alerts, errors first: the order the tile lists them in. */
export const ALERTS = [
  { id: "safety_detected", kind: "error" },
  { id: "heating_failure", kind: "error" },
  { id: "cooling_failure", kind: "error" },
  { id: "underlying_unavailable", kind: "error" },
  { id: "overpowering_detected", kind: "warning" },
  { id: "not_ready", kind: "warning" },
  { id: "inhibition", kind: "warning" },
] as const;

export type AlertId = (typeof ALERTS)[number]["id"];

/** What a thermostat is doing, as Home Assistant says it. "heating" is a running heating action;
 * "idle" is any other mode that is on (cooling included); "off" and "unavailable" as they are. */
export type Condition = "heating" | "idle" | "off" | "unavailable";

export interface Thermostat {
  entityId: string;
  /** The thermostat's configuration entry, the plugin's id of the zone; `null` where the registries
   * do not say. */
  entryId: string | null;
  /** The entity's `friendly_name` (as text), else its id. */
  title: string;
  condition: Condition;
  /** The alerts it carries, in the order of `ALERTS`. */
  alerts: AlertId[];
}

export function alertKind(id: AlertId): AlertKind {
  return ALERTS.find((alert) => alert.id === id)?.kind ?? "warning";
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function recordOf(value: unknown): Record<string, unknown> {
  return isRecord(value) ? value : {};
}

/** The alerts a thermostat's attributes carry. Never throws: whatever is not as Versatile
 * Thermostat publishes it gives no alert. */
export function alertsOf(attributes: unknown): AlertId[] {
  if (!isRecord(attributes)) return [];
  const specific = recordOf(attributes["specific_states"]);
  const messages: unknown[] = Array.isArray(specific["messages"]) ? specific["messages"] : [];
  const said = (message: string): boolean => messages.includes(message);
  const unavailable = specific["unavailable_underlying_entities"];
  const found: Record<AlertId, boolean> = {
    safety_detected: said("safety_detected") || recordOf(attributes["safety_manager"])["safety_state"] === "on",
    heating_failure: recordOf(attributes["heating_failure_detection_manager"])["heating_failure_state"] === "on",
    cooling_failure: recordOf(attributes["heating_failure_detection_manager"])["cooling_failure_state"] === "on",
    underlying_unavailable: said("underlying_unavailable") || (Array.isArray(unavailable) && unavailable.length > 0),
    overpowering_detected: said("overpowering_detected"),
    not_ready: said("not_ready") || said("not_initialized") || attributes["is_ready"] === false,
    inhibition: recordOf(specific["inhibition"])["inhibited"] === true,
  };
  return ALERTS.filter((alert) => found[alert.id]).map((alert) => alert.id);
}

/** The platform the registry gives for an entity, or `undefined` where it does not say. */
function platformOf(hass: Hass, entityId: string): string | undefined {
  const entry = isRecord(hass.entities) ? hass.entities[entityId] : undefined;
  return isRecord(entry) && typeof entry["platform"] === "string" ? entry["platform"] : undefined;
}

/** Whether a `climate` entity is Versatile Thermostat's. What is relied on: the entity registry's
 * `platform` where the registry has the entity (`versatile_thermostat`); else, where it cannot say
 * (an older Home Assistant gives no registry), the attributes only Versatile Thermostat publishes:
 * a `configuration` object with a boolean `is_used_by_central_boiler`, and `specific_states`. */
function isVtClimate(hass: Hass, entityId: string, state: Record<string, unknown>): boolean {
  if (!entityId.startsWith("climate.")) return false;
  const platform = platformOf(hass, entityId);
  if (platform !== undefined) return platform === VTHERM_DOMAIN;
  const attributes = recordOf(state["attributes"]);
  return isRecord(attributes["specific_states"]) && typeof recordOf(attributes["configuration"])["is_used_by_central_boiler"] === "boolean";
}

/** The configuration entry of a thermostat, from the device registry: Versatile Thermostat names the
 * device of each entry `["versatile_thermostat", <entry id>]` (the SDK's documented link). */
function entryIdOf(hass: Hass, entityId: string): string | null {
  const entry = isRecord(hass.entities) ? hass.entities[entityId] : undefined;
  const deviceId = isRecord(entry) ? entry["device_id"] : undefined;
  if (typeof deviceId !== "string" || !isRecord(hass.devices)) return null;
  const device = hass.devices[deviceId];
  const identifiers: unknown = isRecord(device) ? device["identifiers"] : undefined;
  if (!Array.isArray(identifiers)) return null;
  for (const pair of identifiers) {
    if (Array.isArray(pair) && pair[0] === VTHERM_DOMAIN && typeof pair[1] === "string") return pair[1];
  }
  return null;
}

function conditionOf(state: string, attributes: Record<string, unknown>): Condition {
  if (state === "unavailable" || state === "unknown") return "unavailable";
  if (state === "off") return "off";
  return attributes["hvac_action"] === "heating" ? "heating" : "idle";
}

const BY_NAME = new Intl.Collator("en");

function thermostatOf(hass: Hass, entityId: string, state: Record<string, unknown>): Thermostat {
  const attributes = recordOf(state["attributes"]);
  const condition = conditionOf(typeof state["state"] === "string" ? state["state"] : "unavailable", attributes);
  const name = attributes["friendly_name"];
  return {
    entityId,
    entryId: entryIdOf(hass, entityId),
    title: typeof name === "string" && name.trim() !== "" ? name : entityId,
    condition,
    alerts: condition === "unavailable" ? [] : alertsOf(attributes),
  };
}

/** Every Versatile Thermostat thermostat that has a state in Home Assistant, sorted by name. Never
 * throws: a state of a wrong shape is passed over; without states, none. */
export function vtThermostats(hass: Hass | undefined): Thermostat[] {
  if (!isRecord(hass) || !isRecord(hass.states)) return [];
  const found: Thermostat[] = [];
  for (const [entityId, state] of Object.entries(hass.states as Record<string, HassState>)) {
    if (!isRecord(state) || !isVtClimate(hass, entityId, state)) continue;
    try {
      found.push(thermostatOf(hass, entityId, state));
    } catch {
      // A registry of a shape that cannot be read: this one thermostat is left out, not the tile.
    }
  }
  return found.sort((a, b) => BY_NAME.compare(a.title, b.title) || (a.entityId < b.entityId ? -1 : a.entityId > b.entityId ? 1 : 0));
}
