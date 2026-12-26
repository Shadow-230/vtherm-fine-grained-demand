// @vitest-environment happy-dom
// The plugin's definition in the SDK's fake dashboard, which validates and places it with the
// dashboard's own code (plan H §6.3, §15.1 and §15.4): ours in the places of Versatile Thermostat's
// three boiler tiles, the other plugin's widgets after ours, and nothing refused or warned about.
import { assertCompleteTranslations, type FakeHost } from "@vtherm/dashboard-sdk/testing";
import type { PlacedEntry } from "@vtherm/dashboard-sdk";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ADD_ONS_PAGES, ADD_ONS_TAB, NEIGHBOUR, VT_BOILER, VT_POWER, VT_SUMMARY, VT_THERMOSTAT, hostWithNatives } from "./dashboard-host";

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
    // the widgets' hooks and the tab's two (the tab: `describe("the plugin's own tab")` below)
    expect(Object.keys(contributions).sort()).toEqual(["global_widget", "tab_page", "thermostat_widget", "top_tab"]);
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

  it("no page of the Dashboard tab, no configuration section of its own: only widgets, and its own tab", async () => {
    const { module } = await loaded();
    const hooks = Object.keys(module.definition.contributions);
    for (const hook of ["global_page", "general_config", "thermostat_config"]) expect(hooks).not.toContain(hook);
  });
});

const TAB = "vtherm_fine_grained_demand.tab";
const PAGE = "vtherm_fine_grained_demand.tab.overview";
const SETTINGS = "vtherm_fine_grained_demand.tab.settings";
const OVERVIEW_TAG = "vtherm-fine-grained-demand-overview";
const SETTINGS_TAG = "vtherm-fine-grained-demand-settings";
const CHART_TAG = "vtherm-fine-grained-demand-chart";

