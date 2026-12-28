/// <reference types="node" />
// The browser suite of the cards (`e2e/cards.mjs`, its page `e2e/harness/cards.html`, `cards-host.js`,
// `cards-cases.js`) cannot run here (it needs the built cards module and Chromium), so what can be checked
// without them is: its modules load and export what run.mjs uses; its cases are consistent with the shared
// answers and with the texts of the module; its judgements (the words, the look) find what they should, on
// answers made here; and what is handed to the browser whole uses nothing from outside its body.
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { viewOf } from "../src/answer";
import { historyOf } from "../src/history";
import { FIXTURES } from "./fixtures";

const here = dirname(fileURLToPath(import.meta.url));
const E2E = resolve(here, "../e2e");

// A computed specifier: the modules are plain JavaScript, outside the type check.
const load = async (file: string): Promise<any> => import(/* @vite-ignore */ join(E2E, file));
const cases = async (): Promise<any> => load("harness/cards-cases.js");
const suite = async (): Promise<any> => load("cards.mjs");

describe("the cards' browser modules", () => {
  it.each(["cards.mjs", "harness/cards-cases.js", "harness/cards-host.js"])("%s loads", async (file) => {
    if (file === "harness/cards-host.js") {
      // the host is a page's module: it only needs to be a readable module that exports `mount`
      expect(readFileSync(join(E2E, file), "utf8")).toMatch(/export async function mount\(/);
      return;
    }
    await expect(load(file)).resolves.toBeTypeOf("object");
  });

  it("cards.mjs exports what run.mjs uses", async () => {
    const module = await suite();
    expect(module.runCards).toBeTypeOf("function");
    expect(module.cardsMissing).toBeTypeOf("function");
    expect(module.cardViews).toBeTypeOf("function");
    const gone = module.cardsMissing();
    expect(gone === null || typeof gone === "string").toBe(true);
  });

  it("run.mjs runs the cards after the dashboard's suites, in the same browser, and skips them saying why", () => {
    const source = readFileSync(join(E2E, "run.mjs"), "utf8");
    for (const name of ["cardsMissing", "runCards", "runDashboard", "runTab", "runSettings", "runSelfTest"]) expect(source).toContain(name);
    expect(source.indexOf("runCards(browser")).toBeGreaterThan(source.indexOf("runSettings(browser"));
    expect(source).toMatch(/skip\("cards"/);
  });

  it("the page loads the host, the host loads the module it is told of and the cases it shares with the tests", () => {
    const page = readFileSync(join(E2E, "harness/cards.html"), "utf8");
    expect(page).toContain("/e2e/cards-host.js");
    for (const name of ["case", "settings", "lang", "dark", "theme", "twin", "module"]) expect(page).toContain(`"${name}"`);
    const host = readFileSync(join(E2E, "harness/cards-host.js"), "utf8");
    expect(host).toContain('from "./cards-cases.js"');
    expect(host).toContain("setConfig");
    expect(host).toMatch(/\.hass = /);
    // the page is bare: it loads nothing of the VTherm Dashboard
    expect(page + host).not.toMatch(/vtherm_dashboard|vtherm-dashboard|registerUiPlugin/);
  });
});

describe("the cases of the cards", () => {
  it("each case gives one way to answer, and one kind of record", async () => {
    const { CARD_CASES, CARD_CASE_NAMES } = await cases();
    expect(CARD_CASE_NAMES).toEqual(["asking", "zones_off", "many", "all_off", "not_running"]);
    for (const name of CARD_CASE_NAMES) {
      const found = CARD_CASES[name];
      const ways = [found.fixture, found.generate, found.error].filter((one) => one !== undefined);
      expect(ways, name).toHaveLength(1);
      if (found.fixture !== undefined) expect(Object.keys(FIXTURES), name).toContain(found.fixture);
      expect(["filled", "young", "busy", undefined]).toContain(found.history?.error ? undefined : found.history);
      expect(found.zones, name).toBeDefined();
    }
  });

  it("the plugin not running refuses both commands and no other case refuses either", async () => {
    const { CARD_CASES, CARD_CASE_NAMES, recordOf } = await cases();
    for (const name of CARD_CASE_NAMES) {
      const refused = name === "not_running";
      expect(CARD_CASES[name].error !== undefined, name).toBe(refused);
      expect("error" in recordOf(name, 1_800_000_000), name).toBe(refused);
    }
  });

  it("the record of each case is whole, as the cards' own reading accepts it, and holds the zones of the case", async () => {
    const { CARD_CASE_NAMES, recordOf, recordZones } = await cases();
    for (const name of CARD_CASE_NAMES.filter((one: string) => one !== "not_running")) {
      const record = recordOf(name, 1_800_000_000);
      const view = historyOf(record);
      expect(view.zones.map((zone: { id: string }) => zone.id), name).toEqual(recordZones(name).map((zone: { id: string }) => zone.id));
      expect(view.points.length, name).toBeGreaterThan(0);
    }
  });

  it("the generated answers are whole, as the cards' own reading accepts them", async () => {
    const { generatedAnswer } = await cases();
    expect(viewOf(generatedAnswer("many")).zones).toHaveLength(20);
    const some = viewOf(generatedAnswer("zones_off"));
    expect(some.zones.filter((zone) => zone.blocked === "zone_off").map((zone) => zone.title)).toEqual(["Cellar"]);
    const off = viewOf(generatedAnswer("all_off"));
    expect(off.zones).toHaveLength(3);
    for (const zone of off.zones) {
      expect(zone.blocked).toBe("zone_off");
      expect(zone.state).toBe("skipped");
    }
  });

  it("the settings: none beyond the type by default, the title and the card's own setting where changed, refusals where broken", async () => {
    const { configOf, CHANGED_TITLES, CARD_TAGS, CARD_KINDS } = await cases();
    expect(CARD_KINDS).toEqual(["boiler", "chart", "zones"]);
    for (const kind of CARD_KINDS) {
      expect(configOf(kind, "default")).toEqual({ type: `custom:${CARD_TAGS[kind]}` });
      expect(configOf(kind, "changed").title).toBe(CHANGED_TITLES[kind]);
    }
    expect(configOf("chart", "changed").hours).toBe(24);
    expect(configOf("zones", "changed").hide_off).toBe(true);
    expect(configOf("boiler", "changed")).not.toHaveProperty("hours");
    // broken: each card's own setting is wrong, and only that one
    expect(typeof configOf("boiler", "broken").title).not.toBe("string");
    expect([1, 6, 24]).not.toContain(configOf("chart", "broken").hours);
    expect(typeof configOf("zones", "broken").hide_off).not.toBe("boolean");
    expect(new Set(Object.values(CHANGED_TITLES)).size).toBe(3);
  });

  it("the tags are the three of the contract", async () => {
    const { CARD_TAGS } = await cases();
    expect(CARD_TAGS).toEqual({
      boiler: "vtherm-zone-boiler-demand-boiler-card",
      chart: "vtherm-zone-boiler-demand-chart-card",
      zones: "vtherm-zone-boiler-demand-zones-card",
    });
  });
});

describe("the views of the cards", () => {
  it("each case with each settings in each look, then the theme, the twin and the refused ones, each with its own name", async () => {
    const { cardViews } = await suite();
    const { CARD_CASE_NAMES, SETTINGS_NAMES } = await cases();
    const views = cardViews();
    expect(views).toHaveLength(CARD_CASE_NAMES.length * SETTINGS_NAMES.length * 2 + 1 + 2 + 2);
    const names = views.map((one: { name: string }) => one.name);
    expect(new Set(names).size).toBe(names.length);
    expect(views.filter((one: { theme?: string }) => one.theme === "odd")).toHaveLength(1);
    expect(views.filter((one: { twin?: boolean }) => one.twin === true)).toHaveLength(2);
    expect(views.filter((one: { settings: string }) => one.settings === "broken")).toHaveLength(2);
  });

  it("the looks are the phone in Polish and light, the desktop in English and dark, both among every case's views", async () => {
    const { cardViews } = await suite();
    const { CARD_CASE_NAMES } = await cases();
    const views = cardViews();
    for (const name of CARD_CASE_NAMES) {
      const looks = views.filter((one: { caseName: string }) => one.caseName === name).map((one: { look: unknown }) => one.look);
      expect(looks).toContainEqual(expect.objectContaining({ width: 360, lang: "pl", dark: false }));
      expect(looks).toContainEqual(expect.objectContaining({ width: 1280, lang: "en", dark: true }));
    }
  });

  it("the address of a view names its case, settings, language, theme and the module to load", async () => {
    const { cardsPath } = await suite();
    const phone = { caseName: "many", settings: "changed", look: { width: 360, lang: "pl", dark: false, tag: "x" } };
    const path = cardsPath(phone, "/served/cards.js");
    expect(path.startsWith("/e2e/cards.html?")).toBe(true);
    const query = new URLSearchParams(path.split("?")[1]);
    expect(query.get("case")).toBe("many");
    expect(query.get("settings")).toBe("changed");
    expect(query.get("lang")).toBe("pl");
    expect(query.get("module")).toBe("/served/cards.js");
    expect(query.has("dark")).toBe(false);
    const dark = new URLSearchParams(cardsPath({ ...phone, look: { ...phone.look, dark: true }, theme: "odd", twin: true }, "/m.js").split("?")[1]);
    expect(dark.get("dark")).toBe("1");
    expect(dark.get("theme")).toBe("odd");
    expect(dark.get("twin")).toBe("1");
  });

  it("the module is loaded from where Python serves the folder", async () => {
    const { moduleUrl } = await suite();
    expect(moduleUrl()).toBe("/vtherm_zone_boiler_demand_frontend/vtherm-zone-boiler-demand-cards.js");
  });
});

describe("the words the views must show", () => {
  it("every title is a text of the module in both languages, and a changed title is none of them", async () => {
    const { say, expectations } = await suite();
    const { CHANGED_TITLES, CARD_KINDS } = await cases();
    for (const lang of ["en", "pl"]) {
      for (const kind of CARD_KINDS) {
        const own = say(lang, `cards.${kind}.title`);
        expect(own.trim(), `${kind} ${lang}`).not.toBe("");
        expect(CHANGED_TITLES[kind]).not.toBe(own);
        const changed = expectations("asking", kind, "changed", lang);
        expect(changed.shown).toContain(CHANGED_TITLES[kind]);
        expect(changed.hidden).toContain(own);
        const plain = expectations("asking", kind, "default", lang);
        expect(plain.shown).toContain(own);
        expect(plain.hidden).not.toContain(own);
      }
    }
  });

  it("every case has words for every card in both languages", async () => {
    const { expectations } = await suite();
    const { CARD_CASE_NAMES, CARD_KINDS, SETTINGS_NAMES } = await cases();
    for (const name of CARD_CASE_NAMES) {
      for (const kind of CARD_KINDS) {
        for (const settings of SETTINGS_NAMES) {
          for (const lang of ["en", "pl"]) {
            const found = expectations(name, kind, settings, lang);
            expect(found.shown.length, `${name} ${kind} ${settings} ${lang}`).toBeGreaterThan(0);
            for (const words of found.shown.flat()) expect(words.trim(), `${name} ${kind}`).not.toBe("");
          }
        }
      }
    }
  });

  it("the words differ between the languages where the module's words do (nothing is copied across)", async () => {
    const { expectations } = await suite();
    const en = expectations("asking", "boiler", "default", "en").shown.flat();
    const pl = expectations("asking", "boiler", "default", "pl").shown.flat();
    expect(en).not.toEqual(pl);
    const hoursEn = expectations("asking", "chart", "default", "en").shown;
    const hoursPl = expectations("asking", "chart", "default", "pl").shown;
    expect(hoursEn).toContain("6 h");
    expect(hoursPl).toContain("6 godz.");
  });

  it("the zones each case names are those of its answer, and those hidden with `hide_off` are the zones that are off", async () => {
    const { expectations } = await suite();
    const { generatedAnswer } = await cases();
    const answers: Record<string, { zones: { title: string; blocked: string | null; state: string | null }[] }> = {
      asking: FIXTURES["heat-together"] as never,
      zones_off: generatedAnswer("zones_off"),
      many: generatedAnswer("many"),
      all_off: generatedAnswer("all_off"),
    };
    for (const [name, answer] of Object.entries(answers)) {
      const titles = answer.zones.map((zone) => zone.title);
      const off = answer.zones.filter((zone) => zone.state === "skipped" && zone.blocked === "zone_off").map((zone) => zone.title);
      const plain = expectations(name, "zones", "default", "en");
      for (const words of plain.shown.slice(1)) expect(titles, `${name}: ${words}`).toContain(words);
      const hiding = expectations(name, "zones", "changed", "en");
      // Home Assistant's own words aside, each hidden word is a zone that is off; each shown one is on
      for (const words of hiding.hidden.slice(1)) expect(off, `${name}: ${words}`).toContain(words);
      for (const words of hiding.shown.slice(1)) {
        if (titles.includes(words)) expect(off, `${name}: ${words}`).not.toContain(words);
      }
    }
  });

  it("with every zone off and hide_off on, the card must say no zone is on, and show none by name", async () => {
    const { expectations, say } = await suite();
    for (const lang of ["en", "pl"]) {
      const found = expectations("all_off", "zones", "changed", lang);
      expect(found.shown).toContain(say(lang, "cards.zones.none_on"));
      expect(found.hidden).toEqual(expect.arrayContaining(["Living room", "Bedroom", "Pantry"]));
    }
  });

  it("the plugin not running: the chart card may say it in either of its two ways, the others one", async () => {
    const { expectations, say } = await suite();
    const chart = expectations("not_running", "chart", "default", "en");
    expect(chart.shown).toContainEqual([say("en", "not_running"), say("en", "chart.no_record")]);
    expect(expectations("not_running", "boiler", "default", "en").shown).toContain(say("en", "not_running"));
    expect(expectations("not_running", "zones", "default", "pl").shown).toContain(say("pl", "not_running"));
  });

  it("wordProblems says what is lacking and what is there that must not be", async () => {
    const { wordProblems } = await suite();
    expect(wordProblems("A B C", { shown: ["A", "C"], hidden: ["Z"] })).toEqual([]);
    expect(wordProblems("A B C", { shown: ["A", "X"], hidden: [] })).toEqual(['"X" is not shown']);
    expect(wordProblems("A B C", { shown: [], hidden: ["B"] })).toEqual(['"B" is shown, and must not be']);
    expect(wordProblems("A B C", { shown: [["Y", "B"]], hidden: [] })).toEqual([]);
    expect(wordProblems("A B C", { shown: [["Y", "Z"]], hidden: [] })).toHaveLength(1);
  });
});

describe("the look the suite demands", () => {
  const BOX = { background: "rgb(255, 255, 255)", radius: "12px", border: "1px", borderStyle: "solid", shadow: "none" };

  it("takes a box with a background, rounded corners, and a border or a shadow", async () => {
    const { lookProblems } = await suite();
    expect(lookProblems([BOX], "boiler", undefined)).toEqual([]);
    expect(lookProblems([{ ...BOX, border: "0px", borderStyle: "none", shadow: "1px 1px 2px black" }], "boiler", undefined)).toEqual([]);
  });

  it.each([
    ["no box with a background", null, /no box with a background/],
    ["square corners", { ...BOX, radius: "0px" }, /rounded corners/],
    ["neither a border nor a shadow", { ...BOX, border: "0px", borderStyle: "none" }, /neither a border nor a shadow/],
  ])("finds %s", async (_label, look, says) => {
    const { lookProblems } = await suite();
    const problems = lookProblems([look], "zones", undefined);
    expect(problems.some((one: string) => says.test(one))).toBe(true);
  });

  it("in the odd theme demands that theme's own values, not the defaults", async () => {
    const { lookProblems } = await suite();
    const odd = { background: "rgb(10, 20, 30)", radius: "3px", border: "4px", borderStyle: "solid", shadow: "rgb(1, 2, 3) 1px 2px 3px 4px" };
    expect(lookProblems([odd], "chart", "odd")).toEqual([]);
    expect(lookProblems([BOX], "chart", "odd")).toHaveLength(4);
  });

  it("the page's odd theme sets the very values the suite demands", () => {
    const page = readFileSync(join(E2E, "harness/cards.html"), "utf8");
    const odd = page.slice(page.indexOf("body.odd"));
    for (const value of ["rgb(10, 20, 30)", "3px", "4px", "rgb(1, 2, 3)"]) expect(odd).toContain(value);
    for (const variable of ["--ha-card-background", "--ha-card-border-radius", "--ha-card-border-width", "--ha-card-box-shadow"]) {
      expect(page, variable).toContain(variable);
    }
  });
});

describe("what is handed to the browser whole uses nothing from outside its body (the cards' suite)", () => {
  const body = (name: string): string => {
    const source = readFileSync(join(E2E, "cards.mjs"), "utf8");
    const start = source.search(new RegExp(`function ${name}\\b`));
    expect(start, `${name} in cards.mjs`).toBeGreaterThanOrEqual(0);
    const end = source.indexOf("\n}\n", start);
    return source.slice(start, end);
  };

  it.each(["pageProblems", "cardTexts", "pressedHours", "lookOf"])("%s", (name) => {
    const text = body(name);
    const outside = [
      "CARD_TAGS",
      "CARD_KINDS",
      "CARD_CASES",
      "CARDS_MODULE",
      "CHANGED_TITLES",
      "COMMAND",
      "HISTORY_COMMAND",
      "SETTINGS_NAMES",
      "BROKEN",
      "OWN_PREFIX",
      "TEXT_INSET_PX",
      "EXPECTED",
      "HEAD",
      "ZONES",
      "CHART_WORDS",
      "say",
      "hoursWord",
      "expectations",
      "wordProblems",
      "lookProblems",
      "moduleUrl",
      "existsSync",
      "readFileSync",
    ];
    for (const one of outside) expect(text, `${name} mentions ${one}`).not.toMatch(new RegExp(`(?<![.\\w])${one}\\b`));
  });

  it("the suite is read as text by the tests only: no page runs it", () => {
    expect(existsSync(join(E2E, "cards.mjs"))).toBe(true);
  });
});
