// The tab's second page, "Settings" (plan J §D.5 and §D.6): the plugin's options, drawn from what the
// plugin's two administrator commands answer (`settings_api.py`: `…/settings` reads the pages at a
// level, `…/settings/save` saves one page). The page is generic: it knows no setting, default,
// range, check or text of the plugin's. The pages, their sections and fields, every name,
// description, unit and error text come from the answer, in the user's language; the server checks
// everything and says where a value is wrong. The page only keeps what the person typed, never
// sends a number it cannot read, and says what happened.
//
// Safe by what it does not do:
// - a text of the answer is drawn as text, never as HTML (only `**bold**` becomes an element);
// - the only things that read again are the person's own acts (the switch of the level, "try
//   again", a save the plugin answered "changed" to) and a change of the language, the texts being
//   the server's; a refused save reads nothing; nothing reads on a timer, so nothing typed is
//   overwritten unasked;
// - what was typed and cannot stay (the settings changed elsewhere, a hidden setting) is listed;
// - one save at a time; a card saves the whole page it belongs to; restoring the defaults asks
//   first; the answer of a save marks nothing as saved unless the plugin said it saved.
//
// The pure parts come first (`parseNumber`, `valuesOf`, `carryOver` …); the element only draws them.
import type { Hass } from "@vtherm/dashboard-sdk";
import { LitElement, css, html, nothing, type PropertyValues, type TemplateResult } from "lit";
import { live } from "lit/directives/live.js";
import { NOT_RUNNING_CODES, codeOf } from "./poll";
import { formatted, languageOf, translate, type Translate } from "./shared";
import { STYLES as WIDGET_STYLES, line } from "./widgets";

/** The page's element: the dashboard's definition names it (`tab.ts`). */
export const SETTINGS_TAG = "vtherm-fine-grained-demand-settings";

/** The plugin's two websocket commands (`settings_api.py`, `COMMAND` and `SAVE_COMMAND`). */
export const COMMAND = "vtherm_fine_grained_demand/settings";
export const SAVE_COMMAND = "vtherm_fine_grained_demand/settings/save";

/** The commands' own vocabulary (not the plugin's settings): the argument `level`, its two values,
 * the field that carries it, the field that asks to restore the defaults, the error codes of the
 * commands, and the key of an error that stands on none of the page's fields. */
export const LEVEL_KEY = "level";
export const SIMPLE = "simple";
export const ADVANCED = "advanced";
export const RESTORE_KEY = "restore_defaults";
export const CHANGED = "changed";
export const BAD_PAGE = "bad_page";
export const UNAUTHORIZED = "unauthorized";
export const BASE_KEY = "base";

// ------------------------------------------------------------------------------------------ the answer

export interface Field {
  key: string;
  name: string;
  description: string;
  /** The value now: a number, a boolean, a string, a list of strings, or `null`. */
  value: unknown;
  /** The selector as the plugin's options flow draws it: `{boolean: {}}`, `{number: {…}}`,
   * `{select: {options, multiple}}`. */
  selector: Readonly<Record<string, unknown>>;
  optional: boolean;
}

export interface Section {
  /** `null`: the fields stand under no heading. */
  id: string | null;
  name: string;
  description: string;
  fields: Field[];
}

export interface Page {
  id: string;
  title: string;
  description: string;
  sections: Section[];
}

export interface SettingsView {
  revision: string;
  /** The level the pages are shown at, and the stored one. */
  level: string;
  stored_level: string;
  unit: string;
  pages: Page[];
}

export type SaveAnswer = { saved: true; view: unknown } | { saved: false; errors: Record<string, unknown> };

/** The answer lacks a part, or a part has the wrong type: the page and the plugin disagree. */
export class IncompleteSettings extends Error {
  constructor(public readonly part: string) {
    super(`The settings answer has no usable "${part}"`);
    this.name = "IncompleteSettings";
  }
}

type Record_ = Readonly<Record<string, unknown>>;

function recordOf(value: unknown, part: string): Record_ {
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw new IncompleteSettings(part);
  return value as Record_;
}

function textOf(value: unknown, part: string): string {
  if (typeof value !== "string") throw new IncompleteSettings(part);
  return value;
}

function listOf(value: unknown, part: string): readonly unknown[] {
  if (!Array.isArray(value)) throw new IncompleteSettings(part);
  return value;
}

function fieldOf(raw: unknown): Field {
  const item = recordOf(raw, "field");
  return {
    key: textOf(item["key"], "field.key"),
    name: textOf(item["name"], "field.name"),
    description: typeof item["description"] === "string" ? item["description"] : "",
    value: item["value"] ?? null,
    selector: recordOf(item["selector"], "field.selector"),
    optional: item["optional"] === true,
  };
}

function sectionOf(raw: unknown): Section {
  const item = recordOf(raw, "section");
  const id = item["id"];
  if (id !== null && typeof id !== "string") throw new IncompleteSettings("section.id");
  return {
    id,
    name: typeof item["name"] === "string" ? item["name"] : "",
    description: typeof item["description"] === "string" ? item["description"] : "",
    fields: listOf(item["fields"], "section.fields").map(fieldOf),
  };
}

function pageOf(raw: unknown): Page {
  const item = recordOf(raw, "page");
  return {
    id: textOf(item["id"], "page.id"),
    title: textOf(item["title"], "page.title"),
    description: typeof item["description"] === "string" ? item["description"] : "",
    sections: listOf(item["sections"], "page.sections").map(sectionOf),
  };
}

/** The answer of the reading command (and the `view` of a save) as the page uses it; a part that is
 * not there or has the wrong type fails with `IncompleteSettings` instead of a guess. */
export function settingsOf(raw: unknown): SettingsView {
  const answer = recordOf(raw, "answer");
  return {
    revision: textOf(answer["revision"], "revision"),
    level: textOf(answer["level"], "level"),
    stored_level: textOf(answer["stored_level"], "stored_level"),
    unit: typeof answer["unit"] === "string" ? answer["unit"] : "",
    pages: listOf(answer["pages"], "pages").map(pageOf),
  };
}

