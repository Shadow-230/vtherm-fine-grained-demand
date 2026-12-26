// How a widget asks the plugin (plan H §6.3): once when it is connected and has Home Assistant's
// state, then on the plugin's own tick, never at each change of `hass`. What the widget may say of
// the answer follows from what has happened:
// - the plugin is not running (no entry, or the command is not known): `not_running`;
// - any other failure keeps the last good answer until it is `STALE_MS` old, then `unreadable`;
// - at every tick before asking, and when the page becomes visible again, an answer older than
//   `STALE_MS` (or none within `STALE_MS` of the first ask) is shown as `unreadable`; a late good
//   answer brings the view back;
// - an answer overtaken by a newer one is dropped;
// - once removed, nothing is asked, no timer runs and nothing is drawn.
import type { Hass } from "@vtherm/dashboard-sdk";
import type { ReactiveController, ReactiveControllerHost } from "lit";
import { viewOf, type Shown } from "./answer";

export type { Shown } from "./answer";

/** The plugin's websocket command (`websocket_api.py`, `COMMAND`). */
export const COMMAND = "vtherm_fine_grained_demand/dashboard";
/** The plugin's own tick: it looks at its zones about as often. */
export const REFRESH_MS = 30_000;
/** Three missed ticks: an answer older than this is not shown as current. For the screen only. */
export const STALE_MS = 90_000;

/** The codes Home Assistant answers when the plugin has nothing to answer with: its entry is not
 * loaded (`not_running`) or its command is not registered (`unknown_command`). */
export const NOT_RUNNING_CODES: readonly string[] = ["not_running", "unknown_command"];

export interface PollHost extends ReactiveControllerHost {
  /** Home Assistant's state, as the dashboard hands it. */
  readonly hass: Hass | undefined;
}

/** The code of a rejected command, whatever its shape: `{code}`, the result around it
 * (`{error: {code}}`) or a bare code. */
export function codeOf(error: unknown, depth = 0): string | number | undefined {
  if (typeof error === "string" || typeof error === "number") return error;
  if (typeof error !== "object" || error === null) return undefined;
  const nested = (error as { error?: unknown }).error;
  if (nested !== undefined && nested !== null && depth < 3) {
    const inner = codeOf(nested, depth + 1);
    if (inner !== undefined) return inner;
  }
  const code = (error as { code?: unknown }).code;
  return typeof code === "string" || typeof code === "number" ? code : undefined;
}

export class Poll implements ReactiveController {
  /** What the widget shows now. */
  shown: Shown = { kind: "loading" };
  private timer: ReturnType<typeof setInterval> | undefined;
  private connected = false;
  private started = false;
  /** The number of the newest ask started, and of the newest one whose result was used. */
  private latest = 0;
  private applied = 0;
  /** When the last good answer was used. */
  private goodAt: number | undefined;
  /** The last good answer. */
  private last: Shown | undefined;
  /** When the first ask of this connection was made: with no good answer yet, the answer's age is
   * counted from here. */
  private firstAskAt: number | undefined;
  /** Called when the page becomes visible again: the timers of a hidden page are slowed or paused. */
  private readonly onVisibility = (): void => {
    if (globalThis.document?.visibilityState === "visible") this.expire();
  };

  /** An ask has failed (or the answer grew stale) and no good answer has come since. */
  private failing = false;

  /** `onGood` is called after every good answer; `recovered` says it is the first after a failure. */
  constructor(
    private readonly host: PollHost,
    private readonly onGood?: (recovered: boolean) => void,
  ) {
    host.addController(this);
  }

  hostConnected(): void {
    this.connected = true;
    if (this.timer === undefined) this.timer = setInterval(() => void this.tick(), REFRESH_MS);
    globalThis.document?.addEventListener("visibilitychange", this.onVisibility);
    if (this.host.hass !== undefined) this.begin();
  }

  hostDisconnected(): void {
    this.connected = false;
    this.started = false;
    this.firstAskAt = undefined;
    this.failing = false;
    globalThis.document?.removeEventListener("visibilitychange", this.onVisibility);
    if (this.timer !== undefined) clearInterval(this.timer);
    this.timer = undefined;
    // An answer still on its way is overtaken by the removal: it is dropped when it arrives.
    this.latest += 1;
    this.applied = this.latest;
  }

  hostUpdate(): void {
    if (this.connected && this.host.hass !== undefined) this.begin();
  }

  /** Ask for the first time once the widget is connected and has Home Assistant's state. */
  begin(): void {
    if (this.started || !this.connected || this.host.hass === undefined) return;
    this.started = true;
    this.firstAskAt = Date.now();
    void this.ask();
  }

  /** The plugin's tick: first say that an answer that never came, or has grown old, cannot be
   * read, then ask. */
  private async tick(): Promise<void> {
    this.expire();
    await this.ask();
  }

  /** What is not current is not shown as current: an answer older than `STALE_MS`, or none at all
   * within `STALE_MS` of the first ask, is shown as unreadable. The plugin not running stays what it
   * is; a late good answer brings the view back. */
  private expire(): void {
    if (!this.connected) return;
    const kind = this.shown.kind;
    if (kind === "not_running" || kind === "unreadable") return;
    const since = this.goodAt ?? this.firstAskAt;
    if (since === undefined || Date.now() - since <= STALE_MS) return;
    this.failing = true;
    this.show({ kind: "unreadable" });
  }

  /** Ask the plugin now. Never rejects: what goes wrong becomes what the widget shows. */
  async ask(): Promise<void> {
    const hass = this.host.hass;
    if (!this.connected || hass === undefined) return;
    this.latest += 1;
    const turn = this.latest;
    let result: Shown;
    try {
      result = { kind: "view", view: viewOf(await hass.callWS<unknown>({ type: COMMAND })) };
    } catch (error) {
      if (!this.connected || turn < this.applied) return;
      this.applied = turn;
      this.failing = true;
      const code = codeOf(error);
      if (typeof code === "string" && NOT_RUNNING_CODES.includes(code)) {
        this.last = undefined;
        this.goodAt = undefined;
        this.show({ kind: "not_running" });
      } else {
        const fresh = this.last !== undefined && this.goodAt !== undefined && Date.now() - this.goodAt <= STALE_MS;
        this.show(fresh && this.last !== undefined ? this.last : { kind: "unreadable" });
      }
      return;
    }
    if (!this.connected || turn < this.applied) return;
    this.applied = turn;
    this.last = result;
    this.goodAt = Date.now();
    const recovered = this.failing;
    this.failing = false;
    this.show(result);
    this.onGood?.(recovered);
  }

  private show(shown: Shown): void {
    this.shown = shown;
    this.host.requestUpdate();
  }
}
