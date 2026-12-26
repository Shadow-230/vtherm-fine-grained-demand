// The chart of the tab, over the last hour, six hours or day (plan J §D.4): the votes with the start
// limit as it was then, under it one bar for each zone and one for the boiler's call, and, with the power criterion on, a second
// small chart. Drawn by hand as SVG; what is drawn comes from `history.ts` (the model, pure), so
// this file only sets the model on a scale.
//
// Rules of the drawing:
// - Colours come from Home Assistant's theme variables only, so light and dark both read; no
//   meaning rests on colour: every kind has its own pattern or shape (a full vote is a tall solid
//   bar, half a vote a short striped one, one that asks but does not count an outline with dots,
//   "no data" an even pale ground with its words, "Versatile Thermostat decided" horizontal lines), and the legend
//   says each in words.
// - The time axis begins where the record does, when that is later than the chosen hours.
// - The start limit is drawn last, on a halo of the card's colour, and names itself.
// - A gap, a stretch before the record and an unknown value are drawn as "no data", never as zero.
// - Every moment has words: a tap, a click, a mouse over the chart or the arrow keys put a cursor on
//   it and the text below says the votes, the limits, who decided, each zone and the call; the plot is
//   a slider (no live region) whose value text is the same words; each bar also has its summary of
//   how long each state lasted, for a screen reader.
// - What does not depend on the cursor is drawn once for a record, a width, a layout and a language;
//   a move of the cursor redraws only its line and the words.
// - A record older than two reads, for whatever reason, says its own time (with its day) where "now"
//   would stand, and in the note.
// - Every name is drawn as text. The chart is as wide as its place (it is measured), so the text
//   stays readable on a phone; a bar of more stretches than pixels is drawn by pixel columns (the
//   words keep the exact stretches).
// - The element removes its observer when it is disconnected; it has no timer of its own.
import { LitElement, css, html, nothing, svg, type PropertyValues, type TemplateResult } from "lit";
import {
  FIRST_RANGE,
  RANGES,
  callWords,
  dayClockText,
  modelOf,
  powerScale,
  readoutAt,
  readoutText,
  reducedCall,
  reducedZone,
  summaryOf,
  spanAt,
  tickStep,
  ticksOf,
  votesScale,
  windowOf,
  zoneWords,
  type CallKind,
  type HistoryModel,
  type HistoryView,
  type Readout,
  type Span,
  type VotesSpan,
  type ZoneKind,
  knownFrom,
} from "./history";
import { formatted, translate } from "./shared";

/** The element's tag name. */
export const CHART_TAG = "vtherm-fine-grained-demand-chart";

const PAD_LEFT = 36;
const PAD_RIGHT = 12;
const MIN_WIDTH = 240;
const DEFAULT_WIDTH = 640;
const VOTES_HEIGHT = 170;
const VOTES_HEIGHT_NARROW = 140;
const VOTES_HEIGHT_COMPACT = 110;
const POWER_HEIGHT = 84;
const BAR_HEIGHT = 36;
/** A bar's own place in its row: its top, its bottom, and the top of one of half the height. */
const BAR_TOP = 3;
const BAR_BOTTOM = 33;
const BAR_MIDDLE = 18;
/** The narrowest a stretch is drawn, and the narrowest that holds the words "no data". */
const LEAST_MARK = 1.5;
const LEAST_WORDS = 90;
/** Under this width the chart has fewer hour marks and is lower. */
const SLIM_WIDTH = 480;
/** The room the start limit's words need, in pixels. */
const LIMIT_WORDS = 170;
const AXIS_HEIGHT = 22;
/** The width of a character of the time axis, at most on average. */
const AXIS_CHAR = 7;
const PLOT_TOP = 8;
const PLOT_BOTTOM = 8;
/** The cursor's steps with the arrow keys and with Page Up and Page Down, seconds, for a window up to so long. */
const STEPS: readonly { upTo: number; step: number; big: number }[] = [
  { upTo: 3600, step: 60, big: 600 },
  { upTo: 6 * 3600, step: 300, big: 1800 },
  { upTo: Infinity, step: 900, big: 3600 },
];

let nextChart = 0;

/** A coordinate with one decimal: enough for the screen, short in the path. */
const px = (value: number): number => Math.round(value * 10) / 10;

