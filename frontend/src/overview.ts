// The tab's first page, "Overview" (plan J §D.4): the repairs on top, "Now" (the house widget's own
// wording), the gauge of the votes with its start limit, the chart of the last 24 hours, and the
// list of the zones with the reason each gives and how far below its setpoint it is, in Home
// Assistant's unit. It only shows; it changes nothing.
//
// Two reads, kept apart: the plugin's answer (`poll.ts`, every 30 s like the tiles) for what is now,
// and the history (`history.ts`, when the page opens and every 5 minutes) for the chart. Either may
// fail alone; the page says which. A page left open after the plugin was removed says that the
// plugin is not running and shows nothing else.
//
// `gaugeOf` and `zoneRowsOf` are the wording as pure functions; the element only draws them. Every
// name is drawn as text, never as HTML and never inside a translated sentence. Colours come from
// the theme's variables only; the gauge's fill, track and limit differ by shape as well.
import type { Hass } from "@vtherm/dashboard-sdk";
import { LitElement, css, html, nothing, svg, type TemplateResult } from "lit";
import type { View } from "./answer";
import { vtBoiler } from "./boiler";
import { defineChart } from "./chart";
import { HistoryPoll } from "./history";
import { Poll, type Shown } from "./poll";
import { formatted, languageOf, localeOf, translate, type Translate } from "./shared";
import { REPAIRS_PATH, STYLES as WIDGET_STYLES, line } from "./widgets";
import { decidesOf, houseCard, lackText, zoneCard } from "./wording";

/** The page's element: the dashboard's definition names it (`tab.ts`). */
export const OVERVIEW_TAG = "vtherm-fine-grained-demand-overview";

const DASH = "—";

// ------------------------------------------------------------------------------------------ the gauge

/** The gauge of the votes: a half circle from none to `max`, the votes filled, the start limit
 * marked. A figure that is not known is `null`, and nothing is drawn for it. */
export interface Gauge {
  max: number;
  /** The sum of the votes; `null`: not known. */
  value: number | null;
  /** The votes from which the boiler starts; `null`: not known. */
  start: number | null;
  /** The sum in words, "1,5", or "—". */
  valueText: string;
  /** Under the sum: "starts from 1", or that the limit is not known; where the plugin's answer is not
   * the one the boiler follows, in the house tile's words who decides instead (and `why` is set). */
  caption: string;
  /** Set only where the votes are not used: the caption as a sentence, drawn under the gauge as text
   * (it is too long for the gauge's own line). */
  why?: string;
  /** The whole gauge for a screen reader. */
  label: string;
}

/** The gauge for an answer; `null` where the answer has no votes to show (the plugin gives none, or its
 * last check failed). The sum is not known (`null`, a dash) where the plugin defers, or has no zone
 * data though there are zones: what it holds is not a count of votes. The start limit is said only
 * while Versatile Thermostat follows the plugin (`control` `active`); otherwise the caption says, in
 * the house tile's words, who decides, and no limit is marked. */
export function gaugeOf(view: View, t: Translate, language: string): Gauge | null {
  if (view.house === null || view.reason === "evaluation_failed") return null;
  const unknown = view.answer === "defer" || (view.reason === "no_zone_data" && view.zones.length > 0);
  const value = unknown ? null : view.house.requests;
  const active = view.control === "active";
  const start = active ? view.limits.call_on : null;
  const max = Math.max(2, Math.ceil(value ?? 0), Math.ceil((start ?? 0) + 1));
  const valueText = value === null ? DASH : formatted(value, language, 2);
  const startText = start === null ? null : formatted(start, language, 2);
  let caption: string;
  if (!active) caption = decidesOf(view.control, t).text;
  else if (startText === null) caption = t("dashboard.overview.gauge.start_unknown");
  else caption = t("dashboard.overview.gauge.start", { n: startText });
  let label: string;
  if (value === null) label = t("dashboard.overview.gauge.aria_unknown");
  else if (!active) label = t("dashboard.overview.gauge.aria_unused", { votes: valueText, why: caption });
  else label = t("dashboard.overview.gauge.aria", { votes: valueText, start: startText ?? DASH });
  return active ? { max, value, start, valueText, caption, label } : { max, value, start, valueText, caption, label, why: caption };
}

// ------------------------------------------------------------------------------------------ the zones

export interface ZoneListRow {
  id: string;
  /** Versatile Thermostat's name for the zone, as it is. */
  title: string;
  /** What the zone does, in words: asks, does not count, does not ask, not known. */
  reason: string;
  /** The rule and what else is said of it; `null` for none. */
  detail: string | null;
  /** How far below its setpoint, in the answer's unit; "—" where it is not known. */
  lack: string;
}

