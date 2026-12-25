// The plugin's two widgets in the real VTherm Dashboard 0.5.2 (plan H §8 "Browser"; after Smart Boiler's
// T2, its own file, copied with the owner's consent and cut down to this one suite): the dashboard's own
// frontend, from its release unpacked by scripts/bootstrap_dashboard.sh, on a fake Home Assistant
// (harness/dashboard-host.js), with the plugin's built module and the answers of the plugin's command
// from the shared files (frontend/tests/fixtures/).
//
// Each case (cases.js: the plugin asks, gives no answer, does not count the thermostat, 20 zones with long
// names, is not running) on each of the two pages — the Overview, where the house widget stands in place of
// VT's "Boiler", and a thermostat's page, where the zone widget stands in place of VT's thermostat tile —
// in each look (browser.mjs `LOOKS`: 360 px Polish light, 1280 px English dark). In each view:
//   - the plugin registered; no contribution the dashboard "could not show"; no placement warning for the
//     plugin; no error in the page or the console; no command the harness does not answer; the command
//     of the plugin asked;
//   - the widget stands in VT's place: ours among the contributions, VT's three (boiler, boiler power,
//     thermostat) not;
//   - the words the case must show, in the page's language;
//   - the layout checks (checks.mjs): nothing wider than its box, no text cut, no raw key or placeholder;
//   - a picture into .tmp/pictures/.
//
// Home Assistant's own elements (`ha-card`, `ha-button` …) are stand-ins here (harness/ha-stand-ins.js);
// Home Assistant's own look is the owner's test session's.
import { existsSync } from "node:fs";
import { join } from "node:path";
import { LOOKS, fit, open, picture, report } from "./browser.mjs";
import { OWN_PREFIX, TEXT_INSET_PX, layoutProblems } from "./checks.mjs";
import { CASES, CASE_NAMES, EXPECTED } from "./harness/cases.js";
import { DASHBOARD_DIR, DASHBOARD_VERSION, pluginDeclaration } from "./server.mjs";

/** The command of the plugin (the widgets' poll, src/poll.ts `COMMAND`). */
const COMMAND = "vtherm_fine_grained_demand/dashboard";
/** The contributions (src/dashboard.ts): ours, and the three of VT's central boiler they stand in for. */
const ID = "vtherm_fine_grained_demand";
const OURS = { house: `${ID}.widget.house`, zone: `${ID}.widget.zone` };
const VTS = ["core_central_boiler.widget.boiler", "core_central_boiler.widget.boiler_power", "core_central_boiler.widget.thermostat"];

/** The two pages: the dashboard's Overview and a thermostat's overview page (its bundle `core.top.*`). */
const PAGES = [
  { name: "overview", kind: "house", path: () => "/vtherm" },
  { name: "thermostat", kind: "zone", path: (thermostat) => `/vtherm/core.top.thermostats/${thermostat}/core.page.thermostat_overview` },
];
/** The element each kind of widget is (src/dashboard.ts). */
const TAGS = { house: `${OWN_PREFIX}house`, zone: `${OWN_PREFIX}zone` };

/** Whether the dashboard is unpacked here, else why not. */
export function dashboardMissing() {
  if (!existsSync(join(DASHBOARD_DIR, ".sha256"))) {
    return `the VTherm Dashboard ${DASHBOARD_VERSION} is not in .tools/vtherm_dashboard/${DASHBOARD_VERSION}: run scripts/env.sh scripts/bootstrap_dashboard.sh`;
  }
  try {
    pluginDeclaration();
  } catch (error) {
    return `the plugin's module or its declaration is not there (${String(error.message).split("\n")[0]}): build it (scripts/env.sh npm --prefix frontend run build) and see custom_components/vtherm_fine_grained_demand/dashboard.py`;
  }
  return null;
}

/**
 * Waits for the plugin's widget `tag` (a slow machine loads the dashboard late; a widget that never
 * comes is the checks' to name), then until every command asked has its answer and none came for half
 * a second.
 */
async function quiet(page, tag) {
  await page.waitForFunction(() => window.harness !== undefined, null, { timeout: 15000 });
  await page.locator(tag).first().waitFor({ state: "attached", timeout: 15000 }).catch(() => {});
  let still = 0;
  let last = -1;
  for (let i = 0; i < 150 && still < 5; i += 1) {
    await page.waitForTimeout(100);
    const { pending, asked } = await page.evaluate(() => ({ pending: window.harness.pending, asked: window.harness.asked.length }));
    still = pending === 0 && asked === last ? still + 1 : 0;
    last = asked;
  }
  await page.waitForTimeout(300);
}

