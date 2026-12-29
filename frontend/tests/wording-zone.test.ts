// What the thermostat's widget says: why the zone is not judged, else the sentence of its role, its
// figures in the way it calls, its points, from what it calls the boiler alone and until when the running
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
  card(row, language, { house: { points: 40, ran: true }, ...patch });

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
  no_power: [
    "warning",
    "warning",
    {
      en: "Needs heat, but the power threshold or its own power is missing in VT: does not start the boiler by itself",
      pl: "Potrzebuje ciepła, ale brakuje progu mocy lub jej mocy w VT: sama nie uruchomi kotła",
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
    const one = card({ role, state: "asks", points: 20 }, language);
    expect(one.head).toEqual({ icon, tone, text: say(words) });
  });

  it.each(["unsure", "no_percent", "no_way"])("%s without a state still has its own sentence", (role) => {
    const one = card({ role, state: null, points: null, way: role === "no_way" ? null : "temperature" }, language);
    expect(one.head.text).toBe(say((HEADS[role] as (typeof HEADS)[string])[2]));
  });

  it.each(["unsure", "no_percent"])("%s without a state keeps its known temperature", (role) => {
    const view = viewOf(answer({ zones: [zoneRow({ role, state: null, temperature: 19.5, setpoint: 21, shortfall: 1.5 })] }));
    const said = temperatureText(view.zones[0]!, view, translator(language), language);
    expect(said).toContain(language === "en" ? "19.5\u00a0°C" : "19,5\u00a0°C");
    expect(said).toContain(language === "en" ? "set to 21\u00a0°C" : "21\u00a0°C");
  });

  it("adds with no points and in no call is not shown as heating anything", () => {
    expect(card({ role: "adds", state: "asks", points: 0, may_call: false }, language).head).toMatchObject({ icon: "pause", tone: "idle" });
    for (const member of ["joined", "caller"]) {
      expect(card({ role: "adds", state: "asks", points: 0, member }, language).head, member).toMatchObject({ icon: "flame", tone: "heat" });
    }
    expect(card({ role: "adds", state: "asks", points: 12 }, language).head.icon).toBe("flame");
  });

  it.each([null, "unreadable"])("role %j: not known now, with the problem and no figures", (role) => {
    const one = card({ role, state: null, problem: "stale", blocked: "stale" }, language);
    expect(one.head.text).toBe(say(UNKNOWN_NOW));
    expect(one.why).toEqual([language === "en" ? "Temperature too old" : "Odczyt temperatury jest zbyt stary"]);
    expect(one.limits).toEqual([]);
  });

  it.each(["joins", "opening", "Calls", "", "from_the_future"])("a role this page does not know (%j) claims nothing", (role) => {
    const one = card({ role, state: "asks", points: 50, member: "caller", holds: true }, language);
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
  const why = (row: Raw, patch: Raw = {}) => card({ role: "warm", points: 0, ...row }, language, patch).why;

  it("by temperature: below, at and above its setpoint", () => {
    expect(why({ shortfall: 0.5 })).toEqual([words("By temperature: 0.5\u00a0°C below its setpoint", "Według temperatury: brakuje 0,5\u00a0°C do nastawy")]);
    expect(why({ shortfall: 0 })).toEqual([words("By temperature: at its setpoint", "Według temperatury: ma tyle, ile ustawiono")]);
    expect(why({ shortfall: -0.25 })).toEqual([words("By temperature: 0.25\u00a0°C above its setpoint", "Według temperatury: 0,25\u00a0°C powyżej nastawy")]);
  });

  it("by temperature in degrees Fahrenheit", () => {
    expect(why({ shortfall: 0.9 }, { unit: "°F" })).toEqual([words("By temperature: 0.9\u00a0°F below its setpoint", "Według temperatury: brakuje 0,9\u00a0°F do nastawy")]);
  });

  it("by per cent: what it asks for and of what power, and nothing of its temperature", () => {
    expect(why({ way: "percent", demand: 7.5, shortfall: 1 })).toEqual([
      words("By per cent: asks for 7.5% of 1000\u00a0W", "Według procentów: prosi o 7,5% z\u00a01000\u00a0W"),
    ]);
    // a power that is not known is not named
    for (const power_w of [null, undefined, Number.NaN, "1000"]) {
      expect(why({ way: "percent", demand: 7.5, power_w }), String(power_w)).toEqual([words("By per cent: asks for 7.5%", "Według procentów: prosi o 7,5%")]);
    }
  });

  it("by temperature its power says nothing", () => {
    expect(why({ shortfall: 0.5 }).join(" ")).not.toContain("1000");
  });

  it("with its way not chosen: both figures and no points", () => {
    expect(why({ role: "no_way", way: null, shortfall: 0.5, demand: 40, points: 50 })).toEqual([
      words("By temperature: 0.5\u00a0°C below its setpoint", "Według temperatury: brakuje 0,5\u00a0°C do nastawy"),
      words("By per cent: asks for 40% of 1000\u00a0W", "Według procentów: prosi o 40% z\u00a01000\u00a0W"),
    ]);
    expect(card({ role: "no_way", way: null, demand: 40, points: 50 }, language).part).toBeNull();
  });

  it("a way that is not known and a role that is not no_way: neither figure", () => {
    expect(why({ way: null, shortfall: 0.5, demand: 40 })).toEqual([]);
  });

  it.each([null, Number.NaN, "1"])("a figure that is %j makes no line", (bad) => {
    expect(why({ shortfall: bad })).toEqual([]);
    expect(why({ way: "percent", demand: bad })).toEqual([]);
  });

  it.each<[number, string, string]>([
    [0.4, "0\u00a0points", "0\u00a0punktów"],
    [1, "1\u00a0point", "1\u00a0punkt"],
    [3, "3\u00a0points", "3\u00a0punkty"],
    [50, "50\u00a0points", "50\u00a0punktów"],
    [99.9, "99\u00a0points", "99\u00a0punktów"],
    [133, "133\u00a0points", "133\u00a0punkty"],
    [1200, "1200\u00a0points", "1200\u00a0punktów"],
  ])("its points, whole and rounded down, as they are: %s", (points, en, pl) => {
    const one = card({ role: "warm", shortfall: null, points }, language);
    expect(one.part).toBe(words(`Gives ${en}; the boiler starts from\u00a0100`, `Daje ${pl}; kocioł rusza od\u00a0100`));
    expect(one.why).toEqual([]);
  });

  it("no points: no sentence of them", () => {
    for (const none of [0, -5, null, Number.NaN, "50"]) expect(card({ points: none }, language).part, String(none)).toBeNull();
  });

  describe("held back while it may not call alone", () => {
    const HELD = words("Has at most as many points as the other zones together", "Ma najwyżej tyle punktów, ile inne strefy razem");
    const UNDER = words(
      "Under 90% it has at most as many points as the other zones together",
      "Poniżej 90% ma najwyżej tyle punktów, ile inne strefy razem",
    );
    /** 60 % of 1000 W, 75 points of 800 W, with `points` of them given. */
    const asks = (points: unknown, row: Raw = {}, patch: Raw = {}) =>
      card({ role: "adds", state: "asks", way: "percent", demand: 60, own_limit: 90, points, ...row }, language, {
        house: { points: 30, threshold_w: 800, ran: false },
        ...patch,
      }).why.slice(1);

    it("said where it gives fewer than its request and power come to", () => {
      expect(asks(30)).toEqual([UNDER]);
      expect(asks(30, { may_call: false })).toEqual([HELD]);
      expect(asks(0, { may_call: false })).toEqual([HELD]);
    });

    it("not said where it gives them all, rounded or not", () => {
      for (const points of [75, 74, 76]) {
        expect(asks(points)).toEqual([]);
        expect(asks(points, { may_call: false })).toEqual([]);
      }
    });

    it("not said where nobody can tell, or it does not add", () => {
      expect(asks(30, { power_w: null })).toEqual([]);
      expect(asks(30, { demand: null })).toEqual([]);
      expect(asks(null)).toEqual([]);
      expect(asks(30, {}, { house: { points: 30, threshold_w: null, ran: false } })).toEqual([]);
      expect(asks(30, {}, { house: null })).toEqual([]);
      expect(asks(30, { role: "calls", member: "caller" })).toEqual([]);
      expect(asks(0, { role: "closed" })).toEqual([]);
    });

    it("by temperature: only where nothing is left of it", () => {
      const by = (points: number, may_call = false) => card({ role: "adds", state: "asks", shortfall: 0.5, points, may_call }, language).why.slice(1);
      expect(by(0)).toEqual([HELD]);
      expect(by(20)).toEqual([]);
      expect(by(0, true)).toEqual([]);
    });
  });

  it("its points cannot be worked out: what it asks for, no points and no limit of its own", () => {
    const row = { role: "no_power", state: "asks", way: "percent", demand: 40, points: null, own_limit: null };
    const one = card(row, language, { house: { points: 0, threshold_w: null, ran: false } });
    expect(one.head).toMatchObject({ icon: "warning", tone: "warning" });
    expect(one.part).toBeNull();
    expect(one.why).toEqual([words("By per cent: asks for 40% of 1000\u00a0W", "Według procentów: prosi o 40% z\u00a01000\u00a0W")]);
    expect(one.limits).toEqual([]);
    expect(card({ ...row, power_w: null }, language).limits).toEqual([]);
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

  it("a zone by per cent whose whole power is under the threshold says that it never gets there alone", () => {
    const never = words(
      "Never reaches Versatile Thermostat's power threshold alone, only helps the others",
      "Sama nie osiągnie progu mocy z Versatile Thermostat, tylko pomaga innym",
    );
    expect(card({ way: "percent", power_w: 500, own_limit: null }, language).limits).toEqual([never]);
    // by temperature, or with one of the two powers not known, there is nothing to say
    expect(card({ power_w: 500, own_limit: null }, language).limits).toEqual([]);
    expect(card({ way: "percent", power_w: null, own_limit: null }, language).limits).toEqual([]);
    expect(card({ way: "percent", own_limit: null }, language, { house: { points: 0, threshold_w: null, ran: false } }).limits).toEqual([]);
    expect(card({ way: "percent", own_limit: null }, language, { house: null }).limits).toEqual([]);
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
    expect(card(row, language, { house: { points: 100, ran: "true" } }).limits).toHaveLength(1);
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
      expect(one.part).toBeNull();
    }
  });
});

describe.each(LANGUAGES)("no raw key, no {placeholder} (%s)", (language) => {
  it("on any card of any role, way and control", () => {
    for (const role of [...Object.keys(HEADS), "unreadable", "from_the_future", null]) {
      for (const way of ["temperature", "percent", null]) {
        for (const state of ["asks", "none", "skipped", null]) {
          for (const control of ["active", "waiting", "from_the_future"]) {
            const one = ran({ role, way, state, points: 30, member: "joined", holds: true, to_end: 1, problem: "stale" }, language, { control });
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
