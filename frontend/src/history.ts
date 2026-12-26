// The last 24 hours for the charts, the tab's and the house card's (plan J §D.3 and §D.4): the answer of the plugin's
// `vtherm_fine_grained_demand/history` command read as a `HistoryView`, how it is asked (at opening
// and every five minutes), and the pure model the chart draws and words: for every moment of the
// day the votes with their limits as they were then, each zone's state, the plugin's call to the boiler
// and the power.
//
// Rules of the model (the plugin's `core/history.py` is the other side of them):
// - A point holds until the next one; the last holds until the answer's end. Before the first point
//   nothing is known.
// - A gap, a stretch before the first point and a value the plugin did not know are "no data", never
//   zero: each is its own kind (`nodata`) and has its own words.
// - Where Versatile Thermostat (or another plugin) decided, the plugin's own call is not what the
//   boiler followed: the stretch is `vt`, whatever the call said.
// - A point names only the zones that changed; a zone it does not name is as it was.
// - Nothing here draws, and a zone's name is never put into a translated sentence.
import type { ReactiveController } from "lit";
import { IncompleteAnswer } from "./answer";
import { codeOf, NOT_RUNNING_CODES, type PollHost } from "./poll";
import { formatted, localeOf, type Translate } from "./shared";

/** The plugin's websocket command (`history.py`, `COMMAND`). */
export const HISTORY_COMMAND = "vtherm_fine_grained_demand/history";
/** The history is read again this often; a day's record changes slowly. */
export const HISTORY_REFRESH_MS = 300_000;
/** A request that has not been answered after this long is given up: its answer, if it ever comes, is
 * dropped, and the record is marked as not refreshed. */
export const HISTORY_TIMEOUT_MS = 60_000;

// -------------------------------------------------------------------------------------- the answer

/** A zone's state as the record says it. */
export type Mark = "none" | "half" | "half_uncounted" | "full" | "full_uncounted" | "unknown";
const MARKS: readonly string[] = ["none", "half", "half_uncounted", "full", "full_uncounted", "unknown"];

/** Who decided whether the boiler heats; a code this page does not know is `unknown`. */
export type Decider = "plugin" | "vt" | "unknown";

export interface HistoryZone {
  id: string;
  /** Versatile Thermostat's name for it, or its id where the name is empty. */
  title: string;
}

export interface HistoryPoint {
  /** UTC seconds. */
  at: number;
  /** The sum of the votes; `null`: not known. */
  votes: number | null;
  /** What Versatile Thermostat gets; `null`: no answer. */
  call: boolean | null;
  callOn: number | null;
  callOff: number | null;
  decidedBy: Decider;
  /** The zones that changed since the point before (the first names every zone). */
  changes: { zone: number; mark: Mark }[];
}

export interface HistoryPower {
  onW: number | null;
  offW: number | null;
  /** Only the changes; `watts` `null`: not known. */
  points: { at: number; watts: number | null }[];
}

