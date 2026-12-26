// What the plugin's elements and wording share: the language of the texts, the translating
// function, and numbers and times in the language's own form. Pure, apart from reading the
// translation catalogs; nothing here draws.
import type { Hass, TranslationParams } from "@vtherm/dashboard-sdk";
import { translations } from "./texts";

/** The translating function of `texts.ts` (`t`), or a stand-in with the same shape. */
export type Translate = (key: string, params?: TranslationParams) => string;

/** The texts in the user's language. The one of Home Assistant's profile comes first: the
 * dashboard's `language` property is only one it has texts in itself (English for a Polish user of
 * 0.5.2, seen in the browser test). Then that property, then the one last given to the catalogs. */
export function languageOf(language: string | undefined, hass: Hass | undefined): string {
  return hass?.language || language || translations.language;
}

export function translate(language: string): Translate {
  return (key, params) => translations.resolve(language, key, params);
}

/** A language tag `Intl` accepts, else English: a tag it refuses must not stop an element drawing. */
export function localeOf(language: string): string {
  try {
    return Intl.getCanonicalLocales(language)[0] ?? "en";
  } catch (error) {
    if (error instanceof RangeError) return "en";
    throw error;
  }
}

/** A number in the language's own form (decimal comma in Polish), with at least `least` and at most
 * `most` decimals, never grouped, always in Latin digits (a draft is typed back and read by
 * `parseNumber`); no minus sign before a zero. */
export function formatted(value: number, language: string, most: number, least = 0): string {
  const text = new Intl.NumberFormat(localeOf(language), {
    numberingSystem: "latn",
    minimumFractionDigits: least,
    maximumFractionDigits: most,
    useGrouping: false,
  }).format(value);
  return /^-0([.,]0+)?$/.test(text) ? text.slice(1) : text;
}
