// What the two widgets say, as pure functions (plan H §5 and §15.3): the answer, Versatile
// Thermostat's boiler and a translating function go in, plain sentences with an icon and a tone come
// out. Nothing here draws or reads the page, so each row of the plan's tables is one test.
//
// Rules of the wording:
// - The head comes from `answer` and its reason alone; the line about who decides comes from
//   `control` alone.
// - A code this page does not know gets a general text, never the words of a code it knows: never
//   "asks", never "follows this plugin".
// - Versatile Thermostat's own thresholds are named as deciding only where they do decide and its
//   central boiler is there; the plugin's thresholds only while Versatile Thermostat follows its
//   answer (`control` `active`). Where the plugin's answer is not used (another plugin decides,
//   Versatile Thermostat's central boiler is not set up), neither is named.
// - A value that is not known is "—", never a guess; a raw key or an unfilled `{placeholder}` is
//   never shown.
import type { TranslationParams } from "@vtherm/dashboard-sdk";
import type { HouseFigures, Limits, Shown, View, ZoneRow } from "./answer";
import type { VtBoiler } from "./boiler";
import { formatted, type Translate } from "./shared";

export type { Shown } from "./answer";
export type { Translate } from "./shared";

export type Tone = "heat" | "idle" | "warning" | "unknown";

/** A sentence with its mark: an icon by name (`flame`, `check`, `pause`, `warning`, `unknown`), and
 * the tone that colours it. The words always say what the icon says. */
export interface Line {
  icon: string;
  text: string;
  tone: Tone;
}

export interface HouseCard {
  /** The titles of the plugin's active repairs. */
  repairs: string[];
  head: Line;
  why: string | null;
  /** Who decides, from `control`; `null` without a view, and where the plugin hands the decision to
   * Versatile Thermostat (`defer`) that follows it: `vtLimits` says who decides then. */
  decides: Line | null;
  /** Versatile Thermostat's central boiler as Versatile Thermostat says it. */
  boiler: Line[];
  /** The plugin's own thresholds; empty where its answer is not used. */
  limits: string[];
  /** Versatile Thermostat's own thresholds, named only where they decide. */
  vtLimits: Line | null;
  /** Who heats now, as Versatile Thermostat counts it: set only together with `vtLimits`; `null`
   * where nothing is known of it. */
  vtCallers: string | null;
  /** `null`: the zones were not checked (no answer, or the last check failed). */
  zones: {
    counted: { title: string; rule: string; lack: string }[];
    total: number;
    closed: string[];
    /** Zones that ask, whose valve has just opened: they count after a short delay. */
    opening: string[];
    openingUnknown: string[];
    /** Zones that ask but may not call the boiler alone now (their switch is off). */
    joining: string[];
    unreadable: string[];
  } | null;
}

export interface ZoneCard {
  head: Line;
  /** The rule and what else is said of the zone, one sentence each. */
  why: string[];
  /** The plugin's thresholds for this zone: demand and shortfall. */
  limits: string[];
  /** A grey line, when the plugin does not decide about the boiler now. */
  note: string | null;
}

/** The roles of a zone in the boiler call that this page words (`unreadable` is worded before). */
const KNOWN_ROLES: readonly string[] = ["counted", "power_only", "closed", "opening", "opening_unknown", "joins", "quiet"];

const DASH = "—";
const PLACEHOLDER = /\{\w+\}/;

const RULE_KEY = "entity.sensor.zone_request.state_attributes.rule.state.";
const PROBLEM_KEY = "entity.sensor.zone_request.state_attributes.problem.state.";

/** The text of a key, or `null` where the key is not in the catalog (the translating function gives
 * the key back) or the text still holds an unfilled `{placeholder}`. */
function lookup(t: Translate, key: string, params?: TranslationParams): string | null {
  const text = t(key, params);
  return text === key || PLACEHOLDER.test(text) ? null : text;
}

// ------------------------------------------------------------------------------------ numbers

function number(value: number | null, language: string, most: number, least = 0): string {
  return value === null ? DASH : formatted(value, language, most, least);
}

function percent(value: number | null, language: string): string {
  return value === null ? DASH : `${formatted(value, language, 0)}%`;
}

/** A temperature difference with its unit; "—" where it is not known. */
function degrees(value: number | null, unit: string, language: string, most: number, least = 0): string {
  return value === null ? DASH : `${formatted(value, language, most, least)} ${unit}`.trim();
}

// -------------------------------------------------------------------------------------- codes

/** The words of a zone's rule code; `null` for none. */
export function ruleText(t: Translate, rule: string | null): string | null {
  if (rule === null || rule === "none") return null;
  return lookup(t, `${RULE_KEY}${rule}`) ?? t("dashboard.rule_unknown");
}

