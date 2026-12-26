// The plugin's own tab in the dashboard's top bar, "Fine-Grained Demand", and its pages (plan J
// §D.2, §D.4 and §D.5): the Overview and the Settings, two entries of the tab's left menu. The tab stands right before the dashboard's "VT add-ons" (the order
// between it and another plugin's tab there follows the plugins' loading). The dashboard hands a page only `hass`
// and `narrow`.
//
// Strings only, apart from the element names: the contributions are plain data the dashboard
// validates and places (`dashboard.ts` puts them in its definition).
import type { Contributions, TabPageContribution } from "@vtherm/dashboard-sdk";
import { OVERVIEW_TAG } from "./overview";
import { SETTINGS_TAG } from "./settings";

/** The plugin's identifier in the dashboard: the one it registers in Python (`PLUGIN_ID`). */
const PLUGIN = "vtherm_fine_grained_demand";

/** The tab's identifier: its pages name it. */
export const TAB_ID = `${PLUGIN}.tab`;

/** "VT add-ons", the dashboard's own top tab (its native plugin `core_complements`), which the
 * plugin's tab goes right before. Where a dashboard has none, the tab goes last of the bar's start,
 * as the dashboard places a missing target. */
export const ADD_ONS_TAB = "core_complements.top.complements";

/** The tab's pages in order: each one's name (its title's key under `dashboard.tab.` and its id's
 * end), icon and element. The settings page comes after the overview. */
export const PAGES = [
  { name: "overview", icon: "mdi:chart-line", component: OVERVIEW_TAG },
  { name: "settings", icon: "mdi:cog-outline", component: SETTINGS_TAG },
] as const;

const pageId = (name: string): string => `${TAB_ID}.${name}`;

/** The pages as the dashboard takes them: the first at the top of the menu, each other just after the
 * one before it, so they stay together and in order wherever a later page is placed. */
const tabPages: TabPageContribution[] = PAGES.map((page, at) => ({
  id: pageId(page.name),
  tab: TAB_ID,
  title: `dashboard.tab.${page.name}`,
  icon: page.icon,
  component: page.component,
  placement: at === 0 ? { first: true } : { after: pageId(PAGES[at - 1]?.name ?? "") },
}));

export const tabContributions = {
  top_tab: [
    { id: TAB_ID, title: "dashboard.tab.title", icon: "mdi:home-thermometer-outline", placement: { before: ADD_ONS_TAB } },
  ],
  tab_page: tabPages,
} satisfies Contributions;
