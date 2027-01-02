// What the house widget says: the head from `answer` and its reason alone, who decides from `control`
// alone, Versatile Thermostat's boiler as it says, what the running call goes by only where the
// plugin's answer is used, Versatile Thermostat's own thresholds only where they decide, and each zone
// in the list its role and what it asks for put it in. In English and in Polish.
import { describe, expect, it } from "vitest";
import type { Shown } from "../src/answer";
import type { VtBoiler } from "../src/boiler";
import { houseCard, type HouseCard } from "../src/wording";
import { LANGUAGES, VT_SILENT, textsOf, translator, vt, type Language } from "./languages";
import { answer, bedroom, living, shown, study, zoneRow, type Raw } from "./made-answers";

/** A string in each language. */
type Words = Record<Language, string>;

/** The house card of an answer written here, with the parts given replaced. */
function house(patch: Raw = {}, language: Language = "en", boiler: VtBoiler = VT_SILENT): HouseCard {
  return houseCard(shown(patch), boiler, translator(language), language);
}

function houseShown(what: Shown, language: Language = "en", boiler: VtBoiler = VT_SILENT): HouseCard {
  return houseCard(what, boiler, translator(language), language);
}

const CONTROLS = ["active", "waiting", "unsupported", "taken", "not_configured"] as const;
const ANSWERS = ["heat", "idle", "defer"] as const;

const HEAT_REASONS = ["alone", "together", "lasting"] as const;
const CALM_REASONS = ["below_limit", "too_short", "not_open", "resting"] as const;
const WARNING_REASONS = ["not_alone", "opening_unknown", "all_silent", "no_zone_data"] as const;
const REASONS = [
  ...HEAT_REASONS,
  ...CALM_REASONS,
  ...WARNING_REASONS,
  "nothing",
  "no_clock",
  "bad_params",
  "evaluation_failed",
  "vt_not_readable",
] as const;

const REASON_KEY = "entity.binary_sensor.heat_call.state_attributes.reason.state.";

/** The plugin's own sentence for a reason, as the card must show it. */
const sentence = (reason: string, language: Language): string => translator(language)(`${REASON_KEY}${reason}`);

const HEAD: Record<string, Words> = {
  heat: { en: "Heat needed", pl: "Ciepło potrzebne" },
  no_heat: { en: "No heat needed", pl: "Ciepło niepotrzebne" },
  not_called: { en: "The boiler is not called", pl: "Kocioł nie jest wzywany" },
  defer: { en: "No answer now", pl: "Teraz brak odpowiedzi" },
};

const warm = (patch: Raw = {}): Raw => zoneRow({ id: "entry-hall", title: "Hall", ...patch });
const IDLE: Raw = { answer: "idle", reason: "nothing", zones: [warm()], house: { shortage_fill: 0, asked_w: null, threshold_w: null, hysteresis_w: 50, end_w: null, ran: false } };
const BELOW: Raw = {
  answer: "idle",
  reason: "below_limit",
  zones: [bedroom(), warm()],
  house: { shortage_fill: 0, asked_w: 240, threshold_w: 800, hysteresis_w: 50, end_w: null, ran: false },
};
const DEFER: Raw = { answer: "defer", reason: "bad_params" };
const FAILED: Raw = { reason: "evaluation_failed", house: null, zones: [] };

/** Answers of different shapes, for what must hold in all of them. */
const SOURCES: readonly (readonly [string, Raw])[] = [
  ["heat", {}],
  ["heat once the boiler has run", { reason: "lasting", house: { shortage_fill: 0.4, asked_w: 240, threshold_w: 800, ran: true } }],
  ["idle", IDLE],
  ["below the limit", BELOW],
  ["no zone", { answer: "idle", reason: "no_zone_data", zones: [], house: { shortage_fill: null, asked_w: null, threshold_w: null, hysteresis_w: 50, end_w: null, ran: false } }],
  ["defer", DEFER],
  ["failed", FAILED],
];

const RICH: Raw = {
  zones: [
    living(),
    bedroom({ may_call: false }),
    warm({ role: "closed", state: "asks" }),
    warm({ id: "g", title: "G", role: "head_off", state: "asks" }),
    warm({ id: "a", title: "A", role: "opening_unknown", state: "asks" }),
    warm({ id: "b", title: "B", role: "held_open" }),
    warm({ id: "c", title: "C", role: "unsure", state: null }),
    warm({ id: "d", title: "D", role: "no_percent", state: null }),
    warm({ id: "e", title: "E", role: "no_way", way: null }),
    warm({ id: "f", title: "F", role: "no_power", state: "asks", way: "percent", demand: 40, fill: null, power_w: null, own_limit: null }),
    study(),
  ],
};

