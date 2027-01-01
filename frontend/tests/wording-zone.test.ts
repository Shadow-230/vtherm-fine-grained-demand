// What the thermostat's widget says: why the zone is not judged, else the sentence of its role, its
// figure in the way it calls, from what the boiler starts for it and until when the running call goes on for
// it; and the grey line when the plugin does not decide about the boiler now. Each in
// English and in Polish.
import { describe, expect, it } from "vitest";
import type { Shown } from "../src/answer";
import { viewOf } from "../src/answer";
import { temperatureText, zoneCard, type ZoneCard } from "../src/wording";
import { LANGUAGES, textsOf, translator, type Language } from "./languages";
import { answer, bedroom, living, shown, zoneRow, type Raw } from "./made-answers";

type Words = Record<Language, string>;

const ID = "entry-zone";
/** What the house asks for by itself; VT's power threshold is 800 W. */
const HOUSE = { shortage_fill: 0.4, asked_w: 240, threshold_w: 800, hysteresis_w: 50, end_w: null, ran: false };
/** A zone by power: 240 W of its 1000 W. */
const POWER: Raw = { way: "percent", fill: null, asked_w: 240, power_w: 1000, own_limit: null, own_limit_w: 800 };

/** The card of one zone, with the parts of its row and of the answer replaced. */
function card(row: Raw = {}, language: Language = "en", patch: Raw = {}): ZoneCard {
  return zoneCard(shown({ zones: [zoneRow(row)], ...patch }), ID, translator(language), language);
}

/** The same once the boiler has run in the call. */
const ran = (row: Raw, language: Language = "en", patch: Raw = {}): ZoneCard =>
  card(row, language, { house: { ...HOUSE, ran: true }, ...patch });

