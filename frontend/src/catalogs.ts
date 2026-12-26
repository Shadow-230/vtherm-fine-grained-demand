// The plugin's texts as flat catalogs, and the function that reads them, with no part of the
// dashboard's SDK in it: the cards' module (`cards.ts`) takes its words from here, so it carries none
// of the SDK as a value. `texts.ts` gives the same catalogs to the dashboard, which has its own
// reader of them. The catalogs are made of three parts, each in English and Polish: the plugin's
// own entity texts (`entity`: the rules, the problems), its repairs' titles (`issues`), both read
// from the plugin's translations so a rule or a repair is worded in one place only, and the
// widgets' own sentences (`dashboard`, `frontend/translations`). The files nest the keys; the
// catalogs are flat ("dashboard.house.title"). Only these sections are imported, so the module
// carries none of the plugin's other texts.
import { entity as entityEn, issues as issuesEn } from "../../custom_components/vtherm_fine_grained_demand/translations/en.json";
import { entity as entityPl, issues as issuesPl } from "../../custom_components/vtherm_fine_grained_demand/translations/pl.json";
import { dashboard as dashboardEn } from "../translations/en.json";
import { dashboard as dashboardPl } from "../translations/pl.json";

interface Section {
  readonly [key: string]: string | Section;
}

/** A flat catalog: a text for each dotted key. */
export type FlatCatalog = Readonly<Record<string, string>>;

/** What fills a `{name}` of a text. */
export type TextParams = Readonly<Record<string, string | number>>;

/** A nested section as a flat catalog: `{house: {title}}` → `{"house.title"}`. */
export function catalogOf(section: Section, prefix = ""): Record<string, string> {
  const catalog: Record<string, string> = {};
  for (const [name, value] of Object.entries(section)) {
    if (typeof value === "string") catalog[`${prefix}${name}`] = value;
    else Object.assign(catalog, catalogOf(value, `${prefix}${name}.`));
  }
  return catalog;
}

/** The languages of the plugin's texts besides English: each complete. */
export const LANGUAGES = ["pl"] as const;

export const ENGLISH: FlatCatalog = catalogOf({ entity: entityEn, issues: issuesEn, dashboard: dashboardEn });
export const OTHERS: Readonly<Record<(typeof LANGUAGES)[number], FlatCatalog>> = {
  pl: catalogOf({ entity: entityPl, issues: issuesPl, dashboard: dashboardPl }),
};

/** A language tag as the catalogs name it: lower case, with a dash. */
function normalized(tag: string): string {
  return tag.trim().toLowerCase().replace(/_/g, "-");
}

/** The languages to try for a user's language: the full tag, the base language, then English. */
export function languageChain(language: string): string[] {
  const full = normalized(language);
  const base = full.split("-")[0] ?? full;
  return [...new Set([full, base, "en"].filter((tag) => tag !== ""))];
}

const BY_LANGUAGE = new Map<string, FlatCatalog>([["en", ENGLISH], ...Object.entries(OTHERS)]);

/** A text in the user's language, the key's English text where that language has none (key by key),
 * and the key itself where there is none at all. A `{name}` with no value is left as it is. */
export function resolveText(language: string, key: string, params: TextParams = {}): string {
  for (const tag of languageChain(language)) {
    const message = BY_LANGUAGE.get(tag)?.[key];
    if (message === undefined) continue;
    return message.replace(/\{(\w+)\}/g, (placeholder, name: string) => {
      const value = params[name];
      return value === undefined ? placeholder : String(value);
    });
  }
  return key;
}