describe.each(LANGUAGES)("the house's head and its reason (%s)", (language) => {
  const say = (words: Words) => words[language];

  it.each(HEAT_REASONS)("heat, %s: heat needed, a flame, the plugin's own sentence", (reason) => {
    const card = house({ reason }, language);
    expect(card.head).toEqual({ icon: "flame", tone: "heat", text: say(HEAD["heat"] as Words) });
    expect(card.why).toBe(sentence(reason, language));
  });

  it("nothing: no heat needed, calm, with the plugin's sentence", () => {
    const card = house(IDLE, language);
    expect(card.head).toEqual({ icon: "pause", tone: "idle", text: say(HEAD["no_heat"] as Words) });
    expect(card.why).toBe(sentence("nothing", language));
  });

  it("nothing with every zone switched off says that all are off", () => {
    const off = [warm({ blocked: "zone_off", state: "skipped", role: "quiet" }), warm({ id: "x", blocked: "zone_off", state: "skipped", role: "quiet" })];
    const card = house({ ...IDLE, zones: off }, language);
    expect(card.why).toBe(language === "en" ? "All zones are off" : "Wszystkie strefy są wyłączone");
    expect(card.head.text).toBe(say(HEAD["no_heat"] as Words));
    // not where one is on, nor where there is none
    for (const zones of [[...off, warm({ id: "y" })], []]) {
      expect(house({ ...IDLE, zones }, language).why).toBe(sentence("nothing", language));
    }
  });

  it.each([
    ["a zone that cannot be read", study()],
    ["a zone whose thermometer is silent", warm({ role: "unsure", state: null })],
    ["a zone with no way of calling", warm({ role: "no_way", way: null, state: null })],
    ["a zone by power whose request is not known", warm({ role: "no_percent", way: "percent", state: null })],
  ])("nothing with %s: not called, only the zones that can be read do not ask", (_label, row) => {
    const card = house({ ...IDLE, zones: [warm({ id: "x" }), row] }, language);
    expect(card.head.text).toBe(say(HEAD["not_called"] as Words));
    expect(card.head.tone).toBe("idle");
    expect(card.why).toBe(
      language === "en" ? "No zone that can be read asks for heat" : "Żadna ze stref, które da się odczytać, nie prosi o ciepło",
    );
  });

  it.each(CALM_REASONS)("%s: the boiler is not called, calm, the pause, with the sentence", (reason) => {
    const card = house({ ...BELOW, reason }, language);
    expect(card.head).toEqual({ icon: "pause", tone: "idle", text: say(HEAD["not_called"] as Words) });
    expect(card.why).toBe(sentence(reason, language));
  });

  it.each(WARNING_REASONS)("%s: the boiler is not called, as a warning, with the sentence", (reason) => {
    const card = house({ ...BELOW, reason }, language);
    expect(card.head).toEqual({ icon: "warning", tone: "warning", text: say(HEAD["not_called"] as Words) });
    expect(card.why).toBe(sentence(reason, language));
  });

  it("no_zone_data without zones: no zone to ask, tick them in Versatile Thermostat", () => {
    const card = house({ ...BELOW, reason: "no_zone_data", zones: [] }, language);
    expect(card.why).toBe(
      language === "en"
        ? "No zone to ask. Tick the zones that heat from the boiler in Versatile Thermostat"
        : "Nie ma stref, które mogłyby prosić. Zaznacz w Versatile Thermostat strefy ogrzewane z kotła",
    );
  });

  describe("the head says that the only cold zone may not call alone", () => {
    const NOT_ALONE: Words = {
      en: "Only one zone needs heat, and it may not call the boiler alone",
      pl: "Ciepła potrzebuje tylko jedna strefa, a ona nie może sama wołać kotła",
    };

    it.each(["below_limit", "not_alone", "too_short", "not_open"])("under %s, as a warning", (reason) => {
      const card = house({ ...BELOW, reason, zones: [bedroom({ may_call: false }), warm()] }, language);
      expect(card.why).toBe(say(NOT_ALONE));
      expect(card.head).toEqual({ icon: "warning", tone: "warning", text: say(HEAD["not_called"] as Words) });
    });

    it("not with two zones that need heat, nor where the only one may call", () => {
      const two = [bedroom({ may_call: false }), warm({ state: "asks", role: "adds", may_call: false })];
      for (const zones of [two, [bedroom(), warm({ may_call: false })]]) {
        const card = house({ ...BELOW, zones }, language);
        expect(card.why).toBe(sentence("below_limit", language));
        expect(card.head.tone).toBe("idle");
      }
    });
  });

  describe("the head says that the radiator heads are switched off", () => {
    const HEADS_OFF: Words = {
      en: "Zones need heat, but their radiator heads (or other heating devices) are switched off",
      pl: "Strefy potrzebują ciepła, ale ich głowice (lub inne urządzenia grzewcze) są wyłączone",
    };
    const off = (patch: Raw = {}) => warm({ id: "off", title: "Off", role: "head_off", state: "asks", ...patch });

    it("where that is so of every zone that needs heat, or an open one beside them needs too little, as a warning", () => {
      const little = warm({ id: "little", state: "asks", role: "adds", fill: 0.3 });
      // In a running call too: the boiler stops for a head switched off while it runs.
      const called = off({ id: "called", member: "caller", holds: true });
      const along = warm({ id: "along", state: "asks", member: "joined", holds: false, may_call: false, role: "adds", fill: 0.3 });
      for (const zones of [[off()], [off(), off({ id: "two" }), warm()], [off(), little], [called], [called, off(), little, warm()], [called, along]]) {
        const card = house({ ...BELOW, reason: "not_open", zones }, language);
        expect(card.why).toBe(say(HEADS_OFF));
        expect(card.head).toEqual({ icon: "warning", tone: "warning", text: say(HEAD["not_called"] as Words) });
      }
    });

    it("not where another zone, in the call or not, only waits for its valve, where none needs heat, nor under another reason", () => {
      const waiting = warm({ id: "waiting", state: "asks", role: "closed" });
      const adds = warm({ id: "adds", state: "asks", role: "adds", fill: 0.3 });
      const calls = warm({ id: "calls", state: "asks", role: "calls", fill: 2 });
      const joined = warm({ id: "joined", member: "joined", holds: true, role: "adds" });
      for (const zones of [[off(), waiting], [waiting], [adds], [off(), calls], [off(), joined], [off({ member: "caller", holds: true }), joined], [off({ member: "caller", holds: true }), waiting], [off({ state: "none" })], []]) {
        expect(house({ ...BELOW, reason: "not_open", zones }, language).why).toBe(sentence("not_open", language));
      }
      for (const reason of ["below_limit", "too_short", "held_off", "opening_unknown"]) {
        expect(house({ ...BELOW, reason, zones: [off()] }, language).why).toBe(sentence(reason, language));
      }
    });
  });

  it("no heat is needed only for `nothing` with every zone judged", () => {
    for (const [name, source] of SOURCES) {
      for (const reason of [...REASONS, "from_the_future"]) {
        const card = house({ ...source, answer: "idle", reason, zones: [warm()] }, language);
        expect(card.head.text === say(HEAD["no_heat"] as Words), `${name} ${reason}`).toBe(reason === "nothing");
      }
    }
  });

  describe("a check that failed, or a Versatile Thermostat that cannot be read", () => {
    const LAST: Record<string, Words> = {
      evaluation_failed: {
        en: "The last answer; the newest check failed",
        pl: "To ostatnia odpowiedź; najnowsze sprawdzenie się nie udało",
      },
      vt_not_readable: {
        en: "The last answer; Versatile Thermostat cannot be read now",
        pl: "To ostatnia odpowiedź; nie da się teraz odczytać Versatile Thermostat",
      },
    };

    it.each(Object.keys(LAST))("heat, %s: the head as the answer says", (reason) => {
      const card = house({ reason }, language);
      expect(card.head.text).toBe(say(HEAD["heat"] as Words));
      expect(card.head.tone).toBe("heat");
      expect(card.why).toBe(say(LAST[reason] as Words));
    });

    it.each(Object.keys(LAST))("idle, %s: the boiler is not called, as a warning", (reason) => {
      const card = house({ ...IDLE, reason }, language);
      expect(card.head.text).toBe(say(HEAD["not_called"] as Words));
      expect(card.head.tone).toBe("warning");
      expect(card.why).toBe(say(LAST[reason] as Words));
    });
  });

  it.each<[string, Words]>([
    ["evaluation_failed", { en: "The check failed", pl: "Sprawdzenie się nie udało" }],
    ["vt_not_readable", { en: "Versatile Thermostat cannot be read", pl: "Nie da się odczytać Versatile Thermostat" }],
    ["bad_params", { en: "The settings cannot be used", pl: "Ustawień nie da się użyć" }],
    ["no_clock", { en: "The clock cannot be used", pl: "Zegara nie da się użyć" }],
    ["anything_else", { en: "The plugin waits until it can judge again", pl: "Wtyczka czeka, aż znowu będzie mogła ocenić" }],
  ])("defer, %s: no answer now, with the reason", (reason, why) => {
    const card = house({ ...DEFER, reason }, language);
    expect(card.head.text).toBe(say(HEAD["defer"] as Words));
    expect(card.why).toBe(say(why));
  });
});