/** The patterns that tell the kinds apart without colour. Each svg has its own, under its own ids. */
function patterns(id: string): TemplateResult {
  return svg`<defs>
    <pattern id="${id}-half" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="2.5" height="5" class="fill-heat"></rect>
    </pattern>
    <pattern id="${id}-dots" width="4" height="4" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="0.9" class="fill-heat"></circle>
    </pattern>
    <pattern id="${id}-vt" width="6" height="6" patternUnits="userSpaceOnUse">
      <path d="M0 3 H6" class="line-grey"></path>
    </pattern>
  </defs>`;
}

/** The step line of a value that holds over each span; it is broken where there is no value. */
export function stepPath(
  spans: readonly VotesSpan[],
  value: (span: VotesSpan) => number | null,
  x: (time: number) => number,
  y: (value: number) => number,
): string {
  let path = "";
  let open = false;
  for (const span of spans) {
    const v = value(span);
    if (v === null) {
      open = false;
      continue;
    }
    path += open ? `V${px(y(v))}H${px(x(span.to))}` : `M${px(x(span.from))} ${px(y(v))}H${px(x(span.to))}`;
    open = true;
  }
  return path;
}

/** The area under the same step line, one closed shape for each unbroken run. */
export function stepArea(
  spans: readonly VotesSpan[],
  value: (span: VotesSpan) => number | null,
  x: (time: number) => number,
  y: (value: number) => number,
  base: number,
): string {
  let path = "";
  let open = false;
  for (const span of spans) {
    const v = value(span);
    if (v === null) {
      if (open) path += `V${px(base)}Z`;
      open = false;
      continue;
    }
    path += open
      ? `V${px(y(v))}H${px(x(span.to))}`
      : `M${px(x(span.from))} ${px(base)}V${px(y(v))}H${px(x(span.to))}`;
    open = true;
  }
  if (open) path += `V${px(base)}Z`;
  return path;
}

const STYLES = css`
  :host {
    display: block;
    min-width: 0;
    --fgd-heat: var(--state-climate-heat-color, var(--warning-color, #ff9800));
    --fgd-grey: var(--secondary-text-color, #727272);
    --fgd-line: var(--divider-color, #cccccc);
    --fgd-ground: var(--ha-card-background, var(--card-background-color, #ffffff));
    color: var(--primary-text-color);
  }
  .plot {
    position: relative;
    min-width: 0;
    outline: none;
  }
  .plot:focus-visible {
    outline: 2px solid var(--primary-color);
    outline-offset: 2px;
  }
  svg {
    display: block;
    max-width: 100%;
    overflow: hidden;
  }
  .fill-heat {
    fill: var(--fgd-heat);
  }
  .line-grey {
    stroke: var(--fgd-grey);
    stroke-width: 1;
    fill: none;
    opacity: 0.7;
  }
  .grid {
    stroke: var(--fgd-line);
    stroke-width: 1;
    fill: none;
  }
  .axis-text {
    fill: var(--secondary-text-color);
    font-size: 11px;
  }
  .votes-area {
    fill: var(--fgd-heat);
    opacity: 0.22;
  }
  .votes-line {
    stroke: var(--fgd-heat);
    stroke-width: 1.5;
    fill: none;
    stroke-linejoin: round;
  }
  .limit-on {
    stroke: var(--primary-text-color);
    stroke-width: 2.5;
    stroke-dasharray: 9 4;
    fill: none;
  }
  .halo {
    stroke: var(--fgd-ground);
    stroke-width: 4;
    fill: none;
    opacity: 0.85;
  }
  .limit-text {
    fill: var(--primary-text-color);
    stroke: var(--fgd-ground);
    stroke-width: 4;
    stroke-linejoin: round;
    paint-order: stroke;
    font-size: 12px;
    font-weight: 600;
  }
  .nodata {
    fill: var(--fgd-grey);
    opacity: 0.13;
  }
  .limit-off {
    stroke: var(--primary-text-color);
    stroke-width: 1.5;
    stroke-dasharray: 1.5 3;
    fill: none;
    opacity: 0.8;
  }
  .band-vt {
    opacity: 0.9;
  }
  .heat {
    fill: var(--fgd-heat);
  }
  .outline {
    stroke: var(--fgd-heat);
    stroke-width: 1.5;
  }
  .baseline {
    fill: var(--fgd-grey);
  }
  .cursor {
    stroke: var(--primary-text-color);
    stroke-width: 1;
    fill: none;
  }
  .row-label {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0 12px;
    margin: 8px 0 2px;
    font-size: 13px;
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .row-label span {
    min-width: 0;
  }
  .row-state {
    font-weight: 400;
    color: var(--secondary-text-color);
  }
  .ranges {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin: 0 0 6px;
  }
  .ranges button {
    min-height: 36px;
    padding: 0 14px;
    border: 0;
    border-radius: 999px;
    background: var(--secondary-background-color, rgba(0, 0, 0, 0.06));
    color: var(--primary-text-color);
    font: inherit;
    font-size: 13px;
    font-weight: 600;
    white-space: nowrap;
    cursor: pointer;
  }
  .ranges button[aria-pressed="true"] {
    background: var(--primary-color);
    color: var(--text-primary-color, #ffffff);
  }
  .ranges button:focus-visible {
    outline: 2px solid var(--primary-color);
    outline-offset: 2px;
  }
  .note {
    margin: 0 0 6px;
    font-size: 13px;
    color: var(--secondary-text-color);
  }
  .title {
    margin: 10px 0 4px;
    font-size: 0.9rem;
    font-weight: 600;
  }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 16px;
    margin: 10px 0 0;
    padding: 0;
    list-style: none;
    font-size: 13px;
    color: var(--secondary-text-color);
  }
  .legend li {
    display: flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
  }
  .sw {
    flex: none;
    box-sizing: border-box;
    width: 22px;
    height: 14px;
    --heat: var(--fgd-heat);
  }
  .sw.full {
    background: var(--heat);
  }
  .sw.half {
    background: repeating-linear-gradient(135deg, var(--heat) 0 2px, transparent 2px 5px);
    border: 1px solid var(--heat);
  }
  .sw.uncounted {
    background: radial-gradient(circle, var(--heat) 0 1px, transparent 1.5px) 0 0 / 4px 4px;
    border: 1.5px solid var(--heat);
  }
  .sw.none {
    height: 2px;
    background: var(--fgd-grey);
  }
  .sw.nodata {
    background: var(--fgd-grey);
    opacity: 0.3;
  }
  .sw.vt {
    background: repeating-linear-gradient(0deg, var(--fgd-grey) 0 1px, transparent 1px 6px);
    border: 1px solid var(--fgd-line);
  }
  .sw.line {
    height: 0;
    border-top: 2px solid var(--heat);
  }
  .sw.dashed {
    height: 0;
    border-top: 3px dashed var(--primary-text-color);
  }
  .sw.dotted {
    height: 0;
    border-top: 2px dotted var(--primary-text-color);
  }
  .readout ul {
    margin: 0;
    padding: 0;
    list-style: none;
    font-size: 13px;
    line-height: 1.5;
  }
  .about {
    margin: 0 0 4px;
    font-size: 13px;
    color: var(--secondary-text-color);
  }
  .readout li {
    overflow-wrap: anywhere;
  }
  .hint {
    margin: 10px 0 0;
    font-size: 13px;
    color: var(--secondary-text-color);
  }
  .empty {
    margin: 8px 0;
    color: var(--secondary-text-color);
  }
`;

