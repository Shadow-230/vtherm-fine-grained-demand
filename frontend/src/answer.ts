// The answer of the plugin's `vtherm_zone_boiler_demand/dashboard` command, as the widgets read it
// (`websocket_api.py`). The command always sends every key; a part that is not there or has a
// wrong type means the page and the plugin disagree (a page left open over an update, a cut
// answer), and the read fails with `IncompleteAnswer` instead of drawing a guess. A figure that is
// not finite is "not known" (`null`); a code this page does not know is kept as it is and gets a
// general text in `wording.ts`, never the words of a code it does know.

/** What the plugin answers the boiler: heat, no heat, or "Versatile Thermostat decides". */
export type AnswerCode = "heat" | "idle" | "defer";

/** A zone's request: `null` while it cannot be known. */
export type ZoneState = "none" | "asks" | "skipped";

/** The way a zone calls the boiler: by how far below its setpoint it is, or by the power it asks for
 * (`percent`, as the plugin stores it; a person reads "by power"). */
export type Way = "temperature" | "percent";

/** A zone's part in the running call: it called, or joined it. */
export type Member = "caller" | "joined";

const ANSWER_CODES: readonly string[] = ["heat", "idle", "defer"];
const ZONE_STATES: readonly string[] = ["none", "asks", "skipped"];

/** One zone (one Versatile Thermostat thermostat the central boiler counts). The codes are the
 * entities' own (`role`, `blocked`, `problem`); one this page does not know stays as the plugin
 * sent it. */
export interface ZoneRow {
  id: string;
  /** Versatile Thermostat's name for it, or its id where the name is empty. */
  title: string;
  state: ZoneState | null;
  role: string | null;
  /** `null`: not chosen, or not known. */
  way: Way | null;
  blocked: string | null;
  problem: string | null;
  may_call: boolean;
  /** `null`: in no call. */
  member: Member | null;
  /** The regulator's request as Versatile Thermostat gives it, in per cent; nothing shows it. */
  demand: number | null;
  /** The zone's temperature and its setpoint, in the answer's `unit`, two decimals; `null` where they are
   * not known or not recent. */
  temperature: number | null;
  setpoint: number | null;
  /** In the answer's `unit`, two decimals; negative above the setpoint. */
  shortfall: number | null;
  /** By temperature: what the zone adds to the start of the boiler, as a share of it (1: the start by
   * itself); `null` by power. */
  fill: number | null;
  /** By power: the watts the zone asks for, whether it counts or not; `null` where its request or its power
   * is not known, and by temperature. */
  asked_w: number | null;
  /** By power: the zone's power as Versatile Thermostat has it, in watts; `null`: none that can be used. */
  power_w: number | null;
  /** By temperature: how far below its setpoint the zone alone starts the boiler, in the answer's `unit`. */
  own_limit: number | null;
  /** By power: at how many watts the zone alone starts the boiler; `null`: nowhere, or not known. */
  own_limit_w: number | null;
  /** The running call goes on for it. */
  holds: boolean;
  /** By temperature: how far it is from its end, in the answer's `unit`. */
  to_end: number | null;
  /** By power, while its own watts hold the running call: they do until it asks for less than this, 0: until it
   * asks for nothing; `null`: they hold none. */
  end_w: number | null;
}

/** An active repair of this plugin: the key of its text in the plugin's own translations. */
export interface IssueRow {
  id: string;
  key: string;
  placeholders: Record<string, string | number>;
}

/** What the house asks, as the plugin worked it out; `null` while the last check failed. The two sums are
 * never added: either one starts the boiler. */
export interface HouseFigures {
  /** The zones by temperature together, as a share of the start (1 starts the boiler); `null`: none has a
   * say, or it is not known. */
  shortage_fill: number | null;
  /** The watts the open zones by power ask for together, without those whose relay is in its pause; `null`: there
   * is none, or it is not known. */
  asked_w: number | null;
  /** Versatile Thermostat's own power threshold in watts: from here the zones by power start the boiler;
   * `null`: off, or not known. */
  threshold_w: number | null;
  /** The setting: how many watts under its start a call by power ends; `null`: not known. */
  hysteresis_w: number | null;
  /** While the sum by power holds the running call: it does until the zones ask for less than this together, 0:
   * until they ask for nothing; `null`: it holds none. */
  end_w: number | null;
  /** The boiler has run in the current call. */
  ran: boolean;
}

export interface View {
  answer: AnswerCode;
  reason: string;
  control: string;
  unit: string;
  zones: ZoneRow[];
  /** The ids of the thermostats Versatile Thermostat's central boiler does not count. */
  others: string[];
  issues: IssueRow[];
  house: HouseFigures | null;
}

/** What a widget shows: nothing asked yet, an answer, the plugin not running, or no answer that can
 * be trusted. */
export type Shown =
  | { kind: "loading" }
  | { kind: "view"; view: View }
  | { kind: "not_running" }
  | { kind: "unreadable" };

/** An answer without a part the widgets read, or with one of a wrong type: a page and a plugin of
 * different versions, or an answer cut short. The read fails with it. */
