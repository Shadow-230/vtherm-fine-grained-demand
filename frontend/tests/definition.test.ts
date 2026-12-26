// @vitest-environment happy-dom
// The plugin's definition in the SDK's fake dashboard, which validates and places it with the
// dashboard's own code (plan H §6.3, §15.1 and §15.4): ours in the places of Versatile Thermostat's
// three boiler tiles, Smart Boiler's widgets after ours, and nothing refused or warned about.
import { assertCompleteTranslations, type FakeHost } from "@vtherm/dashboard-sdk/testing";
import type { PlacedEntry } from "@vtherm/dashboard-sdk";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SMART_BOILER, VT_BOILER, VT_POWER, VT_SUMMARY, VT_THERMOSTAT, hostWithNatives } from "./dashboard-host";

const HOUSE = "vtherm_fine_grained_demand.widget.house";
const ZONE = "vtherm_fine_grained_demand.widget.zone";
const ZONES = "vtherm_fine_grained_demand.widget.zones";
const REMOVE = "vtherm_fine_grained_demand.remove.boiler_power";

let host: FakeHost | undefined;

afterEach(() => {
  host?.uninstall();
  host = undefined;
  vi.resetModules();
});

/** The module as the dashboard imports it: the fake dashboard is in the page, the natives are in it,
 * the module registers itself while it loads. */
async function loaded(extra: readonly string[] = [], central = { boiler: true }) {
  host = hostWithNatives(extra, central);
  const module = await import("../src/dashboard");
  return { host, module };
}

const ids = (entries: readonly PlacedEntry[]) => entries.map((entry) => entry.id);

describe("the module registers itself", () => {
  it("under the identifier the plugin registers in Python, without a refusal", async () => {
    const { host: fake, module } = await loaded();
    expect(module.definition.id).toBe("vtherm_fine_grained_demand");
    expect(module.PLUGIN_ID).toBe("vtherm_fine_grained_demand");
    expect(ids(fake.resolved("global_widget"))).toContain(HOUSE);
    expect(ids(fake.resolved("thermostat_widget"))).toContain(ZONE);
  });

  it("defines all three elements, once, however often the module is imported", async () => {
    await loaded();
    expect(customElements.get("vtherm-fine-grained-demand-house")).toBeDefined();
    expect(customElements.get("vtherm-fine-grained-demand-zone")).toBeDefined();
    expect(customElements.get("vtherm-fine-grained-demand-zones")).toBeDefined();
    const house = customElements.get("vtherm-fine-grained-demand-house");
    const zones = customElements.get("vtherm-fine-grained-demand-zones");
    vi.resetModules();
    host?.uninstall();
    host = hostWithNatives();
    await expect(import("../src/dashboard")).resolves.toBeDefined();
    expect(customElements.get("vtherm-fine-grained-demand-house")).toBe(house);
    expect(customElements.get("vtherm-fine-grained-demand-zones")).toBe(zones);
  });

  it("each contribution names an element that is defined", async () => {
    const { module } = await loaded();
    const entries = Object.values(module.definition.contributions).flat() as { id: string; component?: string }[];
    for (const entry of entries) {
      if (entry.component !== undefined) expect(customElements.get(entry.component), entry.id).toBeDefined();
    }
  });
});

