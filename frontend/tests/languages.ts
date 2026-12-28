// What the tests share that needs no shared answer: the languages, the translating function and what
// Versatile Thermostat's boiler can say.
import type { VtBoiler } from "../src/boiler";
import { translations } from "../src/texts";
import type { HouseCard, Translate, ZoneCard } from "../src/wording";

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
