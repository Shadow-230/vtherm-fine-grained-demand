// A stand-in for the VTherm Dashboard's own plugins our widgets are placed among (its documented
// contributions: `core` with the central mode, `core_central_boiler` with the boiler, the boiler power
// and the thermostat's tile), and for Smart Boiler's widgets, which are placed after them. Only for the
// tests: the real dashboard is the browser test's.
import type { UiPluginDefinition } from "@vtherm/dashboard-sdk";
import { defineTranslations } from "@vtherm/dashboard-sdk";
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

export function natives(central: Central = { boiler: true }): UiPluginDefinition[] {
  const visible = () => central.boiler;
  return [
    {
      id: "core",
      translations: empty,
      contributions: {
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
  },
};

/** A fake dashboard with its own plugins, installed in the page; `uninstall` it when the test ends. */
export function hostWithNatives(extra: readonly string[] = [], central: Central = { boiler: true }): FakeHost {
  const list = natives(central);
  const host = createFakeHost({ dashboardVersion: "0.5.2", knownPlugins: [...list.map((plugin) => plugin.id), "vtherm_fine_grained_demand", ...extra] });
  for (const plugin of list) {
    const issues = host.registerPlugin(plugin);
    if (issues.length > 0) throw new Error(`The stand-in of the dashboard's own plugins is wrong: ${JSON.stringify(issues)}`);
  }
  host.install();
  return host;
}
