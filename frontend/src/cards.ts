// The plugin's views as three cards for the user's own dashboards (Lovelace), beside the tab and the
// tiles of the VTherm Dashboard: the boiler (what the zones ask and why, the gauge of the points, the
// zones that count), the chart (the last hours) and the zones (each with its reason and its
// temperature). The plugin loads this module on every page of Home Assistant while it runs
// (`cards.py`), so the cards are in the card picker with no step of the user's.
//
// This module and the dashboard's (`dashboard.ts`) are two self-contained modules on one page. This
// one defines its own elements, each only where the page has none of that name yet, and carries no
// part of the dashboard's SDK as a value (types only): its texts come from `catalogs.ts`. It has no
// link to the tab's page; that belongs to the house tile alone.
//
// The cards only show; none changes anything. Each asks only what it draws (the answer, or the
// record), once when it is connected and has Home Assistant's state and then on its own tick, never
// at each change of `hass`; removed, it asks nothing and has no timer (`poll.ts`, `history.ts`).
// Every text is drawn as text, never as HTML (a title and a zone's name are whatever their owner
// typed). Colours come from the theme's variables only.
//
// Settings (`setConfig`): `title` (any card), `hours` (the chart: 1, 6 or 24) and `hide_off` (the
// zones). A setting of the wrong type or value is an error with a sentence in the user's language;
// keys that are not settings are left alone. Home Assistant's own form edits them (`getConfigForm`).
import type { Hass } from "@vtherm/dashboard-sdk";
import { LitElement, css, html, nothing, type TemplateResult } from "lit";
import type { VtBoiler } from "./boiler";
import { defineChart } from "./chart";
import { GAUGE_STYLES, gaugeDrawing, gaugeOf } from "./gauge";
import { FIRST_RANGE, HistoryPoll, RANGES } from "./history";
import { REPAIRS_PATH, STYLES, line, zonesThatCount } from "./lines";
import { Poll, REFRESH_MS } from "./poll";
import { formatted, languageOf, translate, type Translate } from "./shared";
import { houseCard } from "./wording";
import { ZONE_LIST_STYLES, zoneList, zoneRowsOf } from "./zone_list";

/** The cards' tag names, as Home Assistant's configuration names them (`type: custom:<tag>`). */
export const BOILER_CARD_TAG = "vtherm-zone-boiler-demand-boiler-card";
export const CHART_CARD_TAG = "vtherm-zone-boiler-demand-chart-card";
export const ZONES_CARD_TAG = "vtherm-zone-boiler-demand-zones-card";

/** Where the plugin's documentation is, for the card picker. */
export const DOCUMENTATION_URL = "https://github.com/Shadow-230/vtherm-zone-boiler-demand";

/** The three cards: the name each text is under (`dashboard.cards.<name>.title`). */
export type CardName = "boiler" | "chart" | "zones";

// ------------------------------------------------------------------------------------------ settings

/** What a card's settings come to once checked. A setting a card has none of is at its default. */
export interface CardSettings {
  /** The text the user gave; `null`: the card's own title. */
  title: string | null;
  /** The hours the chart opens on: 1, 6 or 24. */
  hours: number;
  /** The zones switched off are left out of the list. */
  hideOff: boolean;
}

export const DEFAULT_SETTINGS: CardSettings = { title: null, hours: FIRST_RANGE, hideOff: false };

/** The language of the page, as the card picker's texts are in it: the document's, then the
 * browser's, else English. A card has no Home Assistant state before it is drawn. */
export function pageLanguage(): string {
  return globalThis.document?.documentElement?.lang || globalThis.navigator?.language || "en";
}

/** The hours of a setting: one of the choices as a number or as the text a form's list gives
 * ("6"); `null` for anything else. */
export function hoursOf(value: unknown): number | null {
  if (typeof value === "number") return RANGES.find((hours) => hours === value) ?? null;
  if (typeof value === "string") return RANGES.find((hours) => String(hours) === value) ?? null;
  return null;
}

/** The settings of `config` that the card `name` has, checked; the others are not looked at. Throws an
 * `Error` with a sentence in `t`'s language for a config that is no object or a setting of the wrong
 * type or value. Nothing is needed but `type`; a setting left empty (`null`) is not given. */
