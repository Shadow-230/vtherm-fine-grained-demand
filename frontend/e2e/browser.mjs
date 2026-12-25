// What the browser test shares (plan H §8; adapted from Smart Boiler's, its own file, copied with the
// owner's consent): the headless Chromium scripts/bootstrap_browser.sh puts into .tools/, a view opened
// at a width with its errors collected, the page grown to its whole content, a screenshot.
import { existsSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "playwright";
import { ROOT } from "./server.mjs";

const LIBS = join(ROOT, ".tools/chromium-libs/usr/lib/x86_64-linux-gnu");

/** The browser, or `{ why }` where it cannot start. */
export async function launch() {
  const env = existsSync(LIBS)
    ? { ...process.env, LD_LIBRARY_PATH: [LIBS, process.env.LD_LIBRARY_PATH].filter(Boolean).join(":") }
    : process.env;
  try {
    return { browser: await chromium.launch({ env }) };
  } catch (error) {
    return { why: `Chromium does not start (${String(error.message).split("\n")[0]}); run scripts/bootstrap_browser.sh` };
  }
}

/** A page at `width`, its errors gathered: what the page throws, what it logs as an error, and what
 * it warns of about this plugin (the dashboard's placement warnings are logged as warnings). */
export async function open(browser, width) {
  const page = await browser.newPage({ viewport: { width, height: 900 } });
  const errors = [];
  page.on("pageerror", (error) => errors.push(`page error: ${error.message}`));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(`console error: ${message.text()}`);
    if (message.type() === "warning" && /vtherm_fine_grained_demand|fine-grained-demand/i.test(message.text())) {
      errors.push(`console warning: ${message.text()}`);
    }
  });
  return { page, errors };
}

/** The viewport grown to the whole content — a page that scrolls itself, or one that scrolls in a box of
 * its own, as the dashboard's panel does — so a screenshot shows all of it. */
export async function fit(page, width) {
  for (let i = 0; i < 4; i += 1) {
    const needed = await page.evaluate(() => {
      let extra = 0;
      const walk = (root) => {
        for (const el of root.querySelectorAll("*")) {
          const s = getComputedStyle(el);
          if ((s.overflowY === "auto" || s.overflowY === "scroll") && el.scrollHeight > el.clientHeight + 1) {
            extra = Math.max(extra, el.scrollHeight - el.clientHeight);
          }
          if (el.shadowRoot) walk(el.shadowRoot);
        }
      };
      walk(document);
      return Math.max(document.documentElement.scrollHeight, window.innerHeight + extra);
    });
    if (needed <= page.viewportSize().height) return;
    await page.setViewportSize({ width, height: Math.min(Math.ceil(needed), 12000) });
    await page.waitForTimeout(250);
  }
}

/** The screenshot of the whole view, into `.tmp/pictures/<name>.png`. */
export async function picture(page, name) {
  const dir = join(ROOT, ".tmp/pictures");
  mkdirSync(dir, { recursive: true });
  const path = join(dir, `${name}.png`);
  await page.screenshot({ path, fullPage: true });
  return path;
}

/** The two looks each view runs in: the phone in Polish and light, the desktop in English and dark. */
export const LOOKS = [
  { width: 360, lang: "pl", dark: false, tag: "360-pl-light" },
  { width: 1280, lang: "en", dark: true, tag: "1280-en-dark" },
];

/** A view's outcome on the console: "ok", or "FAIL" with each problem; its picture. */
export function report(label, problems, shot) {
  const where = shot ? `  (${shot.replace(/.*\.tmp\//, ".tmp/")})` : "";
  if (!problems.length) {
    console.log(`ok    ${label}${where}`);
    return;
  }
  console.log(`FAIL  ${label}${where}`);
  for (const problem of problems) console.log(`        - ${problem}`);
}