export class IncompleteAnswer extends Error {
  constructor(readonly part: string) {
    super(`The answer has no usable ${part}`);
    this.name = "IncompleteAnswer";
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** A finite number, else `null`: NaN, infinity, a text and a missing value are all "not known". */
function figure(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function text(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function required(answer: Record<string, unknown>, part: string): unknown {
  if (!(part in answer)) throw new IncompleteAnswer(part);
  return answer[part];
}

function zoneOf(value: unknown): ZoneRow {
  if (!isRecord(value)) throw new IncompleteAnswer("zones");
  const id = value.id;
  const title = value.title;
  if (typeof id !== "string" || typeof title !== "string") throw new IncompleteAnswer("zones");
  const state = typeof value.state === "string" && ZONE_STATES.includes(value.state) ? (value.state as ZoneState) : null;
  return {
    id,
    title: title.trim() === "" ? id : title,
    state,
    role: text(value.role),
    way: value.way === "temperature" || value.way === "percent" ? value.way : null,
    blocked: text(value.blocked),
    problem: text(value.problem),
    // Only an explicit `false` takes it away; only an explicit `true` holds the call.
    may_call: value.may_call !== false,
    member: value.member === "caller" || value.member === "joined" ? value.member : null,
    demand: figure(value.demand),
    temperature: figure(value.temperature),
    setpoint: figure(value.setpoint),
    shortfall: figure(value.shortfall),
    fill: figure(value.fill),
    asked_w: figure(value.asked_w),
    power_w: figure(value.power_w),
    own_limit: figure(value.own_limit),
    own_limit_w: figure(value.own_limit_w),
    holds: value.holds === true,
    to_end: figure(value.to_end),
    end_w: figure(value.end_w),
  };
}

function issueOf(value: unknown): IssueRow {
  const row = isRecord(value) ? value : {};
  const placeholders: Record<string, string | number> = {};
  if (isRecord(row.placeholders)) {
    for (const [name, one] of Object.entries(row.placeholders)) {
      if (typeof one === "string") placeholders[name] = one;
      else if (typeof one === "number" && Number.isFinite(one)) placeholders[name] = one;
    }
  }
  // An entry without a readable key is still a problem the plugin reported: it gets the general text.
  return { id: text(row.id) ?? "", key: text(row.key) ?? "", placeholders };
}

function houseOf(value: unknown): HouseFigures | null {
  if (value === null) return null;
  if (!isRecord(value)) throw new IncompleteAnswer("house");
  const threshold = figure(value.threshold_w);
  return {
    shortage_fill: figure(value.shortage_fill),
    asked_w: figure(value.asked_w),
    // A threshold of nothing is none: it is never drawn as a start at 0 W.
    threshold_w: threshold !== null && threshold > 0 ? threshold : null,
    hysteresis_w: figure(value.hysteresis_w),
    end_w: figure(value.end_w),
    ran: value.ran === true,
  };
}

/** The roles of a zone that needs heat with no way for the water: its valve is shut or its radiator heads are
 * switched off, or nobody knows whether it is open. */
const SHUT_ROLES: readonly (string | null)[] = ["closed", "head_off", "opening_unknown"];

/** Whether the zone counts now: it is open and adds something to a start, or it is in the running call, by
 * power not with a shut valve. */
export function zoneCounts(zone: ZoneRow): boolean {
  if (SHUT_ROLES.includes(zone.role)) return false;
  if (zone.member !== null || zone.role === "calls") return true;
  return zone.role === "adds" && ((zone.way === "percent" ? zone.asked_w : zone.fill) ?? 0) > 0;
}

function listOf(answer: Record<string, unknown>, part: string): unknown[] {
  const value = required(answer, part);
  if (!Array.isArray(value)) throw new IncompleteAnswer(part);
  return value;
}

function textOf(answer: Record<string, unknown>, part: string): string {
  const value = required(answer, part);
  if (typeof value !== "string") throw new IncompleteAnswer(part);
  return value;
}

/** The answer as a `View`. Throws `IncompleteAnswer` unless the answer is an object with `answer`
 * one of the three codes, the texts `reason`, `control` and `unit`, the lists `zones`, `others` and
 * `issues`, every zone with a text `id` and `title`, and `house` (an object or `null`). A figure that is not finite becomes `null`. */
export function viewOf(answer: unknown): View {
  if (!isRecord(answer)) throw new IncompleteAnswer("answer");
  const code = required(answer, "answer");
  if (typeof code !== "string" || !ANSWER_CODES.includes(code)) throw new IncompleteAnswer("answer");
  return {
    answer: code as AnswerCode,
    reason: textOf(answer, "reason"),
    control: textOf(answer, "control"),
    unit: textOf(answer, "unit"),
    zones: listOf(answer, "zones").map(zoneOf),
    others: listOf(answer, "others").filter((one): one is string => typeof one === "string"),
    issues: listOf(answer, "issues").map(issueOf),
    house: houseOf(required(answer, "house")),
  };
}
