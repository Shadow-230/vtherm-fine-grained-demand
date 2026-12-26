// The zones tile of the Overview, in the place of the dashboard's "Thermostats" tile (plan J §D.7):
// how many Versatile Thermostat thermostats there are, how many heat, how the plugin's votes split
// among them, which are off or unavailable, and which carry an alert. It only shows; it changes
// nothing.
//
// Two sources, kept apart so that the tile stays right when the plugin is silent:
// - Home Assistant's states (`alerts.ts`): the thermostats, whether each heats, is off or is
//   unavailable, and the alerts. These never depend on the plugin.
// - The plugin's answer (`poll.ts`): the votes, and the sum of them. Without a usable answer the
//   tile says so and counts heating, not heating, off and unavailable from the states alone.
//
// `tileCard` is the wording as a pure function; the element only draws it. Every name is drawn as
// text, never as HTML (a zone's name is whatever its owner typed), and never put into a translated
// sentence. Colours come from the theme's variables only; each segment of the bar also has a pattern
// and a count in words, so no meaning rests on colour.
import type { Hass } from "@vtherm/dashboard-sdk";
import { LitElement, css, html, nothing, svg, type TemplateResult } from "lit";
import type { View, ZoneRow } from "./answer";
import { alertKind, vtThermostats, type AlertId, type AlertKind, type Thermostat } from "./alerts";
import { Poll, type Shown } from "./poll";
import { translations } from "./texts";

/** The element's tag name; the dashboard's definition names it (`dashboard.ts`). */
export const ZONES_TAG = "vtherm-fine-grained-demand-zones";

export type Translate = (key: string, params?: Readonly<Record<string, string | number>>) => string;

/** What a part of the bar stands for: with the plugin's answer the votes, else what Home Assistant says. */
export type SegmentKind = "full" | "half" | "none" | "unknown" | "heating" | "idle" | "off" | "unavailable";

export interface Segment {
  kind: SegmentKind;
  count: number;
  label: string;
}

export interface AlertLine {
  entityId: string;
  kind: AlertKind;
  id: AlertId;
  /** The zone's name as it is, to be drawn as text. */
  zone: string;
  /** What is wrong, in words. */
  alert: string;
}

export interface TileNote {
  text: string;
  tone: "warning" | "unknown";
}

export interface TileCard {
  title: string;
  /** How many thermostats, and how many heat; or that there are none. */
  head: string;
  /** Only the parts that are not empty, in the order they are drawn. */
  segments: Segment[];
  /** The bar for a reader who cannot see it: every part with its count. `null` without a bar. */
  barLabel: string | null;
  /** The sum of the votes and where the boiler starts: only where asked for and where the answer is used. */
  total: string | null;
  /** Why the votes are not shown, or that the answer is not used. */
  note: TileNote | null;
  /** Errors first, then warnings, each by the zone's name. */
  alerts: AlertLine[];
}

const BY_NAME = new Intl.Collator("en");

/** A language tag `Intl` accepts, else English: a tag it refuses must not stop the tile drawing. */
function localeOf(language: string): string {
  try {
    return Intl.getCanonicalLocales(language)[0] ?? "en";
  } catch (error) {
    if (error instanceof RangeError) return "en";
    throw error;
  }
}

/** A number in the language's own form (decimal comma in Polish), at most two decimals. */
function figure(value: number, language: string): string {
  return new Intl.NumberFormat(localeOf(language), { maximumFractionDigits: 2, useGrouping: false }).format(value);
}

/** The text of a key, or `null` where the catalog has none (the translating function gives the key back). */
function lookup(t: Translate, key: string, params?: Readonly<Record<string, string | number>>): string | null {
  const text = t(key, params);
  return text === key ? null : text;
}

/** "5 thermostats" in the language's own plural form: the key's `one`, `few`, `many` or `other`
 * (a language has the forms it needs; a form not given falls to `other`). */
function thermostatsText(count: number, t: Translate, language: string): string {
  let category = "other";
  try {
    category = new Intl.PluralRules(localeOf(language)).select(count);
  } catch (error) {
    if (!(error instanceof RangeError)) throw error;
  }
  const params = { count: figure(count, language) };
  return (
    lookup(t, `dashboard.tile.thermostats.${category}`, params) ??
    lookup(t, "dashboard.tile.thermostats.other", params) ??
    params.count
  );
}

