/// <reference types="node" />
// @vitest-environment happy-dom
// The plugin's tab as data (`tab.ts`, plan J §D.2) and the texts of the whole dashboard module: the
// ids the dashboard is told, where the tab stands, what its pages are called; and that both languages
// hold the same keys, with the same placeholders, and that every key the code uses exists.
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import type { FakeHost } from "@vtherm/dashboard-sdk/testing";
import { afterEach, describe, expect, it, vi } from "vitest";
import { OVERVIEW_TAG, defineOverview } from "../src/overview";
import { ADD_ONS_TAB, PAGES, TAB_ID, tabContributions } from "../src/tab";
import { LANGUAGES, catalogOf, translations } from "../src/texts";
import { ADD_ONS_TAB as STAND_IN_ADD_ONS_TAB, hostWithNatives } from "./dashboard-host";
import dashboardEn from "../translations/en.json";
import dashboardPl from "../translations/pl.json";

const here = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(here, "../..");
const SRC = resolve(here, "../src");

let host: FakeHost | undefined;

afterEach(() => {
  host?.uninstall();
  host = undefined;
  vi.resetModules();
});

describe("the tab's identifiers", () => {
  it("are the plugin's, as the Python side registers it", () => {
    const source = readFileSync(join(ROOT, "custom_components/vtherm_zone_boiler_demand/const.py"), "utf8");
    const domain = source.match(/^DOMAIN\s*(?::[^=\n]*)?=\s*"([^"]+)"/m)?.[1];
    expect(domain).toBe("vtherm_zone_boiler_demand");
    expect(TAB_ID).toBe(`${domain}.tab`);
  });

  it("start with the plugin's identifier of the module", async () => {
    host = hostWithNatives();
    const module = await import("../src/dashboard");
    expect(TAB_ID.startsWith(`${module.PLUGIN_ID}.`)).toBe(true);
    for (const page of tabContributions.tab_page) expect(page.id.startsWith(`${module.PLUGIN_ID}.`)).toBe(true);
  });

  it("the tab stands before the dashboard's own 'VT add-ons', as the stand-in of the tests has it", () => {
    expect(ADD_ONS_TAB).toBe("core_complements.top.complements");
    expect(ADD_ONS_TAB).toBe(STAND_IN_ADD_ONS_TAB);
    expect(tabContributions.top_tab[0]?.placement).toEqual({ before: ADD_ONS_TAB });
  });

  it("the page's element is the plugin's, with the prefix the browser checks look for", () => {
    expect(OVERVIEW_TAG).toBe("vtherm-zone-boiler-demand-overview");
    expect(OVERVIEW_TAG.startsWith("vtherm-zone-boiler-demand-")).toBe(true);
    defineOverview();
    expect(customElements.get(OVERVIEW_TAG)).toBeDefined();
  });
});

describe("the contributions", () => {
  it("one tab, a title by key, an icon, and one page for each entry of PAGES, in order", () => {
    const { top_tab: tabs, tab_page: pages } = tabContributions;
    expect(tabs).toHaveLength(1);
    expect(tabs[0]).toMatchObject({ id: TAB_ID, title: "dashboard.tab.title" });
    expect(tabs[0]?.icon).toMatch(/^mdi:/);
    expect(pages.map((page) => page.id)).toEqual(PAGES.map((page) => `${TAB_ID}.${page.name}`));
    for (const [at, page] of pages.entries()) {
      expect(page.tab).toBe(TAB_ID);
      expect(page.title).toBe(`dashboard.tab.${PAGES[at]?.name}`);
      expect(page.component).toBe(PAGES[at]?.component);
      expect(page.icon).toMatch(/^mdi:/);
    }
  });

  it("the first page goes first in the menu, each later one right after the one before", () => {
    const { tab_page: pages } = tabContributions;
    expect(pages[0]?.placement).toEqual({ first: true });
    for (let at = 1; at < pages.length; at += 1) expect(pages[at]?.placement).toEqual({ after: pages[at - 1]?.id });
  });

  it("the overview is the first page", () => {
    expect(PAGES[0]).toMatchObject({ name: "overview", component: OVERVIEW_TAG });
  });

  it("the title of each page is a key both languages have, and each means the page", () => {
    for (const page of PAGES) {
      expect(translations.english[`dashboard.tab.${page.name}`], page.name).toBeTypeOf("string");
      expect(translations.resolve("pl", `dashboard.tab.${page.name}`), page.name).not.toBe(`dashboard.tab.${page.name}`);
    }
    expect(translations.english["dashboard.tab.title"]).toBe("Zone Boiler Demand");
    expect(translations.resolve("pl", "dashboard.tab.overview")).toBe("Podgląd");
    expect(translations.resolve("en", "dashboard.tab.overview")).toBe("Overview");
  });

  it("is plain data: strings and nothing the dashboard would have to run", () => {
    const walk = (value: unknown): void => {
      expect(typeof value === "function").toBe(false);
      if (typeof value === "object" && value !== null) for (const one of Object.values(value)) walk(one);
    };
    walk(tabContributions);
    expect(JSON.parse(JSON.stringify(tabContributions))).toEqual(tabContributions);
  });
});

