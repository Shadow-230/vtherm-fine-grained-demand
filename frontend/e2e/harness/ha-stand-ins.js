// STAND-INS for Home Assistant's own elements — for the browser tests only (plan H §8). Not Home
// Assistant's code: each is a few lines written here so that the VTherm Dashboard takes the paths it
// takes in Home Assistant, where these elements exist, instead of its fallbacks for a page without
// them. The dashboard (its SDK's `ensureHaControls`) counts Home Assistant's components as loaded once
// `ha-selector` is defined, and draws each of the others where it is defined. Adapted from Smart
// Boiler's (its own files, copied with the owner's consent) and cut down to what the Overview and a
// thermostat's page draw: the card, the icons, the button, the alert and the spinner are drawn; the
// selector, the switch, the dialog, the expansion panel, the service picker and the data table are
// defined and empty, as the widgets of this plugin use none of them.
//
// Home Assistant's real look is the owner's test session's. Each element defined here carries the
// attribute `data-stand-in` once in the page.

/** The tags defined here. */
export const STAND_INS = [
  "ha-selector",
  "ha-switch",
  "ha-button",
  "ha-icon",
  "ha-alert",
  "ha-card",
  "ha-dialog",
  "ha-expansion-panel",
  "ha-service-picker",
  "ha-data-table",
  "ha-spinner",
  "ha-svg-icon",
  "ha-icon-button",
];

const escape = (text) =>
  String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/** An element with a shadow root, its properties stored and drawn again on change. */
class StandIn extends HTMLElement {
  static props = [];
  static styles = "";

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.values = {};
    this.queued = false;
  }

  connectedCallback() {
    // A property set before the element was defined shadows the accessor: taken over.
    for (const name of this.constructor.props) {
      if (Object.hasOwn(this, name)) {
        const value = this[name];
        delete this[name];
        this[name] = value;
      }
    }
    if (!this.hasAttribute("data-stand-in")) this.setAttribute("data-stand-in", "");
    this.draw();
  }

  attributeChangedCallback() {
    this.later();
  }

  later() {
    if (this.queued) return;
    this.queued = true;
    queueMicrotask(() => {
      this.queued = false;
      if (this.isConnected) this.draw();
    });
  }

  draw() {
    this.shadowRoot.innerHTML = `<style>${this.constructor.styles}</style>${this.html()}`;
  }

  html() {
    return "<slot></slot>";
  }
}

function define(tag, element) {
  for (const name of element.props) {
    Object.defineProperty(element.prototype, name, {
      configurable: true,
      get() {
        return this.values[name];
      },
      set(value) {
        if (this.values[name] === value) return;
        this.values[name] = value;
        this.later();
      },
    });
  }
  if (!customElements.get(tag)) customElements.define(tag, element);
}

/** Home Assistant's card look from its own theme variables. */
class Card extends StandIn {
  static props = ["header"];
  static observedAttributes = ["header"];
  static styles = `
    :host {
      display: block;
      position: relative;
      box-sizing: border-box;
      background: var(--ha-card-background, var(--card-background-color, #fff));
      box-shadow: var(--ha-card-box-shadow, none);
      border-radius: var(--ha-card-border-radius, 12px);
      border-width: var(--ha-card-border-width, 1px);
      border-style: solid;
      border-color: var(--ha-card-border-color, var(--divider-color, #e0e0e0));
      color: var(--primary-text-color);
    }
    .card-header {
      display: block;
      margin: 0;
      padding: 12px 16px 16px;
      font-size: var(--ha-card-header-font-size, 24px);
      font-weight: normal;
      line-height: 32px;
      color: var(--ha-card-header-color, var(--primary-text-color));
    }
  `;

  html() {
    const header = this.header ?? this.getAttribute("header");
    return `${header ? `<h1 class="card-header">${escape(header)}</h1>` : ""}<slot></slot>`;
  }
}

const ICON_STYLES = `
  :host {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    vertical-align: middle;
    width: var(--mdc-icon-size, 24px);
    height: var(--mdc-icon-size, 24px);
    color: inherit;
    fill: currentColor;
    flex: none;
  }
  svg { width: 100%; height: 100%; display: block; }
`;

/** An icon by its name (`mdi:…`): a small glyph, the name as its title. */
class Icon extends StandIn {
  static props = ["icon"];
  static observedAttributes = ["icon"];
  static styles = ICON_STYLES;

  html() {
    const name = this.icon ?? this.getAttribute("icon") ?? "";
    return `<svg viewBox="0 0 24 24" aria-hidden="true"><title>${escape(name)}</title><circle cx="12" cy="12" r="5"></circle></svg>`;
  }
}

