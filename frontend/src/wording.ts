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
// - A value that is not known is "—", never a guess; a raw key or an unfilled `{placeholder}` is
//   never shown.
import type { TranslationParams } from "@vtherm/dashboard-sdk";
import type { Shown, View, ZoneRow } from "./answer";
import type { VtBoiler } from "./boiler";
import { START_POINTS, formatted, pointsText, type Translate } from "./shared";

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
    /** Each with its points, the most first: "Living room (60 pts)". */
    counted: string[];
    total: number;
    closed: string[];
    openingUnknown: string[];
    heldOpen: string[];
    /** Zones whose thermometer is silent. */
    silent: string[];
    /** Zones for which nobody has chosen the way of calling. */
    noWay: string[];
    noPercent: string[];
    /** Zones by per cent whose points cannot be worked out: no power threshold, or no power of theirs. */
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
  /** What it gives, in points, as a sentence; `null` where it gives none. */
  part: string | null;
  /** From what it calls the boiler alone, and until when the running call goes on for it. */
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
  too_short: ["pause", "idle"],
  not_open: ["pause", "idle"],
  resting: ["pause", "idle"],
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

/** A power in whole watts. */
function watts(value: number, language: string): string {
  return `${formatted(value, language, 0)}\u00a0W`;
}

/** A request's per cent, at most one decimal: a limit of 7.5 % never reads 7 %. */
function percent(value: number | null, language: string): string {
  return value === null ? DASH : `${formatted(value, language, 1)}%`;
}

/** A temperature difference with its unit; "—" where it is not known. */
function degrees(value: number | null, unit: string, language: string, most: number, least = 0): string {
  return value === null ? DASH : `${formatted(value, language, most, least)}\u00a0${unit}`.trim();
}

// -------------------------------------------------------------------------------------- codes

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

/** Whether a zone gives fewer points than its request and power come to, because it may not call the boiler
 * alone now: it has as many as the others together. Told by the figures, for an open zone in no call; one by
 * temperature that may not call alone shows it only where nothing is left. */
function heldBack(zone: ZoneRow, view: View): boolean {
  if (zone.role !== "adds" || zone.member !== null || zone.points === null) return false;
  if (!zone.may_call && zone.points === 0) return true;
  const threshold = view.house?.threshold_w ?? null;
  if (zone.way !== "percent" || zone.demand === null || zone.power_w === null || threshold === null || threshold <= 0) {
    return false;
  }
  // The figures are rounded: a difference of a point, or of two in a hundred, is none.
  return (zone.demand * zone.power_w) / threshold > (zone.points + 1) * 1.02;
}