// -------------------------------------------------------------------------------------------- texts

const flat = (file: unknown): Record<string, string> =>
  catalogOf((file as { dashboard: never }).dashboard, "dashboard.") as Record<string, string>;
const english = flat(dashboardEn);
const polish = flat(dashboardPl);

const placeholders = (text: string): string[] => [...text.matchAll(/\{(\w+)\}/g)].map((found) => found[1] ?? "").sort();

/** What the source says about a key: the keys it names exactly, and the starts of those it builds. */
function keysUsed(): { exact: Map<string, string[]>; prefixes: Map<string, string[]> } {
  const exact = new Map<string, string[]>();
  const prefixes = new Map<string, string[]>();
  for (const file of readdirSync(SRC).filter((name) => name.endsWith(".ts"))) {
    const source = readFileSync(join(SRC, file), "utf8");
    for (const found of source.matchAll(/(["'`])(dashboard\.[A-Za-z0-9_.${}]*)\1/g)) {
      const key = found[2] ?? "";
      // the names of the files that are said in the comments ("dashboard.py") are not keys
      if (/\.(py|ts|js|json)$/.test(key)) continue;
      const cut = key.indexOf("${");
      const holder = cut >= 0 || key.endsWith(".") ? prefixes : exact;
      const name = cut >= 0 ? key.slice(0, cut) : key;
      holder.set(name, [...(holder.get(name) ?? []), file]);
    }
  }
  return { exact, prefixes };
}

describe("the texts of the dashboard module", () => {
  it("English and Polish hold exactly the same keys", () => {
    expect(Object.keys(polish).sort()).toEqual(Object.keys(english).sort());
    expect(LANGUAGES).toContain("pl");
  });

  it("each key has the same placeholders in both languages", () => {
    for (const [key, text] of Object.entries(english)) expect(placeholders(polish[key] ?? ""), key).toEqual(placeholders(text));
  });

  it("no text is empty, padded or has a doubled space, in either language", () => {
    for (const [language, catalog] of [["en", english], ["pl", polish]] as const) {
      for (const [key, text] of Object.entries(catalog)) {
        expect(text.trim(), `${language} ${key}`).not.toBe("");
        expect(text, `${language} ${key}`).toBe(text.trim());
        expect(text, `${language} ${key}`).not.toMatch(/ {2}/);
      }
    }
  });

  it("the Polish is not the English left as it was (except what is the same in both)", () => {
    const letters = (text: string): string => text.replace(/\{\w+\}/g, "").replace(/[^A-Za-z]/g, "");
    // only the plugin's own name reads the same in both; units ("{m} min") and the like have no words to translate
    const same = Object.keys(english).filter((key) => english[key] === polish[key] && letters(english[key] ?? "").length > 4);
    expect(same).toEqual(["dashboard.tab.title"]);
  });

  it("the tab, the page and the chart have their texts in both languages through the catalogs, none missing", () => {
    for (const key of Object.keys(english).filter((one) => /^dashboard\.(tab|overview|chart)\./.test(one))) {
      expect(translations.english[key], key).toBe(english[key]);
      expect(translations.resolve("pl", key), key).toBe(polish[key]);
    }
    expect(Object.keys(english).filter((one) => /^dashboard\.(tab|overview|chart)\./.test(one)).length).toBeGreaterThan(40);
  });

  it("every key the code names exists in English, and every key it builds has some key to start from", () => {
    const { exact, prefixes } = keysUsed();
    const missing = [...exact.keys()].filter((key) => english[key] === undefined);
    expect(missing).toEqual([]);
    const lost = [...prefixes.keys()].filter((prefix) => !Object.keys(english).some((key) => key.startsWith(prefix)));
    expect(lost).toEqual([]);
    expect(exact.size).toBeGreaterThan(20);
  });

  it("every key of the tab, the page and the chart is used by the code (no text left over)", () => {
    const { exact, prefixes } = keysUsed();
    const unused = Object.keys(english)
      .filter((key) => /^dashboard\.(tab|overview|chart)\./.test(key))
      .filter((key) => !exact.has(key) && ![...prefixes.keys()].some((prefix) => key.startsWith(prefix)));
    expect(unused).toEqual([]);
  });

  it("every state and call the chart can show has words, and every kind has its legend text", () => {
    for (const kind of ["none", "full", "full_uncounted", "unknown", "nodata"]) {
      expect(english[`dashboard.chart.state.${kind}`], kind).toBeTypeOf("string");
      expect(polish[`dashboard.chart.state.${kind}`], kind).toBeTypeOf("string");
    }
    for (const kind of ["heat", "idle", "vt", "nodata"]) {
      expect(english[`dashboard.chart.call.${kind}`], kind).toBeTypeOf("string");
      expect(polish[`dashboard.chart.call.${kind}`], kind).toBeTypeOf("string");
    }
    for (const kind of ["full", "uncounted", "none", "nodata", "vt"]) {
      expect(english[`dashboard.chart.legend.${kind}`], kind).toBeTypeOf("string");
    }
    for (const kind of ["power", "no_threshold", "enough", "little", "none"]) {
      expect(english[`dashboard.chart.level.${kind}`], kind).toBeTypeOf("string");
      expect(polish[`dashboard.chart.level.${kind}`], kind).toBeTypeOf("string");
    }
    for (const gone of ["state.half", "state.half_uncounted", "legend.half", "legend.limit_off", "legend.votes", "legend.limit_on"]) {
      expect(english[`dashboard.chart.${gone}`], gone).toBeUndefined();
      expect(polish[`dashboard.chart.${gone}`], gone).toBeUndefined();
    }
  });

  it("no text measures the call in points, votes or per cent: only in watts and degrees", () => {
    for (const texts of [english, polish]) {
      // the decimal point of a number that is typed is no measure
      const own = Object.entries(texts).filter(([key]) => key.startsWith("dashboard.") && key !== "dashboard.settings.not_a_number");
      expect(own.length).toBeGreaterThan(150);
      for (const [key, text] of own) expect(text, key).not.toMatch(/punkt(?!ualn)|\bpoints?\b|\bpts?\b|\bpkt\b|\bvotes?\b|\bgłos|procent|per ?cent|%/i);
    }
  });

  it("the words the plan names for no data and for Versatile Thermostat's turn are the Polish ones", () => {
    expect(polish["dashboard.chart.state.nodata"]).toBe("brak danych");
    expect(polish["dashboard.chart.call.nodata"]).toBe("brak danych");
    expect(polish["dashboard.chart.legend.nodata"]).toBe("Brak danych");
    expect(polish["dashboard.chart.call.vt"]).toBe("decydował Versatile Thermostat lub inna wtyczka");
    expect(polish["dashboard.chart.legend.vt"]).toBe("Decydował Versatile Thermostat lub inna wtyczka");
  });

  it("the durations are the same in every number: no word of the Polish ones changes with the count", () => {
    const hours = polish["dashboard.chart.duration.hours"] ?? "";
    expect(hours).toBe("{h} godz.");
    for (const count of [1, 2, 4, 5, 12, 22, 25]) {
      expect(translations.resolve("pl", "dashboard.chart.duration.hours", { h: count })).toBe(`${count} godz.`);
      expect(translations.resolve("pl", "dashboard.chart.duration.minutes", { m: count })).toBe(`${count} min`);
    }
  });

  it("no text of the tab or the chart is a plural form: they need no count", () => {
    for (const key of Object.keys(english).filter((one) => /^dashboard\.(tab|overview|chart)\./.test(one))) {
      expect(placeholders(english[key] ?? ""), key).not.toContain("count");
    }
  });

  it("the Polish plural forms of the tiles (one, few, many) are all there and differ", () => {
    const forms = ["one", "few", "many", "other"].map((form) => polish[`dashboard.tile.thermostats.${form}`] ?? "");
    for (const form of forms) expect(form).toMatch(/\{count\}/);
    expect(new Set(forms).size).toBeGreaterThanOrEqual(3);
    expect(forms[0]).toBe("{count} termostat");
    expect(forms[1]).toBe("{count} termostaty");
    expect(forms[2]).toBe("{count} termostatów");
  });
});
