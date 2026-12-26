// @vitest-environment happy-dom
// The cards module met by a page that is not clean: an element of the same name already defined, and a
// `window.customCards` that other cards (or a mistake) filled before the module loaded. Each needs a page
// the module has not been imported on, so these are in their own file (an element cannot be undefined). The
// rest of the cards' tests are in `cards.test.ts`.
import { describe, expect, it } from "vitest";

const BOILER = "vtherm-fine-grained-demand-boiler-card";
const CHART = "vtherm-fine-grained-demand-chart-card";
const ZONES = "vtherm-fine-grained-demand-zones-card";

/** Somebody else's element under the zones card's name, defined first. */
class Squatter extends HTMLElement {
  readonly squatting = true;
}

type Entry = { type: string; name?: string; description?: string; preview?: boolean };

describe("a page where an element of the same name is already defined and customCards holds other entries", () => {
  const OTHER: Entry = { type: "somebody-elses-card", name: "Somebody else's", description: "Not ours", preview: true };

  it("imports without a throw, leaves the element that is there, defines the other two, keeps the other entry", async () => {
    customElements.define(ZONES, Squatter);
    (window as unknown as { customCards: Entry[] }).customCards = [OTHER];
    await expect(import("../src/cards")).resolves.toBeDefined();
    expect(customElements.get(ZONES)).toBe(Squatter);
    expect(customElements.get(BOILER)).toBeDefined();
    expect(customElements.get(CHART)).toBeDefined();
    expect(customElements.get(BOILER)).not.toBe(Squatter);
    const list = (window as unknown as { customCards: Entry[] }).customCards;
    expect(list[0]).toBe(OTHER);
    expect(OTHER).toEqual({ type: "somebody-elses-card", name: "Somebody else's", description: "Not ours", preview: true });
    // the two cards the module did define are in the picker, once each
    for (const tag of [BOILER, CHART]) expect(list.filter((entry) => entry.type === tag)).toHaveLength(1);
  });

  it("the cards it did define work", async () => {
    const boiler = document.createElement(BOILER) as HTMLElement & { setConfig(config: unknown): void };
    expect(() => boiler.setConfig({})).not.toThrow();
    expect(() => boiler.setConfig({ title: 5 })).toThrow(Error);
  });
});