describe("the widgets' places", () => {
  it("the house takes the place of Versatile Thermostat's boiler tile, whole width, and its power tile is removed", async () => {
    const { host: fake } = await loaded();
    const shown = ids(fake.resolved("global_widget"));
    expect(shown).toEqual(["core.widget.central_mode", ZONES, HOUSE]);
    expect(shown).not.toContain(VT_BOILER);
    expect(shown).not.toContain(VT_POWER);
    const house = fake.resolved("global_widget").find((entry) => entry.id === HOUSE);
    expect(house?.size).toEqual({ columns: "full", rows: 1 });
    expect(house?.contribution).toMatchObject({ component: "vtherm-fine-grained-demand-house" });
  });

  it("the zone takes the place of Versatile Thermostat's tile of the thermostat, one column, two rows", async () => {
    const { host: fake } = await loaded();
    const shown = ids(fake.resolved("thermostat_widget"));
    expect(shown).toEqual(["core.widget.state", ZONE]);
    expect(shown).not.toContain(VT_THERMOSTAT);
    const zone = fake.resolved("thermostat_widget").find((entry) => entry.id === ZONE);
    expect(zone?.size).toEqual({ columns: 1, rows: 2 });
    expect(zone?.contribution).toMatchObject({ component: "vtherm-fine-grained-demand-zone" });
  });

  it("the zones tile takes the place of the dashboard's \"Thermostats\" summary, one column, two rows", async () => {
    const { host: fake } = await loaded();
    const shown = ids(fake.resolved("global_widget"));
    expect(shown).toContain(ZONES);
    expect(shown).not.toContain(VT_SUMMARY);
    const tile = fake.resolved("global_widget").find((entry) => entry.id === ZONES);
    expect(tile?.size).toEqual({ columns: 1, rows: 2 });
    expect(tile?.contribution).toMatchObject({ component: "vtherm-fine-grained-demand-zones" });
  });

  it("the zones tile stands where the summary stood, before the house tile", async () => {
    const { host: fake } = await loaded();
    const shown = ids(fake.resolved("global_widget"));
    expect(shown.indexOf(ZONES)).toBe(1);
    expect(shown.indexOf(ZONES)).toBeLessThan(shown.indexOf(HOUSE));
  });

  it("the zones tile shows where Versatile Thermostat's central boiler is off (it needs none), the summary does not", async () => {
    const { host: fake } = await loaded([], { boiler: false });
    const shown = ids(fake.visible(fake.resolved("global_widget"), { hass: fake.hass }));
    expect(shown).toContain(ZONES);
    expect(shown).not.toContain(VT_SUMMARY);
  });

  it("Versatile Thermostat's tiles are replaced or removed, and stay as anchors", async () => {
    const { host: fake } = await loaded();
    const lineage = new Map(
      [...fake.widgetLineage("global_widget"), ...fake.widgetLineage("thermostat_widget")].map((slot) => [slot.entry.id, slot]),
    );
    expect(lineage.get(VT_BOILER)).toMatchObject({ state: "replaced", resolvedState: "active" });
    expect(lineage.get(VT_BOILER)?.replacementChain).toEqual([HOUSE]);
    expect(lineage.get(VT_POWER)?.state).toBe("removed");
    expect(lineage.get(VT_THERMOSTAT)).toMatchObject({ state: "replaced", resolvedState: "active" });
    expect(lineage.get(VT_THERMOSTAT)?.replacementChain).toEqual([ZONE]);
    expect(lineage.get(VT_SUMMARY)).toMatchObject({ state: "replaced", resolvedState: "active" });
    expect(lineage.get(VT_SUMMARY)?.replacementChain).toEqual([ZONES]);
  });

  it("declares the ids, the removal and nothing else", async () => {
    const { module } = await loaded();
    const contributions = module.definition.contributions;
    expect(contributions.global_widget.map((entry) => entry.id)).toEqual([HOUSE, REMOVE, ZONES]);
    expect(contributions.thermostat_widget.map((entry) => entry.id)).toEqual([ZONE]);
    expect(Object.keys(contributions).sort()).toEqual(["global_widget", "thermostat_widget"]);
    expect(contributions.global_widget[0]?.placement).toEqual({ replace: VT_BOILER });
    expect(contributions.global_widget[1]?.placement).toEqual({ remove: VT_POWER });
    expect(contributions.global_widget[2]?.placement).toEqual({ replace: VT_SUMMARY });
    expect(contributions.thermostat_widget[0]?.placement).toEqual({ replace: VT_THERMOSTAT });
  });

  it("the contribution's id and element are the ones the plan names", async () => {
    const { module } = await loaded();
    const entry = module.definition.contributions.global_widget.find((one) => one.id === ZONES);
    expect(module.ZONES_ID).toBe(ZONES);
    expect(entry).toMatchObject({ component: "vtherm-fine-grained-demand-zones" });
  });

  it("leaves on_missing at its default and hides nothing itself", async () => {
    const { module } = await loaded();
    for (const entry of [...module.definition.contributions.global_widget, ...module.definition.contributions.thermostat_widget]) {
      expect(entry).not.toHaveProperty("on_missing");
      expect(entry).not.toHaveProperty("visible");
    }
  });

  it("no tab, page, configuration or other hook of its own", async () => {
    const { module } = await loaded();
    expect(Object.keys(module.definition.contributions)).not.toEqual(
      expect.arrayContaining(["top_tab", "tab_page", "global_page", "general_config", "thermostat_config"]),
    );
  });
});