function problemText(t: Translate, problem: string): string {
  return lookup(t, `${PROBLEM_KEY}${problem}`) ?? t("dashboard.problem_unknown");
}

function repairText(t: Translate, key: string, placeholders: TranslationParams): string {
  return lookup(t, `issues.${key}.title`, placeholders) ?? t("dashboard.repair_unknown");
}

function say(icon: string, tone: Tone, text: string): Line {
  return { icon, text, tone };
}

/** The head while there is no answer to read: not asked yet, the plugin not running, or no answer
 * that can be trusted. */
function withoutView(shown: Exclude<Shown, { kind: "view" }>, t: Translate): Line {
  const text = t(`dashboard.${shown.kind}`);
  return shown.kind === "not_running" ? say("warning", "warning", text) : say("unknown", "unknown", text);
}

// ---------------------------------------------------------------------------- the house widget

/** The house's lists go by role, whatever the state. */
function listsOf(zones: readonly ZoneRow[]) {
  return {
    counted: zones.filter((zone) => zone.role === "counted" || zone.role === "power_only"),
    closed: zones.filter((zone) => zone.role === "closed"),
    opening: zones.filter((zone) => zone.role === "opening"),
    openingUnknown: zones.filter((zone) => zone.role === "opening_unknown"),
    // Held back and asking only; one with no request adds only its power and is in no list.
    joining: zones.filter((zone) => zone.role === "joins" && (zone.state === "full" || zone.state === "partial")),
    unreadable: zones.filter((zone) => zone.role === "unreadable"),
  };
}

/** The lack on the right of a zone's row: "—" where it is not known. */
export function lackText(zone: ZoneRow, view: View, t: Translate, language: string): string {
  if (zone.shortfall === null) return DASH;
  if (zone.shortfall <= 0) return t("dashboard.house.zones.at_setpoint");
  return t("dashboard.house.zones.below", { lack: degrees(zone.shortfall, view.unit, language, 2, 1) });
}

/** A zone's temperature in words: what it is, what it is set to and how much is missing. A zone that is
 * off has no setpoint to reach, and one with its window open is not judged by it. */
export function temperatureText(zone: ZoneRow, view: View, t: Translate, language: string): string {
  const parts: string[] = [];
  if (zone.state !== null && zone.role !== "unreadable" && view.reason !== "evaluation_failed") {
    const degreesOf = (value: number, least: number): string => degrees(value, view.unit, language, 2, least);
    if (zone.temperature !== null) parts.push(degreesOf(zone.temperature, 0));
    if (zone.setpoint !== null && zone.blocked !== "zone_off") {
      parts.push(t("dashboard.overview.zone.setpoint", { setpoint: degreesOf(zone.setpoint, 0) }));
    }
    if (zone.shortfall !== null && zone.state !== "skipped") {
      parts.push(
        zone.shortfall > 0
          ? t("dashboard.overview.zone.missing", { lack: degreesOf(zone.shortfall, 1) })
          : t("dashboard.overview.zone.reached"),
      );
    }
  }
  return parts.length === 0 ? t("dashboard.overview.zone.unknown") : parts.join(", ");
}

function ruleOfRow(zone: ZoneRow, t: Translate): string {
  if (zone.role === "power_only") return t("dashboard.house.zones.power_only");
  return ruleText(t, zone.rule) ?? DASH;
}

/** Which zones the house lists: none; none but zones that cannot be read; any other. */
type Listed = "none" | "unreadable" | "some";