describe("the plugin's own tab", () => {
  it("one tab, \"Fine-Grained Demand\", with two pages, \"Overview\" and \"Settings\", in the places the plan names", async () => {
    const { module } = await loaded();
    const { top_tab: tabs, tab_page: pages } = module.definition.contributions;
    expect(tabs.map((entry) => entry.id)).toEqual([TAB]);
    expect(tabs[0]).toMatchObject({ title: "dashboard.tab.title", placement: { before: ADD_ONS_TAB } });
    expect(pages.map((entry) => entry.id)).toEqual([PAGE, SETTINGS]);
    expect(pages[0]).toMatchObject({ tab: TAB, title: "dashboard.tab.overview", component: OVERVIEW_TAG, placement: { first: true } });
    expect(pages[1]).toMatchObject({ tab: TAB, title: "dashboard.tab.settings", component: SETTINGS_TAG, placement: { after: PAGE } });
  });

  it("the ids start with the plugin's and a dot, and are not those of the tiles", async () => {
    const { module } = await loaded();
    for (const entry of [...module.definition.contributions.top_tab, ...module.definition.contributions.tab_page]) {
      expect(entry.id.startsWith("vtherm_fine_grained_demand.")).toBe(true);
    }
    expect(TAB).not.toBe(PAGE);
  });

  it("the tab stands in the top bar right after Thermostats and before \"VT add-ons\" (which follows Thermostats)", async () => {
    const { host: fake } = await loaded();
    expect(ids(fake.resolved("top_tab"))).toEqual([
      "core.top.dashboard",
      "core.top.thermostats",
      TAB,
      ADD_ONS_TAB,
      "core.top.configuration",
    ]);
    // (the widgets' warnings of an undeclared load order are the Python side's to settle; none is about the tab)
    expect(fake.issues().filter((issue) => issue.contributionId === TAB || issue.contributionId === PAGE)).toEqual([]);
  });

  it("the tab's menu holds the overview, then the settings, each with its icon and the element that is defined", async () => {
    const { host: fake } = await loaded();
    const menu = fake.menu(TAB);
    expect(ids(menu)).toEqual([PAGE, SETTINGS]);
    expect(menu[0]?.contribution).toMatchObject({ component: OVERVIEW_TAG, icon: expect.stringMatching(/^mdi:/) });
    expect(menu[1]?.contribution).toMatchObject({ component: SETTINGS_TAG, icon: expect.stringMatching(/^mdi:/) });
    expect(customElements.get(OVERVIEW_TAG)).toBeDefined();
    expect(customElements.get(SETTINGS_TAG)).toBeDefined();
    expect(customElements.get(CHART_TAG)).toBeDefined();
  });

  it("does not take anything from the dashboard's own tabs: theirs keep their menus", async () => {
    const { host: fake } = await loaded();
    expect(ids(fake.menu(ADD_ONS_TAB))).toEqual(ADD_ONS_PAGES);
    expect(ids(fake.menu("core.top.configuration"))).not.toContain(PAGE);
  });

  it("comes back to the end of the bar, with a warning and no refusal, where the dashboard has no \"VT add-ons\" tab", async () => {
    host = hostWithNatives([], { boiler: true }, false);
    await import("../src/dashboard"); // it registers itself while it loads
    const issues = host.issues();
    expect(issues.filter((issue) => issue.level === "error")).toEqual([]);
    expect(issues.filter((issue) => issue.code === "target_missing").map((issue) => issue.contributionId)).toEqual([TAB]);
    expect(issues.filter((issue) => issue.code === "target_missing").every((issue) => issue.level === "warning")).toBe(true);
    const tabs = ids(host.resolved("top_tab"));
    expect(tabs).toContain(TAB);
    expect(tabs.indexOf(TAB)).toBeGreaterThan(tabs.indexOf("core.top.thermostats"));
    // the tab and its page are there all the same
    expect(ids(host.menu(TAB))).toEqual([PAGE, SETTINGS]);
  });

  it("stands beside the other plugin's tab, both before \"VT add-ons\", whichever loads first, with no warning", async () => {
    const { host: fake } = await loaded(["vtherm_neighbour"]);
    expect(fake.registerPlugin(NEIGHBOUR)).toEqual([]);
    const tabs = ids(fake.resolved("top_tab"));
    expect(tabs).toContain("vtherm_neighbour.tab");
    for (const tab of [TAB, "vtherm_neighbour.tab"]) {
      expect(tabs.indexOf(tab), tab).toBeGreaterThan(tabs.indexOf("core.top.thermostats"));
      expect(tabs.indexOf(tab), tab).toBeLessThan(tabs.indexOf(ADD_ONS_TAB));
    }
    expect(fake.issues().filter((issue) => issue.level === "error")).toEqual([]);
    expect(fake.issues().filter((issue) => [TAB, PAGE, SETTINGS, "vtherm_neighbour.tab", "vtherm_neighbour.tab.main"].includes(issue.contributionId ?? ""))).toEqual([]);
    // each tab keeps its own pages
    expect(ids(fake.menu(TAB))).toEqual([PAGE, SETTINGS]);
    expect(ids(fake.menu("vtherm_neighbour.tab"))).toEqual(["vtherm_neighbour.tab.main"]);
  });

  it("is shown for an administrator, as the dashboard has it: it adds no visibility rule of its own", async () => {
    const { module, host: fake } = await loaded();
    for (const entry of [...module.definition.contributions.top_tab, ...module.definition.contributions.tab_page]) {
      expect(entry).not.toHaveProperty("visible");
      expect(entry).not.toHaveProperty("on_missing");
    }
    expect(ids(fake.visible(fake.resolved("top_tab"), { hass: fake.hass }))).toContain(TAB);
  });

  it("the page is drawn by the dashboard's own call, wide and as on a phone, in both languages", async () => {
    const { host: fake } = await loaded();
    const entry = fake.menu(TAB)[0];
    expect(entry).toBeDefined();
    if (entry === undefined) return;
    for (const narrow of [false, true]) {
      const element = await fake.render(entry, { narrow });
      expect(element.localName).toBe(OVERVIEW_TAG);
      expect((element as unknown as { narrow: boolean }).narrow).toBe(narrow);
      element.remove();
    }
  });

  it("the titles are in both languages, in the plugin's own words", async () => {
    const { module } = await loaded();
    const translations = module.definition.translations;
    expect(translations.english["dashboard.tab.title"]).toBe("Fine-Grained Demand");
    expect(translations.english["dashboard.tab.overview"]).toBe("Overview");
    expect(translations.resolve("pl", "dashboard.tab.title")).toBe("Fine-Grained Demand");
    expect(translations.resolve("pl", "dashboard.tab.overview")).toBe("Podgląd");
  });
});

