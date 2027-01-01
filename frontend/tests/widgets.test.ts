// @vitest-environment happy-dom
// Both widgets mounted as the VTherm Dashboard 0.5.2 mounts them (plan H §6.3 and §8): `Object.assign(element, props)` with the host's whole props, `language` included, before the
// element is connected and again at each change. Then what the user reads, in each language, with a
// zone's name drawn as text only.
import type { CentralContext, Hass } from "@vtherm/dashboard-sdk";
import { createFakeHass, type FakeHass, type FakeHost } from "@vtherm/dashboard-sdk/testing";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { translations } from "../src/texts";
import { hostWithNatives } from "./dashboard-host";
import { answerOf, type Answer, type SampleName } from "./samples";
import { filledRecord } from "./history-support";

const HOUSE_TAG = "vtherm-zone-boiler-demand-house";
const ZONE_TAG = "vtherm-zone-boiler-demand-zone";
const COMMAND = "vtherm_zone_boiler_demand/dashboard";

let host: FakeHost;

beforeAll(async () => {
  host = hostWithNatives();
  await import("../src/dashboard");
});

const mounted: HTMLElement[] = [];

afterEach(() => {
  for (const element of mounted.splice(0)) element.remove();
  vi.useRealTimers();
});

/** What the host hands every widget beside the SDK's own props. */
interface HostExtras {
  language: string;
}

type Props = Record<string, unknown> & HostExtras;

/** The plugin answering what the widgets ask; anything else refused, as Home Assistant does. */
function pluginAnswering(answer: () => unknown): { hass: FakeHass; asked: () => number } {
  const hass = createFakeHass();
  let asked = 0;
  hass.setWebSocketHandler((message) => {
    if (message["type"] !== COMMAND) throw { code: "unknown_command", message: String(message["type"]) };
    asked += 1;
    return answer();
  });
  return { hass, asked: () => asked };
}

function whole(name: SampleName, patch: Answer = {}): () => unknown {
  return () => answerOf(name, patch);
}

async function settle(element: HTMLElement): Promise<void> {
  for (let i = 0; i < 30; i += 1) await Promise.resolve();
  await (element as HTMLElement & { updateComplete?: Promise<unknown> }).updateComplete;
  for (let i = 0; i < 30; i += 1) await Promise.resolve();
}

/** The text the element draws, collapsed to single spaces. */
function drawn(element: HTMLElement): string {
  return (element.shadowRoot?.textContent ?? "").replace(/\s+/g, " ").trim();
}

/** A widget as the dashboard shows it: the props are assigned, then the element is connected. */
async function show(tag: string, props: Props): Promise<HTMLElement> {
  const element = document.createElement(tag);
  Object.assign(element, props);
  document.body.append(element);
  mounted.push(element);
  await settle(element);
  return element;
}

const CENTRAL: CentralContext = { entryId: "central-entry", values: {} };

/** Home Assistant in the language the props name: the widgets follow the profile's. */
function speaking(hass: Hass, language: string | undefined): Hass {
  if (language !== undefined && hass.language !== language) (hass as FakeHass).setLanguage(language);
  return hass;
}

function houseProps(hass: Hass, extra: Partial<Props> = {}): Props {
  return { hass: speaking(hass, extra.language), narrow: false, language: "en", central: CENTRAL, ...extra };
}

function zoneProps(hass: Hass, thermostatId: string, extra: Partial<Props> = {}): Props {
  return { hass: speaking(hass, extra.language), narrow: false, language: "en", thermostatId, ...extra };
}

describe("both widgets take the host's whole props, twice, and draw", () => {
  it.each([
    [HOUSE_TAG, (hass: Hass, round: 0 | 1) => houseProps(hass, { language: round === 0 ? "en" : "pl", narrow: round === 1 })],
    [ZONE_TAG, (hass: Hass, round: 0 | 1) => zoneProps(hass, round === 0 ? "entry-living" : "entry-bedroom", { language: round === 0 ? "en" : "pl", narrow: round === 1 })],
  ])("%s", async (tag, propsOf) => {
    expect(customElements.get(tag)).toBeDefined();
    const { hass } = pluginAnswering(whole("heat-together"));
    const element = document.createElement(tag);
    expect(() => Object.assign(element, propsOf(hass, 0))).not.toThrow();
    document.body.append(element);
    mounted.push(element);
    await settle(element);
    expect(drawn(element)).not.toBe("");
    expect(drawn(element)).toMatch(/Zone Boiler Demand: (what the zones ask|does this zone ask for heat\?)/);
    expect(() => Object.assign(element, propsOf(createFakeHass({ language: "pl" }), 1))).not.toThrow();
    await settle(element);
    expect(drawn(element)).toMatch(/Zone Boiler Demand: (o co proszą strefy|czy ta strefa prosi o ciepło\?)/);
  });

  it.each([HOUSE_TAG, ZONE_TAG])("%s: `language` is an ordinary writable property", async (tag) => {
    const { hass } = pluginAnswering(whole("heat-together"));
    const element = await show(tag, { hass, narrow: false, language: "en", thermostatId: "entry-living", central: CENTRAL });
    const descriptor = Object.getOwnPropertyDescriptor(element, "language") ?? Object.getOwnPropertyDescriptor(Object.getPrototypeOf(element), "language");
    expect(descriptor === undefined || descriptor.set !== undefined || descriptor.writable === true).toBe(true);
    expect(() => {
      (element as unknown as { language: string }).language = "pl";
      (element as unknown as { language: string }).language = "en";
    }).not.toThrow();
    expect((element as unknown as { language: string }).language).toBe("en");
  });

  it("the fake host renders both as it renders the dashboard's own widgets", async () => {
    const { hass } = pluginAnswering(whole("heat-together"));
    const house = host.resolved("global_widget").find((entry) => entry.id.endsWith(".widget.house"));
    const zone = host.resolved("thermostat_widget").find((entry) => entry.id.endsWith(".widget.zone"));
    expect(house).toBeDefined();
    expect(zone).toBeDefined();
    if (house === undefined || zone === undefined) return;
    const first = await host.render<"global_widget">(house, { hass, central: CENTRAL, ...({ language: "en" } as object) });
    const second = await host.render<"thermostat_widget">(zone, { hass, thermostatId: "entry-living", ...({ language: "en" } as object) });
    mounted.push(first, second);
    await settle(first);
    await settle(second);
    expect(drawn(first)).toContain("Heat needed");
    expect(drawn(second)).toContain("Calls the boiler");
  });
});