/** The answer of the saving command. */
export function saveAnswerOf(raw: unknown): SaveAnswer {
  const answer = recordOf(raw, "answer");
  if (answer["saved"] === true) return { saved: true, view: answer["view"] };
  if (answer["saved"] === false) return { saved: false, errors: { ...recordOf(answer["errors"], "errors") } };
  throw new IncompleteSettings("saved");
}

/** Every field of a page, in order. */
export function fieldsOf(page: Page): Field[] {
  return page.sections.flatMap((section) => section.fields);
}

// ------------------------------------------------------------------------------------------ the fields

export type FieldKind = "boolean" | "number" | "choice" | "multiple" | "unsupported";

export interface Choice {
  value: string;
  label: string;
}

/** What a field is, from its selector. A selector this page cannot draw is `unsupported`: it is
 * shown as text and never sent. */
export function kindOf(field: Field): FieldKind {
  const entries = Object.entries(field.selector);
  const [first] = entries;
  if (entries.length !== 1 || first === undefined) return "unsupported";
  const [name, config] = first;
  if (name === "boolean") return "boolean";
  if (name === "number") return "number";
  if (name === "select" && typeof config === "object" && config !== null) {
    const options = (config as Record_)["options"];
    if (!Array.isArray(options) || choicesOf(field).length !== options.length) return "unsupported";
    return (config as Record_)["multiple"] === true ? "multiple" : "choice";
  }
  return "unsupported";
}

/** The options of a select, `[]` where there are none or one is unusable. */
export function choicesOf(field: Field): Choice[] {
  const config = field.selector["select"];
  if (typeof config !== "object" || config === null) return [];
  const options = (config as Record_)["options"];
  if (!Array.isArray(options)) return [];
  const choices: Choice[] = [];
  for (const option of options as unknown[]) {
    if (typeof option === "string") choices.push({ value: option, label: option });
    else if (typeof option === "object" && option !== null) {
      const { value, label } = option as Record_;
      if (typeof value === "string") choices.push({ value, label: typeof label === "string" && label !== "" ? label : value });
    }
  }
  return choices;
}

/** The unit written after a number, "" for none. */
export function unitOf(field: Field): string {
  const config = field.selector["number"];
  if (typeof config !== "object" || config === null) return "";
  const unit = (config as Record_)["unit_of_measurement"];
  return typeof unit === "string" ? unit : "";
}

// ------------------------------------------------------------------------------------------ numbers

export type Parsed = { kind: "value"; value: number } | { kind: "empty" } | { kind: "invalid" } | { kind: "ambiguous" };

/** One sign, digits, at most one comma, point or Arabic decimal mark with digits after it. Nothing
 * else: no thousands marks, no exponent, no words. */
const NUMBER = /^([+-])?(\d+(?:[.,٫]\d+)?|[.,٫]\d+)$/;

/** A whole part other than 0, one mark, exactly three digits: "1,500" may be fifteen hundred or one and
 * a half, so it is refused, never guessed ("0,125", "1,50" and "1,5000" are plain decimals). */
const AMBIGUOUS = /^[+-]?\d*[1-9]\d*[.,٫]\d{3}$/;

/** A number's text as one types it: the plain minus, without the invisible direction marks that some
 * languages put before it. */
function typeable(text: string): string {
  return text.replace(/[\u200e\u200f\u061c]/g, "").replace(/−/g, "-");
}

/** A typed number: the comma, the point or the Arabic decimal mark as the decimal mark, an ordinary or
 * true minus sign, spaces around it ignored. Anything that is not exactly one number is `invalid`,
 * and one that can be read two ways is `ambiguous`; neither is ever sent. */
export function parseNumber(text: string): Parsed {
  const trimmed = typeable(text).trim();
  if (trimmed === "") return { kind: "empty" };
  const found = NUMBER.exec(trimmed);
  if (found === null) return { kind: "invalid" };
  if (AMBIGUOUS.test(trimmed)) return { kind: "ambiguous" };
  const value = Number(`${found[1] ?? ""}${(found[2] ?? "").replace(/[,٫]/, ".")}`);
  if (!Number.isFinite(value)) return { kind: "invalid" };
  return { kind: "value", value: value === 0 ? 0 : value };
}

// ------------------------------------------------------------------------------------------ the draft

/** What a field holds while it is edited: a number as the text typed, a choice as its value. */
export type DraftValue = string | boolean | readonly string[];
/** By page id, then by field key. */
export type Drafts = Record<string, Record<string, DraftValue>>;

/** A field whose draft was typed over: kept where it stands, or parked while it is hidden. */
export interface Typed {
  page: string;
  pageTitle: string;
  field: Field;
  value: DraftValue;
}

/** The draft a field starts from: what the answer says it holds now. */
export function draftValueOf(field: Field, language: string): DraftValue | undefined {
  switch (kindOf(field)) {
    case "boolean":
      return field.value === true;
    case "number":
      return typeof field.value === "number" && Number.isFinite(field.value) ? typeable(formatted(field.value, language, 6)) : "";
    case "choice":
      return typeof field.value === "string" ? field.value : "";
    case "multiple":
      return Array.isArray(field.value) ? field.value.filter((item): item is string => typeof item === "string") : [];
    default:
      return undefined;
  }
}

/** The drafts of a whole answer: the level is not among them (the page keeps it apart). */
export function draftsOf(view: SettingsView, language: string): Drafts {
  const drafts: Drafts = {};
  for (const page of view.pages) {
    const mine: Record<string, DraftValue> = {};
    for (const field of fieldsOf(page)) {
      if (field.key === LEVEL_KEY) continue;
      const value = draftValueOf(field, language);
      if (value !== undefined) mine[field.key] = value;
    }
    drafts[page.id] = mine;
  }
  return drafts;
}

/** Whether a draft is of the kind the field holds (a draft kept over from another read may not be). */
export function fits(field: Field, value: DraftValue): boolean {
  switch (kindOf(field)) {
    case "boolean":
      return typeof value === "boolean";
    case "number":
    case "choice":
      return typeof value === "string";
    case "multiple":
      return Array.isArray(value);
    default:
      return false;
  }
}

