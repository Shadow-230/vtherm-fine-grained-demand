// What the house widget says (plan H §5.1 and §15.3), one test for each reason, each `control` and each
// line, in English and in Polish: the head from `answer` and its reason alone, who decides from
// `control` alone, Versatile Thermostat's boiler as it says, the plugin's thresholds only where its
// answer is used, and Versatile Thermostat's own only where they decide.
import { describe, expect, it } from "vitest";
import type { Shown } from "../src/answer";
import { FIXTURES, answerOf, shownOf, type Answer, type FixtureName } from "./fixtures";
import { LANGUAGES, VT_SILENT, house, houseShown, textsOf, vt, type Language } from "./support";

/** A string in each language. */
type Words = Record<Language, string>;

const NAMES = Object.keys(FIXTURES) as FixtureName[];
const CONTROLS = ["active", "waiting", "unsupported", "taken", "not_configured"] as const;
const ANSWERS = ["heat", "idle", "defer"] as const;

const HEAD: Record<string, Words> = {
  heat: { en: "Heat needed", pl: "Ciepło potrzebne" },
  no_heat: { en: "No heat needed", pl: "Ciepło niepotrzebne" },
  not_called: { en: "The boiler is not called", pl: "Kocioł nie jest wzywany" },
  defer: { en: "No answer now", pl: "Teraz brak odpowiedzi" },
};

describe.each(LANGUAGES)("the house's head and its reason (%s)", (language) => {
  const say = (words: Words) => words[language];

  describe("heat", () => {
    it.each<[string, FixtureName, Words]>([
      ["requests", "heat-requests", { en: "Zones ask for heat", pl: "Strefy proszą o ciepło" }],
      ["held", "heat-held", { en: "Zones still ask for some heat", pl: "Strefy wciąż trochę proszą o ciepło" }],
      [
        "power",
        "heat-power",
        { en: "The open zones together take enough heat", pl: "Otwarte strefy razem odbiorą dość ciepła" },
      ],
    ])("%s: the head says heat is needed, with the reason", (_reason, name, why) => {
      const card = house(name, {}, language);
      expect(card.head.text).toBe(say(HEAD["heat"] as Words));
      expect(card.head.tone).toBe("heat");
      expect(card.why).toBe(say(why));
    });

    it("never says heat is not needed", () => {
      for (const name of ["heat-requests", "heat-held", "heat-power", "heat-alone", "heat-fahrenheit"] as const) {
        expect(house(name, {}, language).head.text).not.toBe(say(HEAD["no_heat"] as Words));
      }
    });
  });

  describe("idle", () => {
    it("no_requests with nothing listed: no heat needed, no zone asks", () => {
      const card = house("idle-no-requests", {}, language);
      expect(card.head.text).toBe(say(HEAD["no_heat"] as Words));
      expect(card.head.tone).toBe("idle");
      expect(card.why).toBe(language === "en" ? "No zone asks for heat" : "Żadna strefa nie prosi o ciepło");
    });

    it("too_weak: zones ask, but too weakly to call the boiler (a warning, the head as for no_opening)", () => {
      for (const name of ["idle-too-weak", "idle-too-little", "idle-custom-limits"] as const) {
        const card = house(name, {}, language);
        expect(card.head.text, name).toBe(say(HEAD["not_called"] as Words));
        expect(card.head.tone, name).toBe("warning");
        expect(card.why, name).toBe(
          language === "en"
            ? "Zones ask, but too weakly to call the boiler"
            : "Strefy proszą o ciepło, ale za słabo, by wezwać kocioł",
        );
        expect(card.head).toEqual(house("idle-no-opening", {}, language).head);
      }
    });

    it("too_weak is never 'No heat needed' and never 'No zone asks for heat'", () => {
      for (const name of NAMES) {
        const card = house(name, { answer: "idle", reason: "too_weak" }, language);
        expect(card.head.text, name).not.toBe(say(HEAD["no_heat"] as Words));
        expect(card.why, name).not.toMatch(/No zone asks|Żadna strefa nie prosi/);
      }
    });

    it("no_requests with some zone listed: the boiler is not called, what the zones ask is too little", () => {
      const card = house("idle-too-little", { reason: "no_requests" }, language);
      expect(card.head.text).toBe(say(HEAD["not_called"] as Words));
      expect(card.head.tone).toBe("idle");
      expect(card.why).toBe(
        language === "en"
          ? "What the zones ask for is too little to start the boiler"
          : "To, o co proszą strefy, to za mało, by uruchomić kocioł",
      );
    });

    it.each<FixtureName>(["idle-no-opening", "idle-opening"])(
      "no_opening: zones ask, but none that may call is open, or not long enough yet (a warning), %s",
      (name) => {
        const card = house(name, {}, language);
        expect(card.head.text).toBe(say(HEAD["not_called"] as Words));
        expect(card.head.tone).toBe("warning");
        expect(card.why).toBe(
          language === "en"
            ? "Zones ask, but none that may call the boiler is open, or not long enough yet"
            : "Strefy proszą o ciepło, ale żadna, która może wzywać kocioł, nie jest otwarta albo jest otwarta zbyt krótko",
        );
      },
    );

    it("opening_unknown: zones ask, but it is not known whether they are open", () => {
      const card = house("idle-opening-unknown", {}, language);
      expect(card.head.text).toBe(say(HEAD["not_called"] as Words));
      expect(card.head.tone).toBe("warning");
      expect(card.why).toBe(
        language === "en"
          ? "Zones ask, but it is not known whether they are open"
          : "Strefy proszą o ciepło, ale nie wiadomo, czy są otwarte",
      );
    });

    it("only_joining: the boiler is not called, only zones that may not call it alone ask (idle tone, not a warning)", () => {
      const card = house("idle-only-joining", {}, language);
      expect(card.head.text).toBe(say(HEAD["not_called"] as Words));
      expect(card.head.tone).toBe("idle");
      expect(card.why).toBe(
        language === "en"
          ? "Only zones that may not call the boiler alone now ask"
          : "Proszą tylko strefy, które teraz nie mogą same wzywać kotła",
      );
    });

    it("only_joining is never 'No heat needed' and never 'No zone asks for heat', whatever is listed", () => {
      for (const name of NAMES) {
        const card = house(name, { answer: "idle", reason: "only_joining" }, language);
        expect(card.head.text, name).not.toBe(say(HEAD["no_heat"] as Words));
        expect(card.why, name).not.toMatch(/No zone asks|Żadna strefa nie prosi/);
      }
    });

    it("only_joining with a heat answer or a defer is not worded as the idle reason", () => {
      for (const answer of ["heat", "defer"]) {
        const card = house("heat-requests", { answer, reason: "only_joining" }, language);
        expect(card.why, answer).not.toMatch(/may not call|nie mogą same wzywać/);
      }
    });

    it("no_zone_data with zones: no zone can be read", () => {
      const card = house("idle-no-zone-data", {}, language);
      expect(card.head.text).toBe(say(HEAD["not_called"] as Words));
      expect(card.head.tone).toBe("warning");
      expect(card.why).toBe(language === "en" ? "No zone can be read" : "Żadnej strefy nie da się odczytać");
    });

    it("no_zone_data without zones: no zone to ask, tick them in Versatile Thermostat", () => {
      const card = house("idle-no-zones", {}, language);
      expect(card.head.text).toBe(say(HEAD["not_called"] as Words));
      expect(card.head.tone).toBe("warning");
      expect(card.why).toBe(
        language === "en"
          ? "No zone to ask. Tick the zones that heat from the boiler in Versatile Thermostat"
          : "Nie ma stref, które mogłyby prosić. Zaznacz w Versatile Thermostat strefy ogrzewane z kotła",
      );
    });

    it("no_requests with only zones that cannot be read listed: the boiler is not called, the readable ones do not ask", () => {
      const card = house("idle-no-zone-data", { reason: "no_requests" }, language);
      expect(card.head.text).toBe(say(HEAD["not_called"] as Words));
      expect(card.head.tone).toBe("idle");
      expect(card.why).toBe(
        language === "en"
          ? "No zone that can be read asks for heat"
          : "Żadna ze stref, które da się odczytać, nie prosi o ciepło",
      );
    });

    it("says no heat is needed only for no_requests with nothing listed", () => {
      const reasons = ["no_requests", "too_weak", "no_opening", "opening_unknown", "only_joining", "no_zone_data", "bad_params", "no_clock", "vt_not_readable", "evaluation_failed", "from_the_future"];
      for (const name of NAMES) {
        for (const reason of reasons) {
          const patch = { answer: "idle", reason };
          const card = house(name, patch, language);
          const expectsNone = reason === "no_requests" && listedNothing(shownOf(name, patch));
          expect(card.head.text === say(HEAD["no_heat"] as Words), `${name} ${reason}`).toBe(expectsNone);
        }
      }
    });
  });

  describe("heat or idle with a check that failed, or a Versatile Thermostat that cannot be read", () => {
    it.each<[string, string, Words]>([
      [
        "evaluation_failed",
        "heat-failed",
        { en: "The last answer; the newest check failed", pl: "To ostatnia odpowiedź; najnowsze sprawdzenie się nie udało" },
      ],
      [
        "vt_not_readable",
        "heat-requests",
        {
          en: "The last answer; Versatile Thermostat cannot be read now",
          pl: "To ostatnia odpowiedź; nie da się teraz odczytać Versatile Thermostat",
        },
      ],
    ])("heat, %s: the head as the answer says", (reason, name, why) => {
      const card = house(name as FixtureName, { reason }, language);
      expect(card.head.text).toBe(say(HEAD["heat"] as Words));
      expect(card.head.tone).toBe("heat");
      expect(card.why).toBe(say(why));
    });

    it.each<[string, Words]>([
      [
        "evaluation_failed",
        { en: "The last answer; the newest check failed", pl: "To ostatnia odpowiedź; najnowsze sprawdzenie się nie udało" },
      ],
      [
        "vt_not_readable",
        {
          en: "The last answer; Versatile Thermostat cannot be read now",
          pl: "To ostatnia odpowiedź; nie da się teraz odczytać Versatile Thermostat",
        },
      ],
    ])("idle, %s: the boiler is not called, as a warning, with the reason", (reason, why) => {
      const card = house("heat-failed", { answer: "idle", reason }, language);
      expect(card.head.text).toBe(say(HEAD["not_called"] as Words));
      expect(card.head.tone).toBe("warning");
      expect(card.why).toBe(say(why));
    });

    it("idle after a failed check is never 'No heat needed'", () => {
      expect(house("heat-failed", { answer: "idle" }, language).head.text).not.toBe(say(HEAD["no_heat"] as Words));
    });
  });

  describe("defer", () => {
    it.each<[string, FixtureName, Words]>([
      ["evaluation_failed", "defer-failed", { en: "The check failed", pl: "Sprawdzenie się nie udało" }],
      [
        "vt_not_readable",
        "defer-not-readable",
        { en: "Versatile Thermostat cannot be read", pl: "Nie da się odczytać Versatile Thermostat" },
      ],
      ["bad_params", "defer-failed", { en: "The settings cannot be used", pl: "Ustawień nie da się użyć" }],
      ["no_clock", "defer-failed", { en: "The clock cannot be used", pl: "Zegara nie da się użyć" }],
      [
        "anything_else",
        "defer-failed",
        { en: "The plugin waits until it can judge again", pl: "Wtyczka czeka, aż znowu będzie mogła ocenić" },
      ],
    ])("%s: no answer now, with the reason", (reason, name, why) => {
      const card = house(name, { reason }, language);
      expect(card.head.text).toBe(say(HEAD["defer"] as Words));
      expect(card.why).toBe(say(why));
    });
  });
});

