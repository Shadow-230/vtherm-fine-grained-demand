// What the thermostat's widget says (plan H §5.2 and §15.3): the first row that holds, by `role`, then
// `state`; the rule and what else is said of the zone; the plugin's own thresholds for it; and the
// grey line when the plugin does not decide about the boiler now. Each row in English and in Polish.
import { describe, expect, it } from "vitest";
import { FIXTURES, answerOf, shownOf, type FixtureName } from "./fixtures";
import { LANGUAGES, houseShown, textsOf, translator, vt, zone, zoneById, type Language } from "./support";
import { zoneCard } from "../src/wording";

type Words = Record<Language, string>;

describe.each(LANGUAGES)("the first row that holds (%s)", (language) => {
  const say = (words: Words) => words[language];

  it("the last check failed: not known now, whatever the zone", () => {
    const words: Words = { en: "Not known now: the last check failed", pl: "Teraz nie wiadomo: ostatnie sprawdzenie się nie udało" };
    for (const id of ["entry-garage", "entry-anything", ""]) {
      const card = zoneById("heat-failed", id, language);
      expect(card.head.text).toBe(say(words));
      expect(card.why).toEqual([]);
      expect(card.limits).toEqual([]);
    }
    const sent = answerOf("heat-requests", { reason: "evaluation_failed" });
    expect(zoneCard(shownOf("heat-requests", sent), "entry-living", translator(language), language).head.text).toBe(say(words));
  });

  it("a state that is not known: not known now, with the problem", () => {
    const card = zone("heat-requests", "Study", {}, language);
    expect(card.head.text).toBe(say({ en: "Not known now", pl: "Teraz nie wiadomo" }));
    expect(card.why).toEqual([say({ en: "Temperature too old", pl: "Odczyt temperatury jest zbyt stary" })]);
    expect(card.limits).toEqual([]);
  });

  it("a state that is not known and no problem: not known now, no problem named", () => {
    const card = zone("heat-requests", "Study", { problem: null }, language);
    expect(card.head.text).toBe(say({ en: "Not known now", pl: "Teraz nie wiadomo" }));
    expect(card.why).toEqual([]);
  });

  it("a zone that cannot be read, whatever its state says, is not known", () => {
    const card = zone("heat-requests", "Living room", { role: "unreadable", state: "full" }, language);
    expect(card.head.text).toBe(say({ en: "Not known now", pl: "Teraz nie wiadomo" }));
  });

  it("each problem in its own words, a problem this page does not know in general words", () => {
    const problems: Record<string, Words> = {
      unlinked: { en: "Not reached through Versatile Thermostat", pl: "Strefa nie jest dostępna przez Versatile Thermostat" },
      not_ready: { en: "Versatile Thermostat not ready", pl: "Versatile Thermostat nie jest gotowy" },
      safety: { en: "Versatile Thermostat's safety mode", pl: "Tryb bezpieczeństwa Versatile Thermostat" },
      stale: { en: "Temperature too old", pl: "Odczyt temperatury jest zbyt stary" },
    };
    for (const [problem, words] of Object.entries(problems)) {
      expect(zone("heat-requests", "Study", { problem }, language).why).toEqual([say(words)]);
    }
    const unknown = zone("heat-requests", "Study", { problem: "from_the_future" }, language).why;
    expect(unknown).toHaveLength(1);
    expect(unknown[0]).not.toMatch(/entity\.|dashboard\.|from_the_future/);
  });

  it.each<[string, Record<string, unknown>, Words]>([
    ["off", { blocked: "zone_off" }, { en: "No: the zone is off", pl: "Nie: strefa jest wyłączona" }],
    ["window open", { blocked: "window_open" }, { en: "No: its window is open", pl: "Nie: okno jest otwarte" }],
  ])("skipped, %s", (_label, change, words) => {
    const card = zone("idle-no-requests", "Cellar", { state: "skipped", ...change }, language);
    expect(card.head.text).toBe(say(words));
    expect(card.head.tone).toBe("idle");
    expect(card.limits).toEqual([]);
    expect(card.why).toEqual([]);
  });

  it("skipped, both fixtures' own zones", () => {
    expect(zone("idle-no-requests", "Cellar", {}, language).head.text).toBe(say({ en: "No: the zone is off", pl: "Nie: strefa jest wyłączona" }));
    expect(zone("idle-no-requests", "Guest room", {}, language).head.text).toBe(say({ en: "No: its window is open", pl: "Nie: okno jest otwarte" }));
  });

  it("skipped for a reason this page does not know: still a no, without saying which", () => {
    const card = zone("idle-no-requests", "Cellar", { blocked: "from_the_future" }, language);
    expect(card.head.text).toMatch(language === "en" ? /^No: / : /^Nie: /);
    expect(card.limits).toEqual([]);
  });

  it("closed and asking: it asks, but does not count, with its rule", () => {
    const card = zone("heat-requests", "Kitchen", {}, language);
    expect(card.head.text).toBe(say({ en: "It asks, but does not count: it is closed", pl: "Prosi, ale się nie liczy: jest zamknięta" }));
    expect(card.why).toEqual([say({ en: "Its regulator asks for heat", pl: "Regulator prosi o ciepło" })]);
  });

  it("opening not known and asking: it asks, but does not count, it is not known whether it is open", () => {
    const card = zone("idle-opening-unknown", "Living room", {}, language);
    expect(card.head.text).toBe(
      say({
        en: "It asks, but does not count: it is not known whether it is open",
        pl: "Prosi, ale się nie liczy: nie wiadomo, czy jest otwarta",
      }),
    );
    expect(card.why).toEqual([say({ en: "Its regulator asks for heat", pl: "Regulator prosi o ciepło" })]);
  });

  it("closed, asking nothing: it would count by the power of its heating, but it is closed", () => {
    const card = zone("heat-power", "Annex", {}, language);
    expect(card.head.text).toBe(
      say({
        en: "It would count by the power of its heating, but it is closed",
        pl: "Liczyłaby się moc jej ogrzewania, ale jest zamknięta",
      }),
    );
    expect(card.why).toEqual([]);
  });

  it("opening not known, asking nothing: it would count by the power of its heating, but it is not known whether it is open", () => {
    const card = zone("heat-power", "Annex", { role: "opening_unknown" }, language);
    expect(card.head.text).toMatch(language === "en" ? /^It would count by the power of its heating, but / : /^Liczyłaby się moc jej ogrzewania, ale /);
    expect(card.head.text).toMatch(language === "en" ? /known whether it is open|not known/ : /nie wiadomo/);
    expect(card.head.text).not.toMatch(/closed|zamknięta/);
  });

  it("full: yes, it asks for heat, with its rule", () => {
    const card = zone("heat-requests", "Living room", {}, language);
    expect(card.head.text).toBe(say({ en: "Yes, it asks for heat", pl: "Tak, prosi o ciepło" }));
    expect(card.head.tone).toBe("heat");
    expect(card.why).toEqual([say({ en: "Its regulator asks for heat", pl: "Regulator prosi o ciepło" })]);
  });

  it("full by the wait: the rule is that it has been below its setpoint for long", () => {
    const card = zone("heat-requests", "Bedroom", {}, language);
    expect(card.why).toEqual([say({ en: "Below its setpoint for long", pl: "Długo poniżej temperatury zadanej" })]);
  });

  it("partial while the answer is heat: it helps keep the heat on", () => {
    const card = zone("heat-held", "Hallway", {}, language);
    expect(card.head.text).toBe(say({ en: "Partly: it helps keep the heat on", pl: "Częściowo: pomaga utrzymać grzanie" }));
    expect(card.head.tone).toBe("heat");
    expect(card.why[0]).toBe(say({ en: "Somewhat below its setpoint", pl: "Trochę poniżej temperatury zadanej" }));
  });

  it.each(["idle", "defer"])("partial while the answer is %s: its request alone is usually not enough", (answer) => {
    const card = zone("idle-too-little", "Hallway", {}, language, { answer });
    expect(card.head.text).toBe(
      say({ en: "Partly: its request alone is usually not enough", pl: "Częściowo: sama jej prośba zwykle nie wystarcza" }),
    );
  });

  it("power only: it does not ask, but the power of its heating counts", () => {
    const card = zone("heat-power", "Floor", {}, language);
    expect(card.head.text).toBe(
      say({ en: "It does not ask, but the power of its heating counts", pl: "Nie prosi, ale liczy się moc jej ogrzewania" }),
    );
    expect(card.head.tone).toBe("heat");
  });

  it("none, waiting: not yet, cooler than its setpoint for n minutes", () => {
    const card = zone("idle-no-requests", "Bedroom", {}, language);
    expect(card.head.text).toBe(
      say({ en: "Not yet: cooler than its setpoint for 1 min", pl: "Jeszcze nie: od 1 min chłodniejsza, niż ustawiono" }),
    );
    expect(card.head.tone).toBe("idle");
    const later = zone("idle-no-requests", "Bedroom", { waiting_min: 7 }, language);
    expect(later.head.text).toBe(
      say({ en: "Not yet: cooler than its setpoint for 7 min", pl: "Jeszcze nie: od 7 min chłodniejsza, niż ustawiono" }),
    );
  });

  it("none: not enough to ask, close to its setpoint, and its demand is not high", () => {
    const card = zone("idle-no-requests", "Living room", {}, language);
    expect(card.head.text).toBe(
      say({
        en: "Not enough to ask: close to its setpoint, and its demand is not high",
        pl: "Za mało, by prosić: blisko temperatury zadanej, a zapotrzebowanie nie jest duże",
      }),
    );
    expect(card.head.tone).toBe("idle");
  });

  it("none: each part only when its figure is known", () => {
    const close = language === "en" ? "close to its setpoint" : "blisko temperatury zadanej";
    const low = language === "en" ? "its demand is not high" : "zapotrzebowanie nie jest duże";
    const start = language === "en" ? /^Not enough to ask/ : /^Za mało, by prosić/;
    const cases: [Record<string, unknown>, boolean, boolean][] = [
      [{}, true, true],
      [{ demand: null }, true, false],
      [{ shortfall: null }, false, true],
      [{ demand: null, shortfall: null }, false, false],
    ];
    for (const [change, hasClose, hasLow] of cases) {
      const text = zone("idle-no-requests", "Living room", change, language).head.text;
      expect(text).toMatch(start);
      expect(text.includes(close), JSON.stringify(change)).toBe(hasClose);
      expect(text.includes(low), JSON.stringify(change)).toBe(hasLow);
    }
  });

  it("not counted (in `others`): Versatile Thermostat's central boiler does not count it, in grey", () => {
    const card = zoneById("heat-requests", "entry-garage", language);
    expect(card.head.text).toBe(
      say({
        en: "No: Versatile Thermostat's central boiler does not count this thermostat. Tick it there if it heats from the boiler",
        pl: "Nie: kocioł centralny w Versatile Thermostat nie liczy tego termostatu. Zaznacz go tam, jeśli grzeje z kotła",
      }),
    );
    expect(card.head.tone).toBe("idle");
    expect(card.limits).toEqual([]);
  });

  it("in neither list: not known yet", () => {
    for (const id of ["entry-nowhere", ""]) {
      const card = zoneById("heat-requests", id, language);
      expect(card.head.text).toBe(say({ en: "Not known yet", pl: "Jeszcze nie wiadomo" }));
      expect(card.limits).toEqual([]);
    }
  });

  it("a thermostat that is in `others` is not mistaken for another zone", () => {
    expect(zoneById("idle-no-zones", "entry-cellar", language).head.text).toMatch(language === "en" ? /^No: / : /^Nie: /);
    expect(zoneById("idle-no-zones", "entry-garage", language).head.text).toMatch(language === "en" ? /^No: / : /^Nie: /);
  });

  it("a zone with a request state this page does not know is not known, never asking", () => {
    const card = zone("heat-requests", "Living room", { state: "asking_harder" }, language);
    expect(card.head.text).toBe(say({ en: "Not known now", pl: "Teraz nie wiadomo" }));
  });

  it("a zone with a role this page does not know does not say it asks", () => {
    const card = zone("heat-requests", "Living room", { role: "from_the_future" }, language);
    expect(card.head.text).not.toBe(say({ en: "Yes, it asks for heat", pl: "Tak, prosi o ciepło" }));
  });

  it("a rule this page does not know gets a general text, not a raw key", () => {
    const card = zone("heat-requests", "Living room", { rule: "from_the_future" }, language);
    expect(card.head.text).toBe(say({ en: "Yes, it asks for heat", pl: "Tak, prosi o ciepło" }));
    expect(card.why).toHaveLength(1);
    expect(card.why[0]).not.toMatch(/entity\.|dashboard\.|from_the_future/);
    expect(card.why[0]).not.toBe("");
  });
});

