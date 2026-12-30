// The gauges: how near the boiler is to starting, one for each way of calling the home uses. A half circle
// filled by the open zones of that way, one piece for each, with the line that starts the boiler across it,
// before a call and all through it: below the line, at it and beyond. By power the middle says the watts the
// zones ask for together, the start is Versatile Thermostat's own power threshold, and a finer line marks where
// the call ends; by temperature it says in words whether what is missing is enough. The two are never added:
// either one starts the boiler. More than the arc holds fills it whole; the words are always as it is.
// The tab's Overview, the house widget and the boiler's card draw them. `gaugesOf` is their wording, a pure
// function; `gaugesDrawing` only draws them. Colours come from the theme's variables only; the filled part, the
// track, the start, the end and the joints differ by shape as well.
import { css, html, nothing, svg, type TemplateResult } from "lit";
import { zoneCounts, type View, type Way, type ZoneRow } from "./answer";
import { TOP_SHARE, wattsText, type Translate } from "./shared";
import { decidesOf } from "./wording";

/** The gauge of one way. `filled`, `joints`, `start` and `end` are places on the arc, from 0 (its left end) to 1. */
export interface Gauge {
  way: Way;
  /** "By power", "By temperature". */
  title: string;
  /** How much of the arc is filled; `null`: not known, and nothing is drawn. */
  filled: number | null;
  /** Where one zone's piece ends and the next one's begins: the largest piece first. */
  joints: number[];
  /** Where the boiler starts, also once it has; `null`: there is no such place, or another decides. */
  start: number | null;
  /** By power: where a call ends, short of its start; `null`: at the start itself, only at nothing, or not known. */
  end: number | null;
  /** In the middle: "1820 W", or by temperature "too little"; "not known". */
  value: string;
  /** Under the gauge: by power from what the boiler starts and under what it stops, or that there is no
   * threshold; by temperature that it starts at the mark, or that the call goes on; `null` where the plugin's answer is not the one the boiler follows. */
  caption: string | null;
  /** The whole gauge for a screen reader. */
  label: string;
}

export interface Gauges {
  /** By power first; only the ways the home's zones use. */
  list: Gauge[];
  /** Who decides instead, in the house tile's words, where the plugin's answer is not used. */
  why: string | null;
}

/** What a zone adds to its way's sum: watts, or its share of the start. */
function pieceOf(zone: ZoneRow): number {
  return (zone.way === "percent" ? zone.asked_w : zone.fill) ?? 0;
}

/** Where the pieces of the zones meet, the largest first, as places on the arc: `sum` is what they come to
 * together and `per` the arc's length for one of it. None where the pieces are not the sum: which zones it is
 * made of is not known then, and no guess is drawn. */
function jointsOf(zones: readonly ZoneRow[], sum: number, per: number): number[] {
  const pieces = zones
    .filter((zone) => zoneCounts(zone) || zone.role === "no_power")
    .map(pieceOf)
    .filter((piece) => piece > 0)
    .sort((a, b) => b - a);
  const total = pieces.reduce((all, piece) => all + piece, 0);
  // Each figure is rounded by itself.
  if (Math.abs(total - sum) > pieces.length + 0.01 * sum) return [];
  const joints: number[] = [];
  let end = 0;
  for (const piece of pieces.slice(0, -1)) {
    end += piece;
    if (end * per < Math.min(1, sum * per)) joints.push(end * per);
  }
  return joints;
}

/** The sum of a way; `null` where it is not known: no zone of it that is in use can be read, or a zone asks and
 * nobody knows for how much. A way whose zones are all switched off asks for nothing. */
function sumOf(view: View, zones: readonly ZoneRow[], way: Way): number | null {
  const house = view.house;
  if (house === null || view.answer === "defer") return null;
  if (view.reason === "no_zone_data" || view.reason === "vt_not_readable") return null;
  const used = zones.filter((zone) => zone.state !== "skipped");
  if (used.length === 0) return 0;
  const sum = way === "percent" ? house.asked_w : house.shortage_fill;
  if (sum === null || used.every((zone) => zone.state === null)) return null;
  if (sum <= 0 && way === "percent" && used.some((zone) => zone.role === "no_power" && zone.asked_w === null)) return null;
  return Math.max(0, sum);
}