describe.each(LANGUAGES)("every reason is said in this language (%s)", (language) => {
  it.each(REASONS)("%s: a sentence of the plugin, no raw key, no {placeholder}", (reason) => {
    const said = sentence(reason, language);
    expect(said).not.toContain(REASON_KEY);
    expect(said).not.toMatch(/[{}]/);
    expect(said.length).toBeGreaterThan(5);
    if (language === "pl") expect(said).not.toBe(sentence(reason, "en"));
  });

  it("a reason this page does not know gets general words, never \"no heat needed\"", () => {
    for (const reason of ["from_the_future", "", "requests", "held", "power", "no_requests", "too_little", "too_weak", "only_joining"]) {
      for (const code of ANSWERS) {
        const card = house({ ...IDLE, answer: code, reason }, language);
        expect(card.head.text, `${code} ${reason}`).not.toBe((HEAD["no_heat"] as Words)[language]);
        for (const known of REASONS) expect(card.why, `${code} ${reason}`).not.toBe(sentence(known, language));
        for (const text of textsOf(card)) expect(text).not.toMatch(/\{\w*\}|^(dashboard|entity|issues)\./);
      }
    }
  });
});

describe.each(LANGUAGES)("who decides, from `control` alone (%s)", (language) => {
  const LINES: Record<(typeof CONTROLS)[number], Words> = {
    active: {
      en: "Versatile Thermostat follows this plugin",
      pl: "Versatile Thermostat słucha tej wtyczki",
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
    const card = house({ control }, language);
    expect(card.decides?.text).toBe(LINES[control][language]);
  });

  it("follows this plugin only for active", () => {
    for (const control of CONTROLS) {
      const text = house({ control }, language).decides?.text ?? "";
      expect(text.includes("follows this plugin") || text.includes("słucha tej wtyczki")).toBe(control === "active");
    }
  });

  it("warns for a control that means the answer is not used", () => {
    for (const control of ["unsupported", "taken", "not_configured"] as const) {
      expect(house({ control }, language).decides?.tone).toBe("warning");
    }
  });

  it("does not say who decides for a control this page does not know, nor 'follows this plugin'", () => {
    const text = house({ control: "from_the_future" }, language).decides?.text ?? "";
    expect(text).not.toBe("");
    expect(text).not.toContain("follows this plugin");
    expect(text).not.toContain("słucha tej wtyczki");
    for (const control of CONTROLS) expect(text).not.toBe(LINES[control][language]);
    expect(text).not.toMatch(/entity\.|dashboard\./);
  });

  it("the second line is the same whatever the answer, except that defer with a followed answer says it once in VT's thresholds line", () => {
    for (const answer of ["heat", "idle"] as const) {
      for (const control of CONTROLS) {
        expect(house({ answer, control }, language).decides?.text).toBe(LINES[control][language]);
      }
    }
    expect(house(DEFER, language).decides).toBeNull();
  });
});