const HEADS: Record<string, readonly [string, string, Words]> = {
  calls: ["flame", "heat", { en: "Calls the boiler", pl: "Woła kocioł" }],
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
  head_off: [
    "warning",
    "warning",
    {
      en: "Needs heat, but its radiator head (or other heating device) is switched off",
      pl: "Potrzebuje ciepła, ale jej głowica (lub inne urządzenie grzewcze) jest wyłączona",
    },
  ],
  opening_unknown: [
    "warning",
    "warning",
    { en: "Needs heat; not known whether its valve is open", pl: "Potrzebuje ciepła; nie wiadomo, czy jej zawór jest otwarty" },
  ],
  no_power: [
    "warning",
    "warning",
    {
      en: "Needs heat, but the power threshold or its own power is missing in VT: its watts do not count",
      pl: "Potrzebuje ciepła, ale w VT brakuje progu mocy albo jej mocy: jej waty się nie liczą",
    },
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
      en: "Set to call by power, but its thermostat does not say how much it asks for: does not call",
      pl: "Ma wołać według mocy, ale jej termostat nie podaje, o ile mocy prosi: nie woła",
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
    const one = card({ role, state: "asks", fill: 0.2 }, language);
    expect(one.head).toEqual({ icon, tone, text: say(words) });
  });

  it.each(["unsure", "no_percent", "no_way"])("%s without a state still has its own sentence", (role) => {
    const one = card({ role, state: null, fill: null, way: role === "no_way" ? null : "temperature" }, language);
    expect(one.head.text).toBe(say((HEADS[role] as (typeof HEADS)[string])[2]));
  });

  it.each(["unsure", "no_percent"])("%s without a state keeps its known temperature", (role) => {
    const view = viewOf(answer({ zones: [zoneRow({ role, state: null, temperature: 19.5, setpoint: 21, shortfall: 1.5 })] }));
    const said = temperatureText(view.zones[0]!, view, translator(language), language);
    expect(said).toContain(language === "en" ? "19.5\u00a0°C" : "19,5\u00a0°C");
    expect(said).toContain(language === "en" ? "set\u00a0to\u00a021\u00a0°C" : "nastawa\u00a021\u00a0°C");
  });

  it("a zone that adds nothing now and is in no call is not shown as heating anything", () => {
    const adds = (row: Raw, others: Raw[] = []) => zoneCard(shown({ zones: [zoneRow({ role: "adds", state: "asks", ...row }), ...others] }), ID, translator(language), language).head;
    const flame = { icon: "flame", tone: "heat" };
    const pause = { icon: "pause", tone: "idle" };
    // by temperature: a share of nothing
    expect(adds({ fill: 0, may_call: false })).toMatchObject(pause);
    expect(adds({ fill: 0.12 })).toMatchObject(flame);
    // by power: no watts, or one that only helps while no other of its way asks
    expect(adds({ ...POWER, asked_w: 0 })).toMatchObject(pause);
    expect(adds(POWER)).toMatchObject(flame);
    expect(adds({ ...POWER, may_call: false })).toMatchObject(pause);
    expect(adds({ ...POWER, may_call: false }, [living({ role: "adds", member: null })])).toMatchObject(pause);
    expect(adds({ ...POWER, may_call: false }, [bedroom()])).toMatchObject(flame);
    // in the call: it is heated
    for (const member of ["joined", "caller"]) {
      expect(adds({ fill: 0, member }), member).toMatchObject(flame);
      expect(adds({ ...POWER, may_call: false, member }), member).toMatchObject(flame);
    }
  });

  it.each([null, "unreadable"])("role %j: not known now, with the problem and no figures", (role) => {
    const one = card({ role, state: null, problem: "stale", blocked: "stale" }, language);
    expect(one.head.text).toBe(say(UNKNOWN_NOW));
    expect(one.why).toEqual([language === "en" ? "Temperature too old" : "Odczyt temperatury jest zbyt stary"]);
    expect(one.limits).toEqual([]);
  });

  it.each(["joins", "opening", "Calls", "", "from_the_future"])("a role this page does not know (%j) claims nothing", (role) => {
    const one = card({ role, state: "asks", fill: 0.5, member: "caller", holds: true }, language);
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
  const why = (row: Raw, patch: Raw = {}) => card({ role: "warm", ...row }, language, patch).why;

  it("by temperature: below, at and above its setpoint", () => {
    expect(why({ shortfall: 0.5 })).toEqual([words("0.5\u00a0°C below its setpoint", "Brakuje 0,5\u00a0°C do nastawy")]);
    expect(why({ shortfall: 0 })).toEqual([words("At its setpoint", "Ma tyle, ile ustawiono")]);
    expect(why({ shortfall: -0.25 })).toEqual([words("0.25\u00a0°C above its setpoint", "0,25\u00a0°C powyżej nastawy")]);
  });

  it("by temperature in degrees Fahrenheit", () => {
    expect(why({ shortfall: 0.9 }, { unit: "°F" })).toEqual([words("0.9\u00a0°F below its setpoint", "Brakuje 0,9\u00a0°F do nastawy")]);
  });

  it("by power: what it asks for and of what power, and nothing of its temperature", () => {
    expect(why({ ...POWER, demand: 7.5, asked_w: 75, shortfall: 1 })).toEqual([words("Asks for 75\u00a0W of 1000\u00a0W", "Prosi o 75\u00a0W z 1000\u00a0W")]);
    expect(why({ ...POWER, asked_w: 0 })).toEqual([words("Asks for 0\u00a0W of 1000\u00a0W", "Prosi o 0\u00a0W z 1000\u00a0W")]);
  });

  it("by power: a power Versatile Thermostat does not give is said, what is asked for and not known is not", () => {
    for (const power_w of [null, undefined, Number.NaN, "1000"]) {
      expect(why({ ...POWER, asked_w: null, power_w }), String(power_w)).toEqual([words("Its power is not given in Versatile Thermostat", "W Versatile Thermostat nie ma podanej jej mocy")]);
    }
    for (const asked_w of [null, undefined, Number.NaN, "75"]) expect(why({ ...POWER, asked_w }), String(asked_w)).toEqual([]);
  });

  it("by temperature its power says nothing", () => {
    expect(why({ shortfall: 0.5 }).join(" ")).not.toContain("1000");
  });

  it("with its way not chosen: only how far it is from its setpoint", () => {
    expect(why({ role: "no_way", way: null, shortfall: 0.5, demand: 40, asked_w: 400 })).toEqual([words("0.5\u00a0°C below its setpoint", "Brakuje 0,5\u00a0°C do nastawy")]);
  });

  it.each([null, Number.NaN, "1"])("a figure that is %j makes no line", (bad) => {
    expect(why({ shortfall: bad })).toEqual([]);
    expect(why({ ...POWER, asked_w: bad })).toEqual([]);
  });

  const TOGETHER = words("The boiler starts when the zones together ask for 800\u00a0W", "Kocioł rusza, gdy strefy proszą razem o 800\u00a0W");
  const HELPS = words("Never alone, only helps the others", "Nigdy sama, tylko pomaga innym");

  it("by temperature: from how far below its setpoint it starts the boiler by itself, and nothing in watts", () => {
    const lines = (row: Raw, patch: Raw = {}) => card(row, language, patch).limits;
    expect(lines({ own_limit: 0.13 })).toEqual([words("Starts the boiler by itself from 0.13\u00a0°C below its setpoint", "Sama uruchamia kocioł, gdy brakuje jej 0,13\u00a0°C")]);
    expect(lines({ own_limit: 0.13 }, { unit: "°F" })).toEqual([words("Starts the boiler by itself from 0.13\u00a0°F below its setpoint", "Sama uruchamia kocioł, gdy brakuje jej 0,13\u00a0°F")]);
    for (const own_limit of [null, Number.NaN]) expect(lines({ own_limit })).toEqual([]);
    expect(lines({ way: null, role: "no_way" })).toEqual([]);
  });

  it("by power: the threshold of the zones together, and its own watts only where they are fewer", () => {
    const lines = (row: Raw) => card({ ...POWER, ...row }, language, { house: HOUSE }).limits;
    const own = (w: number) => words(`Starts the boiler by itself when it asks for ${w}\u00a0W`, `Sama uruchamia kocioł, gdy prosi o ${w}\u00a0W`);
    // its own limit is the threshold: said once
    expect(lines({ own_limit_w: 800 })).toEqual([TOGETHER]);
    expect(lines({ own_limit_w: 600 })).toEqual([TOGETHER, own(600)]);
    expect(lines({ own_limit_w: 1 })).toEqual([TOGETHER, own(1)]);
    for (const own_limit_w of [null, Number.NaN, "600"]) expect(lines({ own_limit_w })).toEqual([TOGETHER]);
    // a share of the other way says nothing here
    expect(lines({ own_limit_w: null, own_limit: 0.5 })).toEqual([TOGETHER]);
  });

  it("by power without a threshold in Versatile Thermostat: says so, unless the zone has watts of its own", () => {
    const none = words("Versatile Thermostat has no power threshold", "W Versatile Thermostat nie ma progu mocy");
    for (const threshold_w of [null, 0, Number.NaN, "800"]) {
      const lines = (row: Raw) => card({ ...POWER, role: "no_power", state: "asks", ...row }, language, { house: { ...HOUSE, threshold_w } }).limits;
      expect(lines({ own_limit_w: null }), String(threshold_w)).toEqual([none]);
      expect(lines({ own_limit_w: 600 }), String(threshold_w)).toEqual([words("Starts the boiler by itself when it asks for 600\u00a0W", "Sama uruchamia kocioł, gdy prosi o 600\u00a0W")]);
    }
    // the plugin gives no answer now: whether there is one is not known
    expect(card({ ...POWER, own_limit_w: null }, language, { house: null }).limits).toEqual([]);
    expect(card({ ...POWER, own_limit_w: null }, language, { answer: "defer", house: { ...HOUSE, threshold_w: null } }).limits).toEqual([]);
  });

  it("a zone that only helps says so instead of a limit of its own", () => {
    expect(card({ may_call: false }, language).limits).toEqual([HELPS]);
    expect(card({ ...POWER, may_call: false, own_limit_w: null }, language, { house: HOUSE }).limits).toEqual([TOGETHER, HELPS]);
  });

  it("nothing of the other way on a tile", () => {
    const warmth = textsOf(card({ role: "adds", state: "asks", shortfall: 0.5, fill: 0.5 }, language, { house: HOUSE })).join(" ");
    expect(warmth).not.toMatch(/\d\u00a0W\b|threshold|próg/);
    const watts = textsOf(card({ ...POWER, role: "adds", state: "asks", shortfall: 0.5 }, language, { house: HOUSE })).join(" ");
    expect(watts).not.toMatch(/°|setpoint|nastaw/);
  });

  it("a member of a call that has run: its rest, in its way", () => {
    const rest = (row: Raw, patch: Raw = {}) => ran({ role: "calls", member: "caller", holds: true, ...row }, language, patch).limits;
    expect(rest({ to_end: 0.4 })).toEqual([words("The call goes on until it is 0.4\u00a0°C warmer", "Wezwanie trwa, aż będzie cieplej o 0,4\u00a0°C")]);
    expect(rest({ to_end: 0.72 }, { unit: "°F" })).toEqual([
      words("The call goes on until it is 0.72\u00a0°F warmer", "Wezwanie trwa, aż będzie cieplej o 0,72\u00a0°F"),
    ]);
    // the end of the other way is not its end
    expect(rest({ ...POWER, to_end: 0.4, end_w: null })).toEqual([]);
    expect(rest({ to_end: null, end_w: 550 })).toEqual([]);
    expect(rest({ may_call: false, to_end: 0.4 })).toEqual([
      words("The call goes on while other zones are heated, then by its setting", "Wezwanie trwa, dopóki grzeją się inne strefy, potem według jej ustawienia"),
    ]);
    for (const bad of [null, Number.NaN, "1"]) expect(rest({ to_end: bad }), String(bad)).toEqual([]);
  });

  it("a zone by power in a call that has run: until when the zones hold it together, and until when this one does by itself", () => {
    const limits = (end_w: unknown, together: unknown, row: Raw = {}) =>
      ran({ ...POWER, role: "calls", member: "caller", holds: true, end_w, ...row }, language, { house: { ...HOUSE, end_w: together, ran: true } }).limits;
    const TOGETHER_750 = words("The zones by power hold the call together until they ask for less than 750\u00a0W", "Strefy według mocy razem trzymają wezwanie, aż poproszą o mniej niż 750\u00a0W");
    const TOGETHER_0 = words("The zones by power hold the call together until they stop asking", "Strefy według mocy razem trzymają wezwanie, aż przestaną prosić");
    const OWN_550 = words("Holds the call by itself until it asks for less than 550\u00a0W", "Sama trzyma wezwanie, aż poprosi o mniej niż 550\u00a0W");
    const OWN_0 = words("Holds the call by itself until it stops asking", "Sama trzyma wezwanie, aż przestanie prosić");
    expect(limits(null, 750)).toEqual([TOGETHER_750]);
    expect(limits(550, null)).toEqual([OWN_550]);
    expect(limits(550, 750)).toEqual([TOGETHER_750, OWN_550]);
    // a hysteresis as large as the start: until nobody asks
    expect(limits(0, 0)).toEqual([TOGETHER_0, OWN_0]);
    // one that may not call alone still adds to the sum that holds the call
    expect(limits(null, 750, { may_call: false })).toEqual([TOGETHER_750]);
    for (const bad of [null, undefined, Number.NaN, Number.POSITIVE_INFINITY, "750"]) expect(limits(bad, bad), String(bad)).toEqual([]);
  });

  it("nothing of an end before the boiler has run, or for a zone that does not hold the call", () => {
    const row = { role: "calls", member: "caller", holds: true, to_end: 0.4 };
    const ALONE = words("Starts the boiler by itself from 1\u00a0°C below its setpoint", "Sama uruchamia kocioł, gdy brakuje jej 1\u00a0°C");
    expect(card(row, language).limits).toEqual([ALONE]);
    expect(ran({ ...row, holds: false }, language).limits).toEqual([ALONE]);
    expect(ran({ ...row, holds: "true" }, language).limits).toEqual([ALONE]);
    expect(card(row, language, { house: { ...HOUSE, ran: "true" } }).limits).toEqual([ALONE]);
    expect(card(row, language, { house: null }).limits).toEqual([ALONE]);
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
            const one = ran({ role, way, state, fill: 0.3, asked_w: 240, member: "joined", holds: true, to_end: 1, end_w: 50, problem: "stale" }, language, { control });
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
