// What the thermostat's widget says: why the zone is not judged, else the sentence of its role, its
// figures in the way it calls, its part, from what it calls the boiler alone and until when the running
// call goes on for it; and the grey line when the plugin does not decide about the boiler now. Each in
// English and in Polish.
import { describe, expect, it } from "vitest";
import type { Shown } from "../src/answer";
import { viewOf } from "../src/answer";
import { temperatureText, zoneCard, type ZoneCard } from "../src/wording";
import { LANGUAGES, textsOf, translator, type Language } from "./languages";
import { answer, living, shown, zoneRow, type Raw } from "./made-answers";

type Words = Record<Language, string>;

const ID = "entry-zone";

/** The card of one zone, with the parts of its row and of the answer replaced. */
function card(row: Raw = {}, language: Language = "en", patch: Raw = {}): ZoneCard {
  return zoneCard(shown({ zones: [zoneRow(row)], ...patch }), ID, translator(language), language);
}

/** The same once the boiler has run in the call. */
const ran = (row: Raw, language: Language = "en", patch: Raw = {}): ZoneCard =>
  card(row, language, { house: { fill: 40, ran: true }, ...patch });

const HEADS: Record<string, readonly [string, string, Words]> = {
  calls: ["flame", "heat", { en: "Calls the boiler until it has had enough", pl: "Woła kocioł, aż będzie miała dość" }],
  adds: ["flame", "heat", { en: "Counts together with the other zones", pl: "Liczy się razem z innymi strefami" }],
  held_open: [
    "pause",
    "idle",
    { en: "Its valve is open, but not at its request: does not count", pl: "Jej zawór jest otwarty, ale nie na jej prośbę: nie liczy się" },
  ],
  warm: ["pause", "idle", { en: "Warm enough, does not call", pl: "Dość ciepło, nie woła" }],
  quiet: ["pause", "idle", { en: "Needs no heat", pl: "Nie potrzebuje ciepła" }],
  no_way: [
    "warning",
    "warning",
    { en: "Its way of calling is not chosen: does not call the boiler", pl: "Nie wybrano jej mechanizmu: nie woła kotła" },
  ],
  closed: ["warning", "warning", { en: "Needs heat, but its valve is closed", pl: "Potrzebuje ciepła, ale jej zawór jest zamknięty" }],
  opening_unknown: [
    "warning",
    "warning",
    { en: "Needs heat; not known whether its valve is open", pl: "Potrzebuje ciepła; nie wiadomo, czy jej zawór jest otwarty" },
  ],
  unsure: [
    "warning",
    "warning",
    {
      en: "Its thermometer is silent: the zone does not count until it reports again",
      pl: "Jej termometr milczy: strefa się nie liczy, aż znowu się odezwie",
    },
  ],
  no_percent: [
    "warning",
    "warning",
    {
      en: "Set to per cent, but its thermostat gives none: does not call",
      pl: "Ustawiona na procenty, ale jej termostat ich nie podaje: nie woła",
    },
  ],
};

const UNKNOWN_NOW: Words = { en: "Not known now", pl: "Teraz nie wiadomo" };
const ROLE_UNKNOWN: Words = { en: "This page does not know how this zone counts", pl: "Ta strona nie wie, jak liczy się ta strefa" };
const NOTE: Words = {
  en: "The plugin does not decide about the boiler now; see the Overview",
  pl: "Wtyczka nie decyduje teraz o kotle; zobacz stronę Podgląd",
};

