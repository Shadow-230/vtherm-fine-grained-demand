// The gauges: how near the boiler is to starting, one for each way of calling the home uses. A half circle
// filled by what the open zones of that way ask for together, in one colour, on a scale that never moves: from
// nothing to twice the start, so the line that starts the boiler always stands in the middle, before a call and
// all through it. By power the middle says the watts, the start is Versatile Thermostat's own power threshold,
// and a finer line beside it marks where the call ends; by temperature it says in words whether what is missing
// is enough. More than twice the start fills the arc whole; the words are always as it is. The two are never
// added: either one starts the boiler.
// The tab's Overview, the house widget and the boiler's card draw them. `gaugesOf` is their wording, a pure
// function; `gaugesDrawing` only draws them. Colours come from the theme's variables only; the filled part, the
// track, the start and the end differ by shape as well.
import { css, html, nothing, svg, type TemplateResult } from "lit";
import { type View, type Way, type ZoneRow } from "./answer";
import { wattsText, type Translate } from "./shared";
import { aloneLimit, decidesOf, runsOn } from "./wording";

/** What stands under a gauge, with the line it is said of drawn before it; `null`: of none. */
export interface Caption {
  line: "start" | "end" | null;
  text: string;
}

/** The gauge of one way. `filled`, `start` and `end` are places on the arc, from 0 (its left end) to 1. */
export interface Gauge {
  way: Way;
  /** "By power", "By temperature". */
  title: string;
  /** How much of the arc is filled; `null`: not known, and nothing is drawn. */
  filled: number | null;
  /** Where the boiler starts, also once it has; `null`: there is no such place, or another decides. */
  start: number | null;
  /** By power: where a call ends, short of its start and never so near it that the two lines would read as one;
   * `null`: at the start itself, only at nothing, not known, or while a call runs that the sum does not hold. */
  end: number | null;
  /** In the middle: "1820 W", or by temperature "too little"; "not known". */
  value: string;
  /** Under the gauge: by power from what the boiler starts and under what it stops, or that there is no
   * threshold; by temperature that it starts at the mark, and that the call goes on while a zone of it holds it.
   * Empty where the plugin's answer is not the one the boiler follows. */
  captions: Caption[];
  /** The same as one sentence; `null`: there is nothing under it. */
  caption: string | null;
  /** The whole gauge for a screen reader. */
  label: string;
}

export interface Gauges {
  /** Over them: how near the boiler is to starting, or, once it has run in a call the boiler follows, how long
   * that goes on (not while the heating is held off). */
  heading: string;
  /** By power first; only the ways the home's zones use. */
  list: Gauge[];
  /** Who decides instead, in the house tile's words, where the plugin's answer is not used. */
  why: string | null;
}