function gaugeOf(view: View, way: Way, t: Translate, language: string): Gauge {
  const zones = view.zones.filter((zone) => zone.way === way);
  const sum = sumOf(view, zones, way);
  const active = view.control === "active";
  const ran = view.house?.ran === true;
  const text = (key: string, params?: Record<string, string>): string => t(`dashboard.overview.gauge.${key}`, params);
  const title = t(`dashboard.way.${way === "percent" ? "power" : "temperature"}`);
  const threshold = view.house?.threshold_w ?? null;

  let per = 1 / TOP_SHARE;
  if (way === "percent") {
    // Without a threshold the arc is all the power these zones have.
    const whole = zones.reduce((all, zone) => all + (zone.power_w ?? 0), 0);
    per = threshold !== null ? 1 / (TOP_SHARE * threshold) : 1 / Math.max(whole, sum ?? 0, 1);
  }
  const begins = way === "percent" ? threshold !== null : true;
  // Where a call by power ends; the plugin's own figure, so not known where it gives no answer.
  const hysteresis = view.answer === "defer" ? null : (view.house?.hysteresis_w ?? null);
  const ends = way === "temperature" || threshold === null || hysteresis === null ? null : Math.max(threshold - hysteresis, 0);

  let value: string;
  let said: string;
  if (sum === null) {
    value = text("unknown");
    said = value;
  } else if (way === "percent") {
    value = wattsText(sum, language);
    said = value;
  } else {
    // Once the boiler has run, the call goes on for its zones, however little is missing.
    let key = sum >= 1 ? "enough" : "little";
    if (ran && zones.some((zone) => zone.holds)) key = "warming";
    else if (sum === 0 && !zones.some((zone) => zone.state === "asks")) key = "nobody";
    value = text(key);
    said = text(`${key}_said`);
  }

  let caption: string | null = null;
  if (active) {
    if (way === "temperature") caption = text(ran ? "ran" : "start_temperature");
    else if (threshold !== null) {
      let key = "start_power";
      if (ends !== null) key = ends <= 0 ? "ends_at_nothing" : ends < threshold ? "ends_under" : "ends_at_start";
      caption = text(key, { power: wattsText(threshold, language), end: wattsText(ends, language) });
    }
    // Where the plugin gives no answer of its own, the threshold may only be not known.
    else if (view.answer !== "defer") caption = text("no_threshold");
  }
  // The mark by temperature is a line to see; what it stands for is in the words already.
  const heard = way === "temperature" && !ran ? null : caption;
  return {
    way,
    title,
    filled: sum === null ? null : Math.min(1, sum * per),
    joints: sum === null ? [] : jointsOf(zones, sum, per),
    start: active && begins ? 1 / TOP_SHARE : null,
    end: active && threshold !== null && ends !== null && ends > 0 && ends < threshold ? ends * per : null,
    value,
    caption,
    label: `${title}: ${[said, ...(heard === null ? [] : [heard])].join("; ")}`,
  };
}

/** The gauges for an answer; `null` where the answer has nothing to show (its last check failed, or no zone has
 * a way of calling). What the zones ask for is not known where the plugin defers or cannot read them.
 * The start and the end are marked while Versatile Thermostat follows the plugin (`control` `active`). */
export function gaugesOf(view: View, t: Translate, language: string): Gauges | null {
  if (view.house === null || view.reason === "evaluation_failed") return null;
  const ways = (["percent", "temperature"] as const).filter((way) => view.zones.some((zone) => zone.way === way));
  if (ways.length === 0) return null;
  return {
    list: ways.map((way) => gaugeOf(view, way, t, language)),
    why: view.control === "active" ? null : decidesOf(view.control, t).text,
  };
}

/** The gauges as a widget or a card draws them: `null` where nothing is known of any way, for the head says
 * why; where one of two is not known, it is shown as not known beside the other. */
export function knownGauges(gauges: Gauges | null): Gauges | null {
  return gauges !== null && gauges.list.some((one) => one.filled !== null) ? gauges : null;
}

/** The point on the arc at `place`, from its left end (0) to its right one (1). */
export function arcPoint(place: number, centre: number, radius: number): { x: number; y: number } {
  const angle = Math.PI * (1 - Math.min(1, Math.max(0, place)));
  return { x: centre + radius * Math.cos(angle), y: centre - radius * Math.sin(angle) };
}