function headOf(view: View, listed: Listed, t: Translate): { head: Line; why: string } {
  const reason = view.reason;
  const failed = reason === "evaluation_failed";
  const blind = reason === "vt_not_readable";
  if (view.answer === "heat") {
    const why =
      reason === "requests" || reason === "held" || reason === "power"
        ? t(`dashboard.house.why.${reason}`)
        : failed
          ? t("dashboard.house.why.last_failed")
          : blind
            ? t("dashboard.house.why.last_blind")
            : t("dashboard.house.why.unknown");
    return { head: say("flame", "heat", t("dashboard.house.head.heat")), why };
  }
  if (view.answer === "idle") {
    if (reason === "no_requests" && listed === "none") {
      return {
        head: say("pause", "idle", t("dashboard.house.head.no_heat")),
        why: t("dashboard.house.why.no_requests"),
      };
    }
    const tooLittle = reason === "no_requests";
    let why: string;
    if (tooLittle) why = t(`dashboard.house.why.${listed === "unreadable" ? "none_readable_asks" : "too_little"}`);
    else if (
      reason === "no_opening"
      || reason === "opening_unknown"
      || reason === "too_weak"
      || reason === "only_joining"
    ) {
      why = t(`dashboard.house.why.${reason}`);
    }
    else if (reason === "no_zone_data") {
      why = t(view.zones.length > 0 ? "dashboard.house.why.no_zone_data" : "dashboard.house.why.no_zone");
    } else if (failed) why = t("dashboard.house.why.last_failed");
    else if (blind) why = t("dashboard.house.why.last_blind");
    else why = t("dashboard.house.why.unknown");
    const calm = tooLittle || reason === "only_joining";
    return {
      head: say(calm ? "pause" : "warning", calm ? "idle" : "warning", t("dashboard.house.head.not_called")),
      why,
    };
  }
  let why: string;
  if (failed) why = t("dashboard.house.why.defer_failed");
  else if (blind) why = t("dashboard.house.why.defer_blind");
  else if (reason === "bad_params") why = t("dashboard.house.why.defer_bad_params");
  else if (reason === "no_clock") why = t("dashboard.house.why.defer_no_clock");
  else why = t("dashboard.house.why.defer_other");
  return { head: say("unknown", "unknown", t("dashboard.house.head.defer")), why };
}

/** Who decides about the boiler, from `control`, in the house tile's words. */
export function decidesOf(control: string, t: Translate): Line {
  switch (control) {
    case "active":
      return say("check", "idle", t("dashboard.house.control.active"));
    case "waiting":
      return say("unknown", "unknown", t("dashboard.house.control.waiting"));
    case "unsupported":
    case "taken":
    case "not_configured":
      return say("warning", "warning", t(`dashboard.house.control.${control}`));
    default:
      return say("unknown", "unknown", t("dashboard.house.control.unknown"));
  }
}

/** Versatile Thermostat's boiler as it says: on or off, not ready, a delayed start. */
function boilerLines(vt: VtBoiler, t: Translate, language: string): Line[] {
  const lines: Line[] = [];
  if (vt.state === "on") lines.push(say("flame", "heat", t("dashboard.house.boiler.on")));
  else if (vt.state === "off") lines.push(say("pause", "idle", t("dashboard.house.boiler.off")));
  else lines.push(say("unknown", "unknown", t("dashboard.house.boiler.unknown")));
  if (vt.notReady) lines.push(say("warning", "warning", t("dashboard.house.boiler.not_ready")));
  if (vt.startsIn !== null && vt.startsIn > 0) {
    const n = formatted(Math.round(vt.startsIn), language, 0);
    lines.push(say("pause", "idle", t("dashboard.house.boiler.starts_in", { n })));
  }
  return lines;
}

/** The plugin's own thresholds, for an answer that is used. */
function ownLimits(house: HouseFigures, limits: Limits, t: Translate, language: string): string[] {
  const lines = [
    t("dashboard.house.limits.requests", {
      requests: number(house.requests, language, 2),
      call_on: number(limits.call_on, language, 2),
      call_off: number(limits.call_off, language, 2),
    }),
    t("dashboard.house.limits.weights"),
  ];
  if (limits.power_on_w !== null) {
    lines.push(
      t("dashboard.house.limits.power", {
        power: number(house.power_w, language, 0),
        on: number(limits.power_on_w, language, 0),
        off: number(limits.power_off_w, language, 0),
      }),
    );
  }
  return lines;
}

/** Versatile Thermostat's thresholds, named as deciding: a part whose threshold is 0 or not known is
 * left out. */
function vtLimitsLine(vt: VtBoiler, t: Translate, language: string): Line {
  const parts: string[] = [];
  if (vt.countThreshold !== null && vt.countThreshold > 0) {
    parts.push(
      t("dashboard.house.vt_limits.devices", {
        count: number(vt.count, language, 0),
        n: formatted(vt.countThreshold, language, 2),
      }),
    );
  }
  if (vt.powerThreshold !== null && vt.powerThreshold > 0) {
    parts.push(
      t("dashboard.house.vt_limits.power", {
        p: vt.power === null ? DASH : `${formatted(vt.power, language, 2)} ${vt.powerUnit}`.trim(),
        m: formatted(vt.powerThreshold, language, 2),
      }),
    );
  }
  const head = t("dashboard.house.vt_limits.head");
  return say("warning", "warning", parts.length === 0 ? head : `${head}: ${parts.join("; ")}`);
}

/** The thermostats Versatile Thermostat counts as heating now, named where its thresholds decide;
 * `null` where nothing is known of it. The names are drawn as they are, never read as markup. */
