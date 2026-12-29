// What the tab's tests share: sample answers of the plugin's `history` command, as `history.py` and
// `core/history.py` (`answer_of`) send them: `{from, to, zones: [{id, title}], points: [[t, votes|null,
// call|null, call_on, null, "plugin"|"vt", [[zone index, state]]]], power: null, gaps: [[from, to]]}`;
// the votes are the points of the open zones together, and 100 start the boiler. Generic sample values only; every answer is built here,
// none is read from a shared file.
import { historyOf, type HistoryView } from "../src/history";

/** A fixed "now": 26 December 2026, 12:00 UTC. */
export const NOW = Date.UTC(2026, 11, 26, 12, 0, 0) / 1000;
export const DAY = 86_400;
export const FROM = NOW - DAY;

export const COMMAND = "vtherm_zone_boiler_demand/history";

/** What the command answers: plain data a test may change a part of. */
export type Record_ = Record<string, unknown>;

/** One row of `points`: the time, the points, the call, the start limit and an empty place, who decided, the
 * zones that changed. */
export function row(
  at: number,
  votes: number | null,
  call: boolean | null,
  on: number | null = 100,
  off: null = null,
  by: string | null = "plugin",
  changes: unknown[] = [],
): unknown[] {
  return [at, votes, call, on, off, by, changes];
}

/** An empty record of a day with two zones, no point, no gap. */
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

/** A day with something in it: the points change, a gap, a stretch Versatile Thermostat decided. Times in
 * seconds after `FROM`:
 *
 * - 3600: 150 points, the plugin calls; the living room counts, the bedroom asks but does not count
 * - 10800: 50 points, no call; the living room needs none
 * - 14400 to 18000: a gap (nobody watched)
 * - 18000: Versatile Thermostat decides, nothing known of the points; every zone unknown
 * - 30000: 200 points, the plugin calls; the living room counts, the bedroom asks but does not count
 */
export const AT = { first: FROM + 3600, second: FROM + 10800, gapFrom: FROM + 14400, gapTo: FROM + 18000, vt: FROM + 18000, last: FROM + 30000 };

export function filledRecord(): Record_ {
  return recordOf({
    points: [
      row(AT.first, 150, true, 100, null, "plugin", [[0, "full"], [1, "full_uncounted"]]),
      row(AT.second, 50, false, 100, null, "plugin", [[0, "none"]]),
      row(AT.vt, null, null, 100, null, "vt", [[0, "unknown"], [1, "unknown"]]),
      row(AT.last, 200, true, 100, null, "plugin", [[0, "full"], [1, "full_uncounted"]]),
    ],
    gaps: [[AT.gapFrom, AT.gapTo]],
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

const STATES = ["none", "full", "full_uncounted", "unknown"];

/** A busy record: `zones` zones and `points` points over the day, every point naming a few zones. */
export function busyRecord(zones: number, points: number, seed = 7): Record_ {
  const random = seeded(seed);
  const list = Array.from({ length: zones }, (_, index) => ({ id: `entry-zone-${index}`, title: `Zone number ${index + 1}` }));
  const rows: unknown[][] = [];
  for (let index = 0; index < points; index += 1) {
    const at = FROM + Math.floor(((index + 1) / (points + 1)) * DAY);
    const changes: unknown[] = [];
    for (let zone = 0; zone < zones; zone += 1) {
      if (index === 0 || random() < 0.3) changes.push([zone, STATES[Math.floor(random() * STATES.length)]]);
    }
    rows.push(row(at, Math.round(random() * 4000) / 10, random() < 0.5, 100, null, random() < 0.1 ? "vt" : "plugin", changes));
  }
  const gaps: unknown[] = [];
  for (let at = 0; at < 6; at += 1) gaps.push([FROM + at * 14_000 + 100, FROM + at * 14_000 + 600]);
  return recordOf({ zones: list, points: rows, gaps });
}
