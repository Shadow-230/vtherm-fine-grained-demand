// What the tab's tests share: sample answers of the plugin's `history` command, as `history.py` and
// `core/history.py` (`answer_of`) send them: `{from, to, zones: [{id, title}], points: [[t, votes|null,
// call|null, call_on, call_off, "plugin"|"vt", [[zone index, state]]]], power: null | {on_w, off_w,
// points: [[t, w|null]]}, gaps: [[from, to]]}`. Generic sample values only; every answer is built here,
// none is read from a shared file.
import { historyOf, type HistoryView } from "../src/history";

/** A fixed "now": 26 December 2026, 12:00 UTC. */
export const NOW = Date.UTC(2026, 11, 26, 12, 0, 0) / 1000;
export const DAY = 86_400;
export const FROM = NOW - DAY;

export const COMMAND = "vtherm_fine_grained_demand/history";

/** What the command answers: plain data a test may change a part of. */
export type Record_ = Record<string, unknown>;

/** One row of `points`: the time, the votes, the call, the two limits, who decided, the zones that changed. */
export function row(
  at: number,
  votes: number | null,
  call: boolean | null,
  on: number | null = 1,
  off: number | null = 0,
  by: string | null = "plugin",
  changes: unknown[] = [],
): unknown[] {
  return [at, votes, call, on, off, by, changes];
}

/** An empty record of a day with two zones, no point, no gap, no power. */
export function recordOf(patch: Record_ = {}): Record_ {
  return {
    from: FROM,
    to: NOW,
    zones: [
      { id: "entry-living", title: "Living room" },
      { id: "entry-bedroom", title: "Bedroom" },
    ],
    points: [],
    power: null,
    gaps: [],
    ...patch,
  };
}

/** A day with something in it: the votes change, a gap, a stretch Versatile Thermostat decided, the
 * limit changes once, and (with `power`) the power criterion on. Times in seconds after `FROM`:
 *
 * - 3600: 1.5 votes, the plugin calls; the living room has a vote, the bedroom half a vote
 * - 10800: 0.5 votes, no call; the living room asks for nothing
 * - 14400 to 18000: a gap (nobody watched)
 * - 18000: Versatile Thermostat decides, nothing known of the votes; every zone unknown
 * - 30000: 2 votes, the plugin calls, the start limit is now 1.5; the living room has a vote, the
 *   bedroom asks but does not count
 */
export const AT = { first: FROM + 3600, second: FROM + 10800, gapFrom: FROM + 14400, gapTo: FROM + 18000, vt: FROM + 18000, last: FROM + 30000 };

export function filledRecord(power = false): Record_ {
  return recordOf({
    points: [
      row(AT.first, 1.5, true, 1, 0, "plugin", [[0, "full"], [1, "half"]]),
      row(AT.second, 0.5, false, 1, 0, "plugin", [[0, "none"]]),
      row(AT.vt, null, null, 1, 0, "vt", [[0, "unknown"], [1, "unknown"]]),
      row(AT.last, 2, true, 1.5, 0, "plugin", [[0, "full"], [1, "full_uncounted"]]),
    ],
    gaps: [[AT.gapFrom, AT.gapTo]],
    power: power
      ? { on_w: 1500, off_w: 500, points: [[AT.first, 0], [AT.last, 1800]] }
      : null,
  });
}

/** The record read as the page reads it (throws where the answer is not usable). */
export function viewFor(answer: Record_ = filledRecord()): HistoryView {
  return historyOf(answer);
}

/** A small generator with a fixed seed: the same record every run. */
export function seeded(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

const STATES = ["none", "half", "half_uncounted", "full", "full_uncounted", "unknown"];

/** A busy record: `zones` zones and `points` points over the day, every point naming a few zones. */
export function busyRecord(zones: number, points: number, seed = 7, power = true): Record_ {
  const random = seeded(seed);
  const list = Array.from({ length: zones }, (_, index) => ({ id: `entry-zone-${index}`, title: `Zone number ${index + 1}` }));
  const rows: unknown[][] = [];
  for (let index = 0; index < points; index += 1) {
    const at = FROM + Math.floor(((index + 1) / (points + 1)) * DAY);
    const changes: unknown[] = [];
    for (let zone = 0; zone < zones; zone += 1) {
      if (index === 0 || random() < 0.3) changes.push([zone, STATES[Math.floor(random() * STATES.length)]]);
    }
    rows.push(row(at, Math.round(random() * 40) / 10, random() < 0.5, 1, 0, random() < 0.1 ? "vt" : "plugin", changes));
  }
  const gaps: unknown[] = [];
  for (let at = 0; at < 6; at += 1) gaps.push([FROM + at * 14_000 + 100, FROM + at * 14_000 + 600]);
  return recordOf({
    zones: list,
    points: rows,
    gaps,
    power: power
      ? { on_w: 1500, off_w: 500, points: rows.filter((_, index) => index % 3 === 0).map((one) => [one[0], Math.floor(random() * 2000)]) }
      : null,
  });
}
