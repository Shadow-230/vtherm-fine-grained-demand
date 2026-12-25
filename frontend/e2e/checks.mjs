// The layout checks the browser test runs in the page (plan H §8; after Smart Boiler's, its own file,
// copied with the owner's consent and cut down). `layoutProblems` is handed to the browser whole
// (Playwright's `page.evaluate`), so it uses nothing from outside its body; it returns the problems
// found, each a sentence.
//
// What is checked, in the plugin's own parts only (an element named `vtherm-fine-grained-demand-…` and
// everything inside it) — the dashboard's own parts are its author's:
// - there is a widget of the plugin on the page at all, and it is drawn (a size);
// - nothing is wider than its box: no part reaches past the sides of the widget or of the dashboard's
//   box around it, and nothing is cut at its bottom;
// - no text is cut: a box that clips or scrolls what is inside it holds all of it, and no text ends in
//   an ellipsis where it was cut;
// - text stands at least TEXT_INSET_PX inside the box that holds it, on the left and on the right;
// - no raw placeholder ("{n}") and no raw key ("dashboard.house.title") is shown;
// - the page itself is no wider than the screen.

/** The names of the plugin's elements start with this. */
export const OWN_PREFIX = "vtherm-fine-grained-demand-";

/** Text stands at least this far inside the box that holds it (the widgets pad 16 px). */
export const TEXT_INSET_PX = 8;

/** The checks, run in the page. `options`: `{ prefix, inset, expect }` — the start of the plugin's
 * element names, the least inset of text in its box, and the number of widgets expected on the page
 * (`null`: at least one). */
export function layoutProblems(options) {
  const problems = [];
  const TOLERANCE = 1;
  const style = (el) => getComputedStyle(el);
  const text = (el) => (el.textContent ?? "").replace(/\s+/g, " ").trim();
  const deep = (root, found = []) => {
    for (const el of root.querySelectorAll("*")) {
      found.push(el);
      if (el.shadowRoot) deep(el.shadowRoot, found);
    }
    return found;
  };
  const parentOf = (el) => el.assignedSlot ?? el.parentElement ?? el.getRootNode().host ?? null;
  const name = (el) => {
    const cls = typeof el.className === "string" && el.className.trim() ? `.${el.className.trim().split(/\s+/)[0]}` : "";
    const words = text(el);
    return `${el.localName}${cls}${words ? ` "${words.length > 40 ? `${words.slice(0, 40)}…` : words}"` : ""}`;
  };
  const seen = new Set();
  const say = (sentence) => {
    if (seen.has(sentence)) return;
    seen.add(sentence);
    problems.push(sentence);
  };

  const hosts = deep(document).filter((el) => el.localName.startsWith(options.prefix));
  if (hosts.length === 0) return ["no widget of the plugin on the page"];
  if (options.expect !== null && options.expect !== undefined && hosts.length !== options.expect) {
    say(`expected ${options.expect} widget(s) of the plugin on the page, found ${hosts.length}`);
  }

  for (const host of hosts) {
    const hostBox = host.getBoundingClientRect();
    if (hostBox.width <= 1 || hostBox.height <= 1) {
      say(`${host.localName} is not drawn (${Math.round(hostBox.width)} x ${Math.round(hostBox.height)} px)`);
      continue;
    }
    // The dashboard's box around the widget: the nearest card, else the widget's own box.
    let box = host;
    for (let el = parentOf(host); el; el = parentOf(el)) {
      if (el.localName === "ha-card" || el.classList.contains("widget") || el.localName.includes("widget-card")) {
        box = el;
        break;
      }
    }
    const around = box.getBoundingClientRect();
    const parts = host.shadowRoot ? deep(host.shadowRoot) : [];
    for (const el of parts) {
      if (["style", "script", "template", "link", "title"].includes(el.localName)) continue;
      const r = el.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) continue;
      const s = style(el);
      if (s.display === "none" || s.visibility === "hidden") continue;
      const label = `${host.localName}: ${name(el)}`;
      // Nothing wider than its box, nothing cut at its bottom.
      if (r.left < around.left - TOLERANCE) say(`${label} reaches ${Math.round(around.left - r.left)} px past the box's left side`);
      if (r.right > around.right + TOLERANCE) say(`${label} reaches ${Math.round(r.right - around.right)} px past the box's right side`);
      if (r.right > hostBox.right + TOLERANCE) say(`${label} reaches ${Math.round(r.right - hostBox.right)} px past the widget's right side`);
      if (r.bottom > around.bottom + TOLERANCE) say(`${label} reaches ${Math.round(r.bottom - around.bottom)} px past the bottom of the box`);
      // No text cut: a box that clips or scrolls holds all of what is inside it.
      if (el.localName !== "svg" && !el.closest?.("svg")) {
        const clips = (v) => v === "hidden" || v === "clip" || v === "auto" || v === "scroll";
        if (clips(s.overflowX) && el.scrollWidth > el.clientWidth + TOLERANCE) say(`${label} cuts or scrolls ${el.scrollWidth - el.clientWidth} px of its width`);
        if (clips(s.overflowY) && el.scrollHeight > el.clientHeight + TOLERANCE) say(`${label} cuts or scrolls ${el.scrollHeight - el.clientHeight} px of its height`);
        if (s.textOverflow === "ellipsis" && el.scrollWidth > el.clientWidth + TOLERANCE) say(`${label} ends in an ellipsis: its text is cut`);
      }
    }
    // Text stands inside the box, with room on both sides; no raw placeholder, no raw key.
    const walker = document.createTreeWalker(host.shadowRoot ?? host, NodeFilter.SHOW_TEXT);
    const nodes = [];
    for (let node = walker.nextNode(); node; node = walker.nextNode()) nodes.push(node);
    for (const node of nodes) {
      const words = (node.textContent ?? "").replace(/\s+/g, " ").trim();
      if (!words) continue;
      const owner = node.parentElement;
      if (owner && ["style", "script", "title"].includes(owner.localName)) continue;
      if (/\{\w+\}/.test(words)) say(`${host.localName}: a raw placeholder is shown: "${words.slice(0, 60)}"`);
      if (/^(dashboard|entity|issues)\.[a-z_]+\./.test(words)) say(`${host.localName}: a raw key is shown: "${words.slice(0, 60)}"`);
      if (/\b(undefined|NaN|null)\b|\[object/.test(words)) say(`${host.localName}: a raw value is shown: "${words.slice(0, 60)}"`);
      const range = document.createRange();
      range.selectNodeContents(node);
      const r = range.getBoundingClientRect();
      if (r.width <= 0) continue;
      if (r.left < around.left + options.inset - TOLERANCE) say(`${host.localName}: "${words.slice(0, 40)}" stands ${Math.round(r.left - around.left)} px from the box's left side (least ${options.inset})`);
      if (r.right > around.right - options.inset + TOLERANCE) say(`${host.localName}: "${words.slice(0, 40)}" stands ${Math.round(around.right - r.right)} px from the box's right side (least ${options.inset})`);
    }
  }

  const wide = Math.max(document.documentElement.scrollWidth, document.body.scrollWidth);
  if (wide > window.innerWidth + TOLERANCE) say(`the page is ${wide - window.innerWidth} px wider than the screen`);
  return problems;
}
