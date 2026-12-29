// Answers of the plugin's `dashboard` command written out in the test that reads them: a zone's row and
// a whole answer, each part of which a test may replace. Generic sample values only.
import { viewOf, type Shown } from "../src/answer";

export type Raw = Record<string, unknown>;

/** A zone that is in no call: warm enough, by temperature. */
export function zoneRow(patch: Raw = {}): Raw {
  return {
    id: "entry-zone",
    title: "Zone",
    state: "none",
    role: "warm",
    way: "temperature",
    blocked: null,
    problem: null,
    may_call: true,
    member: null,
    demand: 0,
    temperature: 21,
    setpoint: 20.5,
    shortfall: -0.5,
    points: 0,
    power_w: 1000,
    own_limit: 1,
    holds: false,
    to_end: null,
    ...patch,
  };
}

/** The zone that called the boiler and holds the call. */
export const living = (patch: Raw = {}): Raw =>
  zoneRow({
    id: "entry-living",
    title: "Living room",
    state: "asks",
    role: "calls",
    member: "caller",
    temperature: 19.3,
    setpoint: 20.5,
    shortfall: 1.2,
    points: 100,
    holds: true,
    to_end: 0.4,
    ...patch,
  });

/** A zone by per cent that counts with the others and is in no call: 24 % of its 1000 W is 240 W, 30 points
 * of the threshold of 800 W, which it reaches alone at 80 %. */
export const bedroom = (patch: Raw = {}): Raw =>
  zoneRow({
    id: "entry-bedroom",
    title: "Bedroom",
    state: "asks",
    role: "adds",
    way: "percent",
    demand: 24,
    shortfall: 0.2,
    points: 30,
    own_limit: 80,
    ...patch,
  });

/** A zone that cannot be read. */
export const study = (patch: Raw = {}): Raw =>
  zoneRow({
    id: "entry-study",
    title: "Study",
    state: null,
    role: "unreadable",
    blocked: "stale",
    problem: "stale",
    demand: null,
    temperature: null,
    setpoint: null,
    shortfall: null,
    points: null,
    power_w: null,
    own_limit: null,
    ...patch,
  });

export function answer(patch: Raw = {}): Raw {
  return {
    answer: "heat",
    reason: "together",
    control: "active",
    unit: "°C",
    zones: [living(), bedroom()],
    others: ["entry-garage"],
    issues: [],
    house: { points: 130, threshold_w: 800, ran: false },
    ...patch,
  };
}

/** What a widget shows for such an answer. */
export function shown(patch: Raw = {}): Shown {
  return { kind: "view", view: viewOf(answer(patch)) };
}
