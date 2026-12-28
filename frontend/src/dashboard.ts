// The module the VTherm Dashboard imports (plan H §6.3 and §15.1): it defines the plugin's two
// elements, then declares them, while the module is still loading, as the dashboard requires. The
// plugin serves it (`dashboard.py`) and declares it to the dashboard in Python under the same id.
//
// The widgets take the place of Versatile Thermostat's own boiler tiles, which show its thresholds
// and counts, and what the plugin's call goes by is shown there instead: the house widget replaces
// the boiler tile, the zone widget replaces the thermostat's tile, and the boiler power tile is
// removed (its threshold does not decide while the plugin does). Versatile Thermostat's tiles come back when the plugin
// is not declared and the page is loaded anew; they stay the backup, and its settings stay in
// Versatile Thermostat. Beside the widgets the plugin has its own tab in the top bar, with the
// overview of the last 24 hours (`tab.ts`, `overview.ts`, `chart.ts`).
import { registerUiPlugin, type UiPluginDefinition } from "@vtherm/dashboard-sdk";
import { defineOverview } from "./overview";
import { defineSettings } from "./settings";
import { tabContributions } from "./tab";
import { translations } from "./texts";
import { HOUSE_TAG, HouseWidget, ZONE_TAG, ZoneWidget } from "./widgets";
import { ZONES_TAG, ZonesTile } from "./zones_tile";

/** The plugin's identifier in the dashboard: the one it registers in Python (`PLUGIN_ID`). */
export const PLUGIN_ID = "vtherm_zone_boiler_demand";

export const HOUSE_ID = `${PLUGIN_ID}.widget.house`;
export const ZONE_ID = `${PLUGIN_ID}.widget.zone`;
export const REMOVE_BOILER_POWER_ID = `${PLUGIN_ID}.remove.boiler_power`;
export const ZONES_ID = `${PLUGIN_ID}.widget.zones`;

/** The dashboard's own summary tile of the thermostats (its `core` plugin), whose place the zones
 * tile takes. */
export const VT_SUMMARY_ID = "core.widget.summary";
/** Versatile Thermostat's tiles in the dashboard's core plugin, whose places the widgets take. */
export const VT_BOILER_ID = "core_central_boiler.widget.boiler";
export const VT_BOILER_POWER_ID = "core_central_boiler.widget.boiler_power";
export const VT_THERMOSTAT_ID = "core_central_boiler.widget.thermostat";

export const definition = {
  id: PLUGIN_ID,
  translations,
  contributions: {
    global_widget: [
      {
        id: HOUSE_ID,
        component: HOUSE_TAG,
        size: { columns: "full" },
        placement: { replace: VT_BOILER_ID },
      },
      {
        id: REMOVE_BOILER_POWER_ID,
        placement: { remove: VT_BOILER_POWER_ID },
      },
      {
        id: ZONES_ID,
        component: ZONES_TAG,
        size: { columns: 1, rows: 2 },
        placement: { replace: VT_SUMMARY_ID },
      },
    ],
    thermostat_widget: [
      {
        id: ZONE_ID,
        component: ZONE_TAG,
        size: { columns: 1, rows: 2 },
        placement: { replace: VT_THERMOSTAT_ID },
      },
    ],
    // The plugin's own tab, "Zone Boiler Demand", with its pages "Overview" and "Settings" (`tab.ts`).
    ...tabContributions,
  },
} satisfies UiPluginDefinition;

/** Define each element once: the module may be imported again by a page that loads it anew. */
export function defineElements(): void {
  if (!customElements.get(HOUSE_TAG)) customElements.define(HOUSE_TAG, HouseWidget);
  if (!customElements.get(ZONE_TAG)) customElements.define(ZONE_TAG, ZoneWidget);
  if (!customElements.get(ZONES_TAG)) customElements.define(ZONES_TAG, ZonesTile);
  defineOverview();
  defineSettings();
}

defineElements();
registerUiPlugin(definition);
