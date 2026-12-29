// The tab's first page, "Overview": the repairs on top, "Now" (the house widget's own
// wording), the gauge of the points with what the call goes by under it, the chart of the last hours,
// and the list of the zones: whether each needs heat and why, its temperature, its setpoint and what is missing, in
// Home Assistant's unit. It only shows; it changes nothing.
//
// Two reads, kept apart: the plugin's answer (`poll.ts`, every 30 s like the tiles) for what is now,
// and the history (`history.ts`, when the page opens and every 5 minutes) for the chart. Either may
// fail alone; the page says which. A page left open after the plugin was removed says that the
// plugin is not running and shows nothing else.
//
// `gaugeOf` (`gauge.ts`) and `zoneRowsOf` (`zone_list.ts`, which the zones' card draws too) are the wording as pure functions; the element only draws them. Every
// name is drawn as text, never as HTML and never inside a translated sentence. Colours come from
// the theme's variables only; the gauge's filled part, track and start differ by shape as well.
import type { Hass } from "@vtherm/dashboard-sdk";
import { LitElement, css, html, nothing, type TemplateResult } from "lit";
import { vtBoiler } from "./boiler";
import { defineChart } from "./chart";
import { GAUGE_STYLES, gaugeDrawing, gaugeOf } from "./gauge";
import { HistoryPoll } from "./history";
import { REPAIRS_PATH, STYLES as WIDGET_STYLES, line, zonesCounted } from "./lines";
import { Poll } from "./poll";
import { languageOf, translate, type Translate } from "./shared";
import { ZONE_LIST_STYLES, zoneList, zoneRowsOf } from "./zone_list";
import { houseCard } from "./wording";

export { zoneRowsOf, type ZoneListRow } from "./zone_list";

/** The page's element: the dashboard's definition names it (`tab.ts`). */
export const OVERVIEW_TAG = "vtherm-zone-boiler-demand-overview";

// ------------------------------------------------------------------------------------------ the page

const STYLES = [
  WIDGET_STYLES,
  GAUGE_STYLES,
  ZONE_LIST_STYLES,
  css`
    :host {
      display: block;
      padding: 16px;
      container-type: inline-size;
    }
    .page {
      display: flex;
      flex-direction: column;
      gap: 16px;
      min-width: 0;
    }
    .top {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px;
    }
    .page.narrow .top {
      grid-template-columns: minmax(0, 1fr);
    }
    @container (max-width: 640px) {
      .top {
        grid-template-columns: minmax(0, 1fr);
      }
    }
    section.card {
      box-sizing: border-box;
      min-width: 0;
      padding: 16px;
      border: 1px solid var(--divider-color, #cccccc);
      border-radius: var(--ha-card-border-radius, 12px);
      background: var(--card-background-color, transparent);
    }
    section.card h3 {
      margin: 0 0 8px;
    }
    .page.narrow .zones li {
      grid-template-columns: minmax(0, 1fr);
    }
    .page.narrow .zones .who {
      flex-flow: row wrap;
      justify-content: space-between;
    }
    .grey {
      color: var(--secondary-text-color);
    }
  `,
];

/** The tab's page "Overview". */
export class OverviewPage extends LitElement {
  static properties = {
    narrow: { attribute: false },
    language: { attribute: false },
  };

  /** The dashboard on a narrow screen, as it says: a phone. */
  declare narrow: boolean;
  /** The user's language, as the dashboard sets it. An ordinary writable property. */
  declare language: string | undefined;
  private current: Hass | undefined;
  // The history is asked again at once when the plugin's answer comes back after a failure of either
  // read, not only at its own five-minute tick.
  private readonly poll = new Poll(this, (recovered) => {
    if (recovered || this.history.failing) void this.history.ask();
  });
  private readonly history = new HistoryPoll(this);

  constructor() {
    super();
    this.narrow = false;
    this.language = undefined;
  }

