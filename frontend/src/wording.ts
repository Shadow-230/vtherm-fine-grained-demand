// What the two widgets say, as pure functions: the answer, Versatile
// Thermostat's boiler and a translating function go in, plain sentences with an icon and a tone come
// out. Nothing here draws or reads the page, so each sentence can be tested alone.
//
// Rules of the wording:
// - The head comes from `answer` and its reason alone; the line about who decides comes from
//   `control` alone.
// - A code this page does not know gets a general text, never the words of a code it knows: never
//   "asks", never "follows this plugin".
// - Versatile Thermostat's own thresholds are named as deciding only where they do decide and its
//   central boiler is there; the plugin's lines on the call only while Versatile Thermostat follows
//   its answer (`control` `active`). Where the plugin's answer is not used (another plugin decides,
//   Versatile Thermostat's central boiler is not set up), neither is named.
// - What a zone asks for is said in its own way: watts of its power, or how far it is below its setpoint.
// - A value that is not known is "—" or says so, never a guess and never 0; a raw key or an unfilled
//   `{placeholder}` is never shown.
import type { TranslationParams } from "@vtherm/dashboard-sdk";
import { zoneCounts, type Shown, type View, type ZoneRow } from "./answer";
import type { VtBoiler } from "./boiler";
import { formatted, wattsText, type Translate } from "./shared";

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
  /** What the plugin's call goes by now; empty where its answer is not used. */
  limits: string[];
  /** Versatile Thermostat's own thresholds, named only where they decide. */
  vtLimits: Line | null;
  /** Who heats now, as Versatile Thermostat counts it: set only together with `vtLimits`; `null`
   * where nothing is known of it. */
  vtCallers: string | null;
  /** `null`: the zones were not checked (no answer, or the last check failed). */
  zones: {
    /** Each with what it asks for, by power first, in a way the most first: "Living room (1200 W)". */
    counted: string[];
    total: number;
    closed: string[];
    /** Zones whose radiator heads are all switched off. */
    headOff: string[];
    openingUnknown: string[];
    heldOpen: string[];
    /** Zones whose thermometer is silent. */
    silent: string[];
    /** Zones for which nobody has chosen the way of calling. */
    noWay: string[];
    noPercent: string[];
    /** Zones by power that cannot start the boiler: no power threshold, or no power of theirs. */
    noPower: string[];
    /** Every zone that may not call the boiler alone, counted or not. */
    notAlone: string[];
    unreadable: string[];
  } | null;
}

export interface ZoneCard {
  head: Line;
  /** The zone's figure and what else is said of it, one sentence each. */
  why: string[];
  /** From what the boiler starts for it; or, once it runs for the zone, until when. */
  limits: string[];
  /** A grey line, when the plugin does not decide about the boiler now. */
  note: string | null;
}

/** The icon and tone of a role's sentence; a role that is not here is not worded. */
const ROLE_MARKS: Readonly<Record<string, readonly [string, Tone]>> = {
  calls: ["flame", "heat"],
  adds: ["flame", "heat"],
  held_open: ["pause", "idle"],
  warm: ["pause", "idle"],
  quiet: ["pause", "idle"],
  no_way: ["warning", "warning"],
  closed: ["warning", "warning"],
  head_off: ["warning", "warning"],
  opening_unknown: ["warning", "warning"],
  unsure: ["warning", "warning"],
  no_percent: ["warning", "warning"],
  no_power: ["warning", "warning"],
};

/** The icon and tone of the head under each reason of a decision, "heat" and "no heat" apart. */
const HEAT_MARKS: readonly string[] = ["alone", "together", "lasting"];
const IDLE_MARKS: Readonly<Record<string, readonly [string, Tone]>> = {
  nothing: ["pause", "idle"],
  below_limit: ["pause", "idle"],
  not_alone: ["warning", "warning"],
  too_short: ["pause", "idle"],
  not_open: ["pause", "idle"],
  resting: ["pause", "idle"],
  held_off: ["pause", "idle"],
  all_silent: ["warning", "warning"],
  opening_unknown: ["warning", "warning"],
  no_zone_data: ["warning", "warning"],
};

const DASH = "—";
const PLACEHOLDER = /\{\w+\}/;