/** Whether two drafts of a field are the same value: numbers by what they read as, lists as sets. */
export function sameDraft(field: Field, a: DraftValue | undefined, b: DraftValue | undefined): boolean {
  if (a === undefined || b === undefined) return a === b;
  if (typeof a === "string" && typeof b === "string") {
    if (kindOf(field) !== "number") return a === b;
    const left = parseNumber(a);
    const right = parseNumber(b);
    if (left.kind === "value" && right.kind === "value") return left.value === right.value;
    const unread = (one: Parsed): boolean => one.kind === "invalid" || one.kind === "ambiguous";
    if (unread(left) || unread(right)) return a.trim() === b.trim();
    return left.kind === right.kind;
  }
  if (Array.isArray(a) && Array.isArray(b)) {
    const set = new Set<string>(b);
    return a.length === b.length && a.every((item) => set.has(item));
  }
  return a === b;
}

/** Why a draft cannot be sent. */
export type Problem = "not_a_number" | "empty" | "ambiguous";

/** The values of a page for the saving command, and the fields whose draft cannot be sent: a number
 * that is not one or can be read two ways, or empty where a number is needed. A field this page cannot draw is not sent. The
 * level field carries the level the page shows. */
export function valuesOf(
  page: Page,
  draft: Readonly<Record<string, DraftValue>>,
  level: string,
): { values: Record<string, unknown>; problems: Record<string, Problem> } {
  const values: Record<string, unknown> = {};
  const problems: Record<string, Problem> = {};
  for (const field of fieldsOf(page)) {
    const kind = kindOf(field);
    if (kind === "unsupported") continue;
    if (field.key === LEVEL_KEY) {
      values[field.key] = level;
      continue;
    }
    const value = draft[field.key] ?? draftValueOf(field, "en");
    if (kind === "boolean") values[field.key] = value === true;
    else if (kind === "multiple") values[field.key] = Array.isArray(value) ? [...value] : [];
    else if (kind === "choice") {
      if (typeof value === "string" && value !== "") values[field.key] = value;
      else problems[field.key] = "empty";
    } else {
      const parsed = parseNumber(typeof value === "string" ? value : "");
      if (parsed.kind === "value") values[field.key] = parsed.value;
      else if (parsed.kind === "empty" && field.optional) values[field.key] = null;
      else problems[field.key] = parsed.kind === "invalid" ? "not_a_number" : parsed.kind === "ambiguous" ? "ambiguous" : "empty";
    }
  }
  return { values, problems };
}

/** The zone ids (or other choices) a page offered, which a save sends back so a choice that appeared
 * meanwhile is not read as unticked. `[]` for a page with no multiple choice. */
export function offeredOf(page: Page): string[] {
  const offered = new Set<string>();
  for (const field of fieldsOf(page)) {
    if (kindOf(field) === "multiple") for (const choice of choicesOf(field)) offered.add(choice.value);
  }
  return [...offered];
}

/** The key of the zone ticks the plugin's `zones` page carries (the plugin's `alone` field: the
 * thermostats that may call the boiler alone). */
export const ALONE_KEY = "alone";

/** Whether a save carries `offered`: where there is something offered, and always on a page that has
 * the `alone` field, so that the plugin can tell "none offered" from "the page does not say" and a
 * save never changes ticks the person could not see. */
export function sendsOffered(page: Page, offered: readonly string[]): boolean {
  return offered.length > 0 || fieldsOf(page).some((field) => field.key === ALONE_KEY);
}

/** The fields of a view whose draft is not what it was read as (the level is judged apart). */
export function typedOf(view: SettingsView, drafts: Drafts, baseline: Drafts): Typed[] {
  const typed: Typed[] = [];
  for (const page of view.pages) {
    for (const field of fieldsOf(page)) {
      if (field.key === LEVEL_KEY || kindOf(field) === "unsupported") continue;
      const value = drafts[page.id]?.[field.key];
      if (value !== undefined && !sameDraft(field, value, baseline[page.id]?.[field.key])) {
        typed.push({ page: page.id, pageTitle: page.title, field, value });
      }
    }
  }
  return typed;
}

/** The drafts of a new answer with what was typed laid over them. A typed value whose field is not in
 * the answer (a hidden setting), or is no longer of that kind, is parked, never dropped. When the
 * view's unit is not the one before (`unitBefore`, the unit of the view replaced), a typed number
 * written in that unit (its field's unit is the view's, so no unit is named here) is no longer
 * meant: it is not carried into the other unit and not parked (a parked value is carried again at the
 * next read) but listed in `lost`. */
export function carryOver(
  view: SettingsView,
  typed: readonly Typed[],
  language: string,
  unitBefore?: string,
): { baseline: Drafts; drafts: Drafts; parked: Typed[]; lost: Typed[] } {
  const baseline = draftsOf(view, language);
  const drafts: Drafts = Object.fromEntries(Object.entries(baseline).map(([id, mine]) => [id, { ...mine }]));
  const parked: Typed[] = [];
  const lost: Typed[] = [];
  const unitChanged = unitBefore !== undefined && unitBefore !== view.unit;
  for (const item of typed) {
    if (unitChanged && kindOf(item.field) === "number" && unitOf(item.field) === unitBefore) {
      lost.push(item);
      continue;
    }
    const field = view.pages.find((page) => page.id === item.page)?.sections.flatMap((s) => s.fields).find((f) => f.key === item.field.key);
    const mine = drafts[item.page];
    if (field !== undefined && mine !== undefined && field.key in mine && fits(field, item.value)) mine[field.key] = item.value;
    else parked.push(item);
  }
  return { baseline, drafts, parked, lost };
}

/** Whether a page has something typed, or (the page with the level) a level not saved yet. */
export function pageChanged(page: Page, drafts: Drafts, baseline: Drafts, level: string, stored: string): boolean {
  for (const field of fieldsOf(page)) {
    if (field.key === LEVEL_KEY) {
      if (level !== stored) return true;
    } else if (kindOf(field) !== "unsupported" && !sameDraft(field, drafts[page.id]?.[field.key], baseline[page.id]?.[field.key])) {
      return true;
    }
  }
  return false;
}

/** A value in words, for the list of what was typed and lost: a choice by its label, a tick as on or
 * off, a number as typed. */
