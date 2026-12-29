// The plugin's own tab, "Zone Boiler Demand", and its page "Overview" with the chart of the last 24 hours
// (plan J §D.4, stage J2) in the real VTherm Dashboard 0.5.2: the same fake Home Assistant as the widgets'
// suite (harness/dashboard-host.js), the page opened at the dashboard's route for a tab's page
// (`/vtherm/<tab id>/<page id>`), the plugin's two commands answered as the case says (cases.js `TAB_CASES`:
// a filled day, the same day in degrees Fahrenheit, an empty record, 20 zones with 1500 points, a plugin
// that is not running).
//
// Each case in four looks (the phone and the desktop, each in Polish and English, light and dark):
//   - the plugin registered; no contribution the dashboard "could not show"; no placement issue for the
//     tab; no error in the page or the console; no command the harness does not answer; both commands asked;
//     a refusal only where the case is the plugin that is not running;
//   - the tab stands in the top bar and is the selected one; the page's element is there; the chart is
//     there, or the words that it fills with time, or nothing, as the case says;
//   - the words the case must show, in the page's language;
//   - the layout checks (checks.mjs): nothing wider than its box, no text cut, no raw key or placeholder;
//   - where there is a chart: focus the plot, press the left arrow once, and the words read out say the
//     moment (the chart's keyboard use, plan J §D.4);
//   - a picture into .tmp/pictures/.
//
// The route is the dashboard's own for a tab's page; it is assumed here from its code and not seen in a
// running Home Assistant: where the dashboard does not take it, every view of this suite says the tab's page
// is not there. Home Assistant's own elements are stand-ins (harness/ha-stand-ins.js); its own look is the
// owner's test session's.
import { LOOKS as BASE_LOOKS, fit, open, picture, report } from "./browser.mjs";
import { OWN_PREFIX, TEXT_INSET_PX, layoutProblems } from "./checks.mjs";
import { quiet, ownText } from "./dashboard.mjs";
import { HISTORY_COMMAND, TAB_ABSENT, TAB_CASES, TAB_CASE_NAMES, TAB_CHART, TAB_DAY, TAB_EXPECTED, TAB_READOUT } from "./harness/cases.js";
import { pluginDeclaration } from "./server.mjs";

/** The widgets' command (src/poll.ts `COMMAND`), asked by the page beside the record. */
const COMMAND = "vtherm_zone_boiler_demand/dashboard";
/** The tab and its page (src/tab.ts `TAB_ID`, `PAGES`), and the tab's title: the same in both languages. */
const TAB = "vtherm_zone_boiler_demand.tab";
const PAGE = `${TAB}.overview`;
const TAB_TITLE = "Zone Boiler Demand";
/** The page's element and the chart's (src/overview.ts `OVERVIEW_TAG`, src/chart.ts). */
const OVERVIEW = `${OWN_PREFIX}overview`;
const CHART = `${OWN_PREFIX}chart`;

/** The looks the tab runs in: both widths in both languages, light and dark (the page is read on a phone
 * and on a wall tablet, in the house's language). The two looks of the widgets' suite are among them. */
export const TAB_LOOKS = [
  ...BASE_LOOKS,
  { width: 360, lang: "en", dark: true, tag: "360-en-dark" },
  { width: 1280, lang: "pl", dark: false, tag: "1280-pl-light" },
];

/** The views: each tab case in each look, each with its own name and picture. */
export function tabViews() {
  return TAB_CASE_NAMES.flatMap((caseName) =>
    TAB_LOOKS.map((look) => ({ caseName, look, name: `tab-${caseName}-${look.tag}` })),
  );
}

/** Where the dashboard keeps a tab's page. */
export function tabPath() {
  return `/vtherm/${TAB}/${PAGE}`;
}

/**
 * What the dashboard says of the tab and what the page holds (handed to the browser whole; `options`:
 * `{ pluginId, tab, title, overview, chart, expectChart, notRunning, commands }`). Returns the
 * problems found, each a sentence.
 */
