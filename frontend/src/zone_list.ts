// The list of the zones, drawn by the tab's Overview and by the zones' card alike: each zone with its
// temperature, and beside it what it asks for in its own way ("1200 W of 2000 W", "0.1 °C missing") or, where it
// does not count, why. `zoneRowsOf` is the wording as a pure function; `zoneList` only draws it. Every name is
// drawn as text, never as HTML and never inside a translated sentence. Nothing here reads Home Assistant or the
// dashboard's SDK.
import { css, html, nothing, type TemplateResult } from "lit";
import { zoneCounts, type Shown, type View, type ZoneRow } from "./answer";
import { localeOf, type Translate } from "./shared";
import { aloneLimit, askedText, problemText, temperatureText } from "./wording";

export interface ZoneListRow {
  id: string;
  /** Versatile Thermostat's name for the zone, as it is. */
  title: string;
  /** What it asks for, or why it does not count: "1200 W of 2000 W", "valve closed", "not known". */
  asks: string;
  /** It counts now: it is open and asks, or it is in the running call. */
  counts: boolean;
  /** Under it, one short line each: that it calls the boiler, from what it does alone, what it asks for
   * though it does not count. */
  under: string[];
  /** The zone's temperature and its setpoint, in the answer's unit. */
  temperature: string;
}

/** The roles of a zone that does not count, each with its words. */
const STATUS: readonly string[] = ["closed", "head_off", "opening_unknown", "held_open", "unsure", "no_way", "no_percent", "unreadable"];

/** What the row says of a zone beside its name. */
function saidOf(zone: ZoneRow, view: View, t: Translate, language: string): { asks: string; under: string[] } {
  const own = (key: string): string => t(`dashboard.overview.zone.${key}`);
  if (zone.state === "skipped") {
    const known = zone.blocked === "zone_off" || zone.blocked === "window_open" || zone.blocked === "cooling";
    return { asks: own(known ? `status.${zone.blocked}` : "status.skipped"), under: [] };
  }
  const role = zone.role ?? "unreadable";
  const asked = askedText(zone, view, t, language);
  if (STATUS.includes(role)) {
    const more = zone.problem !== null ? problemText(t, zone.problem) : zone.state === "asks" ? asked : null;
    return { asks: own(`status.${role}`), under: more === null ? [] : [more] };
  }
  if (role === "warm" || role === "quiet") return { asks: own("status.none"), under: [] };
  if (!["calls", "adds", "no_power"].includes(role)) return { asks: own("status.unknown"), under: [] };
  const under: string[] = [];
  const limit = aloneLimit(zone, view, language);
  if (role === "calls") under.push(own("calls"));
  // A zone with a figure of its own starts the boiler without the common threshold.
  if (zone.way === "percent" && zone.power_w !== null && limit === null && view.answer !== "defer" && view.house?.threshold_w === null) {
    under.push(own("no_threshold"));
  }
  if (!zone.may_call) under.push(own("not_alone"));
  else if (limit !== null) under.push(t("dashboard.overview.zone.alone", { limit }));
  return { asks: asked ?? own("status.unknown"), under };
}

/** The zones of an answer, by name, each with what it asks for and its temperature.
 * `hideOff`: the zones that are switched off (`blocked` is `zone_off`) are left out; a zone that is
 * only blocked otherwise (its window open) stays. */
export function zoneRowsOf(shown: Shown, t: Translate, language: string, hideOff = false): ZoneListRow[] {
  if (shown.kind !== "view") return [];
  const view = shown.view;
  const byName = new Intl.Collator(localeOf(language));
  return view.zones
    .filter((zone) => !(hideOff && zone.state === "skipped" && zone.blocked === "zone_off"))
    .sort((a, b) => byName.compare(a.title, b.title) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
    .map((zone) => ({
      id: zone.id,
      title: zone.title,
      ...saidOf(zone, view, t, language),
      counts: zoneCounts(zone),
      temperature: temperatureText(zone, view, t, language),
    }));
}

/** The list, or why there is none. `hideOff`: the zones switched off were left out of `rows`, so that
 * a list that is empty for that reason says so and not "no zone". */
export function zoneList(shown: Shown, rows: readonly ZoneListRow[], t: Translate, hideOff = false): TemplateResult {
  if (shown.kind === "loading") return html`<p class="grey">${t("dashboard.loading")}</p>`;
  if (shown.kind === "unreadable") return html`<p class="grey">${t("dashboard.unreadable")}</p>`;
  if (rows.length === 0) {
    // A check that failed has no zones to list: that is not "no zone", the zones were not checked.
    const failed = shown.kind === "view" && shown.view.reason === "evaluation_failed";
    const allOff = hideOff && shown.kind === "view" && shown.view.zones.length > 0;
    let key = "dashboard.overview.no_zones";
    if (failed) key = "dashboard.house.zones.not_checked";
    else if (allOff) key = "dashboard.cards.zones.none_on";
    return html`<p class="grey">${t(key)}</p>`;
  }
  return html`<ul class="zones">
    ${rows.map(
      (row) => html`<li>
        <div>
          <span class="name">${row.title}</span>
          <span class=${row.counts ? "asks counts" : "asks"}>${row.asks}</span>
        </div>
        <div class="more">
          <span class="temperature">${row.temperature}</span>
          ${row.under.length === 0 ? nothing : html`<span class="under">${row.under.map((text) => html`<span>${text}</span>`)}</span>`}
        </div>
      </li>`,
    )}
  </ul>`;
}

/** The list's styles; the page or card that draws it also takes the widgets' (`lines.ts`) for `.grey`. */
export const ZONE_LIST_STYLES = css`
  .zones {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .zones li {
    padding: 10px 0;
    min-width: 0;
    border-top: 1px solid var(--divider-color, #cccccc);
  }
  .zones li:first-child {
    border-top: 0;
  }
  .zones li > div {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0 12px;
    min-width: 0;
  }
  .zones li span {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .zones .name {
    flex: 1 1 8em;
    font-weight: 600;
  }
  .zones .asks,
  .zones .under {
    margin-left: auto;
    text-align: end;
  }
  .zones .asks,
  .zones .more {
    color: var(--secondary-text-color);
  }
  .zones .asks.counts {
    color: var(--primary-text-color);
    font-weight: 600;
  }
  .zones .more {
    font-size: 13px;
    line-height: 1.35;
  }
  .zones .under span {
    display: block;
  }
  /* Room for two columns: a figure stays near its name. */
  @container (min-width: 760px) {
    .zones {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      column-gap: 48px;
    }
    .zones li:nth-child(2) {
      border-top: 0;
    }
  }
`;
