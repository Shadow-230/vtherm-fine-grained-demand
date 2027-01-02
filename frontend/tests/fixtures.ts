// The shared answers of the command (`tests/fixtures/*.json`, described in its README): the Python
// tests build each house and compare the command's answer with the same file, so what the widgets are
// tested with is what the plugin really sends.
import defer_active_full_zone from "./fixtures/defer-active-full-zone.json";
import defer_failed from "./fixtures/defer-failed.json";
import defer_not_readable from "./fixtures/defer-not-readable.json";
import heat_alone from "./fixtures/heat-alone.json";
import heat_control_taken from "./fixtures/heat-control-taken.json";
import heat_empty_title from "./fixtures/heat-empty-title.json";
import heat_fahrenheit from "./fixtures/heat-fahrenheit.json";
import heat_failed from "./fixtures/heat-failed.json";
import heat_lasting from "./fixtures/heat-lasting.json";
import heat_roles from "./fixtures/heat-roles.json";
import heat_together from "./fixtures/heat-together.json";
import idle_all_off from "./fixtures/idle-all-off.json";
import idle_all_silent from "./fixtures/idle-all-silent.json";
import idle_below_limit from "./fixtures/idle-below-limit.json";
import idle_custom_limits from "./fixtures/idle-custom-limits.json";
import idle_held_off from "./fixtures/idle-held-off.json";
import idle_no_power from "./fixtures/idle-no-power.json";
import idle_no_zone_data from "./fixtures/idle-no-zone-data.json";
import idle_no_zones from "./fixtures/idle-no-zones.json";
import idle_not_alone from "./fixtures/idle-not-alone.json";
import idle_not_open from "./fixtures/idle-not-open.json";
import idle_nothing from "./fixtures/idle-nothing.json";
import idle_opening_unknown from "./fixtures/idle-opening-unknown.json";
import idle_resting from "./fixtures/idle-resting.json";
import idle_too_short from "./fixtures/idle-too-short.json";
import { viewOf, type Shown, type View } from "../src/answer";

/** Every shared answer, by its file name without `.json`. */
export const FIXTURES = {
  "defer-active-full-zone": defer_active_full_zone,
  "defer-failed": defer_failed,
  "defer-not-readable": defer_not_readable,
  "heat-alone": heat_alone,
  "heat-control-taken": heat_control_taken,
  "heat-empty-title": heat_empty_title,
  "heat-fahrenheit": heat_fahrenheit,
  "heat-failed": heat_failed,
  "heat-lasting": heat_lasting,
  "heat-roles": heat_roles,
  "heat-together": heat_together,
  "idle-all-off": idle_all_off,
  "idle-all-silent": idle_all_silent,
  "idle-below-limit": idle_below_limit,
  "idle-custom-limits": idle_custom_limits,
  "idle-held-off": idle_held_off,
  "idle-no-power": idle_no_power,
  "idle-no-zone-data": idle_no_zone_data,
  "idle-no-zones": idle_no_zones,
  "idle-not-alone": idle_not_alone,
  "idle-not-open": idle_not_open,
  "idle-nothing": idle_nothing,
  "idle-opening-unknown": idle_opening_unknown,
  "idle-resting": idle_resting,
  "idle-too-short": idle_too_short,
} as const;

export type FixtureName = keyof typeof FIXTURES;

/** What the command answers, as plain data a test may change a part of. */
export type Answer = Record<string, unknown>;

/** A copy of a shared answer with some parts replaced. */
export function answerOf(name: FixtureName, patch: Answer = {}): Answer {
  return { ...structuredClone(FIXTURES[name] as unknown as Answer), ...patch };
}

/** The view of a shared answer (with some parts replaced), as the widgets read it. */
export function viewOfFixture(name: FixtureName, patch: Answer = {}): View {
  return viewOf(answerOf(name, patch));
}

/** What a widget shows for such an answer. */
export function shownOf(name: FixtureName, patch: Answer = {}): Shown {
  return { kind: "view", view: viewOfFixture(name, patch) };
}

/** The shared answer's one zone, by its title. */
export function zoneOf(answer: Answer, title: string): Record<string, unknown> {
  const zones = answer["zones"] as Record<string, unknown>[];
  const found = zones.find((zone) => zone["title"] === title);
  if (found === undefined) throw new Error(`No zone titled ${title}`);
  return found;
}