export function describeValue(field: Field, value: DraftValue, t: Translate): string {
  if (typeof value === "boolean") return value ? t("dashboard.settings.on") : t("dashboard.settings.off");
  const label = (item: string): string => choicesOf(field).find((choice) => choice.value === item)?.label ?? item;
  if (typeof value === "string") {
    const text = (kindOf(field) === "choice" ? label(value) : value).trim();
    return text === "" ? t("dashboard.settings.empty_value") : text;
  }
  return value.length === 0 ? t("dashboard.settings.empty_value") : value.map(label).join(", ");
}

/** One line of the list of typed values: the page, the setting and the value. */
export function typedLine(item: Typed, t: Translate): string {
  return t("dashboard.settings.lost_item", {
    page: item.pageTitle,
    name: item.field.name,
    value: describeValue(item.field, item.value, t),
  });
}

// ------------------------------------------------------------------------------------------ the texts

/** A text of the answer as paragraphs, each as pieces: `**bold**` marked, everything else plain. The
 * pieces are drawn as text and `<strong>`; nothing in them is ever HTML. */
export function paragraphsOf(text: string): { text: string; bold: boolean }[][] {
  return text
    .split(/\n\s*\n/)
    .filter((paragraph) => paragraph.trim() !== "")
    .map((paragraph) => {
      const pieces: { text: string; bold: boolean }[] = [];
      let rest = paragraph.trim();
      for (let found = /\*\*([^*]+?)\*\*/.exec(rest); found !== null; found = /\*\*([^*]+?)\*\*/.exec(rest)) {
        if (found.index > 0) pieces.push({ text: rest.slice(0, found.index), bold: false });
        pieces.push({ text: found[1] ?? "", bold: true });
        rest = rest.slice(found.index + found[0].length);
      }
      if (rest !== "") pieces.push({ text: rest, bold: false });
      return pieces;
    });
}

function textBlock(text: string, className: string, id?: string): TemplateResult | typeof nothing {
  const paragraphs = paragraphsOf(text);
  if (paragraphs.length === 0) return nothing;
  return html`<div class=${className} id=${id ?? nothing}>
    ${paragraphs.map(
      (pieces) => html`<p>${pieces.map((piece) => (piece.bold ? html`<strong>${piece.text}</strong>` : piece.text))}</p>`,
    )}
  </div>`;
}

// ------------------------------------------------------------------------------------------ the page

type Load = "loading" | "ready" | "not_running" | "unauthorized" | "unreadable";

interface Note {
  kind: "status" | "error" | "warning";
  text: string;
  list?: readonly string[];
}

interface CardErrors {
  /** The page's own errors, shown on top of the card. */
  top: string[];
  /** The text of the error at each field. */
  fields: Record<string, string>;
}

const STYLES = [
  WIDGET_STYLES,
  css`
    :host {
      display: block;
      padding: 16px;
      container-type: inline-size;
    }
    .page {
      display: flex;
      flex-direction: column;
      gap: 16px;
      min-width: 0;
      max-width: 760px;
    }
    .page.narrow {
      max-width: none;
    }
    section.card {
      box-sizing: border-box;
      min-width: 0;
      padding: 16px;
      border: 1px solid var(--divider-color, #cccccc);
      border-radius: var(--ha-card-border-radius, 12px);
      background: var(--card-background-color, transparent);
      color: var(--primary-text-color);
    }
    section.card h3 {
      margin: 0 0 8px;
    }
    .section h4 {
      margin: 16px 0 4px;
    }
    .texts p {
      margin: 0 0 8px;
      white-space: pre-line;
      overflow-wrap: anywhere;
    }
    .texts.secondary,
    .description,
    .unit,
    .hint {
      color: var(--secondary-text-color);
    }
    .description {
      font-size: 13px;
    }
    .field {
      display: flex;
      flex-direction: column;
      gap: 4px;
      margin: 12px 0;
      min-width: 0;
    }
    .field label.name,
    .field legend {
      font-weight: 600;
      padding: 0;
    }
    .field fieldset {
      margin: 0;
      padding: 0;
      border: 0;
      min-width: 0;
    }
    .row {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    input[type="text"] {
      box-sizing: border-box;
      width: 100%;
      max-width: 14em;
      min-height: 40px;
      padding: 6px 10px;
      font: inherit;
      color: var(--primary-text-color);
      background: var(--card-background-color, transparent);
      border: 1px solid var(--divider-color, #cccccc);
      border-radius: 8px;
    }
    input[aria-invalid="true"] {
      border-color: var(--error-color, #db4437);
      border-width: 2px;
    }
    input:focus-visible,
    button:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 2px;
    }
    .choice,
    .tick {
      display: flex;
      gap: 8px;
      align-items: flex-start;
      min-height: 32px;
    }
    .choice input,
    .tick input {
      flex: none;
      width: 20px;
      height: 20px;
      margin: 2px 0 0;
      accent-color: var(--primary-color, #03a9f4);
    }
    .tick span.name {
      font-weight: 600;
    }
    .error {
      margin: 0;
      color: var(--error-color, #db4437);
      font-weight: 600;
      overflow-wrap: anywhere;
    }
    .error::before {
      content: "⚠ ";
    }
    .note {
      margin: 8px 0 0;
      padding: 8px 12px;
      border-radius: 8px;
      border: 1px solid var(--divider-color, #cccccc);
      overflow-wrap: anywhere;
    }
    .note p {
      margin: 0 0 4px;
    }
    .note ul {
      margin: 4px 0 0;
      padding-inline-start: 20px;
    }
    .note.error {
      border-color: var(--error-color, #db4437);
    }
    .note.warning {
      border-color: var(--warning-color, #ff9800);
    }
    .note.status {
      border-color: var(--success-color, #43a047);
    }
    .unsaved {
      margin: 12px 0 0;
      color: var(--warning-color, #b26a00);
      font-weight: 600;
    }
    .actions {
      display: flex;
      flex-wrap: wrap;
      justify-content: flex-end;
      gap: 8px;
      margin-top: 12px;
    }
    button {
      min-height: 40px;
      padding: 6px 16px;
      font: inherit;
      font-weight: 600;
      cursor: pointer;
      color: var(--primary-color, #03a9f4);
      background: transparent;
      border: 1px solid var(--primary-color, #03a9f4);
      border-radius: 20px;
    }
    button.primary {
      color: var(--text-primary-color, #ffffff);
      background: var(--primary-color, #03a9f4);
    }
    button:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }
    .confirm {
      margin-top: 12px;
      padding: 12px;
      border: 2px solid var(--warning-color, #ff9800);
      border-radius: 8px;
    }
    .confirm h4 {
      margin: 0 0 4px;
    }
    .readonly .value {
      overflow-wrap: anywhere;
    }
    .grey {
      color: var(--secondary-text-color);
    }
    @media (max-width: 600px) {
      button {
        flex: 1 1 auto;
        min-height: 44px;
      }
      input[type="text"] {
        max-width: none;
      }
    }
  `,
];

