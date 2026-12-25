// What the wording and widget tests share: the translating function the widgets use, what Versatile
// Thermostat's boiler can say, and the cards of the shared answers.
import type { Shown } from "../src/answer";
import type { VtBoiler } from "../src/boiler";
import { translations } from "../src/texts";
import { houseCard, zoneCard, type HouseCard, type Translate, type ZoneCard } from "../src/wording";
import { answerOf, shownOf, zoneOf, type Answer, type FixtureName } from "./fixtures";

export type Language = "en" | "pl";
export const LANGUAGES: readonly Language[] = ["en", "pl"];

/** The translating function of the widgets, for one language. */
export function translator(language: string): Translate {
  return (key, params) => translations.resolve(language, key, params);
}

/** Versatile Thermostat's boiler as it says nothing at all. */
export const VT_SILENT: VtBoiler = {
  present: false,
  state: "unknown",
  notReady: false,
  startsIn: null,
  count: null,
  countThreshold: null,
  power: null,
  powerThreshold: null,
  powerUnit: "",
  callers: null,
};

/** Versatile Thermostat's boiler as it is there (its entity is known to the tile), with some parts said. */
export function vt(part: Partial<VtBoiler> = {}): VtBoiler {
  return { ...VT_SILENT, present: true, ...part };
}

/** The house card of a shared answer (with parts replaced). */
export function house(
  name: FixtureName,
  patch: Answer = {},
  language: Language = "en",
  boiler: VtBoiler = VT_SILENT,
): HouseCard {
  return houseCard(shownOf(name, patch), boiler, translator(language), language);
}

/** The house card of whatever a widget shows. */
export function houseShown(shown: Shown, language: Language = "en", boiler: VtBoiler = VT_SILENT): HouseCard {
  return houseCard(shown, boiler, translator(language), language);
}

/** The zone card of a shared answer's zone (by its title), after `change` on the zone. */
export function zone(
  name: FixtureName,
  title: string,
  change: Record<string, unknown> = {},
  language: Language = "en",
  patch: Answer = {},
): ZoneCard {
  const answer = answerOf(name, patch);
  const row = zoneOf(answer, title);
  Object.assign(row, change);
  return zoneCard(shownOf(name, answer), String(row["id"]), translator(language), language);
}

/** The zone card of a thermostat id the answer may not hold. */
export function zoneById(name: FixtureName, thermostatId: string, language: Language = "en", patch: Answer = {}): ZoneCard {
  return zoneCard(shownOf(name, patch), thermostatId, translator(language), language);
}

/** Every text a card holds, as one list. */
export function textsOf(card: HouseCard | ZoneCard): string[] {
  const found: string[] = [];
  const walk = (value: unknown): void => {
    if (typeof value === "string") found.push(value);
    else if (Array.isArray(value)) value.forEach(walk);
    else if (typeof value === "object" && value !== null) Object.values(value).forEach(walk);
  };
  // The icon and tone are names, not words.
  const clean = JSON.parse(JSON.stringify(card), (key, value) => (key === "icon" || key === "tone" ? undefined : value)) as unknown;
  walk(clean);
  return found;
}