describe.each(LANGUAGES)("what else is said of an asking zone (%s)", (language) => {
  it("a partial zone: how long it has been cooler than its setpoint", () => {
    const card = zone("heat-requests", "Hallway", {}, language);
    expect(card.why).toEqual([
      language === "en" ? "Somewhat below its setpoint" : "Trochę poniżej temperatury zadanej",
      language === "en" ? "Cooler than its setpoint for 4 min" : "Od 4 min chłodniejsza, niż ustawiono",
    ]);
  });

  it("a partial zone with no wait running: no 'cooler' line", () => {
    const card = zone("heat-requests", "Hallway", { waiting_min: null }, language);
    expect(card.why).toHaveLength(1);
  });

  it("a zone that counts double", () => {
    const card = zone("heat-alone", "Attic", {}, language);
    expect(card.why).toEqual([
      language === "en" ? "Below its setpoint for long" : "Długo poniżej temperatury zadanej",
      language === "en" ? "This zone counts double" : "Ta strefa liczy się podwójnie",
    ]);
  });

  it("a zone that may start the boiler alone but does not ask is not said to count double", () => {
    const card = zone("heat-alone", "Attic", { state: "none", rule: "none", waiting_min: null, shortfall: 0 }, language);
    expect(textsOf(card).join(" ")).not.toMatch(/double|podwójnie/);
  });

  it("a zone that does not may-start-alone is not said to count double", () => {
    expect(textsOf(zone("heat-requests", "Living room", {}, language)).join(" ")).not.toMatch(/double|podwójnie/);
  });
});

