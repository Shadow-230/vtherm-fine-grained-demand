// The last 24 hours for the charts, the tab's and the house card's: the answer of the plugin's
// `vtherm_zone_boiler_demand/history` command read as a `HistoryView`, how it is asked (at opening
// and every five minutes), and the pure model the chart draws and words: for every moment of the
// day how near the open zones of each way were to starting the boiler, each zone's state and the plugin's call
// to the boiler.
//
// Rules of the model (the plugin's `core/history.py` is the other side of them):
// - A point holds until the next one; the last holds until the answer's end. Before the first point
//   nothing is known.
// - A gap, a stretch before the first point and a value the plugin did not know are "no data", never
//   zero: each is its own kind (`nodata`) and has its own words.
// - By power, how near is the watts asked for as a share of Versatile Thermostat's threshold as it was then; where
//   there was none, there is no share. By temperature the plugin gives the share itself. The two are never added.
// - The watts under which a call by power ends are the plugin's own, as they were then. By temperature there is no such
//   level: a call goes on until each zone has had enough.
// - Where Versatile Thermostat (or another plugin) decided, the plugin's own call is not what the
//   boiler followed: the stretch is `vt`, whatever the call said.
// - A point names only the zones that changed; a zone it does not name is as it was.
// - Nothing here draws, and a zone's name is never put into a translated sentence.
import type { ReactiveController } from "lit";
import { IncompleteAnswer, type Way } from "./answer";
import { codeOf, NOT_RUNNING_CODES, type PollHost } from "./poll";
import { formatted, localeOf, wattsText, type Translate } from "./shared";

/** The plugin's websocket command (`history.py`, `COMMAND`). */
export const HISTORY_COMMAND = "vtherm_zone_boiler_demand/history";
/** The history is read again this often; a day's record changes slowly. */
export const HISTORY_REFRESH_MS = 300_000;
/** A request that has not been answered after this long is given up: its answer, if it ever comes, is
 * dropped, and the record is marked as not refreshed. */
export const HISTORY_TIMEOUT_MS = 60_000;

// -------------------------------------------------------------------------------------- the answer

/** A zone's state as the record says it. */
export type Mark = "none" | "full" | "full_uncounted" | "unknown";
const MARKS: readonly string[] = ["none", "full", "full_uncounted", "unknown"];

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
  /** The open zones by temperature together, as a share of the start (1); `null`: none, or not known. */
  shortage: number | null;
  /** The watts the open zones by power ask for together; `null`: none, or not known. */
  askedW: number | null;
  /** Versatile Thermostat's power threshold then; `null`: off, or not known. */
  thresholdW: number | null;
  /** What Versatile Thermostat gets; `null`: no answer. */
  call: boolean | null;
  decidedBy: Decider;
  /** The zones that changed since the point before (the first names every zone). */
  changes: { zone: number; mark: Mark }[];
  /** The watts under which the zones by power together end a call, by the setting then, at most the threshold; 0: only
   * once they ask for nothing; `null`: no threshold, or not known (a record of an earlier version has none). */
  endW: number | null;
}

export interface HistoryView {
  from: number;
  to: number;
  zones: HistoryZone[];
  points: HistoryPoint[];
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

/** A finite number ≥ 0, else `null`: a negative amount is not known either. */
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
  const threshold = amount(value[3]) || null; // a threshold of nothing is none
  const end = amount(value[7]);
  return {
    at: timeOf(value[0], "points"),
    shortage: amount(value[1]),
    askedW: amount(value[2]),
    thresholdW: threshold,
    call: typeof value[4] === "boolean" ? value[4] : null,
    decidedBy: deciderOf(value[5]),
    changes,
    endW: threshold === null || end === null || end > threshold ? null : end,
  };
}

/** The answer as a `HistoryView`. Throws `IncompleteAnswer` unless it is an object with the finite
 * times `from` < `to`, the lists `zones`, `points` and `gaps`, every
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
  return { from, to, zones, points, gaps };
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

/** A stretch of the upper chart: what the zones asked for, the start and the end by power and who decided, as they were
 * then. */