/** The house's lists: what counts goes by points and call, the rest by role. */
function listsOf(zones: readonly ZoneRow[]) {
  const counts = (zone: ZoneRow): boolean => (zone.points ?? 0) > 0 || zone.member !== null;
  const rest = zones.filter((zone) => !counts(zone));
  const by = (role: string): ZoneRow[] => rest.filter((zone) => zone.role === role);
  return {
    counted: zones.filter(counts).sort((a, b) => (b.points ?? 0) - (a.points ?? 0)),
    closed: by("closed"),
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

/** A zone's temperature in words: what it is, what it is set to and how much is missing. A zone that is
 * off has no setpoint to reach, and one with its window open is not judged by it. */
export function temperatureText(zone: ZoneRow, view: View, t: Translate, language: string): string {
  const parts: string[] = [];
  // A silent zone comes without a state and still has its figures.
  if (zone.role !== null && zone.role !== "unreadable" && view.reason !== "evaluation_failed") {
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

/** Every zone is switched off, and there is one. */
function allOff(zones: readonly ZoneRow[]): boolean {
  return zones.length > 0 && zones.every((zone) => zone.blocked === "zone_off");
}

/** The only zone that needs heat may not call the boiler alone. */
function onlyNotAlone(zones: readonly ZoneRow[]): boolean {
  const asking = zones.filter((zone) => zone.state === "asks");
  return asking.length === 1 && asking[0]?.may_call === false;
}

/** `unreadable`: some zone has no say: it cannot be read, its thermometer is silent, no way of calling
 * is chosen for it, or it is set to per cent and gives none or its points cannot be worked out. */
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
    if ((reason === "below_limit" || reason === "too_short" || reason === "not_open") && onlyNotAlone(view.zones)) {
      [icon, tone] = ["warning", "warning"];
      why = t("dashboard.house.why.not_alone");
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

/** What the running call still waits for from one of its zones. */
function endLine(zone: ZoneRow, view: View, t: Translate, language: string): string {
  const name = { zone: zone.title };
  if (!zone.holds) return t("dashboard.house.end.along", name);
  if (!zone.may_call) return t("dashboard.house.end.others", name);
  if (zone.way === null || zone.to_end === null) return t("dashboard.house.end.unknown", name);
  if (zone.way === "percent") return t("dashboard.house.end.percent", { ...name, left: percent(zone.to_end, language) });
  return t("dashboard.house.end.temperature", { ...name, left: degrees(zone.to_end, view.unit, language, 2) });
}

/** What the call goes by, for an answer that is used: once the boiler has run, what is left for each
 * zone of the call; before, how the boiler starts. */
function ownLimits(view: View, counted: readonly ZoneRow[], t: Translate, language: string): string[] {
  const members = view.zones.filter((zone) => zone.member !== null);
  if (view.house?.ran === true) return members.map((zone) => endLine(zone, view, t, language));
  if (members.length > 0) return [t("dashboard.house.limits.taken_back")];
  const lines = [t("dashboard.house.limits.sum")];
  const threshold = view.house?.threshold_w ?? null;
  if (threshold !== null && threshold > 0 && view.zones.some((zone) => zone.way === "percent" && zone.state === "asks")) {
    lines.push(t("dashboard.house.limits.power", { n: START_POINTS, power: watts(threshold, language) }));
  }
  if (counted.some((zone) => !zone.may_call) || view.zones.some((zone) => zone.may_call && heldBack(zone, view))) {
    lines.push(t("dashboard.house.limits.capped"));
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
  const limits = ours && lists !== null ? ownLimits(view, lists.counted, t, language) : [];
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
            counted: lists.counted.map((zone) =>
              zone.points === null ? zone.title : `${zone.title} (${pointsText(zone.points, t, language, true)})`,
            ),
            total: view.zones.length,
            closed: lists.closed.map((zone) => zone.title),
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

/** The zone's figure in the way it calls; without a way chosen, both. */
function figureLines(zone: ZoneRow, view: View, t: Translate, language: string): string[] {
  const unchosen = zone.way === null && zone.role === "no_way";
  const lines: string[] = [];
  if ((zone.way === "temperature" || unchosen) && zone.shortfall !== null) {
    const lack = zone.shortfall;
    const size = degrees(Math.abs(lack), view.unit, language, 2);
    if (lack > 0) lines.push(t("dashboard.zone.lack", { lack: size }));
    else if (lack < 0) lines.push(t("dashboard.zone.above", { over: size }));
    else lines.push(t("dashboard.zone.at"));
  }
  if ((zone.way === "percent" || unchosen) && zone.demand !== null) {
    const demand = percent(zone.demand, language);
    lines.push(
      zone.power_w === null
        ? t("dashboard.zone.request", { demand })
        : t("dashboard.zone.request_power", { demand, power: watts(zone.power_w, language) }),
    );
  }
  return lines;
}

/** From what the zone calls the boiler alone, and until when the running call goes on for it. */
function callLines(zone: ZoneRow, view: View, t: Translate, language: string): string[] {
  const lines: string[] = [];
  const ran = view.house?.ran === true;
  const inOwnWay = (value: number): string =>
    zone.way === "percent" ? percent(value, language) : degrees(value, view.unit, language, 2);
  const suffix = zone.way === "percent" ? "pct" : "k";
  if (!zone.may_call) lines.push(t("dashboard.zone.not_alone"));
  else if (zone.way !== null && zone.own_limit !== null) {
    lines.push(t(`dashboard.zone.alone_${suffix}`, { limit: inOwnWay(zone.own_limit) }));
  } else if (zone.way === "percent" && zone.power_w !== null && (view.house?.threshold_w ?? null) !== null) {
    // Both powers are known and there is no limit: its whole power is under the threshold.
    lines.push(t("dashboard.zone.alone_never"));
  }
  if (ran && zone.holds) {
    if (!zone.may_call) lines.push(t("dashboard.zone.until_others"));
    else if (zone.way !== null && zone.to_end !== null) {
      lines.push(t(`dashboard.zone.until_${suffix}`, { left: inOwnWay(zone.to_end) }));
    }
  }
  return lines;
}

export function zoneCard(shown: Shown, thermostatId: string, t: Translate, language: string): ZoneCard {
  if (shown.kind !== "view") return { head: withoutView(shown, t), why: [], part: null, limits: [], note: null };
  const view = shown.view;
  // The plugin decides about the boiler only while it answers and Versatile Thermostat follows.
  const note = view.control === "active" && view.answer !== "defer" ? null : t("dashboard.zone.note");
  const bare = (head: Line): ZoneCard => ({ head, why: [], part: null, limits: [], note });
  if (view.reason === "evaluation_failed") return bare(say("unknown", "unknown", t("dashboard.zone.failed")));
  const zone = view.zones.find((one) => one.id === thermostatId);
  if (zone === undefined) {
    return view.others.includes(thermostatId)
      ? bare(say("pause", "idle", t("dashboard.zone.others")))
      : bare(say("unknown", "unknown", t("dashboard.zone.neither")));
  }
  const problem = zone.problem === null ? [] : [problemText(t, zone.problem)];
  // By role: a zone that is silent or gives no per cent has no state and has its own sentence.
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
  const idle = zone.role === "adds" && zone.points === 0 && zone.member === null;
  const [icon, tone] = idle ? (["pause", "idle"] as const) : mark;
  const why = figureLines(zone, view, t, language);
  if (heldBack(zone, view)) {
    // One that may call alone is held back only under the request written in for it.
    const under = zone.may_call && zone.own_limit !== null;
    why.push(under ? t("dashboard.zone.held_under", { limit: percent(zone.own_limit, language) }) : t("dashboard.zone.held"));
  }
  why.push(...problem);
  const gives = zone.role !== "no_way" && zone.points !== null && zone.points > 0;
  const part = gives ? t("dashboard.zone.part", { points: pointsText(zone.points, t, language), n: START_POINTS }) : null;
  return { head: say(icon, tone, said), why, part, limits: callLines(zone, view, t, language), note };
}
