// The plugin's two widgets in the VTherm Dashboard (plan H §5): the house, whole width on the
// Overview, and the zone, on each Versatile Thermostat thermostat's overview. They only show; none
// changes anything. The dashboard draws the box around each and hands the element its properties by
// plain assignment (`Object.assign(element, props)`): `hass`, `narrow`, `language` and, on the
// Overview, `central`, or `thermostatId` — each of which an element must accept as an ordinary
// writable property (a read-only `language` breaks a widget in the real dashboard only).
//
// What is said comes from `wording.ts`; this file draws it. Every text is drawn as text, never as
// HTML (a zone's name is whatever its owner typed). Colours come from the theme's variables only;
// every state has an icon and words. A change of `hass` alone asks nothing and draws nothing, except
// that the house widget draws again when what Versatile Thermostat's central boiler says changes.
import type { CentralContext, Hass } from "@vtherm/dashboard-sdk";
import { LitElement, css, html, nothing, svg, type PropertyValues, type TemplateResult } from "lit";
import { vtBoiler, type VtBoiler } from "./boiler";
import { Poll } from "./poll";
import { translations } from "./texts";
import { houseCard, zoneCard, type Line, type Translate } from "./wording";

/** The elements' tag names; the dashboard's definition names them (`dashboard.ts`). */
export const HOUSE_TAG = "vtherm-fine-grained-demand-house";
export const ZONE_TAG = "vtherm-fine-grained-demand-zone";

/** Where the repairs live in Home Assistant. */
const REPAIRS_PATH = "/config/repairs";

/** The icons, drawn as outlines in the colour of the line. */
const ICONS: Record<string, readonly string[]> = {
  flame: ["M12 3c1 3.5 5 5.5 5 10a5 5 0 0 1-10 0c0-2.2 1-3.6 2.2-4.8.3 1.6 1 2.6 2 3.1C11 9 11.3 6 12 3z"],
  check: ["M5 12.5l4.5 4.5L19 7.5"],
  pause: ["M9 6v12", "M15 6v12"],
  warning: ["M12 4 21 19H3z", "M12 10v4", "M12 16.5v.01"],
  unknown: [
    "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z",
    "M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7",
    "M12 17v.01",
  ],
};

function icon(name: string): TemplateResult {
  const paths = ICONS[name] ?? ICONS["unknown"] ?? [];
  return html`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${paths.map((d) => svg`<path d=${d}></path>`)}</svg>`;
}

/** A sentence with its icon; the tone colours the icon, the words say the same. */
function line(one: Line, extra = ""): TemplateResult {
  return html`<div class="line ${one.tone} ${extra}">${icon(one.icon)}<span class="text">${one.text}</span></div>`;
}

const STYLES = css`
  :host {
    display: block;
    box-sizing: border-box;
    min-width: 0;
    padding: 16px;
    color: var(--primary-text-color);
    container-type: inline-size;
  }
  h3 {
    margin: 0 0 8px;
    font-size: 1rem;
    font-weight: 600;
    line-height: 1.3;
    color: var(--primary-text-color);
    overflow-wrap: anywhere;
  }
  .stack {
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-width: 0;
  }
  .line {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    min-width: 0;
  }
  .line .text {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .line.head .text {
    font-weight: 600;
  }
  .icon {
    flex: none;
    width: 20px;
    height: 20px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .heat .icon {
    color: var(--state-climate-heat-color, var(--warning-color));
  }
  .idle .icon,
  .unknown .icon {
    color: var(--secondary-text-color);
  }
  .warning .icon {
    color: var(--warning-color);
  }
  .grey,
  .grey .text {
    color: var(--secondary-text-color);
  }
  .small {
    font-size: 13px;
    line-height: 1.35;
    overflow-wrap: anywhere;
  }
  p {
    margin: 0;
    overflow-wrap: anywhere;
  }
  a.repair {
    color: inherit;
    text-decoration: none;
  }
  a.repair:hover .text,
  a.repair:focus-visible .text {
    text-decoration: underline;
  }
  h4 {
    margin: 8px 0 0;
    font-size: 0.9rem;
    font-weight: 600;
    color: var(--primary-text-color);
    overflow-wrap: anywhere;
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  li {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr) auto;
    gap: 2px 12px;
    align-items: baseline;
  }
  li .name {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  li .rule {
    min-width: 0;
    color: var(--secondary-text-color);
    overflow-wrap: anywhere;
  }
  li .lack {
    text-align: end;
    white-space: nowrap;
  }
  /* One column: the rule under the zone's name, the lack on the right. */
  ul.narrow li {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  ul.narrow li .rule {
    grid-column: 1;
    grid-row: 2;
  }
  ul.narrow li .lack {
    grid-column: 2;
    grid-row: 1;
    white-space: normal;
  }
  @container (max-width: 440px) {
    li {
      grid-template-columns: minmax(0, 1fr) auto;
    }
    li .rule {
      grid-column: 1;
      grid-row: 2;
    }
    li .lack {
      grid-column: 2;
      grid-row: 1;
      white-space: normal;
    }
  }
`;

/** The texts in the user's language. The one of Home Assistant's profile comes first: the
 * dashboard's `language` property is only one it has texts in itself (English for a Polish user of
 * 0.5.2, seen in the browser test). Then that property, then the one last given to the catalogs. */
function languageOf(language: string | undefined, hass: Hass | undefined): string {
  return hass?.language || language || translations.language;
}

function translate(language: string): Translate {
  return (key, params) => translations.resolve(language, key, params);
}

/** The house, on the Overview: does the plugin ask for heat, why, which zones, how much they lack,
 * who decides, what Versatile Thermostat's boiler says, and the active repairs at the top. */
