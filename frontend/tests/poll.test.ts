// How a widget asks the plugin (plan H §6.3): once when it is connected and has Home Assistant's state,
// then every 30 s; the plugin not running is told apart from a failure, a failure keeps the last answer
// for 90 s and then says it cannot be read, an answer overtaken by a newer one is dropped, and once the
// widget is removed no timer runs and nothing more is drawn.
import type { ReactiveController } from "lit";
import { createFakeHass, type FakeHass } from "@vtherm/dashboard-sdk/testing";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { COMMAND, Poll, REFRESH_MS, STALE_MS, type PollHost } from "../src/poll";
import { answerOf, type Answer } from "./fixtures";

/** Just enough of a Lit element for the controller: it holds `hass`, the controllers and counts the
 * updates it was asked for. */
class FakeElement implements PollHost {
  hass: FakeHass | undefined;
  updates = 0;
  readonly controllers: ReactiveController[] = [];
  readonly updateComplete = Promise.resolve(true);
  constructor(hass: FakeHass | undefined) {
    this.hass = hass;
  }
  addController(controller: ReactiveController): void {
    this.controllers.push(controller);
  }
  removeController(controller: ReactiveController): void {
    this.controllers.splice(this.controllers.indexOf(controller), 1);
  }
  requestUpdate(): void {
    this.updates += 1;
  }
}

/** A plugin whose answer a test sets and whose questions it counts. */
class Plugin {
  asked: Record<string, unknown>[] = [];
  next: () => unknown = () => answerOf("heat-requests");
  readonly hass: FakeHass;
  constructor() {
    this.hass = createFakeHass();
    this.hass.setWebSocketHandler((message) => {
      this.asked.push({ ...message });
      return this.next();
    });
  }
}

/** Let the promises that are ready run. */
async function settle(): Promise<void> {
  for (let i = 0; i < 20; i += 1) await Promise.resolve();
}

let plugin: Plugin;
let element: FakeElement;
let poll: Poll;

/** A widget that is not connected yet. */
function made(withHass = true): void {
  plugin = new Plugin();
  element = new FakeElement(withHass ? plugin.hass : undefined);
  poll = new Poll(element);
}

/** A widget that is connected to the page (and asks, if it has Home Assistant's state). */
function connected(withHass = true): void {
  made(withHass);
  poll.hostConnected();
}

/** A widget that is connected to the page while the plugin answers as `next` says from the first question. */
function connectedWith(next: () => unknown): void {
  made();
  plugin.next = next;
  poll.hostConnected();
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-12-25T12:00:00Z"));
  made();
});

afterEach(() => {
  poll.hostDisconnected();
  vi.useRealTimers();
});

describe("the constants of the plan", () => {
  it("asks every 30 s and calls an answer old after three missed ticks (90 s)", () => {
    expect(REFRESH_MS).toBe(30_000);
    expect(STALE_MS).toBe(90_000);
    expect(COMMAND).toBe("vtherm_fine_grained_demand/dashboard");
  });
});