export function settingsOf(name: CardName, config: unknown, t: Translate): CardSettings {
  if (typeof config !== "object" || config === null || Array.isArray(config)) {
    throw new Error(t("dashboard.cards.error.config"));
  }
  const given = config as Record<string, unknown>;
  const settings: CardSettings = { ...DEFAULT_SETTINGS };
  const title = given["title"];
  if (title !== undefined && title !== null) {
    if (typeof title !== "string") throw new Error(t("dashboard.cards.error.title"));
    if (title.trim() !== "") settings.title = title;
  }
  if (name === "chart" && given["hours"] !== undefined && given["hours"] !== null) {
    const hours = hoursOf(given["hours"]);
    if (hours === null) throw new Error(t("dashboard.cards.error.hours"));
    settings.hours = hours;
  }
  if (name === "zones" && given["hide_off"] !== undefined && given["hide_off"] !== null) {
    if (typeof given["hide_off"] !== "boolean") throw new Error(t("dashboard.cards.error.hide_off"));
    settings.hideOff = given["hide_off"];
  }
  return settings;
}

// ---------------------------------------------------------------------------------- the visual editor

/** One field of Home Assistant's form. */
export interface FormField {
  name: string;
  required?: boolean;
  default?: unknown;
  selector: Record<string, unknown>;
}

/** What `getConfigForm` gives Home Assistant: the fields, their labels and helpers in the user's language
 * as it is when they are asked for, and the check that turns the editor off for a config it cannot
 * edit (the YAML editor stays). */
export interface ConfigForm {
  schema: FormField[];
  computeLabel(schema: { name: string }): string | undefined;
  computeHelper(schema: { name: string }): string | undefined;
  assertConfig(config: unknown): void;
}

const LABELS: Readonly<Record<string, string>> = {
  title: "dashboard.cards.form.title",
  hours: "dashboard.cards.form.hours",
  hide_off: "dashboard.cards.form.hide_off",
};
const HELPERS: Readonly<Record<string, string>> = { title: "dashboard.cards.form.title_help" };

/** The form of a card: its title, and its own setting. The form is static and has no Home Assistant
 * state, so its language is the page's, asked when the label is wanted. */
export function formOf(name: CardName): ConfigForm {
  const words = (): Translate => translate(pageLanguage());
  const schema: FormField[] = [{ name: "title", selector: { text: {} } }];
  if (name === "chart") {
    const language = pageLanguage();
    const t = translate(language);
    schema.push({
      name: "hours",
      default: String(FIRST_RANGE),
      selector: {
        select: {
          mode: "dropdown",
          // A list gives its choice back as text: `hoursOf` reads it.
          options: RANGES.map((hours) => ({
            value: String(hours),
            label: t("dashboard.chart.duration.hours", { h: formatted(hours, language, 0) }),
          })),
        },
      },
    });
  }
  if (name === "zones") schema.push({ name: "hide_off", default: false, selector: { boolean: {} } });
  const text = (keys: Readonly<Record<string, string>>, field: { name: string } | null | undefined): string | undefined => {
    const name = field?.name ?? "";
    const key = Object.hasOwn(keys, name) ? keys[name] : undefined;
    return key === undefined ? undefined : words()(key);
  };
  return {
    schema,
    computeLabel: (field) => text(LABELS, field),
    computeHelper: (field) => text(HELPERS, field),
    assertConfig: (config) => void settingsOf(name, config, words()),
  };
}

// ----------------------------------------------------------------------------------------- the cards

/** The central boiler of Versatile Thermostat is not known to a card (it has no central context): the
 * wording's lines about it are left out, as on the tab's page. */
const NO_BOILER: VtBoiler = {
  present: false,
  state: "unknown",
  notReady: false,
  startsIn: null,
  count: null,
  countThreshold: null,
  power: null,
  powerThreshold: null,
  powerUnit: "",
  callers: null,
};