describe.each(LANGUAGES)("every answer with every control (%s)", (language) => {
  const BOILER = vt({ state: "on", count: 2, countThreshold: 2, power: 1800, powerThreshold: 1500, powerUnit: "W", callers: ["Bedroom"] });
  const OF: Record<(typeof ANSWERS)[number], Raw> = { heat: {}, idle: BELOW, defer: DEFER };

  describe.each(ANSWERS)("answer %s", (code) => {
    it.each(CONTROLS)("with control %s", (control) => {
      const patch: Raw = { ...OF[code], answer: code, control };
      const card = house(patch, language, BOILER);

      // The head comes from the answer and its reason alone.
      const followed = house({ ...patch, control: "active" }, language, BOILER);
      expect(card.head).toEqual(followed.head);
      expect(card.why).toBe(followed.why);

      const used = control === "active" || control === "waiting";
      // What the call goes by: only while Versatile Thermostat follows the answer and there is one.
      expect(card.limits.length > 0).toBe(control === "active" && code === "heat");
      // Versatile Thermostat's thresholds: only where Versatile Thermostat decides by itself.
      expect(card.vtLimits !== null).toBe((code === "defer" && used) || control === "unsupported");
      expect(card.vtCallers !== null).toBe(card.vtLimits !== null);

      const absent = house(patch, language, VT_SILENT);
      expect(absent.vtLimits).toBeNull();
      expect(absent.vtCallers).toBeNull();
      expect(absent.limits).toEqual(card.limits);
    });
  });

  it("defer with a followed answer: the house says Versatile Thermostat decides, not the plugin", () => {
    const card = house(DEFER, language, BOILER);
    expect(card.limits).toEqual([]);
    expect(card.decides).toBeNull();
    expect(card.vtLimits?.tone).toBe("warning");
    expect(textsOf(card).join(" | ")).not.toMatch(/Heat needed|Ciepło potrzebne|follows this plugin|słucha tej wtyczki/);
  });
});

describe.each(LANGUAGES)("a check that failed shows no zones (%s)", (language) => {
  it.each(["heat", "defer"])("%s with evaluation_failed: no counts, no zones, even where they were sent", (code) => {
    const card = house({ ...RICH, answer: code, reason: "evaluation_failed" }, language);
    expect(card.zones).toBeNull();
    expect(textsOf(card).join(" ")).not.toContain("Living room");
    expect(card.limits).toEqual([]);
  });

  it("the other answers have zones", () => {
    expect(house({}, language).zones).not.toBeNull();
    expect(house({ zones: [] }, language).zones).not.toBeNull();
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
        ? "Versatile Thermostat's own thresholds decide now: active devices 1, threshold 2; power 700\u00a0W, threshold 1500"
        : "Teraz decydują progi Versatile Thermostat: aktywne urządzenia 1, próg 2; moc 700\u00a0W, próg 1500",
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
    const lines = house({}, language, vt({ state })).boiler;
    expect(lines.map((line) => line.text)).toEqual([words[language]]);
  });

  it("a boiler whose state is not known says so, never on or off", () => {
    const lines = house({}, language, vt({ state: "unknown" })).boiler;
    expect(lines).toHaveLength(1);
    expect(lines[0]?.text).toMatch(language === "en" ? /state is not known/ : /Stan kotła nieznany/);
    expect(lines[0]?.text).not.toMatch(/is on|is off|włączony|wyłączony/);
  });

  it("not ready: a warning", () => {
    const lines = house({}, language, vt({ state: "off", notReady: true })).boiler;
    const line = lines.find((one) => one.tone === "warning");
    expect(line?.text).toBe(
      language === "en"
        ? "Versatile Thermostat says the boiler is not ready"
        : "Versatile Thermostat zgłasza, że kocioł nie jest gotowy",
    );
  });

  it("a delayed start: up to n seconds, only above 0", () => {
    const text = (startsIn: number | null) =>
      house({}, language, vt({ state: "off", startsIn })).boiler.map((line) => line.text);
    const expected = language === "en" ? "Starts in up to 45\u00a0s" : "Ruszy najdalej za 45\u00a0s";
    expect(text(45)).toContain(expected);
    expect(text(0)).toHaveLength(1);
    expect(text(-5)).toHaveLength(1);
    expect(text(null)).toHaveLength(1);
  });

  it("always shows, whatever the answer or control", () => {
    for (const [name, source] of SOURCES) {
      for (const control of CONTROLS) {
        expect(house({ ...source, control }, language, vt({ state: "on" })).boiler.length, name).toBeGreaterThan(0);
      }
    }
  });
});

