// The answer of the plugin's `vtherm_fine_grained_demand/dashboard` command, as the widgets read it
// (plan H §6.1 and §15.2). The command always sends every key; a part that is not there or has a
// wrong type means the page and the plugin disagree (a page left open over an update, a cut
// answer), and the read fails with `IncompleteAnswer` instead of drawing a guess. A figure that is
// not finite is "not known" (`null`); a code this page does not know is kept as it is and gets a
// general text in `wording.ts`, never the words of a code it does know.

/** What the plugin answers the boiler: heat, no heat, or "Versatile Thermostat decides". */
export type AnswerCode = "heat" | "idle" | "defer";

/** A zone's request: `null` while it cannot be known. */
export type ZoneState = "none" | "partial" | "full" | "skipped";

const ANSWER_CODES: readonly string[] = ["heat", "idle", "defer"];
const ZONE_STATES: readonly string[] = ["none", "partial", "full", "skipped"];

/** One zone (one Versatile Thermostat thermostat the central boiler counts). The codes are the
 * entities' own (`role`, `rule`, `blocked`, `problem`); one this page does not know stays as the
 * plugin sent it. */
export interface ZoneRow {
  id: string;
  /** Versatile Thermostat's name for it, or its id where the name is empty. */
  title: string;
  state: ZoneState | null;
  role: string | null;
  rule: string | null;
  blocked: string | null;
  problem: string | null;
  alone: boolean;
  /** A whole percentage. */
  demand: number | null;
  /** The zone's temperature and its setpoint, in the answer's `unit`, two decimals; `null` where they are
   * not known or not recent. An answer of an older plugin has neither. */
  temperature: number | null;
  setpoint: number | null;
  /** In the answer's `unit`, two decimals; negative above the setpoint. */
  shortfall: number | null;
  /** Whole minutes from the wait's start to the snapshot. */
  waiting_min: number | null;
}

/** An active repair of this plugin: the key of its text in the plugin's own translations. */
export interface IssueRow {
  id: string;
  key: string;
  placeholders: Record<string, string | number>;
}

/** What the house asks, as the plugin worked it out; `null` while the last check failed. */
export interface HouseFigures {
  /** The sum of weight × request, two decimals. */
  requests: number | null;
  /** Whole W; `null` while the power criterion is off. */
  power_w: number | null;
}

/** The settings now in force that the shown rules use. */
export interface Limits {
  call_on: number | null;
  call_off: number | null;
  /** Both `null`: the power criterion is off. */
  power_on_w: number | null;
  power_off_w: number | null;
  /** Whole percentages. */
  demand_on: number | null;
  demand_off: number | null;
  /** The zones' regulator rule is on. An answer of an older plugin has no such part: it counts as on. */
  demand_rule: boolean;
  /** In the answer's `unit`, two decimals; whole minutes. */
  wait_on: number | null;
  wait_min: number | null;
  /** The shortfall from which a zone asks without waiting, in the answer's `unit`, two decimals. */
  very_cold_on: number | null;
  /** `null` when partial requests are off. */
  partial_on: number | null;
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
  limits: Limits;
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
    rule: text(value.rule),
    blocked: text(value.blocked),
    problem: text(value.problem),
    alone: value.alone === true,
    demand: figure(value.demand),
    temperature: figure(value.temperature),
    setpoint: figure(value.setpoint),
    shortfall: figure(value.shortfall),
    waiting_min: figure(value.waiting_min),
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
  return { requests: figure(value.requests), power_w: figure(value.power_w) };
}

function limitsOf(value: unknown): Limits {
  if (!isRecord(value)) throw new IncompleteAnswer("limits");
  return {
    call_on: figure(value.call_on),
    call_off: figure(value.call_off),
    power_on_w: figure(value.power_on_w),
    power_off_w: figure(value.power_off_w),
    demand_on: figure(value.demand_on),
    demand_off: figure(value.demand_off),
    // Only an explicit `false` switches the line off; a missing or wrong part is the rule on.
    demand_rule: value.demand_rule !== false,
    wait_on: figure(value.wait_on),
    wait_min: figure(value.wait_min),
    very_cold_on: figure(value.very_cold_on),
    partial_on: figure(value.partial_on),
  };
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
 * `issues`, every zone with a text `id` and `title`, and `house` (an object or `null`) and `limits`
 * (an object). A figure that is not finite becomes `null`. */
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
    limits: limitsOf(required(answer, "limits")),
  };
}