/** The size of the text in the middle, by its length: it stands inside the arc. */
const SIZES: readonly { upTo: number; size: string }[] = [
  { upTo: 5, size: "big" },
  { upTo: 6, size: "big words" },
  { upTo: 9, size: "big long" },
  { upTo: Infinity, size: "big longest" },
];

function gaugeDrawing(gauge: Gauge): TemplateResult {
  const centre = 100;
  const radius = 78;
  const left = arcPoint(0, centre, radius);
  const right = arcPoint(1, centre, radius);
  const track = `M${left.x} ${left.y}A${radius} ${radius} 0 0 1 ${right.x} ${right.y}`;
  let filled = "";
  if (gauge.filled !== null && gauge.filled > 0) {
    const end = arcPoint(gauge.filled, centre, radius);
    filled = `M${left.x} ${left.y}A${radius} ${radius} 0 0 1 ${end.x} ${end.y}`;
  }
  /** A line across the arc at a place, `over` further than its width on both sides. */
  const across = (place: number, kind: string, over: number): TemplateResult => {
    const inner = arcPoint(place, centre, radius - 7 - over);
    const outer = arcPoint(place, centre, radius + 7 + over);
    return svg`<line class=${kind} x1=${inner.x} y1=${inner.y} x2=${outer.x} y2=${outer.y}></line>`;
  };
  const size = SIZES.find((one) => gauge.value.length <= one.upTo)?.size ?? "big";
  return html`<div class="gauge-one">
    <p class="gauge-title" aria-hidden="true">${gauge.title}</p>
    <svg class="gauge" viewBox="0 6 200 100" role="img" aria-label=${gauge.label}>
      <path class="track" d=${track}></path>
      ${filled === "" ? nothing : svg`<path class="filled" d=${filled}></path>`}
      ${gauge.joints.map((joint) => across(joint, "joint", 0))}
      ${gauge.end === null ? nothing : svg`${across(gauge.end, "end-halo", 1)}${across(gauge.end, "end", 1)}`}
      ${gauge.start === null ? nothing : svg`${across(gauge.start, "halo", 6)}${across(gauge.start, "start", 6)}`}
      <text class=${size} x=${centre} y="90" text-anchor="middle">${gauge.value}</text>
    </svg>
    ${gauge.caption === null ? nothing : html`<p class="grey small gauge-caption" aria-hidden="true">${gauge.caption}</p>`}
  </div>`;
}

/** The gauges drawn, side by side where there is room. `why`: say under them, as a sentence, why the answer
 * is not used; off where the page says so already. */
export function gaugesDrawing(gauges: Gauges, why = true): TemplateResult {
  return html`<div class="gauges">${gauges.list.map(gaugeDrawing)}</div>
    ${gauges.why === null || !why ? nothing : html`<p class="grey small why">${gauges.why}</p>`}`;
}

export const GAUGE_STYLES = css`
  .gauges {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 170px), 1fr));
    gap: 12px 24px;
    margin-bottom: 8px;
    min-width: 0;
  }
  .gauge-one {
    min-width: 0;
    text-align: center;
  }
  .gauge-title {
    margin-top: 6px;
    font-weight: 600;
    font-size: 0.9rem;
  }
  .gauge {
    display: block;
    width: 100%;
    max-width: 260px;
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
  .gauge .end-halo,
  .gauge .halo {
    stroke: var(--ha-card-background, var(--card-background-color, #ffffff));
    stroke-width: 7;
  }
  .gauge .joint {
    stroke-width: 1;
    stroke-opacity: 0.6;
  }
  .gauge .end-halo {
    stroke-width: 4;
  }
  .gauge .start,
  .gauge .end {
    stroke: var(--primary-text-color);
    stroke-width: 3;
  }
  .gauge .end {
    stroke-width: 1.5;
  }
  .gauge .big {
    fill: var(--primary-text-color);
    font-size: 30px;
    font-weight: 600;
  }
  .gauge .big.words {
    font-size: 26px;
  }
  .gauge .big.long {
    font-size: 23px;
  }
  .gauge .big.longest {
    font-size: 17px;
  }
`;