/** Whether a shown answer lists no zone: none that counts, is closed, has its valve just opened, has
 * its opening unknown or cannot be read (a quiet zone, and one that is off or has its window open,
 * are not listed). */
function listedNothing(shown: Shown): boolean {
  if (shown.kind !== "view") return true;
  const listed = ["counted", "power_only", "closed", "opening", "opening_unknown", "joins", "unreadable"];
  return !shown.view.zones.some((zone) => listed.includes(zone.role ?? ""));
}

describe.each(LANGUAGES)("who decides, from `control` alone (%s)", (language) => {
  const LINES: Record<(typeof CONTROLS)[number], Words> = {
    active: {
      en: "Versatile Thermostat follows this plugin. Its own counts and thresholds are only the backup",
      pl: "Versatile Thermostat słucha tej wtyczki. Jego własne liczniki i progi to tylko zapas",
    },
    waiting: {
      en: "Versatile Thermostat is not asking this plugin now",
      pl: "Versatile Thermostat nie pyta teraz tej wtyczki",
    },
    unsupported: {
      en: "This answer is not used: Versatile Thermostat's thresholds decide. Update Versatile Thermostat, or see Repairs",
      pl: "Ta odpowiedź nie jest używana: decydują progi Versatile Thermostat. Zaktualizuj Versatile Thermostat albo zajrzyj do Napraw",
    },
    taken: {
      en: "This answer is not used: another plugin decides",
      pl: "Ta odpowiedź nie jest używana: decyduje inna wtyczka",
    },
    not_configured: {
      en: "This answer is not used: the central boiler is not set up in Versatile Thermostat",
      pl: "Ta odpowiedź nie jest używana: w Versatile Thermostat nie ustawiono kotła centralnego",
    },
  };

  it.each(CONTROLS)("%s", (control) => {
    const card = house("heat-requests", { control }, language);
    expect(card.decides?.text).toBe(LINES[control][language]);
  });

  it("follows this plugin only for active", () => {
    for (const control of CONTROLS) {
      const text = house("heat-requests", { control }, language).decides?.text ?? "";
      expect(text.includes("follows this plugin") || text.includes("słucha tej wtyczki")).toBe(control === "active");
    }
  });

  it("warns for a control that means the answer is not used", () => {
    for (const control of ["unsupported", "taken", "not_configured"] as const) {
      expect(house("heat-requests", { control }, language).decides?.tone).toBe("warning");
    }
  });

  it("does not say who decides for a control this page does not know, nor 'follows this plugin'", () => {
    const text = house("heat-requests", { control: "from_the_future" }, language).decides?.text ?? "";
    expect(text).not.toBe("");
    expect(text).not.toContain("follows this plugin");
    expect(text).not.toContain("słucha tej wtyczki");
    for (const control of CONTROLS) expect(text).not.toBe(LINES[control][language]);
    expect(text).not.toMatch(/entity\.|dashboard\./);
  });

  it("the second line is the same whatever the answer, except that defer with a followed answer says it once in VT's thresholds line", () => {
    for (const answer of ["heat", "idle"] as const) {
      for (const control of CONTROLS) {
        expect(house("heat-requests", { answer, control }, language).decides?.text).toBe(LINES[control][language]);
      }
    }
    expect(house("defer-failed", { control: "active" }, language).decides).toBeNull();
  });
});