/** The chart of a record. It takes the record (`history`), the language and whether the
 * screen is narrow, and draws nothing while it has no record. */
export class HistoryChart extends LitElement {
  static properties = {
    history: { attribute: false },
    language: { attribute: false },
    narrow: { attribute: false },
    failed: { attribute: false },
    compact: { attribute: false },
    width: { state: true },
    cursor: { state: true },
    hours: { attribute: false },
  };

  declare history: HistoryView | null;
  declare language: string;
  declare narrow: boolean;
  /** The last refresh failed, or is long overdue: the record is older than it looks. */
  declare failed: boolean;
  private declare width: number;
  /** The moment the reader put the cursor on (UTC seconds), or `null`. */
  private declare cursor: number | null;
  /** Only the votes, the call and the time axis, over the hours shown first: a picture for a widget, with
   * nothing to choose. */
  declare compact: boolean;
  /** The hours on show: 1, 6 or 24, and 6 where not given. It is where the chart opens (the card's
   * setting), and the reader's own choice with the buttons writes it too. A value that is none of
   * those is read as 6. */
  declare hours: number;
  /** The whole record: the words of a moment read it. */
  private whole: HistoryModel | null = null;
  /** The part of it on show: what is drawn. */
  private model: HistoryModel | null = null;
  /** The record the model was made of. */
  private modelFor: HistoryView | null = null;
  /** The drawings that do not depend on the cursor, by name, and the key they were made for. */
  private readonly drawings = new Map<string, unknown>();
  private cacheKey: readonly unknown[] = [];
  private observer: ResizeObserver | undefined;
  private readonly uid = ++nextChart;