/** The plugin's answer where its votes may be shown: an answer that decides, and was worked out. */
function votingView(shown: Shown): View | null {
  if (shown.kind !== "view") return null;
  const view = shown.view;
  return view.answer === "defer" || view.reason === "evaluation_failed" ? null : view;
}

function noteOf(shown: Shown, voting: View | null, t: Translate): TileNote | null {
  if (shown.kind === "loading") return { text: t("dashboard.loading"), tone: "unknown" };
  if (shown.kind === "not_running") return { text: t("dashboard.tile.not_running"), tone: "warning" };
  if (shown.kind === "unreadable") return { text: t("dashboard.tile.unreadable"), tone: "unknown" };
  if (voting === null) {
    // An answer without a decision (it defers, or its last check failed): no votes to count on.
    const failed = shown.kind === "view" && shown.view.reason === "evaluation_failed";
    return { text: t(failed ? "dashboard.tile.unreadable" : "dashboard.tile.defer"), tone: "unknown" };
  }
  const used = voting.control === "active" || voting.control === "waiting";
  return used ? null : { text: t("dashboard.tile.not_used"), tone: "warning" };
}

/** A thermostat's part of the bar with the plugin's votes: off and unavailable by Home Assistant
 * first; then the plugin's request. A zone outside the boiler's control, or one the plugin has no
 * row for, asks for nothing; one it cannot read is "not known". */
function voteOf(thermostat: Thermostat, rows: ReadonlyMap<string, ZoneRow>): SegmentKind {
  if (thermostat.condition === "off" || thermostat.condition === "unavailable") return thermostat.condition;
  const row = thermostat.entryId === null ? undefined : rows.get(thermostat.entryId);
  if (row === undefined) return "none";
  if (row.state === null) return "unknown";
  // Only a request that counts is a vote: one that asks but is closed, still opening or held back is not.
  if (row.role === "counted" && row.state === "full") return "full";
  if (row.role === "counted" && row.state === "partial") return "half";
  return "none";
}

const VOTE_ORDER: readonly SegmentKind[] = ["full", "half", "none", "unknown", "off", "unavailable"];
const PLAIN_ORDER: readonly SegmentKind[] = ["heating", "idle", "off", "unavailable"];

/** The plugin's rows by zone id (the thermostat's configuration entry). */
function rowsOf(view: View | null): Map<string, ZoneRow> {
  const rows = new Map<string, ZoneRow>();
  for (const row of view?.zones ?? []) rows.set(row.id, row);
  return rows;
}

/** Every part of the bar that has a thermostat in it, in order. */
function segmentsOf(
  thermostats: readonly Thermostat[],
  voting: View | null,
  rows: ReadonlyMap<string, ZoneRow>,
  t: Translate,
): Segment[] {
  const counts = new Map<SegmentKind, number>();
  for (const thermostat of thermostats) {
    const kind: SegmentKind =
      voting !== null ? voteOf(thermostat, rows) : thermostat.condition;
    counts.set(kind, (counts.get(kind) ?? 0) + 1);
  }
  const order = voting !== null ? VOTE_ORDER : PLAIN_ORDER;
  return order
    .filter((kind) => (counts.get(kind) ?? 0) > 0)
    .map((kind) => ({ kind, count: counts.get(kind) ?? 0, label: t(`dashboard.tile.state.${kind}`) }));
}

/** "Together 1.5 votes, the boiler starts from 1": only where the plugin's answer is the one the boiler follows. */
function totalOf(voting: View | null, t: Translate, language: string): string | null {
  if (voting === null || voting.control !== "active" || voting.house === null) return null;
  const requests = voting.house.requests;
  const start = voting.limits.call_on;
  if (requests === null || start === null) return null;
  return t("dashboard.tile.total", { requests: figure(requests, language), call_on: figure(start, language) });
}