function tabProblems(options) {
  const problems = [];
  const registry = globalThis.VThermUiPluginRegistry;
  if (!registry?.isRegistered(options.pluginId)) problems.push(`the plugin ${options.pluginId} did not register`);
  // The tab's own issues in the registry (a target that is not there, a page of a tab nobody declared, …).
  try {
    for (const issue of registry?.issues?.() ?? []) {
      const said = JSON.stringify(issue);
      if (said.includes(options.tab)) problems.push(`the dashboard's registry holds an issue for the tab: ${said.slice(0, 200)}`);
    }
  } catch (error) {
    problems.push(`the registry's issues could not be read: ${error}`);
  }
  const ids = [];
  let overview = 0;
  let charts = 0;
  const tabs = [];
  const walk = (root) => {
    for (const el of root.querySelectorAll("*")) {
      if (el.localName === "vtherm-contribution") {
        if (el.failure !== undefined) problems.push(`the dashboard could not show ${el.contributionId}: ${el.failure}`);
        ids.push(el.contributionId);
      }
      if (el.localName === options.overview) overview += 1;
      if (el.localName === options.chart) charts += 1;
      if (el.localName === "a" && el.getAttribute("role") === "tab") {
        tabs.push({ text: (el.textContent ?? "").replace(/\s+/g, " ").trim(), selected: el.getAttribute("aria-selected") });
      }
      if (el.shadowRoot) walk(el.shadowRoot);
    }
  };
  walk(document);
  // The tab is in the top bar, and it is the one open.
  const ours = tabs.filter((one) => one.text.includes(options.title));
  if (ours.length === 0) problems.push(`the tab "${options.title}" is not in the top bar (${tabs.map((one) => one.text).join(" | ") || "no tabs"})`);
  else if (!ours.some((one) => one.selected === "true")) problems.push(`the tab "${options.title}" is in the top bar but not the selected one`);
  if (overview === 0) problems.push(`no ${options.overview} on the page`);
  if (overview > 1) problems.push(`${overview} ${options.overview} on the page, one expected`);
  // The chart: drawn, or the words that it fills with time, or not at all (the plugin is not running).
  if (options.expectChart === "chart" && charts !== 1) problems.push(`${charts} ${options.chart} on the page, one expected`);
  if (options.expectChart === "none" && charts !== 0) problems.push(`${charts} ${options.chart} on the page, none expected`);
  const unknown = [...new Set(window.harness?.unknown ?? [])];
  if (unknown.length) problems.push(`commands the harness does not answer: ${unknown.join(", ")}`);
  for (const command of options.commands) {
    if (!window.harness?.asked.includes(command)) problems.push(`the command ${command} was never asked`);
  }
  const refused = window.harness?.refused ?? [];
  if (options.notRunning) {
    if (!refused.includes("not_running")) problems.push("the plugin is not running, yet no command was refused as that");
  } else if (refused.length) {
    problems.push(`commands the plugin refused: ${[...new Set(refused)].join(", ")}`);
  }
  return problems;
}

/** Puts the focus on the chart's plot (in the shadow trees), and says whether it was found. */
function focusPlot() {
  const find = (root) => {
    for (const el of root.querySelectorAll("*")) {
      if (el.shadowRoot) {
        const plot = el.localName.startsWith("vtherm-zone-boiler-demand-chart") ? el.shadowRoot.querySelector(".plot") : null;
        if (plot) return plot;
        const deeper = find(el.shadowRoot);
        if (deeper) return deeper;
      }
    }
    return null;
  };
  const plot = find(document);
  if (!plot) return false;
  plot.scrollIntoView({ block: "center" });
  plot.focus();
  return true;
}

/** Press the chart's button of 24 hours (the last of its choice). */
function showDay() {
  const find = (root) => {
    for (const el of root.querySelectorAll("*")) {
      if (!el.shadowRoot) continue;
      const buttons = el.shadowRoot.querySelectorAll(".ranges button");
      const found = buttons[buttons.length - 1] ?? find(el.shadowRoot);
      if (found) return found;
    }
    return null;
  };
  const button = find(document);
  button?.click();
  return button !== null;
}