describe("Poll asks", () => {
  it("is registered with its host and shows nothing before the first answer", () => {
    connected(false);
    expect(element.controllers).toContain(poll);
    expect(poll.shown).toEqual({ kind: "loading" });
  });

  it("asks once, at once, when connected with Home Assistant's state, with the command and nothing else", async () => {
    connected();
    await settle();
    expect(plugin.asked).toEqual([{ type: "vtherm_fine_grained_demand/dashboard" }]);
    expect(poll.shown.kind).toBe("view");
    expect(element.updates).toBeGreaterThan(0);
  });

  it("does not ask before it has Home Assistant's state, then asks once when it has it", async () => {
    connected(false);
    await vi.advanceTimersByTimeAsync(REFRESH_MS * 3);
    expect(poll.shown).toEqual({ kind: "loading" });
    element.hass = plugin.hass;
    poll.hostUpdate();
    poll.hostUpdate();
    await settle();
    expect(plugin.asked).toHaveLength(1);
    expect(poll.shown.kind).toBe("view");
  });

  it("asks again every 30 s", async () => {
    connected();
    await settle();
    expect(plugin.asked).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(29_999);
    expect(plugin.asked).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(plugin.asked).toHaveLength(2);
    await vi.advanceTimersByTimeAsync(REFRESH_MS * 4);
    expect(plugin.asked).toHaveLength(6);
  });

  it("shows what the plugin answers, and what it answers next", async () => {
    connected();
    await settle();
    expect(poll.shown).toMatchObject({ kind: "view", view: { answer: "heat" } });
    plugin.next = () => answerOf("idle-no-requests");
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(poll.shown).toMatchObject({ kind: "view", view: { answer: "idle", reason: "no_requests" } });
  });

  it("asks nothing at a change of Home Assistant's state", async () => {
    connected();
    await settle();
    for (let i = 0; i < 10; i += 1) {
      element.hass = createFakeHass();
      poll.hostUpdate();
    }
    await settle();
    expect(plugin.asked).toHaveLength(1);
  });

  it("does not ask at a tick without Home Assistant's state", async () => {
    connected();
    await settle();
    element.hass = undefined;
    await vi.advanceTimersByTimeAsync(REFRESH_MS * 2);
    expect(plugin.asked).toHaveLength(1);
  });

  it("never rejects, whatever the plugin does", async () => {
    connected();
    plugin.next = () => {
      throw new Error("boom");
    };
    await expect(poll.ask()).resolves.toBeUndefined();
    plugin.next = () => Promise.reject(new Error("boom"));
    await expect(poll.ask()).resolves.toBeUndefined();
  });
});

describe("Poll, the plugin not running", () => {
  it.each<[string, unknown]>([
    ["a code not_running", { code: "not_running", message: "x" }],
    ["a code unknown_command", { code: "unknown_command", message: "x" }],
    ["the result around it", { error: { code: "not_running" } }],
    ["the result around unknown_command", { error: { code: "unknown_command" } }],
    ["a bare code", "not_running"],
    ["a bare unknown_command", "unknown_command"],
  ])("%s: the plugin is not running", async (_label, error) => {
    connected();
    plugin.next = () => {
      throw error;
    };
    await poll.ask();
    expect(poll.shown).toEqual({ kind: "not_running" });
  });

  it("is not running at once after a good answer, not the last view kept", async () => {
    connected();
    await settle();
    expect(poll.shown.kind).toBe("view");
    plugin.next = () => {
      throw { code: "not_running" };
    };
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(poll.shown).toEqual({ kind: "not_running" });
  });

  it("comes back to the answer when the plugin runs again", async () => {
    connected();
    plugin.next = () => {
      throw { code: "not_running" };
    };
    await poll.ask();
    expect(poll.shown.kind).toBe("not_running");
    plugin.next = () => answerOf("heat-requests");
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(poll.shown.kind).toBe("view");
  });

  it("forgets the last view when the plugin is not running: a failure after it is not the old view", async () => {
    connected();
    await settle();
    plugin.next = () => {
      throw { code: "not_running" };
    };
    await poll.ask();
    plugin.next = () => {
      throw new Error("network");
    };
    await poll.ask();
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });

  it.each<[string, unknown]>([
    ["another code", { code: "home_assistant_error" }],
    ["a numeric code", { code: 500 }],
    ["an Error", new Error("socket closed")],
    ["null", null],
    ["a text that is not a code of ours", "timeout"],
    ["undefined", undefined],
  ])("%s is a failure, not 'not running'", async (_label, error) => {
    connectedWith(() => {
      throw error;
    });
    await settle();
    expect(poll.shown.kind).not.toBe("not_running");
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });
});

