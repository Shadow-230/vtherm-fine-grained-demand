// What the widgets, the tab's pages and the cards draw alike: a sentence with its icon and tone, the
// styles of those, and the lists of the zones that count. Nothing here reads Home Assistant or the
// dashboard's SDK (the cards' module imports this file), and every text is drawn as text, never as
// HTML (a zone's name is whatever its owner typed). Colours come from the theme's variables only;
// every state has an icon and words.
import { css, html, nothing, svg, type TemplateResult } from "lit";
import type { Shown } from "./answer";
import type { Translate } from "./shared";
import type { HouseCard, Line } from "./wording";

/** Where the repairs live in Home Assistant. */
export const REPAIRS_PATH = "/config/repairs";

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
export function line(one: Line, extra = ""): TemplateResult {
  return html`<div class="line ${one.tone} ${extra}">${icon(one.icon)}<span class="text">${one.text}</span></div>`;
}

/** The widgets' styles: the tab's page and the cards share those of the lines, icons and tones. */
export const STYLES = css`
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
`;

/** "Label: name, name" in grey; nothing for an empty list. */
function names(label: string, titles: readonly string[]): TemplateResult | typeof nothing {
  return titles.length === 0 ? nothing : html`<p class="grey small">${label}: ${titles.join(", ")}</p>`;
}

/** "Zones that count: 2 of 3: Kitchen (1200 W), Hall (0.1 °C missing)", by power first. */
export function zonesCounted(zones: NonNullable<HouseCard["zones"]>, t: Translate): TemplateResult {
  return html`<p class="counted">
    <strong>${t("dashboard.house.zones.counted", { n: zones.counted.length, m: zones.total })}</strong>${zones.counted
      .length === 0
      ? nothing
      : html`<span class="names">: ${zones.counted.join(", ")}</span>`}
  </p>`;
}

/** Which zones count and which do not, and why: the house widget's, the card's. Where the zones were
 * not checked (the last check failed) it says so; where there is no answer it draws nothing. */
export function zonesThatCount(card: HouseCard, shown: Shown, t: Translate): TemplateResult | typeof nothing {
  const zones = card.zones;
  if (zones === null) {
    return shown.kind === "view" ? html`<p class="grey small">${t("dashboard.house.zones.not_checked")}</p>` : nothing;
  }
  return html`
    ${zonesCounted(zones, t)}
    ${names(t("dashboard.house.zones.closed"), zones.closed)}
    ${names(t("dashboard.house.zones.head_off"), zones.headOff)}
    ${names(t("dashboard.house.zones.opening_unknown"), zones.openingUnknown)}
    ${names(t("dashboard.house.zones.held_open"), zones.heldOpen)}
    ${names(t("dashboard.house.zones.silent"), zones.silent)}
    ${names(t("dashboard.house.zones.no_way"), zones.noWay)}
    ${names(t("dashboard.house.zones.no_percent"), zones.noPercent)}
    ${names(t("dashboard.house.zones.no_power"), zones.noPower)}
    ${names(t("dashboard.house.zones.not_alone"), zones.notAlone)}
    ${names(t("dashboard.house.zones.unreadable"), zones.unreadable)}
  `;
}