describe.each(LANGUAGES)("the plugin's own thresholds for the zone (%s)", (language) => {
  const pl = language === "pl";

  it("the defaults: demand, and how far below its setpoint it must be", () => {
    const card = zone("heat-requests", "Living room", {}, language);
    expect(card.limits).toEqual([
      pl ? "Zapotrzebowanie: 97% (prosi od 95%, przestaje poniżej 10%)" : "Demand: 97% (asks from 95%, until below 10%)",
      pl
        ? "1,2 °C poniżej temperatury zadanej (prosi od 0,3 °C po 5 min, od 2 °C bez czekania; pomaga od 0,25 °C)"
        : "1.2 °C below its setpoint (asks from 0.3 °C after 5 min, from 2 °C without waiting; helps from 0.25 °C)",
    ]);
  });

  it("the settings now in force: other figures, partial requests off", () => {
    const card = zone("idle-custom-limits", "Bedroom", {}, language);
    expect(card.limits).toEqual([
      pl ? "Zapotrzebowanie: 40% (prosi od 90%, przestaje poniżej 15%)" : "Demand: 40% (asks from 90%, until below 15%)",
      pl
        ? "0,8 °C poniżej temperatury zadanej (prosi od 0,5 °C po 15 min, od 2 °C bez czekania)"
        : "0.8 °C below its setpoint (asks from 0.5 °C after 15 min, from 2 °C without waiting)",
    ]);
  });

  it("in degrees Fahrenheit", () => {
    const card = zone("heat-fahrenheit", "Living room", {}, language);
    expect(card.limits[1]).toBe(
      pl
        ? "1,8 °F poniżej temperatury zadanej (prosi od 0,54 °F po 5 min, od 3,6 °F bez czekania; pomaga od 0,45 °F)"
        : "1.8 °F below its setpoint (asks from 0.54 °F after 5 min, from 3.6 °F without waiting; helps from 0.45 °F)",
    );
  });

  // Plan H §15.8 item 6: the shortfall comes with two decimals, as the limits do, so that a shortfall at
  // the threshold reads the same as the threshold.
  it.each<[string, string, number, string, string]>([
    ["heat-fahrenheit", "Living room", 0.54, "0.54 °F", "0,54 °F"],
    ["heat-requests", "Living room", 0.25, "0.25 °C", "0,25 °C"],
    ["heat-requests", "Living room", 0.04, "0.04 °C", "0,04 °C"],
    ["heat-requests", "Living room", 0.3, "0.3 °C", "0,3 °C"],
    ["heat-fahrenheit", "Living room", 0.09, "0.09 °F", "0,09 °F"],
  ])("the shortfall beside its limit, in two decimals: %s %s %s", (name, title, shortfall, en, pl) => {
    const card = zone(name as FixtureName, title, { shortfall }, language);
    expect(card.limits[1]?.startsWith(`${language === "pl" ? pl : en} ${language === "pl" ? "poniżej" : "below"}`)).toBe(true);
    expect(card.limits[1]).not.toMatch(/NaN|null|undefined/);
  });

  it("a shortfall of 0.3 K in degrees Fahrenheit reads 0.54 beside the limit 0.54, not 0.5", () => {
    const card = zone("heat-fahrenheit", "Living room", { shortfall: 0.54 }, language);
    const [lack, limit] = [/^([\d.,]+) °F/.exec(card.limits[1] ?? "")?.[1], /asks from ([\d.,]+) °F|prosi od ([\d.,]+) °F/.exec(card.limits[1] ?? "")];
    expect(lack).toBe(language === "pl" ? "0,54" : "0.54");
    expect(limit?.[1] ?? limit?.[2]).toBe(lack);
  });

  it("at or above its setpoint: at its setpoint, the bracket kept", () => {
    const bracket = pl
      ? "(prosi od 0,3 °C po 5 min, od 2 °C bez czekania; pomaga od 0,25 °C)"
      : "(asks from 0.3 °C after 5 min, from 2 °C without waiting; helps from 0.25 °C)";
    const at = pl ? "Ma tyle, ile ustawiono" : "At its setpoint";
    for (const shortfall of [0, -0.4]) {
      const card = zone("idle-no-requests", "Living room", { shortfall }, language);
      expect(card.limits[1]).toBe(`${at} ${bracket}`);
    }
  });

  it("a figure that is not known is a dash, the bracket kept", () => {
    const card = zone("idle-no-requests", "Living room", { shortfall: null, demand: null }, language);
    expect(card.limits).toEqual([
      pl ? "Zapotrzebowanie: — (prosi od 95%, przestaje poniżej 10%)" : "Demand: — (asks from 95%, until below 10%)",
      pl
        ? "— poniżej temperatury zadanej (prosi od 0,3 °C po 5 min, od 2 °C bez czekania; pomaga od 0,25 °C)"
        : "— below its setpoint (asks from 0.3 °C after 5 min, from 2 °C without waiting; helps from 0.25 °C)",
    ]);
  });

  it("a limit that is not known is a dash too, never NaN or null", () => {
    const limits = { ...(answerOf("heat-requests")["limits"] as object), demand_on: null, demand_off: null, wait_on: null, wait_min: null };
    const card = zone("heat-requests", "Living room", {}, language, { limits });
    for (const text of card.limits) {
      expect(text).toContain("—");
      expect(text).not.toMatch(/NaN|null|undefined|\{/);
    }
  });

  it("for every zone whose state is known: asking, quiet, waiting, closed, power only", () => {
    const known: [Parameters<typeof zone>[0], string][] = [
      ["heat-requests", "Living room"],
      ["heat-requests", "Kitchen"],
      ["heat-requests", "Hallway"],
      ["heat-power", "Floor"],
      ["heat-power", "Annex"],
      ["idle-no-requests", "Bedroom"],
      ["idle-no-requests", "Living room"],
    ];
    for (const [name, title] of known) expect(zone(name, title, {}, language).limits, `${name} ${title}`).toHaveLength(2);
  });

  it("not for a zone that is skipped, not counted, not known or in neither list", () => {
    expect(zone("heat-power", "Guest room", {}, language).limits).toEqual([]);
    expect(zone("idle-no-requests", "Cellar", {}, language).limits).toEqual([]);
    expect(zone("heat-requests", "Study", {}, language).limits).toEqual([]);
    expect(zoneById("heat-requests", "entry-garage", language).limits).toEqual([]);
    expect(zoneById("heat-requests", "entry-nowhere", language).limits).toEqual([]);
  });

  it("no demand figure of the zone's own without a demand: the line says so with a dash", () => {
    const card = zone("heat-requests", "Kitchen", { demand: null }, language);
    expect(card.limits[0]).toContain("—");
  });

  describe("with the regulator rule switched off (plan J, B.6 `zone.demand_no_rule`)", () => {
    const off = (): { limits: Record<string, unknown> } => ({
      limits: { ...(answerOf("heat-requests")["limits"] as Record<string, unknown>), demand_rule: false },
    });
    const line = (demand: string): string =>
      pl
        ? `Zapotrzebowanie: ${demand} (wtyczka na nie teraz nie reaguje: wyłączone w ustawieniach)`
        : `Demand: ${demand} (the plugin does not react to it now: switched off in the settings)`;

    it("the demand line says the plugin does not react, and names no threshold", () => {
      const card = zone("heat-requests", "Living room", {}, language, off());
      expect(card.limits[0]).toBe(line("97%"));
      expect(card.limits[0]).not.toMatch(/95|10%/);
    });

    it("the line about the shortfall is the same as with the rule on", () => {
      const on = zone("heat-requests", "Living room", {}, language);
      const without = zone("heat-requests", "Living room", {}, language, off());
      expect(without.limits).toHaveLength(2);
      expect(without.limits[1]).toBe(on.limits[1]);
    });

    it("a demand that is not known is a dash, never NaN or null", () => {
      const card = zone("heat-requests", "Kitchen", { demand: null }, language, off());
      expect(card.limits[0]).toBe(line("—"));
    });

    it("a limit that says nothing of the rule (an older plugin): the thresholds, as before", () => {
      const limits = { ...(answerOf("heat-requests")["limits"] as Record<string, unknown>) };
      delete limits["demand_rule"];
      const card = zone("heat-requests", "Living room", {}, language, { limits });
      expect(card.limits[0]).toBe(pl ? "Zapotrzebowanie: 97% (prosi od 95%, przestaje poniżej 10%)" : "Demand: 97% (asks from 95%, until below 10%)");
    });

    it("a zone whose state is not known still has no limits at all", () => {
      expect(zone("heat-requests", "Study", {}, language, off()).limits).toEqual([]);
    });

    it("the other cards and the house tile do not change with it", () => {
      const on = zone("heat-requests", "Living room", {}, language);
      const without = zone("heat-requests", "Living room", {}, language, off());
      expect(without.head).toEqual(on.head);
      expect(without.why).toEqual(on.why);
      expect(textsOf(houseShown(shownOf("heat-requests", off()), language)).join(" ")).not.toMatch(/switched off in the settings|wyłączone w ustawieniach/);
    });
  });
});

describe.each(LANGUAGES)("the grey line when the plugin does not decide about the boiler (%s)", (language) => {
  const note = language === "en" ? "The plugin does not decide about the boiler now; see the Overview" : "Wtyczka nie decyduje teraz o kotle; zobacz stronę Przegląd";

  it("none while control is active", () => {
    expect(zone("heat-requests", "Living room", {}, language).note).toBeNull();
  });

  it.each(["waiting", "unsupported", "taken", "not_configured"])("control %s: the line", (control) => {
    const card = zone("heat-requests", "Living room", {}, language, { control });
    expect(card.note).toBe(note);
    expect(card.head.text).toBe(language === "en" ? "Yes, it asks for heat" : "Tak, prosi o ciepło");
  });

  it("a control this page does not know: the line, and not 'active'", () => {
    expect(zone("heat-requests", "Living room", {}, language, { control: "from_the_future" }).note).toBe(note);
  });

  // Plan H §15.8 item 1: under defer the plugin does not decide, whatever `control` says.
  it.each(["active", "waiting", "unsupported", "taken", "not_configured"])("answer defer with control %s: the line", (control) => {
    const card = zone("heat-requests", "Living room", {}, language, { answer: "defer", control });
    expect(card.note).toBe(note);
  });

  it("defer with control active and a full zone: the zone asks, the tile says the plugin does not decide", () => {
    const card = zone("defer-active-full-zone", "Living room", {}, language);
    expect(card.head.text).toBe(language === "en" ? "Yes, it asks for heat" : "Tak, prosi o ciepło");
    expect(card.note).toBe(note);
  });

  it("defer with control active: the house and the zone tile say the same, that Versatile Thermostat decides", () => {
    const answer = shownOf("defer-active-full-zone");
    const zoneTile = zoneCard(answer, "entry-living", translator(language), language);
    const houseTile = houseShown(answer, language, vt({ state: "off", count: 1, countThreshold: 2 }));
    // The house names Versatile Thermostat's thresholds as deciding, the zone says the plugin does not.
    expect(zoneTile.note).toBe(note);
    expect(houseTile.vtLimits?.text).toMatch(language === "en" ? /^Versatile Thermostat's own thresholds decide now/ : /^Teraz decydują progi Versatile Thermostat/);
    expect(houseTile.limits).toEqual([]);
    expect(houseTile.head.text).toBe(language === "en" ? "No answer now" : "Teraz brak odpowiedzi");
    // Neither says the plugin decides, nor follows it.
    expect(textsOf(houseTile).join(" ")).not.toMatch(/follows this plugin|słucha tej wtyczki|Heat needed|Ciepło potrzebne/);
  });

  it("no note, as before, while the plugin answers heat or idle and control is active", () => {
    for (const answer of ["heat", "idle"]) {
      expect(zone("heat-requests", "Living room", {}, language, { answer, control: "active" }).note, answer).toBeNull();
    }
  });
});

describe.each(LANGUAGES)("no answer to read (%s)", (language) => {
  it("not running, not readable and not asked yet say so, claim nothing about the zone", () => {
    const t = translator(language);
    const running = zoneCard({ kind: "not_running" }, "entry-living", t, language);
    expect(running.head.text).toBe(language === "en" ? "The plugin is not running" : "Wtyczka nie działa");
    const unreadable = zoneCard({ kind: "unreadable" }, "entry-living", t, language);
    expect(unreadable.head.text).toBe(language === "en" ? "Cannot be read now; trying again" : "Nie da się teraz odczytać; próbuję dalej");
    for (const card of [running, unreadable, zoneCard({ kind: "loading" }, "entry-living", t, language)]) {
      expect(card.limits).toEqual([]);
      expect(card.why).toEqual([]);
      expect(card.head.text).not.toMatch(/asks for heat|prosi o ciepło/);
    }
  });
});

describe.each(LANGUAGES)("no raw key, no {placeholder} (%s)", (language) => {
  it("in any zone of any shared answer, with any control", () => {
    for (const name of Object.keys(FIXTURES) as FixtureName[]) {
      const answer = answerOf(name);
      const ids = [...(answer["zones"] as { id: string }[]).map((row) => row.id), ...(answer["others"] as string[]), "entry-nowhere"];
      for (const control of ["active", "waiting", "unsupported", "taken", "not_configured", "from_the_future"]) {
        for (const id of ids) {
          const card = zoneById(name, id, language, { control });
          for (const text of textsOf(card)) {
            expect(text, `${name} ${id} ${control}`).not.toMatch(/\{\w*\}|^(dashboard|entity|issues)\.|undefined|NaN|\[object/);
          }
          expect(card.head.icon).not.toBe("");
          expect(card.head.text).not.toBe("");
        }
      }
    }
  });
});

describe.each(LANGUAGES)("the role `opening` and a role this page does not know (%s)", (language) => {
  const say = (words: Words) => words[language];
  const OPENING: Words = {
    en: "Asks, its valve has just opened: counts after a short delay",
    pl: "Prosi o ciepło, zawór dopiero się otworzył: policzy się po krótkiej chwili",
  };
  const UNKNOWN: Words = { en: "This page does not know how this zone counts", pl: "Ta strona nie wie, jak liczy się ta strefa" };
  const ASKS = /^(Yes, it asks|It asks|Tak, prosi|Prosi, ale)/;

  it("a zone that asks and whose valve has just opened: it asks, counts after a short delay, with its rule", () => {
    const card = zone("idle-opening", "Living room", {}, language);
    expect(card.head.text).toBe(say(OPENING));
    expect(card.head.tone).toBe("idle");
    expect(card.why).toEqual([say({ en: "Its regulator asks for heat", pl: "Regulator prosi o ciepło" })]);
    expect(card.limits).toHaveLength(2);
  });

  it("is not told apart from a zone that is closed", () => {
    const opening = zone("idle-opening", "Living room", {}, language).head.text;
    const closed = zone("idle-opening", "Bedroom", {}, language).head.text;
    expect(opening).not.toBe(closed);
    expect(closed).toBe(say({ en: "It asks, but does not count: it is closed", pl: "Prosi, ale się nie liczy: jest zamknięta" }));
  });

  it("says nothing of a closed or an unknown opening", () => {
    const text = zone("idle-opening", "Living room", {}, language).head.text;
    expect(text).not.toMatch(/closed|zamknięta|not known|nie wiadomo/);
  });

  it("keeps the grey line where the plugin does not decide", () => {
    expect(zone("idle-opening", "Living room", {}, language, { control: "taken" }).note).not.toBeNull();
    expect(zone("idle-opening", "Living room", {}, language).note).toBeNull();
  });

  it("opening without a request does not say it asks", () => {
    const card = zone("idle-opening", "Living room", { state: "none", rule: "none" }, language);
    expect(card.head.text).not.toBe(say(OPENING));
    expect(card.head.text).not.toMatch(ASKS);
  });

  it.each<[string, unknown]>([
    ["a code of the future", "from_the_future"],
    ["an empty text", ""],
    ["null", null],
    ["a number", 5],
    ["a list", ["counted"]],
    ["a code of the right words, wrong case", "Counted"],
  ])("a role that is %s: the general text, never 'asks'", (_label, role) => {
    for (const state of ["full", "partial"]) {
      const card = zone("heat-requests", "Living room", { role, state }, language);
      expect(card.head.text).toBe(say(UNKNOWN));
      expect(card.head.text).not.toMatch(ASKS);
      expect(card.head.tone).toBe("unknown");
      expect(card.why).toEqual([]);
      expect(card.limits).toEqual([]);
    }
  });

  it("a role it does not know, with the plugin not deciding: the general text and the grey line", () => {
    const card = zone("heat-requests", "Living room", { role: "from_the_future" }, language, { control: "taken" });
    expect(card.head.text).toBe(say(UNKNOWN));
    expect(card.note).not.toBeNull();
  });

  it("the known roles never get the general text", () => {
    for (const role of ["counted", "power_only", "closed", "opening", "opening_unknown", "joins", "quiet"]) {
      for (const state of ["none", "partial", "full"]) {
        const card = zone("heat-requests", "Living room", { role, state }, language);
        expect(card.head.text, `${role} ${state}`).not.toBe(say(UNKNOWN));
      }
    }
  });

  it("a zone that cannot be read, or is skipped, is worded before the role is looked at", () => {
    const unreadable = zone("heat-requests", "Living room", { role: "unreadable", state: null }, language);
    expect(unreadable.head.text).toBe(say({ en: "Not known now", pl: "Teraz nie wiadomo" }));
    const skipped = zone("heat-requests", "Living room", { role: "from_the_future", state: "skipped", blocked: "zone_off" }, language);
    expect(skipped.head.text).toBe(say({ en: "No: the zone is off", pl: "Nie: strefa jest wyłączona" }));
  });
});

describe.each(LANGUAGES)("the role `joins`: a zone held back by its switch (%s)", (language) => {
  const say = (words: Words) => words[language];
  const JOINS: Words = {
    en: "Asks, but may not call the boiler alone now: counts once an open zone that may call asks too",
    pl: "Prosi o ciepło, ale teraz nie może sama wzywać kotła: policzy się, gdy poprosi też otwarta strefa, która może",
  };
  // Plan H §15.8 item 5: held back and not asking, it adds only its power.
  const JOINS_NONE: Words = {
    en: "Does not ask; may not call the boiler alone now",
    pl: "Nie prosi; teraz nie może sama wzywać kotła",
  };
  const UNKNOWN: Words = { en: "This page does not know how this zone counts", pl: "Ta strona nie wie, jak liczy się ta strefa" };

  it("says it asks, may not call the boiler alone now, and counts once a zone that may call asks too, with its rule", () => {
    const card = zone("idle-only-joining", "Attic", {}, language);
    expect(card.head.text).toBe(say(JOINS));
    expect(card.head.tone).toBe("idle");
    expect(card.why).toEqual([say({ en: "Below its setpoint for long", pl: "Długo poniżej temperatury zadanej" })]);
    expect(card.limits).toHaveLength(2);
    expect(card.note).toBeNull();
    const demand = zone("idle-only-joining", "Study", {}, language);
    expect(demand.head.text).toBe(say(JOINS));
    expect(demand.why).toEqual([say({ en: "Its regulator asks for heat", pl: "Regulator prosi o ciepło" })]);
  });

  it("state partial: as for full, the same words and its rule", () => {
    const card = zone("idle-only-joining", "Attic", { state: "partial", rule: "partial_shortfall" }, language);
    expect(card.head.text).toBe(say(JOINS));
    expect(card.why).toEqual([say({ en: "Somewhat below its setpoint", pl: "Trochę poniżej temperatury zadanej" })]);
  });

  it("state none: it does not ask, may not call alone now, and no rule line", () => {
    const card = zone("idle-only-joining", "Attic", { state: "none", rule: "none", waiting_min: null }, language);
    expect(card.head.text).toBe(say(JOINS_NONE));
    expect(card.head.tone).toBe("idle");
    expect(card.why).toEqual([]);
    expect(card.note).toBeNull();
    expect(textsOf(card).join(" ")).not.toMatch(/Asks|Prosi o ciepło|counts once|policzy się/);
  });

  it("state none: no rule line even where the answer still carries a rule, nor 'cooler for n min'", () => {
    const card = zone("idle-only-joining", "Attic", { state: "none", rule: "waited", waiting_min: 14 }, language);
    expect(card.head.text).toBe(say(JOINS_NONE));
    expect(card.why).toEqual([]);
  });

  it("state none: the thresholds of the zone are still shown, as for any zone whose state is known", () => {
    const card = zone("idle-only-joining", "Attic", { state: "none", rule: "none" }, language);
    expect(card.limits).toHaveLength(2);
    expect(card.limits[0]).toMatch(language === "en" ? /^Demand: 40%/ : /^Zapotrzebowanie: 40%/);
  });

  it("state none keeps the grey line where the plugin does not decide, and says nothing of counting double", () => {
    const taken = zone("idle-only-joining", "Attic", { state: "none", rule: "none", alone: true }, language, { control: "taken" });
    expect(taken.note).not.toBeNull();
    expect(taken.head.text).toBe(say(JOINS_NONE));
    expect(textsOf(taken).join(" ")).not.toMatch(/double|podwójnie/);
  });

  it("state none is not the words of a zone that asks, nor of one that is quiet", () => {
    const none = zone("idle-only-joining", "Attic", { state: "none", rule: "none" }, language).head.text;
    expect(none).not.toBe(say(JOINS));
    expect(none).not.toBe(zone("idle-no-requests", "Living room", {}, language).head.text);
  });

  it("is the general text for neither a zone that asks and counts, nor an unknown role", () => {
    expect(say(JOINS)).not.toBe(say(UNKNOWN));
    const joins = zone("idle-only-joining", "Attic", {}, language).head.text;
    expect(joins).not.toBe(zone("heat-requests", "Living room", {}, language).head.text);
    expect(joins).not.toBe(zone("idle-opening", "Living room", {}, language).head.text);
    expect(joins).not.toBe(zone("idle-only-joining", "Attic", { role: "from_the_future" }, language).head.text);
  });

  it("keeps the grey line where the plugin does not decide", () => {
    expect(zone("idle-only-joining", "Attic", {}, language, { control: "taken" }).note).not.toBeNull();
  });

  it("is not told to count double, whatever the zone's own tick says", () => {
    const text = textsOf(zone("idle-only-joining", "Attic", { alone: true }, language)).join(" ");
    expect(text).not.toMatch(/double|podwójnie/);
  });

  it("a zone that cannot be read or is skipped is worded before the role", () => {
    const unreadable = zone("idle-only-joining", "Attic", { state: null, role: "unreadable" }, language);
    expect(unreadable.head.text).toBe(say({ en: "Not known now", pl: "Teraz nie wiadomo" }));
    const skipped = zone("idle-only-joining", "Attic", { state: "skipped", blocked: "zone_off" }, language);
    expect(skipped.head.text).toBe(say({ en: "No: the zone is off", pl: "Nie: strefa jest wyłączona" }));
    const stateless = zone("idle-only-joining", "Attic", { state: null }, language);
    expect(stateless.head.text).toBe(say({ en: "Not known now", pl: "Teraz nie wiadomo" }));
  });

  it("a zone with no name is found by its id and worded as any other", () => {
    const rows = answerOf("idle-only-joining")["zones"] as Record<string, unknown>[];
    Object.assign(rows[1] as object, { title: "" });
    const card = zoneById("idle-only-joining", "entry-attic", language, { zones: rows });
    expect(card.head.text).toBe(say(JOINS));
  });

  it("the last check failed: not known now, whatever the role", () => {
    const card = zone("idle-only-joining", "Attic", {}, language, { reason: "evaluation_failed" });
    expect(card.head.text).toBe(say({ en: "Not known now: the last check failed", pl: "Teraz nie wiadomo: ostatnie sprawdzenie się nie udało" }));
  });

  it("a role of nearly the same name is the general text, never the held-back text", () => {
    for (const role of ["join", "joining", "Joins", " joins", "joins ", ""]) {
      const card = zone("idle-only-joining", "Attic", { role }, language);
      expect(card.head.text, role).toBe(say(UNKNOWN));
    }
  });
});

describe.each(LANGUAGES)("the very cold level in the thresholds (%s)", (language) => {
  const pl = language === "pl";
  const bracket = (level: string, partial = true): string => {
    const wait = pl ? `prosi od 0,3 °C po 5 min, od ${level} bez czekania` : `asks from 0.3 °C after 5 min, from ${level} without waiting`;
    return partial ? `(${wait}; ${pl ? "pomaga od 0,25 °C" : "helps from 0.25 °C"})` : `(${wait})`;
  };

  it("is named after the wait, in degrees Celsius", () => {
    const card = zone("heat-requests", "Living room", {}, language);
    expect(card.limits[1]).toContain(bracket("2 °C"));
  });

  it("is named without the partial help when partial requests are off", () => {
    const limits = { ...(answerOf("heat-requests")["limits"] as object), partial_on: null };
    const card = zone("heat-requests", "Living room", {}, language, { limits });
    expect(card.limits[1]).toBe(`${pl ? "1,2 °C poniżej temperatury zadanej" : "1.2 °C below its setpoint"} ${pl ? "(prosi od 0,3 °C po 5 min, od 2 °C bez czekania)" : "(asks from 0.3 °C after 5 min, from 2 °C without waiting)"}`);
  });

  it("is named in degrees Fahrenheit as a difference: 3.6, not 2 and not 35.6", () => {
    const card = zone("heat-fahrenheit", "Living room", {}, language);
    expect(card.limits[1]).toContain(
      pl
        ? "(prosi od 0,54 °F po 5 min, od 3,6 °F bez czekania; pomaga od 0,45 °F)"
        : "(asks from 0.54 °F after 5 min, from 3.6 °F without waiting; helps from 0.45 °F)",
    );
    expect(card.limits[1]).not.toMatch(/35[.,]6|[^.,\d]2 °F/);
  });

  it("follows the answer's figure, not a number of the page", () => {
    for (const [value, shown] of [[2.5, "2,5"], [1.75, "1,75"], [4, "4"]] as const) {
      const limits = { ...(answerOf("heat-requests")["limits"] as object), very_cold_on: value };
      const card = zone("heat-requests", "Living room", {}, language, { limits });
      expect(card.limits[1], String(value)).toContain(`${pl ? shown : shown.replace(",", ".")} °C ${pl ? "bez czekania" : "without waiting"}`);
    }
  });

  it("is the same line at its setpoint, and with the shortfall not known", () => {
    for (const change of [{ shortfall: 0 }, { shortfall: null }]) {
      const card = zone("idle-no-requests", "Living room", change, language);
      expect(card.limits[1]).toContain(bracket("2 °C"));
    }
  });

  it.each<[string, unknown]>([
    ["null", null],
    ["not a number", Number.NaN],
    ["infinity", Number.POSITIVE_INFINITY],
    ["a text", "2.0"],
    ["a list", [2]],
    ["a flag", true],
  ])("a level that is %s is a dash, the rest of the line kept, never nonsense", (_label, level) => {
    const limits = { ...(answerOf("heat-requests")["limits"] as object), very_cold_on: level };
    const card = zone("heat-requests", "Living room", {}, language, { limits });
    expect(card.limits[1]).toBe(
      pl
        ? "1,2 °C poniżej temperatury zadanej (prosi od 0,3 °C po 5 min, od — bez czekania; pomaga od 0,25 °C)"
        : "1.2 °C below its setpoint (asks from 0.3 °C after 5 min, from — without waiting; helps from 0.25 °C)",
    );
    for (const text of card.limits) expect(text).not.toMatch(/NaN|null|undefined|Infinity|\{/);
  });

  it("a level missing from an older answer is a dash too, and the rest of the answer is drawn", () => {
    const limits = { ...(answerOf("heat-requests")["limits"] as Record<string, unknown>) };
    delete limits["very_cold_on"];
    const card = zone("heat-requests", "Living room", {}, language, { limits });
    expect(card.head.text).toBe(pl ? "Tak, prosi o ciepło" : "Yes, it asks for heat");
    expect(card.limits[0]).toBe(pl ? "Zapotrzebowanie: 97% (prosi od 95%, przestaje poniżej 10%)" : "Demand: 97% (asks from 95%, until below 10%)");
    expect(card.limits[1]).toContain(pl ? "od — bez czekania" : "from — without waiting");
    expect(card.limits[1]).not.toMatch(/NaN|null|undefined|\{/);
  });
});
