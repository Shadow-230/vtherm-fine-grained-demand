// The tab's page "Settings" in the real VTherm Dashboard (plan J §D.5, §D.6, J.2 "J3"; its own file beside
// dashboard.mjs, which runs the widgets): the dashboard's own frontend on the fake Home Assistant
// (harness/dashboard-host.js), the plugin's built module, and the answers of the plugin's two settings
// commands from harness/settings-cases.js (made-up settings: the page is generic).
//
// Each case on each look (browser.mjs `LOOKS`: 360 px Polish light, 1280 px English dark):
//   - plain: the page is drawn with the sample's texts; no layout problem; a number that is too high is
//     refused at its field, which has the focus; a right one is saved, the page says so and the plugin
//     got a whole page with a number as a number; a choice shows the field that belongs to it;
//   - unauthorized: the page says that only administrators change the settings and draws no field;
//   - not_running: the page says the plugin is not running and offers to try again;
//   - changed: a save refused as changed lists what was typed, and nothing is marked as saved.
// In every view: no error in the page or the console, no command the harness does not answer, the layout
// checks (checks.mjs), a picture into .tmp/pictures/.
//
// What the harness (harness/dashboard-host.js) must do for this file, none of which is done here:
//   1. take `?settings=<case>` of the page's address (default "plain");
//   2. answer the two commands (`SETTINGS_COMMAND`, `SETTINGS_SAVE_COMMAND` of settings-cases.js) with
//      `settingsCommand(message, state, caseName, lang)`, `state` being `newSettingsState()` made once
//      per page load, and list their types in `window.harness.asked` as it does the other command;
//   3. keep every whole message of the two commands in `window.harness.messages` (the type alone is
//      kept in `asked`), so the test sees what the page sent.
// And run.mjs must call `runSettings(browser, server.origin)` beside `runDashboard`.
//
// ASSUMED, not seen: the address of the tab's settings page in the dashboard's router,
// `/vtherm/<tab id>/<page id>`; the first browser run settles it (`SETTINGS_PATH`).
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { LOOKS, fit, open, picture, report } from "./browser.mjs";
import { OWN_PREFIX, TEXT_INSET_PX, layoutProblems } from "./checks.mjs";
import { SETTINGS_CASE_NAMES, SETTINGS_COMMAND, SETTINGS_SAVE_COMMAND } from "./harness/settings-cases.js";
import { ROOT } from "./server.mjs";

/** The page's element (src/settings.ts `SETTINGS_TAG`). */
export const SETTINGS_TAG = `${OWN_PREFIX}settings`;
/** The tab and its page (src/tab.ts: `${PLUGIN}.tab`, the page's id ends in its name). */
const TAB = "vtherm_zone_boiler_demand.tab";
export const SETTINGS_PATH = `/vtherm/${TAB}/${TAB}.settings`;

/** The page's own sentences in a language, from the translations' files (so a rewording is no failure). */
export function sentence(lang, key) {
  const file = JSON.parse(readFileSync(join(ROOT, "frontend/translations", `${lang}.json`), "utf8"));
  const found = key.split(".").reduce((part, name) => part?.[name], file);
  if (typeof found !== "string") throw new Error(`no text ${key} in ${lang}`);
  return found;
}

/** The views: each case in each look. */
export function settingsViews() {
  return SETTINGS_CASE_NAMES.flatMap((caseName) => LOOKS.map((look) => ({ caseName, look, name: `settings-${caseName}-${look.tag}` })));
}

/** The text of the page's shadow tree, collapsed (handed to the browser whole). */
function pageText(tag) {
  const walk = (root) => {
    for (const el of root.querySelectorAll("*")) {
      if (el.localName === tag) return el;
      if (el.shadowRoot) {
        const found = walk(el.shadowRoot);
        if (found) return found;
      }
    }
    return null;
  };
  return (walk(document)?.shadowRoot?.textContent ?? "").replace(/\s+/g, " ").trim();
}

/** What has the focus inside the page: the tag and the field it stands in, or null (handed to the browser whole). */
function focusInPage(tag) {
  const walk = (root) => {
    for (const el of root.querySelectorAll("*")) {
      if (el.localName === tag) return el;
      if (el.shadowRoot) {
        const found = walk(el.shadowRoot);
        if (found) return found;
      }
    }
    return null;
  };
  const host = walk(document);
  const active = host?.shadowRoot?.activeElement;
  return active ? { tag: active.localName, field: active.closest("[data-field]")?.getAttribute("data-field") ?? null } : null;
}

