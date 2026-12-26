// The gauge of the votes: a half circle filled up to the sum of the votes, with the start limit marked.
// The tab's Overview and the house widget both draw it. `gaugeOf` is its wording, a pure function;
// `gaugeDrawing` only draws it. Colours come from the theme's variables only; the fill, the track and
// the limit differ by shape as well.
import { css, html, nothing, svg, type TemplateResult } from "lit";
import type { View } from "./answer";
import { formatted, type Translate } from "./shared";
import { decidesOf } from "./wording";

const DASH = "—";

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

/** The gauge's drawing: the point on the arc for `value` of `max`, from the left (none) to the right. */
export function arcPoint(value: number, max: number, centre: number, radius: number): { x: number; y: number } {
  const angle = Math.PI * (1 - Math.min(1, Math.max(0, value / max)));
  return { x: centre + radius * Math.cos(angle), y: centre - radius * Math.sin(angle) };
}

/** The gauge drawn. `why`: say under it, as a sentence, why the votes are not used; off where the page says
 * so already. */
export function gaugeDrawing(gauge: Gauge, why = true): TemplateResult {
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
  </svg>${gauge.why === undefined || !why ? nothing : html`<p class="grey small why">${gauge.why}</p>`}`;
}

export const GAUGE_STYLES = css`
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
`;