const CARD_STYLES = [
  STYLES,
  GAUGE_STYLES,
  ZONE_LIST_STYLES,
  css`
    :host {
      padding: 0;
    }
    .box {
      box-sizing: border-box;
      height: 100%;
      min-width: 0;
      padding: 16px;
      color: var(--primary-text-color);
      background: var(--ha-card-background, var(--card-background-color, #ffffff));
      border-radius: var(--ha-card-border-radius, 12px);
      border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color, #cccccc));
      box-shadow: var(--ha-card-box-shadow, none);
    }
    .gauge-block .gauge {
      max-width: 260px;
    }
  `,
];

/** What the three cards have alike: Home Assistant's state, the settings and the box. Each draws its own
 * part and asks its own. */
abstract class PluginCard extends LitElement {
  /** Which card it is: its texts and its settings. */
  protected abstract readonly name: CardName;
  protected settings: CardSettings = DEFAULT_SETTINGS;
  private current: Hass | undefined;

  /** Home Assistant's state, handed at each change. It asks nothing (the first state starts the card's
   * asking); it draws only when the language or the user's rights change. */
  get hass(): Hass | undefined {
    return this.current;
  }

  set hass(hass: Hass | undefined) {
    const before = languageOf(pageLanguage(), this.current);
    const admin = this.admin;
    this.current = hass;
    if (languageOf(pageLanguage(), hass) !== before || this.admin !== admin) this.requestUpdate();
    this.begin();
  }

  /** Whether the user may open Home Assistant's settings (Repairs): not where it says they may not. */
  protected get admin(): boolean {
    return this.current?.user?.is_admin !== false;
  }

  /** Start asking, once the card is connected and has Home Assistant's state. */
  protected abstract begin(): void;

  /** What the card is to draw inside its box under the title; `t` and `language` as the user has them. */
  protected abstract body(t: Translate, language: string): TemplateResult;

  /** Home Assistant gives the configuration; a wrong one is an error it shows in place of the card. */
  setConfig(config: unknown): void {
    this.settings = settingsOf(this.name, config, translate(languageOf(pageLanguage(), this.current)));
    this.requestUpdate();
  }

  /** The height in rows of 50 px, for a masonry dashboard. */
  getCardSize(): number {
    return 6;
  }

  /** The place in a sections dashboard: columns of 12, a multiple of 3. */
  getGridOptions(): { columns: number; rows: "auto"; min_columns: number } {
    return { columns: 12, rows: "auto", min_columns: 6 };
  }

  render(): TemplateResult {
    const language = languageOf(pageLanguage(), this.current);
    const t = translate(language);
    const title = this.settings.title ?? t(`dashboard.cards.${this.name}.title`);
    return html`<div class="box"><h3>${title}</h3>${this.body(t, language)}</div>`;
  }

  static styles = CARD_STYLES;
}

/** The house in a card: does the plugin ask for heat and why, the gauge of the points, which zones count,
 * and the active repairs on top. */
export class BoilerCard extends PluginCard {
  protected readonly name = "boiler";
  private readonly poll = new Poll(this);

  static getStubConfig(): Record<string, unknown> {
    return {};
  }

  static getConfigForm(): ConfigForm {
    return formOf("boiler");
  }

  protected begin(): void {
    this.poll.begin();
  }

  protected body(t: Translate, language: string): TemplateResult {
    const shown = this.poll.shown;
    const card = houseCard(shown, NO_BOILER, t, language);
    // Where the points are not known there is nothing to draw: the head says why.
    const known = shown.kind === "view" ? gaugeOf(shown.view, t, language) : null;
    const gauge = known === null || known.value === null ? null : known;
    return html`<div class="stack">
      ${card.repairs.map((text) => {
        const said = line({ icon: "warning", text, tone: "warning" });
        return this.admin ? html`<a class="repair" href=${REPAIRS_PATH}>${said}</a>` : said;
      })}
      ${line(card.head, "head")} ${card.why === null ? nothing : html`<p class="why">${card.why}</p>`}
      ${card.decides === null || card.decides.icon === "check" ? nothing : line(card.decides, "small")}
      ${gauge === null
        ? nothing
        : html`<div class="gauge-block"><h4>${t("dashboard.overview.votes")}</h4>${gaugeDrawing(gauge, false)}</div>`}
      ${card.limits.map((text) => html`<p class="grey small">${text}</p>`)}
      ${zonesThatCount(card, shown, t)}
    </div>`;
  }
}

