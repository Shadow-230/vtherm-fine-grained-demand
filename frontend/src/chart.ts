// The chart of the tab, over the last hour, six hours or day: how near the open zones were to starting the
// boiler, a line for each way of calling in use, under it one bar for each zone and one for the boiler's call.
// Drawn by hand as SVG; what is drawn comes from `history.ts` (the model, pure), so this file only sets the
// model on a scale.
//
// Rules of the drawing:
// - Colours come from Home Assistant's theme variables only, so light and dark both read; no
//   meaning rests on colour: every kind has its own pattern or shape (a zone that counts is a tall
//   solid bar, one that needs heat but does not count an outline with dots,
//   "no data" an even pale ground with its words, "Versatile Thermostat decided" horizontal lines), and the legend
//   says each kind on show in words.
// - The time axis begins where the record does, when that is later than the chosen hours.
// - Each line is drawn as a share of its own start, so one line, "the boiler starts", serves both, and there is
//   no figure on the axis; the words give the watts. The scale is always the same: what is above its top is
//   drawn at the top. By power is a solid line, by temperature a dotted one; alone, either is solid.
// - By power there is no share without Versatile Thermostat's power threshold: the line breaks there.
// - The start line is drawn last, on a halo of the card's colour, and names itself.
// - Where a call by power ends, as it was set then, has a finer line under the start's, with its own name; in a home
//   that calls by temperature too the name says that it is the end by power, and where a zone with its own watts held a
//   call under it, that it is the end of the zones together. It is never drawn so near the start or
//   the ground that two lines read as one, and the line by power keeps to the side of it where the watts are. Without
//   a hysteresis the end is the start: one line, named over it and under it. An end only at nothing has no line;
//   the words say it. By temperature a call has no such level.
// - A gap, a stretch before the record and an unknown value are drawn as "no data", never as zero.
// - Every moment has words: a tap, a click, a mouse over the chart or the arrow keys put a cursor on
//   it and the text below says what each way asked for, who decided, each zone and the call; the plot is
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
  endOf,
  heldByOthers,
  modelOf,
  readoutAt,
  readoutText,
  reducedCall,
  reducedZone,
  shareOf,
  summaryOf,
  spanAt,
  tickStep,
  ticksOf,
  wayName,
  windowOf,
  zoneWords,
  type CallKind,
  type HistoryModel,
  type HistoryView,
  type LevelSpan,
  type Readout,
  type Span,
  type ZoneKind,
  knownFrom,
} from "./history";
import type { Way } from "./answer";
import { TOP_SHARE, formatted, translate } from "./shared";

/** The element's tag name. */
export const CHART_TAG = "vtherm-zone-boiler-demand-chart";

const PAD_LEFT = 12;
const PAD_RIGHT = 12;
const MIN_WIDTH = 240;
const DEFAULT_WIDTH = 640;
const LEVELS_HEIGHT = 170;
const LEVELS_HEIGHT_NARROW = 140;
const LEVELS_HEIGHT_COMPACT = 110;
const BAR_HEIGHT = 36;
/** A bar's own place in its row: its top and its bottom. */
const BAR_TOP = 3;
const BAR_BOTTOM = 33;
/** The narrowest a stretch is drawn, and the narrowest that holds the words "no data". */
const LEAST_MARK = 1.5;
const LEAST_WORDS = 90;
/** Under this width the chart has fewer hour marks and is lower. */
const SLIM_WIDTH = 480;
/** The width of a character of the start line's words, at most on average, and the height the words take with the space
 * to the line. */
const START_CHAR = 7.5;
const START_TALL = 21;
/** Which side of its line the words stand on. */
type Side = "over" | "under";
/** How far apart the places tried for the words are, at least. */
const PLACE_STEP = 2;
/** How near the start's line, and how near the ground, the end's line is drawn at the nearest, and how far under it what
 * is under the end is drawn, pixels. */