describe("the house widget", () => {
  it.each([
    ["en", "Need heat, but their radiator heads (or other heating devices) are switched off: Kitchen", "Need heat, but are closed"],
    ["pl", "Potrzebują ciepła, ale ich głowice (lub inne urządzenia grzewcze) są wyłączone: Kitchen", "Potrzebują ciepła, ale są zamknięte"],
  ] as const)("names the zones whose radiator heads are switched off in a line of their own (%s)", async (language, line, closed) => {
    const zones = (answerOf("heat-together")["zones"] as Answer[]).map((one) => (one["role"] === "closed" ? { ...one, role: "head_off" } : one));
    const { hass } = pluginAnswering(whole("heat-together", { zones }));
    const text = drawn(await show(HOUSE_TAG, houseProps(hass, { language })));
    expect(text).toContain(line);
    expect(text).not.toContain(closed);
  });

  it("asks the plugin once when it is shown, with the command and nothing else, and draws the answer (English)", async () => {
    const { hass, asked } = pluginAnswering(whole("heat-together"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(asked()).toBe(1);
    const text = drawn(element);
    expect(text).toContain("Zone Boiler Demand: what the zones ask");
    expect(text).toContain("Heat needed");
    expect(text).toContain(translations.resolve("en", "entity.binary_sensor.heat_call.state_attributes.reason.state.together"));
    expect(text).toContain("Zones that count: 3 of 5: Bedroom (240 W), Living room (1.2 °C missing), Hallway (0.4 °C missing)");
    expect(text).toContain("Need heat, but are closed: Kitchen");
    expect(text).toContain("Cannot be read: Study");
    // how near the start is belongs to the gauges; that all is as it should be needs no words
    expect([...(element.shadowRoot?.querySelectorAll("svg.gauge") ?? [])].map((one) => one.getAttribute("aria-label"))).toEqual([
      "By power: 240\u00a0W; starts at 800\u00a0W together, stops under 750\u00a0W",
      "By temperature: enough to start the boiler",
    ]);
    expect(text).not.toContain("follows this plugin");
  });

  it("over the gauges: how near the start is, and once the boiler has run how long the call goes on", async () => {
    const heading = async (ran: boolean) => {
      const house = { shortage_fill: 1, asked_w: 780, threshold_w: 800, hysteresis_w: 50, end_w: ran ? 750 : null, ran };
      const element = await show(HOUSE_TAG, houseProps(pluginAnswering(whole("heat-together", { house })).hass));
      return element.shadowRoot?.querySelector(".gauges")?.parentElement?.querySelector("h4")?.textContent;
    };
    expect([await heading(false), await heading(true)]).toEqual(["How near the boiler is to starting", "How long the call goes on"]);
  });

  it("draws the answer in Polish", async () => {
    const { hass } = pluginAnswering(whole("heat-together"));
    const element = await show(HOUSE_TAG, houseProps(hass, { language: "pl" }));
    const text = drawn(element);
    expect(text).toContain("Zone Boiler Demand: o co proszą strefy");
    expect(text).toContain("Ciepło potrzebne");
    expect(text).toContain("Strefy, które się liczą: 3 z 5: Bedroom (240 W), Living room (brakuje 1,2 °C), Hallway (brakuje 0,4 °C)");
    expect(text).toContain("Potrzebują ciepła, ale są zamknięte: Kitchen");
    expect(text).toContain("Nie da się odczytać: Study");
    expect(text).not.toMatch(/Heat needed|Zones that count/);
  });

  it.each([HOUSE_TAG, ZONE_TAG])("%s: Home Assistant's profile wins over the language the dashboard hands", async (tag) => {
    // The dashboard 0.5.2 has no Polish and hands "en" to a Polish user.
    const { hass } = pluginAnswering(whole("heat-together"));
    hass.setLanguage("pl");
    const element = await show(tag, { hass, narrow: false, language: "en", thermostatId: "entry-living", central: CENTRAL });
    expect(drawn(element)).toContain(tag === HOUSE_TAG ? "Ciepło potrzebne" : "Woła kocioł");
  });

  it("takes the language of Home Assistant's profile when the host gives none", async () => {
    const hass = createFakeHass({ language: "pl" });
    hass.setWebSocketHandler(() => answerOf("heat-together"));
    const element = await show(HOUSE_TAG, { hass, narrow: false, central: CENTRAL } as unknown as Props);
    expect(drawn(element)).toContain("Ciepło potrzebne");
  });

  it("the repairs on top, each a link to the Repairs page", async () => {
    const { hass } = pluginAnswering(whole("heat-together"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    const links = [...(element.shadowRoot?.querySelectorAll("a.repair") ?? [])];
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["/config/repairs", "/config/repairs"]);
    expect(links.map((link) => link.textContent?.trim())).toEqual([
      "Versatile Thermostat's thresholds are both off",
      "Zone Study: its data are too old or unknown",
    ]);
    const first = element.shadowRoot?.querySelector("h3")?.nextElementSibling;
    expect(first?.querySelector("a")).not.toBeNull();
  });

  it("draws no repair link when there is no repair", async () => {
    const { hass } = pluginAnswering(whole("heat-empty-title"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(element.shadowRoot?.querySelectorAll("a.repair")).toHaveLength(0);
  });

  it("leads to the plugin's own page, at the dashboard's route for it", async () => {
    const { TAB_ID, PAGES } = await import("../src/tab");
    const { hass } = pluginAnswering(whole("heat-together"));
    const element = await show(HOUSE_TAG, houseProps(hass, { language: "pl" }));
    const more = element.shadowRoot?.querySelector("a.more");
    expect(more?.getAttribute("href")).toBe(`/vtherm/${TAB_ID}/${TAB_ID}.${PAGES[0].name}`);
    expect(more?.textContent).toBe("Więcej na stronie „Podgląd”");
  });

  it("the small chart of the last hours: how near the start was, the call and the axis, with nothing to choose", async () => {
    const hass = createFakeHass();
    hass.setWebSocketHandler((message) => (message["type"] === COMMAND ? answerOf("heat-together") : filledRecord()));
    const element = await show(HOUSE_TAG, houseProps(hass));
    const chart = element.shadowRoot?.querySelector<HTMLElement>("vtherm-zone-boiler-demand-chart");
    await settle(chart as HTMLElement);
    const root = chart?.shadowRoot as ShadowRoot;
    expect(root.querySelectorAll("svg")).toHaveLength(3);
    expect(root.querySelectorAll("button, [role=slider], .legend, .readout, .hint")).toHaveLength(0);
    expect(root.querySelector(".start-text")?.textContent).toBe("the boiler starts");
    expect(root.querySelectorAll(".row-label")).toHaveLength(1);
  });

  it("the small chart speaks of no rows of zones, which it does not have", async () => {
    const hass = createFakeHass();
    hass.setWebSocketHandler((message) => (message["type"] === COMMAND ? answerOf("heat-together") : filledRecord()));
    const element = await show(HOUSE_TAG, houseProps(hass));
    const chart = element.shadowRoot?.querySelector<HTMLElement>("vtherm-zone-boiler-demand-chart") as HTMLElement;
    await settle(chart);
    expect(chart.shadowRoot?.querySelector("svg")?.getAttribute("aria-label")).toBe(
      "How near the open zones were to starting the boiler over the last hours.",
    );
  });

  it("without the record, or without the plugin's answer, there is no chart; the rest stays", async () => {
    const { hass } = pluginAnswering(whole("heat-together"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(element.shadowRoot?.querySelector("vtherm-zone-boiler-demand-chart")).toBeNull();
    expect(element.shadowRoot?.querySelector("svg.gauge")).not.toBeNull();
    const silent = createFakeHass();
    silent.setWebSocketHandler((message) => {
      if (message["type"] === COMMAND) throw { code: "not_running" };
      return filledRecord();
    });
    const off = await show(HOUSE_TAG, houseProps(silent));
    expect(off.shadowRoot?.querySelector("vtherm-zone-boiler-demand-chart, svg.gauge, a.more")).toBeNull();
    expect(drawn(off)).toContain("The plugin is not running");
  });

  it("where it is not known what the zones ask for there is no gauge", async () => {
    const { hass } = pluginAnswering(whole("defer-active-full-zone"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(element.shadowRoot?.querySelector("svg.gauge")).toBeNull();
  });

  it("every state has an icon and words", async () => {
    for (const name of ["heat-together", "idle-nothing", "idle-below-limit", "defer-failed", "heat-failed"] as const) {
      const { hass } = pluginAnswering(whole(name));
      const element = await show(HOUSE_TAG, houseProps(hass));
      const lines = [...(element.shadowRoot?.querySelectorAll(".line") ?? [])];
      expect(lines.length).toBeGreaterThan(0);
      for (const line of lines) {
        expect(line.querySelector("svg"), name).not.toBeNull();
        expect(line.querySelector(".text")?.textContent?.trim(), name).not.toBe("");
      }
    }
  });

  it("a check that failed: the last answer, and the zones not checked now", async () => {
    const { hass } = pluginAnswering(whole("heat-failed"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    const text = drawn(element);
    expect(text).toContain("Heat needed");
    expect(text).toContain("The last answer; the newest check failed");
    expect(text).toContain("Zones not checked now");
    expect(text).not.toContain("Zones that count");
  });

  it("the plugin not running: says so, and still tells what Versatile Thermostat's boiler says", async () => {
    const hass = createFakeHass();
    hass.setWebSocketHandler(() => {
      throw { code: "unknown_command", message: "Unknown command." };
    });
    hass.setDevice({ id: "dev-central", identifiers: [["versatile_thermostat", "central-entry"]] });
    hass.setEntity({ entity_id: "binary_sensor.boiler", device_id: "dev-central", translation_key: "central_boiler_state" });
    hass.setState("binary_sensor.boiler", "on", {});
    const element = await show(HOUSE_TAG, houseProps(hass));
    const text = drawn(element);
    expect(text).toContain("The plugin is not running");
    expect(text).toContain("The boiler is on");
    expect(text).toContain("Versatile Thermostat's own thresholds decide now");
    expect(text).not.toContain("Heat needed");
  });

  it("cannot be read: says so and keeps trying, claiming nothing about heat", async () => {
    const hass = createFakeHass();
    hass.setWebSocketHandler(() => {
      throw new Error("connection lost");
    });
    const element = await show(HOUSE_TAG, houseProps(hass));
    const text = drawn(element);
    expect(text).toContain("Cannot be read now; trying again");
    expect(text).not.toMatch(/Heat needed|No heat needed/);
  });

  it("an answer that is not whole is not drawn", async () => {
    const answer = answerOf("heat-together");
    delete answer["house"];
    const hass = createFakeHass();
    hass.setWebSocketHandler(() => answer);
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(drawn(element)).toContain("Cannot be read now; trying again");
    expect(drawn(element)).not.toContain("Heat needed");
  });

  it("a zone that may not call alone stays listed, and the boiler is not called", async () => {
    const rows = answerOf("idle-below-limit")["zones"] as Record<string, unknown>[];
    rows.forEach((row) => Object.assign(row, { may_call: false, ...(row["way"] === "percent" ? { asked_w: 0 } : { fill: 0 }) }));
    const { hass } = pluginAnswering(whole("idle-below-limit", { zones: rows }));
    const text = drawn(await show(HOUSE_TAG, houseProps(hass)));
    expect(text).toContain("The boiler is not called");
    expect(text).toContain("May not call the boiler alone, and count towards a start for no more than the others together: Bedroom, Hallway");
    expect(text).not.toContain("No heat needed");
    expect(drawn(await show(HOUSE_TAG, houseProps(hass, { language: "pl" })))).toContain("Nie mogą same wołać kotła, a do startu liczą się najwyżej za tyle, co pozostałe razem: Bedroom, Hallway");
  });

  it("shows no heat claim before the first answer", async () => {
    const hass = createFakeHass();
    hass.setWebSocketHandler(() => new Promise(() => undefined));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(drawn(element)).not.toMatch(/Heat needed|No heat needed|asks for heat/);
  });

  it("draws and asks nothing at a change of Home Assistant's state alone", async () => {
    const { hass, asked } = pluginAnswering(whole("heat-together"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    const before = drawn(element);
    for (let i = 0; i < 5; i += 1) {
      const next = createFakeHass();
      next.setWebSocketHandler(() => answerOf("idle-nothing"));
      (element as unknown as { hass: Hass }).hass = next;
    }
    await settle(element);
    expect(asked()).toBe(1);
    expect(drawn(element)).toBe(before);
  });

  it("draws again, asking nothing, when what Versatile Thermostat says of its boiler changes", async () => {
    const hass = createFakeHass();
    let asked = 0;
    hass.setWebSocketHandler((message) => {
      if (message["type"] !== COMMAND) throw { code: "unknown_command" };
      asked += 1;
      return answerOf("heat-together");
    });
    hass.setDevice({ id: "dev-central", identifiers: [["versatile_thermostat", "central-entry"]] });
    hass.setEntity({ entity_id: "binary_sensor.boiler", device_id: "dev-central", translation_key: "central_boiler_state" });
    hass.setState("binary_sensor.boiler", "off", {});
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(drawn(element)).toContain("The boiler is off");
    hass.setState("binary_sensor.boiler", "on", {});
    (element as unknown as { hass: Hass }).hass = hass;
    await settle(element);
    expect(drawn(element)).toContain("The boiler is on");
    expect(drawn(element)).not.toContain("The boiler is off");
    expect(asked).toBe(1);
  });

  it("draws again when the language changes, asking nothing", async () => {
    const { hass, asked } = pluginAnswering(whole("heat-together"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(drawn(element)).toContain("Heat needed");
    Object.assign(element, houseProps(hass, { language: "pl" }));
    await settle(element);
    expect(drawn(element)).toContain("Ciepło potrzebne");
    expect(asked()).toBe(1);
  });

  it("without Versatile Thermostat's central context it still draws the plugin's own answer", async () => {
    const { hass } = pluginAnswering(whole("heat-together"));
    const element = await show(HOUSE_TAG, { hass, narrow: false, language: "en" });
    expect(drawn(element)).toContain("Heat needed");
    expect(drawn(element)).toContain("The boiler's state is not known");
  });
});

describe("the zone widget", () => {
  it("asks the plugin once and draws this zone's role, figures and limits (English)", async () => {
    const { hass, asked } = pluginAnswering(whole("heat-together"));
    const element = await show(ZONE_TAG, zoneProps(hass, "entry-living"));
    expect(asked()).toBe(1);
    const text = drawn(element);
    expect(text).toContain("Zone Boiler Demand: does this zone ask for heat?");
    expect(text).toContain("Calls the boiler");
    expect(text).toContain("1.2 °C below its setpoint");
    expect(text).toContain("Starts the boiler by itself from 1 °C below its setpoint");
    expect(text).not.toContain("The plugin does not decide about the boiler now");
  });

  it("a zone by power once the boiler has run: what it asks for, and until when it holds the call", async () => {
    const rows = answerOf("heat-together")["zones"] as Record<string, unknown>[];
    Object.assign(rows[1] as object, { member: "joined", holds: true, end_w: 550 });
    const { hass } = pluginAnswering(whole("heat-together", { zones: rows, house: { shortage_fill: 0.4, asked_w: 240, threshold_w: 800, hysteresis_w: 50, end_w: 750, ran: true } }));
    const text = drawn(await show(ZONE_TAG, zoneProps(hass, "entry-bedroom")));
    expect(text).toContain("Asks for 240 W of 1000 W");
    expect(text).toContain("The zones by power hold the call together until they ask for less than 750 W");
    expect(text).toContain("Holds the call by itself until it asks for less than 550 W");
    // from what it starts the boiler says nothing now
    expect(text).not.toContain("starts");
  });

  it("draws it in Polish", async () => {
    const { hass } = pluginAnswering(whole("heat-together"));
    const element = await show(ZONE_TAG, zoneProps(hass, "entry-living", { language: "pl" }));
    const text = drawn(element);
    expect(text).toContain("Zone Boiler Demand: czy ta strefa prosi o ciepło?");
    expect(text).toContain("Woła kocioł");
    expect(text).toContain("Brakuje 1,2 °C do nastawy");
  });

  it("each thermostat gets its own zone", async () => {
    const { hass } = pluginAnswering(whole("heat-together"));
    const kitchen = await show(ZONE_TAG, zoneProps(hass, "entry-kitchen"));
    const garage = await show(ZONE_TAG, zoneProps(hass, "entry-garage"));
    const nowhere = await show(ZONE_TAG, zoneProps(hass, "entry-nowhere"));
    expect(drawn(kitchen)).toContain("Needs heat, but its valve is closed");
    expect(drawn(garage)).toContain("Versatile Thermostat's central boiler does not count this thermostat");
    expect(drawn(nowhere)).toContain("Not known yet");
  });

  it("follows a change of the thermostat it is given", async () => {
    const { hass } = pluginAnswering(whole("heat-together"));
    const element = await show(ZONE_TAG, zoneProps(hass, "entry-living"));
    expect(drawn(element)).toContain("Calls the boiler");
    Object.assign(element, zoneProps(hass, "entry-garage"));
    await settle(element);
    expect(drawn(element)).toContain("does not count this thermostat");
  });

  it("the plugin not running, and an answer that cannot be read", async () => {
    const off = createFakeHass();
    off.setWebSocketHandler(() => {
      throw { code: "not_running" };
    });
    expect(drawn(await show(ZONE_TAG, zoneProps(off, "entry-living")))).toContain("The plugin is not running");
    const broken = createFakeHass();
    broken.setWebSocketHandler(() => {
      throw new Error("lost");
    });
    const text = drawn(await show(ZONE_TAG, zoneProps(broken, "entry-living")));
    expect(text).toContain("Cannot be read now; trying again");
    expect(text).not.toContain("Calls the boiler");
  });

  it("the grey line when the plugin does not decide about the boiler", async () => {
    const { hass } = pluginAnswering(whole("heat-control-taken"));
    const element = await show(ZONE_TAG, zoneProps(hass, "entry-living"));
    expect(drawn(element)).toContain("The plugin does not decide about the boiler now; see the Overview");
  });

  it("draws and asks nothing at a change of Home Assistant's state alone", async () => {
    const { hass, asked } = pluginAnswering(whole("heat-together"));
    const element = await show(ZONE_TAG, zoneProps(hass, "entry-living"));
    const before = drawn(element);
    for (let i = 0; i < 5; i += 1) (element as unknown as { hass: Hass }).hass = createFakeHass();
    await settle(element);
    expect(asked()).toBe(1);
    expect(drawn(element)).toBe(before);
  });
});

describe("a name is drawn as text, never as HTML", () => {
  const NAME = "<img src=x onerror=alert(1)>";

  function renamed(): () => unknown {
    return () => {
      const answer = answerOf("heat-together");
      const rows = answer["zones"] as Record<string, unknown>[];
      Object.assign(rows[0] as object, { title: NAME });
      Object.assign(rows[3] as object, { title: `<b>${NAME}</b>` });
      Object.assign(rows[4] as object, { title: "<script>alert(1)</script>" });
      answer["issues"] = [{ id: "zone_unreadable_x", key: "zone_stale", placeholders: { zone: NAME } }];
      return answer;
    };
  }

  it("in the house widget: the rows, the lists and the repairs", async () => {
    const { hass } = pluginAnswering(renamed());
    const element = await show(HOUSE_TAG, houseProps(hass));
    const root = element.shadowRoot as ShadowRoot;
    expect(root.querySelector("img")).toBeNull();
    expect(root.querySelector("script")).toBeNull();
    expect(root.querySelector("b")).toBeNull();
    expect(drawn(element)).toContain(NAME);
    expect(drawn(element)).toContain("<script>alert(1)</script>");
    expect(root.querySelector(".counted .names")?.textContent).toContain(NAME);
    expect(root.querySelector("a.repair")?.textContent).toContain(NAME);
  });

  it("an attribute-breaking name stays in the text", async () => {
    const { hass } = pluginAnswering(() => {
      const answer = answerOf("heat-together");
      Object.assign((answer["zones"] as object[])[0] as object, { title: `" onmouseover="alert(1)` });
      return answer;
    });
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(element.shadowRoot?.querySelector("[onmouseover]")).toBeNull();
    expect(drawn(element)).toContain(`" onmouseover="alert(1)`);
  });

  it("in the zone widget nothing of the name is drawn as markup either", async () => {
    const { hass } = pluginAnswering(renamed());
    const element = await show(ZONE_TAG, zoneProps(hass, "entry-living"));
    expect(element.shadowRoot?.querySelector("img")).toBeNull();
    expect(element.shadowRoot?.querySelector("script")).toBeNull();
  });
});

describe("a widget that is removed", () => {
  it("asks nothing any more, and no timer is left", async () => {
    vi.useFakeTimers();
    const { hass, asked } = pluginAnswering(whole("heat-together"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(asked()).toBe(1);
    await vi.advanceTimersByTimeAsync(30_000);
    expect(asked()).toBe(2);
    element.remove();
    mounted.splice(mounted.indexOf(element), 1);
    await vi.advanceTimersByTimeAsync(300_000);
    expect(asked()).toBe(2);
    expect(vi.getTimerCount()).toBe(0);
  });

  it("each widget has a timer of its own, and no more", async () => {
    vi.useFakeTimers();
    const { hass, asked } = pluginAnswering(whole("heat-together"));
    await show(HOUSE_TAG, houseProps(hass));
    await show(ZONE_TAG, zoneProps(hass, "entry-living"));
    await show(ZONE_TAG, zoneProps(hass, "entry-bedroom"));
    expect(asked()).toBe(3);
    await vi.advanceTimersByTimeAsync(30_000);
    expect(asked()).toBe(6);
  });
});

/** The attributes of one of Versatile Thermostat's climate entities. */
function climateAttributes(name: unknown, counted: unknown, active: unknown, sleeping?: unknown): Record<string, unknown> {
  return {
    friendly_name: name,
    configuration: { is_used_by_central_boiler: counted },
    specific_states: { is_device_active: active, ...(sleeping === undefined ? {} : { is_sleeping: sleeping }) },
  };
}

/** Versatile Thermostat's central boiler is there: its device, its entity and a state (plan H §15.8 item 3). */
function withVtBoiler(hass: FakeHass, state = "off", attributes: Record<string, unknown> = {}): FakeHass {
  hass.setDevice({ id: "dev-central", identifiers: [["versatile_thermostat", CENTRAL.entryId]] });
  hass.setEntity({ entity_id: "binary_sensor.boiler", device_id: "dev-central", translation_key: "central_boiler_state" });
  hass.setState("binary_sensor.boiler", state, attributes);
  return hass;
}

/** A plugin answering `name`, with climate entities in the state, and Versatile Thermostat's boiler. */
function houseWithClimates(name: SampleName, patch: Answer, climates: Record<string, Record<string, unknown>>): FakeHass {
  const { hass } = pluginAnswering(whole(name, patch));
  withVtBoiler(hass);
  for (const [entityId, attributes] of Object.entries(climates)) hass.setState(entityId, "heat", attributes);
  return hass;
}

describe("the house widget: who calls when Versatile Thermostat decides", () => {
  const TWO = {
    "climate.b": climateAttributes("Living room", true, true),
    "climate.a": climateAttributes("Bedroom", true, true),
    "climate.c": climateAttributes("Hallway", true, false),
    "climate.d": climateAttributes("Garage", false, true),
    "climate.e": climateAttributes("Study", true, true, true),
  };

  it("names the thermostats that are heating, sorted, where Versatile Thermostat decides (English)", async () => {
    const hass = houseWithClimates("defer-failed", {}, TWO);
    const element = await show(HOUSE_TAG, houseProps(hass));
    const text = drawn(element);
    expect(text).toContain("Versatile Thermostat's own thresholds decide now");
    expect(text).toContain("Heating now: Bedroom, Living room");
    expect(text).not.toMatch(/Hallway|Garage|Study/);
  });

  it("the same in Polish", async () => {
    const hass = houseWithClimates("defer-failed", {}, TWO);
    const text = drawn(await show(HOUSE_TAG, houseProps(hass, { language: "pl" })));
    expect(text).toContain("Teraz grzeją: Bedroom, Living room");
    expect(text).not.toContain("Heating now");
  });

  it("says that no thermostat is heating, when none is", async () => {
    const hass = houseWithClimates("defer-failed", {}, { "climate.c": climateAttributes("Hallway", true, false) });
    expect(drawn(await show(HOUSE_TAG, houseProps(hass)))).toContain("No thermostat is heating now");
    const pl = houseWithClimates("defer-failed", {}, { "climate.c": climateAttributes("Hallway", true, false) });
    expect(drawn(await show(HOUSE_TAG, houseProps(pl, { language: "pl" })))).toContain("Teraz nie grzeje żaden termostat");
  });

  it("says nothing of who calls where no thermostat says it is counted", async () => {
    const hass = houseWithClimates("defer-failed", {}, { "climate.other": { friendly_name: "Not VT's" } });
    const text = drawn(await show(HOUSE_TAG, houseProps(hass)));
    expect(text).toContain("Versatile Thermostat's own thresholds decide now");
    expect(text).not.toMatch(/Heating now|No thermostat is heating now|Not VT's/);
    const bare = createFakeHass();
    bare.setWebSocketHandler(() => answerOf("defer-failed"));
    expect(drawn(await show(HOUSE_TAG, houseProps(bare)))).not.toMatch(/Heating now|No thermostat is heating now/);
  });

  it("also where control is unsupported, and while the plugin is not running", async () => {
    const hass = houseWithClimates("heat-together", { control: "unsupported" }, TWO);
    expect(drawn(await show(HOUSE_TAG, houseProps(hass)))).toContain("Heating now: Bedroom, Living room");
    const off = createFakeHass();
    off.setWebSocketHandler(() => {
      throw { code: "not_running" };
    });
    withVtBoiler(off);
    for (const [entityId, attributes] of Object.entries(TWO)) off.setState(entityId, "heat", attributes);
    expect(drawn(await show(HOUSE_TAG, houseProps(off)))).toContain("Heating now: Bedroom, Living room");
  });

  // Plan H §15.8 item 3: Versatile Thermostat's thresholds, and who heats, are named only when its central
  // boiler is there. Without it nothing of its thresholds is said, whatever decides.
  it.each<[string, SampleName, Answer]>([
    ["defer", "defer-failed", {}],
    ["defer with control active and a full zone", "defer-active-full-zone", {}],
    ["control unsupported", "heat-together", { control: "unsupported" }],
  ])("no boiler of Versatile Thermostat, %s: no line on its thresholds, none on who heats", async (_label, name, patch) => {
    const { hass } = pluginAnswering(whole(name, patch));
    for (const [entityId, attributes] of Object.entries(TWO)) hass.setState(entityId, "heat", attributes);
    const text = drawn(await show(HOUSE_TAG, houseProps(hass)));
    expect(text).not.toMatch(/own thresholds decide|Heating now|No thermostat is heating now/);
  });

  it("no boiler of Versatile Thermostat, the plugin not running: no line on its thresholds, and the boiler's state is not known", async () => {
    const off = createFakeHass();
    off.setWebSocketHandler(() => {
      throw { code: "not_running" };
    });
    for (const [entityId, attributes] of Object.entries(TWO)) off.setState(entityId, "heat", attributes);
    const text = drawn(await show(HOUSE_TAG, houseProps(off)));
    expect(text).toContain("The plugin is not running");
    expect(text).toContain("The boiler's state is not known");
    expect(text).not.toMatch(/own thresholds decide|Heating now|No thermostat is heating now/);
  });

  it("the boiler's entity there but its state unavailable: its thresholds are named, the state is not known", async () => {
    const off = withVtBoiler(createFakeHass(), "unavailable");
    off.setWebSocketHandler(() => {
      throw { code: "not_running" };
    });
    const text = drawn(await show(HOUSE_TAG, houseProps(off)));
    expect(text).toContain("The boiler's state is not known");
    expect(text).toContain("Versatile Thermostat's own thresholds decide now");
  });

  it("the boiler's entity appears later: its thresholds are named from then on, asking nothing", async () => {
    const { hass, asked } = pluginAnswering(whole("defer-failed"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(drawn(element)).not.toContain("own thresholds decide");
    withVtBoiler(hass);
    (element as unknown as { hass: Hass }).hass = hass;
    await settle(element);
    expect(drawn(element)).toContain("Versatile Thermostat's own thresholds decide now");
    expect(asked()).toBe(1);
  });

  it("defer with control active and a full zone: the house says Versatile Thermostat decides, the thermostat's tile says the plugin does not", async () => {
    const { hass } = pluginAnswering(whole("defer-active-full-zone"));
    withVtBoiler(hass, "off", { central_boiler_manager: { nb_active_device_for_boiler_threshold: 2 } });
    const house = drawn(await show(HOUSE_TAG, houseProps(hass)));
    expect(house).toContain("No answer now");
    expect(house).toContain("Versatile Thermostat's own thresholds decide now");
    expect(house).not.toMatch(/Heat needed|follows this plugin|The boiler starts at/);
    const zone = drawn(await show(ZONE_TAG, zoneProps(hass, "entry-living")));
    expect(zone).toContain("Calls the boiler");
    expect(zone).toContain("The plugin does not decide about the boiler now");
  });

  it("control waiting: none of the plugin's thresholds are drawn", async () => {
    const { hass } = pluginAnswering(whole("heat-together", { control: "waiting" }));
    const text = drawn(await show(HOUSE_TAG, houseProps(withVtBoiler(hass))));
    expect(text).toContain("Heat needed");
    expect(text).toContain("Versatile Thermostat is not asking this plugin now");
    expect(text).not.toMatch(/The parts of the open zones|The boiler has not started yet/);
    const pl = pluginAnswering(whole("heat-together", { control: "waiting" })).hass;
    expect(drawn(await show(HOUSE_TAG, houseProps(withVtBoiler(pl), { language: "pl" })))).not.toMatch(/Udziały otwartych stref|Kocioł jeszcze nie ruszył/);
  });

  it("is never shown while the plugin decides", async () => {
    for (const [name, patch] of [
      ["heat-together", {}],
      ["idle-below-limit", {}],
      ["heat-together", { control: "waiting" }],
      ["heat-control-taken", {}],
      ["defer-failed", { control: "taken" }],
      ["defer-failed", { control: "not_configured" }],
    ] as [SampleName, Answer][]) {
      const hass = houseWithClimates(name, patch, TWO);
      const text = drawn(await show(HOUSE_TAG, houseProps(hass)));
      expect(text, `${name} ${JSON.stringify(patch)}`).not.toMatch(/Heating now|No thermostat is heating now/);
    }
  });

  it("draws the names as text, never as markup", async () => {
    const hass = houseWithClimates("defer-failed", {}, {
      "climate.a": climateAttributes("<img src=x onerror=alert(1)>", true, true),
      "climate.b": climateAttributes("<script>alert(1)</script>", true, true),
      "climate.c": climateAttributes('" onmouseover="alert(1)', true, true),
    });
    const element = await show(HOUSE_TAG, houseProps(hass));
    const root = element.shadowRoot as ShadowRoot;
    expect(root.querySelector("img")).toBeNull();
    expect(root.querySelector("script")).toBeNull();
    expect(root.querySelector("[onmouseover]")).toBeNull();
    expect(drawn(element)).toContain("<img src=x onerror=alert(1)>");
    expect(drawn(element)).toContain("<script>alert(1)</script>");
    expect(drawn(element)).toContain('" onmouseover="alert(1)');
  });

  it("draws again, asking nothing, when the list changes", async () => {
    const { hass, asked } = pluginAnswering(whole("defer-failed"));
    withVtBoiler(hass);
    hass.setState("climate.a", "heat", climateAttributes("Bedroom", true, false));
    hass.setState("climate.b", "heat", climateAttributes("Living room", true, false));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(drawn(element)).toContain("No thermostat is heating now");
    hass.setState("climate.a", "heat", climateAttributes("Bedroom", true, true));
    (element as unknown as { hass: Hass }).hass = hass;
    await settle(element);
    expect(drawn(element)).toContain("Heating now: Bedroom");
    expect(drawn(element)).not.toContain("No thermostat is heating now");
    hass.setState("climate.b", "heat", climateAttributes("Living room", true, true));
    (element as unknown as { hass: Hass }).hass = hass;
    await settle(element);
    expect(drawn(element)).toContain("Heating now: Bedroom, Living room");
    hass.setState("climate.a", "heat", climateAttributes("Bedroom", true, true, true));
    (element as unknown as { hass: Hass }).hass = hass;
    await settle(element);
    expect(drawn(element)).toContain("Heating now: Living room");
    expect(drawn(element)).not.toContain("Bedroom");
    expect(asked()).toBe(1);
  });

  it("draws nothing new, and asks nothing, while the list stays as it is", async () => {
    const { hass, asked } = pluginAnswering(whole("defer-failed"));
    hass.setState("climate.a", "heat", climateAttributes("Bedroom", true, true));
    const element = await show(HOUSE_TAG, houseProps(hass));
    const before = drawn(element);
    for (let i = 0; i < 3; i += 1) (element as unknown as { hass: Hass }).hass = hass;
    await settle(element);
    expect(drawn(element)).toBe(before);
    expect(asked()).toBe(1);
  });

  it("the line is gone again when the plugin starts deciding", async () => {
    let name: SampleName = "defer-failed";
    const hass = createFakeHass();
    hass.setWebSocketHandler(() => answerOf(name));
    withVtBoiler(hass);
    hass.setState("climate.a", "heat", climateAttributes("Bedroom", true, true));
    vi.useFakeTimers();
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(drawn(element)).toContain("Heating now: Bedroom");
    name = "heat-together";
    await vi.advanceTimersByTimeAsync(30_000);
    await settle(element);
    expect(drawn(element)).toContain("Heat needed");
    expect(drawn(element)).not.toContain("Heating now");
  });
});

describe.each(["en", "pl"])("a code this page does not know, in both widgets (%s)", (language) => {
  const en = language === "en";
  const UNKNOWN_ROLE = en ? "This page does not know how this zone counts" : "Ta strona nie wie, jak liczy się ta strefa";

  it("the zone widget: a role it does not know is never said to call", async () => {
    const rows = answerOf("heat-together")["zones"] as Record<string, unknown>[];
    Object.assign(rows[0] as object, { role: "from_the_future" });
    const { hass } = pluginAnswering(() => answerOf("heat-together", { zones: rows }));
    const text = drawn(await show(ZONE_TAG, zoneProps(hass, "entry-living", { language })));
    expect(text).toContain(UNKNOWN_ROLE);
    expect(text).not.toMatch(/Calls the boiler|Woła kocioł/);
  });

  it("the house widget: a reason it does not know never reads as 'no heat needed'", async () => {
    const { hass } = pluginAnswering(whole("idle-nothing", { reason: "from_the_future" }));
    const text = drawn(await show(HOUSE_TAG, houseProps(hass, { language })));
    expect(text).toContain(en ? "The boiler is not called" : "Kocioł nie jest wzywany");
    expect(text).not.toMatch(/No heat needed|Ciepło niepotrzebne|from_the_future/);
  });
});