/** The alerts of every thermostat, errors first, then warnings; within a kind by the zone's name. */
function alertLinesOf(
  thermostats: readonly Thermostat[],
  rows: ReadonlyMap<string, ZoneRow>,
  t: Translate,
): AlertLine[] {
  const lines: AlertLine[] = [];
  for (const thermostat of thermostats) {
    const row = thermostat.entryId === null ? undefined : rows.get(thermostat.entryId);
    const zone = row?.title ?? thermostat.title;
    for (const id of thermostat.alerts) {
      const alert = lookup(t, `dashboard.tile.alert.${id}`);
      if (alert === null) continue; // a text this page lacks is not an alert it can word
      lines.push({ entityId: thermostat.entityId, kind: alertKind(id), id, zone, alert });
    }
  }
  const rank = (line: AlertLine): number => (line.kind === "error" ? 0 : 1);
  return lines.sort((a, b) => rank(a) - rank(b) || BY_NAME.compare(a.zone, b.zone));
}

/** What the tile says. `showTotal`: the line with the sum of the votes, for a page that has no
 * house tile; the house tile already gives it. */
export function tileCard(
  shown: Shown,
  thermostats: readonly Thermostat[],
  t: Translate,
  language: string,
  showTotal = false,
): TileCard {
  const voting = votingView(shown);
  const rows = rowsOf(voting);
  const segments = segmentsOf(thermostats, voting, rows, t);
  const heating = thermostats.filter((thermostat) => thermostat.condition === "heating").length;
  const barLabel =
    segments.length === 0
      ? null
      : t("dashboard.tile.bar", {
          parts: segments.map((one) => t("dashboard.tile.count_item", { label: one.label, n: one.count })).join(", "),
        });
  return {
    title: t("dashboard.tile.title"),
    head:
      thermostats.length === 0
        ? t("dashboard.tile.none")
        : t("dashboard.tile.head", { total: thermostatsText(thermostats.length, t, language), heating }),
    segments,
    barLabel,
    total: showTotal ? totalOf(voting, t, language) : null,
    note: noteOf(shown, voting, t),
    alerts: alertLinesOf(thermostats, rows, t),
  };
}

// ------------------------------------------------------------------------------------ the element

/** The texts in the user's language: the one of Home Assistant's profile first, then the dashboard's
 * `language` property, then the one last given to the catalogs (as the plugin's other widgets do). */
function languageOf(language: string | undefined, hass: Hass | undefined): string {
  return hass?.language || language || translations.language;
}

function translate(language: string): Translate {
  return (key, params) => translations.resolve(language, key, params);
}

const ICONS: Record<"error" | "warning", readonly string[]> = {
  error: ["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M12 7.5v5.5", "M12 16.5v.01"],
  warning: ["M12 4 21 19H3z", "M12 10v4", "M12 16.5v.01"],
};

function icon(kind: "error" | "warning"): TemplateResult {
  return html`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${ICONS[kind].map((d) => svg`<path d=${d}></path>`)}</svg>`;
}

const STYLES = css`
  :host {
    display: block;
    box-sizing: border-box;
    min-width: 0;
    padding: 16px;
    color: var(--primary-text-color);
  }
  h3 {
    margin: 0 0 8px;
    font-size: 1rem;
    font-weight: 600;
    line-height: 1.3;
    overflow-wrap: anywhere;
  }
  .stack {
    display: flex;
    flex-direction: column;
    gap: 8px;
    min-width: 0;
  }
  p {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .head {
    font-weight: 600;
  }
  .grey {
    color: var(--secondary-text-color);
  }
  .small {
    font-size: 13px;
    line-height: 1.35;
  }
  .warning-note {
    color: var(--warning-color);
  }
  .bar {
    display: flex;
    gap: 2px;
    height: 12px;
    overflow: hidden;
    border-radius: 6px;
  }
  .bar .part {
    min-width: 6px;
  }
  .part,
  .swatch {
    --heat: var(--state-climate-heat-color, var(--warning-color));
  }
  .full,
  .heating {
    background: var(--heat);
  }
  .half {
    background: repeating-linear-gradient(135deg, var(--heat) 0 3px, transparent 3px 6px);
    box-shadow: inset 0 0 0 1px var(--heat);
  }
  .none,
  .idle {
    background: var(--divider-color, var(--secondary-text-color));
  }
  .unknown {
    background: repeating-linear-gradient(90deg, var(--secondary-text-color) 0 2px, transparent 2px 5px);
  }
  .off {
    background: var(--disabled-text-color, var(--secondary-text-color));
  }
  .unavailable {
    background: transparent;
    box-shadow: inset 0 0 0 2px var(--error-color, var(--warning-color));
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 14px;
    font-size: 13px;
    color: var(--secondary-text-color);
  }
  .legend li {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .swatch {
    flex: none;
    width: 12px;
    height: 12px;
    border-radius: 3px;
  }
  .alerts {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  button.alert {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    width: 100%;
    margin: 0;
    padding: 2px 0;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    text-align: start;
    cursor: pointer;
  }
  button.alert .text {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  button.alert:hover .text,
  button.alert:focus-visible .text {
    text-decoration: underline;
  }
  button.alert:focus-visible {
    outline: 2px solid var(--primary-color);
    outline-offset: 2px;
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
  .alert.error .icon {
    color: var(--error-color, var(--warning-color));
  }
  .alert.warning .icon {
    color: var(--warning-color);
  }
`;

