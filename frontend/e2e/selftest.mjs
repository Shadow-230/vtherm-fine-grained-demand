// The layout checks' own test (plan H §8; after Smart Boiler's): a suite is only as good as what its
// checks find, so before the real views they run on purpose-made ones (harness/selftest.html) — one
// clean, which must give nothing, and one for each defect, which must give a problem that says so.
import { OWN_PREFIX, TEXT_INSET_PX, layoutProblems } from "./checks.mjs";

/** Each view and the words its problem must hold; `null`: no problem at all. */
export const DEFECTS = [
  { defect: "clean", says: null },
  { defect: "wide", says: /past the box's right side|past the widget's right side/ },
  { defect: "cut", says: /cuts or scrolls/ },
  { defect: "ellipsis", says: /ellipsis/ },
  { defect: "placeholder", says: /raw placeholder/ },
  { defect: "key", says: /raw key/ },
  { defect: "tight", says: /from the box's (left|right) side \(least/ },
];

/** Runs the checks on each view; resolves to the number of checks that did not find what they should. */
export async function runSelfTest(browser, origin) {
  let failed = 0;
  for (const { defect, says } of DEFECTS) {
    const page = await browser.newPage({ viewport: { width: 400, height: 300 } });
    await page.goto(`${origin}/e2e/selftest.html?defect=${defect}`);
    await page.waitForFunction(() => customElements.get("vtherm-fine-grained-demand-selftest") !== undefined);
    await page.waitForTimeout(100);
    const problems = await page.evaluate(layoutProblems, { prefix: OWN_PREFIX, inset: TEXT_INSET_PX, expect: 1 });
    await page.close();
    const ok = says === null ? problems.length === 0 : problems.some((problem) => says.test(problem));
    console.log(`${ok ? "ok  " : "FAIL"}  self-test ${defect}${ok ? "" : `: found ${problems.length ? problems.join("; ") : "nothing"}`}`);
    if (!ok) failed += 1;
  }
  return failed;
}