/** The tab's page "Settings". */
export class SettingsPage extends LitElement {
  static properties = {
    narrow: { attribute: false },
    language: { attribute: false },
    load: { state: true },
    level: { state: true },
    drafts: { state: true },
    errors: { state: true },
    notes: { state: true },
    banner: { state: true },
    confirming: { state: true },
    saving: { state: true },
    reading: { state: true },
    parked: { state: true },
  };

  /** The dashboard on a narrow screen, as it says: a phone. */
  declare narrow: boolean;
  /** The user's language, as the dashboard sets it. An ordinary writable property. */
  declare language: string | undefined;
  declare load: Load;
  /** The level the pages are shown at: a draft until a save stores it. */
  declare level: string;
  declare drafts: Drafts;
  declare errors: Record<string, CardErrors>;
  declare notes: Record<string, Note>;
  /** A notice on top of the page: the settings changed elsewhere, a read that failed. */
  declare banner: Note | undefined;
  /** The page whose restore of the defaults waits for the person's confirmation. */
  declare confirming: string | undefined;
  /** The page being saved; one save at a time. */
  declare saving: string | undefined;
  declare reading: boolean;
  /** What was typed in settings that are hidden now. */
  declare parked: Typed[];

  private current: Hass | undefined;
  private view: SettingsView | undefined;
  /** The drafts as the answer gave them: what "typed" is measured against. */
  private baseline: Drafts = {};
  private started = false;
  private connected = false;
  /** The newest read started; an answer of an older one is dropped. */
  private turn = 0;
  /** Counted up at every disconnection: an answer that arrives after it is dropped. */
  private generation = 0;
  /** The language changed while a read was out: one more read follows it. */
  private again = false;
  private listening = false;
  private readonly onLeave = (event: BeforeUnloadEvent): void => {
    event.preventDefault();
    event.returnValue = "";
  };

  constructor() {
    super();
    this.narrow = false;
    this.language = undefined;
    this.load = "loading";
    this.level = SIMPLE;
    this.drafts = {};
    this.errors = {};
    this.notes = {};
    this.banner = undefined;
    this.confirming = undefined;
    this.saving = undefined;
    this.reading = false;
    this.parked = [];
  }

  /** Home Assistant's state, handed at each change. It reads nothing but the first time (and when the
   * language changes, the texts being the server's): the page asks only when the person does. */
  get hass(): Hass | undefined {
    return this.current;
  }

  set hass(hass: Hass | undefined) {
    const before = this.langNow();
    this.current = hass;
    if (this.langNow() !== before) {
      // A read already out answers in the old language: one more follows it, never dropped.
      if (this.reading) this.again = true;
      else if (this.view !== undefined) void this.reread(this.level);
      this.requestUpdate();
    }
    void this.begin();
  }

  private langNow(): string {
    return languageOf(this.language, this.current);
  }

  connectedCallback(): void {
    super.connectedCallback();
    this.connected = true;
    void this.begin();
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    this.connected = false;
    this.started = false;
    this.generation += 1;
    this.turn += 1;
    this.reading = false;
    this.again = false;
    this.saving = undefined;
    this.listen(false);
  }

  /** Guard the page against closing with changes not saved, only while there are some. */
  private listen(on: boolean): void {
    if (on === this.listening) return;
    this.listening = on;
    if (on) globalThis.addEventListener?.("beforeunload", this.onLeave);
    else globalThis.removeEventListener?.("beforeunload", this.onLeave);
  }

  protected updated(_changed: PropertyValues): void {
    this.listen(this.connected && this.anyChanged());
  }

  // ---------------------------------------------------------------------------------------- reading

  /** The first read, once the page is connected and has Home Assistant's state. */
  private async begin(): Promise<void> {
    if (this.started || !this.connected || this.current === undefined) return;
    this.started = true;
    if (this.view === undefined) await this.reread(undefined);
  }

  private async fetchView(level: string | undefined): Promise<SettingsView> {
    const hass = this.current;
    if (hass === undefined) throw new IncompleteSettings("hass");
    return settingsOf(
      await hass.callWS<unknown>({
        type: COMMAND,
        language: this.langNow(),
        ...(level === undefined ? {} : { level }),
      }),
    );
  }

  /** The typed values now, in the shown settings and parked. */
  private typed(): Typed[] {
    return this.view === undefined ? [...this.parked] : [...typedOf(this.view, this.drafts, this.baseline), ...this.parked];
  }

  private anyChanged(): boolean {
    const view = this.view;
    if (view === undefined) return false;
    return this.parked.length > 0 || view.pages.some((page) => this.changed(page));
  }

  private changed(page: Page): boolean {
    return this.view !== undefined && pageChanged(page, this.drafts, this.baseline, this.level, this.view.stored_level);
  }

  /** Take an answer as the new view, laying `typed` over it. */
  private adopt(view: SettingsView, typed: readonly Typed[]): void {
    const carried = carryOver(view, typed, this.langNow(), this.view?.unit);
    if (carried.lost.length > 0) {
      const t = this.t();
      this.banner = { kind: "warning", text: t("dashboard.settings.lost"), list: carried.lost.map((item) => typedLine(item, t)) };
    }
    this.view = view;
    this.level = view.level;
    this.baseline = carried.baseline;
    this.drafts = carried.drafts;
    this.parked = carried.parked;
    this.load = "ready";
  }