/** The right end of the arc, as a share of the start: always, so that a glance says how far it is. */
const TOP = 2;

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
  const ran = runsOn(view);
  const text = (key: string, params?: Record<string, string>): string => t(`dashboard.overview.gauge.${key}`, params);
  const title = t(`dashboard.way.${way === "percent" ? "power" : "temperature"}`);
  const threshold = view.house?.threshold_w ?? null;

  // The start in the unit of the sum; `per` is the arc's length for one of it.
  const begins = way === "percent" ? threshold : 1;
  // Without a threshold the arc is all the power these zones have.
  const whole = zones.reduce((all, zone) => all + (zone.power_w ?? 0), 0);
  const per = begins === null ? 1 / Math.max(whole, sum ?? 0, 1) : 1 / (TOP * begins);
  // Where a call by power ends; the plugin's own figure, so not known where it gives no answer.
  const hysteresis = view.answer === "defer" ? null : (view.house?.hysteresis_w ?? null);
  // In a call that the sum does not hold (a zone's own watts do, or the zones by temperature) it ends nothing:
  // the lines under the gauges say what does.
  const idle = ran && (view.house?.end_w ?? null) === null;
  const ends = way === "temperature" || threshold === null || hysteresis === null || idle ? null : Math.max(threshold - hysteresis, 0);

  const held = ran && zones.some((zone) => zone.holds);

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
    if (held) key = "warming";
    else if (sum === 0 && !zones.some((zone) => zone.state === "asks")) key = "nobody";
    value = text(key);
    said = text(`${key}_said`);
  }

  const start = active && begins !== null ? begins * per : null;
  // Two lines that touch read as one: the end's is never drawn nearer than that, and the words say the watts.
  const end = start !== null && ends !== null && ends > 0 && ends < (threshold ?? 0) ? Math.max(Math.min(ends * per, start - APART), 0) : null;
  // As the end's line may stand a little too low, the filled part keeps to the side of it where the sum is.
  let filled = sum === null ? null : Math.min(1, sum * per);
  if (filled !== null && sum !== null && end !== null && ends !== null) filled = sum < ends ? Math.min(filled, end) : Math.max(filled, end);
  const captions: Caption[] = [];
  if (active) {
    if (way === "temperature") {
      captions.push({ line: "start", text: text("start_temperature") });
      if (held) captions.push({ line: null, text: text("ran") });
    } else if (threshold !== null) {
      // Where a zone starts the boiler at fewer watts of its own, the threshold is that of the sum alone.
      const own = zones.some((zone) => aloneLimit(zone, view, language) !== null);
      captions.push({ line: "start", text: text(own ? "start_together" : "start_power", { power: wattsText(threshold, language) }) });
      // Where another zone holds the running call too, the boiler does not stop there: only the sum's hold ends.
      const others = ran && view.zones.some((zone) => zone.holds && (zone.way === "temperature" || zone.end_w !== null));
      let key: string | null = null;
      if (ends !== null && others) key = ends > 0 ? "ends_together" : null;
      else if (ends !== null) key = ends <= 0 ? "ends_at_nothing" : ends < threshold ? "ends_under" : "ends_at_start";
      if (key !== null) captions.push({ line: end === null ? null : "end", text: text(key, { power: wattsText(ends, language) }) });
    }
    // Where the plugin gives no answer of its own, the threshold may only be not known.
    else if (view.answer !== "defer") captions.push({ line: null, text: text("no_threshold") });
  }
  // The line by temperature is one to see; what it stands for is in the words already.
  const caption = captions.length === 0 ? null : captions.map((one) => one.text).join(", ");
  const heard = way === "temperature" ? (active && held ? text("ran") : null) : caption;
  return {
    way,
    title,
    filled,
    start,
    end,
    value,
    captions,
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
    heading: t(`dashboard.overview.${runsOn(view) && view.control === "active" ? "until" : "near"}`),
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

/** The arc: its centre and radius in the drawing's units. */
const CENTRE = 100;
const RADIUS = 78;
/** How far apart, as places on the arc, the lines of the start and of the end stand at least, to read as two. */
const APART = 8 / (Math.PI * RADIUS);

/** The size of the text in the middle, by its length: it stands inside the arc. */
const SIZES: readonly { upTo: number; size: string }[] = [
  { upTo: 5, size: "big" },
  { upTo: 6, size: "big words" },
  { upTo: 9, size: "big long" },
  { upTo: Infinity, size: "big longest" },
];

function gaugeDrawing(gauge: Gauge): TemplateResult {
  /** The arc from one place to another. */
  const arc = (from: number, to: number): string => {
    const [a, b] = [arcPoint(from, CENTRE, RADIUS), arcPoint(to, CENTRE, RADIUS)];
    return `M${a.x} ${a.y}A${RADIUS} ${RADIUS} 0 0 1 ${b.x} ${b.y}`;
  };
  const filled = gauge.filled ?? 0;
  /** A line across the arc at a place, `over` further than its width on both sides. */
  const across = (place: number, kind: string, over: number): TemplateResult => {
    const inner = arcPoint(place, CENTRE, RADIUS - 7 - over);
    const outer = arcPoint(place, CENTRE, RADIUS + 7 + over);
    return svg`<line class=${kind} x1=${inner.x} y1=${inner.y} x2=${outer.x} y2=${outer.y}></line>`;
  };
  const size = SIZES.find((one) => gauge.value.length <= one.upTo)?.size ?? "big";
  return html`<div class="gauge-one">
    <p class="gauge-title" aria-hidden="true">${gauge.title}</p>
    <svg class="gauge" viewBox="0 6 200 100" role="img" aria-label=${gauge.label}>
      <path class="track" d=${arc(0, 1)}></path>
      ${filled <= 0 ? nothing : svg`<path class="filled" d=${arc(0, filled)}></path>`}
      ${gauge.end === null ? nothing : svg`${across(gauge.end, "end-halo", 2)}${across(gauge.end, "end", 2)}`}
      ${gauge.start === null ? nothing : svg`${across(gauge.start, "halo", 6)}${across(gauge.start, "start", 6)}`}
      <text class=${size} x=${CENTRE} y="90" text-anchor="middle">${gauge.value}</text>
    </svg>
    ${gauge.captions.length === 0
      ? nothing
      : html`<p class="grey small gauge-caption" aria-hidden="true">
          ${gauge.captions.map((one) => html`<span>${one.line === null ? nothing : html`<i class=${one.line}></i>`}${one.text}</span> `)}
        </p>`}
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
  .gauge .end-halo,
  .gauge .halo {
    stroke: var(--ha-card-background, var(--card-background-color, #ffffff));
    stroke-width: 7;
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
  .gauge-caption {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 2px 14px;
  }
  .gauge-caption i {
    display: inline-block;
    height: 1em;
    margin-inline-end: 6px;
    vertical-align: -0.15em;
    border: 0 solid var(--primary-text-color);
  }
  .gauge-caption i.start {
    border-inline-start-width: 4px;
  }
  .gauge-caption i.end {
    border-inline-start-width: 2px;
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
  @media (forced-colors: active) {
    .gauge .track {
      stroke: GrayText;
      stroke-width: 2;
    }
    .gauge .big {
      fill: CanvasText;
    }
    .gauge .start,
    .gauge .end {
      stroke: CanvasText;
    }
    .gauge .halo,
    .gauge .end-halo {
      stroke: Canvas;
    }
  }
`;
