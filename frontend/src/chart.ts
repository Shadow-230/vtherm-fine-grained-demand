// The 24-hour chart of the tab (plan J §D.4): the votes with the start limit as it was then, under
// it one bar for each zone and one for the boiler's call, and, with the power criterion on, a second
// small chart. Drawn by hand as SVG; what is drawn comes from `history.ts` (the model, pure), so
// this file only sets the model on a scale.
//
// Rules of the drawing:
// - Colours come from Home Assistant's theme variables only, so light and dark both read; no
//   meaning rests on colour: every kind has its own pattern or shape (a full vote is a tall solid
//   bar, half a vote a short striped one, one that asks but does not count an outline with dots,
//   "no data" a diagonal hatch, "Versatile Thermostat decided" horizontal lines), and the legend
//   says each in words.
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
  HISTORY_REFRESH_MS,
  callWords,
  dayClockText,
  modelOf,
  powerScale,
  readoutAt,
  readoutText,
  reducedCall,
  reducedZone,
  summaryOf,
  ticksOf,
  votesScale,
  zoneWords,
  type CallKind,
  type HistoryModel,
  type HistoryView,
  type Readout,
  type Span,
  type VotesSpan,
  type ZoneKind,
} from "./history";
import { formatted, translate } from "./shared";

/** The element's tag name. */
export const CHART_TAG = "vtherm-fine-grained-demand-chart";

