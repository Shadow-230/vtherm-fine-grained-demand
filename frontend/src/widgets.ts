// The plugin's two widgets in the VTherm Dashboard: the house, whole width on the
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
// The lines, their styles and the lists of the zones are in `lines.ts`, which the cards share.
import type { CentralContext, Hass } from "@vtherm/dashboard-sdk";
import { LitElement, css, html, nothing, type PropertyValues, type TemplateResult } from "lit";
import { vtBoiler, type VtBoiler } from "./boiler";
import { GAUGE_STYLES, gaugeDrawing, gaugeOf } from "./gauge";
import { HistoryPoll } from "./history";
import { REPAIRS_PATH, STYLES, line, zonesThatCount } from "./lines";
import { Poll } from "./poll";
import { languageOf, translate, type Translate } from "./shared";
import { houseCard, zoneCard } from "./wording";

export { REPAIRS_PATH, STYLES, line };

/** The elements' tag names; the dashboard's definition names them (`dashboard.ts`). */
export const HOUSE_TAG = "vtherm-zone-boiler-demand-house";
export const ZONE_TAG = "vtherm-zone-boiler-demand-zone";

/** The page "Overview" of the plugin's own tab (`tab.ts`), at the dashboard's route for a tab's page. */
export const OVERVIEW_PATH = "/vtherm/vtherm_zone_boiler_demand.tab/vtherm_zone_boiler_demand.tab.overview";

const HOUSE_STYLES = [
  STYLES,
  GAUGE_STYLES,
  css`
    .pictures {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
      gap: 8px 24px;
      align-items: center;
    }
    .pictures.narrow {
      grid-template-columns: minmax(0, 1fr);
    }
    .pictures .gauge {
      max-width: 260px;
    }
    @container (max-width: 640px) {
      .pictures {
        grid-template-columns: minmax(0, 1fr);
      }
    }
    a.more {
      align-self: flex-start;
      padding: 6px 0;
      color: var(--primary-color);
      font-weight: 600;
    }
  `,
];

/** The house, on the Overview: does the plugin ask for heat and why, the gauge of the points, the last hours
 * as a small chart, which zones count, what Versatile Thermostat's boiler says, and the active repairs at
 * the top. Who decides is said only where it is not this plugin; the rest is on the tab's own page, one
 * link away. */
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
  // As on the tab's page: the record is asked again at once when the plugin comes back.
  private readonly poll = new Poll(this, (recovered) => {
    if (recovered || this.history.failing) void this.history.ask();
  });
  private readonly history = new HistoryPoll(this);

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
    this.history.begin();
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
    return html`
      <h3>${t("dashboard.house.title")}</h3>
      <div class="stack">
        ${card.repairs.map(
          (text) =>
            html`<a class="repair" href=${REPAIRS_PATH}>${line({ icon: "warning", text, tone: "warning" })}</a>`,
        )}
        ${line(card.head, "head")}
        ${card.why === null ? nothing : html`<p class="why">${card.why}</p>`}
        ${card.decides === null || card.decides.icon === "check" ? nothing : line(card.decides, "small")}
        ${card.boiler.map((one) => line(one, "small"))} ${this.pictures(t, language)}
        ${card.limits.map((text) => html`<p class="grey small">${text}</p>`)}
        ${card.vtLimits === null ? nothing : line(card.vtLimits, "small")}
        ${card.vtCallers === null ? nothing : html`<p class="grey small">${card.vtCallers}</p>`}
        ${zonesThatCount(card, shown, t)}
        ${shown.kind === "view" ? html`<a class="more" href=${OVERVIEW_PATH}>${t("dashboard.house.more")}</a>` : nothing}
      </div>
    `;
  }

  /** The gauge of the points and the small chart of the last hours; nothing for what there is no data of. */
  private pictures(t: Translate, language: string): TemplateResult | typeof nothing {
    const shown = this.poll.shown;
    if (shown.kind !== "view") return nothing;
    // Where the points are not known there is nothing to draw: the head says why.
    const known = gaugeOf(shown.view, t, language);
    const gauge = known === null || known.value === null ? null : known;
    const stored = this.history.shown;
    if (gauge === null && stored.kind !== "view") return nothing;
    return html`<div class=${this.narrow ? "pictures narrow" : "pictures"}>
      ${gauge === null
        ? nothing
        : html`<div><h4>${t("dashboard.overview.votes")}</h4>${gaugeDrawing(gauge, false)}</div>`}
      ${stored.kind !== "view"
        ? nothing
        : html`<vtherm-zone-boiler-demand-chart
            .compact=${true}
            .history=${stored.view}
            .language=${language}
            .narrow=${this.narrow}
            .failed=${stored.failed || this.history.old}
          ></vtherm-zone-boiler-demand-chart>`}
    </div>`;
  }

  static styles = HOUSE_STYLES;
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
        ${card.part === null ? nothing : html`<p class="part">${card.part}</p>`}
        ${card.limits.map((text) => html`<p class="grey small">${text}</p>`)}
        ${card.note === null ? nothing : html`<p class="grey small">${card.note}</p>`}
      </div>
    `;
  }

  static styles = STYLES;
}