const END_APART = 6;
const END_LEAST = 5;
const END_CLEAR = 1.5;
/** The narrowest stretch without a threshold that holds its words. */
const LEAST_THRESHOLD_WORDS = 190;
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
  spans: readonly LevelSpan[],
  value: (span: LevelSpan) => number | null,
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
  spans: readonly LevelSpan[],
  value: (span: LevelSpan) => number | null,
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

/** A way whose line is dotted: by temperature, beside the solid line by power. */
function dotted(way: Way, ways: readonly Way[]): boolean {
  return way === "temperature" && ways.length > 1;
}

/** The unbroken stretches of the spans that `picks` picks. */
function stretches(spans: readonly LevelSpan[], picks: (span: LevelSpan) => boolean): { from: number; to: number }[] {
  const found: { from: number; to: number }[] = [];
  for (const one of spans) {
    if (!picks(one)) continue;
    const last = found[found.length - 1];
    if (last !== undefined && last.to === one.from) last.to = one.to;
    else found.push({ from: one.from, to: one.to });
  }
  return found;
}

/** The longest of the stretches, the newest of equals; `null` without one. */
function longestOf(found: readonly { from: number; to: number }[]): { from: number; to: number } | null {
  return found.reduce<{ from: number; to: number } | null>(
    (best, one) => (best === null || one.to - one.from >= best.to - best.from ? one : best),
    null,
  );
}

