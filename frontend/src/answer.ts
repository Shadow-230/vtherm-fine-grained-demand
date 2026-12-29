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

/** The way a zone calls the boiler: by how far below its setpoint it is, or by its request. */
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
  /** The request, in per cent. */
  demand: number | null;
  /** The zone's temperature and its setpoint, in the answer's `unit`, two decimals; `null` where they are
   * not known or not recent. An answer of an older plugin has neither. */
  temperature: number | null;
  setpoint: number | null;
  /** In the answer's `unit`, two decimals; negative above the setpoint. */
  shortfall: number | null;
  /** What the zone gives towards the start of the boiler, in points: `START_POINTS` start it, and one zone
   * may have more. */
  points: number | null;
  /** The zone's power as Versatile Thermostat has it, in watts; `null`: none that can be used. */
  power_w: number | null;
  /** Where the zone alone starts the boiler, in its way's own unit: the answer's `unit`, or per cent;
   * `null`: nowhere, or not known. */
  own_limit: number | null;
  /** The running call goes on for it. */
  holds: boolean;
  /** How far it is from its end, in its way's own unit. */
  to_end: number | null;
}

/** An active repair of this plugin: the key of its text in the plugin's own translations. */
export interface IssueRow {
  id: string;
  key: string;
  placeholders: Record<string, string | number>;
}

/** What the house asks, as the plugin worked it out; `null` while the last check failed. */
export interface HouseFigures {
  /** The points of the open zones together. */
  points: number | null;
  /** Versatile Thermostat's own power threshold in watts, which is `START_POINTS` for the zones by per cent;
   * `null`: off, or not known. */
  threshold_w: number | null;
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
    points: figure(value.points),
    power_w: figure(value.power_w),
    own_limit: figure(value.own_limit),
    holds: value.holds === true,
    to_end: figure(value.to_end),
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
  return { points: figure(value.points), threshold_w: figure(value.threshold_w), ran: value.ran === true };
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
