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
    fill: 0,
    asked_w: null,
    power_w: 1000,
    own_limit: 1,
    own_limit_w: null,
    holds: false,
    to_end: null,
    end_w: null,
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
    fill: 1.2,
    holds: true,
    to_end: 0.4,
    ...patch,
  });

/** A zone by power that counts with the others and is in no call: 24 % of its 1000 W is 240 W, of the threshold
 * of 800 W; from 600 W it starts the boiler alone. */
export const bedroom = (patch: Raw = {}): Raw =>
  zoneRow({
    id: "entry-bedroom",
    title: "Bedroom",
    state: "asks",
    role: "adds",
    way: "percent",
    demand: 24,
    shortfall: 0.2,
    fill: null,
    asked_w: 240,
    own_limit: null,
    own_limit_w: 600,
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
    fill: null,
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
    house: { shortage_fill: 1.2, asked_w: 240, threshold_w: 800, hysteresis_w: 50, end_w: null, ran: false },
    ...patch,
  };
}

/** What a widget shows for such an answer. */
export function shown(patch: Raw = {}): Shown {
  return { kind: "view", view: viewOf(answer(patch)) };
}
