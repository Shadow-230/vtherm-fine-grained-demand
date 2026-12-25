// @vitest-environment happy-dom
// Both widgets mounted as the VTherm Dashboard 0.5.2 mounts them (plan H §6.3 and §8; Smart Boiler's
// F33): `Object.assign(element, props)` with the host's whole props, `language` included, before the
// element is connected and again at each change. Then what the user reads, in each language, with a
// zone's name drawn as text only.
import type { CentralContext, Hass } from "@vtherm/dashboard-sdk";
import { createFakeHass, type FakeHass, type FakeHost } from "@vtherm/dashboard-sdk/testing";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { hostWithNatives } from "./dashboard-host";
import { answerOf, type Answer, type FixtureName } from "./fixtures";

const HOUSE_TAG = "vtherm-fine-grained-demand-house";
const ZONE_TAG = "vtherm-fine-grained-demand-zone";
const COMMAND = "vtherm_fine_grained_demand/dashboard";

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

function whole(name: FixtureName, patch: Answer = {}): () => unknown {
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

function houseProps(hass: Hass, extra: Partial<Props> = {}): Props {
  return { hass, narrow: false, language: "en", central: CENTRAL, ...extra };
}

function zoneProps(hass: Hass, thermostatId: string, extra: Partial<Props> = {}): Props {
  return { hass, narrow: false, language: "en", thermostatId, ...extra };
}

describe("both widgets take the host's whole props, twice, and draw", () => {
  it.each([
    [HOUSE_TAG, (hass: Hass, round: 0 | 1) => houseProps(hass, { language: round === 0 ? "en" : "pl", narrow: round === 1 })],
    [ZONE_TAG, (hass: Hass, round: 0 | 1) => zoneProps(hass, round === 0 ? "entry-living" : "entry-bedroom", { language: round === 0 ? "en" : "pl", narrow: round === 1 })],
  ])("%s", async (tag, propsOf) => {
    expect(customElements.get(tag)).toBeDefined();
    const { hass } = pluginAnswering(whole("heat-requests"));
    const element = document.createElement(tag);
    expect(() => Object.assign(element, propsOf(hass, 0))).not.toThrow();
    document.body.append(element);
    mounted.push(element);
    await settle(element);
    expect(drawn(element)).not.toBe("");
    expect(drawn(element)).toMatch(/Fine-Grained Demand: (what the zones ask|does this zone ask for heat\?)/);
    expect(() => Object.assign(element, propsOf(createFakeHass({ language: "pl" }), 1))).not.toThrow();
    await settle(element);
    expect(drawn(element)).toMatch(/Fine-Grained Demand: (o co proszą strefy|czy ta strefa prosi o ciepło\?)/);
  });

  it.each([HOUSE_TAG, ZONE_TAG])("%s: `language` is an ordinary writable property", async (tag) => {
    const { hass } = pluginAnswering(whole("heat-requests"));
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
    const { hass } = pluginAnswering(whole("heat-requests"));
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
    expect(drawn(second)).toContain("Yes, it asks for heat");
  });
});

describe("the house widget", () => {
  it("asks the plugin once when it is shown, with the command and nothing else, and draws the answer (English)", async () => {
    const { hass, asked } = pluginAnswering(whole("heat-requests"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(asked()).toBe(1);
    const text = drawn(element);
    expect(text).toContain("Fine-Grained Demand: what the zones ask");
    expect(text).toContain("Heat needed");
    expect(text).toContain("Zones ask for heat");
    expect(text).toContain("Zones that count: 3 of 5");
    expect(text).toContain("Living room");
    expect(text).toContain("High demand");
    expect(text).toContain("1.2 °C below");
    expect(text).toContain("Not counted, because closed: Kitchen");
    expect(text).toContain("Cannot be read: Study");
    expect(text).toContain("Versatile Thermostat follows this plugin");
    expect(text).toContain("Requests: 2.5. The boiler starts at 1 and stays on while they are above 0");
  });

  it("draws the answer in Polish", async () => {
    const { hass } = pluginAnswering(whole("heat-requests"));
    const element = await show(HOUSE_TAG, houseProps(hass, { language: "pl" }));
    const text = drawn(element);
    expect(text).toContain("Fine-Grained Demand: o co proszą strefy");
    expect(text).toContain("Ciepło potrzebne");
    expect(text).toContain("Strefy, które się liczą: 3 z 5");
    expect(text).toContain("1,2 °C poniżej");
    expect(text).toContain("Nie liczą się, bo są zamknięte: Kitchen");
    expect(text).toContain("Nie da się odczytać: Study");
    expect(text).not.toMatch(/Heat needed|Zones that count/);
  });

  it("takes the language of Home Assistant's profile when the host gives none", async () => {
    const hass = createFakeHass({ language: "pl" });
    hass.setWebSocketHandler(() => answerOf("heat-requests"));
    const element = await show(HOUSE_TAG, { hass, narrow: false, central: CENTRAL } as unknown as Props);
    expect(drawn(element)).toContain("Ciepło potrzebne");
  });

  it("the repairs on top, each a link to the Repairs page", async () => {
    const { hass } = pluginAnswering(whole("heat-requests"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    const links = [...(element.shadowRoot?.querySelectorAll("a") ?? [])];
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["/config/repairs", "/config/repairs"]);
    expect(links.map((link) => link.textContent?.trim())).toEqual([
      "Versatile Thermostat's thresholds are both off",
      "Zone Study: its data are too old or unknown",
    ]);
    const first = element.shadowRoot?.querySelector("h3")?.nextElementSibling;
    expect(first?.querySelector("a")).not.toBeNull();
  });

  it("draws no repair link when there is no repair", async () => {
    const { hass } = pluginAnswering(whole("heat-held"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(element.shadowRoot?.querySelectorAll("a")).toHaveLength(0);
  });

  it("one column on a phone, the rule under the zone's name", async () => {
    const { hass } = pluginAnswering(whole("heat-requests"));
    const wide = await show(HOUSE_TAG, houseProps(hass, { narrow: false }));
    const narrow = await show(HOUSE_TAG, houseProps(hass, { narrow: true }));
    expect(wide.shadowRoot?.querySelector("ul")?.classList.contains("narrow")).toBe(false);
    expect(narrow.shadowRoot?.querySelector("ul")?.classList.contains("narrow")).toBe(true);
    const row = narrow.shadowRoot?.querySelector("li");
    expect([...(row?.children ?? [])].map((cell) => cell.className)).toEqual(["name", "rule", "lack"]);
  });

  it("every state has an icon and words", async () => {
    for (const name of ["heat-requests", "idle-no-requests", "idle-no-opening", "defer-failed", "heat-failed"] as const) {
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
    const answer = answerOf("heat-requests");
    delete answer["limits"];
    const hass = createFakeHass();
    hass.setWebSocketHandler(() => answer);
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(drawn(element)).toContain("Cannot be read now; trying again");
    expect(drawn(element)).not.toContain("Heat needed");
  });

  it("shows no heat claim before the first answer", async () => {
    const hass = createFakeHass();
    hass.setWebSocketHandler(() => new Promise(() => undefined));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(drawn(element)).not.toMatch(/Heat needed|No heat needed|asks for heat/);
  });

  it("draws and asks nothing at a change of Home Assistant's state alone", async () => {
    const { hass, asked } = pluginAnswering(whole("heat-requests"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    const before = drawn(element);
    for (let i = 0; i < 5; i += 1) {
      const next = createFakeHass();
      next.setWebSocketHandler(() => answerOf("idle-no-requests"));
      (element as unknown as { hass: Hass }).hass = next;
    }
    await settle(element);
    expect(asked()).toBe(1);
    expect(drawn(element)).toBe(before);
  });

  it("draws again, asking nothing, when what Versatile Thermostat says of its boiler changes", async () => {
    const hass = createFakeHass();
    let asked = 0;
    hass.setWebSocketHandler(() => {
      asked += 1;
      return answerOf("heat-requests");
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
    const { hass, asked } = pluginAnswering(whole("heat-requests"));
    const element = await show(HOUSE_TAG, houseProps(hass));
    expect(drawn(element)).toContain("Heat needed");
    Object.assign(element, houseProps(hass, { language: "pl" }));
    await settle(element);
    expect(drawn(element)).toContain("Ciepło potrzebne");
    expect(asked()).toBe(1);
  });

  it("without Versatile Thermostat's central context it still draws the plugin's own answer", async () => {
    const { hass } = pluginAnswering(whole("heat-requests"));
    const element = await show(HOUSE_TAG, { hass, narrow: false, language: "en" });
    expect(drawn(element)).toContain("Heat needed");
    expect(drawn(element)).toContain("The boiler's state is not known");
  });
});

describe("the zone widget", () => {
  it("asks the plugin once and draws this zone's answer and its thresholds (English)", async () => {
    const { hass, asked } = pluginAnswering(whole("heat-requests"));
    const element = await show(ZONE_TAG, zoneProps(hass, "entry-living"));
    expect(asked()).toBe(1);
    const text = drawn(element);
    expect(text).toContain("Fine-Grained Demand: does this zone ask for heat?");
    expect(text).toContain("Yes, it asks for heat");
    expect(text).toContain("High demand");
    expect(text).toContain("Demand: 97% (asks from 95%, until below 10%)");
    expect(text).toContain("1.2 °C below its setpoint (asks from 0.3 °C after 10 min; helps from 0.25 °C)");
    expect(text).not.toContain("The plugin does not decide about the boiler now");
  });

  it("draws it in Polish", async () => {
    const { hass } = pluginAnswering(whole("heat-requests"));
    const element = await show(ZONE_TAG, zoneProps(hass, "entry-living", { language: "pl" }));
    const text = drawn(element);
    expect(text).toContain("Fine-Grained Demand: czy ta strefa prosi o ciepło?");
    expect(text).toContain("Tak, prosi o ciepło");
    expect(text).toContain("Zapotrzebowanie: 97% (prosi od 95%, przestaje poniżej 10%)");
  });

  it("each thermostat gets its own zone", async () => {
    const { hass } = pluginAnswering(whole("heat-requests"));
    const kitchen = await show(ZONE_TAG, zoneProps(hass, "entry-kitchen"));
    const garage = await show(ZONE_TAG, zoneProps(hass, "entry-garage"));
    const nowhere = await show(ZONE_TAG, zoneProps(hass, "entry-nowhere"));
    expect(drawn(kitchen)).toContain("It asks, but does not count: it is closed");
    expect(drawn(garage)).toContain("Versatile Thermostat's central boiler does not count this thermostat");
    expect(drawn(nowhere)).toContain("Not known yet");
  });

  it("follows a change of the thermostat it is given", async () => {
    const { hass } = pluginAnswering(whole("heat-requests"));
    const element = await show(ZONE_TAG, zoneProps(hass, "entry-living"));
    expect(drawn(element)).toContain("Yes, it asks for heat");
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
    expect(text).not.toContain("asks for heat");
  });

  it("the grey line when the plugin does not decide about the boiler", async () => {
    const { hass } = pluginAnswering(whole("heat-control-taken"));
    const element = await show(ZONE_TAG, zoneProps(hass, "entry-living"));
    expect(drawn(element)).toContain("The plugin does not decide about the boiler now; see the Overview");
  });

  it("draws and asks nothing at a change of Home Assistant's state alone", async () => {
    const { hass, asked } = pluginAnswering(whole("heat-requests"));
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
      const answer = answerOf("heat-requests");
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
    expect(root.querySelector("li .name")?.textContent).toBe(NAME);
    expect(root.querySelector("a.repair")?.textContent).toContain(NAME);
  });

  it("an attribute-breaking name stays in the text", async () => {
    const { hass } = pluginAnswering(() => {
      const answer = answerOf("heat-requests");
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
    const { hass, asked } = pluginAnswering(whole("heat-requests"));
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
    const { hass, asked } = pluginAnswering(whole("heat-requests"));
    await show(HOUSE_TAG, houseProps(hass));
    await show(ZONE_TAG, zoneProps(hass, "entry-living"));
    await show(ZONE_TAG, zoneProps(hass, "entry-bedroom"));
    expect(asked()).toBe(3);
    await vi.advanceTimersByTimeAsync(30_000);
    expect(asked()).toBe(6);
  });
});
