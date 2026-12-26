// The widgets' texts (plan H §6.3). The catalogs are made of three parts, each in English and
// Polish: the plugin's own entity texts (`entity`: the rules, the problems), its repairs' titles
// (`issues`), both read from the plugin's translations so a rule or a repair is worded in one place
// only, and the widgets' own sentences (`dashboard`, `frontend/translations`). The dashboard takes
// flat keys ("dashboard.house.title"); the files nest them. Only these sections are imported, so the
// module carries none of the plugin's other texts.
import { defineTranslations, type Catalog } from "@vtherm/dashboard-sdk";
import { entity as entityEn, issues as issuesEn } from "../../custom_components/vtherm_fine_grained_demand/translations/en.json";
import { entity as entityPl, issues as issuesPl } from "../../custom_components/vtherm_fine_grained_demand/translations/pl.json";
import { dashboard as dashboardEn } from "../translations/en.json";
import { dashboard as dashboardPl } from "../translations/pl.json";

interface Section {
  readonly [key: string]: string | Section;
}

/** A nested section as the dashboard's flat catalog: `{house: {title}}` → `{"house.title"}`. */
export function catalogOf(section: Section, prefix = ""): Catalog {
  const catalog: Record<string, string> = {};
  for (const [name, value] of Object.entries(section)) {
    if (typeof value === "string") catalog[`${prefix}${name}`] = value;
    else Object.assign(catalog, catalogOf(value, `${prefix}${name}.`));
  }
  return catalog;
}

/** The languages of the plugin's texts besides English: each complete. */
export const LANGUAGES = ["pl"] as const;

export const translations = defineTranslations(
  catalogOf({ entity: entityEn, issues: issuesEn, dashboard: dashboardEn }),
  { pl: catalogOf({ entity: entityPl, issues: issuesPl, dashboard: dashboardPl }) },
);

export const { t } = translations;
