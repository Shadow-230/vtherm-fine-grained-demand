// What the tests share that needs no shared answer: the languages, the translating function and what
// Versatile Thermostat's boiler can say.
import type { VtBoiler } from "../src/boiler";
import { translations } from "../src/texts";
import type { Translate } from "../src/wording";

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