export interface LevelSpan {
  from: number;
  to: number;
  /** Nobody watched, or before the record: nothing of the rest is known. */
  gap: boolean;
  shortage: number | null;
  askedW: number | null;
  thresholdW: number | null;
  endW: number | null;
  /** The plugin's call; `null`: none, or not known. */
  call: boolean | null;
  decidedBy: Decider;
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
  levels: LevelSpan[];
  /** The ways of calling with something to show, by power first. */
  ways: Way[];
  zones: ZoneRowModel[];
  call: Span<CallKind>[];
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

/** The ways a stretch of the record knows something of, by power first. */
function waysOf(levels: readonly LevelSpan[]): Way[] {
  const ways: Way[] = [];
  if (levels.some((span) => span.askedW !== null)) ways.push("percent");
  if (levels.some((span) => span.shortage !== null)) ways.push("temperature");
  return ways;
}

/** How near a way was to starting the boiler, as a share of the start (1 starts it); `null` where that is not
 * known, and by power where there is no threshold. */
export function shareOf(span: LevelSpan, way: Way): number | null {
  if (span.gap) return null;
  if (way === "temperature") return span.shortage;
  return span.askedW === null || span.thresholdW === null ? null : span.askedW / span.thresholdW;
}

/** Where a call by power ended then, as a share of the start: 1 at the start itself, 0 only at nothing; `null` where that
 * is not known, or another decided. */
export function endOf(span: LevelSpan): number | null {
  if (span.gap || span.decidedBy !== "plugin" || span.endW === null || span.thresholdW === null) return null;
  return span.endW / span.thresholdW;
}

/** Whether the call went on though the zones by power together asked for less than its end: something else held it, a
 * zone with its own watts or by temperature. */
export function heldByOthers(span: LevelSpan): boolean {
  return endOf(span) !== null && span.call === true && span.askedW !== null && span.askedW < (span.endW ?? 0);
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
  const pieces: LevelSpan[] = [];
  const call: Span<CallKind>[] = [];
  const rows: Span<ZoneKind>[][] = view.zones.map(() => []);
  for (const moment of moments) {
    const point = moment.index === null ? undefined : view.points[moment.index];
    const marks = moment.index === null ? undefined : states[moment.index];
    pieces.push({
      from: moment.from,
      to: moment.to,
      gap: point === undefined,
      shortage: point?.shortage ?? null,
      askedW: point?.askedW ?? null,
      thresholdW: point?.thresholdW ?? null,
      endW: point?.endW ?? null,
      call: point?.call ?? null,
      decidedBy: point?.decidedBy ?? "unknown",
    });
    call.push({ from: moment.from, to: moment.to, kind: point === undefined ? "nodata" : callKindOf(point) });
    rows.forEach((row, zone) => {
      row.push({ from: moment.from, to: moment.to, kind: marks?.[zone] ?? "nodata" });
    });
  }
  const levels = joined(
    pieces,
    (a, b) =>
      a.gap === b.gap &&
      a.shortage === b.shortage &&
      a.askedW === b.askedW &&
      a.thresholdW === b.thresholdW &&
      a.endW === b.endW &&
      a.call === b.call &&
      a.decidedBy === b.decidedBy,
  );
  return {
    from: view.from,
    to: view.to,
    empty: view.points.length === 0,
    levels,
    ways: waysOf(levels),
    zones: view.zones.map((zone, index) => ({
      id: zone.id,
      title: zone.title,
      spans: joined(rows[index] ?? [], (a, b) => a.kind === b.kind),
    })),
    call: joined(call, (a, b) => a.kind === b.kind),
  };
}

/** The hours the chart can show, and those it shows first. */
export const RANGES: readonly number[] = [1, 6, 24];
export const FIRST_RANGE = 6;
/** The chart is never narrower than this, however young the record is. */
const LEAST_WINDOW_S = 900;

/** Where the record begins to know something: the first stretch with what a way asked for, a decider, a zone's state or a
 * call; the window's start where nothing is known at all. */
export function knownFrom(model: HistoryModel): number {
  const starts = [
    model.levels.find((span) => span.askedW !== null || span.shortage !== null || span.decidedBy === "vt"),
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
  const levels = clipped(model.levels, from);
  return {
    ...model,
    from,
    levels,
    ways: waysOf(levels),
    zones: model.zones.map((zone) => ({ ...zone, spans: clipped(zone.spans, from) })),
    call: clipped(model.call, from),
  };
}

/** The place of the span at `time` (clamped to the window) in a list that tiles it; -1 for an empty one. */
function indexAt(spans: readonly { from: number; to: number }[], time: number): number {
  let low = 0;
  let high = spans.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if ((spans[middle]?.from ?? Infinity) <= time) low = middle;
    else high = middle - 1;
  }
  return Math.min(low, spans.length - 1);
}

/** The span of a list that tiles the window, at `time` (clamped to the window). */
export function spanAt<T extends { from: number; to: number }>(spans: readonly T[], time: number): T | undefined {
  return spans[indexAt(spans, time)];
}

/** Which kind wins where one pixel holds several, for a bar drawn small: what asks for heat before
 * what is not known, that before what asks for nothing. */
const ZONE_PRIORITY: Readonly<Record<ZoneKind, number>> = {
  full: 5,
  full_uncounted: 4,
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
  /** A zone's name, as it is, to be drawn as text, or "By power", "Boiler call"; `null` for a
   * line that goes with the one before it. */
  label: string | null;
  text: string;
}

export interface Readout {
  /** The moment, "14:32". */
  time: string;
  lines: ReadoutLine[];
}

const ZONE_KINDS: readonly ZoneKind[] = ["none", "full", "full_uncounted", "unknown", "nodata"];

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

/** What one way asked for in a stretch, in words: "1200 W of 1500 W, stops under 1450 W", or by temperature "too
 * little"; `null` where that is not known. The end in the gauge's own words, where the plugin decided; not while a call
 * goes on under it, which something else holds. */
function levelWords(span: LevelSpan, way: Way, t: Translate, language: string): string | null {
  if (span.gap) return null;
  if (way === "temperature") {
    if (span.shortage === null) return null;
    return t(`dashboard.chart.level.${span.shortage >= 1 ? "enough" : span.shortage > 0 ? "little" : "none"}`);
  }
  if (span.askedW === null) return null;
  const asked = wattsText(span.askedW, language);
  if (span.thresholdW === null) return t("dashboard.chart.level.no_threshold", { asked });
  const power = t("dashboard.chart.level.power", { asked, start: wattsText(span.thresholdW, language) });
  const end = endOf(span);
  if (end === null || heldByOthers(span)) return power;
  const key = end <= 0 ? "ends_at_nothing" : end < 1 ? "ends_under" : "ends_at_start";
  return `${power}, ${t(`dashboard.overview.gauge.${key}`, { power: wattsText(span.endW, language) })}`;
}

/** The name of a way as a label: "By power", "By temperature". */
export function wayName(way: Way, t: Translate): string {
  return t(`dashboard.way.${way === "percent" ? "power" : "temperature"}`);
}

/** The moment `time` of the chart in words: what each way asked for and from what the boiler starts, who
 * decided, every zone and the call; each with the stretch it holds for. `ways`: those on show. Times are in
 * the browser's zone. */
export function readoutAt(
  model: HistoryModel,
  time: number,
  t: Translate,
  language: string,
  ways: readonly Way[] = model.ways,
): Readout {
  // A moment that is not a number reads as the newest one.
  const at = Number.isFinite(time) ? Math.min(Math.max(time, model.from), model.to) : model.to;
  const reference = model.to;
  const lines: ReadoutLine[] = [];
  const place = indexAt(model.levels, at);
  const now = model.levels[place];
  if (now !== undefined) {
    for (const way of ways) {
      const words = levelWords(now, way, t, language);
      // As long as the words stay the same, whatever else changed meanwhile.
      const same = (index: number): boolean => {
        const other = model.levels[index];
        return other !== undefined && levelWords(other, way, t, language) === words;
      };
      let [first, last] = [place, place];
      while (same(first - 1)) first -= 1;
      while (same(last + 1)) last += 1;
      const stretch = range(model.levels[first]?.from ?? now.from, model.levels[last]?.to ?? now.to, reference, language);
      lines.push({
        label: wayName(way, t),
        text:
          words === null
            ? t("dashboard.chart.readout.unknown", { range: stretch })
            : t("dashboard.chart.readout.zone", { state: words, range: stretch }),
      });
    }
    if (!now.gap && now.decidedBy === "vt") lines.push({ label: null, text: t("dashboard.chart.legend.vt") });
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
  return { time: dayClockText(at, reference, language), lines };
}

/** A readout as one text for a screen reader. */
export function readoutText(readout: Readout): string {
  return [readout.time, ...readout.lines.map((line) => (line.label === null ? line.text : `${line.label}: ${line.text}`))].join(". ");
}