const STYLES = css`
  :host {
    display: block;
    min-width: 0;
    --zbd-heat: var(--state-climate-heat-color, var(--warning-color, #ff9800));
    --zbd-grey: var(--secondary-text-color, #727272);
    --zbd-line: var(--divider-color, #cccccc);
    --zbd-ground: var(--ha-card-background, var(--card-background-color, #ffffff));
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
    fill: var(--zbd-heat);
  }
  .line-grey {
    stroke: var(--zbd-grey);
    stroke-width: 1;
    fill: none;
    opacity: 0.7;
  }
  .grid {
    stroke: var(--zbd-line);
    stroke-width: 1;
    fill: none;
  }
  .axis-text {
    fill: var(--secondary-text-color);
    font-size: 11px;
  }
  .level-area {
    fill: var(--zbd-heat);
    opacity: 0.22;
  }
  .level-line {
    stroke: var(--zbd-heat);
    stroke-width: 1.5;
    fill: none;
    stroke-linejoin: round;
  }
  .level-line.dotted {
    stroke-width: 3.5;
    stroke-linecap: round;
    stroke-dasharray: 0.1 6;
  }
  .start {
    stroke: var(--primary-text-color);
    stroke-width: 2.5;
    stroke-dasharray: 9 4;
    fill: none;
  }
  .end {
    stroke: var(--primary-text-color);
    stroke-width: 1.25;
    stroke-dasharray: 4 4;
    fill: none;
  }
  .halo {
    stroke: var(--zbd-ground);
    stroke-width: 4;
    fill: none;
    opacity: 0.85;
  }
  .halo.fine {
    stroke-width: 3;
  }
  .start-text,
  .end-text {
    fill: var(--primary-text-color);
    stroke: var(--zbd-ground);
    stroke-width: 4;
    stroke-linejoin: round;
    paint-order: stroke;
    font-size: 12px;
    font-weight: 600;
  }
  .end-text {
    font-weight: 400;
  }
  .nodata {
    fill: var(--zbd-grey);
    opacity: 0.13;
  }
  .band-vt {
    opacity: 0.9;
  }
  .heat {
    fill: var(--zbd-heat);
  }
  .outline {
    stroke: var(--zbd-heat);
    stroke-width: 1.5;
  }
  .baseline {
    fill: var(--zbd-grey);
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
  .legend.lines {
    margin: 0 0 4px;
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
    --heat: var(--zbd-heat);
  }
  .sw.full {
    background: var(--heat);
  }
  .sw.uncounted {
    background: radial-gradient(circle, var(--heat) 0 1px, transparent 1.5px) 0 0 / 4px 4px;
    border: 1.5px solid var(--heat);
  }
  .sw.none {
    height: 2px;
    background: var(--zbd-grey);
  }
  .sw.nodata {
    background: var(--zbd-grey);
    opacity: 0.3;
  }
  .sw.vt {
    background: repeating-linear-gradient(0deg, var(--zbd-grey) 0 1px, transparent 1px 6px);
    border: 1px solid var(--zbd-line);
  }
  .sw.line {
    height: 0;
    border-top: 2px solid var(--heat);
  }
  .sw.dotted {
    height: 4px;
    background: radial-gradient(circle, var(--heat) 0 1.7px, transparent 2.2px) 0 0 / 6px 4px;
  }
  .sw.dashed {
    height: 0;
    border-top: 3px dashed var(--primary-text-color);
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
  /** Only the upper chart, the call and the time axis, over the hours shown first: a picture for a widget, with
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

  /** How near each way was to starting the boiler, the start itself, where a call by power ends, and who decided. */
  private levelsChart(model: HistoryModel, ways: readonly Way[], t: ReturnType<typeof translate>): TemplateResult {
    const height = this.compact ? LEVELS_HEIGHT_COMPACT : this.slim ? LEVELS_HEIGHT_NARROW : LEVELS_HEIGHT;
    const top = PLOT_TOP;
    const bottom = height - PLOT_BOTTOM;
    // What does not depend on the cursor is drawn once per record, width, layout and language.
    const body = this.cached("levels", () => {
      const y = (value: number): number => bottom - (value / TOP_SHARE) * (bottom - top);
      const x = (time: number): number => this.x(time);
      const id = `zbd${this.uid}-levels`;
      const scale = (bottom - top) / TOP_SHARE;
      // Where a call by power ends, where that is known and not only at nothing; only where a zone calls by power.
      const ends = (one: LevelSpan): number | null => (ways.includes("percent") ? endOf(one) : null) || null;
      // Its own line, a little off its place where it would touch another; none where it is the start itself.
      const endLine = (one: LevelSpan): number | null => {
        const share = ends(one);
        return share === null || share >= 1 ? null : Math.max(Math.min(share, 1 - END_APART / scale), END_LEAST / scale);
      };
      const level = (way: Way) => (span: LevelSpan): number | null => {
        const share = shareOf(span, way);
        const line = way === "percent" ? endLine(span) : null;
        if (share === null) return null;
        if (line === null) return Math.min(share, TOP_SHARE);
        return share < (ends(span) ?? 0) ? Math.min(share, line - END_CLEAR / scale) : Math.min(Math.max(share, line), TOP_SHARE);
      };
      // One ground for a whole unknown stretch, whatever else changed in it; one that Versatile Thermostat
      // decided has its own pattern.
      const unknown = stretches(model.levels, (one) => one.gap || (one.askedW === null && one.shortage === null && one.decidedBy !== "vt"));
      // The start moved the boiler only while the plugin decided, and only where a way had one.
      const started = (one: LevelSpan): boolean =>
        !one.gap && one.decidedBy === "plugin" && (one.shortage !== null || one.thresholdW !== null);
      const start = stepPath(model.levels, (one) => (started(one) ? 1 : null), x, y);
      const end = stepPath(model.levels, endLine, x, y);
      const right = this.width - PAD_RIGHT;
      const tall = START_TALL / scale;
      // The words of the start stand by it on its longest stretch, at the first place where no line passes behind them,
      // over it and, where no call ends in watts, else under it; without such a place, where they hide the least of the
      // lines and stand the least beside their own.
      const startWords = t("dashboard.chart.start_label");
      const placed = (stretch: { from: number; to: number } | null, sides: readonly Side[]): { one: LevelSpan; side: Side } | null => {
        const begin = stretch === null ? -1 : model.levels.findIndex((one) => one.from >= stretch.from);
        const first = model.levels[begin];
        if (stretch === null || first === undefined) return null;
        const room = startWords.length * START_CHAR;
        const lines = ways.map(level);
        /** How many pixels of the lines the words would hide at the span `index`, and how many of theirs stand beside
         * their own line; endless where they do not fit. No more is counted once it is not under `least`. */
        const hidden = (index: number, one: LevelSpan, side: Side, least: number): number => {
          const [from, to] = [x(one.from) + 6, x(one.from) + 6 + room];
          if (to > right) return Infinity;
          const low = side === "over" ? 1 : 1 - tall;
          let sum = Math.max(0, to - x(stretch.to));
          for (const of of lines) {
            let before: number | null = null;
            for (let place = index; sum < least && place < model.levels.length; place += 1) {
              const other = model.levels[place];
              if (other === undefined || x(other.from) >= to) break;
              const share = of(other);
              if (share !== null && share > low + 1e-6 && share < low + tall - 1e-6) sum += Math.max(0, Math.min(x(other.to), to) - Math.max(x(other.from), from));
              // a step through the words, from one side of them to the other or into them
              if (share !== null && before !== null) sum += Math.max(0, Math.min(Math.max(share, before), low + tall) - Math.max(Math.min(share, before), low) - 1e-6) * scale;
              before = share;
            }
          }
          return sum;
        };
        let best = { one: first, side: sides[0] ?? "over", hides: Infinity };
        for (const side of sides) {
          let tried = -Infinity;
          for (let index = begin; best.hides > 0 && index < model.levels.length; index += 1) {
            const one = model.levels[index];
            if (one === undefined || one.from >= stretch.to) break;
            if (x(one.from) - tried < PLACE_STEP) continue; // as good as the one just tried
            tried = x(one.from);
            const hides = hidden(index, one, side, best.hides);
            if (hides < best.hides) best = { one, side, hides };
          }
        }
        return best;
      };
      /** The words of a line from the left of `at`; where they do not fit there they end at the right edge. */
      const written = (kind: string, words: string, at: { one: LevelSpan; side: Side } | null, share: number): TemplateResult | typeof nothing => {
        if (at === null) return nothing;
        const left = px(x(at.one.from)) + 6;
        const fits = left + words.length * START_CHAR <= right;
        return svg`<text class=${kind} x=${fits ? left : right} text-anchor=${fits ? "start" : "end"} y=${px(y(share) + (at.side === "over" ? -7 : 16))}>${words}</text>`;
      };
      const ended = stretches(model.levels, (one) => ends(one) !== null);
      const startAt = placed(longestOf(stretches(model.levels, started)), ended.length === 0 ? ["over", "under"] : ["over"]);
      // A call that went on under it says that the zones together are not the only ones that hold one.
      const endName = ways.length > 1 ? "end_label_power" : model.levels.some(heldByOthers) ? "end_label_together" : "end_label";
      const endWords = t(`dashboard.chart.${endName}`);
      // The end's words begin right under the start's, where their line goes on as long as they do; else where the
      // longest stretch of it begins. They stand under the end and the start's over theirs, so that the two never
      // meet; an end near the ground has no room under it.
      const besideStart = ended.find((one) => startAt !== null && one.from <= startAt.one.from && x(one.to) >= x(startAt.one.from) + 6 + endWords.length * START_CHAR);
      const longest = longestOf(ended);
      const endOne = besideStart !== undefined ? startAt?.one : model.levels.find((one) => longest !== null && one.from >= longest.from);
      const endShare = endOne === undefined ? 1 : (endLine(endOne) ?? 1);
      const startText = written("start-text", startWords, startAt, 1);
      const endText = written("end-text", endWords, endOne === undefined ? null : { one: endOne, side: endShare < tall ? "over" : "under" }, endShare);
      // Zones by power alone, and no threshold: nothing to draw them against, which the words say.
      const bare = stretches(model.levels, (one) => !one.gap && one.askedW !== null && one.thresholdW === null && one.shortage === null);
      const bareText = (one: { from: number; to: number }): TemplateResult | typeof nothing =>
        x(one.to) - x(one.from) < LEAST_THRESHOLD_WORDS
          ? nothing
          : svg`<text class="axis-text" x=${px((x(one.from) + x(one.to)) / 2)} y=${px((top + bottom) / 2 + 4)} text-anchor="middle">${t("dashboard.overview.gauge.no_threshold")}</text>`;
      const vt = model.levels.filter((span) => !span.gap && span.decidedBy === "vt");
      const band = (one: LevelSpan) =>
        svg`<rect class="band-vt" x=${px(x(one.from))} y=${top} width=${px(Math.max(0.6, x(one.to) - x(one.from)))} height=${bottom - top} fill="url(#${id}-vt)"></rect>`;
      return svg`${patterns(id)}
      <line class="grid" x1=${PAD_LEFT} x2=${this.width - PAD_RIGHT} y1=${px(y(0))} y2=${px(y(0))}></line>
      ${this.verticals(model, top, bottom)}
      ${unknown.map((one) => this.noData(one, top, bottom - top))}
      ${vt.map(band)}
      ${bare.map(bareText)}
      ${ways.map((way) =>
        dotted(way, ways)
          ? svg`<path class="level-line dotted" d=${stepPath(model.levels, level(way), x, y)}></path>`
          : svg`<path class="level-area" d=${stepArea(model.levels, level(way), x, y, y(0))}></path>
              <path class="level-line" d=${stepPath(model.levels, level(way), x, y)}></path>`,
      )}
      ${end === "" ? nothing : svg`<path class="halo fine" d=${end}></path><path class="end" d=${end}></path>`}
      <path class="halo" d=${start}></path>
      <path class="start" d=${start}></path>
      ${endText} ${startText}`;
    });
    return html`<svg
      width=${this.width}
      height=${height}
      viewBox="0 0 ${this.width} ${height}"
      role="img"
      aria-label=${t(this.compact ? "dashboard.chart.levels_aria_compact" : "dashboard.chart.levels_aria")}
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
      switch (one.kind) {
        case "full":
        case "heat":
          return svg`<rect class="heat" x=${x0} y=${BAR_TOP} width=${w} height=${tall}></rect>`;
        case "full_uncounted":
          return svg`<rect class="outline" x=${x0} y=${BAR_TOP} width=${w} height=${tall} fill="url(#${id}-dots)"></rect>`;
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

  /** The time axis. Its right edge says "now" while the record is current, else the record's own time
   * (`edge`, with its day when it is not today), so a record that stopped is never shown as now. */
  private axis(model: HistoryModel, edge: string): TemplateResult {
    const right = this.width - PAD_RIGHT;
    return this.cached(`axis|${edge}`, () => {
      // A mark too near the edge's own words is left out: half its width, theirs and a space between.
      const room = (label: string): number => Math.max(44, (label.length / 2 + edge.length) * AXIS_CHAR + 8);
      const ticks = this.ticks(model).filter((tick) => this.x(tick.at) < right - room(tick.label));
      return html`<svg width=${this.width} height=${AXIS_HEIGHT} viewBox="0 0 ${this.width} ${AXIS_HEIGHT}" aria-hidden="true">
        ${ticks.map((tick) => {
          // the first mark's words begin at the edge where they would be cut by it
          const cut = this.x(tick.at) < (tick.label.length * AXIS_CHAR) / 2;
          return svg`<text class="axis-text" x=${cut ? 0 : px(this.x(tick.at))} y="14" text-anchor=${cut ? "start" : "middle"}>${tick.label}</text>`;
        })}
        <text class="axis-text" x=${right} y="14" text-anchor="end">${edge}</text>
      </svg>`;
    });
  }

  /** The marks of the lines: which is which, where there are two. */
  private lineMarks(ways: readonly Way[], t: ReturnType<typeof translate>): TemplateResult[] {
    return ways.map(
      (way) => html`<li><span class="sw ${dotted(way, ways) ? "dotted" : "line"}"></span>${wayName(way, t)}</li>`,
    );
  }

  /** What stands on the chart now, in words; a kind that is not on it is not named. */
  private legend(model: HistoryModel, ways: readonly Way[], t: ReturnType<typeof translate>): TemplateResult {
    const item = (kind: string, there: boolean) =>
      there ? html`<li><span class="sw ${kind}"></span>${t(`dashboard.chart.legend.${kind}`)}</li>` : nothing;
    const zone = (kind: ZoneKind): boolean => model.zones.some((one) => one.spans.some((span) => span.kind === kind));
    const nodata =
      zone("unknown") || zone("nodata") || model.call.some((span) => span.kind === "nodata") || model.levels.some((span) => span.gap);
    return html`<h4 class="title">${t("dashboard.chart.legend.title")}</h4>
    <ul class="legend" aria-label=${t("dashboard.chart.legend.title")}>
      ${this.lineMarks(ways, t)}
      ${item("full", zone("full"))} ${item("uncounted", zone("full_uncounted"))} ${item("none", zone("none"))}
      ${item("nodata", nodata)} ${item("vt", model.levels.some((span) => !span.gap && span.decidedBy === "vt"))}
    </ul>`;
  }

  /** The words under the chart. Not a live region: the plot is a slider whose `aria-valuetext` says the
   * moment, so a screen reader reads it once, not twice. */
  private readout(whole: HistoryModel, ways: readonly Way[], t: ReturnType<typeof translate>): TemplateResult {
    if (this.cursor === null) return html`<p class="hint">${t("dashboard.chart.hint")}</p>`;
    const words: Readout = readoutAt(whole, this.cursor, t, this.language, ways);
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
        `zbd${this.uid}-call`,
        () => reducedCall(model.call, model.from, model.to, reduced),
        t("dashboard.chart.call_row"),
        callWords(spanAt(model.call, at)?.kind ?? "nodata", t),
        () => summaryOf<CallKind>(model.call, (kind) => callWords(kind, t), t, this.language),
      );
    if (this.compact) {
      return html`<h4 class="title">${t("dashboard.chart.levels_title")}</h4>
        ${model.ways.length < 2 ? nothing : html`<ul class="legend lines">${this.lineMarks(model.ways, t)}</ul>`}
        ${this.levelsChart(model, model.ways, t)} ${call()} ${this.axis(model, edge)}`;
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
        aria-valuetext=${readoutText(readoutAt(whole, at, t, this.language, model.ways))}
        @click=${this.pick}
        @pointermove=${this.hover}
        @keydown=${this.move}
      >
        <h4 class="title">${t("dashboard.chart.levels_title")}</h4>
        ${this.levelsChart(model, model.ways, t)}
        ${model.zones.length === 0 ? nothing : html`<h4 class="title">${t("dashboard.chart.zones_title")}</h4>`}
        ${model.zones.map((zone, index) =>
          row(
            `zbd${this.uid}-z${index}`,
            () => reducedZone(zone.spans, model.from, model.to, reduced),
            zone.title,
            zoneWords(spanAt(zone.spans, at)?.kind ?? "unknown", t),
            () => summaryOf<ZoneKind>(zone.spans, (kind) => zoneWords(kind, t), t, this.language),
          ),
        )}
        ${call()}
        ${this.axis(model, edge)}
      </div>
      ${this.readout(whole, model.ways, t)} ${this.legend(model, model.ways, t)}
    `;
  }

  static styles = STYLES;
}

/** Define the element once: the module may be imported again by a page that loads it anew. */
export function defineChart(): void {
  if (!customElements.get(CHART_TAG)) customElements.define(CHART_TAG, HistoryChart);
}