describe("Poll, a failure", () => {
  const fail = () => {
    plugin.next = () => {
      throw new Error("connection lost");
    };
  };

  it("without a good answer before: cannot be read", async () => {
    connectedWith(() => {
      throw new Error("connection lost");
    });
    await settle();
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });

  it("keeps the last good answer at 89 s, and cannot be read at 91 s", async () => {
    connected();
    await settle();
    const good = poll.shown;
    expect(good.kind).toBe("view");
    fail();
    await vi.advanceTimersByTimeAsync(89_000);
    await poll.ask();
    expect(poll.shown).toBe(good);
    await vi.advanceTimersByTimeAsync(2_000);
    await poll.ask();
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });

  it("through the ticks: the last answer for the first two, cannot be read after", async () => {
    connected();
    await settle();
    const good = poll.shown;
    fail();
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(poll.shown).toBe(good);
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(poll.shown).toBe(good);
    await vi.advanceTimersByTimeAsync(REFRESH_MS * 2);
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });

  it("a new good answer starts the 90 s again", async () => {
    connected();
    await settle();
    fail();
    await vi.advanceTimersByTimeAsync(80_000);
    plugin.next = () => answerOf("idle-no-requests");
    await poll.ask();
    const second = poll.shown;
    expect(second).toMatchObject({ kind: "view", view: { answer: "idle" } });
    fail();
    await vi.advanceTimersByTimeAsync(85_000);
    await poll.ask();
    expect(poll.shown).toBe(second);
    await vi.advanceTimersByTimeAsync(10_000);
    await poll.ask();
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });

  it("recovers: the next good answer is shown", async () => {
    connectedWith(() => {
      throw new Error("connection lost");
    });
    await settle();
    expect(poll.shown.kind).toBe("unreadable");
    plugin.next = () => answerOf("heat-requests");
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(poll.shown.kind).toBe("view");
  });

  it.each<[string, unknown]>([
    ["null", null],
    ["a text", "heat"],
    ["a list", []],
    ["an answer without its limits", (() => {
      const answer: Answer = answerOf("heat-requests");
      delete answer["limits"];
      return answer;
    })()],
    ["an unknown answer code", answerOf("heat-requests", { answer: "maybe" })],
  ])("an answer that is %s is a failure, never drawn", async (_label, answer) => {
    connectedWith(() => answer);
    await settle();
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });

  it("an answer that is not whole keeps the last whole one for 90 s like any failure", async () => {
    connected();
    await settle();
    const good = poll.shown;
    plugin.next = () => ({ answer: "heat" });
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(poll.shown).toBe(good);
    await vi.advanceTimersByTimeAsync(REFRESH_MS * 3);
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });
});

describe("Poll, answers that arrive out of order", () => {
  /** A command whose answers a test releases one by one. */
  function held() {
    const waiting: { resolve: (value: unknown) => void; reject: (error: unknown) => void }[] = [];
    plugin.next = () =>
      new Promise((resolve, reject) => {
        waiting.push({ resolve, reject });
      });
    return waiting;
  }

  it("drops an answer overtaken by a newer one", async () => {
    connected();
    const waiting = held();
    const first = poll.ask();
    const second = poll.ask();
    waiting[1]?.resolve(answerOf("idle-no-requests"));
    await second;
    expect(poll.shown).toMatchObject({ kind: "view", view: { answer: "idle" } });
    waiting[0]?.resolve(answerOf("heat-requests"));
    await first;
    expect(poll.shown).toMatchObject({ kind: "view", view: { answer: "idle" } });
  });

  it("drops a failure overtaken by a newer answer", async () => {
    connected();
    const waiting = held();
    const first = poll.ask();
    const second = poll.ask();
    waiting[1]?.resolve(answerOf("heat-requests"));
    await second;
    waiting[0]?.reject(new Error("late"));
    await first;
    expect(poll.shown.kind).toBe("view");
  });

  it("drops a 'not running' overtaken by a newer answer", async () => {
    connected();
    const waiting = held();
    const first = poll.ask();
    const second = poll.ask();
    waiting[1]?.resolve(answerOf("heat-requests"));
    await second;
    waiting[0]?.reject({ code: "not_running" });
    await first;
    expect(poll.shown.kind).toBe("view");
  });

  it("takes the newer answer when it arrives after the older one", async () => {
    connected();
    const waiting = held();
    const first = poll.ask();
    const second = poll.ask();
    waiting[0]?.resolve(answerOf("heat-requests"));
    await first;
    waiting[1]?.resolve(answerOf("idle-no-requests"));
    await second;
    expect(poll.shown).toMatchObject({ kind: "view", view: { answer: "idle" } });
  });

  it("drops an answer overtaken by a newer one that failed", async () => {
    connected();
    await settle();
    const waiting = held();
    const first = poll.ask();
    const second = poll.ask();
    waiting[1]?.reject(new Error("newer failed"));
    await second;
    waiting[0]?.resolve(answerOf("idle-no-requests"));
    await first;
    expect(poll.shown).toMatchObject({ kind: "view", view: { answer: "heat" } });
  });
});

