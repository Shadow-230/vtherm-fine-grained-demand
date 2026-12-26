// A stand-in for the VTherm Dashboard's own plugins our widgets are placed among (its documented
// contributions: `core` with the central mode, `core_central_boiler` with the boiler, the boiler power
// and the thermostat's tile, `core_complements` with the tab "VT add-ons" the plugin's tab stands before),
// and for Smart Boiler's widgets, which are placed after them. Only for the
// tests: the real dashboard is the browser test's.
import type { UiPluginDefinition } from "@vtherm/dashboard-sdk";
import { defineTranslations } from "@vtherm/dashboard-sdk";
import { CORE_TOP_TABS } from "@vtherm/dashboard-sdk";
import { createFakeHost, type FakeHost } from "@vtherm/dashboard-sdk/testing";

export const VT_BOILER = "core_central_boiler.widget.boiler";
export const VT_POWER = "core_central_boiler.widget.boiler_power";
export const VT_THERMOSTAT = "core_central_boiler.widget.thermostat";
/** The dashboard's own summary tile ("Thermostats": counts and alerts), of its `core` plugin. */
export const VT_SUMMARY = "core.widget.summary";

const empty = defineTranslations({});

/** Whether Versatile Thermostat's central boiler is set up: its tiles show only then. */
export interface Central {
  boiler: boolean;
}

/** The top tab of the dashboard's own "VT add-ons" (its `core_complements` plugin), which the plugin's tab
 * stands right before, and its two pages. */
export const ADD_ONS_TAB = "core_complements.top.complements";
export const ADD_ONS_PAGES = ["core_complements.page.installed", "core_complements.page.catalog"];

/** What the dashboard's own plugin "VT add-ons" contributes (a stand-in: a tab after "Thermostats", for
 * administrators, with two pages; its real code is the dashboard's). */
function complements(): UiPluginDefinition {
  return {
    id: "core_complements",
    translations: empty,
    contributions: {
      top_tab: [
        {
          id: ADD_ONS_TAB,
          title: "top.complements",
          icon: "mdi:puzzle-outline",
          zone: "start",
          placement: { after: CORE_TOP_TABS.thermostats },
          visible: (context) => context.hass.user?.is_admin === true,
        },
      ],
      tab_page: [
        { id: ADD_ONS_PAGES[0] ?? "", tab: ADD_ONS_TAB, title: "page.installed", icon: "mdi:check-circle-outline", component: "x-installed" },
        {
          id: ADD_ONS_PAGES[1] ?? "",
          tab: ADD_ONS_TAB,
          title: "page.catalog",
          icon: "mdi:store-outline",
          component: "x-catalog",
          placement: { after: ADD_ONS_PAGES[0] ?? "" },
        },
      ],
    },
  };
}

export function natives(central: Central = { boiler: true }, withComplements = true): UiPluginDefinition[] {
  const visible = () => central.boiler;
  return [
    {
      id: "core",
      translations: empty,
      contributions: {
        // The three top tabs the dashboard's own `core` plugin provides (the engine does not make them).
        top_tab: [
          { id: CORE_TOP_TABS.dashboard, title: "top.dashboard", icon: "mdi:view-dashboard", zone: "start", placement: { first: true } },
          { id: CORE_TOP_TABS.thermostats, title: "top.thermostats", icon: "mdi:thermostat", zone: "start", placement: { after: CORE_TOP_TABS.dashboard } },
          { id: CORE_TOP_TABS.configuration, title: "top.configuration", icon: "mdi:cog", zone: "end" },
        ],
        global_widget: [
          { id: "core.widget.central_mode", component: "x-central-mode", placement: { first: true } },
          // Always shown (it needs no central boiler); a stand-in, its real place is the dashboard's.
          { id: VT_SUMMARY, component: "x-summary", size: { columns: 1, rows: 2 }, placement: { after: "core.widget.central_mode" } },
        ],
        thermostat_widget: [{ id: "core.widget.state", component: "x-state", placement: { first: true } }],
      },
    },
    {
      id: "core_central_boiler",
      translations: empty,
      contributions: {
        global_widget: [
          { id: VT_BOILER, component: "x-boiler", size: { columns: 1, rows: 2 }, placement: { after: VT_SUMMARY }, visible },
          { id: VT_POWER, component: "x-boiler-power", size: { columns: 2, rows: 2 }, placement: { after: VT_BOILER }, visible },
        ],
        thermostat_widget: [
          { id: VT_THERMOSTAT, component: "x-thermostat", size: { columns: 1, rows: 1 }, placement: { after: "core.widget.state" }, visible },
        ],
      },
    },
    ...(withComplements ? [complements()] : []),
  ];
}

/** Smart Boiler's widgets: its alarms first, "Boiler now" and "Last 24 h" after Versatile Thermostat's
 * boiler power, and its room's tile last. */
export const SMART_BOILER: UiPluginDefinition = {
  id: "vtherm_smart_boiler",
  translations: empty,
  contributions: {
    global_widget: [
      { id: "vtherm_smart_boiler.widget.alarms", component: "x-sb-alarms", size: { columns: "full" }, placement: { first: true } },
      { id: "vtherm_smart_boiler.widget.boiler_now", component: "x-sb-now", size: { columns: "full" }, placement: { after: VT_POWER } },
      { id: "vtherm_smart_boiler.widget.last_24h", component: "x-sb-day", size: { columns: "full" }, placement: { after: "vtherm_smart_boiler.widget.boiler_now" } },
    ],
    thermostat_widget: [{ id: "vtherm_smart_boiler.widget.room", component: "x-sb-room", placement: { last: true } }],
    // Its own tab "Smart Boiler" stands before "VT add-ons" too (as the plugin's does).
    top_tab: [{ id: "vtherm_smart_boiler.tab", title: "tab.title", icon: "mdi:water-boiler", placement: { before: ADD_ONS_TAB } }],
    tab_page: [{ id: "vtherm_smart_boiler.tab.main", tab: "vtherm_smart_boiler.tab", title: "tab.main", component: "x-sb-main", placement: { first: true } }],
  },
};

/** A fake dashboard with its own plugins, installed in the page; `uninstall` it when the test ends. */
export function hostWithNatives(
  extra: readonly string[] = [],
  central: Central = { boiler: true },
  withComplements = true,
): FakeHost {
  const list = natives(central, withComplements);
  const host = createFakeHost({ dashboardVersion: "0.5.2", knownPlugins: [...list.map((plugin) => plugin.id), "vtherm_fine_grained_demand", ...extra] });
  for (const plugin of list) {
    const issues = host.registerPlugin(plugin);
    if (issues.length > 0) throw new Error(`The stand-in of the dashboard's own plugins is wrong: ${JSON.stringify(issues)}`);
  }
  host.install();
  return host;
}