describe.each(LANGUAGES)("a card speaks by its role (%s)", (language) => {
  const say = (words: Words) => words[language];

  it.each(Object.keys(HEADS))("%s: its own sentence, icon and tone", (role) => {
    const [icon, tone, words] = HEADS[role] as (typeof HEADS)[string];
    const one = card({ role, state: "asks", part: 20 }, language);
    expect(one.head).toEqual({ icon, tone, text: say(words) });
  });

  it.each(["unsure", "no_percent", "no_way"])("%s without a state still has its own sentence", (role) => {
    const one = card({ role, state: null, part: null, way: role === "no_way" ? null : "temperature" }, language);
    expect(one.head.text).toBe(say((HEADS[role] as (typeof HEADS)[string])[2]));
  });

  it.each(["unsure", "no_percent"])("%s without a state keeps its known temperature", (role) => {
    const view = viewOf(answer({ zones: [zoneRow({ role, state: null, temperature: 19.5, setpoint: 21, shortfall: 1.5 })] }));
    const said = temperatureText(view.zones[0]!, view, translator(language), language);
    expect(said).toContain(language === "en" ? "19.5\u00a0°C" : "19,5\u00a0°C");
    expect(said).toContain(language === "en" ? "set to 21\u00a0°C" : "21\u00a0°C");
  });

  it("adds with no part and in no call is not shown as heating anything", () => {
    expect(card({ role: "adds", state: "asks", part: 0, may_call: false }, language).head).toMatchObject({ icon: "pause", tone: "idle" });
    for (const member of ["joined", "caller"]) {
      expect(card({ role: "adds", state: "asks", part: 0, member }, language).head, member).toMatchObject({ icon: "flame", tone: "heat" });
    }
    expect(card({ role: "adds", state: "asks", part: 12 }, language).head.icon).toBe("flame");
  });

  it.each([null, "unreadable"])("role %j: not known now, with the problem and no figures", (role) => {
    const one = card({ role, state: null, problem: "stale", blocked: "stale" }, language);
    expect(one.head.text).toBe(say(UNKNOWN_NOW));
    expect(one.why).toEqual([language === "en" ? "Temperature too old" : "Odczyt temperatury jest zbyt stary"]);
    expect(one.limits).toEqual([]);
  });

  it.each(["joins", "opening", "Calls", "", "from_the_future"])("a role this page does not know (%j) claims nothing", (role) => {
    const one = card({ role, state: "asks", part: 50, member: "caller", holds: true }, language);
    expect(one.head).toEqual({ icon: "unknown", tone: "unknown", text: say(ROLE_UNKNOWN) });
    expect(one.why).toEqual([]);
    expect(one.limits).toEqual([]);
  });

  it.each<[string, Words]>([
    ["zone_off", { en: "No: the zone is off", pl: "Nie: strefa jest wyłączona" }],
    ["window_open", { en: "No: its window is open", pl: "Nie: okno jest otwarte" }],
    ["cooling", { en: "No: the zone is cooling", pl: "Nie: strefa chłodzi" }],
    ["from_the_future", { en: "No: the zone is off or its window is open", pl: "Nie: strefa jest wyłączona albo okno jest otwarte" }],
  ])("skipped for %s: says why, and no figures", (blocked, words) => {
    const one = card({ role: "quiet", state: "skipped", blocked }, language);
    expect(one.head).toEqual({ icon: "pause", tone: "idle", text: say(words) });
    expect(one.why).toEqual([]);
    expect(one.limits).toEqual([]);
  });

  it("the last check failed: not known now, whatever the zone", () => {
    const words: Words = { en: "Not known now: the last check failed", pl: "Teraz nie wiadomo: ostatnie sprawdzenie się nie udało" };
    for (const role of ["calls", "unsure", null]) {
      const one = card({ role }, language, { reason: "evaluation_failed" });
      expect(one.head.text).toBe(say(words));
      expect(one.why).toEqual([]);
      expect(one.limits).toEqual([]);
    }
  });

  it("a thermostat Versatile Thermostat does not count, and one in no list", () => {
    const t = translator(language);
    const other = zoneCard(shown(), "entry-garage", t, language);
    expect(other.head.text).toBe(
      language === "en"
        ? "No: Versatile Thermostat's central boiler does not count this thermostat. Tick it there if it heats from the boiler"
        : "Nie: kocioł centralny w Versatile Thermostat nie liczy tego termostatu. Zaznacz go tam, jeśli grzeje z kotła",
    );
    for (const id of ["entry-nowhere", ""]) {
      expect(zoneCard(shown(), id, t, language).head.text).toBe(language === "en" ? "Not known yet" : "Jeszcze nie wiadomo");
    }
  });

  it("a problem is always said, one this page does not know in general words", () => {
    for (const [role] of Object.entries(HEADS)) {
      expect(card({ role, problem: "stale" }, language).why, role).toContain(
        language === "en" ? "Temperature too old" : "Odczyt temperatury jest zbyt stary",
      );
    }
    expect(card({ problem: "from_the_future" }, language).why).toContain(
      language === "en" ? "A problem this page does not know" : "Problem, którego ta strona nie zna",
    );
  });
});

describe.each(LANGUAGES)("every role is said in this language (%s)", (language) => {
  const key = (role: string) => `entity.sensor.zone_request.state_attributes.role.state.${role}`;

  it.each([...Object.keys(HEADS), "unreadable"])("%s: a sentence of the plugin, no raw key, no {placeholder}", (role) => {
    const said = translator(language)(key(role));
    expect(said).not.toBe(key(role));
    expect(said).not.toMatch(/[{}]/);
    if (language === "pl") expect(said).not.toBe(translator("en")(key(role)));
  });
});