/** The thermostats of Versatile Thermostat, what they do now, and what is wrong with them. */
export class ZonesTile extends LitElement {
  static properties = {
    narrow: { attribute: false },
    language: { attribute: false },
    showTotal: { attribute: false },
  };

  /** The dashboard on a narrow screen, as it says: a phone. */
  declare narrow: boolean;
  /** The user's language, as the dashboard sets it. An ordinary writable property. */
  declare language: string | undefined;
  /** Say the sum of the votes: for a page without the house tile. Off: the plugin's house tile is
   * declared by the same module, without a condition, so it stands on every page this tile does. */
  declare showTotal: boolean;
  private current: Hass | undefined;
  private thermostats: Thermostat[] = [];
  private thermostatsKey = "[]";
  private readonly poll = new Poll(this);

  constructor() {
    super();
    this.narrow = false;
    this.language = undefined;
    this.showTotal = false;
  }

  /** Home Assistant's state, handed at each change of anything in the house. The tile asks nothing:
   * it reads the thermostats and draws only when they, or the language, changed. */
  get hass(): Hass | undefined {
    return this.current;
  }

  set hass(hass: Hass | undefined) {
    const before = languageOf(this.language, this.current);
    this.current = hass;
    const next = vtThermostats(hass);
    const key = JSON.stringify(next);
    const changed = key !== this.thermostatsKey || languageOf(this.language, hass) !== before;
    this.thermostats = next;
    this.thermostatsKey = key;
    if (changed) this.requestUpdate();
    this.poll.begin();
  }

  /** The thermostat's own dialog, which Home Assistant's frontend opens on this event. */
  private open(entityId: string): void {
    this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId } }));
  }

  render(): TemplateResult {
    const language = languageOf(this.language, this.current);
    const t = translate(language);
    const card = tileCard(this.poll.shown, this.thermostats, t, language, this.showTotal);
    return html`
      <h3>${card.title}</h3>
      <div class="stack">
        <p class="head">${card.head}</p>
        ${card.barLabel === null
          ? nothing
          : html`
              <div class="bar" role="img" aria-label=${card.barLabel}>
                ${card.segments.map((one) => html`<span class="part ${one.kind}" style=${`flex: ${one.count} 1 0`}></span>`)}
              </div>
              <ul class="legend" aria-hidden="true">
                ${card.segments.map(
                  (one) => html`<li><span class="swatch ${one.kind}"></span>${one.label} ${one.count}</li>`,
                )}
              </ul>
            `}
        ${card.total === null ? nothing : html`<p class="small">${card.total}</p>`}
        ${card.note === null
          ? nothing
          : html`<p class="small ${card.note.tone === "warning" ? "warning-note" : "grey"}">${card.note.text}</p>`}
        ${card.alerts.length === 0
          ? nothing
          : html`<ul class="alerts" aria-label=${t("dashboard.tile.alerts")}>
              ${card.alerts.map(
                (one) => html`<li>
                  <button
                    type="button"
                    class="alert ${one.kind}"
                    title=${t("dashboard.tile.alert_open")}
                    @click=${() => this.open(one.entityId)}
                  >
                    ${icon(one.kind)}<span class="text">${one.zone}: ${one.alert}</span>
                  </button>
                </li>`,
              )}
            </ul>`}
      </div>
    `;
  }

  static styles = STYLES;
}