describe.each(LANGUAGES)("Versatile Thermostat's boiler, as it says (%s)", (language) => {
  it.each<["on" | "off" | "unknown", Words]>([
    ["on", { en: "The boiler is on", pl: "Kocioł jest włączony" }],
    ["off", { en: "The boiler is off", pl: "Kocioł jest wyłączony" }],
  ])("the boiler %s", (state, words) => {
    const lines = house({}, language, vt({ state })).boiler;
    expect(lines.map((line) => line.text)).toEqual([words[language]]);
  });

  it("a boiler whose state is not known says so, never on or off", () => {
    const lines = house({}, language, vt({ state: "unknown" })).boiler;
    expect(lines).toHaveLength(1);
    expect(lines[0]?.text).toMatch(language === "en" ? /state is not known/ : /Stan kotła nieznany/);
    expect(lines[0]?.text).not.toMatch(/is on|is off|włączony|wyłączony/);
  });

  it("not ready: a warning", () => {
    const lines = house({}, language, vt({ state: "off", notReady: true })).boiler;
    const line = lines.find((one) => one.tone === "warning");
    expect(line?.text).toBe(
      language === "en"
        ? "Versatile Thermostat says the boiler is not ready"
        : "Versatile Thermostat zgłasza, że kocioł nie jest gotowy",
    );
  });

  it("a delayed start: up to n seconds, only above 0", () => {
    const text = (startsIn: number | null) =>
      house({}, language, vt({ state: "off", startsIn })).boiler.map((line) => line.text);
    const expected = language === "en" ? "Starts in up to 45\u00a0s" : "Ruszy najdalej za 45\u00a0s";
    expect(text(45)).toContain(expected);
    expect(text(0)).toHaveLength(1);
    expect(text(-5)).toHaveLength(1);
    expect(text(null)).toHaveLength(1);
  });

  it("always shows, whatever the answer or control", () => {
    for (const [, source] of SOURCES) {
      for (const control of CONTROLS) {
        expect(house({ ...source, control }, language, vt({ state: "on" })).boiler.length).toBeGreaterThan(0);
      }
    }
  });
});

describe.each(LANGUAGES)("what the call goes by (%s)", (language) => {
  const words = (en: string, pl: string) => (language === "en" ? en : pl);
  const TAKEN_BACK = words(
    "The boiler has not started yet: the call is taken back at once when the need goes.",
    "Kocioł jeszcze nie ruszył: gdy potrzeba minie, wezwanie od razu się cofnie.",
  );
  const idle = (zones: Raw[]): Raw => ({ ...BELOW, zones });
  const RAN = { shortage_fill: 0.4, asked_w: 240, threshold_w: 800, hysteresis_w: 50, end_w: null, ran: true };
  const run = (zones: Raw[], patch: Raw = {}): Raw => ({ reason: "lasting", zones, house: RAN, ...patch });

  it("with no call: nothing, the gauges say from what the boiler starts", () => {
    expect(house(idle([bedroom(), warm()]), language).limits).toEqual([]);
    expect(house(idle([warm({ state: "asks", role: "adds", fill: 0.3 })]), language).limits).toEqual([]);
    expect(house(idle([bedroom({ may_call: false }), warm({ may_call: false })]), language).limits).toEqual([]);
  });

  it("a call before the boiler has run is taken back at once", () => {
    expect(house({ zones: [living(), bedroom()] }, language).limits).toEqual([TAKEN_BACK]);
    expect(house({ zones: [living({ member: "joined", holds: false })] }, language).limits).toEqual([TAKEN_BACK]);
  });

  it.each(["true", 1, null, undefined])("a `ran` of %j is not true: the call has not run", (ran) => {
    expect(house({ house: { shortage_fill: 1, ran } }, language).limits).toEqual([TAKEN_BACK]);
  });

  it("once the boiler has run: a line for each member, by temperature its own rest, by power only where its own watts hold the call", () => {
    const zones = [
      living(),
      bedroom({ member: "joined", holds: true, end_w: 550 }),
      bedroom({ id: "s", title: "Stops at nothing", member: "joined", holds: true, end_w: 0 }),
      warm({ id: "u", title: "Unknown", member: "joined", holds: true, way: null, to_end: null }),
      warm({ id: "n", title: "No figure", member: "joined", holds: true, to_end: null }),
      bedroom({ id: "p", title: "In the sum", member: "joined", holds: true, end_w: null, to_end: 3 }),
      bedroom({ id: "q", title: "Helps", member: "joined", holds: false, may_call: false }),
      warm({ id: "o", title: "Others", member: "joined", holds: true, may_call: false, to_end: 1 }),
      warm({ id: "g", title: "Along", member: "joined", holds: false }),
      warm({ id: "w", title: "Not a member" }),
    ];
    expect(house(run(zones), language).limits).toEqual([
      words("Living room: until it is 0.4\u00a0°C warmer", "Living room: aż będzie cieplej o 0,4\u00a0°C"),
      words("Bedroom: until it asks for less than 550\u00a0W", "Bedroom: aż poprosi o mniej niż 550\u00a0W"),
      words("Stops at nothing: until it stops asking", "Stops at nothing: aż przestanie prosić"),
      words("Unknown: not known now", "Unknown: teraz nie wiadomo"),
      words("No figure: not known now", "No figure: teraz nie wiadomo"),
      words("Others: while other zones are heated, then by its setting", "Others: dopóki grzeją się inne strefy, potem według jej ustawienia"),
      words("Along: only heated along, the call does not wait for it", "Along: tylko grzeje się przy okazji, wezwanie na nią nie czeka"),
    ]);
  });

  it("where the sum by power holds the call: one line for it, before those of the zones", () => {
    const limits = (end_w: unknown, zones: Raw[]) => house(run(zones, { house: { ...RAN, end_w } }), language).limits;
    const summed = bedroom({ member: "caller", holds: true });
    const WARMER = words("Living room: until it is 0.4\u00a0°C warmer", "Living room: aż będzie cieplej o 0,4\u00a0°C");
    const TOGETHER = words("Zones by power: until they ask for less than 750\u00a0W together", "Strefy według mocy: aż poproszą razem o mniej niż 750\u00a0W");
    expect(limits(750, [summed, summed])).toEqual([TOGETHER]);
    expect(limits(750, [living(), summed])).toEqual([TOGETHER, WARMER]);
    expect(limits(750, [bedroom({ member: "caller", holds: true, end_w: 550 })])).toEqual([
      TOGETHER,
      words("Bedroom: until it asks for less than 550\u00a0W", "Bedroom: aż poprosi o mniej niż 550\u00a0W"),
    ]);
    expect(limits(0, [summed])).toEqual([words("Zones by power: until they stop asking", "Strefy według mocy: aż przestaną prosić")]);
    for (const bad of [null, undefined, Number.NaN, Number.POSITIVE_INFINITY, "750"]) expect(limits(bad, [living(), summed]), String(bad)).toEqual([WARMER]);
  });

  it("the rest is in the answer's unit", () => {
    expect(house(run([living({ to_end: 0.72 })], { unit: "°F" }), language).limits[0]).toContain(words("0.72\u00a0°F", "0,72\u00a0°F"));
  });

  it.each(["true", 1, null])("a `holds` of %j is not true: the zone is only heated along", (holds) => {
    expect(house(run([living({ holds })]), language).limits).toEqual([
      words("Living room: only heated along, the call does not wait for it", "Living room: tylko grzeje się przy okazji, wezwanie na nią nie czeka"),
    ]);
  });

  it("while the relays rest: the same lines, and no flame", () => {
    const card = house(run([living()], { answer: "idle", reason: "resting" }), language);
    expect(card.head.icon).toBe("pause");
    expect(card.limits).toEqual(house(run([living()]), language).limits);
  });

  it("shows for control active and for no other, never under defer, nor where the house is not known", () => {
    for (const control of [...CONTROLS, "from_the_future"]) {
      for (const source of [{}, run([living()])]) {
        expect(house({ ...source, control }, language).limits.length > 0, control).toBe(control === "active");
      }
    }
    expect(house(DEFER, language).limits).toEqual([]);
    expect(house({ answer: "defer" }, language).limits).toEqual([]);
    expect(house({ house: null }, language).limits).toEqual([]);
  });
});

