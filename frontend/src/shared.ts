// What the plugin's elements and wording share: the language of the texts, the translating
// function, and numbers and times in the language's own form. Pure, apart from reading the
// translation catalogs (`catalogs.ts`); nothing here draws. No part of the dashboard's SDK is a
// value here (only types): the cards' module imports this file too.
import type { Hass, TranslationParams } from "@vtherm/dashboard-sdk";
import { resolveText } from "./catalogs";

/** The translating function of the catalogs, or a stand-in with the same shape. */
export type Translate = (key: string, params?: TranslationParams) => string;

/** Where the language comes from when neither Home Assistant nor the element names one, and what
 * reads the texts: English and the plugin's own reader (`catalogs.ts`), unless the dashboard's
 * module says otherwise (`useDashboardTexts`). */
let fallbackLanguage: () => string = () => "en";
let resolver: (language: string, key: string, params?: TranslationParams) => string = resolveText;

/** What the dashboard's module sets, so that its elements read their texts through the dashboard's own
 * catalogs (the SDK's reader, which records a missing text) and fall back to the language the
 * dashboard last gave them. The cards' module never calls it. */
export function useDashboardTexts(texts: {
  readonly language: string;
  resolve(language: string, key: string, params?: TranslationParams): string;
}): void {
  fallbackLanguage = () => texts.language;
  resolver = (language, key, params) => texts.resolve(language, key, params);
}

/** The texts in the user's language. The one of Home Assistant's profile comes first: the
 * dashboard's `language` property is only one it has texts in itself (English for a Polish user of
 * 0.5.2, seen in the browser test). Then that property, then the fallback. */
export function languageOf(language: string | undefined, hass: Hass | undefined): string {
  return hass?.language || language || fallbackLanguage();
}

export function translate(language: string): Translate {
  return (key, params) => resolver(language, key, params);
}

/** A share of the measure that starts the boiler, in per cent of it: whole, rounded down, so that
 * it is never shown as reached while it is not; "—" where it is not known. */
export function shareText(value: number | null, language: string): string {
  if (value === null || !Number.isFinite(value)) return "—";
  const whole = Math.floor(value);
  if (whole > 999) return translate(language)("dashboard.overview.gauge.over", { n: "999%" });
  return `${formatted(whole, language, 0)}%`;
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