function vtCallersLine(vt: VtBoiler, t: Translate): string | null {
  if (!Array.isArray(vt.callers)) return null;
  if (vt.callers.length === 0) return t("dashboard.house.vt_callers.none");
  return t("dashboard.house.vt_callers.heating", { names: vt.callers.join(", ") });
}

export function houseCard(shown: Shown, vt: VtBoiler, t: Translate, language: string): HouseCard {
  const boiler = boilerLines(vt, t, language);
  if (shown.kind !== "view") {
    return {
      repairs: [],
      head: withoutView(shown, t),
      why: null,
      decides: null,
      boiler,
      limits: [],
      // Not running: Versatile Thermostat decides alone, named only where its central boiler is there.
      // Not readable or not asked yet: not known.
      vtLimits: shown.kind === "not_running" && vt.present ? vtLimitsLine(vt, t, language) : null,
      vtCallers: shown.kind === "not_running" && vt.present ? vtCallersLine(vt, t) : null,
      zones: null,
    };
  }
  const view = shown.view;
  const failed = view.reason === "evaluation_failed";
  const lists = failed ? null : listsOf(view.zones);
  let listed: Listed = "none";
  if (lists !== null) {
    const asking = lists.counted.length + lists.closed.length + lists.opening.length + lists.openingUnknown.length;
    if (asking + lists.joining.length > 0) {
      listed = "some";
    }
    else if (lists.unreadable.length > 0) listed = "unreadable";
  }
  const { head, why } = headOf(view, listed, t);
  const used = view.control === "active" || view.control === "waiting";
  // The plugin's thresholds only while Versatile Thermostat follows its answer (`active`); where the
  // plugin hands the decision to Versatile Thermostat (`defer`) they are not what decides.
  const ours = view.house !== null && view.control === "active" && view.answer !== "defer";
  const vtDecides = view.control === "unsupported" || (view.answer === "defer" && used);
  return {
    repairs: view.issues.map((issue) => repairText(t, issue.key, issue.placeholders)),
    head,
    why,
    decides: view.answer === "defer" && view.control === "active" ? null : decidesOf(view.control, t),
    boiler,
    limits: ours && view.house !== null ? ownLimits(view.house, view.limits, t, language) : [],
    vtLimits: vtDecides && vt.present ? vtLimitsLine(vt, t, language) : null,
    vtCallers: vtDecides && vt.present ? vtCallersLine(vt, t) : null,
    zones:
      lists === null
        ? null
        : {
            counted: lists.counted.map((zone) => ({
              title: zone.title,
              rule: ruleOfRow(zone, t),
              lack: lackText(zone, view, t, language),
            })),
            total: view.zones.length,
            closed: lists.closed.map((zone) => zone.title),
            opening: lists.opening.map((zone) => zone.title),
            openingUnknown: lists.openingUnknown.map((zone) => zone.title),
            joining: lists.joining.map((zone) => zone.title),
            unreadable: lists.unreadable.map((zone) => zone.title),
          },
  };
}

// ---------------------------------------------------------------------------- the zone widget

/** The plugin's thresholds for one zone: its demand and how far below its setpoint it must be. */
function zoneLimits(zone: ZoneRow, view: View, t: Translate, language: string): string[] {
  const limits = view.limits;
  // With the rule switched off the plugin does not react to the demand: the line says so and names
  // no threshold. An answer without the part counts as the rule on (see `limitsOf`).
  const demand = limits.demand_rule
    ? t("dashboard.zone.demand", {
        demand: percent(zone.demand, language),
        demand_on: percent(limits.demand_on, language),
        demand_off: percent(limits.demand_off, language),
      })
    : t("dashboard.zone.demand_no_rule", { demand: percent(zone.demand, language) });
  const atSetpoint = zone.shortfall !== null && zone.shortfall <= 0;
  const params = {
    lack: degrees(zone.shortfall, view.unit, language, 2, 1),
    wait_on: degrees(limits.wait_on, view.unit, language, 2),
    wait_min: number(limits.wait_min, language, 0),
    very_cold_on: degrees(limits.very_cold_on, view.unit, language, 2),
    partial_on: degrees(limits.partial_on, view.unit, language, 2),
  };
  const partial = limits.partial_on !== null;
  const key = `dashboard.zone.${atSetpoint ? "at_setpoint" : "below"}${partial ? "" : "_no_partial"}`;
  return [demand, t(key, params)];
}

interface Row {
  head: Line;
  /** The zone's rule follows the head. */
  rule: boolean;
  /** How long it has been cooler than its setpoint follows the head. */
  cooler: boolean;
  /** The zone counts, so "counts double" may follow. */
  counted: boolean;
}