  /** Read the settings again at `level` (the stored one where undefined). What was typed stays unless
   * `keep` is false; the answer to the person's act, never a timer's. Returns whether it was read. */
  private async reread(level: string | undefined, keep = true): Promise<boolean> {
    if (this.reading && this.view !== undefined) return false;
    const generation = this.generation;
    this.turn += 1;
    const turn = this.turn;
    this.reading = true;
    const typed = keep ? this.typed() : [];
    let read = false;
    try {
      const view = await this.fetchView(level);
      if (generation !== this.generation || turn !== this.turn) return false;
      this.adopt(view, typed);
      this.reading = false;
      read = true;
    } catch (error) {
      if (generation !== this.generation || turn !== this.turn) return false;
      this.reading = false;
      this.failedRead(error);
    }
    if (this.again) {
      // The language changed while this read was out: its texts are in the old one, so read once more.
      this.again = false;
      await this.reread(this.view === undefined ? undefined : this.level);
    }
    return read;
  }

  /** A read that failed: the plugin not running or the person not an administrator replaces the page;
   * any other failure leaves what is shown, and says so (or, with nothing yet shown, says the settings
   * cannot be read). */
  private failedRead(error: unknown): void {
    const code = codeOf(error);
    if (typeof code === "string" && NOT_RUNNING_CODES.includes(code)) this.load = "not_running";
    else if (code === UNAUTHORIZED) this.load = "unauthorized";
    else if (this.view === undefined) this.load = "unreadable";
    else this.banner = { kind: "error", text: this.t()("dashboard.settings.reread_failed") };
  }

  private t(): Translate {
    return translate(this.langNow());
  }

  private busy(): boolean {
    return this.reading || this.saving !== undefined;
  }

  private async retry(): Promise<void> {
    this.load = this.view === undefined ? "loading" : this.load;
    await this.reread(this.view === undefined ? undefined : this.level);
  }

  /** The switch of the level: reads the pages at the new level, what was typed staying. */
  private async switchLevel(on: boolean): Promise<void> {
    const target = on ? ADVANCED : SIMPLE;
    if (target === this.level || this.busy()) {
      this.requestUpdate();
      return;
    }
    this.banner = undefined;
    const done = await this.reread(target);
    if (!done) this.requestUpdate(); // the switch goes back to the level that is still shown
  }

  // ---------------------------------------------------------------------------------------- editing

  private edit(page: Page, key: string, value: DraftValue): void {
    this.drafts = { ...this.drafts, [page.id]: { ...(this.drafts[page.id] ?? {}), [key]: value } };
    const errors = this.errors[page.id];
    if (errors !== undefined && key in errors.fields) {
      const fields = { ...errors.fields };
      delete fields[key];
      this.errors = { ...this.errors, [page.id]: { ...errors, fields } };
    }
    if (page.id in this.notes) {
      const notes = { ...this.notes };
      delete notes[page.id];
      this.notes = notes;
    }
  }

  private undo(page: Page): void {
    if (this.busy() || this.view === undefined) return;
    const view = this.view;
    this.drafts = { ...this.drafts, [page.id]: { ...(this.baseline[page.id] ?? {}) } };
    this.errors = without(this.errors, page.id);
    this.notes = without(this.notes, page.id);
    if (this.confirming === page.id) this.confirming = undefined;
    if (fieldsOf(page).some((field) => field.key === LEVEL_KEY) && this.level !== view.stored_level) {
      void this.reread(view.stored_level);
    }
  }

  // ---------------------------------------------------------------------------------------- saving

  /** Save the page whole. A number that cannot be read stops it here, at its field; the restore of the
   * defaults waits for the person's confirmation. */
  private async save(page: Page, confirmed = false): Promise<void> {
    const hass = this.current;
    const view = this.view;
    if (hass === undefined || view === undefined || this.busy()) return;
    const t = this.t();
    const { values, problems } = valuesOf(page, this.drafts[page.id] ?? {}, this.level);
    if (Object.keys(problems).length > 0) {
      const fields = Object.fromEntries(
        Object.entries(problems).map(([key, problem]) => [
          key,
          t(
            problem === "empty"
              ? "dashboard.settings.empty"
              : problem === "ambiguous"
                ? "dashboard.settings.ambiguous"
                : "dashboard.settings.not_a_number",
          ),
        ]),
      );
      this.errors = { ...this.errors, [page.id]: { top: [t("dashboard.settings.page_refused")], fields } };
      this.notes = without(this.notes, page.id);
      this.focusError(page.id);
      return;
    }
    if (values[RESTORE_KEY] === true && !confirmed) {
      this.confirming = page.id;
      void this.updateComplete.then(() => this.cardOf(page.id)?.querySelector<HTMLElement>(".confirm button")?.focus());
      return;
    }
    this.confirming = undefined;
    this.errors = without(this.errors, page.id);
    this.notes = without(this.notes, page.id);
    this.banner = undefined;
    this.saving = page.id;
    const generation = this.generation;
    const offered = offeredOf(page);
    let answer: SaveAnswer;
    try {
      answer = saveAnswerOf(
        await hass.callWS<unknown>({
          type: SAVE_COMMAND,
          language: this.langNow(),
          revision: view.revision,
          level: this.level,
          page: page.id,
          values,
          ...(sendsOffered(page, offered) ? { offered } : {}),
        }),
      );
    } catch (error) {
      if (generation !== this.generation) return;
      this.saving = undefined;
      await this.failedSave(page, error);
      return;
    }
    if (generation !== this.generation) return;
    this.saving = undefined;
    if (answer.saved) await this.saved(page, answer.view);
    else this.refused(page, answer.errors);
  }