/** The zones of an answer, by name, each with the words of the zone widget and its shortfall. */
export function zoneRowsOf(shown: Shown, t: Translate, language: string): ZoneListRow[] {
  if (shown.kind !== "view") return [];
  const view = shown.view;
  const failed = view.reason === "evaluation_failed";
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
        lack: failed ? DASH : lackText(zone, view, t, language),
      };
    });
}

// ------------------------------------------------------------------------------------------ the page

/** The gauge's drawing: the point on the arc for `value` of `max`, from the left (none) to the right. */
export function arcPoint(value: number, max: number, centre: number, radius: number): { x: number; y: number } {
  const angle = Math.PI * (1 - Math.min(1, Math.max(0, value / max)));
  return { x: centre + radius * Math.cos(angle), y: centre - radius * Math.sin(angle) };
}

const STYLES = [
  WIDGET_STYLES,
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
    .gauge {
      display: block;
      width: 100%;
      max-width: 320px;
      height: auto;
      margin: 0 auto;
    }
    .gauge .track {
      fill: none;
      stroke: var(--divider-color, #cccccc);
      stroke-width: 14;
      stroke-linecap: butt;
    }
    .gauge .filled {
      fill: none;
      stroke: var(--state-climate-heat-color, var(--warning-color, #ff9800));
      stroke-width: 14;
      stroke-linecap: butt;
    }
    .gauge .start {
      stroke: var(--primary-text-color);
      stroke-width: 3;
    }
    .gauge .big {
      fill: var(--primary-text-color);
      font-size: 26px;
      font-weight: 600;
    }
    .gauge .small {
      fill: var(--secondary-text-color);
      font-size: 12px;
    }
    .zones {
      margin: 0;
      padding: 0;
      list-style: none;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .zones li {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 2fr) auto;
      gap: 2px 12px;
      align-items: baseline;
      min-width: 0;
    }
    .zones .name {
      font-weight: 600;
      overflow-wrap: anywhere;
    }
    .zones .reason {
      min-width: 0;
      overflow-wrap: anywhere;
    }
    .zones .detail {
      display: block;
      color: var(--secondary-text-color);
      font-size: 13px;
    }
    .zones .lack {
      text-align: end;
      white-space: nowrap;
    }
    .page.narrow .zones li {
      grid-template-columns: minmax(0, 1fr) auto;
    }
    .page.narrow .zones .reason {
      grid-column: 1;
      grid-row: 2;
    }
    .page.narrow .zones .lack {
      grid-column: 2;
      grid-row: 1;
      white-space: normal;
    }
    @container (max-width: 640px) {
      .zones li {
        grid-template-columns: minmax(0, 1fr) auto;
      }
      .zones .reason {
        grid-column: 1;
        grid-row: 2;
      }
      .zones .lack {
        grid-column: 2;
        grid-row: 1;
        white-space: normal;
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

  private gauge(gauge: Gauge): TemplateResult {
    const centre = 100;
    const radius = 78;
    const left = arcPoint(0, gauge.max, centre, radius);
    const right = arcPoint(gauge.max, gauge.max, centre, radius);
    const track = `M${left.x} ${left.y}A${radius} ${radius} 0 0 1 ${right.x} ${right.y}`;
    let filled = "";
    if (gauge.value !== null && gauge.value > 0) {
      const end = arcPoint(gauge.value, gauge.max, centre, radius);
      filled = `M${left.x} ${left.y}A${radius} ${radius} 0 0 1 ${end.x} ${end.y}`;
    }
    let mark: TemplateResult | typeof nothing = nothing;
    if (gauge.start !== null) {
      const inner = arcPoint(gauge.start, gauge.max, centre, radius - 13);
      const outer = arcPoint(gauge.start, gauge.max, centre, radius + 13);
      mark = svg`<line class="start" x1=${inner.x} y1=${inner.y} x2=${outer.x} y2=${outer.y}></line>`;
    }
    return html`<svg class="gauge" viewBox="0 0 200 125" role="img" aria-label=${gauge.label}>
      <path class="track" d=${track}></path>
      ${filled === "" ? nothing : svg`<path class="filled" d=${filled}></path>`} ${mark}
      <text class="big" x=${centre} y="88" text-anchor="middle">${gauge.valueText}</text>
      ${gauge.why === undefined ? svg`<text class="small" x=${centre} y="108" text-anchor="middle">${gauge.caption}</text>` : nothing}
    </svg>${gauge.why === undefined ? nothing : html`<p class="grey small why">${gauge.why}</p>`}`;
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
            ${gauge === null ? html`<p class="grey">${t("dashboard.overview.gauge.none")}</p>` : this.gauge(gauge)}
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
          <span class="reason">${row.reason}${row.detail === null ? nothing : html`<span class="detail">${row.detail}</span>`}</span>
          <span class="lack">${row.lack}</span>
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