describe("with Smart Boiler installed too", () => {
  it("on the Overview: Smart Boiler's alarms first, ours where Versatile Thermostat's boiler was, Smart Boiler's after ours", async () => {
    const { host: fake } = await loaded(["vtherm_smart_boiler"]);
    expect(fake.registerPlugin(SMART_BOILER)).toEqual([]);
    expect(ids(fake.resolved("global_widget"))).toEqual([
      "vtherm_smart_boiler.widget.alarms",
      "core.widget.central_mode",
      ZONES,
      HOUSE,
      "vtherm_smart_boiler.widget.boiler_now",
      "vtherm_smart_boiler.widget.last_24h",
    ]);
  });

  it("on a thermostat: ours after Versatile Thermostat's state, Smart Boiler's room widget at the end", async () => {
    const { host: fake } = await loaded(["vtherm_smart_boiler"]);
    fake.registerPlugin(SMART_BOILER);
    expect(ids(fake.resolved("thermostat_widget"))).toEqual(["core.widget.state", ZONE, "vtherm_smart_boiler.widget.room"]);
  });

  it("shows no placement warning for either plugin", async () => {
    const { host: fake } = await loaded(["vtherm_smart_boiler"]);
    fake.registerPlugin(SMART_BOILER);
    expect(fake.issues().filter((issue) => issue.level === "error")).toEqual([]);
    expect(fake.issues().filter((issue) => issue.pluginId === "vtherm_fine_grained_demand" && issue.code === "target_missing")).toEqual([]);
  });
});

describe("with Versatile Thermostat's central boiler off", () => {
  it("ours still show, Versatile Thermostat's three tiles do not, Smart Boiler's follow ours", async () => {
    const central = { boiler: false };
    const { host: fake } = await loaded(["vtherm_smart_boiler"], central);
    fake.registerPlugin(SMART_BOILER);
    const overview = fake.visible(fake.resolved("global_widget"), { hass: fake.hass });
    expect(ids(overview)).toEqual([
      "vtherm_smart_boiler.widget.alarms",
      "core.widget.central_mode",
      ZONES,
      HOUSE,
      "vtherm_smart_boiler.widget.boiler_now",
      "vtherm_smart_boiler.widget.last_24h",
    ]);
    const context = {
      hass: fake.hass,
      thermostatId: "entry-living",
      thermostatType: "over_switch" as const,
      values: {},
      centralValues: {},
    };
    const thermostat = fake.visible(fake.resolved("thermostat_widget"), context);
    expect(ids(thermostat)).toEqual(["core.widget.state", ZONE, "vtherm_smart_boiler.widget.room"]);
    for (const tile of [VT_BOILER, VT_POWER, VT_THERMOSTAT]) {
      expect([...ids(overview), ...ids(thermostat)]).not.toContain(tile);
    }
  });

  it("the same with the boiler on, with no central context given", async () => {
    const { host: fake } = await loaded();
    const overview = fake.visible(fake.resolved("global_widget"), { hass: fake.hass });
    expect(ids(overview)).toEqual(["core.widget.central_mode", ZONES, HOUSE]);
  });
});

describe("a dashboard without the tiles ours replace", () => {
  it("still places ours, last, with warnings and no refusal (an older or changed dashboard)", async () => {
    const { createFakeHost } = await import("@vtherm/dashboard-sdk/testing");
    host = createFakeHost({ dashboardVersion: "0.5.2" });
    host.install();
    await import("../src/dashboard"); // it registers itself while it loads
    const issues = host.issues();
    expect(issues.length).toBeGreaterThan(0);
    expect(issues.every((issue) => issue.level === "warning")).toBe(true);
    expect(ids(host.resolved("global_widget"))).toEqual([HOUSE, ZONES]);
    expect(ids(host.resolved("thermostat_widget"))).toEqual([ZONE]);
  });
});

describe("the old tile comes back where the plugin is not declared", () => {
  it("a dashboard that never loads the plugin shows the summary and not the zones tile", async () => {
    host = hostWithNatives();
    const shown = ids(host.resolved("global_widget"));
    expect(shown).toContain(VT_SUMMARY);
    expect(shown).not.toContain(ZONES);
    expect(shown).not.toContain(HOUSE);
  });

  it("the same dashboard with the plugin: the summary is gone; after the page is loaded anew without it, it is back", async () => {
    const { host: fake } = await loaded();
    expect(ids(fake.resolved("global_widget"))).not.toContain(VT_SUMMARY);
    fake.uninstall();
    vi.resetModules();
    host = hostWithNatives();
    expect(ids(host.resolved("global_widget"))).toEqual(["core.widget.central_mode", VT_SUMMARY, VT_BOILER, VT_POWER]);
  });

  it("Smart Boiler's tiles keep their places beside the old tile too", async () => {
    host = hostWithNatives(["vtherm_smart_boiler"]);
    host.registerPlugin(SMART_BOILER);
    expect(ids(host.resolved("global_widget"))).toEqual([
      "vtherm_smart_boiler.widget.alarms",
      "core.widget.central_mode",
      VT_SUMMARY,
      VT_BOILER,
      VT_POWER,
      "vtherm_smart_boiler.widget.boiler_now",
      "vtherm_smart_boiler.widget.last_24h",
    ]);
  });
});

