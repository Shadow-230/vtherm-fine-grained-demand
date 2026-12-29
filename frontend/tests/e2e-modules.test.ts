/// <reference types="node" />
// The browser tests cannot run here (they need a build, Chromium and the dashboard), so what can be checked
// without them is: their modules load and export what run.mjs uses; the cases they run are consistent with
// the shared answers and the widgets' own reading of them; the functions handed whole to the browser use
// nothing from outside their body; and what they read from the plugin's Python (dashboard.py, const.py)
// is there. Plan H §8, "Browser".
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { viewOf } from "../src/answer";
import { historyOf, modelOf, readoutAt, readoutText } from "../src/history";
import { catalogOf, translations } from "../src/texts";
import dashboardEn from "../translations/en.json";
import dashboardPl from "../translations/pl.json";
import { FIXTURES } from "./fixtures";
import { NOW } from "./history-support";

const here = dirname(fileURLToPath(import.meta.url));
const E2E = resolve(here, "../e2e");
const ROOT = resolve(here, "../..");
const BUILT = join(ROOT, "custom_components/vtherm_zone_boiler_demand/frontend/vtherm-zone-boiler-demand-dashboard.js");

// A computed specifier: the modules are plain JavaScript, outside the type check.
const load = async (file: string): Promise<any> => import(/* @vite-ignore */ join(E2E, file));

/** The house's reasons, which the page words with the plugin's own texts. */
const reasons = (lang: string): string[] =>
  Object.values(
    JSON.parse(readFileSync(join(ROOT, `custom_components/vtherm_zone_boiler_demand/translations/${lang}.json`), "utf8")).entity.binary_sensor
      .heat_call.state_attributes.reason.state as Record<string, string>,
  );

describe("the browser tests' modules", () => {
  it.each(["browser.mjs", "checks.mjs", "dashboard.mjs", "selftest.mjs", "server.mjs", "tab.mjs"])("%s loads", async (file) => {
    await expect(load(file)).resolves.toBeTypeOf("object");
  });

  it("export what run.mjs uses", async () => {
    expect((await load("browser.mjs")).launch).toBeTypeOf("function");
    expect((await load("dashboard.mjs")).runDashboard).toBeTypeOf("function");
    expect((await load("dashboard.mjs")).dashboardMissing).toBeTypeOf("function");
    expect((await load("selftest.mjs")).runSelfTest).toBeTypeOf("function");
    expect((await load("server.mjs")).serve).toBeTypeOf("function");
    expect((await load("tab.mjs")).runTab).toBeTypeOf("function");
    expect((await load("tab.mjs")).tabViews).toBeTypeOf("function");
  });

  it("run.mjs asks for exactly these", () => {
    const source = readFileSync(join(E2E, "run.mjs"), "utf8");
    for (const name of ["launch", "dashboardMissing", "runDashboard", "runSelfTest", "serve", "runTab"]) {
      expect(source).toContain(name);
    }
  });
});