/**
 * What the dashboard says of the plugin and of each contribution it mounted (handed to the browser whole;
 * `options`: `{ pluginId, ours, vts, kind, tag, command }`). Returns the problems found, each a sentence.
 */
function dashboardProblems(options) {
  const problems = [];
  const registry = globalThis.VThermUiPluginRegistry;
  if (!registry?.isRegistered(options.pluginId)) problems.push(`the plugin ${options.pluginId} did not register`);
  // The placement warnings and other issues the registry holds for the plugin (a target that is not there,
  // a replacement of a tile nobody declared it loads after, …).
  try {
    for (const issue of registry?.issues?.() ?? []) {
      const said = JSON.stringify(issue);
      if (said.includes(options.pluginId)) problems.push(`the dashboard's registry holds an issue for the plugin: ${said.slice(0, 200)}`);
    }
  } catch (error) {
    problems.push(`the registry's issues could not be read: ${error}`);
  }
  const ids = [];
  const widgets = [];
  const walk = (root) => {
    for (const el of root.querySelectorAll("*")) {
      if (el.localName === "vtherm-contribution") {
        if (el.failure !== undefined) problems.push(`the dashboard could not show ${el.contributionId}: ${el.failure}`);
        ids.push(el.contributionId);
      }
      if (el.localName === options.tag) widgets.push(el);
      if (el.shadowRoot) walk(el.shadowRoot);
    }
  };
  walk(document);
  // The widget stands where VT's stood: ours is among the contributions, VT's three are not.
  if (!ids.includes(options.ours)) problems.push(`${options.ours} is not among the contributions shown (${[...new Set(ids)].join(", ") || "none"})`);
  for (const id of options.vts) if (ids.includes(id)) problems.push(`${id} of VT is still shown beside the plugin's widget`);
  if (widgets.length === 0) problems.push(`no ${options.tag} on the page`);
  const unknown = [...new Set(window.harness?.unknown ?? [])];
  if (unknown.length) problems.push(`commands the harness does not answer: ${unknown.join(", ")}`);
  if (!window.harness?.asked.includes(options.command)) problems.push(`the plugin's command ${options.command} was never asked`);
  return problems;
}

/** The text the plugin's widgets show, in the page (the shadow trees walked). */
function ownText(prefix) {
  const found = [];
  const walk = (root) => {
    for (const el of root.querySelectorAll("*")) {
      if (el.localName.startsWith(prefix)) found.push((el.shadowRoot?.textContent ?? "").replace(/\s+/g, " ").trim());
      if (el.shadowRoot) walk(el.shadowRoot);
    }
  };
  walk(document);
  return found.join(" | ");
}

/** The words a case must show on a page of a kind, in a language, that the widgets' text lacks. */
function missingWords(text, caseName, kind, lang) {
  return (EXPECTED[caseName]?.[kind]?.[lang] ?? []).filter((words) => !text.includes(words)).map((words) => `"${words}" is not shown`);
}

/** The views: each case on each page in each look. */
export function views() {
  return CASE_NAMES.flatMap((caseName) =>
    PAGES.flatMap((page) => LOOKS.map((look) => ({ caseName, page, look, name: `${caseName}-${page.name}-${look.tag}` }))),
  );
}

/** Runs the suite; resolves to the number of views with problems. */
export async function runDashboard(browser, origin) {
  const { id } = pluginDeclaration();
  let failed = 0;
  for (const { caseName, page: kind, look, name } of views()) {
    const { width, lang, dark } = look;
    const { page, errors } = await open(browser, width);
    const problems = [];
    let shot = null;
    try {
      const path = kind.path(CASES[caseName].thermostat);
      await page.goto(`${origin}${path}?case=${caseName}&lang=${lang}${dark ? "&dark=1" : ""}`);
      await quiet(page, TAGS[kind.kind]);
      await fit(page, width);
      problems.push(
        ...(await page.evaluate(dashboardProblems, {
          pluginId: id,
          ours: OURS[kind.kind],
          vts: VTS,
          tag: TAGS[kind.kind],
          command: COMMAND,
        })),
      );
      problems.push(...missingWords(await page.evaluate(ownText, TAGS[kind.kind]), caseName, kind.kind, lang));
      problems.push(...(await page.evaluate(layoutProblems, { prefix: TAGS[kind.kind], inset: TEXT_INSET_PX, expect: null })));
      shot = await picture(page, name);
      problems.push(...errors);
    } catch (error) {
      problems.push(`the view could not be run: ${String(error?.message ?? error).split("\n")[0]}`);
    } finally {
      await page.close();
    }
    report(name, problems, shot);
    if (problems.length) failed += 1;
  }
  return failed;
}
