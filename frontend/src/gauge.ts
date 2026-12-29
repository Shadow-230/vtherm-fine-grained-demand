// The gauge of the points: a half circle filled by the open zones, one piece for each, with the line that
// starts the boiler (100 points) across it. More than the arc holds fills it whole; the figure in the middle
// is always the points as they are.
// The tab's Overview, the house widget and the boiler's card draw it. `gaugeOf` is its wording, a pure
// function; `gaugeDrawing` only draws it. Colours come from the theme's variables only; the filled part, the
// track and the start differ by shape as well.
import { css, html, nothing, svg, type TemplateResult } from "lit";
import type { View } from "./answer";
import { START_POINTS, TOP_POINTS, pointsFigure, pointsText, pointsWord, type Translate } from "./shared";
import { decidesOf } from "./wording";

/** The gauge: a half circle from none to `max`, filled up to the points, the start marked. A figure that is
 * not known is `null`, and nothing is drawn for it. */
export interface Gauge {
  max: number;
  /** The points of the open zones together; `null`: not known. */
  value: number | null;
  /** Where one zone's piece ends and the next one's begins, in points: the largest piece first. */
  joints: number[];
  /** `START_POINTS` while the boiler has yet to start; `null`: no mark. */
  start: number | null;
  /** The points as a figure, "75", or "—"; and the word under it, "points", empty where not known. */
  valueText: string;
  unitText: string;
  /** Under the points: where the boiler starts, or that the call goes on; where the plugin's answer is not
   * the one the boiler follows, in the house tile's words who decides instead (and `why` is set). */
  caption: string;
  /** Set only where the answer is not used: the caption as a sentence, drawn under the gauge as text
   * (it is too long for the gauge's own line). */
  why?: string;
  /** The whole gauge for a screen reader. */
  label: string;
}

/** Where the pieces of the zones meet, the largest first, up to what the arc shows of `value`. */
function jointsOf(view: View, value: number): number[] {
  const pieces = view.zones.map((zone) => zone.points ?? 0).filter((points) => points > 0);
  const joints: number[] = [];
  let end = 0;
  for (const piece of pieces.sort((a, b) => b - a).slice(0, -1)) {
    end += piece;
    if (end < Math.min(value, TOP_POINTS)) joints.push(end);
  }
  return joints;
}

/** The gauge for an answer; `null` where the answer has nothing to show (the plugin gives none, or its
 * last check failed). The points are not known (`null`, a dash) where the plugin defers, or has no zone
 * data though there are zones. The start is marked only while Versatile Thermostat follows the plugin
 * (`control` `active`) and the boiler has not run in the call: after that the call ends by its zones. */
export function gaugeOf(view: View, t: Translate, language: string): Gauge | null {
  if (view.house === null || view.reason === "evaluation_failed") return null;
  const unknown = view.answer === "defer" || (view.reason === "no_zone_data" && view.zones.length > 0);
  const value = unknown ? null : view.house.points;
  const active = view.control === "active";
  const ran = view.house.ran;
  const start = active && !ran ? START_POINTS : null;
  let caption: string;
  if (!active) caption = decidesOf(view.control, t).text;
  else if (ran) {
    const n = view.zones.filter((zone) => zone.holds).length;
    caption = t("dashboard.overview.gauge.ran", { n });
  } else caption = t("dashboard.overview.gauge.start", { n: START_POINTS });
  const label =
    value === null
      ? t("dashboard.overview.gauge.aria_unknown")
      : t("dashboard.overview.gauge.aria", { value: pointsText(value, t, language), why: caption });
  const gauge = {
    max: TOP_POINTS,
    value,
    joints: value === null ? [] : jointsOf(view, value),
    start,
    valueText: pointsFigure(value, language),
    unitText: value === null ? "" : pointsWord(value, t, language),
    caption,
    label,
  };
  return active ? gauge : { ...gauge, why: caption };
}

/** The gauge's drawing: the point on the arc for `value` of `max`, from the left (none) to the right. */
export function arcPoint(value: number, max: number, centre: number, radius: number): { x: number; y: number } {
  const angle = Math.PI * (1 - Math.min(1, Math.max(0, value / max)));
  return { x: centre + radius * Math.cos(angle), y: centre - radius * Math.sin(angle) };
}

/** The gauge drawn. `why`: say under it, as a sentence, why the answer is not used; off where the page says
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
  /** A line across the arc at so many points, `over` further than its width on both sides. */
  const across = (points: number, kind: string, over: number): TemplateResult => {
    const inner = arcPoint(points, gauge.max, centre, radius - 7 - over);
    const outer = arcPoint(points, gauge.max, centre, radius + 7 + over);
    return svg`<line class=${kind} x1=${inner.x} y1=${inner.y} x2=${outer.x} y2=${outer.y}></line>`;
  };
  let mark: TemplateResult | typeof nothing = nothing;
  if (gauge.start !== null) {
    const words = arcPoint(gauge.start, gauge.max, centre, radius + 17);
    mark = svg`${across(gauge.start, "halo", 6)}${across(gauge.start, "start", 6)}
      <text class="mark" x=${words.x} y=${words.y + 3}>${gauge.start}</text>`;
  }
  return html`<svg class="gauge" viewBox="0 0 200 125" role="img" aria-label=${gauge.label}>
    <path class="track" d=${track}></path>
    ${filled === "" ? nothing : svg`<path class="filled" d=${filled}></path>`}
    ${gauge.joints.map((joint) => across(joint, "joint", 0))} ${mark}
    <text class="big" x=${centre} y="78" text-anchor="middle">${gauge.valueText}</text>
    <text class="unit" x=${centre} y="95" text-anchor="middle">${gauge.unitText}</text>
    ${gauge.why === undefined ? svg`<text class="small" x=${centre} y="118" text-anchor="middle">${gauge.caption}</text>` : nothing}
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
  .gauge .joint,
  .gauge .halo {
    stroke: var(--ha-card-background, var(--card-background-color, #ffffff));
    stroke-width: 2;
  }
  .gauge .halo {
    stroke-width: 7;
  }
  .gauge .start {
    stroke: var(--primary-text-color);
    stroke-width: 3;
  }
  .gauge .big {
    fill: var(--primary-text-color);
    font-size: 30px;
    font-weight: 600;
  }
  .gauge .unit {
    fill: var(--primary-text-color);
    font-size: 13px;
  }
  .gauge .mark {
    fill: var(--primary-text-color);
    font-size: 12px;
    font-weight: 600;
  }
  .gauge .small {
    fill: var(--secondary-text-color);
    font-size: 12px;
  }
`;