export interface HistoryView {
  from: number;
  to: number;
  zones: HistoryZone[];
  points: HistoryPoint[];
  /** `null`: the power criterion is off. */
  power: HistoryPower | null;
  /** Times nobody watched: (from, to), oldest first. */
  gaps: [number, number][];
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** A finite number, else `null`: NaN, infinity, a text and a missing value are all "not known". */
function figure(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

/** A finite number ≥ 0, else `null`: a negative amount of votes or watts is not known either. */
function amount(value: unknown): number | null {
  const number = figure(value);
  return number === null || number < 0 ? null : number;
}

function timeOf(value: unknown, part: string): number {
  const time = figure(value);
  if (time === null) throw new IncompleteAnswer(part);
  return time;
}

function listOf(answer: Record<string, unknown>, part: string): unknown[] {
  const value = answer[part];
  if (!Array.isArray(value)) throw new IncompleteAnswer(part);
  return value;
}

function zoneOf(value: unknown): HistoryZone {
  if (!isRecord(value) || typeof value.id !== "string" || typeof value.title !== "string") {
    throw new IncompleteAnswer("zones");
  }
  return { id: value.id, title: value.title.trim() === "" ? value.id : value.title };
}

function deciderOf(value: unknown): Decider {
  return value === "plugin" || value === "vt" ? value : "unknown";
}

function pointOf(value: unknown, zones: number): HistoryPoint {
  if (!Array.isArray(value) || value.length < 7 || !Array.isArray(value[6])) throw new IncompleteAnswer("points");
  const changes: HistoryPoint["changes"] = [];
  for (const pair of value[6]) {
    // A change that cannot be placed would leave a zone in a state it is not in: the answer is refused.
    if (!Array.isArray(pair) || pair.length !== 2) throw new IncompleteAnswer("points");
    const [index, state] = pair as [unknown, unknown];
    if (typeof index !== "number" || !Number.isInteger(index) || index < 0 || index >= zones) {
      throw new IncompleteAnswer("points");
    }
    changes.push({ zone: index, mark: typeof state === "string" && MARKS.includes(state) ? (state as Mark) : "unknown" });
  }
  return {
    at: timeOf(value[0], "points"),
    votes: amount(value[1]),
    call: typeof value[2] === "boolean" ? value[2] : null,
    callOn: amount(value[3]),
    callOff: amount(value[4]),
    decidedBy: deciderOf(value[5]),
    changes,
  };
}

function powerOf(value: unknown): HistoryPower | null {
  if (value === null) return null;
  if (!isRecord(value) || !Array.isArray(value.points)) throw new IncompleteAnswer("power");
  return {
    onW: amount(value.on_w),
    offW: amount(value.off_w),
    points: value.points.map((row): HistoryPower["points"][number] => {
      if (!Array.isArray(row) || row.length < 2) throw new IncompleteAnswer("power");
      return { at: timeOf(row[0], "power"), watts: amount(row[1]) };
    }),
  };
}

/** The answer as a `HistoryView`. Throws `IncompleteAnswer` unless it is an object with the finite
 * times `from` < `to`, the lists `zones`, `points` and `gaps`, `power` (an object or `null`), every
 * point a row of at least seven with a finite time and its zone changes placeable, in time order.
 * A figure that is not finite or is negative becomes `null` ("not known"); a state or a decider
 * this page does not know becomes `unknown`. */
export function historyOf(answer: unknown): HistoryView {
  if (!isRecord(answer)) throw new IncompleteAnswer("answer");
  const from = timeOf(answer.from, "from");
  const to = timeOf(answer.to, "to");
  if (!(from < to)) throw new IncompleteAnswer("from");
  const zones = listOf(answer, "zones").map(zoneOf);
  const points = listOf(answer, "points").map((row) => pointOf(row, zones.length));
  for (let at = 1; at < points.length; at += 1) {
    const before = points[at - 1];
    const now = points[at];
    if (before !== undefined && now !== undefined && now.at < before.at) throw new IncompleteAnswer("points");
  }
  const gaps: [number, number][] = [];
  for (const row of listOf(answer, "gaps")) {
    if (!Array.isArray(row) || row.length < 2) throw new IncompleteAnswer("gaps");
    const start = timeOf(row[0], "gaps");
    const end = timeOf(row[1], "gaps");
    if (start < end) gaps.push([start, end]);
  }
  if (!("power" in answer)) throw new IncompleteAnswer("power");
  return { from, to, zones, points, power: powerOf(answer.power), gaps };
}

// ---------------------------------------------------------------------------------- how it is asked

/** What the page shows of the history: nothing asked yet, the record (`failed`: the last refresh
 * failed, so it is older than it looks), the plugin not running, or nothing that can be read. */
export type HistoryShown =
  | { kind: "loading" }
  | { kind: "view"; view: HistoryView; failed: boolean }
  | { kind: "not_running" }
  | { kind: "unreadable" };

/** Asks for the history once the element is connected and has Home Assistant's state, then every
 * `HISTORY_REFRESH_MS`, and again when the page becomes visible after that long (a hidden page's
 * timers are slowed or paused). An answer overtaken by a newer one is dropped; once removed nothing
 * is asked, no timer runs and nothing is drawn. `retryMs`: after an ask that failed, ask again this soon
 * (a page that reads the plugin's answer too asks again when that one recovers, and gives none). */
export class HistoryPoll implements ReactiveController {
  shown: HistoryShown = { kind: "loading" };
  private timer: ReturnType<typeof setInterval> | undefined;
  private connected = false;
  private started = false;
  private latest = 0;
  private applied = 0;
  /** When the last good answer was used. */
  private goodAt: number | undefined;
  /** The time-outs of the asks in flight. */
  private readonly giveUps = new Set<ReturnType<typeof setTimeout>>();
  private readonly onVisibility = (): void => {
    if (!this.connected || globalThis.document?.visibilityState !== "visible") return;
    if (this.goodAt !== undefined && Date.now() - this.goodAt < HISTORY_REFRESH_MS) return;
    void this.ask();
    this.host.requestUpdate(); // the record on show may be `old` by now
  };

  private retry: ReturnType<typeof setTimeout> | undefined;

  constructor(
    private readonly host: PollHost,
    private readonly retryMs?: number,
  ) {
    host.addController(this);
  }

  hostConnected(): void {
    this.connected = true;
    if (this.timer === undefined) this.timer = setInterval(() => void this.ask(), HISTORY_REFRESH_MS);
    globalThis.document?.addEventListener("visibilitychange", this.onVisibility);
    if (this.host.hass !== undefined) this.begin();
  }

  hostDisconnected(): void {
    this.connected = false;
    this.started = false;
    globalThis.document?.removeEventListener("visibilitychange", this.onVisibility);
    if (this.timer !== undefined) clearInterval(this.timer);
    this.timer = undefined;
    for (const giveUp of this.giveUps) clearTimeout(giveUp);
    this.giveUps.clear();
    clearTimeout(this.retry);
    // An answer still on its way is overtaken by the removal: it is dropped when it arrives.
    this.latest += 1;
    this.applied = this.latest;
  }

  hostUpdate(): void {
    if (this.connected && this.host.hass !== undefined) this.begin();
  }

  /** Ask for the first time once connected and Home Assistant's state is there. */
  begin(): void {
    if (this.started || !this.connected || this.host.hass === undefined) return;
    this.started = true;
    void this.ask();
  }

  /** Ask now. Never rejects: what goes wrong becomes what the page shows. */
  async ask(): Promise<void> {
    const hass = this.host.hass;
    if (!this.connected || hass === undefined) return;
    this.latest += 1;
    const turn = this.latest;
    let view: HistoryView;
    let giveUp: ReturnType<typeof setTimeout> | undefined;
    try {
      // A request that hangs is given up after `HISTORY_TIMEOUT_MS`; its late answer, if any, is dropped.
      const timeout = new Promise<never>((_, reject) => {
        giveUp = setTimeout(() => reject({ code: "timeout" }), HISTORY_TIMEOUT_MS);
        this.giveUps.add(giveUp);
      });
      view = historyOf(await Promise.race([hass.callWS<unknown>({ type: HISTORY_COMMAND }), timeout]));
    } catch (error) {
      if (!this.connected || turn < this.applied) return;
      this.applied = turn;
      const code = codeOf(error);
      if (typeof code === "string" && NOT_RUNNING_CODES.includes(code)) {
        this.goodAt = undefined;
        this.show({ kind: "not_running" });
      } else if (this.shown.kind === "view") {
        // The record stays, marked as not refreshed: a day's chart does not become unreadable at once.
        this.show({ kind: "view", view: this.shown.view, failed: true });
      } else {
        this.show({ kind: "unreadable" });
      }
      if (this.retryMs !== undefined) {
        clearTimeout(this.retry);
        this.retry = setTimeout(() => void this.ask(), this.retryMs);
      }
      return;
    } finally {
      clearTimeout(giveUp);
      if (giveUp !== undefined) this.giveUps.delete(giveUp);
    }
    if (!this.connected || turn < this.applied) return;
    this.applied = turn;
    this.goodAt = Date.now();
    clearTimeout(this.retry);
    this.show({ kind: "view", view, failed: false });
  }

  /** Whether the last read failed (the record on show is none, or not refreshed) and no ask is out. */
  get failing(): boolean {
    const shown = this.shown;
    const failed = shown.kind === "not_running" || shown.kind === "unreadable" || (shown.kind === "view" && shown.failed);
    return failed && this.latest === this.applied;
  }

  /** Whether the last good read is older than two refreshes, for whatever reason (a page that slept, a
   * read that hangs): what is on show is not "now". */
  get old(): boolean {
    return this.goodAt !== undefined && Date.now() - this.goodAt > 2 * HISTORY_REFRESH_MS;
  }

  private show(shown: HistoryShown): void {
    this.shown = shown;
    this.host.requestUpdate();
  }
}

// ------------------------------------------------------------------------------------------ the model

/** A stretch of the day with one value. */
export interface Span<K> {
  from: number;
  to: number;
  kind: K;
}

/** What a zone's bar says of a stretch; `nodata`: a gap, before the record, or not known. */
export type ZoneKind = Mark | "nodata";
/** What the call's bar says: the plugin called or did not; `vt`: Versatile Thermostat or another
 * plugin decided; `nodata`. */
export type CallKind = "heat" | "idle" | "vt" | "nodata";

/** A stretch of the votes chart: the votes, the limits and who decided, as they were then. */
export interface VotesSpan {
  from: number;
  to: number;
  /** Nobody watched, or before the record: nothing of the rest is known. */
  gap: boolean;
  votes: number | null;
  callOn: number | null;
  callOff: number | null;
  decidedBy: Decider;
}

export interface PowerSpan {
  from: number;
  to: number;
  /** `null`: not known. */
  watts: number | null;
}

export interface ZoneRowModel {
  id: string;
  title: string;
  spans: Span<ZoneKind>[];
}

export interface HistoryModel {
  from: number;
  to: number;
  /** The record has no point at all: the chart fills with time. */
  empty: boolean;
  votes: VotesSpan[];
  zones: ZoneRowModel[];
  call: Span<CallKind>[];
  /** `null`: the power criterion is off. */
  power: { onW: number | null; offW: number | null; spans: PowerSpan[] } | null;
}

/** The gaps clipped to the window, in order, overlapping or touching ones made one. */
export function mergedGaps(gaps: readonly (readonly [number, number])[], from: number, to: number): [number, number][] {
  const clipped = gaps
    .map(([start, end]): [number, number] => [Math.max(start, from), Math.min(end, to)])
    .filter(([start, end]) => start < end)
    .sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const merged: [number, number][] = [];
  for (const gap of clipped) {
    const last = merged[merged.length - 1];
    if (last !== undefined && gap[0] <= last[1]) last[1] = Math.max(last[1], gap[1]);
    else merged.push([gap[0], gap[1]]);
  }
  return merged;
}

/** One stretch in which nothing changes in anything the chart shows. */
interface Moment {
  from: number;
  to: number;
  /** `null`: a gap, or before the first point. */
  index: number | null;
}

/** The window cut at every point and every gap's edge: the pieces tile `[from, to]`. */
function momentsOf(view: HistoryView): Moment[] {
  const { from, to } = view;
  const gaps = mergedGaps(view.gaps, from, to);
  const cuts = new Set<number>([from, to]);
  for (const point of view.points) if (point.at > from && point.at < to) cuts.add(point.at);
  for (const [start, end] of gaps) {
    cuts.add(start);
    cuts.add(end);
  }
  const edges = [...cuts].sort((a, b) => a - b);
  const moments: Moment[] = [];
  let point = -1; // the last point at or before the piece's start
  let gap = 0;
  for (let at = 0; at + 1 < edges.length; at += 1) {
    const start = edges[at] ?? from;
    const end = edges[at + 1] ?? to;
    while (point + 1 < view.points.length && (view.points[point + 1]?.at ?? Infinity) <= start) point += 1;
    while (gap < gaps.length && (gaps[gap]?.[1] ?? Infinity) <= start) gap += 1;
    const inGap = gap < gaps.length && (gaps[gap]?.[0] ?? Infinity) <= start;
    moments.push({ from: start, to: end, index: inGap || point < 0 ? null : point });
  }
  return moments;
}

/** The span list with neighbours of the same value made one. */
function joined<T extends { from: number; to: number }>(spans: T[], same: (a: T, b: T) => boolean): T[] {
  const out: T[] = [];
  for (const span of spans) {
    const last = out[out.length - 1];
    if (last !== undefined && same(last, span)) last.to = span.to;
    else out.push({ ...span });
  }
  return out;
}

function callKindOf(point: HistoryPoint): CallKind {
  if (point.decidedBy === "vt") return "vt";
  if (point.decidedBy === "unknown" || point.call === null) return "nodata";
  return point.call ? "heat" : "idle";
}

/** The model of a record: what to draw for each moment of the day. */
export function modelOf(view: HistoryView): HistoryModel {
  const moments = momentsOf(view);
  // Every zone's state after each point: the changes carried forward.
  const states: Mark[][] = [];
  const current: Mark[] = view.zones.map(() => "unknown");
  for (const point of view.points) {
    for (const change of point.changes) current[change.zone] = change.mark;
    states.push(current.slice());
  }
  const votes: VotesSpan[] = [];
  const call: Span<CallKind>[] = [];
  const rows: Span<ZoneKind>[][] = view.zones.map(() => []);
  for (const moment of moments) {
    const point = moment.index === null ? undefined : view.points[moment.index];
    const marks = moment.index === null ? undefined : states[moment.index];
    votes.push({
      from: moment.from,
      to: moment.to,
      gap: point === undefined,
      votes: point?.votes ?? null,
      callOn: point?.callOn ?? null,
      callOff: point?.callOff ?? null,
      decidedBy: point?.decidedBy ?? "unknown",
    });
    call.push({ from: moment.from, to: moment.to, kind: point === undefined ? "nodata" : callKindOf(point) });
    rows.forEach((row, zone) => {
      row.push({ from: moment.from, to: moment.to, kind: marks?.[zone] ?? "nodata" });
    });
  }
  let power: HistoryModel["power"] = null;
  if (view.power !== null) {
    const changes = view.power.points;
    let at = -1;
    const spans: PowerSpan[] = [];
    for (const moment of moments) {
      while (at + 1 < changes.length && (changes[at + 1]?.at ?? Infinity) <= moment.from) at += 1;
      const known = moment.index !== null && at >= 0;
      spans.push({ from: moment.from, to: moment.to, watts: known ? (changes[at]?.watts ?? null) : null });
    }
    power = {
      onW: view.power.onW,
      offW: view.power.offW,
      spans: joined(spans, (a, b) => a.watts === b.watts),
    };
  }
  return {
    from: view.from,
    to: view.to,
    empty: view.points.length === 0,
    votes: joined(
      votes,
      (a, b) =>
        a.gap === b.gap &&
        a.votes === b.votes &&
        a.callOn === b.callOn &&
        a.callOff === b.callOff &&
        a.decidedBy === b.decidedBy,
    ),
    zones: view.zones.map((zone, index) => ({
      id: zone.id,
      title: zone.title,
      spans: joined(rows[index] ?? [], (a, b) => a.kind === b.kind),
    })),
    call: joined(call, (a, b) => a.kind === b.kind),
    power,
  };
}

/** The hours the chart can show, and those it shows first. */
export const RANGES: readonly number[] = [1, 6, 24];
export const FIRST_RANGE = 6;
/** The chart is never narrower than this, however young the record is. */
const LEAST_WINDOW_S = 900;

/** Where the record begins to know something: the first stretch with votes, a decider, a zone's state or a
 * call; the window's start where nothing is known at all. */
export function knownFrom(model: HistoryModel): number {
  const starts = [
    model.votes.find((span) => !span.gap && (span.votes !== null || span.decidedBy === "vt")),
    model.call.find((span) => span.kind !== "nodata"),
    ...model.zones.map((zone) => zone.spans.find((span) => span.kind !== "nodata" && span.kind !== "unknown")),
  ].flatMap((span) => (span === undefined ? [] : [span.from]));
  return starts.length === 0 ? model.from : Math.min(...starts);
}

function clipped<T extends { from: number; to: number }>(spans: readonly T[], from: number): T[] {
  return spans.filter((span) => span.to > from).map((span) => (span.from < from ? { ...span, from } : span));
}

/** The last `hours` of a model, for drawing. It begins where the record does when that is later, so a young
 * record is not pressed against the edge. The words of a moment read the whole model, not this. */
export function windowOf(model: HistoryModel, hours: number): HistoryModel {
  const start = Math.min(Math.max(model.to - hours * 3600, knownFrom(model)), model.to - LEAST_WINDOW_S);
  const from = Math.max(model.from, start);
  if (from === model.from) return model;
  return {
    ...model,
    from,
    votes: clipped(model.votes, from),
    zones: model.zones.map((zone) => ({ ...zone, spans: clipped(zone.spans, from) })),
    call: clipped(model.call, from),
    power: model.power === null ? null : { ...model.power, spans: clipped(model.power.spans, from) },
  };
}

/** The span of a list that tiles the window, at `time` (clamped to the window). */
export function spanAt<T extends { from: number; to: number }>(spans: readonly T[], time: number): T | undefined {
  if (spans.length === 0) return undefined;
  let low = 0;
  let high = spans.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if ((spans[middle]?.from ?? Infinity) <= time) low = middle;
    else high = middle - 1;
  }
  return spans[low];
}

/** Which kind wins where one pixel holds several, for a bar drawn small: what asks for heat before
 * what is not known, that before what asks for nothing. */
const ZONE_PRIORITY: Readonly<Record<ZoneKind, number>> = {
  full: 7,
  full_uncounted: 6,
  half: 5,
  half_uncounted: 4,
  unknown: 3,
  nodata: 2,
  none: 1,
};
const CALL_PRIORITY: Readonly<Record<CallKind, number>> = { heat: 4, vt: 3, nodata: 2, idle: 1 };

/** The spans of a bar for `pixels` columns: as they are while there are few, else each column has
 * the kind of highest `priority` of those that fall in it (so a short stretch is never lost, only
 * lengthened to a pixel). The words of the chart never use this; they read the exact spans. */
export function reducedSpans<K extends string>(
  spans: readonly Span<K>[],
  from: number,
  to: number,
  pixels: number,
  priority: Readonly<Record<K, number>>,
): Span<K>[] {
  const columns = Math.max(1, Math.floor(pixels));
  if (spans.length <= columns * 2) return [...spans];
  const step = (to - from) / columns;
  const out: Span<K>[] = [];
  let first = 0;
  for (let column = 0; column < columns; column += 1) {
    const low = from + column * step;
    const high = column === columns - 1 ? to : low + step;
    while (first < spans.length && (spans[first]?.to ?? Infinity) <= low) first += 1;
    let best: K | undefined;
    for (let at = first; at < spans.length; at += 1) {
      const span = spans[at];
      if (span === undefined || span.from >= high) break;
      if (best === undefined || priority[span.kind] > priority[best]) best = span.kind;
    }
    if (best === undefined) continue;
    const last = out[out.length - 1];
    if (last !== undefined && last.kind === best) last.to = high;
    else out.push({ from: low, to: high, kind: best });
  }
  return out;
}

export const reducedZone = (spans: readonly Span<ZoneKind>[], from: number, to: number, pixels: number) =>
  reducedSpans(spans, from, to, pixels, ZONE_PRIORITY);
export const reducedCall = (spans: readonly Span<CallKind>[], from: number, to: number, pixels: number) =>
  reducedSpans(spans, from, to, pixels, CALL_PRIORITY);

// ----------------------------------------------------------------------------------------- the scales

/** The top of the votes chart and the lines across it: whole votes, at least two. */
export function votesScale(spans: readonly VotesSpan[]): { max: number; ticks: number[] } {
  let top = 0;
  for (const span of spans) {
    for (const value of [span.votes, span.callOn, span.callOff]) if (value !== null && value > top) top = value;
  }
  const max = Math.max(2, Math.ceil(top));
  const step = max <= 4 ? 1 : max <= 10 ? 2 : Math.ceil(max / 5);
  const ticks: number[] = [];
  for (let value = 0; value <= max; value += step) ticks.push(value);
  return { max, ticks };
}

/** The top of the power chart: 1, 2 or 5 times a power of ten, and the lines across it. */
export function powerScale(
  spans: readonly PowerSpan[],
  onW: number | null,
  offW: number | null,
): { max: number; ticks: number[] } {
  let top = Math.max(onW ?? 0, offW ?? 0);
  for (const span of spans) if (span.watts !== null && span.watts > top) top = span.watts;
  if (top <= 0) return { max: 1, ticks: [0, 1] };
  const base = 10 ** Math.floor(Math.log10(top));
  const max = [1, 2, 5, 10].map((one) => one * base).find((one) => one >= top) ?? 10 * base;
  return { max, ticks: [0, max / 2, max] };
}

// ------------------------------------------------------------------------------------- times in words

const clocks = new Map<string, Intl.DateTimeFormat>();

function clockFormat(language: string, options: Intl.DateTimeFormatOptions, key: string): Intl.DateTimeFormat {
  const id = `${key}|${language}`;
  let format = clocks.get(id);
  if (format === undefined) {
    format = new Intl.DateTimeFormat(localeOf(language), options);
    clocks.set(id, format);
  }
  return format;
}

/** The time of day in the browser's time zone and the language's own form ("14:32"). */
export function clockText(at: number, language: string): string {
  return clockFormat(language, { hour: "2-digit", minute: "2-digit" }, "clock").format(new Date(at * 1000));
}

/** The same with the weekday ("pt. 14:32") for a time that is not on the day of `reference`. */
export function dayClockText(at: number, reference: number, language: string): string {
  return sameDay(at, reference, language) ? clockText(at, language) : weekClockText(at, language);
}

function sameDay(one: number, other: number, language: string): boolean {
  const day = clockFormat(language, { year: "numeric", month: "numeric", day: "numeric" }, "day");
  return day.format(new Date(one * 1000)) === day.format(new Date(other * 1000));
}

/** The time with its weekday, whatever the day. */
function weekClockText(at: number, language: string): string {
  const week = clockFormat(language, { weekday: "short" }, "week").format(new Date(at * 1000));
  return `${week} ${clockText(at, language)}`;
}

/** The steps of the time axis, in hours: from five minutes to six hours. */
const TICK_STEPS: readonly number[] = [1 / 12, 1 / 6, 1 / 4, 1 / 2, 1, 2, 3, 4, 6];

/** The step that gives a window of that length at most `most` marks. */
export function tickStep(from: number, to: number, most: number): number {
  return TICK_STEPS.find((step) => (to - from) / (step * 3600) <= most) ?? 6;
}

/** The marks of the time axis: every `hours`th hour of the browser's time zone, in the window; for a part of
 * an hour, every so many minutes from the full hour. */
export function ticksOf(from: number, to: number, hours: number, language: string): { at: number; label: string }[] {
  const ticks: { at: number; label: string }[] = [];
  const date = new Date(from * 1000);
  date.setMinutes(0, 0, 0);
  if (hours < 1) {
    const step = Math.round(hours * 60) * 60;
    const last = Math.floor((to - date.getTime() / 1000) / step);
    for (let at = 0; at <= Math.min(last, 60); at += 1) {
      const time = date.getTime() / 1000 + at * step;
      if (time >= from) ticks.push({ at: time, label: clockText(time, language) });
    }
    return ticks;
  }
  // At most 26 steps of one hour; a clock's change of summer time moves by an hour, not by 3600 s.
  for (let step = 0; step < 27 && date.getTime() / 1000 <= to; step += 1) {
    const at = date.getTime() / 1000;
    if (at >= from && date.getHours() % hours === 0) ticks.push({ at, label: clockText(at, language) });
    date.setHours(date.getHours() + 1);
  }
  return ticks;
}

/** "3 h 20 min", "45 min", "under a minute": seconds as a person says a length of time. */
export function durationText(seconds: number, t: Translate, language: string): string {
  const minutes = Math.round(seconds / 60);
  if (!(minutes >= 1)) return t("dashboard.chart.duration.less"); // also where it is not a number
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  const params = { h: formatted(h, language, 0), m: formatted(m, language, 0) };
  if (h === 0) return t("dashboard.chart.duration.minutes", params);
  return t(m === 0 ? "dashboard.chart.duration.hours" : "dashboard.chart.duration.both", params);
}

/** What one bar says in words for a reader who cannot see it: how long each kind lasted, longest
 * first, in the kinds' own words. */
export function summaryOf<K extends string>(
  spans: readonly Span<K>[],
  words: (kind: K) => string,
  t: Translate,
  language: string,
): string {
  const lasted = new Map<K, number>();
  for (const span of spans) lasted.set(span.kind, (lasted.get(span.kind) ?? 0) + (span.to - span.from));
  return [...lasted.entries()]
    .sort((a, b) => b[1] - a[1])
    .map(([kind, seconds]) => `${words(kind)}: ${durationText(seconds, t, language)}`)
    .join("; ");
}

// ----------------------------------------------------------------------------------- the moment in words

/** A line of the words of a moment: what it is about stands apart from the sentence. */
export interface ReadoutLine {
  /** A zone's name, as it is, to be drawn as text, or "Votes", "Boiler call", "Power"; `null` for a line
   * that goes with the one before it. */
  label: string | null;
  text: string;
}

export interface Readout {
  /** The moment, "14:32". */
  time: string;
  lines: ReadoutLine[];
}

const ZONE_KINDS: readonly ZoneKind[] = ["none", "half", "half_uncounted", "full", "full_uncounted", "unknown", "nodata"];

export function zoneWords(kind: ZoneKind, t: Translate): string {
  return t(`dashboard.chart.state.${ZONE_KINDS.includes(kind) ? kind : "unknown"}`);
}

export function callWords(kind: CallKind, t: Translate): string {
  return t(`dashboard.chart.call.${kind}`);
}

/** A stretch of time. One that ends on another day than it began names both days ("pt. 12:50–sob. 12:48"). */
function range(from: number, to: number, reference: number, language: string): string {
  if (!sameDay(from, to, language)) return `${weekClockText(from, language)}–${weekClockText(to, language)}`;
  return `${dayClockText(from, reference, language)}–${clockText(to, language)}`;
}

/** The moment `time` of the chart in words: the votes with their limits, who decided, every zone, the
 * call, and the power; each with the stretch it holds for. Times are in the browser's zone. */
export function readoutAt(model: HistoryModel, time: number, t: Translate, language: string): Readout {
  // A moment that is not a number reads as the newest one.
  const at = Number.isFinite(time) ? Math.min(Math.max(time, model.from), model.to) : model.to;
  const reference = model.to;
  const lines: ReadoutLine[] = [];
  const votes = spanAt(model.votes, at);
  const votesLabel = t("dashboard.chart.readout.votes_label");
  if (votes !== undefined) {
    const stretch = range(votes.from, votes.to, reference, language);
    if (votes.gap || votes.votes === null) {
      lines.push({ label: votesLabel, text: t("dashboard.chart.readout.unknown", { range: stretch }) });
    } else {
      lines.push({
        label: votesLabel,
        text: t("dashboard.chart.readout.votes", {
          votes: formatted(votes.votes, language, 2),
          on: votes.callOn === null ? "—" : formatted(votes.callOn, language, 2),
          off: votes.callOff === null ? "—" : formatted(votes.callOff, language, 2),
          range: stretch,
        }),
      });
    }
    if (!votes.gap && votes.decidedBy === "vt") lines.push({ label: null, text: t("dashboard.chart.legend.vt") });
  }
  for (const zone of model.zones) {
    const span = spanAt(zone.spans, at);
    if (span === undefined) continue;
    lines.push({
      label: zone.title,
      text: t("dashboard.chart.readout.zone", {
        state: zoneWords(span.kind, t),
        range: range(span.from, span.to, reference, language),
      }),
    });
  }
  const call = spanAt(model.call, at);
  if (call !== undefined) {
    lines.push({
      label: t("dashboard.chart.readout.call_label"),
      text: t("dashboard.chart.readout.call", {
        state: callWords(call.kind, t),
        range: range(call.from, call.to, reference, language),
      }),
    });
  }
  if (model.power !== null) {
    const span = spanAt(model.power.spans, at);
    if (span !== undefined) {
      const stretch = range(span.from, span.to, reference, language);
      lines.push({
        label: t("dashboard.chart.readout.power_label"),
        text:
          span.watts === null
            ? t("dashboard.chart.readout.unknown", { range: stretch })
            : t("dashboard.chart.readout.power", { power: formatted(span.watts, language, 0), range: stretch }),
      });
    }
  }
  return { time: dayClockText(at, reference, language), lines };
}

/** A readout as one text for a screen reader. */
export function readoutText(readout: Readout): string {
  return [readout.time, ...readout.lines.map((line) => (line.label === null ? line.text : `${line.label}: ${line.text}`))].join(". ");
}