function zoneHead(zone: ZoneRow, view: View, t: Translate, language: string): Row {
  const asks = zone.state === "partial" || zone.state === "full";
  const plain = { rule: false, cooler: false, counted: false };
  if (zone.role === "opening" && asks) {
    return { head: say("pause", "idle", t("dashboard.zone.opening_asks")), ...plain, rule: true };
  }
  if (zone.role === "closed" || zone.role === "opening_unknown") {
    const closed = zone.role === "closed";
    if (asks) {
      const key = closed ? "closed_asks" : "unknown_asks";
      return { head: say("warning", "warning", t(`dashboard.zone.${key}`)), ...plain, rule: true };
    }
    const key = closed ? "closed_power" : "unknown_power";
    return { head: say("pause", "idle", t(`dashboard.zone.${key}`)), ...plain };
  }
  if (zone.role === "joins") {
    // Held back and not asking: it adds only its power, so there is no rule to name.
    if (!asks) return { head: say("pause", "idle", t("dashboard.zone.joins_none")), ...plain };
    return { head: say("pause", "idle", t("dashboard.zone.joins")), ...plain, rule: true };
  }
  if (zone.role === "power_only") {
    return { head: say("flame", "heat", t("dashboard.zone.power_only")), ...plain };
  }
  if (zone.state === "full") {
    return { head: say("flame", "heat", t("dashboard.zone.full")), rule: true, cooler: false, counted: true };
  }
  if (zone.state === "partial") {
    const key = view.answer === "heat" ? "partial_heat" : "partial_other";
    return { head: say("flame", "heat", t(`dashboard.zone.${key}`)), rule: true, cooler: true, counted: true };
  }
  if (zone.waiting_min !== null) {
    const n = formatted(zone.waiting_min, language, 0);
    return { head: say("pause", "idle", t("dashboard.zone.waiting", { n })), ...plain };
  }
  // "Close to its setpoint" and "its demand is not high" only where the figure is known.
  const close = zone.shortfall !== null;
  const lowDemand = zone.demand !== null;
  let key = "not_enough";
  if (close && lowDemand) key = "not_enough_both";
  else if (close) key = "not_enough_close";
  else if (lowDemand) key = "not_enough_demand";
  return { head: say("pause", "idle", t(`dashboard.zone.${key}`)), ...plain };
}

export function zoneCard(shown: Shown, thermostatId: string, t: Translate, language: string): ZoneCard {
  if (shown.kind !== "view") return { head: withoutView(shown, t), why: [], limits: [], note: null };
  const view = shown.view;
  // The plugin decides about the boiler only while it answers and Versatile Thermostat follows.
  const note = view.control === "active" && view.answer !== "defer" ? null : t("dashboard.zone.note");
  const bare = (head: Line): ZoneCard => ({ head, why: [], limits: [], note });
  if (view.reason === "evaluation_failed") return bare(say("unknown", "unknown", t("dashboard.zone.failed")));
  const zone = view.zones.find((one) => one.id === thermostatId);
  if (zone === undefined) {
    return view.others.includes(thermostatId)
      ? bare(say("pause", "idle", t("dashboard.zone.others")))
      : bare(say("unknown", "unknown", t("dashboard.zone.neither")));
  }
  if (zone.state === null || zone.role === "unreadable") {
    const why = zone.problem === null ? [] : [problemText(t, zone.problem)];
    return { head: say("unknown", "unknown", t("dashboard.zone.unknown")), why, limits: [], note };
  }
  if (zone.state === "skipped") {
    const key = zone.blocked === "zone_off" ? "off" : zone.blocked === "window_open" ? "window_open" : "skipped";
    return bare(say("pause", "idle", t(`dashboard.zone.${key}`)));
  }
  // A role this page does not know: how the zone counts is not known, so it is never said to ask.
  if (zone.role === null || !KNOWN_ROLES.includes(zone.role)) {
    return { head: say("unknown", "unknown", t("dashboard.zone.role_unknown")), why: [], limits: [], note };
  }
  const row = zoneHead(zone, view, t, language);
  const why: string[] = [];
  if (row.rule) {
    const rule = ruleText(t, zone.rule);
    if (rule !== null) why.push(rule);
  }
  if (row.cooler && zone.waiting_min !== null) {
    why.push(t("dashboard.zone.cooler", { n: formatted(zone.waiting_min, language, 0) }));
  }
  if (row.counted && zone.alone) why.push(t("dashboard.zone.double"));
  return { head: row.head, why, limits: zoneLimits(zone, view, t, language), note };
}