const PAD_LEFT = 36;
const PAD_RIGHT = 12;
const MIN_WIDTH = 240;
const DEFAULT_WIDTH = 640;
const VOTES_HEIGHT = 150;
const VOTES_HEIGHT_NARROW = 120;
const POWER_HEIGHT = 84;
const BAR_HEIGHT = 24;
const AXIS_HEIGHT = 22;
const PLOT_TOP = 8;
const PLOT_BOTTOM = 8;
/** The cursor's steps with the arrow keys and Page Up and Page Down, seconds. */
const STEP_S = 900;
const BIG_STEP_S = 3600;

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
    <pattern id="${id}-nodata" width="6" height="6" patternUnits="userSpaceOnUse">
      <path d="M-1 7 L7 -1" class="line-grey"></path>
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
    stroke-width: 2;
    fill: none;
    stroke-linejoin: round;
  }
  .limit-on {
    stroke: var(--primary-text-color);
    stroke-width: 1.5;
    stroke-dasharray: 7 4;
    fill: none;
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
    margin: 6px 0 2px;
    font-size: 13px;
    font-weight: 600;
    overflow-wrap: anywhere;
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
    background: repeating-linear-gradient(135deg, var(--fgd-grey) 0 1px, transparent 1px 6px);
    border: 1px solid var(--fgd-line);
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
    border-top: 2px dashed var(--primary-text-color);
  }
  .sw.dotted {
    height: 0;
    border-top: 2px dotted var(--primary-text-color);
  }
  .readout {
    margin: 10px 0 0;
    padding: 0;
    list-style: none;
    font-size: 13px;
    line-height: 1.4;
    min-height: 1.4em;
  }
  .readout .time {
    font-weight: 600;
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

/** The 24-hour chart of a record. It takes the record (`history`), the language and whether the
 * screen is narrow, and draws nothing while it has no record. */
export class HistoryChart extends LitElement {
  static properties = {
    history: { attribute: false },
    language: { attribute: false },
    narrow: { attribute: false },
    failed: { attribute: false },
    width: { state: true },
    cursor: { state: true },
  };

  declare history: HistoryView | null;
  declare language: string;
  declare narrow: boolean;
  /** The last refresh failed: the record is older than it looks. */
  declare failed: boolean;
  private declare width: number;
  /** The moment the reader put the cursor on (UTC seconds), or `null`. */
  private declare cursor: number | null;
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
    this.width = DEFAULT_WIDTH;
    this.cursor = null;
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

  protected willUpdate(changed: PropertyValues<this>): void {
    if (changed.has("history") && this.history !== this.modelFor) {
      this.modelFor = this.history;
      this.model = this.history === null ? null : modelOf(this.history);
    }
  }

  // ----------------------------------------------------------------------------------- the cursor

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
    let next: number | null = null;
    if (event.key === "ArrowLeft" || event.key === "ArrowDown") next = at - STEP_S;
    else if (event.key === "ArrowRight" || event.key === "ArrowUp") next = at + STEP_S;
    else if (event.key === "PageDown") next = at - BIG_STEP_S;
    else if (event.key === "PageUp") next = at + BIG_STEP_S;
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
  private verticals(model: HistoryModel, top: number, bottom: number, hours: number): TemplateResult[] {
    return ticksOf(model.from, model.to, hours, this.language).map(
      (tick) => svg`<line class="grid" x1=${px(this.x(tick.at))} x2=${px(this.x(tick.at))} y1=${top} y2=${bottom}></line>`,
    );
  }

  private cursorLine(top: number, bottom: number): TemplateResult | typeof nothing {
    if (this.cursor === null) return nothing;
    const at = px(this.x(this.cursor));
    return svg`<line class="cursor" x1=${at} x2=${at} y1=${top} y2=${bottom}></line>`;
  }

  /** The votes, the two limits as they were, and who decided. */
  private votesChart(model: HistoryModel, t: ReturnType<typeof translate>): TemplateResult {
    const height = this.narrow ? VOTES_HEIGHT_NARROW : VOTES_HEIGHT;
    const top = PLOT_TOP;
    const bottom = height - PLOT_BOTTOM;
    // What does not depend on the cursor is drawn once per record, width, layout and language.
    const body = this.cached("votes", () => {
      const scale = votesScale(model.votes);
      const y = (value: number): number => bottom - (value / scale.max) * (bottom - top);
      const x = (time: number): number => this.x(time);
      const id = `fgd${this.uid}-votes`;
      const votes = (span: VotesSpan): number | null => (span.gap ? null : span.votes);
      const limit = (pick: (span: VotesSpan) => number | null) => (span: VotesSpan): number | null =>
        span.gap ? null : pick(span);
      const hatched = model.votes.filter((span) => span.gap || span.votes === null);
      const vt = model.votes.filter((span) => !span.gap && span.decidedBy === "vt");
      const span = (one: VotesSpan, fill: string, extra: string) =>
        svg`<rect class=${extra} x=${px(x(one.from))} y=${top} width=${px(Math.max(0.6, x(one.to) - x(one.from)))} height=${bottom - top} fill=${fill}></rect>`;
      return svg`${patterns(id)}
      ${scale.ticks.map(
        (tick) => svg`<line class="grid" x1=${PAD_LEFT} x2=${this.width - PAD_RIGHT} y1=${px(y(tick))} y2=${px(y(tick))}></line>
          <text class="axis-text" x=${PAD_LEFT - 6} y=${px(y(tick)) + 4} text-anchor="end">${formatted(tick, this.language, 0)}</text>`,
      )}
      ${this.verticals(model, top, bottom, this.narrow ? 6 : 4)}
      ${hatched.map((one) => span(one, `url(#${id}-nodata)`, "band-nodata"))}
      ${vt.map((one) => span(one, `url(#${id}-vt)`, "band-vt"))}
      <path class="votes-area" d=${stepArea(model.votes, votes, x, y, y(0))}></path>
      <path class="votes-line" d=${stepPath(model.votes, votes, x, y)}></path>
      <path class="limit-off" d=${stepPath(model.votes, limit((one) => one.callOff), x, y)}></path>
      <path class="limit-on" d=${stepPath(model.votes, limit((one) => one.callOn), x, y)}></path>`;
    });
    return html`<svg
      width=${this.width}
      height=${height}
      viewBox="0 0 ${this.width} ${height}"
      role="img"
      aria-label=${t("dashboard.chart.votes_aria")}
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
    hours: number,
    label: () => string,
  ): TemplateResult {
    const rect = (one: Span<string>): TemplateResult | typeof nothing => {
      const x0 = px(this.x(one.from));
      const w = px(Math.max(0.6, this.x(one.to) - this.x(one.from)));
      switch (one.kind) {
        case "full":
        case "heat":
          return svg`<rect class="heat" x=${x0} y="3" width=${w} height="16"></rect>`;
        case "half":
          return svg`<rect class="outline" x=${x0} y="11" width=${w} height="8" fill="url(#${id}-half)"></rect>`;
        case "full_uncounted":
          return svg`<rect class="outline" x=${x0} y="3" width=${w} height="16" fill="url(#${id}-dots)"></rect>`;
        case "half_uncounted":
          return svg`<rect class="outline" x=${x0} y="11" width=${w} height="8" fill="url(#${id}-dots)"></rect>`;
        case "vt":
          return svg`<rect x=${x0} y="3" width=${w} height="16" fill="url(#${id}-vt)"></rect>`;
        case "none":
        case "idle":
          return svg`<rect class="baseline" x=${x0} y="18" width=${w} height="2"></rect>`;
        default:
          return svg`<rect x=${x0} y="3" width=${w} height="16" fill="url(#${id}-nodata)"></rect>`;
      }
    };
    const drawn = this.cached(id, () => ({
      label: label(),
      body: svg`${patterns(id)} ${this.verticals(model, 0, BAR_HEIGHT, hours)} ${spans().map(rect)}`,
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
      const hatched = power.spans.filter((one) => one.watts === null);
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
        ${this.verticals(model, top, bottom, this.narrow ? 6 : 4)}
        ${hatched.map(
          (one) =>
            svg`<rect x=${px(x(one.from))} y=${top} width=${px(Math.max(0.6, x(one.to) - x(one.from)))} height=${bottom - top} fill="url(#${id}-nodata)"></rect>`,
        )}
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
    const hours = this.narrow ? 6 : 4;
    const right = this.width - PAD_RIGHT;
    return this.cached(`axis|${edge}`, () => {
      const ticks = ticksOf(model.from, model.to, hours, this.language).filter((tick) => this.x(tick.at) < right - 44);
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
    return html`<ul class="legend" aria-label=${t("dashboard.chart.legend.title")}>
      ${item("line", "dashboard.chart.legend.votes")} ${item("dashed", "dashboard.chart.legend.limit_on")}
      ${item("dotted", "dashboard.chart.legend.limit_off")} ${item("full", "dashboard.chart.legend.full")}
      ${item("half", "dashboard.chart.legend.half")} ${item("uncounted", "dashboard.chart.legend.uncounted")}
      ${item("none", "dashboard.chart.legend.none")} ${item("nodata", "dashboard.chart.legend.nodata")}
      ${item("vt", "dashboard.chart.legend.vt")}
    </ul>`;
  }

  /** The words under the chart. Not a live region: the plot is a slider whose `aria-valuetext` says the
   * moment, so a screen reader reads it once, not twice. */
  private readout(model: HistoryModel, t: ReturnType<typeof translate>): TemplateResult {
    if (this.cursor === null) return html`<p class="hint">${t("dashboard.chart.hint")}</p>`;
    const words: Readout = readoutAt(model, this.cursor, t, this.language);
    return html`<ul class="readout">
      <li class="time">${words.time}</li>
      ${words.lines.map((line) => html`<li>${line.label === null ? "" : html`<strong>${line.label}:</strong> `}${line.text}</li>`)}
    </ul>`;
  }

  /** What the drawing depends on: a change in any of them redraws it whole, a move of the cursor does not. */
  private sync(model: HistoryModel): void {
    const key = [model, this.width, this.narrow, this.language];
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

  render(): TemplateResult {
    const t = translate(this.language);
    const model = this.model;
    if (model === null) return html``;
    if (model.empty) return html`<p class="empty">${t("dashboard.chart.empty")}</p>`;
    this.sync(model);
    const hours = this.narrow ? 6 : 4;
    const row = (id: string, spans: () => readonly Span<string>[], label: string, summary: () => string) =>
      html`<div class="row-label">${label}</div>${this.bar(id, spans, model, hours, () => `${label}: ${summary()}`)}`;
    const reduced = Math.max(1, Math.floor(this.plotWidth));
    // The record older than two reads, for whatever reason (a read that failed, one that hangs), is not
    // "now": the edge of the axis and the note give its own time, with its day where it is not today.
    const now = Date.now() / 1000;
    const stale = this.failed || now - model.to > 2 * (HISTORY_REFRESH_MS / 1000);
    const edge = stale ? dayClockText(model.to, now, this.language) : t("dashboard.chart.now");
    const at = this.cursor ?? model.to;
    return html`
      ${stale ? html`<p class="note">${t("dashboard.chart.failed", { time: edge })}</p>` : nothing}
      <div
        class="plot"
        tabindex="0"
        role="slider"
        aria-label=${t("dashboard.chart.slider")}
        aria-valuemin=${model.from}
        aria-valuemax=${model.to}
        aria-valuenow=${at}
        aria-valuetext=${readoutText(readoutAt(model, at, t, this.language))}
        @click=${this.pick}
        @pointermove=${this.hover}
        @keydown=${this.move}
      >
        <h4 class="title">${t("dashboard.chart.votes_title")}</h4>
        ${this.votesChart(model, t)}
        ${model.zones.map((zone, index) =>
          row(
            `fgd${this.uid}-z${index}`,
            () => reducedZone(zone.spans, model.from, model.to, reduced),
            zone.title,
            () => summaryOf<ZoneKind>(zone.spans, (kind) => zoneWords(kind, t), t, this.language),
          ),
        )}
        ${row(
          `fgd${this.uid}-call`,
          () => reducedCall(model.call, model.from, model.to, reduced),
          t("dashboard.chart.call_row"),
          () => summaryOf<CallKind>(model.call, (kind) => callWords(kind, t), t, this.language),
        )}
        ${this.axis(model, edge)} ${this.powerChart(model, t)}
      </div>
      ${this.readout(model, t)} ${this.legend(t)}
    `;
  }

  static styles = STYLES;
}

/** Define the element once: the module may be imported again by a page that loads it anew. */
export function defineChart(): void {
  if (!customElements.get(CHART_TAG)) customElements.define(CHART_TAG, HistoryChart);
}
