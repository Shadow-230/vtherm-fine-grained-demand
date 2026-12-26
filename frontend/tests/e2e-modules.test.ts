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
import { FIXTURES } from "./fixtures";

const here = dirname(fileURLToPath(import.meta.url));
const E2E = resolve(here, "../e2e");
const ROOT = resolve(here, "../..");
const BUILT = join(ROOT, "custom_components/vtherm_fine_grained_demand/frontend/vtherm-fine-grained-demand-dashboard.js");

// A computed specifier: the modules are plain JavaScript, outside the type check.
const load = async (file: string): Promise<any> => import(/* @vite-ignore */ join(E2E, file));

describe("the browser tests' modules", () => {
  it.each(["browser.mjs", "checks.mjs", "dashboard.mjs", "selftest.mjs", "server.mjs"])("%s loads", async (file) => {
    await expect(load(file)).resolves.toBeTypeOf("object");
  });

  it("export what run.mjs uses", async () => {
    expect((await load("browser.mjs")).launch).toBeTypeOf("function");
    expect((await load("dashboard.mjs")).runDashboard).toBeTypeOf("function");
    expect((await load("dashboard.mjs")).dashboardMissing).toBeTypeOf("function");
    expect((await load("selftest.mjs")).runSelfTest).toBeTypeOf("function");
    expect((await load("server.mjs")).serve).toBeTypeOf("function");
  });

  it("run.mjs asks for exactly these", () => {
    const source = readFileSync(join(E2E, "run.mjs"), "utf8");
    for (const name of ["launch", "dashboardMissing", "runDashboard", "runSelfTest", "serve"]) {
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
    const zones = (FIXTURES["heat-requests"] as { zones: { id: string; role: string }[] }).zones;
    const role = (id: string) => zones.find((zone) => zone.id === id)?.role;
    // asking: the page's own thermostat is a zone that counts; not_counted: one the plugin does not count.
    expect(role(CASES.asking.thermostat)).toBe("counted");
    expect(role(CASES.not_counted.thermostat)).not.toBe("counted");
  });

  it("the held-back case opens a zone that the plugin holds back, and words it in both languages", async () => {
    const { CASES, EXPECTED } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    const found = CASES.held_back as { fixture: string; thermostat: string };
    const answer = FIXTURES[found.fixture as keyof typeof FIXTURES] as { reason: string; zones: { id: string; role: string }[] };
    expect(answer.reason).toBe("only_joining");
    expect(answer.zones.find((zone) => zone.id === found.thermostat)?.role).toBe("joins");
    expect(EXPECTED.held_back.house.en.join(" ")).toContain("may not call the boiler alone now");
    expect(EXPECTED.held_back.house.pl.join(" ")).toContain("nie mogą same wzywać kotła");
    expect(EXPECTED.held_back.zone.en.join(" ")).toContain("may not call the boiler alone now");
    expect(EXPECTED.held_back.zone.pl.join(" ")).toContain("nie może sama wzywać kotła");
  });

  it("the generated answer keeps the very cold level, as every shared answer does", async () => {
    const { manyAnswer } = await import(/* @vite-ignore */ join(E2E, "harness/cases.js"));
    expect(manyAnswer().limits.very_cold_on).toBe(2);
    expect(viewOf(manyAnswer()).limits.very_cold_on).toBe(2);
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
    const counted = answer.zones.filter((zone: { role: string }) => zone.role === "counted").length;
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
      expect(layoutProblems({ prefix: "vtherm-fine-grained-demand-", inset: 8, expect: null })).toEqual([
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
    expect(existsSync(dashboard), "custom_components/vtherm_fine_grained_demand/dashboard.py").toBe(true);
    const domain = constant(join(PLUGIN, "const.py"), "DOMAIN");
    expect(domain).toBe("vtherm_fine_grained_demand");
    expect(constant(dashboard, "MODULE")).toBe("vtherm-fine-grained-demand-dashboard.js");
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

  it.skipIf(!existsSync(BUILT))("the plugin's entry in the dashboard's list is after the native ones", async (context) => {
    const { uiPlugins, DASHBOARD_DIR } = await load("server.mjs");
    // The dashboard's release is unpacked only where the browser tests run, and they build the same list.
    context.skip(!existsSync(join(DASHBOARD_DIR, "native_plugins.py")), "the VTherm Dashboard is not unpacked here");
    const { plugins } = uiPlugins();
    const ours = plugins.at(-1);
    expect(ours.id).toBe("vtherm_fine_grained_demand");
    expect(ours.source).toBe("installed");
    expect(ours.js_url).toMatch(/vtherm-fine-grained-demand-dashboard\.js\?v=[0-9a-f]{12}$/);
    expect(plugins[0].id).toBe("core");
    expect(plugins.map((one: { id: string }) => one.id)).toContain("core_central_boiler");
  });
});