describe("Poll, a reload and a removal", () => {
  it("a widget connected again asks again at once and keeps one timer", async () => {
    connected();
    await settle();
    poll.hostDisconnected();
    expect(vi.getTimerCount()).toBe(0);
    poll.hostConnected();
    await settle();
    expect(plugin.asked).toHaveLength(2);
    expect(vi.getTimerCount()).toBe(1);
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(plugin.asked).toHaveLength(3);
  });

  it("connected twice without removal does not run two timers", async () => {
    connected();
    poll.hostConnected();
    poll.hostConnected();
    await settle();
    expect(vi.getTimerCount()).toBe(1);
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(plugin.asked).toHaveLength(2);
  });

  it("no timer after the removal, and nothing asked however long it waits", async () => {
    connected();
    await settle();
    poll.hostDisconnected();
    expect(vi.getTimerCount()).toBe(0);
    await vi.advanceTimersByTimeAsync(REFRESH_MS * 20);
    expect(plugin.asked).toHaveLength(1);
  });

  it("asks nothing after the removal, even when asked to ask", async () => {
    connected();
    await settle();
    poll.hostDisconnected();
    await poll.ask();
    poll.begin();
    poll.hostUpdate();
    await settle();
    expect(plugin.asked).toHaveLength(1);
  });

  it("an answer on its way when the widget is removed draws nothing", async () => {
    connected();
    let release: (value: unknown) => void = () => undefined;
    plugin.next = () => new Promise((resolve) => (release = resolve));
    const pending = poll.ask();
    poll.hostDisconnected();
    const updates = element.updates;
    release(answerOf("heat-requests"));
    await pending;
    expect(element.updates).toBe(updates);
    expect(poll.shown).toEqual({ kind: "loading" });
  });

  it("a failure on its way when the widget is removed draws nothing", async () => {
    connected();
    let fail: (error: unknown) => void = () => undefined;
    plugin.next = () => new Promise((_resolve, reject) => (fail = reject));
    const pending = poll.ask();
    poll.hostDisconnected();
    const updates = element.updates;
    fail(new Error("late"));
    await pending;
    expect(element.updates).toBe(updates);
  });

  it("an answer that was on its way before a removal and a new connection is dropped", async () => {
    connected();
    const waiting: ((value: unknown) => void)[] = [];
    plugin.next = () => new Promise((resolve) => waiting.push(resolve));
    const old = poll.ask();
    poll.hostDisconnected();
    poll.hostConnected();
    const fresh = Promise.resolve();
    await fresh;
    waiting[1]?.(answerOf("idle-no-requests"));
    await settle();
    expect(poll.shown).toMatchObject({ kind: "view", view: { answer: "idle" } });
    waiting[0]?.(answerOf("heat-requests"));
    await old;
    expect(poll.shown).toMatchObject({ kind: "view", view: { answer: "idle" } });
  });

  it("the widget draws again at each answer", async () => {
    connected();
    await settle();
    const first = element.updates;
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(element.updates).toBeGreaterThan(first);
  });
});

// Plan H §15.8 item 2: an answer that never comes is not shown as current. At every tick, before asking,
// and when the page becomes visible again, a view whose last good answer is older than `STALE_MS` (or
// none at all within `STALE_MS` of the first ask) is `unreadable`; a late good answer brings it back.

/** The few parts of `document` the controller uses: the page's visibility, and its listeners. */
class FakeDocument {
  visibilityState: "visible" | "hidden" = "visible";
  private readonly listeners = new Map<string, Set<() => void>>();
  addEventListener(type: string, listener: () => void): void {
    const set = this.listeners.get(type) ?? new Set<() => void>();
    set.add(listener);
    this.listeners.set(type, set);
  }
  removeEventListener(type: string, listener: () => void): void {
    this.listeners.get(type)?.delete(listener);
  }
  count(type: string): number {
    return this.listeners.get(type)?.size ?? 0;
  }
  /** The page is hidden or shown, and the browser says so. */
  become(state: "visible" | "hidden"): void {
    this.visibilityState = state;
    for (const listener of [...(this.listeners.get("visibilitychange") ?? [])]) listener();
  }
}