describe("the cases the browser runs", () => {
  it("each case has the words it must show, for both pages and both languages", async () => {
    const { CASES, CASE_NAMES, EXPECTED } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    expect(CASE_NAMES.length).toBeGreaterThanOrEqual(5);
    for (const name of CASE_NAMES) {
      for (const kind of ["house", "zone", "zones"]) {
        for (const lang of ["en", "pl"]) {
          expect(EXPECTED[name][kind][lang].length, `${name} ${kind} ${lang}`).toBeGreaterThan(0);
        }
      }
      expect(CASES[name].boiler, name).toBeDefined();
    }
  });

  it("each case names a shared answer that exists, or generates or refuses", async () => {
    const { CASES, CASE_NAMES } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    for (const name of CASE_NAMES) {
      const found = CASES[name];
      const ways = [found.fixture, found.generate, found.error].filter((one) => one !== undefined);
      expect(ways, name).toHaveLength(1);
      if (found.fixture !== undefined) expect(Object.keys(FIXTURES), name).toContain(found.fixture);
    }
  });

  it("the thermostat each case opens is one the fake dashboard lists", async () => {
    const { CASES, CASE_NAMES, THERMOSTATS } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    const ids = THERMOSTATS.map((one: { id: string }) => one.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const name of CASE_NAMES) expect(ids, name).toContain(CASES[name].thermostat);
  });

  it("the thermostat of a shared answer's zone is there where the case says the plugin counts it", async () => {
    const { CASES } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    const answerOf = (name: string) => FIXTURES[CASES[name].fixture as keyof typeof FIXTURES] as { zones: { id: string; fill: number | null }[]; others: string[] };
    // asking: the page's own thermostat is a zone that adds to the start; not_counted: one the plugin does not count.
    const own = answerOf("asking").zones.find((zone) => zone.id === CASES.asking.thermostat);
    expect(own?.fill).toBeGreaterThan(0);
    expect(answerOf("not_counted").others).toContain(CASES.not_counted.thermostat);
  });

  it("the held-back case opens the only zone that needs heat, one that may not call alone, and words it in both languages", async () => {
    const { CASES, EXPECTED, generatedAnswer } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    const answer = generatedAnswer(CASES.held_back.generate) as { reason: string; house: { asked_w: number; threshold_w: number; shortage_fill: null }; zones: { id: string; state: string; may_call: boolean; way: string }[] };
    expect(answer.reason).toBe("not_alone");
    // it asks for enough, and all the house is by power
    expect(answer.house.asked_w).toBeGreaterThanOrEqual(answer.house.threshold_w);
    expect(answer.house.shortage_fill).toBeNull();
    expect(answer.zones.filter((zone) => zone.state === "asks")).toEqual([expect.objectContaining({ id: CASES.held_back.thermostat, may_call: false, way: "percent" })]);
    expect(EXPECTED.held_back.house.en.join(" ")).toContain("may not call the boiler alone");
    expect(EXPECTED.held_back.house.pl.join(" ")).toContain("nie może sama wołać kotła");
    expect(EXPECTED.held_back.zone.en.join(" ")).toContain("Never alone, only helps the others");
    expect(EXPECTED.held_back.zone.pl.join(" ")).toContain("Nigdy sama, tylko pomaga innym");
  });

  it("the generated answers have exactly the keys of the shared answers, and the widgets read them", async () => {
    const { generatedAnswer } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    const shared = FIXTURES["heat-together"];
    const keys = (value: object) => Object.keys(value).sort();
    for (const name of ["many", "all_off", "held_back"]) {
      const answer = generatedAnswer(name);
      expect(keys(answer), name).toEqual(keys(shared));
      expect(keys(answer.house), name).toEqual(keys(shared.house as object));
      for (const zone of answer.zones) expect(keys(zone), name).toEqual(keys(shared.zones[0] as object));
      expect(() => viewOf(answer), name).not.toThrow();
    }
  });

  it("where Versatile Thermostat decides, the house page names who heats, in both languages; where the plugin decides, it does not", async () => {
    const { CASES, CASE_NAMES, EXPECTED, THERMOSTATS } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    const heating = THERMOSTATS.filter((one: { action: string; id: string }) => one.action === "heating" && one.id !== "entry-garage");
    expect(heating.map((one: { name: string }) => one.name)).toEqual(["Living room"]);
    const asks = { en: "Heating now: Living room", pl: "Teraz grzeją: Living room" };
    for (const name of CASE_NAMES) {
      const found = CASES[name];
      const answer = found.fixture === undefined ? undefined : (FIXTURES[found.fixture as keyof typeof FIXTURES] as { answer: string; control: string });
      const vtDecides = found.error !== undefined || answer?.answer === "defer" || answer?.control === "unsupported";
      for (const lang of ["en", "pl"] as const) {
        const said = (EXPECTED[name].house[lang] as string[]).includes(asks[lang]);
        expect(said, `${name} ${lang}`).toBe(vtDecides);
      }
    }
  });

  it("the fake dashboard publishes its climates as Versatile Thermostat 13.0.2 does, where the widget reads who heats", () => {
    const source = readFileSync(join(E2E, "harness/dashboard-host.js"), "utf8");
    expect(source).toMatch(/configuration:\s*\{\s*is_used_by_central_boiler:/);
    expect(source).toMatch(/specific_states:\s*\{[^}]*is_device_active:/s);
    expect(source).toMatch(/specific_states:\s*\{[^}]*is_sleeping:/s);
  });

  it("the generated answer of 20 zones is whole, unique and as the words say", async () => {
    const { manyAnswer, EXPECTED } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    const answer = manyAnswer();
    expect(answer.zones).toHaveLength(20);
    const ids = answer.zones.map((zone: { id: string }) => zone.id);
    expect(new Set(ids).size).toBe(20);
    expect(ids).toContain("entry-living");
    const counted = answer.zones.filter((zone: { role: string }) => zone.role === "calls" || zone.role === "adds").length;
    expect(counted).toBe(12);
    expect(EXPECTED.many.house.en.join(" ")).toContain("12 of 20");
    // The widgets' own reading accepts it.
    expect(viewOf(answer)).toBeDefined();
    expect(() => viewOf(answer)).not.toThrow();
  });

  it("the long names are long enough to break a line, and one has no space to break at", async () => {
    const { manyAnswer } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    const titles: string[] = manyAnswer().zones.map((zone: { title: string }) => zone.title);
    expect(Math.max(...titles.map((title) => title.length))).toBeGreaterThan(40);
    expect(titles.some((title) => title.split(" ").some((word) => word.length > 30))).toBe(true);
  });

  it("the views are each case on each page in each look, each with its own picture", async () => {
    const { views } = await load("dashboard.mjs");
    const { CASE_NAMES } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    const all = views() as { name: string }[];
    expect(all).toHaveLength(CASE_NAMES.length * 2 * 2);
    expect(new Set(all.map((one) => one.name)).size).toBe(all.length);
  });

  it("the Overview holds the house widget and the zones tile, a thermostat's page the zone widget; the dashboard's summary is gone from the Overview only", async () => {
    const source = readFileSync(join(E2E, "dashboard.mjs"), "utf8");
    expect(source).toContain('"core.widget.summary"');
    expect(source).toMatch(/also:\s*\["zones"\]/);
    expect(source).toMatch(/zones:\s*`\$\{ID\}\.widget\.zones`/);
    expect(source).toContain("zones: `${OWN_PREFIX}zones`");
  });

  it("the old tile's return: a view for each look where the plugin is not declared, each with its own picture", async () => {
    const { returnViews, views } = await load("dashboard.mjs");
    const back = returnViews() as { name: string }[];
    expect(back).toHaveLength(2);
    expect(new Set(back.map((one) => one.name)).size).toBe(back.length);
    const named = new Set((views() as { name: string }[]).map((one) => one.name));
    for (const one of back) expect(named.has(one.name)).toBe(false);
    // The harness drops the plugin from the dashboard's list on `?plugin=absent`, and the page passes it.
    expect(readFileSync(join(E2E, "harness/dashboard-host.js"), "utf8")).toMatch(/withoutPlugin[\s\S]*filter\(\(one\) => one\.id !== PLUGIN\)/);
    expect(readFileSync(join(E2E, "harness/index.html"), "utf8")).toMatch(/plugin"\) === "absent"/);
    expect(readFileSync(join(E2E, "dashboard.mjs"), "utf8")).toMatch(/plugin=absent/);
  });

  it("the harness says what the zones tile reads: the kitchen off, the study in alert, both known thermostats", async () => {
    const { STATE_TWEAKS, THERMOSTATS } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    const ids = THERMOSTATS.map((one: { id: string }) => one.id);
    for (const id of Object.keys(STATE_TWEAKS)) expect(ids).toContain(id);
    expect(STATE_TWEAKS["entry-kitchen"].state).toBe("off");
    expect(STATE_TWEAKS["entry-study"].messages).toEqual(["safety_detected"]);
    const source = readFileSync(join(E2E, "harness/dashboard-host.js"), "utf8");
    expect(source).toMatch(/messages:\s*tweak\.messages \?\? \[\]/);
    expect(source).toMatch(/tweak\.state \?\? "heat"/);
  });

  it("the looks are the phone in Polish and light, the desktop in English and dark", async () => {
    const { LOOKS } = await load("browser.mjs");
    expect(LOOKS).toEqual([
      expect.objectContaining({ width: 360, lang: "pl", dark: false }),
      expect.objectContaining({ width: 1280, lang: "en", dark: true }),
    ]);
  });
});

describe("the tab's cases the browser runs", () => {
  const cases = async () => import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
  const say = (language: string) => (key: string, params?: Record<string, string | number>) => translations.resolve(language, key, params);
  const flat = (file: unknown) => catalogOf((file as { dashboard: never }).dashboard, "dashboard.") as Record<string, string>;
  const catalogs: Record<string, Record<string, string>> = { en: flat(dashboardEn), pl: flat(dashboardPl) };

  /** The zones the shared answer of a case lists (or the generated one). */
  const answeredZones = async (name: string): Promise<{ id: string; title: string }[]> => {
    const { TAB_CASES, manyAnswer } = await cases();
    const found = TAB_CASES[name];
    if (found.generate === "many") return manyAnswer().zones;
    if (found.fixture === undefined) return [];
    return (FIXTURES[found.fixture as keyof typeof FIXTURES] as { zones: { id: string; title: string }[] }).zones;
  };

  it("the cases each have the words for both languages and a chart kind, and no name is the widgets' own", async () => {
    const { CASES, TAB_CASES, TAB_CASE_NAMES, TAB_EXPECTED, TAB_CHART, caseOf } = await cases();
    expect(TAB_CASE_NAMES.length).toBeGreaterThanOrEqual(5);
    for (const name of TAB_CASE_NAMES) {
      expect(CASES[name], `${name} is a widget case too`).toBeUndefined();
      expect(caseOf(name), name).toBe(TAB_CASES[name]);
      for (const lang of ["en", "pl"]) expect(TAB_EXPECTED[name][lang].length, `${name} ${lang}`).toBeGreaterThan(0);
      expect(["chart", "empty", "none"], name).toContain(TAB_CHART[name]);
      expect(TAB_CASES[name].boiler, name).toBeDefined();
    }
    // the widgets' cases are still found by the same function
    expect(caseOf("asking")).toBe(CASES.asking);
    expect(caseOf("no such case")).toBeUndefined();
  });

  it("each case's shared answer exists, or the case generates or refuses", async () => {
    const { TAB_CASES, TAB_CASE_NAMES } = await cases();
    for (const name of TAB_CASE_NAMES) {
      const found = TAB_CASES[name];
      const ways = [found.fixture, found.generate, found.error].filter((one) => one !== undefined);
      expect(ways, name).toHaveLength(1);
      if (found.fixture !== undefined) expect(Object.keys(FIXTURES), name).toContain(found.fixture);
    }
  });

  it("the record of each case is whole, as the widgets' own reading accepts it, and is what the case says", async () => {
    const { TAB_CASES, TAB_CASE_NAMES, historyOfCase } = await cases();
    for (const name of TAB_CASE_NAMES) {
      const found = TAB_CASES[name];
      const record = historyOfCase(name, NOW);
      if (found.history?.error) {
        expect(record, name).toEqual({ error: found.history.error });
        continue;
      }
      const view = historyOf(record);
      expect(view.zones.length, name).toBeGreaterThan(0);
      expect(view.to - view.from, name).toBe(86_400);
      if (found.history === "empty") expect(view.points, name).toHaveLength(0);
      else {
        expect(view.points.length, name).toBeGreaterThan(0);
        if (found.history === "young") {
          // a record of an hour and a half, watched all along
          expect(view.points[0]?.at, name).toBeGreaterThan(view.to - 5400);
          continue;
        }
        // a gap, and a stretch Versatile Thermostat decided: the two things the chart must tell apart from zero
        expect(view.gaps.length, name).toBeGreaterThan(0);
        expect(view.points.some((one) => one.decidedBy === "vt"), name).toBe(true);
        expect(view.points.some((one) => one.shortage === null && one.askedW === null), name).toBe(true);
      }
    }
  });

  it("the record of a house by temperature has no watts, and its page must show nothing of the other way", async () => {
    const { TAB_ABSENT, TAB_CASES, historyOfCase } = await cases();
    const answered = FIXTURES[TAB_CASES.tab_fahrenheit.fixture as keyof typeof FIXTURES] as { zones: { way: string }[] };
    expect(answered.zones.every((zone) => zone.way === "temperature")).toBe(true);
    expect(historyOf(historyOfCase("tab_fahrenheit", NOW)).points.every((one) => one.askedW === null)).toBe(true);
    expect(historyOf(historyOfCase("tab_filled", NOW)).points.some((one) => one.askedW !== null)).toBe(true);
    for (const lang of ["en", "pl"]) {
      const patterns = (TAB_ABSENT.tab_fahrenheit[lang] as string[]).map((one) => new RegExp(one));
      expect(patterns.some((one) => one.test(catalogs[lang]?.["dashboard.way.power"] ?? "")), lang).toBe(true);
      expect(patterns.some((one) => one.test("180 W")), lang).toBe(true);
    }
  });

  it("the busy record is a heavy one: 20 zones and 1500 points", async () => {
    const { historyOfCase } = await cases();
    const view = historyOf(historyOfCase("tab_busy", NOW));
    expect(view.zones).toHaveLength(20);
    expect(view.points).toHaveLength(1500);
  });

  it("the record's zones are among those the shared answer lists, each once", async () => {
    const { TAB_CASES, TAB_CASE_NAMES, tabZones } = await cases();
    for (const name of TAB_CASE_NAMES) {
      const ids: string[] = tabZones(name).map((zone: { id: string }) => zone.id);
      expect(new Set(ids).size, `${name}: ids are unique`).toBe(ids.length);
      const listed = (await answeredZones(name)).map((zone) => zone.id);
      if (TAB_CASES[name].fixture === undefined && TAB_CASES[name].generate === undefined) continue;
      for (const id of ids) expect(listed, `${name}: ${id}`).toContain(id);
    }
  });

  it("the Fahrenheit case's shared answer is in degrees Fahrenheit, and the others' are not", async () => {
    const { TAB_CASES } = await cases();
    const unit = (name: string) => (FIXTURES[TAB_CASES[name].fixture as keyof typeof FIXTURES] as { unit: string }).unit;
    expect(unit("tab_fahrenheit")).toBe("°F");
    expect(unit("tab_filled")).toBe("°C");
  });

  it("the not-running case refuses both commands, and no other case refuses either", async () => {
    const { TAB_CASES, TAB_CASE_NAMES } = await cases();
    for (const name of TAB_CASE_NAMES) {
      const refused = [TAB_CASES[name].error, TAB_CASES[name].history?.error].filter((one) => one !== undefined);
      expect(refused, name).toHaveLength(name === "tab_not_running" ? 2 : 0);
    }
    expect(TAB_CASES.tab_not_running.error.code).toBe("not_running");
    expect(TAB_CASES.tab_not_running.history.error.code).toBe("not_running");
  });

  it("every word a case must show is a text of the module (a template with its values), a zone's title or the empty record's words", async () => {
    const { TAB_CASE_NAMES, TAB_DAY, TAB_EXPECTED } = await cases();
    for (const lang of ["en", "pl"]) for (const words of TAB_DAY[lang] as string[]) expect(Object.values(catalogs[lang] ?? {}), words).toContain(words);
    for (const name of TAB_CASE_NAMES) {
      const titles = (await answeredZones(name)).map((zone) => zone.title);
      for (const lang of ["en", "pl"]) {
        const templates = Object.values(catalogs[lang] ?? {}).map(
          (text) => new RegExp(`^${text.replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{[a-z_]+\}/g, ".+")}$`),
        );
        for (const words of TAB_EXPECTED[name][lang] as string[]) {
          const known = templates.some((one) => one.test(words)) || titles.includes(words) || reasons(lang).includes(words);
          expect(known, `${name} ${lang}: "${words}"`).toBe(true);
        }
      }
    }
  });

  it("the words differ between the languages where the module's words do (nothing is copied across)", async () => {
    const { TAB_EXPECTED } = await cases();
    const same = (TAB_EXPECTED.tab_filled.en as string[]).filter((words, at) => words === TAB_EXPECTED.tab_filled.pl[at] && !["Living room", "Bedroom", "Kitchen"].includes(words));
    expect(same).toEqual([]);
  });

  it("what the chart reads out after one press of the left arrow is what the case says, in both languages", async () => {
    const { TAB_READOUT, historyOfCase } = await cases();
    for (const name of Object.keys(TAB_READOUT)) {
      const model = modelOf(historyOf(historyOfCase(name, NOW)));
      for (const lang of ["en", "pl"]) {
        // the first press of the left arrow puts the cursor a quarter of an hour before the end
        const read = readoutText(readoutAt(model, model.to - 900, say(lang), lang)).replace(/\u00a0/g, " ");
        for (const words of TAB_READOUT[name][lang] as string[]) expect(read, `${name} ${lang}`).toContain(words);
      }
    }
  });

  it("the cases that read a moment out are those with a chart", async () => {
    const { TAB_CHART, TAB_READOUT } = await cases();
    for (const name of Object.keys(TAB_READOUT)) expect(TAB_CHART[name], name).toBe("chart");
    for (const [name, kind] of Object.entries(TAB_CHART)) if (kind === "chart") expect(Object.keys(TAB_READOUT), name).toContain(name);
  });

  it("the views are each case in each of the four looks, each with its own name; the widgets' two looks are among them", async () => {
    const { TAB_LOOKS, tabViews, tabPath } = await load("tab.mjs");
    const { TAB_CASE_NAMES } = await cases();
    const { LOOKS } = await load("browser.mjs");
    const all = tabViews() as { name: string }[];
    expect(TAB_LOOKS).toHaveLength(4);
    expect(all).toHaveLength(TAB_CASE_NAMES.length * 4);
    expect(new Set(all.map((one) => one.name)).size).toBe(all.length);
    expect(new Set(TAB_LOOKS.map((one: { tag: string }) => one.tag)).size).toBe(4);
    for (const one of LOOKS) expect(TAB_LOOKS).toContainEqual(one);
    for (const lang of ["en", "pl"]) for (const width of [360, 1280]) {
      expect(TAB_LOOKS.some((look: { lang: string; width: number }) => look.lang === lang && look.width === width), `${lang} ${width}`).toBe(true);
    }
    expect(TAB_LOOKS.some((look: { dark: boolean }) => look.dark)).toBe(true);
    expect(TAB_LOOKS.some((look: { dark: boolean }) => !look.dark)).toBe(true);
    // none is named as a view of the widgets' suite
    const { views, returnViews } = await load("dashboard.mjs");
    const taken = new Set([...views(), ...returnViews()].map((one: { name: string }) => one.name));
    for (const one of all) expect(taken.has(one.name), one.name).toBe(false);
    expect(tabPath()).toBe("/vtherm/vtherm_zone_boiler_demand.tab/vtherm_zone_boiler_demand.tab.overview");
  });

  it("the suite's tab and page names are the module's, the page's element is the overview's", async () => {
    const { TAB_ID, PAGES } = await import("../src/tab");
    const { OVERVIEW_TAG } = await import("../src/overview");
    const source = readFileSync(join(E2E, "tab.mjs"), "utf8");
    expect(source).toContain(`const TAB = "${TAB_ID}";`);
    expect(source).toContain(`\${TAB}.${PAGES[0].name}`);
    expect(source).toContain("`${OWN_PREFIX}overview`");
    expect(OVERVIEW_TAG).toBe("vtherm-zone-boiler-demand-overview");
    expect(source).toContain("`${OWN_PREFIX}chart`");
    // the tab's title is the same in both languages, as the suite assumes
    expect(catalogs.en?.["dashboard.tab.title"]).toBe("Zone Boiler Demand");
    expect(catalogs.pl?.["dashboard.tab.title"]).toBe("Zone Boiler Demand");
    expect(source).toContain('"Zone Boiler Demand"');
  });

  it("the harness answers the history command from the case, refuses it where the case does, and leaves it unknown where a case has no record", () => {
    const source = readFileSync(join(E2E, "harness/dashboard-host.js"), "utf8");
    expect(source).toContain('const HISTORY = `${PLUGIN}/history`;');
    expect(source).toMatch(/type === HISTORY && found\.history !== undefined/);
    expect(source).toContain("historyOfCase(caseName,");
    expect(source).toMatch(/record\.error\)\s*return await refuse\(/);
    // the widgets' cases have no record: the harness lists the command as unknown there
    expect(source).toMatch(/harness\.unknown\.push\(type\)/);
    // both kinds of case are found by name
    expect(source).not.toMatch(/\bCASES\[caseName\]/);
    expect((source.match(/caseOf\(caseName\)/g) ?? []).length).toBeGreaterThanOrEqual(2);
  });

  it("run.mjs runs the tab's suite after the widgets', in the same browser", () => {
    const source = readFileSync(join(E2E, "run.mjs"), "utf8");
    expect(source.indexOf("runDashboard(browser")).toBeGreaterThan(0);
    expect(source.indexOf("runTab(browser")).toBeGreaterThan(source.indexOf("runDashboard(browser"));
  });
});

describe("what is handed to the browser whole uses nothing from outside its body", () => {
  const body = (file: string, name: string): string => {
    const source = readFileSync(join(E2E, file), "utf8");
    const start = source.search(new RegExp(`function ${name}\\b`));
    expect(start, `${name} in ${file}`).toBeGreaterThanOrEqual(0);
    const end = source.indexOf("\n}\n", start);
    return source.slice(start, end);
  };

  it.each([
    ["checks.mjs", "layoutProblems", ["OWN_PREFIX", "TEXT_INSET_PX"]],
    ["dashboard.mjs", "dashboardProblems", ["COMMAND", "OURS", "VTS", "VT_SUMMARY", "TAGS", "PAGES"]],
    ["dashboard.mjs", "returnProblems", ["COMMAND", "OURS", "VTS", "VT_SUMMARY", "TAGS", "PAGES", "LOOKS"]],
    ["dashboard.mjs", "ownText", ["COMMAND", "OURS", "VTS", "TAGS", "PAGES", "OWN_PREFIX"]],
    ["tab.mjs", "tabProblems", ["COMMAND", "HISTORY_COMMAND", "TAB", "PAGE", "TAB_TITLE", "OVERVIEW", "CHART", "TAB_LOOKS", "TAB_EXPECTED", "TAB_CHART", "TAB_READOUT", "OWN_PREFIX"]],
    ["tab.mjs", "focusPlot", ["COMMAND", "HISTORY_COMMAND", "TAB", "PAGE", "OVERVIEW", "CHART", "OWN_PREFIX", "TAB_CHART"]],
    ["tab.mjs", "readoutOf", ["COMMAND", "HISTORY_COMMAND", "TAB", "PAGE", "OVERVIEW", "CHART", "OWN_PREFIX", "TAB_READOUT"]],
  ])("%s %s", (file, name, outside) => {
    const text = body(file, name);
    for (const one of outside) expect(text, `${name} mentions ${one}`).not.toMatch(new RegExp(`\\b${one}\\b`));
  });

  it("the self-test defects are each named once and a clean one is first", async () => {
    const { DEFECTS } = await load("selftest.mjs");
    const names = DEFECTS.map((one: { defect: string }) => one.defect);
    expect(names[0]).toBe("clean");
    expect(new Set(names).size).toBe(names.length);
    const page = readFileSync(join(E2E, "harness/selftest.html"), "utf8");
    for (const name of names) expect(page, name).toContain(name);
  });
});

describe("the layout checks on a page with no widget, run in the page's own terms", () => {
  it("say there is none", async () => {
    const { layoutProblems } = await load("checks.mjs");
    const fake = { querySelectorAll: () => [] };
    const seen = globalThis as Record<string, unknown>;
    const before = seen.document;
    seen.document = fake;
    try {
      expect(layoutProblems({ prefix: "vtherm-zone-boiler-demand-", inset: 8, expect: null })).toEqual([
        "no widget of the plugin on the page",
      ]);
    } finally {
      if (before === undefined) delete seen.document;
      else seen.document = before;
    }
  });
});

describe("what the server reads from the plugin's Python", () => {
  // These fail until the plugin's dashboard.py (plan H §6.2, coder B) is merged.
  it("the declaration: id, served folder, module, range of the dashboard", async () => {
    const { constant, listOption, PLUGIN } = await load("server.mjs");
    const dashboard = join(PLUGIN, "dashboard.py");
    expect(existsSync(dashboard), "custom_components/vtherm_zone_boiler_demand/dashboard.py").toBe(true);
    const domain = constant(join(PLUGIN, "const.py"), "DOMAIN");
    expect(domain).toBe("vtherm_zone_boiler_demand");
    expect(constant(dashboard, "MODULE")).toBe("vtherm-zone-boiler-demand-dashboard.js");
    expect(constant(dashboard, "STATIC_URL")).toContain("{DOMAIN}");
    expect(constant(dashboard, "DASHBOARD_VERSIONS")).toMatch(/>=0\.5\.2/);
    // What the plugin requires or loads after is whatever the Python says (the plan: only if the browser
    // finds a placement warning): the reader must at least not throw on it.
    expect(Array.isArray(listOption(dashboard, "requires"))).toBe(true);
    expect(Array.isArray(listOption(dashboard, "load_after"))).toBe(true);
  });

  it("the plugin loads after `core` too (the zones tile takes `core`'s summary) and after the central boiler's plugin", async () => {
    const { listOption, PLUGIN } = await load("server.mjs");
    const loadAfter = listOption(join(PLUGIN, "dashboard.py"), "load_after") as string[];
    expect(loadAfter).toContain("core");
    expect(loadAfter).toContain("core_central_boiler");
  });

  it("the cards' module is the second file the plugin's folder serves, under the same address as the first", async () => {
    const { constant, PLUGIN } = await load("server.mjs");
    const { CARDS_MODULE } = await import(/* @vite-ignore */ join(E2E, "harness/cards-cases.js"));
    expect(CARDS_MODULE).toBe("vtherm-zone-boiler-demand-cards.js");
    expect(CARDS_MODULE).not.toBe(constant(join(PLUGIN, "dashboard.py"), "MODULE"));
  });

  it.skipIf(!existsSync(BUILT))("the plugin's entry in the dashboard's list is after the native ones", async (context) => {
    const { uiPlugins, DASHBOARD_DIR } = await load("server.mjs");
    // The dashboard's release is unpacked only where the browser tests run, and they build the same list.
    context.skip(!existsSync(join(DASHBOARD_DIR, "native_plugins.py")), "the VTherm Dashboard is not unpacked here");
    const { plugins } = uiPlugins();
    const ours = plugins.at(-1);
    expect(ours.id).toBe("vtherm_zone_boiler_demand");
    expect(ours.source).toBe("installed");
    expect(ours.js_url).toMatch(/vtherm-zone-boiler-demand-dashboard\.js\?v=[0-9a-f]{12}$/);
    expect(plugins[0].id).toBe("core");
    expect(plugins.map((one: { id: string }) => one.id)).toContain("core_central_boiler");
  });
});
