// The widgets' texts for the dashboard (plan H §6.3): the catalogs of `catalogs.ts` (the plugin's
// entity texts, its repairs' titles, the widgets' own sentences, each in English and Polish) given to
// the dashboard's SDK, which takes flat keys ("dashboard.house.title"). Only the dashboard's module
// imports this file; the cards' module reads the catalogs through `catalogs.ts` and carries none
// of the SDK.
import { defineTranslations } from "@vtherm/dashboard-sdk";
import { ENGLISH, LANGUAGES, OTHERS, catalogOf } from "./catalogs";
import { useDashboardTexts } from "./shared";

export { LANGUAGES, catalogOf };

export const translations = defineTranslations(ENGLISH, { pl: OTHERS.pl });

// The widgets read their texts through these catalogs (the SDK's reader, which records a missing
// text), and fall back to the language the dashboard last gave them.
useDashboardTexts(translations);

export const { t } = translations;