  /** Home Assistant's state, handed at each change. It asks nothing; it draws only when the language
   * changes. */
  get hass(): Hass | undefined {
    return this.current;
  }

  set hass(hass: Hass | undefined) {
    const before = languageOf(this.language, this.current);
    this.current = hass;
    if (languageOf(this.language, hass) !== before) this.requestUpdate();
    this.poll.begin();
    this.history.begin();
  }

  render(): TemplateResult {
    const language = languageOf(this.language, this.current);
    const t = translate(language);
    const shown = this.poll.shown;
    const stored = this.history.shown;
    if (shown.kind === "not_running") {
      // The plugin was removed, or its entry does not run: nothing to draw, and nothing is guessed. Only
      // the plugin's own answer says so; the history failing says it in the chart's card.
      return html`<div class="page">${line({ icon: "warning", text: t("dashboard.not_running"), tone: "warning" })}</div>`;
    }
    // Versatile Thermostat's central boiler is not known to a page (it has no central context): its
    // own lines are left out; the plugin's wording is the house widget's.
    const card = houseCard(shown, vtBoiler(this.current, undefined), t, language);
    const gauge = shown.kind === "view" ? gaugeOf(shown.view, t, language) : null;
    const rows = zoneRowsOf(shown, t, language);
    return html`
      <div class=${this.narrow ? "page narrow" : "page"}>
        ${card.repairs.length === 0
          ? nothing
          : html`<section aria-label=${t("dashboard.overview.repairs")}>
              ${card.repairs.map(
                (text) =>
                  html`<a class="repair" href=${REPAIRS_PATH}>${line({ icon: "warning", text, tone: "warning" })}</a>`,
              )}
            </section>`}
        <div class="top">
          <section class="card">
            <h3>${t("dashboard.overview.now")}</h3>
            <div class="stack">
              ${line(card.head, "head")} ${card.why === null ? nothing : html`<p class="why">${card.why}</p>`}
              ${card.decides === null ? nothing : line(card.decides, "small")}
            </div>
          </section>
          <section class="card">
            <h3>${t("dashboard.overview.votes")}</h3>
            ${gauge === null ? html`<p class="grey">${t("dashboard.overview.gauge.none")}</p>` : gaugeDrawing(gauge)}
            <div class="stack">
              ${card.zones === null || gauge === null || gauge.value === null ? nothing : zonesCounted(card.zones, t)}
              ${card.limits.map((text) => html`<p class="grey small">${text}</p>`)}
            </div>
          </section>
        </div>
        <section class="card">
          <h3>${t("dashboard.overview.day")}</h3>
          ${this.day(stored, t, language)}
        </section>
        <section class="card">
          <h3>${t("dashboard.overview.zones")}</h3>
          ${zoneList(shown, rows, t)}
        </section>
      </div>
    `;
  }

  /** The chart, or why there is none. */
  private day(stored: HistoryPoll["shown"], t: Translate, language: string): TemplateResult {
    if (stored.kind === "loading") return html`<p class="grey">${t("dashboard.loading")}</p>`;
    if (stored.kind === "unreadable") return html`<p class="grey">${t("dashboard.chart.unreadable")}</p>`;
    if (stored.kind === "not_running") return html`<p class="grey">${t("dashboard.chart.no_record")}</p>`;
    if (stored.kind !== "view") return html``;
    return html`<vtherm-zone-boiler-demand-chart
      .history=${stored.view}
      .language=${language}
      .narrow=${this.narrow}
      .failed=${stored.failed || this.history.old}
    ></vtherm-zone-boiler-demand-chart>`;
  }

  static styles = STYLES;
}

/** Define the page's elements once: the module may be imported again by a page that loads it anew. */
export function defineOverview(): void {
  defineChart();
  if (!customElements.get(OVERVIEW_TAG)) customElements.define(OVERVIEW_TAG, OverviewPage);
}