  /** The plugin stored the page: its new view replaces what was read, what was typed on the other
   * pages stays. */
  private async saved(page: Page, raw: unknown): Promise<void> {
    // The shown values of this page are replaced by what is stored; its hidden ones stay parked.
    const shown = this.view === undefined ? [] : typedOf(this.view, this.drafts, this.baseline);
    const others = [...shown.filter((item) => item.page !== page.id), ...this.parked];
    const note: Note = { kind: "status", text: this.t()("dashboard.settings.saved") };
    this.banner = undefined;
    let view: SettingsView | undefined;
    try {
      view = settingsOf(raw);
    } catch (error) {
      if (!(error instanceof IncompleteSettings)) throw error;
    }
    if (view !== undefined) this.adopt(view, others);
    this.errors = without(this.errors, page.id);
    this.notes = { ...this.notes, [page.id]: note };
    if (view === undefined) {
      // Stored, but the view that came with it cannot be read: read it again, as the person's own act
      // would. What was typed on the other pages stays; this page shows what is stored.
      this.drafts = { ...this.drafts, [page.id]: { ...(this.baseline[page.id] ?? {}) } };
      await this.reread(this.level);
    }
  }

  /** The plugin stored nothing: each error at its field, the page's own on top. Nothing is marked as
   * saved. */
  private refused(page: Page, errors: Record<string, unknown>): void {
    const t = this.t();
    const keys = new Set(fieldsOf(page).map((field) => field.key));
    const fields: Record<string, string> = {};
    const top: string[] = [t("dashboard.settings.page_refused")];
    for (const [key, text] of Object.entries(errors)) {
      const said = typeof text === "string" && text !== "" ? text : t("dashboard.settings.page_error");
      if (keys.has(key) && key !== BASE_KEY) fields[key] = said;
      else top.push(said);
    }
    this.errors = { ...this.errors, [page.id]: { top, fields } };
    this.notes = without(this.notes, page.id);
    this.focusError(page.id);
  }

  private async failedSave(page: Page, error: unknown): Promise<void> {
    const t = this.t();
    const code = codeOf(error);
    if (code === CHANGED) {
      // Changed elsewhere (or the unit): what was typed was meant for other settings, so every typed
      // value is listed and the answer read again without it.
      const lost = this.typed();
      if (await this.reread(this.level, false)) {
        this.banner = {
          kind: "warning",
          text: t("dashboard.settings.changed"),
          list: lost.length === 0 ? [] : lost.map((item) => typedLine(item, t)),
        };
      } else if (this.load === "ready") {
        this.banner = { kind: "error", text: `${t("dashboard.settings.changed")} ${t("dashboard.settings.reread_failed")}` };
      }
    } else if (code === BAD_PAGE) {
      if (await this.reread(this.level)) this.banner = { kind: "warning", text: t("dashboard.settings.bad_page") };
    } else if (typeof code === "string" && NOT_RUNNING_CODES.includes(code)) {
      this.load = "not_running";
    } else if (code === UNAUTHORIZED) {
      this.notes = { ...this.notes, [page.id]: { kind: "error", text: t("dashboard.settings.unauthorized") } };
    } else {
      this.notes = { ...this.notes, [page.id]: { kind: "error", text: t("dashboard.settings.save_failed") } };
    }
  }

  /** The card of a page, found by comparing, so that no id of the answer is put in a selector. */
  private cardOf(pageId: string): HTMLElement | undefined {
    return [...(this.shadowRoot?.querySelectorAll<HTMLElement>("section.card") ?? [])].find((card) => card.dataset["page"] === pageId);
  }

  /** The first field of a card whose value was refused gets the focus. */
  private focusError(pageId: string): void {
    void this.updateComplete.then(() => this.cardOf(pageId)?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus());
  }

  // ---------------------------------------------------------------------------------------- drawing

  private fieldView(page: Page, pageIndex: number, field: Field, fieldIndex: number, t: Translate): TemplateResult {
    const id = `f${pageIndex}-${fieldIndex}`;
    const error = this.errors[page.id]?.fields[field.key];
    const kind = kindOf(field);
    const described = [field.description.trim() === "" ? "" : `${id}-d`, kind === "number" && unitOf(field) !== "" ? `${id}-u` : "", error === undefined ? "" : `${id}-e`]
      .filter((part) => part !== "")
      .join(" ");
    const blocked = this.busy();
    const description = textBlock(field.description, "texts description", `${id}-d`);
    const problem = error === undefined ? nothing : html`<p class="error" id="${id}-e" role="alert">${error}</p>`;
    const value = this.drafts[page.id]?.[field.key];

    if (field.key === LEVEL_KEY && kind === "choice") {
      // The level: the page's own switch, the plugin's description beneath it.
      return html`<div class="field" data-field=${field.key}>
        <label class="tick"
          ><input
            type="checkbox"
            role="switch"
            id=${id}
            aria-describedby=${described || nothing}
            .checked=${live(this.level === ADVANCED)}
            ?disabled=${blocked}
            @change=${(event: Event) => void this.switchLevel((event.target as HTMLInputElement).checked)}
          /><span class="name">${t("dashboard.settings.advanced")}</span></label
        >
        ${description}
      </div>`;
    }
    switch (kind) {
      case "boolean":
        return html`<div class="field" data-field=${field.key}>
          <label class="tick"
            ><input
              type="checkbox"
              role="switch"
              id=${id}
              aria-describedby=${described || nothing}
              .checked=${live(value === true)}
              ?disabled=${blocked}
              @change=${(event: Event) => this.edit(page, field.key, (event.target as HTMLInputElement).checked)}
            /><span class="name">${field.name}</span></label
          >
          ${description} ${problem}
        </div>`;
      case "number": {
        const unit = unitOf(field);
        return html`<div class="field" data-field=${field.key}>
          <label class="name" for=${id}>${field.name}${field.optional ? html` <span class="hint">(${t("dashboard.settings.optional")})</span>` : nothing}</label>
          <div class="row">
            <input
              type="text"
              id=${id}
              inputmode="decimal"
              autocomplete="off"
              spellcheck="false"
              aria-describedby=${described || nothing}
              aria-invalid=${error === undefined ? "false" : "true"}
              .value=${live(typeof value === "string" ? value : "")}
              ?disabled=${blocked}
              @input=${(event: Event) => this.edit(page, field.key, (event.target as HTMLInputElement).value)}
            />
            ${unit === "" ? nothing : html`<span class="unit" id="${id}-u">${unit}</span>`}
          </div>
          ${description} ${problem}
        </div>`;
      }
      case "choice":
      case "multiple": {
        const multiple = kind === "multiple";
        const chosen = Array.isArray(value) ? (value as readonly string[]) : [];
        return html`<div class="field" data-field=${field.key}>
          <fieldset aria-describedby=${described || nothing}>
            <legend>${field.name}</legend>
            ${choicesOf(field).map((choice, at) => {
              const on = multiple ? chosen.includes(choice.value) : value === choice.value;
              return html`<label class="choice"
                ><input
                  type=${multiple ? "checkbox" : "radio"}
                  name=${id}
                  id="${id}-${at}"
                  .checked=${live(on)}
                  ?disabled=${blocked}
                  @change=${(event: Event) => {
                    const checked = (event.target as HTMLInputElement).checked;
                    if (!multiple) this.edit(page, field.key, choice.value);
                    else {
                      const next = new Set(chosen);
                      if (checked) next.add(choice.value);
                      else next.delete(choice.value);
                      this.edit(page, field.key, choicesOf(field).map((c) => c.value).filter((v) => next.has(v)));
                    }
                  }}
                /><span>${choice.label}</span></label
              >`;
            })}
          </fieldset>
          ${description} ${problem}
        </div>`;
      }
      default:
        // A setting this page cannot draw is shown as it is, and never sent.
        return html`<div class="field readonly" data-field=${field.key}>
          <span class="name">${field.name}</span>
          <span class="value">${typeof field.value === "string" || typeof field.value === "number" || typeof field.value === "boolean" ? String(field.value) : "—"}</span>
          <span class="description">${t("dashboard.settings.read_only")}</span>
          ${description}
        </div>`;
    }
  }