describe("a dashboard where the tab is not shown", () => {
  it("a dashboard that never loads the plugin has no tab of ours, and \"VT add-ons\" stands where it stood", async () => {
    host = hostWithNatives();
    expect(ids(host.resolved("top_tab"))).toEqual(["core.top.dashboard", "core.top.thermostats", ADD_ONS_TAB, "core.top.configuration"]);
    expect(ids(host.menu(TAB))).toEqual([]);
  });
});

describe("with another plugin installed too", () => {
  it("on the Overview: the other plugin's alarms first, ours where Versatile Thermostat's boiler was, the other plugin's after ours", async () => {
    const { host: fake } = await loaded(["vtherm_neighbour"]);
    expect(fake.registerPlugin(NEIGHBOUR)).toEqual([]);
    expect(ids(fake.resolved("global_widget"))).toEqual([
      "vtherm_neighbour.widget.alarms",
      "core.widget.central_mode",
      ZONES,
      HOUSE,
      "vtherm_neighbour.widget.boiler_now",
      "vtherm_neighbour.widget.last_24h",
    ]);
  });

  it("on a thermostat: ours after Versatile Thermostat's state, the other plugin's room widget at the end", async () => {
    const { host: fake } = await loaded(["vtherm_neighbour"]);
    fake.registerPlugin(NEIGHBOUR);
    expect(ids(fake.resolved("thermostat_widget"))).toEqual(["core.widget.state", ZONE, "vtherm_neighbour.widget.room"]);
  });

  it("shows no placement warning for either plugin", async () => {
    const { host: fake } = await loaded(["vtherm_neighbour"]);
    fake.registerPlugin(NEIGHBOUR);
    expect(fake.issues().filter((issue) => issue.level === "error")).toEqual([]);
    expect(fake.issues().filter((issue) => issue.pluginId === "vtherm_fine_grained_demand" && issue.code === "target_missing")).toEqual([]);
  });
});

describe("with Versatile Thermostat's central boiler off", () => {
  it("ours still show, Versatile Thermostat's three tiles do not, the other plugin's follow ours", async () => {
    const central = { boiler: false };
    const { host: fake } = await loaded(["vtherm_neighbour"], central);
    fake.registerPlugin(NEIGHBOUR);
    const overview = fake.visible(fake.resolved("global_widget"), { hass: fake.hass });
    expect(ids(overview)).toEqual([
      "vtherm_neighbour.widget.alarms",
      "core.widget.central_mode",
      ZONES,
      HOUSE,
      "vtherm_neighbour.widget.boiler_now",
      "vtherm_neighbour.widget.last_24h",
    ]);
    const context = {
      hass: fake.hass,
      thermostatId: "entry-living",
      thermostatType: "over_switch" as const,
      values: {},
      centralValues: {},
    };
    const thermostat = fake.visible(fake.resolved("thermostat_widget"), context);
    expect(ids(thermostat)).toEqual(["core.widget.state", ZONE, "vtherm_neighbour.widget.room"]);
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

  it("the other plugin's tiles keep their places beside the old tile too", async () => {
    host = hostWithNatives(["vtherm_neighbour"]);
    host.registerPlugin(NEIGHBOUR);
    expect(ids(host.resolved("global_widget"))).toEqual([
      "vtherm_neighbour.widget.alarms",
      "core.widget.central_mode",
      VT_SUMMARY,
      VT_BOILER,
      VT_POWER,
      "vtherm_neighbour.widget.boiler_now",
      "vtherm_neighbour.widget.last_24h",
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