describe.each(LANGUAGES)("every answer with every control (%s)", (language) => {
  const SOURCES: Record<(typeof ANSWERS)[number], FixtureName> = {
    heat: "heat-requests",
    idle: "idle-too-little",
    defer: "defer-not-readable",
  };
  const BOILER = vt({ state: "on", count: 2, countThreshold: 2, power: 1800, powerThreshold: 1500, powerUnit: "W", callers: ["Bedroom"] });

  describe.each(ANSWERS)("answer %s", (answer) => {
    it.each(CONTROLS)("with control %s", (control) => {
      const name = SOURCES[answer];
      const patch: Answer = { answer, control };
      const card = house(name, patch, language, BOILER);

      // The head comes from the answer and its reason alone.
      const followed = house(name, { answer, control: "active" }, language, BOILER);
      expect(card.head).toEqual(followed.head);
      expect(card.why).toBe(followed.why);

      const used = control === "active" || control === "waiting";
      // The plugin's own thresholds: only while Versatile Thermostat follows its answer (active), and
      // the answer is not defer (plan H §15.8 item 4: "or waiting" is withdrawn).
      expect(card.limits.length > 0).toBe(control === "active" && answer !== "defer");
      // Versatile Thermostat's thresholds: only where Versatile Thermostat decides by itself.
      expect(card.vtLimits !== null).toBe((answer === "defer" && used) || control === "unsupported");
      expect(card.vtCallers !== null).toBe(card.vtLimits !== null);

      // Without Versatile Thermostat's central boiler there is nothing to name: no thresholds line,
      // no callers' line, whatever the answer and the control (item 3); ours are as before.
      const absent = house(name, patch, language, VT_SILENT);
      expect(absent.vtLimits).toBeNull();
      expect(absent.vtCallers).toBeNull();
      expect(absent.limits).toEqual(card.limits);
    });
  });

  it("defer with control active and a full zone: the house says Versatile Thermostat decides, not the plugin", () => {
    // The answer of the shared file `defer-active-full-zone`: the plugin hands the decision over while its
    // zone asks in full; the house must not say it asks, nor show its own thresholds.
    const card = house("defer-active-full-zone", {}, language, BOILER);
    expect(card.head.text).toBe((HEAD["defer"] as Words)[language]);
    expect(card.limits).toEqual([]);
    expect(card.decides).toBeNull();
    expect(card.vtLimits?.text).toMatch(language === "en" ? /^Versatile Thermostat's own thresholds decide now/ : /^Teraz decydują progi Versatile Thermostat/);
    expect(card.vtLimits?.tone).toBe("warning");
    const texts = textsOf(card).join(" | ");
    expect(texts).not.toMatch(/Heat needed|Ciepło potrzebne|follows this plugin|słucha tej wtyczki|Zones' votes:|Głosy stref/);
  });

  it("defer with control active, a full zone, and no boiler of Versatile Thermostat: no line on its thresholds", () => {
    const card = house("defer-active-full-zone", {}, language);
    expect(card.vtLimits).toBeNull();
    expect(card.vtCallers).toBeNull();
    expect(card.limits).toEqual([]);
    expect(card.head.text).toBe((HEAD["defer"] as Words)[language]);
  });

  it("names Versatile Thermostat's thresholds never while heat or idle and control active", () => {
    for (const name of NAMES) {
      for (const answer of ["heat", "idle"]) {
        const card = house(name, { answer, control: "active" }, language, BOILER);
        expect(card.vtLimits).toBeNull();
        expect(textsOf(card).join(" ")).not.toMatch(/own thresholds decide|Teraz decydują progi/);
      }
    }
  });
});

describe.each(LANGUAGES)("a check that failed shows no zones (%s)", (language) => {
  it.each<[string, FixtureName]>([
    ["heat", "heat-failed"],
    ["defer", "defer-failed"],
  ])("%s with evaluation_failed: no counts, no zones", (_answer, name) => {
    const card = house(name, {}, language);
    expect(card.zones).toBeNull();
    expect(textsOf(card).join(" ")).not.toContain("garage");
  });

  it("even where the shared answer's zones were sent along", () => {
    const zones = answerOf("heat-requests")["zones"];
    const card = house("heat-failed", { zones }, language);
    expect(card.zones).toBeNull();
  });

  it("the other answers have zones", () => {
    expect(house("heat-requests", {}, language).zones).not.toBeNull();
    expect(house("idle-no-zones", {}, language).zones).not.toBeNull();
  });
});

describe.each(LANGUAGES)("what the plugin cannot show (%s)", (language) => {
  it("not running", () => {
    const card = houseShown({ kind: "not_running" }, language);
    expect(card.head.text).toBe(language === "en" ? "The plugin is not running" : "Wtyczka nie działa");
    expect(card.zones).toBeNull();
    expect(card.repairs).toEqual([]);
    expect(card.limits).toEqual([]);
  });

  it("not readable", () => {
    const card = houseShown({ kind: "unreadable" }, language);
    expect(card.head.text).toBe(language === "en" ? "Cannot be read now; trying again" : "Nie da się teraz odczytać; próbuję dalej");
    expect(card.zones).toBeNull();
    expect(card.limits).toEqual([]);
  });

  it("not asked yet: no claim about heat, nothing of the plugin's thresholds", () => {
    const card = houseShown({ kind: "loading" }, language);
    expect(card.head.text).not.toBe(HEAD["heat"]?.[language]);
    expect(card.zones).toBeNull();
    expect(card.limits).toEqual([]);
    expect(card.vtLimits).toBeNull();
  });

  it("not running: names Versatile Thermostat's thresholds as deciding, always", () => {
    const card = houseShown(
      { kind: "not_running" },
      language,
      vt({ state: "off", count: 1, countThreshold: 2, power: 700, powerThreshold: 1500, powerUnit: "W" }),
    );
    expect(card.vtLimits?.text).toBe(
      language === "en"
        ? "Versatile Thermostat's own thresholds decide now: active devices 1, threshold 2; power 700 W, threshold 1500"
        : "Teraz decydują progi Versatile Thermostat: aktywne urządzenia 1, próg 2; moc 700 W, próg 1500",
    );
    expect(card.vtLimits?.tone).toBe("warning");
    const bare = houseShown({ kind: "not_running" }, language, vt({ state: "unknown" }));
    expect(bare.vtLimits?.text).toBe(
      language === "en" ? "Versatile Thermostat's own thresholds decide now" : "Teraz decydują progi Versatile Thermostat",
    );
  });

  it("not running, no boiler of Versatile Thermostat: no line on its thresholds, and none on who heats", () => {
    const card = houseShown({ kind: "not_running" }, language, vt({ present: false, count: 1, countThreshold: 2, callers: ["Bedroom"] }));
    expect(card.vtLimits).toBeNull();
    expect(card.vtCallers).toBeNull();
    expect(textsOf(card).join(" ")).not.toMatch(/own thresholds decide|Teraz decydują progi|Heating now|Teraz grzeją/);
    // What the page does not know is not claimed: the head still says the plugin is not running.
    expect(card.head.text).toBe(language === "en" ? "The plugin is not running" : "Wtyczka nie działa");
  });

  it("not running or not readable: Versatile Thermostat's boiler still shows, as it says", () => {
    for (const kind of ["not_running", "unreadable"] as const) {
      const on = houseShown({ kind }, language, vt({ state: "on" }));
      expect(on.boiler[0]?.text).toBe(language === "en" ? "The boiler is on" : "Kocioł jest włączony");
    }
  });
});

describe.each(LANGUAGES)("Versatile Thermostat's boiler, as it says (%s)", (language) => {
  it.each<["on" | "off" | "unknown", Words]>([
    ["on", { en: "The boiler is on", pl: "Kocioł jest włączony" }],
    ["off", { en: "The boiler is off", pl: "Kocioł jest wyłączony" }],
  ])("the boiler %s", (state, words) => {
    const lines = house("heat-requests", {}, language, vt({ state })).boiler;
    expect(lines.map((line) => line.text)).toEqual([words[language]]);
  });

  it("a boiler whose state is not known says so, never on or off", () => {
    const lines = house("heat-requests", {}, language, vt({ state: "unknown" })).boiler;
    expect(lines).toHaveLength(1);
    expect(lines[0]?.text).toMatch(language === "en" ? /state is not known/ : /Stan kotła nieznany/);
    expect(lines[0]?.text).not.toMatch(/is on|is off|włączony|wyłączony/);
  });

  it("not ready: a warning", () => {
    const lines = house("heat-requests", {}, language, vt({ state: "off", notReady: true })).boiler;
    const line = lines.find((one) => one.tone === "warning");
    expect(line?.text).toBe(
      language === "en"
        ? "Versatile Thermostat says the boiler is not ready"
        : "Versatile Thermostat zgłasza, że kocioł nie jest gotowy",
    );
  });

  it("a delayed start: up to n seconds, only above 0", () => {
    const text = (startsIn: number | null) =>
      house("heat-requests", {}, language, vt({ state: "off", startsIn })).boiler.map((line) => line.text);
    const expected = language === "en" ? "Starts in up to 45 s" : "Ruszy najdalej za 45 s";
    expect(text(45)).toContain(expected);
    expect(text(0)).toHaveLength(1);
    expect(text(-5)).toHaveLength(1);
    expect(text(null)).toHaveLength(1);
  });

  it("always shows, whatever the answer or control", () => {
    for (const name of NAMES) {
      for (const control of CONTROLS) {
        expect(house(name, { control }, language, vt({ state: "on" })).boiler.length).toBeGreaterThan(0);
      }
    }
  });
});

describe.each(LANGUAGES)("the plugin's own thresholds (%s)", (language) => {
  it("the defaults: the request sum, where the boiler starts and stays on", () => {
    const card = house("heat-requests", {}, language);
    expect(card.limits[0]).toBe(
      language === "en"
        ? "Zones' votes: 2.5. The boiler starts from 1 and heats while there are more than 0"
        : "Głosy stref: 2,5. Kocioł rusza od 1 i grzeje, póki jest ich więcej niż 0",
    );
    expect(card.limits).toContain(
      language === "en" ? "A cold zone has one vote, a slightly cold one half" : "Zimna strefa ma jeden głos, trochę zimna pół",
    );
    expect(card.limits).toHaveLength(2);
  });

  it("with the power criterion: the power asked and where the boiler starts and stops", () => {
    const card = house("heat-power", {}, language);
    expect(card.limits).toContain(
      language === "en"
        ? "Power asked: 1800 W. The boiler starts at 1500 W and stops below 1000 W"
        : "Żądana moc: 1800 W. Kocioł rusza od 1500 W, a staje poniżej 1000 W",
    );
    expect(card.limits[0]).toBe(
      language === "en"
        ? "Zones' votes: 0. The boiler starts from 1 and heats while there are more than 0"
        : "Głosy stref: 0. Kocioł rusza od 1 i grzeje, póki jest ich więcej niż 0",
    );
  });

  it("without the power criterion: no power line", () => {
    for (const line of house("heat-requests", {}, language).limits) expect(line).not.toMatch(/ W\b/);
  });

  it("call_on 2.5, call_off 1: the boiler starts at 2.5 and stays on above 1", () => {
    const card = house("idle-custom-limits", {}, language);
    expect(card.limits[0]).toBe(
      language === "en"
        ? "Zones' votes: 2. The boiler starts from 2.5 and heats while there are more than 1"
        : "Głosy stref: 2. Kocioł rusza od 2,5 i grzeje, póki jest ich więcej niż 1",
    );
    expect(card.limits).toContain(
      language === "en"
        ? "Power asked: 1320 W. The boiler starts at 2000 W and stops below 1500 W"
        : "Żądana moc: 1320 W. Kocioł rusza od 2000 W, a staje poniżej 1500 W",
    );
  });

  it("call_on 2 with one full zone that counts double", () => {
    const limits = { ...(answerOf("heat-alone")["limits"] as object), call_on: 2, call_off: 0.5 };
    const card = house("heat-alone", { limits }, language);
    expect(card.limits[0]).toBe(
      language === "en"
        ? "Zones' votes: 2. The boiler starts from 2 and heats while there are more than 0.5"
        : "Głosy stref: 2. Kocioł rusza od 2 i grzeje, póki jest ich więcej niż 0,5",
    );
  });

  it("shows for control active, and for no other (waiting is withdrawn: plan H §15.8 item 4)", () => {
    for (const control of CONTROLS) {
      for (const name of ["heat-requests", "heat-power", "idle-too-little"] as const) {
        const card = house(name, { control }, language);
        expect(card.limits.length > 0, `${name} ${control}`).toBe(control === "active");
      }
    }
  });

  it("is not shown for a control this page does not know", () => {
    expect(house("heat-requests", { control: "from_the_future" }, language).limits).toEqual([]);
  });

  it("is not shown under defer with control active either: the plugin hands the decision over", () => {
    expect(house("heat-requests", { answer: "defer", control: "active" }, language).limits).toEqual([]);
    expect(house("defer-active-full-zone", {}, language).limits).toEqual([]);
  });

  it("is not shown while the check failed (the house is not known)", () => {
    expect(house("heat-failed", {}, language).limits).toEqual([]);
    expect(house("heat-requests", { house: null }, language).limits).toEqual([]);
  });

  it("is not shown under defer, whatever the control", () => {
    for (const control of CONTROLS) {
      expect(house("defer-not-readable", { control }, language).limits).toEqual([]);
    }
  });

  it("a request sum that is not known is a dash, not a number", () => {
    const card = house("heat-requests", { house: { requests: null, power_w: null } }, language);
    expect(card.limits[0]).toContain("—");
    expect(card.limits[0]).not.toMatch(/NaN|null|undefined/);
  });

  it("a power asked that is not known is a dash", () => {
    const card = house("heat-power", { house: { requests: 0, power_w: null } }, language);
    const power = card.limits.find((line) => line.includes(" W"));
    expect(power).toContain("—");
  });
});

describe.each(LANGUAGES)("Versatile Thermostat's own thresholds (%s)", (language) => {
  const BOTH = vt({ state: "off", count: 1, countThreshold: 2, power: 700, powerThreshold: 1500, powerUnit: "W" });
  const decide = (en: string, pl: string) => (language === "en" ? en : pl);

  it("defer with control active: they decide, named with Versatile Thermostat's counts", () => {
    const card = house("defer-failed", {}, language, BOTH);
    expect(card.vtLimits?.text).toBe(
      decide(
        "Versatile Thermostat's own thresholds decide now: active devices 1, threshold 2; power 700 W, threshold 1500",
        "Teraz decydują progi Versatile Thermostat: aktywne urządzenia 1, próg 2; moc 700 W, próg 1500",
      ),
    );
    expect(card.vtLimits?.tone).toBe("warning");
  });

  it("defer with control waiting: they decide too", () => {
    expect(house("defer-failed", { control: "waiting" }, language, BOTH).vtLimits).not.toBeNull();
  });

  it("control unsupported: they decide, whatever the answer", () => {
    for (const answer of ANSWERS) {
      expect(house("heat-requests", { answer, control: "unsupported" }, language, BOTH).vtLimits).not.toBeNull();
    }
  });

  it("control taken or not configured: neither ours nor Versatile Thermostat's as deciding", () => {
    for (const control of ["taken", "not_configured"]) {
      for (const answer of ANSWERS) {
        const card = house("heat-requests", { answer, control }, language, BOTH);
        expect(card.vtLimits).toBeNull();
        expect(card.limits).toEqual([]);
      }
    }
  });

  it("a part whose threshold is 0 is left out", () => {
    const card = house("defer-failed", {}, language, vt({ ...BOTH, countThreshold: 0 }));
    expect(card.vtLimits?.text).toBe(
      decide(
        "Versatile Thermostat's own thresholds decide now: power 700 W, threshold 1500",
        "Teraz decydują progi Versatile Thermostat: moc 700 W, próg 1500",
      ),
    );
    const power = house("defer-failed", {}, language, vt({ ...BOTH, powerThreshold: 0 }));
    expect(power.vtLimits?.text).toBe(
      decide(
        "Versatile Thermostat's own thresholds decide now: active devices 1, threshold 2",
        "Teraz decydują progi Versatile Thermostat: aktywne urządzenia 1, próg 2",
      ),
    );
  });

  it("a part whose threshold is not known is left out", () => {
    const card = house("defer-failed", {}, language, vt({ ...BOTH, powerThreshold: null }));
    expect(card.vtLimits?.text).not.toMatch(/power|moc/);
  });

  it("with neither threshold known: only that they decide", () => {
    const card = house("defer-failed", {}, language, vt({ state: "off" }));
    expect(card.vtLimits?.text).toBe(
      decide("Versatile Thermostat's own thresholds decide now", "Teraz decydują progi Versatile Thermostat"),
    );
    const zero = house("defer-failed", {}, language, vt({ countThreshold: 0, powerThreshold: 0 }));
    expect(zero.vtLimits?.text).toBe(card.vtLimits?.text);
  });

  it("a count that is not known is a dash", () => {
    const card = house("defer-failed", {}, language, vt({ ...BOTH, count: null, power: null }));
    expect(card.vtLimits?.text).toContain("—");
    expect(card.vtLimits?.text).not.toMatch(/NaN|null|undefined/);
  });

  it("shows the unit Versatile Thermostat gives the power", () => {
    const card = house("defer-failed", {}, language, vt({ ...BOTH, power: 1.5, powerThreshold: 3, powerUnit: "kW" }));
    expect(card.vtLimits?.text).toContain("1.5 kW".replace(".", language === "en" ? "." : ","));
  });
});

describe.each(LANGUAGES)("the zones of the house (%s)", (language) => {
  it("lists the zones that count with their rule and what they lack, the largest first", () => {
    const zones = house("heat-requests", {}, language).zones;
    expect(zones?.total).toBe(5);
    expect(zones?.counted).toEqual(
      language === "en"
        ? [
            { title: "Living room", rule: "Its regulator asks for heat", lack: "1.2 °C below" },
            { title: "Bedroom", rule: "Below its setpoint for long", lack: "0.6 °C below" },
            { title: "Hallway", rule: "Somewhat below its setpoint", lack: "0.4 °C below" },
          ]
        : [
            { title: "Living room", rule: "Regulator prosi o ciepło", lack: "1,2 °C poniżej" },
            { title: "Bedroom", rule: "Długo poniżej temperatury zadanej", lack: "0,6 °C poniżej" },
            { title: "Hallway", rule: "Trochę poniżej temperatury zadanej", lack: "0,4 °C poniżej" },
          ],
    );
  });

  it("names the zones that are closed, and those that cannot be read, each in its own list", () => {
    const zones = house("heat-requests", {}, language).zones;
    expect(zones?.closed).toEqual(["Kitchen"]);
    expect(zones?.unreadable).toEqual(["Study"]);
    expect(zones?.openingUnknown).toEqual([]);
    expect(house("idle-opening-unknown", {}, language).zones?.openingUnknown).toEqual(["Living room"]);
    expect(house("idle-no-opening", {}, language).zones?.closed).toEqual(["Living room", "Bedroom"]);
  });

  it("goes by role, whatever the state", () => {
    const answer = answerOf("heat-requests");
    const rows = answer["zones"] as Record<string, unknown>[];
    rows.forEach((row) => (row["state"] = null));
    const zones = house("heat-requests", { zones: rows }, language).zones;
    expect(zones?.counted.map((row) => row.title)).toEqual(["Living room", "Bedroom", "Hallway"]);
    expect(zones?.closed).toEqual(["Kitchen"]);
    expect(zones?.unreadable).toEqual(["Study"]);
  });

  it("counts a zone that counts by the power of its heating, with the rule 'the power of its heating counts'", () => {
    const zones = house("heat-power", {}, language).zones;
    expect(zones?.counted).toEqual([
      {
        title: "Floor",
        rule: language === "en" ? "The power of its heating counts" : "Liczy się moc jej ogrzewania",
        lack: language === "en" ? "0.2 °C below" : "0,2 °C poniżej",
      },
    ]);
    expect(zones?.closed).toEqual(["Annex"]);
    expect(zones?.total).toBe(3);
  });

  it("a quiet zone, and a zone that is off or has its window open, is in no list but the total", () => {
    const zones = house("idle-no-requests", {}, language).zones;
    expect(zones?.total).toBe(5);
    expect(zones?.counted).toEqual([]);
    expect(zones?.closed).toEqual([]);
    expect(zones?.openingUnknown).toEqual([]);
    expect(zones?.unreadable).toEqual([]);
  });

  it("the lack: a dash when not known, 'at its setpoint' at 0 or above it", () => {
    const rows = answerOf("heat-requests")["zones"] as Record<string, unknown>[];
    Object.assign(rows[0] as object, { shortfall: null });
    Object.assign(rows[1] as object, { shortfall: 0 });
    Object.assign(rows[2] as object, { shortfall: -0.4 });
    const counted = house("heat-requests", { zones: rows }, language).zones?.counted;
    expect(counted?.map((row) => row.lack)).toEqual([
      "—",
      language === "en" ? "at its setpoint" : "ma tyle, ile ustawiono",
      language === "en" ? "at its setpoint" : "ma tyle, ile ustawiono",
    ]);
  });

  it("the lack in the answer's unit", () => {
    const counted = house("heat-fahrenheit", {}, language).zones?.counted;
    expect(counted?.map((row) => row.lack)).toEqual(
      language === "en" ? ["1.8 °F below", "0.9 °F below"] : ["1,8 °F poniżej", "0,9 °F poniżej"],
    );
  });

  it.each<[number, string]>([
    [0.54, "0.54 °F below"],
    [0.25, "0.25 °F below"],
    [0.09, "0.09 °F below"],
    [0.3, "0.3 °F below"],
  ])("the lack of %s in two decimals, as the limits are (plan H §15.8 item 6)", (shortfall, expected) => {
    const rows = answerOf("heat-fahrenheit")["zones"] as Record<string, unknown>[];
    Object.assign(rows[0] as object, { shortfall });
    const lack = house("heat-fahrenheit", { zones: rows }, language).zones?.counted.find((row) => row.title === "Living room")?.lack;
    expect(lack).toBe(language === "en" ? expected : expected.replace(".", ",").replace("below", "poniżej"));
  });

  it("the lack 0.04 °C is not rounded to 0.0 °C, nor to nothing", () => {
    const rows = answerOf("heat-requests")["zones"] as Record<string, unknown>[];
    Object.assign(rows[0] as object, { shortfall: 0.04 });
    const lack = house("heat-requests", { zones: rows }, language).zones?.counted.find((row) => row.title === "Living room")?.lack;
    expect(lack).toBe(language === "en" ? "0.04 °C below" : "0,04 °C poniżej");
  });

  it("a zone that counts without a rule this page knows gets a general text, not a raw key", () => {
    const rows = answerOf("heat-requests")["zones"] as Record<string, unknown>[];
    Object.assign(rows[0] as object, { rule: "from_the_future" });
    const first = house("heat-requests", { zones: rows }, language).zones?.counted[0];
    expect(first?.rule).not.toBe("");
    expect(first?.rule).not.toMatch(/entity\.|dashboard\.|from_the_future/);
  });

  it("titles are kept as the owner typed them", () => {
    const rows = answerOf("heat-requests")["zones"] as Record<string, unknown>[];
    Object.assign(rows[0] as object, { title: "<img src=x onerror=alert(1)> & {n}" });
    const zones = house("heat-requests", { zones: rows }, language).zones;
    expect(zones?.counted[0]?.title).toBe("<img src=x onerror=alert(1)> & {n}");
  });
});

describe.each(LANGUAGES)("the repairs at the top (%s)", (language) => {
  it("each active repair, in its own title, in the order given", () => {
    const card = house("heat-requests", {}, language);
    expect(card.repairs).toEqual(
      language === "en"
        ? ["Versatile Thermostat's thresholds are both off", "Zone Study: its data are too old or unknown"]
        : ["Oba progi Versatile Thermostat są wyłączone", "Strefa Study: jej dane są za stare albo nieznane"],
    );
  });

  it("none when there is none", () => {
    expect(house("heat-held", {}, language).repairs).toEqual([]);
  });

  it("a repair this page does not know gets a general text, not a raw key", () => {
    const card = house("heat-held", { issues: [{ id: "x", key: "from_the_future", placeholders: {} }] }, language);
    expect(card.repairs).toHaveLength(1);
    expect(card.repairs[0]).not.toMatch(/issues\.|from_the_future|dashboard\./);
  });

  it("a repair whose placeholder is missing is not shown with a raw {placeholder}", () => {
    const card = house("heat-held", { issues: [{ id: "x", key: "zone_stale", placeholders: {} }] }, language);
    expect(card.repairs[0]).not.toMatch(/\{|\}/);
  });

  it("stay while the check failed, and while the answer is deferred", () => {
    expect(house("heat-failed", {}, language).repairs).toHaveLength(1);
    expect(house("defer-failed", {}, language).repairs).toHaveLength(1);
    expect(house("defer-not-readable", {}, language).repairs).toHaveLength(2);
  });

  it("a zone title in a repair is plain text", () => {
    const issues = [{ id: "x", key: "zone_stale", placeholders: { zone: "<b>Study</b>" } }];
    expect(house("heat-held", { issues }, language).repairs[0]).toContain("<b>Study</b>");
  });
});

describe.each(LANGUAGES)("no raw key, no {placeholder} (%s)", (language) => {
  const BOILERS = [VT_SILENT, vt({ state: "on", notReady: true, startsIn: 30, count: 2, countThreshold: 2, power: 5, powerThreshold: 7, powerUnit: "W" })];

  it("in any card of any shared answer with any control", () => {
    for (const name of NAMES) {
      for (const control of [...CONTROLS, "from_the_future"]) {
        for (const boiler of BOILERS) {
          const card = house(name, { control }, language, boiler);
          for (const text of textsOf(card)) {
            expect(text, `${name} ${control}`).not.toMatch(/\{\w*\}|^(dashboard|entity|issues)\.|undefined|NaN|\[object/);
          }
        }
      }
    }
  });

  it("in any card of any reason, known or not", () => {
    const reasons = ["requests", "held", "power", "no_requests", "too_weak", "no_opening", "opening_unknown", "no_zone_data", "no_clock", "bad_params", "vt_not_readable", "evaluation_failed", "from_the_future", ""];
    for (const answer of ANSWERS) {
      for (const reason of reasons) {
        for (const name of ["heat-requests", "idle-no-zones", "defer-failed"] as const) {
          const card = house(name, { answer, reason }, language, BOILERS[1]);
          for (const text of textsOf(card)) {
            expect(text, `${answer} ${reason}`).not.toMatch(/\{\w*\}|^(dashboard|entity|issues)\.|undefined|NaN|\[object/);
          }
        }
      }
    }
  });

  it("every line has an icon and words", () => {
    for (const name of NAMES) {
      const card = house(name, {}, language, BOILERS[1]);
      for (const line of [card.head, card.decides, ...card.boiler, card.vtLimits]) {
        if (line === null) continue;
        expect(line.icon).not.toBe("");
        expect(line.text).not.toBe("");
      }
    }
  });
});

describe("a reason or control this page does not know", () => {
  it("heat with a reason it does not know: still heat, with a general reason, never one of the known", () => {
    const card = house("heat-requests", { reason: "from_the_future" });
    expect(card.head.text).toBe("Heat needed");
    for (const known of ["Zones ask for heat", "Zones still ask for some heat", "The open zones together take enough heat"]) {
      expect(card.why).not.toBe(known);
    }
    expect(card.why).not.toBe("");
  });

  it("idle with a reason it does not know: the boiler is not called, never 'No heat needed'", () => {
    const card = house("idle-no-requests", { reason: "from_the_future" });
    expect(card.head.text).toBe("The boiler is not called");
    expect(card.why).not.toBe("No zone asks for heat");
  });

  it("defer with a reason it does not know: the plugin waits", () => {
    expect(house("defer-failed", { reason: "from_the_future" }).why).toBe("The plugin waits until it can judge again");
  });

  it("an answer code it does not know is refused before it gets here", () => {
    expect(() => shownOf("heat-requests", { answer: "from_the_future" })).toThrow();
  });
});

describe.each(LANGUAGES)("the zones whose valve has just opened (%s)", (language) => {
  it("are listed on their own, not among those that count, nor among the closed", () => {
    const zones = house("idle-opening", {}, language).zones;
    expect(zones?.opening).toEqual(["Living room"]);
    expect(zones?.counted).toEqual([]);
    expect(zones?.closed).toEqual(["Bedroom"]);
    expect(zones?.openingUnknown).toEqual([]);
    expect(zones?.unreadable).toEqual([]);
    expect(zones?.total).toBe(3);
  });

  it("go by role, whatever the state", () => {
    const rows = answerOf("idle-opening")["zones"] as Record<string, unknown>[];
    rows.forEach((row) => (row["state"] = null));
    expect(house("idle-opening", { zones: rows }, language).zones?.opening).toEqual(["Living room"]);
  });

  it("are none in the answers that have none", () => {
    for (const name of NAMES) {
      const hasOne = (answerOf(name)["zones"] as Record<string, unknown>[]).some((row) => row["role"] === "opening");
      const listed = house(name, {}, language).zones?.opening ?? [];
      expect(listed.length > 0, name).toBe(hasOne);
    }
  });

  it("count as listed zones: with no_requests the head is not 'No heat needed'", () => {
    const card = house("idle-opening", { reason: "no_requests" }, language);
    expect(card.head.text).not.toBe((HEAD["no_heat"] as Words)[language]);
  });
});

describe.each(LANGUAGES)("the zones held back by their switch (%s)", (language) => {
  const rowsOf = (name: FixtureName): Record<string, unknown>[] => answerOf(name)["zones"] as Record<string, unknown>[];

  it("are listed on their own, by name in the answer's order, not among those that count, nor the closed", () => {
    const zones = house("idle-only-joining", {}, language).zones;
    expect(zones?.joining).toEqual(["Study", "Attic"]);
    expect(zones?.counted).toEqual([]);
    expect(zones?.closed).toEqual([]);
    expect(zones?.opening).toEqual([]);
    expect(zones?.openingUnknown).toEqual([]);
    expect(zones?.unreadable).toEqual([]);
    expect(zones?.total).toBe(3);
  });

  // Plan H §15.8 item 9: the list holds only the held-back zones that ask (state full or partial); one that
  // adds only its power (state none), or whose state is not known, is in no list but the total.
  it("holds only those whose state is full or partial", () => {
    for (const state of ["full", "partial"]) {
      const rows = rowsOf("idle-only-joining");
      rows.forEach((row) => (row["state"] = state));
      expect(house("idle-only-joining", { zones: rows }, language).zones?.joining, state).toEqual(["Study", "Attic"]);
    }
  });

  it.each(["none", null, "skipped"])("leaves out a held-back zone whose state is %j: in no list but the total", (state) => {
    const rows = rowsOf("idle-only-joining");
    Object.assign(rows[0] as object, { state, rule: "none" });
    const zones = house("idle-only-joining", { zones: rows }, language).zones;
    expect(zones?.joining).toEqual(["Attic"]);
    expect(zones?.total).toBe(3);
    expect(zones?.counted).toEqual([]);
    expect(zones?.closed).toEqual([]);
    expect(zones?.unreadable).toEqual([]);
    expect(JSON.stringify(zones)).not.toContain("Study");
  });

  it("a held-back zone that does not ask, alone, is in no list at all", () => {
    const rows = rowsOf("idle-only-joining");
    rows.forEach((row) => Object.assign(row, { state: "none", rule: "none" }));
    const zones = house("idle-only-joining", { zones: rows }, language).zones;
    expect(zones?.joining).toEqual([]);
    expect(zones?.total).toBe(3);
    expect(JSON.stringify(zones?.counted)).toBe("[]");
  });

  it("are none in the answers that have none", () => {
    for (const name of NAMES) {
      const hasOne = rowsOf(name).some((row) => row["role"] === "joins");
      const listed = house(name, {}, language).zones?.joining ?? [];
      expect(listed.length > 0, name).toBe(hasOne);
    }
  });

  it("count as listed zones: with no_requests the head is not 'No heat needed'", () => {
    const card = house("idle-only-joining", { reason: "no_requests" }, language);
    expect(card.head.text).not.toBe((HEAD["no_heat"] as Words)[language]);
  });

  it("one beside a zone that counts is listed in its own list, the counted one keeps its row", () => {
    const rows = rowsOf("heat-requests");
    Object.assign(rows[1] as object, { role: "joins" });
    const zones = house("heat-requests", { zones: rows }, language).zones;
    expect(zones?.joining).toEqual(["Bedroom"]);
    expect(zones?.counted.map((row) => row.title)).toEqual(["Living room", "Hallway"]);
  });

  it("one with no name is listed by its id, never as an empty name", () => {
    for (const title of ["", "   "]) {
      const rows = rowsOf("idle-only-joining");
      Object.assign(rows[0] as object, { title });
      expect(house("idle-only-joining", { zones: rows }, language).zones?.joining).toEqual(["entry-study", "Attic"]);
    }
  });

  it("one with no title at all is an answer that is not whole: refused, not drawn", () => {
    const rows = rowsOf("idle-only-joining");
    delete (rows[0] as Record<string, unknown>)["title"];
    expect(() => shownOf("idle-only-joining", { zones: rows })).toThrow();
  });

  it("a role this page does not know is in no list, and the house does not claim it is held back", () => {
    const rows = rowsOf("idle-only-joining");
    for (const role of ["joining", "Joins", "", null, 5, ["joins"]]) {
      Object.assign(rows[0] as object, { role });
      const card = house("idle-only-joining", { zones: rows }, language);
      expect(card.zones?.joining, String(role)).toEqual(["Attic"]);
    }
  });

  it("titles are kept as typed", () => {
    const rows = rowsOf("idle-only-joining");
    Object.assign(rows[0] as object, { title: "<b>Study</b> & {n}" });
    expect(house("idle-only-joining", { zones: rows }, language).zones?.joining[0]).toBe("<b>Study</b> & {n}");
  });
});

describe.each(LANGUAGES)("who calls when Versatile Thermostat decides (%s)", (language) => {
  const decide = (en: string, pl: string) => (language === "en" ? en : pl);
  const HEATING = (names: string): string => decide(`Heating now: ${names}`, `Teraz grzeją: ${names}`);
  const NONE = decide("No thermostat is heating now", "Teraz nie grzeje żaden termostat");

  it("names the thermostats Versatile Thermostat counts as heating now", () => {
    const card = house("defer-failed", {}, language, vt({ callers: ["Bedroom", "Living room"] }));
    expect(card.vtCallers).toBe(HEATING("Bedroom, Living room"));
  });

  it("names one thermostat without a separator", () => {
    expect(house("defer-failed", {}, language, vt({ callers: ["Bedroom"] })).vtCallers).toBe(HEATING("Bedroom"));
  });

  it("an empty list says that no thermostat is heating", () => {
    expect(house("defer-failed", {}, language, vt({ callers: [] })).vtCallers).toBe(NONE);
  });

  it("a list that is not known gives no line, and leaves Versatile Thermostat's thresholds line alone", () => {
    const card = house("defer-failed", {}, language, vt({ callers: null }));
    expect(card.vtCallers).toBeNull();
    expect(card.vtLimits).not.toBeNull();
  });

  it("a list of a wrong type gives no line and no crash", () => {
    for (const callers of ["Bedroom", 3, { 0: "Bedroom" }, true, undefined]) {
      const boiler = { ...VT_SILENT, callers } as unknown as typeof VT_SILENT;
      const card = house("defer-failed", {}, language, boiler);
      expect(card.vtCallers, String(callers)).toBeNull();
    }
  });

  it("is set exactly where Versatile Thermostat's thresholds line is set, and nowhere else", () => {
    const boiler = vt({ state: "on", count: 2, countThreshold: 2, callers: ["Bedroom"] });
    for (const name of NAMES) {
      for (const answer of ANSWERS) {
        for (const control of [...CONTROLS, "from_the_future"]) {
          const card = house(name, { answer, control }, language, boiler);
          expect(card.vtCallers !== null, `${name} ${answer} ${control}`).toBe(card.vtLimits !== null);
        }
      }
    }
  });

  it("is shown where Versatile Thermostat decides: defer with an answer that is used, and control unsupported", () => {
    const boiler = vt({ callers: ["Bedroom"] });
    for (const control of ["active", "waiting"]) {
      expect(house("defer-failed", { control }, language, boiler).vtCallers, control).toBe(HEATING("Bedroom"));
    }
    for (const answer of ANSWERS) {
      expect(house("heat-requests", { answer, control: "unsupported" }, language, boiler).vtCallers, answer).toBe(
        HEATING("Bedroom"),
      );
    }
  });

  it("is never shown while the plugin decides", () => {
    const boiler = vt({ callers: ["Bedroom"] });
    for (const name of NAMES) {
      for (const answer of ["heat", "idle"]) {
        for (const control of ["active", "waiting"]) {
          const card = house(name, { answer, control }, language, boiler);
          expect(card.vtCallers, `${name} ${answer} ${control}`).toBeNull();
          expect(textsOf(card).join(" "), `${name} ${answer} ${control}`).not.toMatch(
            /Heating now|Teraz grzeją|is heating now|nie grzeje/,
          );
        }
      }
    }
  });

  it("is never shown where the plugin's answer is not used for another reason, nor for a control it does not know", () => {
    const boiler = vt({ callers: ["Bedroom"] });
    for (const control of ["taken", "not_configured", "from_the_future"]) {
      for (const answer of ANSWERS) {
        expect(house("heat-requests", { answer, control }, language, boiler).vtCallers, `${answer} ${control}`).toBeNull();
      }
    }
  });

  it("is shown while the plugin is not running, where Versatile Thermostat decides alone", () => {
    expect(houseShown({ kind: "not_running" }, language, vt({ callers: ["Bedroom"] })).vtCallers).toBe(HEATING("Bedroom"));
  });

  it("is not shown while nothing is asked yet or the answer cannot be read", () => {
    for (const kind of ["loading", "unreadable"] as const) {
      expect(houseShown({ kind }, language, vt({ callers: ["Bedroom"] })).vtCallers, kind).toBeNull();
    }
  });

  it("keeps the names as typed: markup, braces and quotes are text", () => {
    const names = ["<img src=x onerror=alert(1)>", "{room}", "Room \"a\" & 'b'", "<script>x</script>"];
    const card = house("defer-failed", {}, language, vt({ callers: names }));
    expect(card.vtCallers).toBe(HEATING(names.join(", ")));
  });

  it("holds no raw key and no unfilled placeholder in any answer", () => {
    for (const callers of [null, [], ["Bedroom"], ["Bedroom", "Study"]]) {
      for (const name of NAMES) {
        for (const control of CONTROLS) {
          const card = house(name, { control }, language, vt({ callers }));
          for (const text of textsOf(card)) {
            expect(text, `${name} ${control}`).not.toMatch(/\{\w*\}|^(dashboard|entity|issues)\.|undefined|NaN|\[object/);
          }
        }
      }
    }
  });
});