  constructor() {
    super();
    this.history = null;
    this.language = "en";
    this.narrow = false;
    this.failed = false;
    this.compact = false;
    this.width = DEFAULT_WIDTH;
    this.cursor = null;
    this.hours = FIRST_RANGE;
  }

  /** The hours on show: `hours` where it is one of the choices, else the first. */
  private get range(): number {
    return RANGES.includes(this.hours) ? this.hours : FIRST_RANGE;
  }

  connectedCallback(): void {
    super.connectedCallback();
    if (typeof ResizeObserver === "undefined") return;
    this.observer = new ResizeObserver(() => this.measure());
    this.observer.observe(this);
  }

  disconnectedCallback(): void {
    this.observer?.disconnect();
    this.observer = undefined;
    super.disconnectedCallback();
  }

  /** The width of the place the chart has, so that its text keeps its size. */
  private measure(): void {
    const width = Math.floor(this.clientWidth);
    if (width > 0) this.width = Math.max(MIN_WIDTH, width);
  }

  protected willUpdate(changed: PropertyValues): void {
    this.hours = this.range; // anything but a choice is the first one
    const anew = changed.has("history") && this.history !== this.modelFor;
    if (anew) {
      this.modelFor = this.history;
      this.whole = this.history === null ? null : modelOf(this.history);
    }
    if (anew || changed.has("hours")) this.model = this.whole === null ? null : windowOf(this.whole, this.range);
    // A moment that is no longer on show has no cursor.
    if (this.cursor !== null && this.model !== null && this.cursor < this.model.from) this.cursor = null;
  }

  // ----------------------------------------------------------------------------------- the cursor

  /** Little room: the dashboard says so, or the chart stands in a narrow column or card. */
  private get slim(): boolean {
    return this.narrow || this.width < SLIM_WIDTH;
  }

  private get plotWidth(): number {
    return this.width - PAD_LEFT - PAD_RIGHT;
  }

  private x(time: number): number {
    const model = this.model;
    if (model === null) return PAD_LEFT;
    return PAD_LEFT + ((time - model.from) / (model.to - model.from)) * this.plotWidth;
  }

  private timeAt(clientX: number): number | null {
    const model = this.model;
    const plot = this.renderRoot.querySelector(".plot");
    if (model === null || plot === null) return null;
    const x = clientX - plot.getBoundingClientRect().left;
    const share = Math.min(1, Math.max(0, (x - PAD_LEFT) / this.plotWidth));
    return model.from + share * (model.to - model.from);
  }

  private pick(event: MouseEvent): void {
    const time = this.timeAt(event.clientX);
    if (time !== null) this.cursor = time;
  }

  private hover(event: PointerEvent): void {
    if (event.pointerType === "mouse") this.pick(event);
  }

  private move(event: KeyboardEvent): void {
    const model = this.model;
    if (model === null) return;
    const at = this.cursor ?? model.to;
    const length = model.to - model.from;
    const { step, big } = STEPS.find((one) => length <= one.upTo) ?? { step: 900, big: 3600 };
    let next: number | null = null;
    if (event.key === "ArrowLeft" || event.key === "ArrowDown") next = at - step;
    else if (event.key === "ArrowRight" || event.key === "ArrowUp") next = at + step;
    else if (event.key === "PageDown") next = at - big;
    else if (event.key === "PageUp") next = at + big;
    else if (event.key === "Home") next = model.from;
    else if (event.key === "End") next = model.to;
    else if (event.key === "Escape") {
      this.cursor = null;
      return;
    }
    if (next === null) return;
    event.preventDefault();
    this.cursor = Math.min(model.to, Math.max(model.from, next));
  }

  // ------------------------------------------------------------------------------------- drawing

  /** The lines across the chart at each tick of the time axis. */
  private verticals(model: HistoryModel, top: number, bottom: number): TemplateResult[] {
    return this.ticks(model).map(
      (tick) => svg`<line class="grid" x1=${px(this.x(tick.at))} x2=${px(this.x(tick.at))} y1=${top} y2=${bottom}></line>`,
    );
  }

  private ticks(model: HistoryModel): { at: number; label: string }[] {
    return ticksOf(model.from, model.to, tickStep(model.from, model.to, this.slim ? 4 : 6), this.language);
  }

  /** A stretch without data: an even pale ground, with its words where they fit. */
  private noData(one: { from: number; to: number }, top: number, height: number): TemplateResult {
    const x0 = this.x(one.from);
    const width = Math.max(LEAST_MARK, this.x(one.to) - x0);
    const words = translate(this.language)("dashboard.chart.legend.nodata");
    return svg`<rect class="nodata" x=${px(x0)} y=${top} width=${px(width)} height=${height}></rect>
      ${width < LEAST_WORDS ? nothing : svg`<text class="axis-text" x=${px(x0 + width / 2)} y=${px(top + height / 2 + 4)} text-anchor="middle">${words}</text>`}`;
  }