  private noteView(note: Note): TemplateResult {
    return html`<div class="note ${note.kind}" role=${note.kind === "error" ? "alert" : "status"}>
      <p>${note.text}</p>
      ${note.list === undefined || note.list.length === 0 ? nothing : html`<ul>${note.list.map((item) => html`<li>${item}</li>`)}</ul>`}
    </div>`;
  }

  private card(page: Page, pageIndex: number, t: Translate): TemplateResult {
    const errors = this.errors[page.id];
    const note = this.notes[page.id];
    const changed = this.changed(page);
    const saving = this.saving === page.id;
    const heading = `h${pageIndex}`;
    let fieldIndex = 0;
    return html`<section class="card" data-page=${page.id} aria-labelledby=${heading}>
      <h3 id=${heading}>${page.title}</h3>
      ${textBlock(page.description, "texts secondary")}
      ${errors === undefined ? nothing : errors.top.map((text) => html`<p class="error" role="alert">${text}</p>`)}
      ${page.sections.map(
        (section) => html`<div class="section" data-section=${section.id ?? nothing}>
          ${section.name === "" ? nothing : html`<h4>${section.name}</h4>`} ${textBlock(section.description, "texts secondary")}
          ${section.fields.map((field) => this.fieldView(page, pageIndex, field, fieldIndex++, t))}
        </div>`,
      )}
      ${this.confirming === page.id
        ? html`<div class="confirm" role="alertdialog" aria-labelledby="confirm-title" aria-describedby="confirm-text">
            <h4 id="confirm-title">${t("dashboard.settings.restore_title")}</h4>
            <p id="confirm-text">${t("dashboard.settings.restore_text")}</p>
            <div class="actions">
              <button type="button" data-action="restore-cancel" @click=${() => (this.confirming = undefined)}>
                ${t("dashboard.settings.restore_cancel")}
              </button>
              <button type="button" class="primary" data-action="restore-confirm" @click=${() => void this.save(page, true)}>
                ${t("dashboard.settings.restore_confirm")}
              </button>
            </div>
          </div>`
        : nothing}
      ${changed ? html`<p class="unsaved">${t("dashboard.settings.unsaved")}</p>` : nothing}
      ${note === undefined ? nothing : this.noteView(note)}
      ${fieldsOf(page).length === 0
        ? nothing
        : html`<div class="actions">
            <button type="button" data-action="undo" ?disabled=${this.busy() || !changed} @click=${() => this.undo(page)}>
              ${t("dashboard.settings.undo")}
            </button>
            <button
              type="button"
              class="primary"
              data-action="save"
              ?disabled=${this.busy() || this.confirming === page.id}
              @click=${() => void this.save(page)}
            >
              ${saving ? t("dashboard.settings.saving") : t("dashboard.settings.save")}
            </button>
          </div>`}
    </section>`;
  }

  render(): TemplateResult {
    const t = this.t();
    const retry = html`<div class="actions">
      <button type="button" data-action="retry" ?disabled=${this.reading} @click=${() => void this.retry()}>${t("dashboard.settings.retry")}</button>
    </div>`;
    switch (this.load) {
      case "loading":
        return html`<div class="page"><p class="grey">${t("dashboard.loading")}</p></div>`;
      case "not_running":
        return html`<div class="page">${line({ icon: "warning", text: t("dashboard.not_running"), tone: "warning" })}${retry}</div>`;
      case "unauthorized":
        return html`<div class="page">${line({ icon: "warning", text: t("dashboard.settings.unauthorized"), tone: "warning" })}</div>`;
      case "unreadable":
        return html`<div class="page"><p class="grey" role="status">${t("dashboard.settings.unreadable")}</p>${retry}</div>`;
      default:
        break;
    }
    const view = this.view;
    if (view === undefined) return html`<div class="page"></div>`;
    return html`<div class=${this.narrow ? "page narrow" : "page"}>
      ${this.banner === undefined ? nothing : this.noteView(this.banner)}
      ${this.parked.length === 0
        ? nothing
        : this.noteView({ kind: "warning", text: t("dashboard.settings.hidden"), list: this.parked.map((item) => typedLine(item, t)) })}
      ${view.pages.map((page, at) => this.card(page, at, t))}
    </div>`;
  }

  static styles = STYLES;
}

/** The record without one key. */
function without<T>(record: Record<string, T>, key: string): Record<string, T> {
  if (!(key in record)) return record;
  const rest = { ...record };
  delete rest[key];
  return rest;
}

/** Define the page's element once: the module may be imported again by a page that loads it anew. */
export function defineSettings(): void {
  if (!customElements.get(SETTINGS_TAG)) customElements.define(SETTINGS_TAG, SettingsPage);
}