describe.each(LANGUAGES)("Versatile Thermostat's own thresholds (%s)", (language) => {
  const BOTH = vt({ state: "off", count: 1, countThreshold: 2, power: 700, powerThreshold: 1500, powerUnit: "W" });
  const decide = (en: string, pl: string) => (language === "en" ? en : pl);

  it("defer with control active: they decide, named with Versatile Thermostat's counts", () => {
    const card = house(DEFER, language, BOTH);
    expect(card.vtLimits?.text).toBe(
      decide(
        "Versatile Thermostat's own thresholds decide now: active devices 1, threshold 2; power 700\u00a0W, threshold 1500",
        "Teraz decydują progi Versatile Thermostat: aktywne urządzenia 1, próg 2; moc 700\u00a0W, próg 1500",
      ),
    );
    expect(card.vtLimits?.tone).toBe("warning");
  });

  it("defer with control waiting: they decide too", () => {
    expect(house({ ...DEFER, control: "waiting" }, language, BOTH).vtLimits).not.toBeNull();
  });

  it("control unsupported: they decide, whatever the answer", () => {
    for (const answer of ANSWERS) {
      expect(house({ answer, control: "unsupported" }, language, BOTH).vtLimits).not.toBeNull();
    }
  });

  it("control taken or not configured: neither ours nor Versatile Thermostat's as deciding", () => {
    for (const control of ["taken", "not_configured"]) {
      for (const answer of ANSWERS) {
        const card = house({ answer, control }, language, BOTH);
        expect(card.vtLimits).toBeNull();
        expect(card.limits).toEqual([]);
      }
    }
  });

  it("a part whose threshold is 0 is left out", () => {
    const card = house(DEFER, language, vt({ ...BOTH, countThreshold: 0 }));
    expect(card.vtLimits?.text).toBe(
      decide(
        "Versatile Thermostat's own thresholds decide now: power 700\u00a0W, threshold 1500",
        "Teraz decydują progi Versatile Thermostat: moc 700\u00a0W, próg 1500",
      ),
    );
    const power = house(DEFER, language, vt({ ...BOTH, powerThreshold: 0 }));
    expect(power.vtLimits?.text).toBe(
      decide(
        "Versatile Thermostat's own thresholds decide now: active devices 1, threshold 2",
        "Teraz decydują progi Versatile Thermostat: aktywne urządzenia 1, próg 2",
      ),
    );
  });

  it("a part whose threshold is not known is left out", () => {
    const card = house(DEFER, language, vt({ ...BOTH, powerThreshold: null }));
    expect(card.vtLimits?.text).not.toMatch(/power|moc/);
  });

  it("with neither threshold known: only that they decide", () => {
    const card = house(DEFER, language, vt({ state: "off" }));
    expect(card.vtLimits?.text).toBe(
      decide("Versatile Thermostat's own thresholds decide now", "Teraz decydują progi Versatile Thermostat"),
    );
    const zero = house(DEFER, language, vt({ countThreshold: 0, powerThreshold: 0 }));
    expect(zero.vtLimits?.text).toBe(card.vtLimits?.text);
  });

  it("a count that is not known is a dash", () => {
    const card = house(DEFER, language, vt({ ...BOTH, count: null, power: null }));
    expect(card.vtLimits?.text).toContain("—");
    expect(card.vtLimits?.text).not.toMatch(/NaN|null|undefined/);
  });

  it("shows the unit Versatile Thermostat gives the power", () => {
    const card = house(DEFER, language, vt({ ...BOTH, power: 1.5, powerThreshold: 3, powerUnit: "kW" }));
    expect(card.vtLimits?.text).toContain("1.5\u00a0kW".replace(".", language === "en" ? "." : ","));
  });
});

