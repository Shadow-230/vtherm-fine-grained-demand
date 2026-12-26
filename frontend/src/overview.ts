// The tab's first page, "Overview" (plan J §D.4): the repairs on top, "Now" (the house widget's own
// wording), the gauge of the votes with its start limit, the chart of the last hours, and the
// list of the zones: whether each asks and why, its temperature, its setpoint and what is missing, in
// Home Assistant's unit. It only shows; it changes nothing.
//
// Two reads, kept apart: the plugin's answer (`poll.ts`, every 30 s like the tiles) for what is now,
// and the history (`history.ts`, when the page opens and every 5 minutes) for the chart. Either may
// fail alone; the page says which. A page left open after the plugin was removed says that the
// plugin is not running and shows nothing else.
//
// `gaugeOf` (`gauge.ts`) and `zoneRowsOf` are the wording as pure functions; the element only draws them. Every
// name is drawn as text, never as HTML and never inside a translated sentence. Colours come from
// the theme's variables only; the gauge's fill, track and limit differ by shape as well.
import type { Hass } from "@vtherm/dashboard-sdk";
import { LitElement, css, html, nothing, type TemplateResult } from "lit";
import { vtBoiler } from "./boiler";
import { defineChart } from "./chart";
import { GAUGE_STYLES, gaugeDrawing, gaugeOf } from "./gauge";
import { HistoryPoll } from "./history";
import { Poll, type Shown } from "./poll";
import { languageOf, localeOf, translate, type Translate } from "./shared";
import { REPAIRS_PATH, STYLES as WIDGET_STYLES, line } from "./widgets";
import { houseCard, temperatureText, zoneCard } from "./wording";

/** The page's element: the dashboard's definition names it (`tab.ts`). */
export const OVERVIEW_TAG = "vtherm-fine-grained-demand-overview";

// ------------------------------------------------------------------------------------------ the zones

export interface ZoneListRow {
  id: string;
  /** Versatile Thermostat's name for the zone, as it is. */
  title: string;
  /** What the zone does, in words: asks, does not count, does not ask, not known. */
  reason: string;
  /** The rule and what else is said of it; `null` for none. */
  detail: string | null;
  /** The zone's temperature, its setpoint and how much is missing, in the answer's unit. */
  temperature: string;
}

/** The zones of an answer, by name, each with the words of the zone widget and its temperature. */
export function zoneRowsOf(shown: Shown, t: Translate, language: string): ZoneListRow[] {
  if (shown.kind !== "view") return [];
  const view = shown.view;
  const byName = new Intl.Collator(localeOf(language));
  return [...view.zones]
    .sort((a, b) => byName.compare(a.title, b.title) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
    .map((zone) => {
      const card = zoneCard(shown, zone.id, t, language);
      return {
        id: zone.id,
        title: zone.title,
        reason: card.head.text,
        detail: card.why.length === 0 ? null : card.why.join(" · "),
        temperature: temperatureText(zone, view, t, language),
      };
    });
}

// ------------------------------------------------------------------------------------------ the page

const STYLES = [
  WIDGET_STYLES,
  GAUGE_STYLES,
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
    .zones {
      margin: 0;
      padding: 0;
      list-style: none;
    }
    .zones li {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 3fr);
      gap: 4px 12px;
      padding: 10px 0;
      min-width: 0;
    }
    .zones li + li {
      border-top: 1px solid var(--divider-color, #cccccc);
    }
    .zones .name {
      font-weight: 600;
      overflow-wrap: anywhere;
    }
    .zones dl {
      display: grid;
      grid-template-columns: 9em minmax(0, 1fr);
      gap: 2px 12px;
      margin: 0;
      min-width: 0;
    }
    .zones dt {
      color: var(--secondary-text-color);
      overflow-wrap: anywhere;
    }
    .zones dd {
      margin: 0;
      min-width: 0;
      overflow-wrap: anywhere;
    }
    .zones .detail {
      display: block;
      color: var(--secondary-text-color);
      font-size: 13px;
    }
    .page.narrow .zones li {
      grid-template-columns: minmax(0, 1fr);
    }
    @container (max-width: 640px) {
      .zones li {
        grid-template-columns: minmax(0, 1fr);
      }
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
              ${card.limits.map((text) => html`<p class="grey small">${text}</p>`)}
            </div>
          </section>
          <section class="card">
            <h3>${t("dashboard.overview.votes")}</h3>
            ${gauge === null ? html`<p class="grey">${t("dashboard.overview.gauge.none")}</p>` : gaugeDrawing(gauge)}
          </section>
        </div>
        <section class="card">
          <h3>${t("dashboard.overview.day")}</h3>
          ${this.day(stored, t, language)}
        </section>
        <section class="card">
          <h3>${t("dashboard.overview.zones")}</h3>
          ${this.zones(shown, rows, t)}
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
    return html`<vtherm-fine-grained-demand-chart
      .history=${stored.view}
      .language=${language}
      .narrow=${this.narrow}
      .failed=${stored.failed || this.history.old}
    ></vtherm-fine-grained-demand-chart>`;
  }

  private zones(shown: Shown, rows: readonly ZoneListRow[], t: Translate): TemplateResult {
    if (shown.kind === "loading") return html`<p class="grey">${t("dashboard.loading")}</p>`;
    if (shown.kind === "unreadable") return html`<p class="grey">${t("dashboard.unreadable")}</p>`;
    if (rows.length === 0) {
      // A check that failed has no zones to list: that is not "no zone", the zones were not checked.
      const failed = shown.kind === "view" && shown.view.reason === "evaluation_failed";
      return html`<p class="grey">${t(failed ? "dashboard.house.zones.not_checked" : "dashboard.overview.no_zones")}</p>`;
    }
    return html`<ul class="zones">
      ${rows.map(
        (row) => html`<li>
          <span class="name">${row.title}</span>
          <dl>
            <dt>${t("dashboard.overview.zone.asks")}</dt>
            <dd class="reason">${row.reason}${row.detail === null ? nothing : html`<span class="detail">${row.detail}</span>`}</dd>
            <dt>${t("dashboard.overview.zone.temperature")}</dt>
            <dd class="temperature">${row.temperature}</dd>
          </dl>
        </li>`,
      )}
    </ul>`;
  }

  static styles = STYLES;
}

/** Define the page's elements once: the module may be imported again by a page that loads it anew. */
export function defineOverview(): void {
  defineChart();
  if (!customElements.get(OVERVIEW_TAG)) customElements.define(OVERVIEW_TAG, OverviewPage);
}