/** What the chart reads out of the moment its cursor stands on (the live region's words), or `null`. */
function readoutOf() {
  const find = (root) => {
    for (const el of root.querySelectorAll("*")) {
      if (el.shadowRoot) {
        if (el.localName.startsWith("vtherm-zone-boiler-demand-chart")) {
          const readout = el.shadowRoot.querySelector(".readout");
          if (readout) return (readout.textContent ?? "").replace(/\s+/g, " ").trim();
        }
        const deeper = find(el.shadowRoot);
        if (deeper !== null) return deeper;
      }
    }
    return null;
  };
  return find(document);
}

/** The words a case must show that the page's text lacks (the page's own and the chart's, shadow trees walked). */
function lacking(text, caseName, lang) {
  return (TAB_EXPECTED[caseName]?.[lang] ?? []).filter((words) => !text.includes(words)).map((words) => `"${words}" is not shown`);
}

/** What the page of a house with one way shows of the other (`TAB_ABSENT`, patterns). */
function surplus(text, caseName, lang) {
  return (TAB_ABSENT[caseName]?.[lang] ?? []).filter((pattern) => new RegExp(pattern).test(text)).map((pattern) => `"${pattern}" is shown, and must not be`);
}

/** Runs the suite; resolves to the number of views with problems. */
export async function runTab(browser, origin) {
  const { id } = pluginDeclaration();
  let failed = 0;
  for (const { caseName, look, name } of tabViews()) {
    const { width, lang, dark } = look;
    const { page, errors } = await open(browser, width);
    const problems = [];
    let shot = null;
    try {
      await page.goto(`${origin}${tabPath()}?case=${caseName}&lang=${lang}${dark ? "&dark=1" : ""}`);
      await quiet(page, [OVERVIEW]);
      await fit(page, width);
      const notRunning = caseName === "tab_not_running";
      problems.push(
        ...(await page.evaluate(tabProblems, {
          pluginId: id,
          tab: TAB,
          title: TAB_TITLE,
          overview: OVERVIEW,
          chart: CHART,
          expectChart: TAB_CHART[caseName],
          notRunning,
          commands: [COMMAND, HISTORY_COMMAND],
        })),
      );
      const text = await page.evaluate(ownText, OWN_PREFIX);
      problems.push(...lacking(text, caseName, lang), ...surplus(text, caseName, lang));
      problems.push(...(await page.evaluate(layoutProblems, { prefix: OVERVIEW, inset: TEXT_INSET_PX, expect: null })));
      // The keyboard: the plot takes the focus, the left arrow puts the cursor a few minutes before the
      // end, and the words that are read out name the moment.
      if (TAB_CHART[caseName] === "chart") {
        if (!(await page.evaluate(focusPlot))) problems.push("the chart's plot was not found to focus");
        else {
          await page.keyboard.press("ArrowLeft");
          await page.waitForTimeout(200);
          const said = await page.evaluate(readoutOf);
          if (said === null) problems.push("the arrow key did not make the chart read a moment out");
          else {
            for (const words of TAB_READOUT[caseName]?.[lang] ?? []) {
              if (!said.includes(words)) problems.push(`the chart's readout lacks "${words}" (it says: ${said.slice(0, 160)})`);
            }
          }
        }
      }
      shot = await picture(page, name);
      // The whole day, by its button: laid out as well as the hours shown first.
      if (TAB_CHART[caseName] === "chart") {
        if (!(await page.evaluate(showDay))) problems.push("the button of 24 hours was not found");
        else {
          await page.waitForTimeout(200);
          problems.push(...(await page.evaluate(layoutProblems, { prefix: OVERVIEW, inset: TEXT_INSET_PX, expect: null })));
          if (TAB_CASES[caseName].history.startsWith("filled")) {
            const day = await page.evaluate(ownText, OWN_PREFIX);
            problems.push(...TAB_DAY[lang].filter((words) => !day.includes(words)).map((words) => `"${words}" is not shown over the whole day`));
          }
          await picture(page, `${name}-24h`);
        }
      }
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