/** The chart of the last hours in a card. */
export class ChartCard extends PluginCard {
  protected readonly name = "chart";
  private readonly history = new HistoryPoll(this, REFRESH_MS);

  static getStubConfig(): Record<string, unknown> {
    return {};
  }

  static getConfigForm(): ConfigForm {
    return formOf("chart");
  }

  protected begin(): void {
    this.history.begin();
  }

  protected body(t: Translate, language: string): TemplateResult {
    const stored = this.history.shown;
    if (stored.kind === "loading") return html`<p class="grey">${t("dashboard.loading")}</p>`;
    if (stored.kind === "not_running") {
      return html`${line({ icon: "warning", text: t("dashboard.not_running"), tone: "warning" })}`;
    }
    if (stored.kind === "unreadable") return html`<p class="grey">${t("dashboard.chart.unreadable")}</p>`;
    return html`<vtherm-zone-boiler-demand-chart
      .history=${stored.view}
      .hours=${this.settings.hours}
      .language=${language}
      .narrow=${false}
      .failed=${stored.failed || this.history.old}
    ></vtherm-zone-boiler-demand-chart>`;
  }

  getCardSize(): number {
    return 8;
  }
}

/** The list of the zones in a card, as on the tab's Overview. */
export class ZonesCard extends PluginCard {
  protected readonly name = "zones";
  private readonly poll = new Poll(this);

  static getStubConfig(): Record<string, unknown> {
    return {};
  }

  static getConfigForm(): ConfigForm {
    return formOf("zones");
  }

  protected begin(): void {
    this.poll.begin();
  }

  protected body(t: Translate, language: string): TemplateResult {
    const shown = this.poll.shown;
    // The plugin was removed, or its entry does not run: nothing to list, and nothing is guessed.
    if (shown.kind === "not_running") {
      return html`${line({ icon: "warning", text: t("dashboard.not_running"), tone: "warning" })}`;
    }
    const hideOff = this.settings.hideOff;
    return zoneList(shown, zoneRowsOf(shown, t, language, hideOff), t, hideOff);
  }

  getCardSize(): number {
    const shown = this.poll.shown;
    const zones = zoneRowsOf(shown, translate("en"), "en", this.settings.hideOff).length;
    return 2 + 2 * Math.max(1, zones);
  }
}

// ------------------------------------------------------------------------------- the card picker

/** The cards, each with the class that draws it. */
export const CARDS: readonly { name: CardName; tag: string; element: CustomElementConstructor }[] = [
  { name: "boiler", tag: BOILER_CARD_TAG, element: BoilerCard },
  { name: "chart", tag: CHART_CARD_TAG, element: ChartCard },
  { name: "zones", tag: ZONES_CARD_TAG, element: ZonesCard },
];

interface CardEntry {
  type: string;
  name: string;
  description: string;
  preview: boolean;
  documentationURL: string;
}

/** Define each element once, and the chart they draw: a page that holds the dashboard's module has
 * those already, and this module may be imported again. */
export function defineElements(): void {
  defineChart();
  for (const card of CARDS) {
    if (!customElements.get(card.tag)) customElements.define(card.tag, card.element);
  }
}

/** List each card in the card picker, once: `name` and `description` in the language of the page as it
 * is when the picker opens. Other cards' entries stay. */
export function listCards(language: () => string = pageLanguage): void {
  const listed = window as unknown as { customCards?: CardEntry[] };
  if (!Array.isArray(listed.customCards)) listed.customCards = [];
  for (const card of CARDS) {
    if (listed.customCards.some((entry) => entry?.type === card.tag)) continue;
    const entry = { type: card.tag, preview: true, documentationURL: DOCUMENTATION_URL } as CardEntry;
    Object.defineProperties(entry, {
      name: { enumerable: true, get: () => translate(language())(`dashboard.cards.${card.name}.title`) },
      description: { enumerable: true, get: () => translate(language())(`dashboard.cards.${card.name}.description`) },
    });
    listed.customCards.push(entry);
  }
}

defineElements();
listCards();