export class HouseWidget extends LitElement {
  static properties = {
    narrow: { attribute: false },
    language: { attribute: false },
    central: { attribute: false },
  };

  /** The dashboard on a narrow screen, as it says: a phone. */
  declare narrow: boolean;
  /** The user's language, as the dashboard sets it. An ordinary writable property. */
  declare language: string | undefined;
  /** Versatile Thermostat's central configuration; absent when there is none. */
  declare central: CentralContext | undefined;
  private current: Hass | undefined;
  private vt: VtBoiler = vtBoiler(undefined, undefined);
  private vtKey = "";
  private readonly poll = new Poll(this);

  constructor() {
    super();
    this.narrow = false;
    this.language = undefined;
    this.central = undefined;
  }

  /** Home Assistant's state, handed at each change. It asks nothing; it draws only when the language
   * or what Versatile Thermostat's central boiler says changes. */
  get hass(): Hass | undefined {
    return this.current;
  }

  set hass(hass: Hass | undefined) {
    const before = languageOf(this.language, this.current);
    this.current = hass;
    if (languageOf(this.language, hass) !== before) this.requestUpdate();
    this.readBoiler(true);
    this.poll.begin();
  }

  private readBoiler(draw: boolean): void {
    const next = vtBoiler(this.current, this.central);
    const key = JSON.stringify(next);
    if (key === this.vtKey) return;
    this.vt = next;
    this.vtKey = key;
    if (draw) this.requestUpdate();
  }

  protected willUpdate(changed: PropertyValues<this>): void {
    if (changed.has("central")) this.readBoiler(false);
  }

  render(): TemplateResult {
    const language = languageOf(this.language, this.current);
    const t = translate(language);
    const shown = this.poll.shown;
    const card = houseCard(shown, this.vt, t, language);
    const zones = card.zones;
    return html`
      <h3>${t("dashboard.house.title")}</h3>
      <div class="stack">
        ${card.repairs.map(
          (text) =>
            html`<a class="repair" href=${REPAIRS_PATH}>${line({ icon: "warning", text, tone: "warning" })}</a>`,
        )}
        ${line(card.head, "head")}
        ${card.why === null ? nothing : html`<p class="why">${card.why}</p>`}
        ${card.decides === null ? nothing : line(card.decides, "small")}
        ${card.boiler.map((one) => line(one, "small"))}
        ${card.limits.map((text) => html`<p class="grey small">${text}</p>`)}
        ${card.vtLimits === null ? nothing : line(card.vtLimits, "small")}
        ${card.vtCallers === null ? nothing : html`<p class="grey small">${card.vtCallers}</p>`}
        ${zones !== null
          ? html`
              <h4>${t("dashboard.house.zones.counted", { n: zones.counted.length, m: zones.total })}</h4>
              <ul class=${this.narrow ? "rows narrow" : "rows"}>
                ${zones.counted.map(
                  (zone) =>
                    html`<li>
                      <span class="name">${zone.title}</span>
                      <span class="rule">${zone.rule}</span>
                      <span class="lack">${zone.lack}</span>
                    </li>`,
                )}
              </ul>
              ${this.names(t("dashboard.house.zones.closed"), zones.closed)}
              ${this.names(t("dashboard.house.zones.opening"), zones.opening)}
              ${this.names(t("dashboard.house.zones.opening_unknown"), zones.openingUnknown)}
              ${this.names(t("dashboard.house.zones.joining"), zones.joining)}
              ${this.names(t("dashboard.house.zones.unreadable"), zones.unreadable)}
            `
          : shown.kind === "view"
            ? html`<p class="grey small">${t("dashboard.house.zones.not_checked")}</p>`
            : nothing}
      </div>
    `;
  }

  /** "Label: name, name" in grey; nothing for an empty list. */
  private names(label: string, titles: readonly string[]): TemplateResult | typeof nothing {
    return titles.length === 0 ? nothing : html`<p class="grey small">${label}: ${titles.join(", ")}</p>`;
  }

  static styles = STYLES;
}

/** One thermostat's zone: does it ask for heat, and if not, why. */
export class ZoneWidget extends LitElement {
  static properties = {
    thermostatId: { attribute: false },
    narrow: { attribute: false },
    language: { attribute: false },
  };

  /** The thermostat's Versatile Thermostat configuration entry, which is the zone's id. */
  declare thermostatId: string;
  /** The dashboard on a narrow screen, as it says: a phone. */
  declare narrow: boolean;
  /** The user's language, as the dashboard sets it. An ordinary writable property. */
  declare language: string | undefined;
  private current: Hass | undefined;
  private readonly poll = new Poll(this);

  constructor() {
    super();
    this.thermostatId = "";
    this.narrow = false;
    this.language = undefined;
  }

  /** Home Assistant's state, handed at each change. The widget reads its connection and language
   * from it: a change asks nothing and draws only when the language changes. */
  get hass(): Hass | undefined {
    return this.current;
  }

  set hass(hass: Hass | undefined) {
    const before = languageOf(this.language, this.current);
    this.current = hass;
    if (languageOf(this.language, hass) !== before) this.requestUpdate();
    this.poll.begin();
  }

  render(): TemplateResult {
    const language = languageOf(this.language, this.current);
    const t = translate(language);
    const card = zoneCard(this.poll.shown, this.thermostatId, t, language);
    return html`
      <h3>${t("dashboard.zone.title")}</h3>
      <div class="stack">
        ${line(card.head, "head")}
        ${card.why.map((text) => html`<p class="why">${text}</p>`)}
        ${card.limits.map((text) => html`<p class="grey small">${text}</p>`)}
        ${card.note === null ? nothing : html`<p class="grey small">${card.note}</p>`}
      </div>
    `;
  }

  static styles = STYLES;
}