/** Waits until the plugin's page is there and every command has its answer and none came for half a second. */
async function quiet(page) {
  await page.waitForFunction(() => window.harness !== undefined, null, { timeout: 15000 });
  await page.locator(SETTINGS_TAG).first().waitFor({ state: "attached", timeout: 15000 }).catch(() => {});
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

const layout = (page) => page.evaluate(layoutProblems, { prefix: SETTINGS_TAG, inset: TEXT_INSET_PX, expect: 1 });

/** The messages of the saving command the page sent so far. */
async function sent(page) {
  return page.evaluate((type) => (window.harness.messages ?? []).filter((one) => one.type === type), SETTINGS_SAVE_COMMAND);
}

async function shows(page, words, problems, what) {
  const text = await page.evaluate(pageText, SETTINGS_TAG);
  for (const part of [words].flat()) if (!text.includes(part)) problems.push(`${what}: "${part}" is not shown`);
  return text;
}

/** Each case's steps; the problems are pushed. */
async function steps(page, caseName, lang, problems) {
  const say = (key) => sentence(lang, `dashboard.settings.${key}`);
  const field = (key) => `${SETTINGS_TAG} [data-field="${key}"] input`;
  const card = (id) => `${SETTINGS_TAG} section.card[data-page="${id}"]`;
  if (caseName === "unauthorized") {
    await shows(page, say("unauthorized"), problems, "a person who is no administrator");
    if ((await page.locator(`${SETTINGS_TAG} input`).count()) > 0) problems.push("a field is drawn for a person who is no administrator");
    return;
  }
  if (caseName === "not_running") {
    await shows(page, sentence(lang, "dashboard.not_running"), problems, "the plugin is not running");
    if ((await page.locator(`${SETTINGS_TAG} button[data-action="retry"]`).count()) !== 1) problems.push("no button to try again");
    return;
  }
  if (!(await page.locator(field("alpha")).count())) {
    problems.push("the sample's number field is not drawn");
    return;
  }
  if (caseName === "changed") {
    await page.locator(field("alpha")).fill("0,4");
    await page.locator(`${card("sample_when")} button[data-action="save"]`).click();
    await page.waitForTimeout(500);
    await shows(page, [say("changed"), "0,4"], problems, "a save refused as changed");
    if ((await page.locator(`${SETTINGS_TAG} .note.warning li`).count()) < 1) problems.push("what was typed is not listed");
    if ((await page.evaluate(pageText, SETTINGS_TAG)).includes(say("saved"))) problems.push("a refused save is marked as saved");
    return;
  }
  // plain
  await shows(page, [say("choose"), say("save"), say("undo")], problems, "the page");
  problems.push(...(await layout(page)).map((one) => `drawn: ${one}`));
  // a number that is too high: refused at its field, which has the focus
  await page.locator(field("alpha")).fill("9");
  await page.locator(`${card("sample_when")} button[data-action="save"]`).click();
  await page.waitForTimeout(500);
  const wrong = await page.locator(`${SETTINGS_TAG} [data-field="alpha"] .error`).allTextContents();
  if (wrong.length !== 1 || wrong[0].trim() === "") problems.push("the refusal is not shown at its field");
  if ((await page.locator(field("alpha")).getAttribute("aria-invalid")) !== "true") problems.push("the wrong field is not marked as invalid");
  const focused = await page.evaluate(focusInPage, SETTINGS_TAG);
  if (focused?.field !== "alpha") problems.push(`the focus is not at the wrong field (it is at ${JSON.stringify(focused)})`);
  if ((await page.evaluate(pageText, SETTINGS_TAG)).includes(say("saved"))) problems.push("a refused save is marked as saved");
  problems.push(...(await layout(page)).map((one) => `with an error: ${one}`));
  // a text that is no number: never sent
  const before = (await sent(page)).length;
  await page.locator(field("alpha")).fill("1e3");
  await page.locator(`${card("sample_when")} button[data-action="save"]`).click();
  await page.waitForTimeout(300);
  if ((await sent(page)).length !== before) problems.push("a text that is no number was sent");
  // the right one, with the decimal comma: saved whole, a number as a number
  await page.locator(field("alpha")).fill("0,45");
  await page.locator(`${card("sample_when")} button[data-action="save"]`).click();
  await page.waitForTimeout(500);
  await shows(page, say("saved"), problems, "a saved page");
  const last = (await sent(page)).at(-1);
  if (!last) problems.push("the harness kept no message of the saving command (window.harness.messages)");
  else {
    if (last.page !== "sample_when" || typeof last.revision !== "string") problems.push(`the save lacks its page or revision: ${JSON.stringify(last)}`);
    if (last.values?.alpha !== 0.45 || last.values?.beta !== 5) problems.push(`the page was not sent whole, with numbers as numbers: ${JSON.stringify(last.values)}`);
  }
  // a choice: the field that belongs to it comes at once, nothing is saved by it
  const saves = (await sent(page)).length;
  if ((await page.locator(field("own")).count()) > 0) problems.push("a field of a choice not made is drawn");
  await page.locator(`${SETTINGS_TAG} [data-field="choice"] input`).nth(1).check();
  await page.locator(field("own")).waitFor({ state: "attached", timeout: 5000 }).catch(() => problems.push("the field of the choice did not come"));
  if ((await sent(page)).length !== saves) problems.push("making a choice saved something");
  problems.push(...(await layout(page)).map((one) => `after the choice: ${one}`));
}

/** Runs the suite; resolves to the number of views with problems. */
export async function runSettings(browser, origin) {
  let failed = 0;
  for (const { caseName, look, name } of settingsViews()) {
    const { width, lang, dark } = look;
    const { page, errors } = await open(browser, width);
    const problems = [];
    let shot = null;
    try {
      await page.goto(`${origin}${SETTINGS_PATH}?case=asking&settings=${caseName}&lang=${lang}${dark ? "&dark=1" : ""}`);
      await quiet(page);
      await fit(page, width);
      const unknown = await page.evaluate(() => [...new Set(window.harness?.unknown ?? [])]);
      if (unknown.length) problems.push(`commands the harness does not answer: ${unknown.join(", ")}`);
      const asked = await page.evaluate(() => window.harness?.asked ?? []);
      if (!asked.includes(SETTINGS_COMMAND)) problems.push(`the plugin's command ${SETTINGS_COMMAND} was never asked`);
      await steps(page, caseName, lang, problems);
      await fit(page, width);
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
