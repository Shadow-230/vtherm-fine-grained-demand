// Sample houses for the tests of the elements, written out here so that what a test expects does not
// hang on another file: whole answers of the `dashboard` command, under the names the shared answers
// have. The shared answers themselves (`fixtures.ts`) are checked in `fixtures.test.ts`.
import { viewOf, type Shown, type View } from "../src/answer";
import { zoneRow, type Raw } from "./made-answers";

export type Answer = Raw;

const living = (patch: Raw = {}): Raw =>
  zoneRow({
    id: "entry-living",
    title: "Living room",
    state: "asks",
    role: "calls",
    member: "caller",
    demand: 90,
    temperature: 19.8,
    setpoint: 21,
    shortfall: 1.2,
    fill: 1.2,
    holds: true,
    to_end: 1.3,
    ...patch,
  });
const bedroom = (patch: Raw = {}): Raw =>
  zoneRow({
    id: "entry-bedroom",
    title: "Bedroom",
    state: "asks",
    role: "adds",
    way: "percent",
    demand: 24,
    temperature: 20.4,
    setpoint: 21,
    shortfall: 0.6,
    fill: null,
    asked_w: 240,
    own_limit: null,
    own_limit_w: 600,
    ...patch,
  });
const hallway = (patch: Raw = {}): Raw =>
  zoneRow({
    id: "entry-hallway",
    title: "Hallway",
    state: "asks",
    role: "adds",
    temperature: 20.6,
    setpoint: 21,
    shortfall: 0.4,
    fill: 0.4,
    ...patch,
  });
const kitchen = (patch: Raw = {}): Raw =>
  zoneRow({ id: "entry-kitchen", title: "Kitchen", state: "asks", role: "closed", temperature: 20.7, setpoint: 21, shortfall: 0.3, ...patch });
const unread = (name: string, title: string, problem: string): Raw =>
  zoneRow({
    id: `entry-${name}`,
    title,
    state: null,
    role: "unreadable",
    way: null,
    blocked: problem,
    problem,
    demand: null,
    temperature: null,
    setpoint: null,
    shortfall: null,
    fill: null,
    power_w: null,
    own_limit: null,
  });
const quiet = (name: string, title: string, patch: Raw = {}): Raw => zoneRow({ id: `entry-${name}`, title, ...patch });

const repair = (id: string, key: string, placeholders: Raw = {}): Raw => ({ id, key, placeholders });
const thresholds = repair("thresholds_zero", "thresholds_zero");

function whole(patch: Raw): Raw {
  return {
    answer: "heat",
    reason: "together",
    control: "active",
    unit: "°C",
    zones: [living(), bedroom(), hallway(), kitchen(), unread("study", "Study", "stale")],
    others: ["entry-garage"],
    issues: [thresholds, repair("zone_unreadable_entry-study", "zone_stale", { zone: "Study" })],
    house: { shortage_fill: 1.6, asked_w: 240, threshold_w: 800, hysteresis_w: 50, end_w: null, ran: false },
    ...patch,
  };
}

const failed = { reason: "evaluation_failed", zones: [], issues: [thresholds], house: null };

const SAMPLES = {
  "heat-together": whole({}),
  "heat-control-taken": whole({ control: "taken", zones: [living()], issues: [repair("control_taken", "control_taken")] }),
  "heat-empty-title": whole({ zones: [living({ id: "entry-loft", title: "" })], issues: [] }),
  "heat-fahrenheit": whole({
    unit: "°F",
    zones: [
      living({ temperature: 68, setpoint: 69.8, shortfall: 1.8 }),
      bedroom({ temperature: 68.9, setpoint: 69.8, shortfall: 0.9 }),
    ],
    issues: [],
  }),
  "heat-failed": whole(failed),
  "idle-nothing": whole({
    answer: "idle",
    reason: "nothing",
    control: "waiting",
    zones: [
      quiet("bedroom", "Bedroom", { temperature: 20.7, setpoint: 21, shortfall: 0.3 }),
      quiet("living", "Living room", { shortfall: 0, temperature: 21, setpoint: 21 }),
      quiet("pantry", "Pantry", { role: "quiet" }),
      quiet("cellar", "Cellar", { role: "quiet", state: "skipped", blocked: "zone_off", temperature: 16, shortfall: null }),
      quiet("guest", "Guest room", { role: "quiet", state: "skipped", blocked: "window_open", shortfall: null }),
    ],
    issues: [],
    house: { shortage_fill: 0, asked_w: null, threshold_w: 800, hysteresis_w: 50, end_w: null, ran: false },
  }),
  "idle-below-limit": whole({
    answer: "idle",
    reason: "below_limit",
    zones: [bedroom(), hallway()],
    issues: [],
    house: { shortage_fill: 0.4, asked_w: 240, threshold_w: 800, hysteresis_w: 50, end_w: null, ran: false },
  }),
  "idle-no-zone-data": whole({
    answer: "idle",
    reason: "no_zone_data",
    zones: [unread("loft", "Loft", "not_ready"), unread("study", "Study", "stale")],
    issues: [
      repair("zone_unreadable_entry-loft", "zone_not_ready", { zone: "Loft" }),
      repair("zone_unreadable_entry-study", "zone_stale", { zone: "Study" }),
    ],
    house: { shortage_fill: null, asked_w: null, threshold_w: 800, hysteresis_w: 50, end_w: null, ran: false },
  }),
  "idle-no-zones": whole({
    answer: "idle",
    reason: "no_zone_data",
    zones: [],
    others: ["entry-cellar", "entry-garage"],
    issues: [repair("no_zones", "no_zones")],
    house: { shortage_fill: null, asked_w: null, threshold_w: 800, hysteresis_w: 50, end_w: null, ran: false },
  }),
  "defer-failed": whole({ ...failed, answer: "defer" }),
  "defer-not-readable": whole({
    answer: "defer",
    reason: "vt_not_readable",
    zones: [unread("bedroom", "Bedroom", "unlinked"), unread("living", "Living room", "unlinked")],
    issues: [
      repair("zone_unreadable_entry-bedroom", "zone_unlinked", { zone: "Bedroom" }),
      repair("zone_unreadable_entry-living", "zone_unlinked", { zone: "Living room" }),
    ],
    house: { shortage_fill: null, asked_w: null, threshold_w: 800, hysteresis_w: 50, end_w: null, ran: false },
  }),
  "defer-active-full-zone": whole({ answer: "defer", zones: [living()], issues: [], house: { shortage_fill: 1.2, asked_w: null, threshold_w: 800, hysteresis_w: 50, end_w: null, ran: false } }),
} as const;

export type SampleName = keyof typeof SAMPLES;
export const SAMPLE_NAMES = Object.keys(SAMPLES) as SampleName[];

/** A copy of a sample with some parts replaced. */
export function answerOf(name: SampleName, patch: Raw = {}): Raw {
  return { ...structuredClone(SAMPLES[name] as Raw), ...patch };
}

export function viewOfSample(name: SampleName, patch: Raw = {}): View {
  return viewOf(answerOf(name, patch));
}

export function shownOf(name: SampleName, patch: Raw = {}): Shown {
  return { kind: "view", view: viewOfSample(name, patch) };
}

/** A sample's zone, by its title. */
export function zoneOf(answer: Raw, title: string): Raw {
  const found = (answer["zones"] as Raw[]).find((zone) => zone["title"] === title);
  if (found === undefined) throw new Error(`No zone titled ${title}`);
  return found;
}