describe.each(LANGUAGES)("the zones of the house (%s)", (language) => {
  const of = (patch: Raw) => house(patch, language).zones;
  const words = (en: string, pl: string) => (language === "en" ? en : pl);
  const LIVING = words("1.2\u00a0°C missing", "brakuje 1,2\u00a0°C");

  it("puts each zone that is in no call and adds nothing in the list of its role", () => {
    expect(of(RICH)).toEqual({
      counted: ["Bedroom (240\u00a0W)", `Living room (${LIVING})`],
      total: 11,
      closed: ["Hall"],
      headOff: ["G"],
      openingUnknown: ["A"],
      heldOpen: ["B"],
      silent: ["C"],
      noWay: ["E"],
      noPercent: ["D"],
      noPower: ["F"],
      notAlone: ["Bedroom"],
      unreadable: ["Study"],
    });
  });

  it("only an open zone that adds something, or one in the call, counts", () => {
    const counted = (row: Raw) => of({ zones: [row] })?.counted.length === 1;
    const adds = (patch: Raw) => warm({ role: "adds", state: "asks", ...patch });
    expect(counted(adds({ fill: 0.1 }))).toBe(true);
    expect(counted(bedroom())).toBe(true);
    expect(counted(warm({ fill: 0, member: "caller" }))).toBe(true);
    expect(counted(warm({ fill: null, member: "joined" }))).toBe(true);
    for (const bad of [0, null, -1, Number.NaN, "40"]) {
      expect(counted(adds({ fill: bad })), String(bad)).toBe(false);
      expect(counted(bedroom({ asked_w: bad })), String(bad)).toBe(false);
    }
  });

  it("a zone whose water has no way through counts nowhere, however much it asks for; one of the call counts", () => {
    const lists = { closed: "closed", head_off: "headOff", opening_unknown: "openingUnknown", held_open: "heldOpen", unsure: "silent", no_way: "noWay", no_percent: "noPercent", no_power: "noPower", unreadable: "unreadable" } as const;
    for (const [role, name] of Object.entries(lists)) {
      const zones = [warm({ role, fill: 2, state: "asks" })];
      expect(of({ zones })?.[name], role).toEqual(["Hall"]);
      expect(of({ zones })?.counted, role).toEqual([]);
      // in the call it counts, but not by power behind a shut valve: its watts are not in the sum
      const member = of({ zones: [{ ...zones[0], member: "joined" }] });
      const shut = role === "closed" || role === "head_off" || role === "opening_unknown";
      expect(member?.[name], role).toHaveLength(shut ? 1 : 0);
      expect(member?.counted, role).toHaveLength(shut ? 0 : 1);
    }
  });

  it("no cold zone falls out of every list: one that adds nothing by itself stands among those that may not call alone", () => {
    const lists = of({ zones: [bedroom({ asked_w: 0, may_call: false })] });
    expect(lists?.notAlone).toEqual(["Bedroom"]);
    expect(lists?.counted).toEqual([]);
    // joined and above its setpoint: it counts
    expect(of({ zones: [warm({ member: "joined", shortfall: -0.3 })] })?.counted).toEqual([words("Hall (0.3\u00a0°C above setpoint)", "Hall (0,3\u00a0°C powyżej nastawy)")]);
  });

  it("a role this page does not know is in no list but the total", () => {
    for (const role of ["joins", "opening", "Closed", "", null]) {
      const lists = of({ zones: [warm({ role })] });
      expect(lists?.total).toBe(1);
      expect([...(lists?.counted ?? []), ...(lists?.closed ?? []), ...(lists?.heldOpen ?? []), ...(lists?.notAlone ?? [])], String(role)).toEqual([]);
    }
  });

  it("keeps the titles as typed, and names one without a title by its id", () => {
    const title = "<img src=x onerror=alert(1)> & {n}";
    expect(of({ zones: [living({ title })] })?.counted).toEqual([`${title} (${LIVING})`]);
    expect(of({ zones: [living({ title: "  " })] })?.counted).toEqual([`entry-living (${LIVING})`]);
  });

  it("names what counts with what it asks for, each way together, the most first; one of the call whose figure is not known by its name alone", () => {
    const power = (title: string, asked_w: unknown, patch: Raw = {}) => bedroom({ id: title, title, asked_w, ...patch });
    const warmth = (title: string, shortfall: number | null, patch: Raw = {}) => warm({ id: title, title, state: "asks", role: "adds", shortfall, fill: shortfall, ...patch });
    const zones = [warmth("A", 0.1), power("B", 250), warmth("C", 0.7), power("D", 1200), warmth("E", null, { member: "joined" }), power("F", null, { member: "joined" })];
    expect(of({ zones })?.counted).toEqual([
      "D (1200\u00a0W)",
      "B (250\u00a0W)",
      "F",
      words("C (0.7\u00a0°C missing)", "C (brakuje 0,7\u00a0°C)"),
      words("A (0.1\u00a0°C missing)", "A (brakuje 0,1\u00a0°C)"),
      "E",
    ]);
  });
});