describe.each(LANGUAGES)("a tile speaks in its zone's way (%s)", (language) => {
  const words = (en: string, pl: string) => (language === "en" ? en : pl);
  const why = (row: Raw, patch: Raw = {}) => card({ role: "warm", part: 0, ...row }, language, patch).why;

  it("by temperature: below, at and above its setpoint", () => {
    expect(why({ shortfall: 0.5 })).toEqual([words("By temperature: 0.5\u00a0°C below its setpoint", "Według temperatury: brakuje 0,5\u00a0°C do nastawy")]);
    expect(why({ shortfall: 0 })).toEqual([words("By temperature: at its setpoint", "Według temperatury: ma tyle, ile ustawiono")]);
    expect(why({ shortfall: -0.25 })).toEqual([words("By temperature: 0.25\u00a0°C above its setpoint", "Według temperatury: 0,25\u00a0°C powyżej nastawy")]);
  });

  it("by temperature in degrees Fahrenheit", () => {
    expect(why({ shortfall: 0.9 }, { unit: "°F" })).toEqual([words("By temperature: 0.9\u00a0°F below its setpoint", "Według temperatury: brakuje 0,9\u00a0°F do nastawy")]);
  });

  it("by per cent: what it asks for, and nothing of its temperature", () => {
    expect(why({ way: "percent", demand: 7.5, shortfall: 1 })).toEqual([words("By per cent: asks for 7.5%", "Według procentów: prosi o 7,5%")]);
  });

  it("with its way not chosen: both figures and no part", () => {
    expect(why({ role: "no_way", way: null, shortfall: 0.5, demand: 40, part: 50 })).toEqual([
      words("By temperature: 0.5\u00a0°C below its setpoint", "Według temperatury: brakuje 0,5\u00a0°C do nastawy"),
      words("By per cent: asks for 40%", "Według procentów: prosi o 40%"),
    ]);
  });

  it("a way that is not known and a role that is not no_way: neither figure", () => {
    expect(why({ way: null, shortfall: 0.5, demand: 40 })).toEqual([]);
  });

  it.each([null, Number.NaN, "1"])("a figure that is %j makes no line", (bad) => {
    expect(why({ shortfall: bad })).toEqual([]);
    expect(why({ way: "percent", demand: bad })).toEqual([]);
  });

  it("its part, whole per cent rounded down, above 999 as over, nothing for none", () => {
    const part = (value: unknown) => why({ shortfall: null, part: value });
    const line = (share: string) => words(`Gives ${share} of the 100% that start the boiler`, `Daje ${share} ze 100%, przy których rusza kocioł`);
    expect(part(50)).toEqual([line("50%")]);
    expect(part(99.9)).toEqual([line("99%")]);
    expect(part(1200)).toEqual([line(words("over 999%", "ponad 999%"))]);
    for (const none of [0, -5, null, Number.NaN, "50"]) expect(part(none), String(none)).toEqual([]);
  });

  it.each<[Raw, string, string]>([
    [{ own_limit: 0.13 }, "0.13\u00a0°C below its setpoint", "brakuje jej 0,13\u00a0°C"],
    [{ own_limit: 0.13, unit: "°F" }, "0.13\u00a0°F below its setpoint", "brakuje jej 0,13\u00a0°F"],
    [{ way: "percent", own_limit: 7.5 }, "from a request of 7.5%", "od prośby 7,5%"],
    [{ way: "percent", own_limit: 15 }, "from a request of 15%", "od prośby 15%"],
    [{ way: "percent", own_limit: 100 }, "from a request of 100%", "od prośby 100%"],
  ])("from what it calls the boiler by itself: %j", (row, en, pl) => {
    const { unit = "°C", ...rest } = row;
    const [line] = card(rest, language, { unit }).limits;
    expect(line).toContain(words(en, pl));
    expect(line).toContain(words("Starts the boiler by itself", "Sama uruchamia kocioł"));
  });

  it("no line of its own limit where the way or the limit is not known", () => {
    for (const row of [{ own_limit: null }, { own_limit: Number.NaN }, { way: null, role: "no_way" }]) {
      expect(card(row, language).limits).toEqual([]);
    }
  });

  it("a zone that may not call alone says so instead", () => {
    expect(card({ may_call: false }, language).limits).toEqual([
      words("May not call the boiler alone (set in the plugin)", "Nie może sama wołać kotła (tak ustawiono we wtyczce)"),
    ]);
  });

  it("a member of a call that has run: its rest, in its way", () => {
    const rest = (row: Raw, patch: Raw = {}) => ran({ role: "calls", member: "caller", holds: true, ...row }, language, patch).limits.slice(1);
    expect(rest({ to_end: 0.4 })).toEqual([words("The call goes on until it is 0.4\u00a0°C warmer", "Wezwanie trwa, aż ogrzeje się jeszcze o 0,4\u00a0°C")]);
    expect(rest({ to_end: 0.72 }, { unit: "°F" })).toEqual([
      words("The call goes on until it is 0.72\u00a0°F warmer", "Wezwanie trwa, aż ogrzeje się jeszcze o 0,72\u00a0°F"),
    ]);
    expect(rest({ way: "percent", to_end: 7.5 })).toEqual([
      words("The call goes on until its request falls by 7.5%", "Wezwanie trwa, aż jej prośba spadnie jeszcze o 7,5%"),
    ]);
    expect(rest({ may_call: false, to_end: 0.4 })).toEqual([
      words("The call goes on while other zones are heated, then by its setting", "Wezwanie trwa, dopóki grzeją się inne strefy, potem według jej ustawienia"),
    ]);
    for (const bad of [null, Number.NaN, "1"]) expect(rest({ to_end: bad }), String(bad)).toEqual([]);
  });

  it("nothing of an end before the boiler has run, or for a zone that does not hold the call", () => {
    const row = { role: "calls", member: "caller", holds: true, to_end: 0.4 };
    expect(card(row, language).limits).toHaveLength(1);
    expect(ran({ ...row, holds: false }, language).limits).toHaveLength(1);
    expect(ran({ ...row, holds: "true" }, language).limits).toHaveLength(1);
    expect(card(row, language, { house: { fill: 100, ran: "true" } }).limits).toHaveLength(1);
    expect(card(row, language, { house: null }).limits).toHaveLength(1);
  });
});