const REASON_KEY = "entity.binary_sensor.heat_call.state_attributes.reason.state.";
const ROLE_KEY = "entity.sensor.zone_request.state_attributes.role.state.";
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

/** A temperature difference with its unit; "—" where it is not known. */
function degrees(value: number | null, unit: string, language: string, most: number, least = 0): string {
  return value === null ? DASH : `${formatted(value, language, most, least)}\u00a0${unit}`.trim();
}

// -------------------------------------------------------------------------------------- codes

/** A problem of a zone in the plugin's own words. */
export function problemText(t: Translate, problem: string): string {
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

/** What a zone asks for or misses, in a few words: "1200 W of 2000 W", or by temperature "0.1 °C missing";
 * `null` where that is not known. */
export function askedText(zone: ZoneRow, view: View, t: Translate, language: string): string | null {
  if (zone.way === "percent") {
    if (zone.power_w === null) return t("dashboard.overview.zone.power_missing");
    if (zone.asked_w === null) return null;
    return t("dashboard.overview.zone.asked", {
      asked: wattsText(zone.asked_w, language),
      power: wattsText(zone.power_w, language),
    });
  }
  if (zone.shortfall === null) return null;
  const size = degrees(Math.abs(zone.shortfall), view.unit, language, 2);
  if (zone.shortfall > 0) return t("dashboard.overview.zone.missing", { lack: size });
  if (zone.shortfall < 0) return t("dashboard.overview.zone.above", { over: size });
  return t("dashboard.overview.zone.at");
}

/** From what the zone starts the boiler by itself, as a figure with its unit; `null` where it does not, where
 * it is not known, and by power where only the common threshold says so (the gauge names that one). */
export function aloneLimit(zone: ZoneRow, view: View, language: string): string | null {
  if (!zone.may_call) return null;
  if (zone.way === "temperature") {
    return zone.own_limit === null ? null : degrees(zone.own_limit, view.unit, language, 2);
  }
  if (zone.way !== "percent" || zone.own_limit_w === null) return null;
  const threshold = view.house?.threshold_w ?? null;
  return threshold !== null && zone.own_limit_w >= threshold ? null : wattsText(zone.own_limit_w, language);
}

/** What a zone that counts asks for, short: "1200 W", "0.1 °C missing"; `null` where that is not known. */
function countedText(zone: ZoneRow, view: View, t: Translate, language: string): string | null {
  if (zone.way !== "percent" || zone.power_w === null) return askedText(zone, view, t, language);
  return zone.asked_w === null ? null : wattsText(zone.asked_w, language);
}

/** The zones that count, those by power first; in a way the one that asks for the most first. */
function countedZones(zones: readonly ZoneRow[]): ZoneRow[] {
  const size = (zone: ZoneRow): number => (zone.way === "percent" ? zone.asked_w : zone.fill) ?? 0;
  const place = (zone: ZoneRow): number => (zone.way === "percent" ? 0 : 1);
  return zones.filter(zoneCounts).sort((a, b) => place(a) - place(b) || size(b) - size(a));
}

/** The house's lists: what counts, the rest by role. */
function listsOf(zones: readonly ZoneRow[]) {
  const rest = zones.filter((zone) => !zoneCounts(zone));
  const by = (role: string): ZoneRow[] => rest.filter((zone) => zone.role === role);
  return {
    counted: countedZones(zones),
    closed: by("closed"),
    headOff: by("head_off"),
    openingUnknown: by("opening_unknown"),
    heldOpen: by("held_open"),
    silent: by("unsure"),
    noWay: by("no_way"),
    noPercent: by("no_percent"),
    noPower: by("no_power"),
    notAlone: zones.filter((zone) => !zone.may_call),
    unreadable: by("unreadable"),
  };
}

/** A zone's temperature in words: what it is and what it is set to. A zone that is off has no setpoint to
 * reach. */
export function temperatureText(zone: ZoneRow, view: View, t: Translate, language: string): string {
  const parts: string[] = [];
  // A silent zone comes without a state and still has its figures.
  if (zone.role !== null && zone.role !== "unreadable" && view.reason !== "evaluation_failed") {
    const degreesOf = (value: number): string => degrees(value, view.unit, language, 2);
    if (zone.temperature !== null) parts.push(degreesOf(zone.temperature));
    if (zone.setpoint !== null && zone.blocked !== "zone_off") {
      parts.push(t("dashboard.overview.zone.setpoint", { setpoint: degreesOf(zone.setpoint) }).replaceAll(" ", "\u00a0"));
    }
  }
  return parts.length === 0 ? t("dashboard.overview.zone.unknown") : parts.join(", ");
}

/** Every zone is switched off, and there is one. */
function allOff(zones: readonly ZoneRow[]): boolean {
  return zones.length > 0 && zones.every((zone) => zone.blocked === "zone_off");
}

/** The only zone that needs heat may not call the boiler alone. */
function onlyNotAlone(zones: readonly ZoneRow[]): boolean {
  const asking = zones.filter((zone) => zone.state === "asks");
  return asking.length === 1 && asking[0]?.may_call === false;
}

/** Only switched-off radiator heads keep the boiler from heating: every zone in the running call has its heads
 * off, and of the others that need heat each one is open and counts, if for too little, or has its heads off
 * too; and there is one of these. */
function onlyHeadsOff(zones: readonly ZoneRow[]): boolean {
  const missing = zones.filter((zone) => zone.member !== null || (zone.state === "asks" && zone.role !== "adds"));
  return missing.length > 0 && missing.every((zone) => zone.role === "head_off");
}

/** `unreadable`: some zone has no say: it cannot be read, its thermometer is silent, no way of calling
 * is chosen for it, or by power what it asks for is not known or starts nothing. */
function headOf(view: View, unreadable: boolean, t: Translate): { head: Line; why: string } {
  const reason = view.reason;
  const failed = reason === "evaluation_failed";
  const blind = reason === "vt_not_readable";
  const said = lookup(t, `${REASON_KEY}${reason}`);
  if (view.answer === "heat") {
    let why: string;
    if (HEAT_MARKS.includes(reason) && said !== null) why = said;
    else if (failed) why = t("dashboard.house.why.last_failed");
    else if (blind) why = t("dashboard.house.why.last_blind");
    else why = t("dashboard.house.why.unknown");
    return { head: say("flame", "heat", t("dashboard.house.head.heat")), why };
  }
  if (view.answer === "idle") {
    const mark = Object.hasOwn(IDLE_MARKS, reason) ? IDLE_MARKS[reason] : undefined;
    let [icon, tone] = mark ?? (["warning", "warning"] as const);
    let why: string;
    if (failed) why = t("dashboard.house.why.last_failed");
    else if (blind) why = t("dashboard.house.why.last_blind");
    else why = mark === undefined || said === null ? t("dashboard.house.why.unknown") : said;
    if (reason === "nothing") {
      if (allOff(view.zones)) why = t("dashboard.house.why.all_off");
      // "No heat needed" only where every zone in use has a say.
      else if (unreadable) {
        return { head: say(icon, tone, t("dashboard.house.head.not_called")), why: t("dashboard.house.why.none_readable_asks") };
      }
      return { head: say(icon, tone, t("dashboard.house.head.no_heat")), why };
    }
    if (reason === "no_zone_data" && view.zones.length === 0) why = t("dashboard.house.why.no_zone");
    if ((reason === "below_limit" || reason === "not_alone" || reason === "too_short" || reason === "not_open") && onlyNotAlone(view.zones)) {
      [icon, tone] = ["warning", "warning"];
      why = t("dashboard.house.why.only_not_alone");
    } else if (reason === "not_open" && onlyHeadsOff(view.zones)) {
      [icon, tone] = ["warning", "warning"];
      why = t("dashboard.house.why.heads_off");
    }
    return { head: say(icon, tone, t("dashboard.house.head.not_called")), why };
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
    // the figure and its unit stay on one line
    const text = t("dashboard.house.boiler.starts_in", { n }).replace(`${n} `, `${n}\u00a0`);
    lines.push(say("pause", "idle", text));
  }
  return lines;
}

/** A way of calling as the texts name it; the plugin's `percent` is "power" for a person. */
function wayKey(zone: ZoneRow): "power" | "temperature" {
  return zone.way === "percent" ? "power" : "temperature";
}

/** How far a zone of the call is from its end by temperature; `null` where that is not known. */
function leftOf(zone: ZoneRow, view: View, language: string): string | null {
  return zone.way !== "temperature" || zone.to_end === null ? null : degrees(zone.to_end, view.unit, language, 2);
}

/** Until when watts hold the running call, the sum's or a zone's own: under so many, or at nothing; none where they
 * hold none. */
function powerEnd(key: string, end: number | null, t: Translate, language: string, params: TranslationParams = {}): string[] {
  if (end === null) return [];
  return [end > 0 ? t(key, { ...params, power: wattsText(end, language) }) : t(`${key}_nothing`, params)];
}

/** What the running call still waits for from one of its zones; by power only where its own watts hold it. */
function endLines(zone: ZoneRow, view: View, t: Translate, language: string): string[] {
  const name = { zone: zone.title };
  if (zone.way === "percent") return powerEnd("dashboard.house.end.power", zone.end_w, t, language, name);
  if (!zone.holds) return [t("dashboard.house.end.along", name)];
  if (!zone.may_call) return [t("dashboard.house.end.others", name)];
  const left = leftOf(zone, view, language);
  return [left === null ? t("dashboard.house.end.unknown", name) : t("dashboard.house.end.temperature", { ...name, left })];
}

/** The boiler has run in this call and the call goes on to it: not while the heating is held off, when nothing
 * is heated and nothing may say how long the call goes on. */
export function runsOn(view: View): boolean {
  return view.house?.ran === true && view.reason !== "held_off";
}

/** What the call goes by, for an answer that is used: once the boiler has run, until when the zones by power
 * hold it together, and what is left for each zone that holds it by itself; before, that it has not started
 * yet. How the boiler starts is said by the gauges. Nothing for a call that has run and is held off. */
function ownLimits(view: View, t: Translate, language: string): string[] {
  const members = view.zones.filter((zone) => zone.member !== null);
  if (view.house?.ran === true) {
    if (!runsOn(view)) return [];
    const together = powerEnd("dashboard.house.end.together", view.house.end_w, t, language);
    return [...together, ...members.flatMap((zone) => endLines(zone, view, t, language))];
  }
  return members.length > 0 ? [t("dashboard.house.limits.taken_back")] : [];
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
        p: vt.power === null ? DASH : `${formatted(vt.power, language, 2)}\u00a0${vt.powerUnit}`.trim(),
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
  const unreadable =
    lists !== null &&
    [lists.unreadable, lists.silent, lists.noWay, lists.noPercent, lists.noPower].some((list) => list.length > 0);
  const { head, why } = headOf(view, unreadable, t);
  const used = view.control === "active" || view.control === "waiting";
  // The plugin's lines only while Versatile Thermostat follows its answer (`active`); where the
  // plugin hands the decision to Versatile Thermostat (`defer`) they are not what decides.
  const ours = view.house !== null && view.control === "active" && view.answer !== "defer";
  const limits = ours && lists !== null ? ownLimits(view, t, language) : [];
  const vtDecides = view.control === "unsupported" || (view.answer === "defer" && used);
  return {
    repairs: view.issues.map((issue) => repairText(t, issue.key, issue.placeholders)),
    head,
    why,
    decides: view.answer === "defer" && view.control === "active" ? null : decidesOf(view.control, t),
    boiler,
    limits,
    vtLimits: vtDecides && vt.present ? vtLimitsLine(vt, t, language) : null,
    vtCallers: vtDecides && vt.present ? vtCallersLine(vt, t) : null,
    zones:
      lists === null
        ? null
        : {
            counted: lists.counted.map((zone) => {
              const asked = countedText(zone, view, t, language);
              return asked === null ? zone.title : `${zone.title} (${asked})`;
            }),
            total: view.zones.length,
            closed: lists.closed.map((zone) => zone.title),
            headOff: lists.headOff.map((zone) => zone.title),
            openingUnknown: lists.openingUnknown.map((zone) => zone.title),
            heldOpen: lists.heldOpen.map((zone) => zone.title),
            silent: lists.silent.map((zone) => zone.title),
            noWay: lists.noWay.map((zone) => zone.title),
            noPercent: lists.noPercent.map((zone) => zone.title),
            noPower: lists.noPower.map((zone) => zone.title),
            notAlone: lists.notAlone.map((zone) => zone.title),
            unreadable: lists.unreadable.map((zone) => zone.title),
          },
  };
}

// ---------------------------------------------------------------------------- the zone widget

/** What the zone asks for, as a sentence; without a way chosen, how far it is from its setpoint. */
function askedLine(zone: ZoneRow, view: View, t: Translate, language: string): string | null {
  if (zone.way === "percent") {
    if (zone.power_w === null) return t("dashboard.zone.power_missing");
    if (zone.asked_w === null) return null;
    return t("dashboard.zone.asked", {
      asked: wattsText(zone.asked_w, language),
      power: wattsText(zone.power_w, language),
    });
  }
  if (zone.shortfall === null) return null;
  const size = degrees(Math.abs(zone.shortfall), view.unit, language, 2);
  if (zone.shortfall > 0) return t("dashboard.zone.lack", { lack: size });
  if (zone.shortfall < 0) return t("dashboard.zone.above", { over: size });
  return t("dashboard.zone.at");
}

/** From what the boiler starts for the zone; or, once the running call goes on for it, until when. */
function callLines(zone: ZoneRow, view: View, t: Translate, language: string): string[] {
  if (zone.way === null) return [];
  if (view.house !== null && runsOn(view) && zone.holds) {
    if (zone.way === "percent") {
      return [
        ...powerEnd("dashboard.zone.until_together", view.house.end_w, t, language),
        ...powerEnd("dashboard.zone.until_power", zone.end_w, t, language),
      ];
    }
    if (!zone.may_call) return [t("dashboard.zone.until_others")];
    const left = leftOf(zone, view, language);
    return left === null ? [] : [t("dashboard.zone.until_temperature", { left })];
  }
  const lines: string[] = [];
  const limit = aloneLimit(zone, view, language);
  // Where the plugin gives no answer of its own, the threshold may only be not known; a zone with a figure of
  // its own starts the boiler without it.
  if (zone.way === "percent" && view.house !== null && view.answer !== "defer") {
    const threshold = view.house.threshold_w;
    if (threshold !== null) lines.push(t("dashboard.zone.together", { power: wattsText(threshold, language) }));
    else if (limit === null) lines.push(t("dashboard.zone.no_threshold"));
  }
  if (!zone.may_call) lines.push(t("dashboard.zone.not_alone"));
  else if (limit !== null) lines.push(t(`dashboard.zone.alone_${wayKey(zone)}`, { limit }));
  return lines;
}

/** The zone counts, but adds nothing now: it may not call alone and no other of its way counts. */
function addsNothing(zone: ZoneRow, view: View): boolean {
  if (zone.role !== "adds" || zone.member !== null) return false;
  if (zone.way !== "percent") return (zone.fill ?? 0) <= 0;
  const others = view.zones.some((one) => one !== zone && one.way === "percent" && zoneCounts(one));
  return !zoneCounts(zone) || (!zone.may_call && !others);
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
  const problem = zone.problem === null ? [] : [problemText(t, zone.problem)];
  // By role: a zone that is silent or whose request is not known has no state and has its own sentence.
  if (zone.role === null || zone.role === "unreadable") {
    return { ...bare(say("unknown", "unknown", t("dashboard.zone.unknown"))), why: problem };
  }
  if (zone.state === "skipped") {
    const known = zone.blocked === "window_open" || zone.blocked === "cooling";
    const key = zone.blocked === "zone_off" ? "off" : known ? zone.blocked : "skipped";
    return { ...bare(say("pause", "idle", t(`dashboard.zone.${key}`))), why: problem };
  }
  // A role this page does not know: how the zone counts is not known, so it is never said to ask.
  const mark = Object.hasOwn(ROLE_MARKS, zone.role) ? ROLE_MARKS[zone.role] : undefined;
  const said = lookup(t, `${ROLE_KEY}${zone.role}`);
  if (mark === undefined || said === null) {
    return { ...bare(say("unknown", "unknown", t("dashboard.zone.role_unknown"))), why: problem };
  }
  // A zone that adds nothing now and is in no call is not shown as heating anything.
  const [icon, tone] = addsNothing(zone, view) ? (["pause", "idle"] as const) : mark;
  const asked = askedLine(zone, view, t, language);
  const why = asked === null ? problem : [asked, ...problem];
  // Only for a zone the boiler could heat now: not one that is off, or that is not counted.
  const held = view.reason === "held_off" ? t("dashboard.zone.held_off") : null;
  return { head: say(icon, tone, said), why, limits: callLines(zone, view, t, language), note: note ?? held };
}