describe.each(LANGUAGES)("the repairs at the top (%s)", (language) => {
  const repair = (key: string, placeholders: Raw = {}) => ({ id: key, key, placeholders });

  it("each active repair, in its own title, in the order given", () => {
    const card = house({ issues: [repair("thresholds_zero"), repair("zone_stale", { zone: "Study" })] }, language);
    expect(card.repairs).toEqual(
      language === "en"
        ? ["Versatile Thermostat's thresholds are both off", "Zone Study: its data are too old or unknown"]
        : ["Oba progi Versatile Thermostat są wyłączone", "Strefa Study: jej dane są za stare albo nieznane"],
    );
  });

  it("none when there is none", () => {
    expect(house({}, language).repairs).toEqual([]);
  });

  it("a repair this page does not know, or whose placeholder is missing, shows no raw key or {placeholder}", () => {
    for (const key of ["from_the_future", "zone_stale"]) {
      const card = house({ issues: [repair(key)] }, language);
      expect(card.repairs).toHaveLength(1);
      expect(card.repairs[0]).not.toMatch(/issues\.|from_the_future|dashboard\.|\{|\}/);
    }
  });

  it("stay while the check failed, and while the answer is deferred", () => {
    for (const source of [FAILED, DEFER]) {
      expect(house({ ...source, issues: [repair("no_zones")] }, language).repairs).toHaveLength(1);
    }
  });

  it("a zone title in a repair is plain text", () => {
    expect(house({ issues: [repair("zone_stale", { zone: "<b>Study</b>" })] }, language).repairs[0]).toContain("<b>Study</b>");
  });
});

describe.each(LANGUAGES)("no raw key, no {placeholder} (%s)", (language) => {
  const BOILERS = [VT_SILENT, vt({ state: "on", notReady: true, startsIn: 30, count: 2, countThreshold: 2, power: 5, powerThreshold: 7, powerUnit: "W", callers: ["Bedroom"] })];

  it("in any card of any reason, control and answer, with every role in the house", () => {
    for (const code of ANSWERS) {
      for (const reason of [...REASONS, "from_the_future", ""]) {
        for (const control of [...CONTROLS, "from_the_future"]) {
          for (const ran of [false, true]) {
            for (const boiler of BOILERS) {
              const card = house({ ...RICH, answer: code, reason, control, house: { shortage_fill: 0.4, asked_w: 240, threshold_w: 800, ran } }, language, boiler);
              for (const text of textsOf(card)) {
                expect(text, `${code} ${reason} ${control}`).not.toMatch(/\{\w*\}|^(dashboard|entity|issues)\.|undefined|NaN|\[object/);
              }
              for (const line of [card.head, card.decides, ...card.boiler, card.vtLimits]) {
                if (line === null) continue;
                expect(line.icon).not.toBe("");
                expect(line.text).not.toBe("");
              }
            }
          }
        }
      }
    }
  });
});

describe("an answer code this page does not know", () => {
  it("is refused before it gets to the card", () => {
    expect(() => shown(answer({ answer: "from_the_future" }))).toThrow();
  });
});

describe.each(LANGUAGES)("who calls when Versatile Thermostat decides (%s)", (language) => {
  const decide = (en: string, pl: string) => (language === "en" ? en : pl);
  const HEATING = (names: string): string => decide(`Heating now: ${names}`, `Teraz grzeją: ${names}`);
  const NONE = decide("No thermostat is heating now", "Teraz nie grzeje żaden termostat");

  it("names the thermostats Versatile Thermostat counts as heating now", () => {
    const card = house(DEFER, language, vt({ callers: ["Bedroom", "Living room"] }));
    expect(card.vtCallers).toBe(HEATING("Bedroom, Living room"));
  });

  it("names one thermostat without a separator", () => {
    expect(house(DEFER, language, vt({ callers: ["Bedroom"] })).vtCallers).toBe(HEATING("Bedroom"));
  });

  it("an empty list says that no thermostat is heating", () => {
    expect(house(DEFER, language, vt({ callers: [] })).vtCallers).toBe(NONE);
  });

  it("a list that is not known gives no line, and leaves Versatile Thermostat's thresholds line alone", () => {
    const card = house(DEFER, language, vt({ callers: null }));
    expect(card.vtCallers).toBeNull();
    expect(card.vtLimits).not.toBeNull();
  });

  it("a list of a wrong type gives no line and no crash", () => {
    for (const callers of ["Bedroom", 3, { 0: "Bedroom" }, true, undefined]) {
      const boiler = { ...VT_SILENT, callers } as unknown as typeof VT_SILENT;
      const card = house(DEFER, language, boiler);
      expect(card.vtCallers, String(callers)).toBeNull();
    }
  });

  it("is set exactly where Versatile Thermostat's thresholds line is set, and nowhere else", () => {
    const boiler = vt({ state: "on", count: 2, countThreshold: 2, callers: ["Bedroom"] });
    for (const [name, source] of SOURCES) {
      for (const answer of ANSWERS) {
        for (const control of [...CONTROLS, "from_the_future"]) {
          const card = house({ ...source, answer, control }, language, boiler);
          expect(card.vtCallers !== null, `${name} ${answer} ${control}`).toBe(card.vtLimits !== null);
        }
      }
    }
  });

  it("is shown where Versatile Thermostat decides: defer with an answer that is used, and control unsupported", () => {
    const boiler = vt({ callers: ["Bedroom"] });
    for (const control of ["active", "waiting"]) {
      expect(house({ ...DEFER, control }, language, boiler).vtCallers, control).toBe(HEATING("Bedroom"));
    }
    for (const answer of ANSWERS) {
      expect(house({ answer, control: "unsupported" }, language, boiler).vtCallers, answer).toBe(
        HEATING("Bedroom"),
      );
    }
  });

  it("is never shown while the plugin decides", () => {
    const boiler = vt({ callers: ["Bedroom"] });
    for (const [name, source] of SOURCES) {
      for (const answer of ["heat", "idle"]) {
        for (const control of ["active", "waiting"]) {
          const card = house({ ...source, answer, control }, language, boiler);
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
        expect(house({ answer, control }, language, boiler).vtCallers, `${answer} ${control}`).toBeNull();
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
    const card = house(DEFER, language, vt({ callers: names }));
    expect(card.vtCallers).toBe(HEATING(names.join(", ")));
  });

});