describe("Poll, an answer that never comes", () => {
  let page: FakeDocument;
  /** The questions that have not been answered: each resolved or rejected by the test. */
  let pending: { resolve: (value: unknown) => void; reject: (error: unknown) => void }[];

  beforeEach(() => {
    page = new FakeDocument();
    vi.stubGlobal("document", page);
    pending = [];
  });
  afterEach(() => {
    poll.hostDisconnected();
    vi.unstubAllGlobals();
  });

  /** From now on the plugin takes every question and answers none. */
  function hang(): void {
    plugin.next = () =>
      new Promise((resolve, reject) => {
        pending.push({ resolve, reject });
      });
  }

  it("never any answer: loading while it is within 90 s of the first question, cannot be read after", async () => {
    made();
    hang();
    poll.hostConnected();
    await settle();
    await vi.advanceTimersByTimeAsync(89_000);
    page.become("visible");
    expect(poll.shown).toEqual({ kind: "loading" });
    await vi.advanceTimersByTimeAsync(2_000);
    page.become("visible");
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });

  it("never any answer: through the ticks, the one at 120 s says it cannot be read", async () => {
    made();
    hang();
    poll.hostConnected();
    await settle();
    await vi.advanceTimersByTimeAsync(90_000);
    expect(poll.shown).toEqual({ kind: "loading" });
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(poll.shown).toEqual({ kind: "unreadable" });
    // and it asks again all the same
    expect(plugin.asked.length).toBeGreaterThan(3);
  });

  it("a good answer before, then no answer: that one for 89 s, cannot be read at 91 s", async () => {
    connected();
    await settle();
    const good = poll.shown;
    expect(good.kind).toBe("view");
    hang();
    await vi.advanceTimersByTimeAsync(89_000);
    page.become("visible");
    expect(poll.shown).toBe(good);
    await vi.advanceTimersByTimeAsync(2_000);
    page.become("visible");
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });

  it("a good answer before, then no answer: through the ticks, cannot be read at the tick after 90 s", async () => {
    connected();
    await settle();
    const good = poll.shown;
    hang();
    await vi.advanceTimersByTimeAsync(90_000);
    expect(poll.shown).toBe(good);
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });

  it("the widget is told to draw when it stops showing the old answer", async () => {
    connected();
    await settle();
    hang();
    await vi.advanceTimersByTimeAsync(90_000);
    const updates = element.updates;
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(element.updates).toBeGreaterThan(updates);
  });

  it("a late good answer brings the view back", async () => {
    connected();
    await settle();
    hang();
    await vi.advanceTimersByTimeAsync(REFRESH_MS * 5);
    expect(poll.shown).toEqual({ kind: "unreadable" });
    expect(pending.length).toBeGreaterThan(0);
    pending[pending.length - 1]?.resolve(answerOf("idle-no-requests"));
    await settle();
    expect(poll.shown).toMatchObject({ kind: "view", view: { answer: "idle", reason: "no_requests" } });
  });

  it("a late good answer brings the view back also when none ever came", async () => {
    made();
    hang();
    poll.hostConnected();
    await settle();
    await vi.advanceTimersByTimeAsync(REFRESH_MS * 5);
    expect(poll.shown).toEqual({ kind: "unreadable" });
    pending[pending.length - 1]?.resolve(answerOf("heat-requests"));
    await settle();
    expect(poll.shown).toMatchObject({ kind: "view", view: { answer: "heat" } });
  });

  it("a late answer of an older question does not take the place of a newer one that was used", async () => {
    connected();
    await settle();
    hang();
    await vi.advanceTimersByTimeAsync(REFRESH_MS * 5);
    const [oldest] = pending;
    pending[pending.length - 1]?.resolve(answerOf("idle-no-requests"));
    await settle();
    oldest?.resolve(answerOf("heat-requests"));
    await settle();
    expect(poll.shown).toMatchObject({ kind: "view", view: { answer: "idle" } });
  });

  it("a failure of the questions that hang does not bring an old answer back", async () => {
    connected();
    await settle();
    hang();
    await vi.advanceTimersByTimeAsync(REFRESH_MS * 5);
    expect(poll.shown).toEqual({ kind: "unreadable" });
    for (const one of pending) one.reject(new Error("socket closed"));
    await settle();
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });

  it("the page visible again after a sleep: an answer from before it is not shown as current", async () => {
    connected();
    await settle();
    expect(poll.shown.kind).toBe("view");
    page.become("hidden");
    // The machine sleeps: the clock moves on, no timer runs.
    vi.setSystemTime(new Date(Date.now() + 10 * 60_000));
    const updates = element.updates;
    page.become("visible");
    expect(poll.shown).toEqual({ kind: "unreadable" });
    expect(element.updates).toBeGreaterThan(updates);
    // and the next good answer shows again
    plugin.next = () => answerOf("heat-requests");
    await poll.ask();
    expect(poll.shown.kind).toBe("view");
  });

  it("the page visible again within 90 s of the answer: it stays as it is", async () => {
    connected();
    await settle();
    const good = poll.shown;
    page.become("hidden");
    vi.setSystemTime(new Date(Date.now() + 80_000));
    page.become("visible");
    expect(poll.shown).toBe(good);
  });

  it("the page hidden does not change what is shown", async () => {
    connected();
    await settle();
    const good = poll.shown;
    vi.setSystemTime(new Date(Date.now() + 10 * 60_000));
    page.become("hidden");
    expect(poll.shown).toBe(good);
  });

  it("the plugin not running stays what it is when the page becomes visible again", async () => {
    connected();
    plugin.next = () => {
      throw { code: "not_running" };
    };
    await poll.ask();
    vi.setSystemTime(new Date(Date.now() + 10 * 60_000));
    page.become("visible");
    expect(poll.shown).toEqual({ kind: "not_running" });
  });

  it("nothing is asked when the page becomes visible again: it only stops showing what is old", async () => {
    connected();
    await settle();
    const asked = plugin.asked.length;
    vi.setSystemTime(new Date(Date.now() + 10 * 60_000));
    page.become("visible");
    expect(plugin.asked).toHaveLength(asked);
  });

  it("disconnected, then connected again after a long time: the old answer is not current, a new one is", async () => {
    connected();
    await settle();
    poll.hostDisconnected();
    expect(page.count("visibilitychange")).toBe(0);
    vi.setSystemTime(new Date(Date.now() + 10 * 60_000));
    plugin.next = () => {
      throw new Error("connection lost");
    };
    poll.hostConnected();
    await settle();
    expect(poll.shown).toEqual({ kind: "unreadable" });
    plugin.next = () => answerOf("idle-no-requests");
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(poll.shown).toMatchObject({ kind: "view", view: { answer: "idle" } });
  });

  it("disconnected, then connected again with no answer: the old answer goes at the next tick, not later", async () => {
    connected();
    await settle();
    poll.hostDisconnected();
    vi.setSystemTime(new Date(Date.now() + 10 * 60_000));
    hang();
    poll.hostConnected();
    await settle();
    await vi.advanceTimersByTimeAsync(REFRESH_MS);
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });

  it("connected again, the page is watched once: one listener, and none after the removal", () => {
    connected();
    expect(page.count("visibilitychange")).toBe(1);
    poll.hostConnected();
    expect(page.count("visibilitychange")).toBe(1);
    poll.hostDisconnected();
    expect(page.count("visibilitychange")).toBe(0);
    poll.hostConnected();
    expect(page.count("visibilitychange")).toBe(1);
  });

  it("a page that becomes visible after the removal draws nothing", async () => {
    connected();
    await settle();
    poll.hostDisconnected();
    const updates = element.updates;
    vi.setSystemTime(new Date(Date.now() + 10 * 60_000));
    page.become("visible");
    expect(element.updates).toBe(updates);
  });

  it("without a page to watch (no document) it still follows the ticks", async () => {
    vi.unstubAllGlobals();
    connected();
    await settle();
    hang();
    await vi.advanceTimersByTimeAsync(90_000 + REFRESH_MS);
    expect(poll.shown).toEqual({ kind: "unreadable" });
  });
});
