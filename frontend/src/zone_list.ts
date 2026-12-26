// The list of the zones, drawn by the tab's Overview and by the zones' card alike: each zone with the
// reason it gives and how far below its setpoint it is, in the answer's unit. `zoneRowsOf` is the
// wording as a pure function; `zoneList` only draws it. Every name is drawn as text, never as HTML and
// never inside a translated sentence. Nothing here reads Home Assistant or the dashboard's SDK.
import { css, html, nothing, type TemplateResult } from "lit";
import type { Shown } from "./answer";
import { localeOf, type Translate } from "./shared";
import { temperatureText, zoneCard } from "./wording";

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

/** The zones of an answer, by name, each with the words of the zone widget and its temperature.
 * `hideOff`: the zones that are switched off (`blocked` is `zone_off`) are left out; a zone that is
 * only blocked otherwise (its window open) stays. */
export function zoneRowsOf(shown: Shown, t: Translate, language: string, hideOff = false): ZoneListRow[] {
  if (shown.kind !== "view") return [];
  const view = shown.view;
  const byName = new Intl.Collator(localeOf(language));
  return view.zones
    .filter((zone) => !(hideOff && zone.state === "skipped" && zone.blocked === "zone_off"))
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

/** The list's styles; the page or card that draws it also takes the widgets' (`lines.ts`) for `.grey`. */
export const ZONE_LIST_STYLES = css`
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
  @container (max-width: 640px) {
    .zones li {
      grid-template-columns: minmax(0, 1fr);
    }
  }
`;