describe("what the dashboard says of the placement", () => {
  it("nothing, once the plugin is known to load after the dashboard's own plugin whose tiles it takes", async () => {
    const { module } = await loaded();
    const other = hostWithNatives();
    other.uninstall();
    const issues = other.registerPlugin(module.definition, { load_after: ["core", "core_central_boiler"] });
    expect(issues).toEqual([]);
    expect(other.issues()).toEqual([]);
  });

  it("a declaration without `core` is still warned about: the summary's tile is core's (plan D.7)", async () => {
    const { module } = await loaded();
    const other = hostWithNatives();
    other.uninstall();
    const issues = other.registerPlugin(module.definition, { load_after: ["core_central_boiler"] });
    expect(issues.filter((issue) => issue.level === "error")).toEqual([]);
    expect(issues.length).toBeGreaterThan(0);
    expect(issues.every((issue) => issue.code === "undeclared_dependency")).toBe(true);
    expect(JSON.stringify(issues)).toContain("core.widget.summary");
  });

  it("a declaration without `core_central_boiler` is still warned about for its tiles", async () => {
    const { module } = await loaded();
    const other = hostWithNatives();
    other.uninstall();
    const issues = other.registerPlugin(module.definition, { load_after: ["core"] });
    expect(issues.length).toBeGreaterThan(0);
    expect(issues.every((issue) => issue.code === "undeclared_dependency")).toBe(true);
    expect(JSON.stringify(issues)).not.toContain("core.widget.summary");
  });

  it("records what the dashboard says when nothing is declared, and refuses nothing", async () => {
    const { module } = await loaded();
    const other = hostWithNatives();
    other.uninstall();
    const issues = other.registerPlugin(module.definition);
    // The SDK's engine warns (`undeclared_dependency`) when a plugin that replaces or removes another's
    // tile does not declare `load_after` for it: that is for the Python side to settle (plan H §15.1,
    // coder B), so only a refusal or a missing target would be a fault of the widgets' definition.
    expect(issues.filter((issue) => issue.level === "error")).toEqual([]);
    expect(issues.filter((issue) => issue.code === "target_missing")).toEqual([]);
    expect(issues.every((issue) => issue.code === "undeclared_dependency")).toBe(true);
  });
});

describe("the translations", () => {
  it("Polish is complete and has no key English lacks", async () => {
    const { module } = await loaded();
    await assertCompleteTranslations(module.definition.translations, ["pl"]);
  });

  it("every key a contribution names is in the catalog", async () => {
    const { module } = await loaded();
    expect(module.definition.translations.english["dashboard.house.title"]).toBe("Fine-Grained Demand: what the zones ask");
    expect(module.definition.translations.english["dashboard.zone.title"]).toBe("Fine-Grained Demand: does this zone ask for heat?");
    expect(module.definition.translations.resolve("pl", "dashboard.house.title")).toBe("Fine-Grained Demand: o co proszą strefy");
    expect(module.definition.translations.resolve("pl", "dashboard.zone.title")).toBe("Fine-Grained Demand: czy ta strefa prosi o ciepło?");
    expect(module.definition.translations.english["dashboard.tile.title"]).toBe("Zones");
    expect(module.definition.translations.resolve("pl", "dashboard.tile.title")).toBe("Strefy");
  });

  it("the tile's Polish plural forms are all there, one to many, and none is the English text", async () => {
    const { module } = await loaded();
    for (const form of ["one", "few", "many", "other"]) {
      const key = `dashboard.tile.thermostats.${form}`;
      expect(module.definition.translations.resolve("pl", key, { count: 5 }), key).not.toBe(key);
      expect(module.definition.translations.resolve("pl", key, { count: 5 }), key).not.toBe(
        module.definition.translations.resolve("en", key, { count: 5 }),
      );
    }
  });

  it("every one of the seven alerts has a text in both languages", async () => {
    const { module } = await loaded();
    for (const id of ["safety_detected", "heating_failure", "cooling_failure", "underlying_unavailable", "overpowering_detected", "not_ready", "inhibition"]) {
      const key = `dashboard.tile.alert.${id}`;
      expect(module.definition.translations.english[key], key).toBeTypeOf("string");
      expect(module.definition.translations.resolve("pl", key), key).not.toBe(key);
    }
  });
});