  private cursorLine(top: number, bottom: number): TemplateResult | typeof nothing {
    if (this.cursor === null) return nothing;
    const at = px(this.x(this.cursor));
    return svg`<line class="cursor" x1=${at} x2=${at} y1=${top} y2=${bottom}></line>`;
  }

  /** The votes, the two limits as they were, and who decided. */
  private votesChart(model: HistoryModel, t: ReturnType<typeof translate>): TemplateResult {
    const height = this.compact ? VOTES_HEIGHT_COMPACT : this.slim ? VOTES_HEIGHT_NARROW : VOTES_HEIGHT;
    const top = PLOT_TOP;
    const bottom = height - PLOT_BOTTOM;
    // What does not depend on the cursor is drawn once per record, width, layout and language.
    const body = this.cached("votes", () => {
      const scale = votesScale(model.votes);
      const y = (value: number): number => bottom - (value / scale.max) * (bottom - top);
      const x = (time: number): number => this.x(time);
      const id = `fgd${this.uid}-votes`;
      const votes = (span: VotesSpan): number | null => (span.gap ? null : span.votes);
      // The plugin's limits moved the boiler only while the plugin decided: elsewhere they are not drawn.
      const limit = (pick: (span: VotesSpan) => number | null) => (span: VotesSpan): number | null =>
        span.gap || span.decidedBy !== "plugin" ? null : pick(span);
      // One ground for a whole unknown stretch, whatever else changed in it; one that Versatile Thermostat
      // decided has its own pattern.
      const unknown: { from: number; to: number }[] = [];
      for (const one of model.votes) {
        if (!one.gap && (one.votes !== null || one.decidedBy === "vt")) continue;
        const last = unknown[unknown.length - 1];
        if (last !== undefined && last.to === one.from) last.to = one.to;
        else unknown.push({ from: one.from, to: one.to });
      }
      // The words name the newest limit, from where it began; near the right edge they end at the edge.
      const callOn = limit((one) => one.callOn);
      const limitOn = stepPath(model.votes, callOn, x, y);
      let newest: { from: number; on: number } | null = null;
      let before: number | null = null;
      for (const one of model.votes) {
        const on = callOn(one);
        if (on === null) continue;
        if (on !== before) newest = { from: one.from, on };
        before = on;
      }
      const limitText = ({ from, on }: { from: number; on: number }): TemplateResult => {
        const above = y(on) - 7;
        const start = px(x(from)) + 6;
        const right = this.width - PAD_RIGHT;
        const fits = start + LIMIT_WORDS <= right;
        return svg`<text class="limit-text" x=${fits ? start : right} text-anchor=${fits ? "start" : "end"} y=${px(above < top + 12 ? y(on) + 17 : above)}>${t("dashboard.chart.limit_label", { n: formatted(on, this.language, 2) })}</text>`;
      };
      const vt = model.votes.filter((span) => !span.gap && span.decidedBy === "vt");
      const span = (one: VotesSpan, fill: string, extra: string) =>
        svg`<rect class=${extra} x=${px(x(one.from))} y=${top} width=${px(Math.max(0.6, x(one.to) - x(one.from)))} height=${bottom - top} fill=${fill}></rect>`;
      return svg`${patterns(id)}
      ${scale.ticks.map(
        (tick) => svg`<line class="grid" x1=${PAD_LEFT} x2=${this.width - PAD_RIGHT} y1=${px(y(tick))} y2=${px(y(tick))}></line>
          <text class="axis-text" x=${PAD_LEFT - 6} y=${px(y(tick)) + 4} text-anchor="end">${formatted(tick, this.language, 0)}</text>`,
      )}
      ${this.verticals(model, top, bottom)}
      ${unknown.map((one) => this.noData(one, top, bottom - top))}
      ${vt.map((one) => span(one, `url(#${id}-vt)`, "band-vt"))}
      <path class="votes-area" d=${stepArea(model.votes, votes, x, y, y(0))}></path>
      <path class="votes-line" d=${stepPath(model.votes, votes, x, y)}></path>
      <path class="limit-off" d=${stepPath(model.votes, limit((one) => one.callOff), x, y)}></path>
      <path class="halo" d=${limitOn}></path>
      <path class="limit-on" d=${limitOn}></path>
      ${newest === null ? nothing : limitText(newest)}`;
    });
    return html`<svg
      width=${this.width}
      height=${height}
      viewBox="0 0 ${this.width} ${height}"
      role="img"
      aria-label=${t(this.compact ? "dashboard.chart.votes_aria_compact" : "dashboard.chart.votes_aria")}
    >
      ${body} ${this.cursorLine(top, bottom)}
    </svg>`;
  }

  /** A bar of one row: a zone's, or the call's. `shape` says how each kind looks. `spans` and `label`
   * are asked for only when the drawing is not cached yet. */
  private bar(
    id: string,
    spans: () => readonly Span<string>[],
    model: HistoryModel,
    label: () => string,
  ): TemplateResult {
    const rect = (one: Span<string>): TemplateResult | typeof nothing => {
      const x0 = px(this.x(one.from));
      const w = px(Math.max(LEAST_MARK, this.x(one.to) - this.x(one.from)));
      const tall = BAR_BOTTOM - BAR_TOP;
      const short = BAR_BOTTOM - BAR_MIDDLE;
      switch (one.kind) {
        case "full":
        case "heat":
          return svg`<rect class="heat" x=${x0} y=${BAR_TOP} width=${w} height=${tall}></rect>`;
        case "half":
          return svg`<rect class="outline" x=${x0} y=${BAR_MIDDLE} width=${w} height=${short} fill="url(#${id}-half)"></rect>`;
        case "full_uncounted":
          return svg`<rect class="outline" x=${x0} y=${BAR_TOP} width=${w} height=${tall} fill="url(#${id}-dots)"></rect>`;
        case "half_uncounted":
          return svg`<rect class="outline" x=${x0} y=${BAR_MIDDLE} width=${w} height=${short} fill="url(#${id}-dots)"></rect>`;
        case "vt":
          return svg`<rect x=${x0} y=${BAR_TOP} width=${w} height=${tall} fill="url(#${id}-vt)"></rect>`;
        case "none":
        case "idle":
          return svg`<rect class="baseline" x=${x0} y=${BAR_BOTTOM - 2} width=${w} height="2"></rect>`;
        default:
          return this.noData(one, BAR_TOP, tall);
      }
    };
    const drawn = this.cached(id, () => ({
      label: label(),
      body: svg`${patterns(id)} ${this.verticals(model, 0, BAR_HEIGHT)} ${spans().map(rect)}`,
    }));
    return html`<svg
      width=${this.width}
      height=${BAR_HEIGHT}
      viewBox="0 0 ${this.width} ${BAR_HEIGHT}"
      role="img"
      aria-label=${drawn.label}
    >
      ${drawn.body} ${this.cursorLine(0, BAR_HEIGHT)}
    </svg>`;
  }

  /** The power, the second small chart: where it starts and stops the boiler. */
  private powerChart(model: HistoryModel, t: ReturnType<typeof translate>): TemplateResult | typeof nothing {
    const power = model.power;
    if (power === null) return nothing;
    const top = PLOT_TOP;
    const bottom = POWER_HEIGHT - PLOT_BOTTOM;
    const body = this.cached("power", () => {
      const scale = powerScale(power.spans, power.onW, power.offW);
      const y = (value: number): number => bottom - (value / scale.max) * (bottom - top);
      const id = `fgd${this.uid}-power`;
      const unknown = power.spans.filter((one) => one.watts === null);
      const line = (value: number | null) =>
        value === null
          ? nothing
          : svg`<line class=${value === power.onW ? "limit-on" : "limit-off"} x1=${PAD_LEFT} x2=${this.width - PAD_RIGHT} y1=${px(y(value))} y2=${px(y(value))}></line>`;
      // The spans are shaped as the votes' for the same step line.
      const asVotes: VotesSpan[] = power.spans.map((one) => ({
        from: one.from,
        to: one.to,
        gap: one.watts === null,
        votes: one.watts,
        callOn: null,
        callOff: null,
        decidedBy: "unknown",
      }));
      const x = (time: number): number => this.x(time);
      const watts = (one: VotesSpan): number | null => one.votes;
      return svg`${patterns(id)}
        ${scale.ticks.map(
          (tick) => svg`<line class="grid" x1=${PAD_LEFT} x2=${this.width - PAD_RIGHT} y1=${px(y(tick))} y2=${px(y(tick))}></line>
            <text class="axis-text" x=${PAD_LEFT - 6} y=${px(y(tick)) + 4} text-anchor="end">${formatted(tick, this.language, 0)}</text>`,
        )}
        ${this.verticals(model, top, bottom)}
        ${unknown.map((one) => this.noData(one, top, bottom - top))}
        <path class="votes-area" d=${stepArea(asVotes, watts, x, y, y(0))}></path>
        <path class="votes-line" d=${stepPath(asVotes, watts, x, y)}></path>
        ${line(power.offW)} ${line(power.onW)}`;
    });
    return html`
      <h4 class="title">${t("dashboard.chart.power_title")}</h4>
      <svg
        width=${this.width}
        height=${POWER_HEIGHT}
        viewBox="0 0 ${this.width} ${POWER_HEIGHT}"
        role="img"
        aria-label=${t("dashboard.chart.power_aria", {
          on: power.onW === null ? "—" : formatted(power.onW, this.language, 0),
          off: power.offW === null ? "—" : formatted(power.offW, this.language, 0),
        })}
      >
        ${body} ${this.cursorLine(top, bottom)}
      </svg>
      <ul class="legend">
        <li><span class="sw dashed"></span>${t("dashboard.chart.power_on", { n: power.onW === null ? "—" : formatted(power.onW, this.language, 0) })}</li>
        <li><span class="sw dotted"></span>${t("dashboard.chart.power_off", { n: power.offW === null ? "—" : formatted(power.offW, this.language, 0) })}</li>
      </ul>
    `;
  }

  /** The time axis. Its right edge says "now" while the record is current, else the record's own time
   * (`edge`, with its day when it is not today), so a record that stopped is never shown as now. */
  private axis(model: HistoryModel, edge: string): TemplateResult {
    const right = this.width - PAD_RIGHT;
    return this.cached(`axis|${edge}`, () => {
      // A mark too near the edge's own words is left out: half its width, theirs and a space between.
      const room = (label: string): number => Math.max(44, (label.length / 2 + edge.length) * AXIS_CHAR + 8);
      const ticks = this.ticks(model).filter((tick) => this.x(tick.at) < right - room(tick.label));
      return html`<svg width=${this.width} height=${AXIS_HEIGHT} viewBox="0 0 ${this.width} ${AXIS_HEIGHT}" aria-hidden="true">
        ${ticks.map(
          (tick) => svg`<text class="axis-text" x=${px(this.x(tick.at))} y="14" text-anchor="middle">${tick.label}</text>`,
        )}
        <text class="axis-text" x=${right} y="14" text-anchor="end">${edge}</text>
      </svg>`;
    });
  }

  private legend(t: ReturnType<typeof translate>): TemplateResult {
    const item = (kind: string, key: string) => html`<li><span class="sw ${kind}"></span>${t(key)}</li>`;
    return html`<h4 class="title">${t("dashboard.chart.legend.title")}</h4>
    <ul class="legend" aria-label=${t("dashboard.chart.legend.title")}>
      ${item("line", "dashboard.chart.legend.votes")} ${item("dashed", "dashboard.chart.legend.limit_on")}
      ${item("dotted", "dashboard.chart.legend.limit_off")} ${item("full", "dashboard.chart.legend.full")}
      ${item("half", "dashboard.chart.legend.half")} ${item("uncounted", "dashboard.chart.legend.uncounted")}
      ${item("none", "dashboard.chart.legend.none")} ${item("nodata", "dashboard.chart.legend.nodata")}
      ${item("vt", "dashboard.chart.legend.vt")}
    </ul>`;
  }

  /** The words under the chart. Not a live region: the plot is a slider whose `aria-valuetext` says the
   * moment, so a screen reader reads it once, not twice. */
  private readout(whole: HistoryModel, t: ReturnType<typeof translate>): TemplateResult {
    if (this.cursor === null) return html`<p class="hint">${t("dashboard.chart.hint")}</p>`;
    const words: Readout = readoutAt(whole, this.cursor, t, this.language);
    return html`<div class="readout">
      <h4 class="title time">${t("dashboard.chart.readout.title", { time: words.time })}</h4>
      <p class="about">${t("dashboard.chart.readout.note")}</p>
      <ul>
      ${words.lines.map((line) => html`<li>${line.label === null ? "" : html`<strong>${line.label}:</strong> `}${line.text}</li>`)}
      </ul>
    </div>`;
  }

  /** What the drawing depends on: a change in any of them redraws it whole, a move of the cursor does not. */
  private sync(model: HistoryModel): void {
    const key = [model, this.width, this.narrow, this.language, this.compact];
    if (key.length !== this.cacheKey.length || key.some((part, at) => part !== this.cacheKey[at])) {
      this.cacheKey = key;
      this.drawings.clear();
    }
  }

  /** The drawing of `name`, made once while `sync`'s key stays. */
  private cached<T>(name: string, make: () => T): T {
    if (this.drawings.has(name)) return this.drawings.get(name) as T;
    const made = make();
    this.drawings.set(name, made);
    return made;
  }

  /** The choice of the hours on show. */
  private ranges(t: ReturnType<typeof translate>): TemplateResult {
    return html`<div class="ranges" role="group" aria-label=${t("dashboard.chart.range")}>
      ${RANGES.map(
        (hours) =>
          html`<button type="button" aria-pressed=${this.range === hours ? "true" : "false"} @click=${() => (this.hours = hours)}>
            ${t("dashboard.chart.duration.hours", { h: formatted(hours, this.language, 0) })}
          </button>`,
      )}
    </div>`;
  }

  render(): TemplateResult {
    const t = translate(this.language);
    const model = this.model;
    const whole = this.whole;
    if (model === null || whole === null) return html``;
    if (model.empty) return html`<p class="empty">${t("dashboard.chart.empty")}</p>`;
    this.sync(model);
    const reduced = Math.max(1, Math.floor(this.plotWidth));
    // A record that could not be refreshed is not "now": the edge of the axis and the note give its own
    // time, with its day where it is not today.
    const now = Date.now() / 1000;
    const edge = this.failed ? dayClockText(model.to, now, this.language) : t("dashboard.chart.now");
    const at = this.cursor ?? model.to;
    const when = this.cursor === null ? dayClockText(model.to, now, this.language) : dayClockText(at, model.to, this.language);
    // Each row says in words how it is at the chosen moment, or at the end of the record: with that end's
    // own time, for the record is read every five minutes and what is beside the chart more often.
    const row = (id: string, spans: () => readonly Span<string>[], label: string, state: string, summary: () => string) =>
      html`<div class="row-label"><span>${label}</span><span class="row-state">${when}: ${state}</span></div>
        ${this.bar(id, spans, model, () => `${label}: ${summary()}`)}`;
    const call = () =>
      row(
        `fgd${this.uid}-call`,
        () => reducedCall(model.call, model.from, model.to, reduced),
        t("dashboard.chart.call_row"),
        callWords(spanAt(model.call, at)?.kind ?? "nodata", t),
        () => summaryOf<CallKind>(model.call, (kind) => callWords(kind, t), t, this.language),
      );
    if (this.compact) {
      return html`<h4 class="title">${t("dashboard.chart.votes_title")}</h4>
        ${this.votesChart(model, t)} ${call()} ${this.axis(model, edge)}`;
    }
    const young = model.from > model.to - this.range * 3600 + 60;
    return html`
      ${this.ranges(t)}
      ${young ? html`<p class="about">${t("dashboard.chart.since", { time: dayClockText(knownFrom(whole), model.to, this.language) })}</p>` : nothing}
      ${this.failed ? html`<p class="note">${t("dashboard.chart.failed", { time: edge })}</p>` : nothing}
      <div
        class="plot"
        tabindex="0"
        role="slider"
        aria-label=${t("dashboard.chart.slider")}
        aria-valuemin=${model.from}
        aria-valuemax=${model.to}
        aria-valuenow=${at}
        aria-valuetext=${readoutText(readoutAt(whole, at, t, this.language))}
        @click=${this.pick}
        @pointermove=${this.hover}
        @keydown=${this.move}
      >
        <h4 class="title">${t("dashboard.chart.votes_title")}</h4>
        ${this.votesChart(model, t)}
        ${model.zones.length === 0 ? nothing : html`<h4 class="title">${t("dashboard.chart.zones_title")}</h4>`}
        ${model.zones.map((zone, index) =>
          row(
            `fgd${this.uid}-z${index}`,
            () => reducedZone(zone.spans, model.from, model.to, reduced),
            zone.title,
            zoneWords(spanAt(zone.spans, at)?.kind ?? "unknown", t),
            () => summaryOf<ZoneKind>(zone.spans, (kind) => zoneWords(kind, t), t, this.language),
          ),
        )}
        ${call()}
        ${this.axis(model, edge)} ${this.powerChart(model, t)}
      </div>
      ${this.readout(whole, t)} ${this.legend(t)}
    `;
  }

  static styles = STYLES;
}

/** Define the element once: the module may be imported again by a page that loads it anew. */
export function defineChart(): void {
  if (!customElements.get(CHART_TAG)) customElements.define(CHART_TAG, HistoryChart);
}