/** An icon by its SVG path, drawn as given. */
class SvgIcon extends StandIn {
  static props = ["path"];
  static styles = ICON_STYLES;

  html() {
    return `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${escape(this.path ?? "")}"></path></svg>`;
  }
}

class IconButton extends StandIn {
  static props = ["label", "path", "disabled"];
  static styles = `
    :host { display: inline-block; flex: none; }
    button {
      display: inline-flex; align-items: center; justify-content: center;
      width: var(--mdc-icon-button-size, 48px); height: var(--mdc-icon-button-size, 48px);
      padding: 0; border: 0; border-radius: 50%; background: none; color: inherit; cursor: pointer;
    }
    svg, ::slotted(*) { width: var(--mdc-icon-size, 24px); height: var(--mdc-icon-size, 24px); fill: currentColor; }
  `;

  html() {
    const label = escape(this.label ?? "");
    const icon = this.path ? `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${escape(this.path)}"></path></svg>` : "<slot></slot>";
    return `<button type="button" aria-label="${label}" title="${label}" ${this.disabled ? "disabled" : ""}>${icon}</button>`;
  }
}

class Spinner extends StandIn {
  static observedAttributes = ["size"];
  static styles = `
    :host { display: inline-block; flex: none; }
    .ring {
      box-sizing: border-box; border-radius: 50%;
      border: 3px solid var(--divider-color, #e0e0e0); border-top-color: var(--primary-color, #03a9f4);
    }
  `;

  html() {
    const size = { tiny: 16, small: 20, medium: 48, large: 68 }[this.getAttribute("size") ?? "medium"] ?? 48;
    return `<div class="ring" role="progressbar" style="width: ${size}px; height: ${size}px"></div>`;
  }
}

class Button extends StandIn {
  static props = ["disabled"];
  static observedAttributes = ["appearance", "variant", "size"];
  static styles = `
    :host { display: inline-block; flex: none; }
    button {
      display: inline-flex; align-items: center; justify-content: center; gap: 8px;
      box-sizing: border-box; min-height: 40px; padding: 0 16px; border-radius: 20px;
      border: 1px solid transparent; font: inherit; font-size: 14px; font-weight: 500; cursor: pointer;
      background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff);
    }
    button:disabled { opacity: 0.5; cursor: default; }
  `;

  html() {
    return `<button type="button" part="base" ${this.disabled ? "disabled" : ""}><slot name="start"></slot><slot></slot><slot name="end"></slot></button>`;
  }
}

class Alert extends StandIn {
  static props = ["title"];
  static observedAttributes = ["alert-type", "title"];
  static styles = `
    :host { display: block; }
    .alert {
      display: flex; gap: 8px; align-items: flex-start; padding: 8px 12px; border-radius: 4px;
      background: color-mix(in srgb, var(--color) 12%, transparent); color: var(--primary-text-color);
    }
    .info { --color: var(--info-color, #039be5); }
    .warning { --color: var(--warning-color, #ffa600); }
    .error { --color: var(--error-color, #db4437); }
    .success { --color: var(--success-color, #43a047); }
  `;

  html() {
    const type = this.getAttribute("alert-type") ?? "info";
    const title = this.getAttribute("title") ?? this.title ?? "";
    return `<div class="alert ${escape(type)}" role="${type === "error" ? "alert" : "status"}"><div>${title ? `<div>${escape(title)}</div>` : ""}<slot></slot></div><slot name="action"></slot></div>`;
  }
}

/** Defined and empty: the widgets of this plugin use none of them. */
class Empty extends StandIn {
  static props = ["hass", "name", "selector", "value", "label", "helper", "required", "disabled", "checked", "open", "heading", "expanded", "header", "columns", "data"];
  static styles = ":host { display: block; }";
}

const ELEMENTS = {
  "ha-selector": Empty,
  "ha-switch": Empty,
  "ha-button": Button,
  "ha-icon": Icon,
  "ha-alert": Alert,
  "ha-card": Card,
  "ha-dialog": Empty,
  "ha-expansion-panel": Empty,
  "ha-service-picker": Empty,
  "ha-data-table": Empty,
  "ha-spinner": Spinner,
  "ha-svg-icon": SvgIcon,
  "ha-icon-button": IconButton,
};

/** Defines every stand-in not yet defined; resolves to the tags defined. Call it before the
 * dashboard's module draws anything: it reads once which are defined. */
export function defineStandIns() {
  const defined = [];
  for (const tag of STAND_INS) {
    if (customElements.get(tag)) continue;
    // A class may serve several tags: each tag gets a class of its own.
    define(tag, class extends ELEMENTS[tag] {});
    defined.push(tag);
  }
  return defined;
}