describe.each(LANGUAGES)("the grey line when the plugin does not decide about the boiler (%s)", (language) => {
  it("none while control is active and the plugin answers heat or idle", () => {
    for (const code of ["heat", "idle"]) expect(card({}, language, { answer: code }).note).toBeNull();
  });

  it.each(["waiting", "unsupported", "taken", "not_configured", "from_the_future"])("control %s: the line", (control) => {
    expect(card({}, language, { control }).note).toBe(NOTE[language]);
  });

  it.each(["active", "waiting", "unsupported"])("answer defer with control %s: the line, on every kind of card", (control) => {
    for (const row of [{}, { role: null }, { state: "skipped", blocked: "zone_off" }, { role: "from_the_future" }]) {
      expect(card(row, language, { answer: "defer", control }).note).toBe(NOTE[language]);
    }
  });
});

describe.each(LANGUAGES)("no answer to read (%s)", (language) => {
  it("not running, not readable and not asked yet say so, claim nothing about the zone", () => {
    const t = translator(language);
    const of = (what: Shown) => zoneCard(what, "entry-living", t, language);
    expect(of({ kind: "not_running" }).head.text).toBe(language === "en" ? "The plugin is not running" : "Wtyczka nie działa");
    expect(of({ kind: "unreadable" }).head.text).toBe(
      language === "en" ? "Cannot be read now; trying again" : "Nie da się teraz odczytać; próbuję dalej",
    );
    for (const one of [of({ kind: "not_running" }), of({ kind: "unreadable" }), of({ kind: "loading" })]) {
      expect(one.limits).toEqual([]);
      expect(one.why).toEqual([]);
    }
  });
});

describe.each(LANGUAGES)("no raw key, no {placeholder} (%s)", (language) => {
  it("on any card of any role, way and control", () => {
    for (const role of [...Object.keys(HEADS), "unreadable", "from_the_future", null]) {
      for (const way of ["temperature", "percent", null]) {
        for (const state of ["asks", "none", "skipped", null]) {
          for (const control of ["active", "waiting", "from_the_future"]) {
            const one = ran({ role, way, state, part: 30, member: "joined", holds: true, to_end: 1, problem: "stale" }, language, { control });
            for (const text of textsOf(one)) {
              expect(text, `${role} ${way} ${state}`).not.toMatch(/\{\w*\}|^(dashboard|entity|issues)\.|undefined|NaN|\[object/);
            }
            expect(one.head.icon).not.toBe("");
            expect(one.head.text).not.toBe("");
          }
        }
      }
    }
  });

  it("a zone without a name is found by its id and worded as any other", () => {
    const one = zoneCard(shown({ zones: [living({ title: "" })] }), "entry-living", translator(language), language);
    expect(one.head.text).toBe((HEADS["calls"] as (typeof HEADS)[string])[2][language]);
  });
});
