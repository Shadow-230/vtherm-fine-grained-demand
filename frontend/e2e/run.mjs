// The browser tests (plan H §8, "Browser"): `npm --prefix frontend run e2e`. They read the module `npm run
// build` writes beside the plugin, so build first. They skip, saying why, where what they need is missing —
// Chromium (scripts/bootstrap_browser.sh), the dashboard (scripts/bootstrap_dashboard.sh), the built module
// — unless E2E_REQUIRED=1 (CI), which fails then. The layout checks run first on purpose-made defects
// (selftest.mjs): a suite is only as good as what its checks find. Pictures go into .tmp/pictures/. Exit
// code 1 when a view has a problem.
//
// Usage: node e2e/run.mjs
import { launch } from "./browser.mjs";
import { dashboardMissing, runDashboard } from "./dashboard.mjs";
import { runSelfTest } from "./selftest.mjs";
import { serve } from "./server.mjs";
import { runSettings } from "./settings.mjs";
import { runTab } from "./tab.mjs";

const required = process.env.E2E_REQUIRED === "1";

/** A suite that cannot run: skipped with why, or failed where it is required. */
function skip(name, why) {
  console.log(`${required ? "FAIL" : "skip"}  ${name}: ${why}`);
  return required ? 1 : 0;
}

let failed = 0;
const missing = dashboardMissing();
if (missing) {
  failed += skip("dashboard", missing);
} else {
  const { browser, why } = await launch();
  if (!browser) {
    failed += skip("dashboard", why);
  } else {
    const server = await serve();
    try {
      // The checks themselves first.
      failed += await runSelfTest(browser, server.origin);
      failed += await runDashboard(browser, server.origin);
      // The plugin's own tab and its page with the chart (plan J, stage J2).
      failed += await runTab(browser, server.origin);
      // The tab's second page, the settings (stage J3).
      failed += await runSettings(browser, server.origin);
    } finally {
      await browser.close();
      await server.close();
    }
  }
}
console.log(failed ? `${failed} view(s) or suite(s) with problems` : "no problem found");
process.exit(failed ? 1 : 0);
