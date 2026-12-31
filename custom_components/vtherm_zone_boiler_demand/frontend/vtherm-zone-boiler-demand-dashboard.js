// node_modules/@vtherm/dashboard-sdk/dist/types.js
var e = [
	"top_tab",
	"tab_page",
	"global_page",
	"global_widget",
	"general_config",
	"thermostat_config",
	"thermostat_widget"
], t = [
	1,
	2,
	3,
	"full"
], n = [
	1,
	2,
	3
], r = class extends Error {
	issues;
	constructor(e) {
		super(`The plugin definition is not valid:\n${e.map((e) => `  ${e.path}: ${e.message}`).join("\n")}`), this.name = "UiPluginValidationError", this.issues = e;
	}
}, i = [
	"top_tab",
	"tab_page",
	"global_page",
	"general_config",
	"thermostat_config"
], a = [
	"tab_page",
	"global_page",
	"global_widget",
	"general_config",
	"thermostat_config",
	"thermostat_widget"
], o = [
	"first",
	"last",
	"before",
	"after",
	"replace",
	"remove"
], s = [
	"order",
	"priority",
	"position",
	"weight"
];
function c(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function l(e) {
	return typeof e == "string" && e.trim() !== "";
}
function u(e) {
	return typeof e == "string" ? JSON.stringify(e) : String(e);
}
function d(e, t, n) {
	if (!c(e)) return n.push({
		path: t,
		message: "The placement must be an object with one form: first, last, before, after, replace or remove"
	}), !1;
	let r = Object.keys(e), i = r.filter((e) => !o.includes(e));
	for (let e of i) n.push({
		path: `${t}.${e}`,
		message: `Unknown placement form '${e}', expected one of ${o.join(", ")}. A numeric order is not supported`
	});
	let a = r.filter((e) => o.includes(e));
	if (a.length !== 1) return n.push({
		path: t,
		message: `A placement has exactly one form, found ${a.length === 0 ? "none" : a.join(" and ")}`
	}), !1;
	let s = a[0], d = e[s];
	return (s === "first" || s === "last") && d !== !0 ? (n.push({
		path: `${t}.${s}`,
		message: `The value of '${s}' must be true, got ${u(d)}`
	}), !1) : s !== "first" && s !== "last" && !l(d) ? (n.push({
		path: `${t}.${s}`,
		message: `The value of '${s}' must be the identifier of a contribution, got ${u(d)}`
	}), !1) : i.length === 0;
}
function f(e, t, n, r) {
	t in e && !l(e[t]) && r.push({
		path: `${n}.${t}`,
		message: `'${t}' must be a non-empty string, got ${u(e[t])}`
	});
}
function p(e, t, n, r, i) {
	l(e[t]) || r.push({
		path: `${n}.${t}`,
		message: `'${t}' is required: ${i}`
	});
}
var m = ["general_config", "thermostat_config"];
function ee(e, t, n, r) {
	m.includes(e) ? t !== "component" && t !== "dashboard" && r.push({
		path: n,
		message: `'save_actions' must be "component" or "dashboard", got ${u(t)}`
	}) : r.push({
		path: n,
		message: `'save_actions' is only accepted by the contributions of ${m.join(" and ")}`
	});
}
function h(e, t, n, r, i) {
	m.includes(e) ? i !== void 0 && r.push({
		path: `${n}.${t}`,
		message: i
	}) : r.push({
		path: `${n}.${t}`,
		message: `'${t}' is only accepted by the contributions of ${m.join(" and ")}`
	});
}
var g = ["global_widget", "thermostat_widget"], _ = ["columns", "rows"];
function v(e, r, i, a) {
	if (!g.includes(e)) a.push({
		path: i,
		message: `'size' is only accepted by the contributions of ${g.join(" and ")}`
	});
	else if (!c(r)) a.push({
		path: i,
		message: `'size' must be an object with 'columns' and 'rows', got ${u(r)}`
	});
	else {
		for (let e of Object.keys(r).filter((e) => !_.includes(e))) a.push({
			path: `${i}.${e}`,
			message: `Unknown key '${e}' of 'size', expected ${_.join(" or ")}`
		});
		"columns" in r && !t.includes(r.columns) && a.push({
			path: `${i}.columns`,
			message: `'columns' must be 1, 2, 3 or "full", got ${u(r.columns)}`
		}), "rows" in r && !n.includes(r.rows) && a.push({
			path: `${i}.rows`,
			message: `'rows' must be 1, 2 or 3, got ${u(r.rows)}`
		});
	}
}
function y(e, t, n, r, o) {
	if (!c(n)) {
		o.push({
			path: r,
			message: "A contribution must be an object"
		});
		return;
	}
	let m = `${e}.`, g = n.id;
	l(g) ? g.startsWith(m) && g.length !== m.length || o.push({
		path: `${r}.id`,
		message: `The identifier ${u(g)} must start with the identifier of the plugin and a dot, followed by a name (${m}<name>)`
	}) : o.push({
		path: `${r}.id`,
		message: "'id' is required and must be a non-empty string"
	});
	for (let e of s) e in n && o.push({
		path: `${r}.${e}`,
		message: "A numeric order is not supported, declare the position with 'placement'"
	});
	let _ = !1;
	return "placement" in n && (d(n.placement, `${r}.placement`, o), _ = c(n.placement) && "remove" in n.placement), "on_missing" in n && n.on_missing !== "last" && n.on_missing !== "skip" && o.push({
		path: `${r}.on_missing`,
		message: `'on_missing' must be "last" or "skip", got ${u(n.on_missing)}`
	}), "visible" in n && typeof n.visible != "function" && o.push({
		path: `${r}.visible`,
		message: "'visible' must be a function"
	}), _ || (i.includes(t) && p(n, "title", r, o, "the key of the title in the translation catalog of the plugin"), a.includes(t) && p(n, "component", r, o, "the tag name of the custom element"), t === "tab_page" && p(n, "tab", r, o, "the identifier of the top tab where the entry is shown"), t === "top_tab" && "zone" in n && n.zone !== "start" && n.zone !== "end" && o.push({
		path: `${r}.zone`,
		message: `'zone' must be "start" or "end", got ${u(n.zone)}`
	}), "save_actions" in n && ee(t, n.save_actions, `${r}.save_actions`, o), "status" in n && h(t, "status", r, o, typeof n.status == "function" ? void 0 : "'status' must be a function"), "feature" in n && h(t, "feature", r, o, l(n.feature) ? void 0 : "'feature' must be a non-empty string: the key of the value that turns the feature on"), "size" in n && v(t, n.size, `${r}.size`, o), f(n, "icon", r, o), f(n, "group", r, o)), l(g) ? g : void 0;
}
function b(t) {
	let n = [];
	if (!c(t)) return [{
		path: "definition",
		message: "The definition must be an object with an 'id' and 'contributions'"
	}];
	let r = t.id;
	l(r) || n.push({
		path: "id",
		message: "'id' is required and must be a non-empty string"
	});
	let i = t.translations;
	c(i) && c(i.english) || n.push({
		path: "translations",
		message: "'translations' is required and must be made with defineTranslations: a plugin needs at least an English catalog"
	});
	let a = t.contributions;
	if (!c(a)) return n.push({
		path: "contributions",
		message: "'contributions' is required and must be an object with the contributions by hook"
	}), n;
	for (let [t, i] of Object.entries(a)) {
		if (!e.includes(t)) {
			n.push({
				path: `contributions.${t}`,
				message: `Unknown hook '${t}', expected one of ${e.join(", ")}`
			});
			continue;
		}
		if (!Array.isArray(i)) {
			n.push({
				path: `contributions.${t}`,
				message: "The contributions of a hook must be a list"
			});
			continue;
		}
		let a = /* @__PURE__ */ new Map();
		i.forEach((e, i) => {
			let o = `contributions.${t}[${i}]`, s = y(l(r) ? r : "", t, e, o, n);
			if (s !== void 0) {
				let e = a.get(s);
				e === void 0 ? a.set(s, i) : n.push({
					path: `${o}.id`,
					message: `The identifier ${u(s)} is already used by contributions.${t}[${e}]`
				});
			}
		});
	}
	return n;
}
function x(e) {
	let t = b(e);
	if (t.length > 0) throw new r(t);
}
// node_modules/@vtherm/dashboard-sdk/dist/registry.js
var S = class extends Error {
	constructor() {
		super("The Versatile Thermostat dashboard was not found in this page: window.VThermUiPluginRegistry is missing. A plugin module must be loaded by the dashboard."), this.name = "DashboardNotFoundError";
	}
}, te = "VThermUiPluginRegistry";
function ne() {
	let e = globalThis[te];
	if (e === void 0) throw new S();
	return e;
}
function re(e) {
	x(e), ne().register(e);
}
// node_modules/@vtherm/dashboard-sdk/dist/translations.js
function ie(e) {
	return e.trim().toLowerCase().replace(/_/g, "-");
}
function ae(e) {
	let t = ie(e), n = t.split("-")[0] ?? t;
	return [...new Set([
		t,
		n,
		"en"
	].filter((e) => e !== ""))];
}
function oe(e) {
	return typeof e == "function";
}
function se(e) {
	let t = Object.keys(e), n = e.default, r = Object.prototype.toString.call(e) === "[object Module]" && "default" in e, i = t.length === 1 && t[0] === "default" && typeof n == "object" && !!n && typeof n.other != "string";
	return r || i ? n : e;
}
function ce(e, t, n) {
	return e[new Intl.PluralRules(t).select(n)] ?? e.other;
}
function le(e, t = {}) {
	let n = /* @__PURE__ */ new Map([["en", e]]), r = /* @__PURE__ */ new Map();
	for (let [e, i] of Object.entries(t)) oe(i) ? r.set(ie(e), i) : n.set(ie(e), i);
	let i = [], a = /* @__PURE__ */ new Set(), o = "en", s = (e) => {
		let t = `${e.code}|${e.language}|${e.key}|${e.detail ?? ""}`;
		a.has(t) || (a.add(t), i.push(e));
	}, c = (e, t, r = {}) => {
		let i = ae(e);
		for (let a of i) {
			let o = n.get(a)?.[t];
			if (o === void 0) continue;
			a === "en" && i.some((e) => e !== "en" && n.has(e)) && s({
				code: "fallback",
				language: e,
				key: t
			});
			let c;
			if (typeof o == "string") c = o;
			else {
				let n = r.count;
				typeof n != "number" && s({
					code: "missing_param",
					language: e,
					key: t,
					detail: "count"
				}), c = ce(o, a, typeof n == "number" ? n : NaN);
			}
			return c.replace(/\{(\w+)\}/g, (n, i) => {
				let a = r[i];
				return a === void 0 ? (s({
					code: "missing_param",
					language: e,
					key: t,
					detail: i
				}), n) : String(a);
			});
		}
		return s({
			code: "missing_key",
			language: e,
			key: t
		}), t;
	};
	return {
		english: e,
		catalogs: t,
		t: (e, t) => c(o, e, t),
		get language() {
			return o;
		},
		async setLanguage(e) {
			o = e, await Promise.all(ae(e).filter((e) => r.has(e) && !n.has(e)).map(async (e) => {
				try {
					let t = await r.get(e)();
					n.set(e, se(t));
				} catch (t) {
					r.delete(e), s({
						code: "load_failed",
						language: e,
						key: "",
						detail: t instanceof Error ? t.message : String(t)
					});
				}
			}));
		},
		resolve: c,
		get warnings() {
			return i;
		}
	};
}
// node_modules/@vtherm/dashboard-sdk/dist/entities.js
var ue = "versatile_thermostat", de = Object.freeze({
	deviceId: void 0,
	entities: Object.freeze([]),
	climate: void 0,
	byKey: Object.freeze({})
});
function fe(e, t) {
	let n = e.devices, r = e.entities;
	if (n === void 0 || r === void 0 || typeof t != "string" || t === "") return de;
	let i = Object.values(n).find((e) => (e.identifiers ?? []).some((e) => e[0] === "versatile_thermostat" && e[1] === t));
	if (i === void 0) return de;
	let a = [], o = {}, s;
	for (let e of Object.values(r)) {
		if (e.device_id !== i.id) continue;
		let t = e.entity_id.slice(0, Math.max(0, e.entity_id.indexOf("."))), n = typeof e.translation_key == "string" && e.translation_key !== "" ? e.translation_key : void 0;
		a.push({
			entityId: e.entity_id,
			domain: t,
			translationKey: n,
			platform: e.platform
		}), n !== void 0 && !(n in o) && (o[n] = e.entity_id), t === "climate" && s === void 0 && (s = e.entity_id);
	}
	return {
		deviceId: i.id,
		entities: a,
		climate: s,
		byKey: o
	};
}
// node_modules/@lit/reactive-element/css-tag.js
var pe = globalThis, me = pe.ShadowRoot && (pe.ShadyCSS === void 0 || pe.ShadyCSS.nativeShadow) && "adoptedStyleSheets" in Document.prototype && "replace" in CSSStyleSheet.prototype, he = Symbol(), ge = /* @__PURE__ */ new WeakMap(), _e = class {
	constructor(e, t, n) {
		if (this._$cssResult$ = !0, n !== he) throw Error("CSSResult is not constructable. Use `unsafeCSS` or `css` instead.");
		this.cssText = e, this.t = t;
	}
	get styleSheet() {
		let e = this.o, t = this.t;
		if (me && e === void 0) {
			let n = t !== void 0 && t.length === 1;
			n && (e = ge.get(t)), e === void 0 && ((this.o = e = new CSSStyleSheet()).replaceSync(this.cssText), n && ge.set(t, e));
		}
		return e;
	}
	toString() {
		return this.cssText;
	}
}, ve = (e) => new _e(typeof e == "string" ? e : e + "", void 0, he), C = (e, ...t) => new _e(e.length === 1 ? e[0] : t.reduce((t, n, r) => t + ((e) => {
	if (!0 === e._$cssResult$) return e.cssText;
	if (typeof e == "number") return e;
	throw Error("Value passed to 'css' function must be a 'css' function result: " + e + ". Use 'unsafeCSS' to pass non-literal values, but take care to ensure page security.");
})(n) + e[r + 1], e[0]), e, he), ye = (e, t) => {
	if (me) e.adoptedStyleSheets = t.map((e) => e instanceof CSSStyleSheet ? e : e.styleSheet);
	else for (let n of t) {
		let t = document.createElement("style"), r = pe.litNonce;
		r !== void 0 && t.setAttribute("nonce", r), t.textContent = n.cssText, e.appendChild(t);
	}
}, be = me ? (e) => e : (e) => e instanceof CSSStyleSheet ? ((e) => {
	let t = "";
	for (let n of e.cssRules) t += n.cssText;
	return ve(t);
})(e) : e, { is: xe, defineProperty: Se, getOwnPropertyDescriptor: Ce, getOwnPropertyNames: we, getOwnPropertySymbols: Te, getPrototypeOf: Ee } = Object, De = globalThis, Oe = De.trustedTypes, ke = Oe ? Oe.emptyScript : "", Ae = De.reactiveElementPolyfillSupport, je = (e, t) => e, Me = {
	toAttribute(e, t) {
		switch (t) {
			case Boolean:
				e = e ? ke : null;
				break;
			case Object:
			case Array: e = e == null ? e : JSON.stringify(e);
		}
		return e;
	},
	fromAttribute(e, t) {
		let n = e;
		switch (t) {
			case Boolean:
				n = e !== null;
				break;
			case Number:
				n = e === null ? null : Number(e);
				break;
			case Object:
			case Array: try {
				n = JSON.parse(e);
			} catch {
				n = null;
			}
		}
		return n;
	}
}, Ne = (e, t) => !xe(e, t), Pe = {
	attribute: !0,
	type: String,
	converter: Me,
	reflect: !1,
	useDefault: !1,
	hasChanged: Ne
};
Symbol.metadata ??= Symbol("metadata"), De.litPropertyMetadata ??= /* @__PURE__ */ new WeakMap();
var w = class extends HTMLElement {
	static addInitializer(e) {
		this._$Ei(), (this.l ??= []).push(e);
	}
	static get observedAttributes() {
		return this.finalize(), this._$Eh && [...this._$Eh.keys()];
	}
	static createProperty(e, t = Pe) {
		if (t.state && (t.attribute = !1), this._$Ei(), this.prototype.hasOwnProperty(e) && ((t = Object.create(t)).wrapped = !0), this.elementProperties.set(e, t), !t.noAccessor) {
			let n = Symbol(), r = this.getPropertyDescriptor(e, n, t);
			r !== void 0 && Se(this.prototype, e, r);
		}
	}
	static getPropertyDescriptor(e, t, n) {
		let { get: r, set: i } = Ce(this.prototype, e) ?? {
			get() {
				return this[t];
			},
			set(e) {
				this[t] = e;
			}
		};
		return {
			get: r,
			set(t) {
				let a = r?.call(this);
				i?.call(this, t), this.requestUpdate(e, a, n);
			},
			configurable: !0,
			enumerable: !0
		};
	}
	static getPropertyOptions(e) {
		return this.elementProperties.get(e) ?? Pe;
	}
	static _$Ei() {
		if (this.hasOwnProperty(je("elementProperties"))) return;
		let e = Ee(this);
		e.finalize(), e.l !== void 0 && (this.l = [...e.l]), this.elementProperties = new Map(e.elementProperties);
	}
	static finalize() {
		if (this.hasOwnProperty(je("finalized"))) return;
		if (this.finalized = !0, this._$Ei(), this.hasOwnProperty(je("properties"))) {
			let e = this.properties, t = [...we(e), ...Te(e)];
			for (let n of t) this.createProperty(n, e[n]);
		}
		let e = this[Symbol.metadata];
		if (e !== null) {
			let t = litPropertyMetadata.get(e);
			if (t !== void 0) for (let [e, n] of t) this.elementProperties.set(e, n);
		}
		this._$Eh = /* @__PURE__ */ new Map();
		for (let [e, t] of this.elementProperties) {
			let n = this._$Eu(e, t);
			n !== void 0 && this._$Eh.set(n, e);
		}
		this.elementStyles = this.finalizeStyles(this.styles);
	}
	static finalizeStyles(e) {
		let t = [];
		if (Array.isArray(e)) {
			let n = new Set(e.flat(1 / 0).reverse());
			for (let e of n) t.unshift(be(e));
		} else e !== void 0 && t.push(be(e));
		return t;
	}
	static _$Eu(e, t) {
		let n = t.attribute;
		return !1 === n ? void 0 : typeof n == "string" ? n : typeof e == "string" ? e.toLowerCase() : void 0;
	}
	constructor() {
		super(), this._$Ep = void 0, this.isUpdatePending = !1, this.hasUpdated = !1, this._$Em = null, this._$Ev();
	}
	_$Ev() {
		this._$ES = new Promise((e) => this.enableUpdating = e), this._$AL = /* @__PURE__ */ new Map(), this._$E_(), this.requestUpdate(), this.constructor.l?.forEach((e) => e(this));
	}
	addController(e) {
		(this._$EO ??= /* @__PURE__ */ new Set()).add(e), this.renderRoot !== void 0 && this.isConnected && e.hostConnected?.();
	}
	removeController(e) {
		this._$EO?.delete(e);
	}
	_$E_() {
		let e = /* @__PURE__ */ new Map(), t = this.constructor.elementProperties;
		for (let n of t.keys()) this.hasOwnProperty(n) && (e.set(n, this[n]), delete this[n]);
		e.size > 0 && (this._$Ep = e);
	}
	createRenderRoot() {
		let e = this.shadowRoot ?? this.attachShadow(this.constructor.shadowRootOptions);
		return ye(e, this.constructor.elementStyles), e;
	}
	connectedCallback() {
		this.renderRoot ??= this.createRenderRoot(), this.enableUpdating(!0), this._$EO?.forEach((e) => e.hostConnected?.());
	}
	enableUpdating(e) {}
	disconnectedCallback() {
		this._$EO?.forEach((e) => e.hostDisconnected?.());
	}
	attributeChangedCallback(e, t, n) {
		this._$AK(e, n);
	}
	_$ET(e, t) {
		let n = this.constructor.elementProperties.get(e), r = this.constructor._$Eu(e, n);
		if (r !== void 0 && !0 === n.reflect) {
			let i = (n.converter?.toAttribute === void 0 ? Me : n.converter).toAttribute(t, n.type);
			this._$Em = e, i == null ? this.removeAttribute(r) : this.setAttribute(r, i), this._$Em = null;
		}
	}
	_$AK(e, t) {
		let n = this.constructor, r = n._$Eh.get(e);
		if (r !== void 0 && this._$Em !== r) {
			let e = n.getPropertyOptions(r), i = typeof e.converter == "function" ? { fromAttribute: e.converter } : e.converter?.fromAttribute === void 0 ? Me : e.converter;
			this._$Em = r;
			let a = i.fromAttribute(t, e.type);
			this[r] = a ?? this._$Ej?.get(r) ?? a, this._$Em = null;
		}
	}
	requestUpdate(e, t, n, r = !1, i) {
		if (e !== void 0) {
			let a = this.constructor;
			if (!1 === r && (i = this[e]), n ??= a.getPropertyOptions(e), !((n.hasChanged ?? Ne)(i, t) || n.useDefault && n.reflect && i === this._$Ej?.get(e) && !this.hasAttribute(a._$Eu(e, n)))) return;
			this.C(e, t, n);
		}
		!1 === this.isUpdatePending && (this._$ES = this._$EP());
	}
	C(e, t, { useDefault: n, reflect: r, wrapped: i }, a) {
		n && !(this._$Ej ??= /* @__PURE__ */ new Map()).has(e) && (this._$Ej.set(e, a ?? t ?? this[e]), !0 !== i || a !== void 0) || (this._$AL.has(e) || (this.hasUpdated || n || (t = void 0), this._$AL.set(e, t)), !0 === r && this._$Em !== e && (this._$Eq ??= /* @__PURE__ */ new Set()).add(e));
	}
	async _$EP() {
		this.isUpdatePending = !0;
		try {
			await this._$ES;
		} catch (e) {
			Promise.reject(e);
		}
		let e = this.scheduleUpdate();
		return e != null && await e, !this.isUpdatePending;
	}
	scheduleUpdate() {
		return this.performUpdate();
	}
	performUpdate() {
		if (!this.isUpdatePending) return;
		if (!this.hasUpdated) {
			if (this.renderRoot ??= this.createRenderRoot(), this._$Ep) {
				for (let [e, t] of this._$Ep) this[e] = t;
				this._$Ep = void 0;
			}
			let e = this.constructor.elementProperties;
			if (e.size > 0) for (let [t, n] of e) {
				let { wrapped: e } = n, r = this[t];
				!0 !== e || this._$AL.has(t) || r === void 0 || this.C(t, void 0, n, r);
			}
		}
		let e = !1, t = this._$AL;
		try {
			e = this.shouldUpdate(t), e ? (this.willUpdate(t), this._$EO?.forEach((e) => e.hostUpdate?.()), this.update(t)) : this._$EM();
		} catch (t) {
			throw e = !1, this._$EM(), t;
		}
		e && this._$AE(t);
	}
	willUpdate(e) {}
	_$AE(e) {
		this._$EO?.forEach((e) => e.hostUpdated?.()), this.hasUpdated || (this.hasUpdated = !0, this.firstUpdated(e)), this.updated(e);
	}
	_$EM() {
		this._$AL = /* @__PURE__ */ new Map(), this.isUpdatePending = !1;
	}
	get updateComplete() {
		return this.getUpdateComplete();
	}
	getUpdateComplete() {
		return this._$ES;
	}
	shouldUpdate(e) {
		return !0;
	}
	update(e) {
		this._$Eq &&= this._$Eq.forEach((e) => this._$ET(e, this[e])), this._$EM();
	}
	updated(e) {}
	firstUpdated(e) {}
};
w.elementStyles = [], w.shadowRootOptions = { mode: "open" }, w[je("elementProperties")] = /* @__PURE__ */ new Map(), w[je("finalized")] = /* @__PURE__ */ new Map(), Ae?.({ ReactiveElement: w }), (De.reactiveElementVersions ??= []).push("2.1.2");
// node_modules/lit-html/lit-html.js
var Fe = globalThis, Ie = (e) => e, Le = Fe.trustedTypes, Re = Le ? Le.createPolicy("lit-html", { createHTML: (e) => e }) : void 0, ze = "$lit$", T = `lit$${Math.random().toFixed(9).slice(2)}$`, Be = "?" + T, Ve = `<${Be}>`, E = document, He = () => E.createComment(""), Ue = (e) => e === null || typeof e != "object" && typeof e != "function", We = Array.isArray, Ge = (e) => We(e) || typeof e?.[Symbol.iterator] == "function", Ke = "[ 	\n\f\r]", qe = /<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g, Je = /-->/g, Ye = />/g, D = RegExp(`>|${Ke}(?:([^\\s"'>=/]+)(${Ke}*=${Ke}*(?:[^ \t\n\f\r"'\`<>=]|("|')|))|$)`, "g"), Xe = /'/g, Ze = /"/g, Qe = /^(?:script|style|textarea|title)$/i, $e = (e) => (t, ...n) => ({
	_$litType$: e,
	strings: t,
	values: n
}), O = $e(1), k = $e(2), A = Symbol.for("lit-noChange"), j = Symbol.for("lit-nothing"), et = /* @__PURE__ */ new WeakMap(), M = E.createTreeWalker(E, 129);
function tt(e, t) {
	if (!We(e) || !e.hasOwnProperty("raw")) throw Error("invalid template strings array");
	return Re === void 0 ? t : Re.createHTML(t);
}
var nt = (e, t) => {
	let n = e.length - 1, r = [], i, a = t === 2 ? "<svg>" : t === 3 ? "<math>" : "", o = qe;
	for (let t = 0; t < n; t++) {
		let n = e[t], s, c, l = -1, u = 0;
		for (; u < n.length && (o.lastIndex = u, c = o.exec(n), c !== null);) u = o.lastIndex, o === qe ? c[1] === "!--" ? o = Je : c[1] === void 0 ? c[2] === void 0 ? c[3] !== void 0 && (o = D) : (Qe.test(c[2]) && (i = RegExp("</" + c[2], "g")), o = D) : o = Ye : o === D ? c[0] === ">" ? (o = i ?? qe, l = -1) : c[1] === void 0 ? l = -2 : (l = o.lastIndex - c[2].length, s = c[1], o = c[3] === void 0 ? D : c[3] === "\"" ? Ze : Xe) : o === Ze || o === Xe ? o = D : o === Je || o === Ye ? o = qe : (o = D, i = void 0);
		let d = o === D && e[t + 1].startsWith("/>") ? " " : "";
		a += o === qe ? n + Ve : l >= 0 ? (r.push(s), n.slice(0, l) + ze + n.slice(l) + T + d) : n + T + (l === -2 ? t : d);
	}
	return [tt(e, a + (e[n] || "<?>") + (t === 2 ? "</svg>" : t === 3 ? "</math>" : "")), r];
}, rt = class e {
	constructor({ strings: t, _$litType$: n }, r) {
		let i;
		this.parts = [];
		let a = 0, o = 0, s = t.length - 1, c = this.parts, [l, u] = nt(t, n);
		if (this.el = e.createElement(l, r), M.currentNode = this.el.content, n === 2 || n === 3) {
			let e = this.el.content.firstChild;
			e.replaceWith(...e.childNodes);
		}
		for (; (i = M.nextNode()) !== null && c.length < s;) {
			if (i.nodeType === 1) {
				if (i.hasAttributes()) for (let e of i.getAttributeNames()) if (e.endsWith(ze)) {
					let t = u[o++], n = i.getAttribute(e).split(T), r = /([.?@])?(.*)/.exec(t);
					c.push({
						type: 1,
						index: a,
						name: r[2],
						strings: n,
						ctor: r[1] === "." ? st : r[1] === "?" ? ct : r[1] === "@" ? lt : ot
					}), i.removeAttribute(e);
				} else e.startsWith(T) && (c.push({
					type: 6,
					index: a
				}), i.removeAttribute(e));
				if (Qe.test(i.tagName)) {
					let e = i.textContent.split(T), t = e.length - 1;
					if (t > 0) {
						i.textContent = Le ? Le.emptyScript : "";
						for (let n = 0; n < t; n++) i.append(e[n], He()), M.nextNode(), c.push({
							type: 2,
							index: ++a
						});
						i.append(e[t], He());
					}
				}
			} else if (i.nodeType === 8) {
				if (i.data === Be) c.push({
					type: 2,
					index: a
				});
				else {
					let e = -1;
					for (; (e = i.data.indexOf(T, e + 1)) !== -1;) c.push({
						type: 7,
						index: a
					}), e += T.length - 1;
				}
			}
			a++;
		}
	}
	static createElement(e, t) {
		let n = E.createElement("template");
		return n.innerHTML = e, n;
	}
};
function N(e, t, n = e, r) {
	if (t === A) return t;
	let i = r === void 0 ? n._$Cl : n._$Co?.[r], a = Ue(t) ? void 0 : t._$litDirective$;
	return i?.constructor !== a && (i?._$AO?.(!1), a === void 0 ? i = void 0 : (i = new a(e), i._$AT(e, n, r)), r === void 0 ? n._$Cl = i : (n._$Co ??= [])[r] = i), i !== void 0 && (t = N(e, i._$AS(e, t.values), i, r)), t;
}
var it = class {
	constructor(e, t) {
		this._$AV = [], this._$AN = void 0, this._$AD = e, this._$AM = t;
	}
	get parentNode() {
		return this._$AM.parentNode;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	u(e) {
		let { el: { content: t }, parts: n } = this._$AD, r = (e?.creationScope ?? E).importNode(t, !0);
		M.currentNode = r;
		let i = M.nextNode(), a = 0, o = 0, s = n[0];
		for (; s !== void 0;) {
			if (a === s.index) {
				let t;
				s.type === 2 ? t = new at(i, i.nextSibling, this, e) : s.type === 1 ? t = new s.ctor(i, s.name, s.strings, this, e) : s.type === 6 && (t = new ut(i, this, e)), this._$AV.push(t), s = n[++o];
			}
			a !== s?.index && (i = M.nextNode(), a++);
		}
		return M.currentNode = E, r;
	}
	p(e) {
		let t = 0;
		for (let n of this._$AV) n !== void 0 && (n.strings === void 0 ? n._$AI(e[t]) : (n._$AI(e, n, t), t += n.strings.length - 2)), t++;
	}
}, at = class e {
	get _$AU() {
		return this._$AM?._$AU ?? this._$Cv;
	}
	constructor(e, t, n, r) {
		this.type = 2, this._$AH = j, this._$AN = void 0, this._$AA = e, this._$AB = t, this._$AM = n, this.options = r, this._$Cv = r?.isConnected ?? !0;
	}
	get parentNode() {
		let e = this._$AA.parentNode, t = this._$AM;
		return t !== void 0 && e?.nodeType === 11 && (e = t.parentNode), e;
	}
	get startNode() {
		return this._$AA;
	}
	get endNode() {
		return this._$AB;
	}
	_$AI(e, t = this) {
		e = N(this, e, t), Ue(e) ? e === j || e == null || e === "" ? (this._$AH !== j && this._$AR(), this._$AH = j) : e !== this._$AH && e !== A && this._(e) : e._$litType$ === void 0 ? e.nodeType === void 0 ? Ge(e) ? this.k(e) : this._(e) : this.T(e) : this.$(e);
	}
	O(e) {
		return this._$AA.parentNode.insertBefore(e, this._$AB);
	}
	T(e) {
		this._$AH !== e && (this._$AR(), this._$AH = this.O(e));
	}
	_(e) {
		this._$AH !== j && Ue(this._$AH) ? this._$AA.nextSibling.data = e : this.T(E.createTextNode(e)), this._$AH = e;
	}
	$(e) {
		let { values: t, _$litType$: n } = e, r = typeof n == "number" ? this._$AC(e) : (n.el === void 0 && (n.el = rt.createElement(tt(n.h, n.h[0]), this.options)), n);
		if (this._$AH?._$AD === r) this._$AH.p(t);
		else {
			let e = new it(r, this), n = e.u(this.options);
			e.p(t), this.T(n), this._$AH = e;
		}
	}
	_$AC(e) {
		let t = et.get(e.strings);
		return t === void 0 && et.set(e.strings, t = new rt(e)), t;
	}
	k(t) {
		We(this._$AH) || (this._$AH = [], this._$AR());
		let n = this._$AH, r, i = 0;
		for (let a of t) i === n.length ? n.push(r = new e(this.O(He()), this.O(He()), this, this.options)) : r = n[i], r._$AI(a), i++;
		i < n.length && (this._$AR(r && r._$AB.nextSibling, i), n.length = i);
	}
	_$AR(e = this._$AA.nextSibling, t) {
		for (this._$AP?.(!1, !0, t); e !== this._$AB;) {
			let t = Ie(e).nextSibling;
			Ie(e).remove(), e = t;
		}
	}
	setConnected(e) {
		this._$AM === void 0 && (this._$Cv = e, this._$AP?.(e));
	}
}, ot = class {
	get tagName() {
		return this.element.tagName;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	constructor(e, t, n, r, i) {
		this.type = 1, this._$AH = j, this._$AN = void 0, this.element = e, this.name = t, this._$AM = r, this.options = i, n.length > 2 || n[0] !== "" || n[1] !== "" ? (this._$AH = Array(n.length - 1).fill(/* @__PURE__ */ new String()), this.strings = n) : this._$AH = j;
	}
	_$AI(e, t = this, n, r) {
		let i = this.strings, a = !1;
		if (i === void 0) e = N(this, e, t, 0), a = !Ue(e) || e !== this._$AH && e !== A, a && (this._$AH = e);
		else {
			let r = e, o, s;
			for (e = i[0], o = 0; o < i.length - 1; o++) s = N(this, r[n + o], t, o), s === A && (s = this._$AH[o]), a ||= !Ue(s) || s !== this._$AH[o], s === j ? e = j : e !== j && (e += (s ?? "") + i[o + 1]), this._$AH[o] = s;
		}
		a && !r && this.j(e);
	}
	j(e) {
		e === j ? this.element.removeAttribute(this.name) : this.element.setAttribute(this.name, e ?? "");
	}
}, st = class extends ot {
	constructor() {
		super(...arguments), this.type = 3;
	}
	j(e) {
		this.element[this.name] = e === j ? void 0 : e;
	}
}, ct = class extends ot {
	constructor() {
		super(...arguments), this.type = 4;
	}
	j(e) {
		this.element.toggleAttribute(this.name, !!e && e !== j);
	}
}, lt = class extends ot {
	constructor(e, t, n, r, i) {
		super(e, t, n, r, i), this.type = 5;
	}
	_$AI(e, t = this) {
		if ((e = N(this, e, t, 0) ?? j) === A) return;
		let n = this._$AH, r = e === j && n !== j || e.capture !== n.capture || e.once !== n.once || e.passive !== n.passive, i = e !== j && (n === j || r);
		r && this.element.removeEventListener(this.name, this, n), i && this.element.addEventListener(this.name, this, e), this._$AH = e;
	}
	handleEvent(e) {
		typeof this._$AH == "function" ? this._$AH.call(this.options?.host ?? this.element, e) : this._$AH.handleEvent(e);
	}
}, ut = class {
	constructor(e, t, n) {
		this.element = e, this.type = 6, this._$AN = void 0, this._$AM = t, this.options = n;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	_$AI(e) {
		N(this, e);
	}
}, dt = {
	M: ze,
	P: T,
	A: Be,
	C: 1,
	L: nt,
	R: it,
	D: Ge,
	V: N,
	I: at,
	H: ot,
	N: ct,
	U: lt,
	B: st,
	F: ut
}, ft = Fe.litHtmlPolyfillSupport;
ft?.(rt, at), (Fe.litHtmlVersions ??= []).push("3.3.3");
var pt = (e, t, n) => {
	let r = n?.renderBefore ?? t, i = r._$litPart$;
	if (i === void 0) {
		let e = n?.renderBefore ?? null;
		r._$litPart$ = i = new at(t.insertBefore(He(), e), e, void 0, n ?? {});
	}
	return i._$AI(e), i;
}, mt = globalThis, P = class extends w {
	constructor() {
		super(...arguments), this.renderOptions = { host: this }, this._$Do = void 0;
	}
	createRenderRoot() {
		let e = super.createRenderRoot();
		return this.renderOptions.renderBefore ??= e.firstChild, e;
	}
	update(e) {
		let t = this.render();
		this.hasUpdated || (this.renderOptions.isConnected = this.isConnected), super.update(e), this._$Do = pt(t, this.renderRoot, this.renderOptions);
	}
	connectedCallback() {
		super.connectedCallback(), this._$Do?.setConnected(!0);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._$Do?.setConnected(!1);
	}
	render() {
		return A;
	}
};
P._$litElement$ = !0, P.finalized = !0, mt.litElementHydrateSupport?.({ LitElement: P });
var ht = mt.litElementPolyfillSupport;
ht?.({ LitElement: P }), (mt.litElementVersions ??= []).push("4.2.2");
// src/boiler.ts
function gt() {
	return {
		present: !1,
		state: "unknown",
		notReady: !1,
		startsIn: null,
		count: null,
		countThreshold: null,
		power: null,
		powerThreshold: null,
		powerUnit: "",
		callers: null
	};
}
function F(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function _t(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function vt(e) {
	let t = e?.state;
	if (typeof t != "string" || t.trim() === "") return null;
	let n = Number(t);
	return Number.isFinite(n) ? n : null;
}
function yt(e, t) {
	if (t === void 0) return;
	let n = e[t];
	return F(n) && typeof n.state == "string" ? n : void 0;
}
function bt(e, t) {
	let n = gt(), r = F(e.states) ? e.states : {}, i = fe({
		devices: F(e.devices) ? e.devices : void 0,
		entities: F(e.entities) ? e.entities : void 0
	}, t), a = yt(r, i.byKey.central_boiler_state);
	if (a !== void 0) {
		n.present = !0, (a.state === "on" || a.state === "off") && (n.state = a.state);
		let e = F(a.attributes) ? a.attributes : {};
		n.notReady = e.is_central_boiler_ready === !1;
		let t = F(e.central_boiler_manager) ? e.central_boiler_manager : {};
		t.activation_scheduled === !0 && (n.startsIn = _t(t.delayed_activation_sec)), n.countThreshold = _t(t.nb_active_device_for_boiler_threshold), n.powerThreshold = _t(t.total_power_active_for_boiler_threshold);
	}
	n.count = vt(yt(r, i.byKey.nb_device_active_boiler));
	let o = yt(r, i.byKey.total_power_active_boiler);
	n.power = vt(o);
	let s = F(o?.attributes) ? o.attributes.unit_of_measurement : void 0;
	return n.powerUnit = typeof s == "string" ? s : "", n;
}
var xt = new Intl.Collator("en");
function St(e) {
	if (!F(e.states)) return null;
	let t = [], n = !1;
	for (let [r, i] of Object.entries(e.states)) {
		if (!r.startsWith("climate.") || !F(i) || !F(i.attributes)) continue;
		let e = i.attributes.configuration;
		if (!F(e) || typeof e.is_used_by_central_boiler != "boolean" || (n = !0, e.is_used_by_central_boiler !== !0)) continue;
		let a = i.attributes.specific_states;
		if (!F(a) || a.is_sleeping === !0) continue;
		let o = a.is_calling_for_boiler;
		if (typeof o == "boolean" ? !o : a.is_device_active !== !0) continue;
		let s = i.attributes.friendly_name;
		t.push(typeof s == "string" && s.trim() !== "" ? s : r);
	}
	return n ? t.sort((e, t) => xt.compare(e, t) || (e < t ? -1 : +(e > t))) : null;
}
function Ct(e, t) {
	if (!F(e) || !F(t) || typeof t.entryId != "string" || t.entryId === "") return gt();
	let n;
	try {
		n = bt(e, t.entryId);
	} catch {
		n = gt();
	}
	try {
		n.callers = St(e);
	} catch {
		n.callers = null;
	}
	return n;
}
// src/answer.ts
var wt = [
	"heat",
	"idle",
	"defer"
], Tt = [
	"none",
	"asks",
	"skipped"
], I = class extends Error {
	constructor(e) {
		super(`The answer has no usable ${e}`), this.part = e, this.name = "IncompleteAnswer";
	}
};
function Et(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function L(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function Dt(e) {
	return typeof e == "string" ? e : null;
}
function Ot(e, t) {
	if (!(t in e)) throw new I(t);
	return e[t];
}
function kt(e) {
	if (!Et(e)) throw new I("zones");
	let t = e.id, n = e.title;
	if (typeof t != "string" || typeof n != "string") throw new I("zones");
	let r = typeof e.state == "string" && Tt.includes(e.state) ? e.state : null;
	return {
		id: t,
		title: n.trim() === "" ? t : n,
		state: r,
		role: Dt(e.role),
		way: e.way === "temperature" || e.way === "percent" ? e.way : null,
		blocked: Dt(e.blocked),
		problem: Dt(e.problem),
		may_call: e.may_call !== !1,
		member: e.member === "caller" || e.member === "joined" ? e.member : null,
		demand: L(e.demand),
		temperature: L(e.temperature),
		setpoint: L(e.setpoint),
		shortfall: L(e.shortfall),
		fill: L(e.fill),
		asked_w: L(e.asked_w),
		power_w: L(e.power_w),
		own_limit: L(e.own_limit),
		own_limit_w: L(e.own_limit_w),
		holds: e.holds === !0,
		to_end: L(e.to_end),
		end_w: L(e.end_w)
	};
}
function At(e) {
	let t = Et(e) ? e : {}, n = {};
	if (Et(t.placeholders)) for (let [e, r] of Object.entries(t.placeholders)) (typeof r == "string" || typeof r == "number" && Number.isFinite(r)) && (n[e] = r);
	return {
		id: Dt(t.id) ?? "",
		key: Dt(t.key) ?? "",
		placeholders: n
	};
}
function jt(e) {
	if (e === null) return null;
	if (!Et(e)) throw new I("house");
	let t = L(e.threshold_w);
	return {
		shortage_fill: L(e.shortage_fill),
		asked_w: L(e.asked_w),
		threshold_w: t !== null && t > 0 ? t : null,
		hysteresis_w: L(e.hysteresis_w),
		end_w: L(e.end_w),
		ran: e.ran === !0
	};
}
function R(e) {
	return e.role === "closed" || e.role === "opening_unknown" ? !1 : e.member !== null || e.role === "calls" || e.role === "adds" && ((e.way === "percent" ? e.asked_w : e.fill) ?? 0) > 0;
}
function Mt(e, t) {
	let n = Ot(e, t);
	if (!Array.isArray(n)) throw new I(t);
	return n;
}
function Nt(e, t) {
	let n = Ot(e, t);
	if (typeof n != "string") throw new I(t);
	return n;
}
function Pt(e) {
	if (!Et(e)) throw new I("answer");
	let t = Ot(e, "answer");
	if (typeof t != "string" || !wt.includes(t)) throw new I("answer");
	return {
		answer: t,
		reason: Nt(e, "reason"),
		control: Nt(e, "control"),
		unit: Nt(e, "unit"),
		zones: Mt(e, "zones").map(kt),
		others: Mt(e, "others").filter((e) => typeof e == "string"),
		issues: Mt(e, "issues").map(At),
		house: jt(Ot(e, "house"))
	};
}
// src/poll.ts
var Ft = "vtherm_zone_boiler_demand/dashboard", It = 3e4, Lt = ["not_running", "unknown_command"];
function Rt(e, t = 0) {
	if (typeof e == "string" || typeof e == "number") return e;
	if (typeof e != "object" || !e) return;
	let n = e.error;
	if (n != null && t < 3) {
		let e = Rt(n, t + 1);
		if (e !== void 0) return e;
	}
	let r = e.code;
	return typeof r == "string" || typeof r == "number" ? r : void 0;
}
var zt = class {
	constructor(e, t) {
		this.host = e, this.onGood = t, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.onVisibility = () => {
			globalThis.document?.visibilityState === "visible" && this.expire();
		}, this.failing = !1, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.tick(), It)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
	}
	hostDisconnected() {
		this.connected = !1, this.started = !1, this.firstAskAt = void 0, this.failing = !1, globalThis.document?.removeEventListener("visibilitychange", this.onVisibility), this.timer !== void 0 && clearInterval(this.timer), this.timer = void 0, this.latest += 1, this.applied = this.latest;
	}
	hostUpdate() {
		this.connected && this.host.hass !== void 0 && this.begin();
	}
	begin() {
		!this.started && this.connected && this.host.hass !== void 0 && (this.started = !0, this.firstAskAt = Date.now(), this.ask());
	}
	async tick() {
		this.expire(), await this.ask();
	}
	expire() {
		if (!this.connected) return;
		let e = this.shown.kind;
		if (e === "not_running" || e === "unreadable") return;
		let t = this.goodAt ?? this.firstAskAt;
		t === void 0 || Date.now() - t <= 9e4 || (this.failing = !0, this.show({ kind: "unreadable" }));
	}
	async ask() {
		let e = this.host.hass;
		if (!this.connected || e === void 0) return;
		this.latest += 1;
		let t = this.latest, n;
		try {
			n = {
				kind: "view",
				view: Pt(await e.callWS({ type: Ft }))
			};
		} catch (e) {
			if (!this.connected || t < this.applied) return;
			this.applied = t, this.failing = !0;
			let n = Rt(e);
			if (typeof n == "string" && Lt.includes(n)) this.last = void 0, this.goodAt = void 0, this.show({ kind: "not_running" });
			else {
				let e = this.last !== void 0 && this.goodAt !== void 0 && Date.now() - this.goodAt <= 9e4;
				this.show(e && this.last !== void 0 ? this.last : { kind: "unreadable" });
			}
			return;
		}
		if (!this.connected || t < this.applied) return;
		this.applied = t, this.last = n, this.goodAt = Date.now();
		let r = this.failing;
		this.failing = !1, this.show(n), this.onGood?.(r);
	}
	show(e) {
		this.shown = e, this.host.requestUpdate();
	}
}, Bt = {
	binary_sensor: {
		heat_call: {
			name: "Heat call",
			state: {
				on: "Heat",
				off: "No heat"
			},
			state_attributes: {
				answer: {
					name: "Answer",
					state: {
						heat: "Heat",
						idle: "No heat",
						defer: "Versatile Thermostat's thresholds decide"
					}
				},
				reason: {
					name: "Why",
					state: {
						alone: "One zone calls the boiler by itself",
						together: "The open zones call the boiler together",
						lasting: "The call goes on: its zones still need heat",
						nothing: "No zone that can call needs heat",
						below_limit: "Zones need heat, but together not yet enough to start the boiler",
						not_alone: "A zone that may not call alone needs heat, but the others need too little",
						too_short: "Zones need enough heat, but not for long enough yet",
						resting: "The call goes on, but the relays of its zones are off for now: no heat until one is on again",
						held_off: "Zones need heat, but the entity chosen in the settings holds the heating off",
						not_open: "Zones need heat, but the way for the water is not ready yet",
						opening_unknown: "Zones need heat, but it is not known whether a valve is open: no heat",
						all_silent: "No thermometer reports: no heat until one does",
						no_zone_data: "No zone can be judged: no heat",
						no_clock: "No usable clock",
						bad_params: "The settings cannot be used",
						evaluation_failed: "The plugin's last check failed",
						vt_not_readable: "The plugin cannot read Versatile Thermostat's zones"
					}
				},
				control: {
					name: "Control",
					state: {
						active: "Versatile Thermostat asks the plugin",
						waiting: "Waiting for Versatile Thermostat to ask the plugin",
						unsupported: "This Versatile Thermostat cannot ask the plugin",
						taken: "Another plugin decides in Versatile Thermostat",
						not_configured: "Versatile Thermostat's central boiler is not set up for the plugin"
					}
				},
				vt_thresholds: {
					name: "What Versatile Thermostat's thresholds say",
					state: {
						on: "Heat",
						off: "No heat"
					}
				},
				vt_boiler: {
					name: "Boiler command before Versatile Thermostat's last question",
					state: {
						on: "On",
						off: "Off"
					}
				},
				asked_w: { name: "Power the zones ask for (W)" },
				end_w: { name: "Ends when the zones together ask for less than (W)" },
				vt_power_threshold: { name: "Power threshold from Versatile Thermostat (W)" },
				temperature_unit: { name: "Unit of the shortfall" },
				zones_calling: { name: "Zones that count" },
				zones_in_call: { name: "Zones the call is still for" },
				zones_joining: { name: "Zones that count only together with others" },
				zones_not_open: { name: "Zones that need heat but are not open" },
				zones_unreadable: { name: "Zones not readable" },
				zones_counted: { name: "Zones counted" }
			}
		},
		heat_unavailable: {
			name: "Heat unavailable",
			state: {
				on: "No heat from the boiler",
				off: "Heat available"
			},
			state_attributes: {
				reason: {
					name: "Why",
					state: {
						boiler_on: "Versatile Thermostat has switched the boiler on",
						overrun: "The boiler is off, the water still heats",
						pump_running: "The boiler is off, its pump still runs",
						minutes_over: "The boiler is off and the set minutes are over",
						pump_stopped: "The boiler is off and its pump has stopped",
						pump_too_long: "The boiler has been off for long, though its pump still runs",
						not_known: "Versatile Thermostat does not ask the plugin, or the boiler's state is not known"
					}
				},
				pump: {
					name: "The boiler's pump",
					state: {
						running: "Running",
						stopped: "Stopped",
						unreadable: "Cannot be read",
						not_set: "Not chosen"
					}
				}
			}
		}
	},
	sensor: {
		vt_agreement: {
			name: "Agreement with Versatile Thermostat's rule",
			state: {
				agree: "Agree",
				needless_call: "VT's rule says heat, the plugin does not",
				zone_waiting: "The plugin says heat, VT's rule does not",
				not_compared: "Not compared"
			},
			state_attributes: { since: { name: "Since" } }
		},
		needless_call_time: {
			name: "VT's rule said heat, the plugin did not",
			state_attributes: {
				spells: { name: "Number of times" },
				counted_since: { name: "Counted since" }
			}
		},
		zone_waiting_time: {
			name: "The plugin said heat, VT's rule did not",
			state_attributes: {
				spells: { name: "Number of times" },
				counted_since: { name: "Counted since" }
			}
		},
		zone_request: {
			name: "{zone} request",
			state: {
				none: "Needs no heat",
				asks: "Needs heat",
				skipped: "Skipped (off, window open or cooling)"
			},
			state_attributes: {
				way: {
					name: "Way of calling",
					state: {
						temperature: "By temperature",
						percent: "By power",
						not_chosen: "Not chosen"
					}
				},
				role: {
					name: "In the boiler call",
					state: {
						calls: "Calls the boiler",
						adds: "Counts together with the other zones",
						held_open: "Its valve is open, but not at its request: does not count",
						no_power: "Needs heat, but the power threshold or its own power is missing in VT: its watts do not count",
						closed: "Needs heat, but its valve is closed",
						opening_unknown: "Needs heat; not known whether its valve is open",
						warm: "Warm enough, does not call",
						quiet: "Needs no heat",
						unsure: "Its thermometer is silent: the zone does not count until it reports again",
						no_percent: "Set to call by power, but its thermostat does not say how much it asks for: does not call",
						unreadable: "Not readable",
						no_way: "Its way of calling is not chosen: does not call the boiler"
					}
				},
				blocked: {
					name: "Held back by",
					state: {
						bad_params: "Settings that cannot be used",
						no_clock: "No usable clock",
						zone_off: "Zone off",
						window_open: "Window open",
						stale: "Data too old",
						no_data: "No data",
						cooling: "Cooling"
					}
				},
				problem: {
					name: "Problem",
					state: {
						unlinked: "Not reached through Versatile Thermostat",
						read_error: "Reading failed",
						not_ready: "Versatile Thermostat not ready",
						mode_unknown: "Mode not known",
						safety: "Versatile Thermostat's safety mode",
						no_timestamp: "Age of the temperature not known",
						stale: "Temperature too old"
					}
				},
				may_call: { name: "May call the boiler alone" },
				member: {
					name: "In the running call",
					state: {
						caller: "Called the boiler",
						joined: "Joined"
					}
				},
				holds: { name: "The call goes on for it" },
				open: { name: "Open long enough" },
				demand: { name: "Demand (%)" },
				shortfall: { name: "Below its setpoint (minus: above)" },
				temperature_unit: { name: "Unit of the shortfall" },
				own_limit: { name: "Own limit (below the setpoint)" },
				to_end: { name: "Left until it has had enough" },
				asked_w: { name: "Power it asks for (W)" },
				power_w: { name: "The zone's power (W)" },
				own_limit_w: { name: "Alone from (W)" },
				end_w: { name: "Ends when it asks for less than (W)" },
				asking_share: { name: "Share of time at full demand (%)" },
				rogue: { name: "Keeps asking" },
				never: {
					name: "Can never call",
					state: {
						no_rule: "Versatile Thermostat gives no request from it",
						never_open: "Asks, but is not open long enough"
					}
				}
			}
		}
	}
}, Vt = /*#__PURE__*/ JSON.parse("{\"vt_missing\":{\"title\":\"Versatile Thermostat not found\",\"description\":\"The plugin works with Versatile Thermostat's zones and central boiler, and Versatile Thermostat is not loaded. Install or enable version {required} or newer; the plugin waits for it.\"},\"control_unsupported\":{\"title\":\"Versatile Thermostat does not follow the plugin\",\"description\":\"The plugin needs Versatile Thermostat {required} or newer; you have {version}. An older one cannot ask the plugin about the boiler, or does not let it read the zones, so Versatile Thermostat's own thresholds decide. Update Versatile Thermostat and restart Home Assistant: the plugin then decides about the boiler at once. If yours is already {required} or newer, it refused the plugin: see the log.\"},\"control_taken\":{\"title\":\"Another plugin already decides about the boiler\",\"description\":\"Versatile Thermostat lets one plugin decide, and {decider} is registered. Keep one of them, then restart this plugin.\"},\"boiler_left_on\":{\"title\":\"The boiler may be left on\",\"description\":\"Versatile Thermostat's central boiler was turned off while the boiler was on. Nothing switches the boiler off now: turn it off by hand. This message goes when the central boiler is turned on again in Versatile Thermostat, or when Home Assistant restarts.\"},\"boiler_not_configured\":{\"title\":\"Versatile Thermostat's central boiler does not work with the plugin\",\"description\":\"Versatile Thermostat does not ask the plugin, or cannot switch the boiler. Check in Versatile Thermostat that its central boiler has both commands, on and off, and that none of its central boiler's entities is disabled. Then reload Versatile Thermostat.\"},\"thresholds_zero\":{\"title\":\"Versatile Thermostat's thresholds are both off\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Set the number of active devices\",\"description\":\"Both thresholds of Versatile Thermostat's central boiler are off. While the plugin does not work there is no heat at all, also after you disable or remove the plugin.\\n\\nConfirm, and the number of active devices is set to one: while the plugin does not work, Versatile Thermostat may then start the boiler when a zone is heating. You can also set a threshold in Versatile Thermostat yourself.\"}},\"error\":{\"thresholds_not_known\":\"Versatile Thermostat's thresholds cannot be read now. Try again when it is running.\",\"thresholds_not_found\":\"The number of active devices of Versatile Thermostat's central boiler was not found, or it is disabled. Set a threshold in Versatile Thermostat yourself.\",\"thresholds_not_taken\":\"Versatile Thermostat did not take the new value. Try again, or set a threshold in Versatile Thermostat yourself.\"}}},\"no_zones\":{\"title\":\"Versatile Thermostat's central boiler counts no zone\",\"description\":\"No thermostat is ticked for Versatile Thermostat's central boiler, so the plugin never asks for heat. Tick the zones that heat from the boiler in each thermostat's settings in Versatile Thermostat.\"},\"safety_delay_missing\":{\"title\":\"Versatile Thermostat has no safety delay\",\"description\":\"The plugin does not know when to stop trusting the temperature of these zones: {zones}. Enter “Safety delay” in Versatile Thermostat's advanced settings (central, or the zone's own). Until then the plugin uses {minutes} minutes.\"},\"way_missing\":{\"title\":\"Choose how these zones call the boiler\",\"description\":\"No way of calling is chosen for: {zones}. Until you choose it, these zones do not call the boiler and may get cold. In the plugin's settings, on the page “Zones”, choose “Way of calling” for each of them, or set several in “Many zones at once”. By temperature fits every thermostat.\"},\"power_threshold_missing\":{\"title\":\"Versatile Thermostat's power threshold is off\",\"description\":\"These zones call by power: {zones}. Without a power threshold in Versatile Thermostat's central boiler they do not start the boiler. Set its entity “Power activation threshold”, or on the page “Zones” choose for a zone “also alone, from a given power” or calling by temperature. If the threshold is set, check that this entity is not disabled.\"},\"power_threshold_high\":{\"title\":\"Versatile Thermostat's power threshold is out of reach\",\"description\":\"The zones that call by power count for at most {power} W together: {zones}. A zone that never calls alone counts for at most as much as the others together. The power threshold in Versatile Thermostat is {threshold} W, so they never start the boiler. Lower it (its entity “Power activation threshold”; look at its unit too), or on the page “Zones” choose for a zone “also alone, from a given power” or calling by temperature.\"},\"power_needed\":{\"title\":\"Zones without a power do not start the boiler\",\"description\":\"These zones call by power and have no power in Versatile Thermostat, or only its default value: {zones}. Enter “Device power” in the settings of each of these thermostats (one kilowatt is 1000 W).\"},\"power_missing\":{\"title\":\"The power of some zones is not given\",\"description\":\"These zones call by temperature and have no power in Versatile Thermostat, or only its default value: {zones}. Each then counts as a middle one: a big one calls the boiler too late, a small one too soon. Enter “Device power” in the settings of each of these thermostats; one kilowatt has to be entered in watts.\"},\"no_valve_time\":{\"title\":\"The boiler may start before the valves are open\",\"description\":\"“Activation delay” of the central boiler in Versatile Thermostat is zero or not given. The pump may then push against closed valves. Set it to the time your slowest valve needs to open. The plugin has no delay of its own, it relies on this one. Give every thermostat with a relay a cycle of 30 minutes, radiators too: with a short one the boiler can switch on and off in every cycle. Ignore this repair only if you have no relays and your valves open at once.\"},\"opening_unknown\":{\"title\":\"No zone says whether its valve is open\",\"description\":\"The boiler starts only when at least one valve is known to be open, so that the pump does not push against closed valves. Now the boiler is not called and the home may get cold. Check the valves, relays and heads, then reload Versatile Thermostat.\"},\"all_silent\":{\"title\":\"No thermometer reports any more\",\"description\":\"No zone in use has a fresh temperature, so the boiler is not called and the home may get cold. Check the thermometers, their batteries and their connection.\"},\"held_off_unreadable\":{\"title\":\"The entity that holds the heating off cannot be read\",\"description\":\"For an hour the entity chosen on the page “Home” of the plugin's settings has been missing or without a state. Nothing holds the heating off now: the plugin decides as without it. Choose the entity again there, or empty the field.\"},\"settings_replaced\":{\"title\":\"Some settings could not be used\",\"description\":\"Some stored settings could not be used and are back at their defaults: {settings}. Open the plugin's options: the menu names the parts concerned; “Save and finish” stores the defaults and this repair goes.\"},\"zone_unlinked\":{\"title\":\"Zone {zone} cannot be reached\",\"description\":\"The plugin cannot read zone {zone} through Versatile Thermostat. Reload Versatile Thermostat; if the thermostat's own entry shows an error, fix it there. Meanwhile the zone asks for nothing.\"},\"zone_not_ready\":{\"title\":\"Zone {zone} is not ready\",\"description\":\"Versatile Thermostat has not reported zone {zone} ready for a long time — often a device of the zone that is unavailable. Check the thermostat's devices. Meanwhile the zone asks for nothing.\"},\"zone_stale\":{\"title\":\"Zone {zone}: its data are too old or unknown\",\"description\":\"The temperature of zone {zone} has not been reported for too long, or its mode is not known. Check its temperature sensor and the thermostat's state in Versatile Thermostat, and that Versatile Thermostat's safety delay is not shorter than the gaps between readings. While this lasts the zone does not count: it calls the boiler neither alone nor with others.\"},\"zone_safety\":{\"title\":\"Zone {zone} is in Versatile Thermostat's safety mode\",\"description\":\"Versatile Thermostat does not trust the data of zone {zone} and keeps it in its safety mode. The plugin does the same: the zone asks for nothing until Versatile Thermostat leaves its safety mode.\"},\"zone_no_percent\":{\"title\":\"Zone {zone} cannot call the boiler by power\",\"description\":\"Zone {zone} is set to call by power, but its thermostat does not say how much power it asks for. Until you change it, the zone does not call the boiler and may get cold. In the plugin's settings, on the page “Zones”, choose “Way of calling” by temperature for it.\"},\"zone_cold\":{\"title\":\"Zone {zone} is far below its setpoint and gets no heat\",\"description\":\"For an hour the boiler has not run while this zone's valve was open. Possible causes: the zone may not call it alone, its own limit or “Alone from” is too high, by power it does not reach Versatile Thermostat's power threshold by itself, or its valve does not open or shuts before “Activation delay” in Versatile Thermostat is over, or the entity chosen in the settings holds the heating off. Check the zone's valve and its settings in the plugin; by power you can choose “also alone, from a given power” for it. The plugin does not protect it from frost.\"},\"zone_cold_held_off\":{\"title\":\"Zone {zone} is far below its setpoint while the heating is held off\",\"description\":\"For an hour or longer the entity chosen in the plugin's settings has held the heating off, so the boiler is not called and zone {zone} gets no heat. Check what holds the boiler off. If the entity is on while the boiler heats, or only because nothing calls it, it is the wrong one: empty the field on the page “Home”. The plugin does not protect the zone from frost.\"},\"zone_rogue\":{\"title\":\"Zone {zone} keeps asking for heat\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Zone {zone} keeps asking for heat\",\"description\":\"Zone {zone} has been at full demand {share} % of its running time over {hours} hours: it keeps asking for more heat than it gets. Possible causes: a setpoint too high for the zone, an emitter too small, a valve that does not open (stuck shut, a failed actuator), a sensor in a cold or draughty spot. Nothing changes in the decision. Once you have fixed the cause, confirm: the plugin counts the zone's time again from zero.\"}},\"abort\":{\"entry_missing\":\"The plugin's configuration is not loaded; try again once it is.\",\"zone_gone\":\"This zone is no longer counted: nothing to reset.\"}}},\"zone_never_open\":{\"title\":\"Zone {zone} asks for heat, but its valve or relay does not work long enough\",\"description\":\"Zone {zone} has asked for heat for a long time, but its valve is open or its relay on too briefly for the boiler to heat it. With a relay, for a radiator as for a floor, set the zone's cycle in Versatile Thermostat to 30 minutes: the relay must stay on for longer than “Activation delay” there. With a valve, check its opening threshold in Versatile Thermostat.\"},\"zone_no_rule\":{\"title\":\"Zone {zone} can never call the boiler\",\"description\":\"Zone {zone} is on, but Versatile Thermostat gives no request for heat from it, so the plugin cannot tell when its valve is needed. Check the thermostat and its devices in Versatile Thermostat.\"}}"), Ht = {
	binary_sensor: {
		heat_call: {
			name: "Wezwanie do grzania",
			state: {
				on: "Grzać",
				off: "Nie grzać"
			},
			state_attributes: {
				answer: {
					name: "Odpowiedź wtyczki",
					state: {
						heat: "Grzać",
						idle: "Nie grzać",
						defer: "Decydują progi Versatile Thermostat"
					}
				},
				reason: {
					name: "Dlaczego",
					state: {
						alone: "Jedna strefa sama woła kocioł",
						together: "Otwarte strefy razem wołają kocioł",
						lasting: "Wezwanie trwa: jego strefy nadal potrzebują ciepła",
						nothing: "Żadna strefa, która może wołać, nie potrzebuje ciepła",
						below_limit: "Strefy potrzebują ciepła, ale razem jeszcze za mało, żeby uruchomić kocioł",
						not_alone: "Strefa, która nie może wołać sama, potrzebuje ciepła, ale inne potrzebują go za mało",
						too_short: "Strefy potrzebują dość ciepła, ale jeszcze za krótko",
						resting: "Wezwanie trwa, ale przekaźniki jego stref są teraz wyłączone: nie grzać, aż któryś się włączy",
						held_off: "Strefy potrzebują ciepła, ale encja wybrana w ustawieniach wstrzymuje ogrzewanie",
						not_open: "Strefy potrzebują ciepła, ale droga dla wody nie jest jeszcze gotowa",
						opening_unknown: "Strefy potrzebują ciepła, ale nie wiadomo, czy jakiś zawór jest otwarty: nie grzać",
						all_silent: "Żaden termometr się nie odzywa: nie grzać, aż któryś się odezwie",
						no_zone_data: "Żadnej strefy nie da się ocenić: nie grzać",
						no_clock: "Brak zegara, którego można użyć",
						bad_params: "Ustawień nie da się użyć",
						evaluation_failed: "Ostatnie sprawdzenie wtyczki nie powiodło się",
						vt_not_readable: "Wtyczka nie może odczytać stref z Versatile Thermostat"
					}
				},
				control: {
					name: "Sterowanie",
					state: {
						active: "Versatile Thermostat pyta wtyczkę",
						waiting: "Czekanie, aż Versatile Thermostat zapyta wtyczkę",
						unsupported: "Ten Versatile Thermostat nie umie zapytać wtyczki",
						taken: "W Versatile Thermostat decyduje inna wtyczka",
						not_configured: "Kocioł centralny w Versatile Thermostat nie jest ustawiony dla wtyczki"
					}
				},
				vt_thresholds: {
					name: "Co mówią progi Versatile Thermostat",
					state: {
						on: "Grzać",
						off: "Nie grzać"
					}
				},
				vt_boiler: {
					name: "Komenda kotła przed ostatnim pytaniem Versatile Thermostat",
					state: {
						on: "Włączony",
						off: "Wyłączony"
					}
				},
				asked_w: { name: "O ile mocy proszą strefy (W)" },
				end_w: { name: "Koniec, gdy strefy proszą razem o mniej niż (W)" },
				vt_power_threshold: { name: "Próg mocy z Versatile Thermostat (W)" },
				temperature_unit: { name: "Jednostka niedogrzania" },
				zones_calling: { name: "Strefy, które się liczą" },
				zones_in_call: { name: "Strefy, dla których trwa wezwanie" },
				zones_joining: { name: "Strefy, które liczą się tylko razem z innymi" },
				zones_not_open: { name: "Strefy, które potrzebują ciepła, ale nie są otwarte" },
				zones_unreadable: { name: "Strefy, których nie da się odczytać" },
				zones_counted: { name: "Strefy brane pod uwagę" }
			}
		},
		heat_unavailable: {
			name: "Brak ciepła z kotła",
			state: {
				on: "Brak ciepła",
				off: "Ciepło dostępne"
			},
			state_attributes: {
				reason: {
					name: "Dlaczego",
					state: {
						boiler_on: "Versatile Thermostat włączył kocioł",
						overrun: "Kocioł wyłączony, woda jeszcze grzeje",
						pump_running: "Kocioł wyłączony, pompa jeszcze pracuje",
						minutes_over: "Kocioł wyłączony, ustawione minuty minęły",
						pump_stopped: "Kocioł wyłączony, pompa stanęła",
						pump_too_long: "Kocioł od dawna wyłączony, choć pompa wciąż pracuje",
						not_known: "Versatile Thermostat nie pyta wtyczki albo stan kotła nie jest znany"
					}
				},
				pump: {
					name: "Pompa kotła",
					state: {
						running: "Pracuje",
						stopped: "Stoi",
						unreadable: "Nie da się odczytać",
						not_set: "Nie wybrano"
					}
				}
			}
		}
	},
	sensor: {
		vt_agreement: {
			name: "Zgodność z regułą Versatile Thermostat",
			state: {
				agree: "Zgodne",
				needless_call: "Reguła Versatile Thermostat mówi grzać, wtyczka nie",
				zone_waiting: "Wtyczka mówi grzać, reguła Versatile Thermostat nie",
				not_compared: "Nie porównano"
			},
			state_attributes: { since: { name: "Od" } }
		},
		needless_call_time: {
			name: "Czas, gdy reguła Versatile Thermostat mówiła grzać, a wtyczka nie",
			state_attributes: {
				spells: { name: "Liczba przypadków" },
				counted_since: { name: "Liczone od" }
			}
		},
		zone_waiting_time: {
			name: "Czas, gdy wtyczka mówiła grzać, a reguła Versatile Thermostat nie",
			state_attributes: {
				spells: { name: "Liczba przypadków" },
				counted_since: { name: "Liczone od" }
			}
		},
		zone_request: {
			name: "Prośba strefy {zone}",
			state: {
				none: "Nie potrzebuje ciepła",
				asks: "Potrzebuje ciepła",
				skipped: "Pominięta (wyłączona, otwarte okno albo chłodzi)"
			},
			state_attributes: {
				way: {
					name: "Mechanizm",
					state: {
						temperature: "według temperatury",
						percent: "według mocy",
						not_chosen: "Nie wybrano"
					}
				},
				role: {
					name: "Udział w wezwaniu kotła",
					state: {
						calls: "Woła kocioł",
						adds: "Liczy się razem z innymi strefami",
						held_open: "Jej zawór jest otwarty, ale nie na jej prośbę: nie liczy się",
						no_power: "Potrzebuje ciepła, ale w VT brakuje progu mocy albo jej mocy: jej waty się nie liczą",
						closed: "Potrzebuje ciepła, ale jej zawór jest zamknięty",
						opening_unknown: "Potrzebuje ciepła; nie wiadomo, czy jej zawór jest otwarty",
						warm: "Dość ciepło, nie woła",
						quiet: "Nie potrzebuje ciepła",
						unsure: "Jej termometr milczy: strefa się nie liczy, aż znowu się odezwie",
						no_percent: "Ma wołać według mocy, ale jej termostat nie podaje, o ile mocy prosi: nie woła",
						unreadable: "Nie da się jej odczytać",
						no_way: "Nie wybrano jej mechanizmu: nie woła kotła"
					}
				},
				blocked: {
					name: "Wstrzymana, bo",
					state: {
						bad_params: "ustawień nie da się użyć",
						no_clock: "brak zegara, którego można użyć",
						zone_off: "strefa jest wyłączona",
						window_open: "okno jest otwarte",
						stale: "dane są zbyt stare",
						no_data: "brak danych",
						cooling: "strefa chłodzi"
					}
				},
				problem: {
					name: "Problem",
					state: {
						unlinked: "Strefa nie jest dostępna przez Versatile Thermostat",
						read_error: "Odczyt się nie udał",
						not_ready: "Versatile Thermostat nie jest gotowy",
						mode_unknown: "Nieznany tryb",
						safety: "Tryb bezpieczeństwa Versatile Thermostat",
						no_timestamp: "Nie wiadomo, jak stary jest odczyt temperatury",
						stale: "Odczyt temperatury jest zbyt stary"
					}
				},
				may_call: { name: "Może wołać kocioł sama" },
				member: {
					name: "W trwającym wezwaniu",
					state: {
						caller: "wołała kocioł",
						joined: "dołączyła"
					}
				},
				holds: { name: "Wezwanie trwa dla niej" },
				open: { name: "Otwarta dość długo" },
				demand: { name: "Zapotrzebowanie (%)" },
				shortfall: { name: "Poniżej nastawy (minus: powyżej)" },
				temperature_unit: { name: "Jednostka niedogrzania" },
				own_limit: { name: "Własny próg (poniżej nastawy)" },
				to_end: { name: "Ile zostało, aż będzie miała dość" },
				asked_w: { name: "O ile mocy prosi (W)" },
				power_w: { name: "Moc strefy (W)" },
				own_limit_w: { name: "Sama od (W)" },
				end_w: { name: "Koniec, gdy prosi o mniej niż (W)" },
				asking_share: { name: "Udział czasu z pełnym zapotrzebowaniem (%)" },
				rogue: { name: "Prosi o ciepło niemal bez przerwy" },
				never: {
					name: "Nigdy nie wezwie kotła",
					state: {
						no_rule: "Versatile Thermostat nie podaje jej prośby",
						never_open: "Prosi o ciepło, ale nie jest otwarta dość długo"
					}
				}
			}
		}
	}
}, Ut = /*#__PURE__*/ JSON.parse("{\"vt_missing\":{\"title\":\"Nie znaleziono Versatile Thermostat\",\"description\":\"Wtyczka pracuje ze strefami i kotłem centralnym Versatile Thermostat, a Versatile Thermostat nie jest załadowany. Zainstaluj lub włącz wersję {required} lub nowszą; wtyczka na niego czeka.\"},\"control_unsupported\":{\"title\":\"Versatile Thermostat nie słucha wtyczki\",\"description\":\"Wtyczka potrzebuje Versatile Thermostat {required} lub nowszego; masz {version}. Starszy nie umie zapytać wtyczki o kocioł albo nie pozwala jej odczytać stref, więc decydują własne progi Versatile Thermostat. Zaktualizuj Versatile Thermostat i uruchom ponownie Home Assistant: wtyczka od razu zacznie decydować o kotle. Jeśli masz już {required} lub nowszy, odrzucił on wtyczkę: zobacz dziennik.\"},\"control_taken\":{\"title\":\"O kotle decyduje już inna wtyczka\",\"description\":\"Versatile Thermostat pozwala decydować jednej wtyczce, a zarejestrowana jest {decider}. Zostaw jedną z nich, potem uruchom tę wtyczkę ponownie.\"},\"boiler_left_on\":{\"title\":\"Kocioł mógł zostać włączony\",\"description\":\"Kocioł centralny w Versatile Thermostat został wyłączony, gdy kocioł pracował. Teraz nic go nie wyłączy: wyłącz go ręcznie. Ta wiadomość zniknie, gdy kocioł centralny w Versatile Thermostat znów zostanie włączony albo gdy Home Assistant się zrestartuje.\"},\"boiler_not_configured\":{\"title\":\"Kocioł centralny Versatile Thermostat nie współpracuje z wtyczką\",\"description\":\"Versatile Thermostat nie pyta wtyczki albo nie może przełączać kotła. Sprawdź w Versatile Thermostat, czy jego kocioł centralny ma obie komendy, włączenia i wyłączenia, i czy żadna z encji kotła centralnego nie jest wyłączona. Potem przeładuj Versatile Thermostat.\"},\"thresholds_zero\":{\"title\":\"Oba progi Versatile Thermostat są wyłączone\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Ustaw liczbę aktywnych urządzeń\",\"description\":\"Oba progi kotła centralnego Versatile Thermostat są wyłączone. Gdy wtyczka nie działa, nie ma żadnego ogrzewania, także po jej wyłączeniu lub usunięciu.\\n\\nPo potwierdzeniu liczba aktywnych urządzeń zostanie ustawiona na jeden: gdy wtyczka nie działa, Versatile Thermostat może wtedy uruchomić kocioł, gdy jakaś strefa grzeje. Możesz też samodzielnie ustawić próg w Versatile Thermostat.\"}},\"error\":{\"thresholds_not_known\":\"Progów Versatile Thermostat nie da się teraz odczytać. Spróbuj ponownie, gdy będzie działał.\",\"thresholds_not_found\":\"Nie znaleziono liczby aktywnych urządzeń kotła centralnego Versatile Thermostat albo jest wyłączona. Ustaw próg w Versatile Thermostat samodzielnie.\",\"thresholds_not_taken\":\"Versatile Thermostat nie przyjął nowej wartości. Spróbuj ponownie albo ustaw próg w Versatile Thermostat samodzielnie.\"}}},\"no_zones\":{\"title\":\"Kocioł centralny Versatile Thermostat nie liczy żadnej strefy\",\"description\":\"Żaden termostat nie jest zaznaczony dla kotła centralnego Versatile Thermostat, więc wtyczka nigdy nie prosi o ciepło. Zaznacz kocioł centralny w ustawieniach każdego termostatu strefy grzanej z kotła w Versatile Thermostat.\"},\"safety_delay_missing\":{\"title\":\"Versatile Thermostat nie ma zwłoki trybu bezpiecznego\",\"description\":\"Wtyczka nie wie, po jakim czasie nie ufać temperaturze tych stref: {zones}. Wpisz „Zwłoka trybu bezpiecznego” w ustawieniach zaawansowanych Versatile Thermostat (centralnych albo strefy). Do tego czasu wtyczka przyjmuje {minutes} minut.\"},\"way_missing\":{\"title\":\"Wybierz, jak te strefy mają wołać kocioł\",\"description\":\"Nie wybrano mechanizmu dla: {zones}. Dopóki go nie wybierzesz, te strefy nie wołają kotła i mogą wystygnąć. W ustawieniach wtyczki, na stronie „Strefy”, wybierz „Mechanizm” dla każdej z nich albo ustaw kilka w „Wiele stref naraz”. Mechanizm według temperatury pasuje do każdego termostatu.\"},\"power_threshold_missing\":{\"title\":\"Próg mocy w Versatile Thermostat jest wyłączony\",\"description\":\"Te strefy wołają według mocy: {zones}. Bez progu mocy w kotle centralnym Versatile Thermostat nie uruchomią kotła. Ustaw jego encję „Power activation threshold” albo na stronie „Strefy” wybierz dla strefy „także sama, od podanej mocy” lub mechanizm według temperatury. Jeśli próg jest ustawiony, sprawdź, czy ta encja nie jest wyłączona.\"},\"power_threshold_high\":{\"title\":\"Próg mocy w Versatile Thermostat jest nieosiągalny\",\"description\":\"Strefy, które wołają według mocy, liczą się razem najwyżej za {power} W: {zones}. Strefa, która nigdy nie woła sama, liczy się najwyżej za tyle, co pozostałe razem. Próg mocy w Versatile Thermostat wynosi {threshold} W, więc nigdy nie uruchomią kotła. Zmniejsz go (encja „Power activation threshold”; sprawdź też jej jednostkę) albo na stronie „Strefy” wybierz dla strefy „także sama, od podanej mocy” lub mechanizm według temperatury.\"},\"power_needed\":{\"title\":\"Strefy bez podanej mocy nie uruchomią kotła\",\"description\":\"Te strefy wołają według mocy, a w Versatile Thermostat nie mają podanej mocy albo mają tylko wartość domyślną: {zones}. Wpisz „Moc urządzenia” w ustawieniach każdego z tych termostatów (jeden kilowat to 1000 W).\"},\"power_missing\":{\"title\":\"Nie podano mocy niektórych stref\",\"description\":\"Te strefy wołają według temperatury, a w Versatile Thermostat nie mają podanej mocy albo mają tylko wartość domyślną: {zones}. Każda liczy się wtedy jak przeciętna: duża zawoła kocioł za późno, mała za wcześnie. Wpisz „Moc urządzenia” w ustawieniach każdego z tych termostatów; jeden kilowat wpisz w watach.\"},\"no_valve_time\":{\"title\":\"Kocioł może ruszyć, zanim zawory się otworzą\",\"description\":\"„Opóźnienie załączenia” kotła centralnego w Versatile Thermostat wynosi zero albo go nie podano. Pompa może wtedy tłoczyć wodę na zamknięte zawory. Ustaw tam czas, którego najwolniejszy zawór potrzebuje, żeby się otworzyć. Wtyczka nie ma własnego opóźnienia, polega na tym jednym. Każdemu termostatowi z przekaźnikiem, także przy grzejnikach, ustaw cykl 30 minut: przy krótkim kocioł może się włączać i wyłączać w każdym cyklu. Zignoruj tę naprawę tylko wtedy, gdy nie masz przekaźników, a zawory otwierają się od razu.\"},\"opening_unknown\":{\"title\":\"Żadna strefa nie mówi, czy jej zawór jest otwarty\",\"description\":\"Kocioł rusza tylko wtedy, gdy wiadomo, że choć jeden zawór jest otwarty, żeby pompa nie tłoczyła wody na zamknięte zawory. Teraz kocioł nie jest wołany i dom może wystygnąć. Sprawdź zawory, przekaźniki i głowice, a potem przeładuj Versatile Thermostat.\"},\"all_silent\":{\"title\":\"Żaden termometr się nie odzywa\",\"description\":\"Żadna działająca strefa nie ma świeżej temperatury, więc kocioł nie jest wołany i dom może wystygnąć. Sprawdź termometry, ich baterie i łączność.\"},\"held_off_unreadable\":{\"title\":\"Nie da się odczytać encji, która wstrzymuje ogrzewanie\",\"description\":\"Od godziny encji wybranej w ustawieniach wtyczki, na stronie „Dom”, nie ma albo nie ma ona stanu. Nic teraz nie wstrzymuje ogrzewania: wtyczka decyduje jak bez niej. Wybierz ją tam ponownie albo wyczyść pole.\"},\"settings_replaced\":{\"title\":\"Części ustawień nie dało się użyć\",\"description\":\"Części zapisanych ustawień nie dało się użyć i wróciły do domyślnych: {settings}. Otwórz opcje wtyczki: menu wskazuje, których części to dotyczy; „Zapisz i zakończ” zapisuje wartości domyślne i ta naprawa znika.\"},\"zone_unlinked\":{\"title\":\"Nie można dotrzeć do strefy {zone}\",\"description\":\"Wtyczka nie może odczytać strefy {zone} przez Versatile Thermostat. Przeładuj Versatile Thermostat; jeśli wpis samego termostatu pokazuje błąd, napraw go tam. Do tego czasu strefa o nic nie prosi.\"},\"zone_not_ready\":{\"title\":\"Strefa {zone} nie jest gotowa\",\"description\":\"Versatile Thermostat od dawna nie zgłosił gotowości strefy {zone} — często to niedostępne urządzenie strefy. Sprawdź urządzenia termostatu. Do tego czasu strefa o nic nie prosi.\"},\"zone_stale\":{\"title\":\"Strefa {zone}: jej dane są za stare albo nieznane\",\"description\":\"Temperatura strefy {zone} nie była zgłaszana zbyt długo albo jej tryb jest nieznany. Sprawdź jej czujnik temperatury i stan termostatu w Versatile Thermostat oraz czy zwłoka trybu bezpiecznego w Versatile Thermostat nie jest krótsza niż przerwy między odczytami. Dopóki to trwa, strefa się nie liczy: nie woła kotła ani sama, ani z innymi.\"},\"zone_safety\":{\"title\":\"Strefa {zone} jest w trybie bezpieczeństwa Versatile Thermostat\",\"description\":\"Versatile Thermostat nie ufa danym strefy {zone} i trzyma ją w trybie bezpieczeństwa. Wtyczka robi to samo: strefa o nic nie prosi, dopóki Versatile Thermostat nie wyjdzie z trybu bezpieczeństwa.\"},\"zone_no_percent\":{\"title\":\"Strefa {zone} nie może wołać kotła według mocy\",\"description\":\"Strefa {zone} ma wołać według mocy, ale jej termostat nie podaje, o ile mocy prosi. Dopóki tego nie zmienisz, strefa nie woła kotła i może wystygnąć. W ustawieniach wtyczki, na stronie „Strefy”, wybierz dla niej „Mechanizm” według temperatury.\"},\"zone_cold\":{\"title\":\"Strefa {zone} jest dużo poniżej nastawy i nie dostaje ciepła\",\"description\":\"Od godziny kocioł ani razu nie pracował przy otwartym zaworze tej strefy. Możliwe przyczyny: strefa nie może wołać go sama, jej własny próg albo moc „Sama od” jest za wysoka, według mocy sama nie osiąga progu mocy z Versatile Thermostat albo jej zawór się nie otwiera lub zamyka się, zanim minie „Opóźnienie załączenia” w Versatile Thermostat, albo ogrzewanie wstrzymuje encja wybrana w ustawieniach. Sprawdź zawór tej strefy i jej ustawienia we wtyczce; przy wołaniu według mocy możesz wybrać dla niej „także sama, od podanej mocy”. Wtyczka nie chroni jej przed mrozem.\"},\"zone_cold_held_off\":{\"title\":\"Strefa {zone} jest dużo poniżej nastawy, a ogrzewanie jest wstrzymane\",\"description\":\"Od godziny albo dłużej encja wybrana w ustawieniach wtyczki wstrzymuje ogrzewanie, więc kocioł nie jest wołany i strefa {zone} nie dostaje ciepła. Sprawdź, co wstrzymuje kocioł. Jeśli encja jest włączona, gdy kocioł grzeje, albo tylko dlatego, że nic go nie woła, to zły wybór: wyczyść pole na stronie „Dom”. Wtyczka nie chroni strefy przed mrozem.\"},\"zone_rogue\":{\"title\":\"Strefa {zone} ciągle prosi o ciepło\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Strefa {zone} ciągle prosi o ciepło\",\"description\":\"Strefa {zone} miała pełne zapotrzebowanie przez {share} % swojego czasu pracy w ciągu {hours} godz.: ciągle prosi o więcej ciepła, niż dostaje. Możliwe przyczyny: nastawa za wysoka dla strefy, za mały grzejnik, zawór, który się nie otwiera (zablokowany w pozycji zamkniętej, uszkodzony siłownik), czujnik w zimnym lub przewiewnym miejscu. W decyzji nic się nie zmienia. Gdy usuniesz przyczynę, potwierdź: wtyczka zacznie liczyć czas strefy od zera.\"}},\"abort\":{\"entry_missing\":\"Konfiguracja wtyczki nie jest załadowana; spróbuj ponownie, gdy będzie.\",\"zone_gone\":\"Ta strefa nie jest już liczona: nie ma czego zerować.\"}}},\"zone_never_open\":{\"title\":\"Strefa {zone} prosi o ciepło, ale jej zawór lub przekaźnik działa za krótko\",\"description\":\"Strefa {zone} od dawna prosi o ciepło, ale jej zawór jest otwarty albo przekaźnik włączony za krótko, by kocioł ją ogrzał. Przy przekaźniku, do grzejnika tak samo jak do podłogówki, ustaw strefie w Versatile Thermostat cykl 30 minut: przekaźnik musi być włączony dłużej, niż wynosi tam „Opóźnienie załączenia”. Przy zaworze sprawdź jego próg otwarcia w Versatile Thermostat.\"},\"zone_no_rule\":{\"title\":\"Strefa {zone} nigdy nie zawoła kotła\",\"description\":\"Strefa {zone} jest włączona, ale Versatile Thermostat nie podaje jej prośby o ciepło, więc wtyczka nie wie, kiedy jej zawór jest potrzebny. Sprawdź termostat i jego urządzenia w Versatile Thermostat.\"}}"), Wt = /*#__PURE__*/ JSON.parse("{\"loading\":\"Loading…\",\"not_running\":\"The plugin is not running\",\"unreadable\":\"Cannot be read now; trying again\",\"problem_unknown\":\"A problem this page does not know\",\"repair_unknown\":\"A problem is reported; see Repairs\",\"way\":{\"power\":\"By power\",\"temperature\":\"By temperature\"},\"house\":{\"title\":\"Zone Boiler Demand: what the zones ask\",\"head\":{\"heat\":\"Heat needed\",\"no_heat\":\"No heat needed\",\"not_called\":\"The boiler is not called\",\"defer\":\"No answer now\"},\"why\":{\"all_off\":\"All zones are off\",\"none_readable_asks\":\"No zone that can be read asks for heat\",\"no_zone\":\"No zone to ask. Tick the zones that heat from the boiler in Versatile Thermostat\",\"last_failed\":\"The last answer; the newest check failed\",\"last_blind\":\"The last answer; Versatile Thermostat cannot be read now\",\"defer_failed\":\"The check failed\",\"defer_blind\":\"Versatile Thermostat cannot be read\",\"defer_bad_params\":\"The settings cannot be used\",\"defer_no_clock\":\"The clock cannot be used\",\"defer_other\":\"The plugin waits until it can judge again\",\"unknown\":\"The reason is not known to this page\",\"only_not_alone\":\"Only one zone needs heat, and it may not call the boiler alone\"},\"control\":{\"active\":\"Versatile Thermostat follows this plugin\",\"waiting\":\"Versatile Thermostat is not asking this plugin now\",\"unsupported\":\"This answer is not used: Versatile Thermostat's thresholds decide. Update Versatile Thermostat, or see Repairs\",\"taken\":\"This answer is not used: another plugin decides\",\"not_configured\":\"This answer is not used: the central boiler is not set up in Versatile Thermostat\",\"unknown\":\"This page does not know how Versatile Thermostat treats this answer\"},\"boiler\":{\"on\":\"The boiler is on\",\"off\":\"The boiler is off\",\"unknown\":\"The boiler's state is not known\",\"not_ready\":\"Versatile Thermostat says the boiler is not ready\",\"starts_in\":\"Starts in up to {n} s\"},\"vt_limits\":{\"head\":\"Versatile Thermostat's own thresholds decide now\",\"devices\":\"active devices {count}, threshold {n}\",\"power\":\"power {p}, threshold {m}\"},\"vt_callers\":{\"heating\":\"Heating now: {names}\",\"none\":\"No thermostat is heating now\"},\"zones\":{\"counted\":\"Zones that count: {n} of {m}\",\"closed\":\"Need heat, but are closed\",\"opening_unknown\":\"Need heat, but it is not known whether they are open\",\"unreadable\":\"Cannot be read\",\"not_checked\":\"Zones not checked now\",\"held_open\":\"Not counted: their valve is open, but the zone does not ask for it\",\"silent\":\"Their thermometer is silent: they do not count\",\"no_way\":\"Way of calling not chosen\",\"no_percent\":\"Do not say how much power they ask for: they do not call\",\"no_power\":\"Will not start the boiler: the power threshold or their power is missing in Versatile Thermostat\",\"not_alone\":\"May not call the boiler alone, and count towards a start for no more than the others together\"},\"more\":\"More on the page “Overview”\",\"limits\":{\"taken_back\":\"The boiler has not started yet: the call is taken back at once when the need goes.\"},\"end\":{\"temperature\":\"{zone}: until it is {left} warmer\",\"power\":\"{zone}: until it asks for less than {power}\",\"power_nothing\":\"{zone}: until it stops asking\",\"together\":\"Zones by power: until they ask for less than {power} together\",\"together_nothing\":\"Zones by power: until they stop asking\",\"unknown\":\"{zone}: not known now\",\"others\":\"{zone}: while other zones are heated, then by its setting\",\"along\":\"{zone}: only heated along, the call does not wait for it\"}},\"zone\":{\"title\":\"Zone Boiler Demand: does this zone ask for heat?\",\"failed\":\"Not known now: the last check failed\",\"unknown\":\"Not known now\",\"off\":\"No: the zone is off\",\"window_open\":\"No: its window is open\",\"skipped\":\"No: the zone is off or its window is open\",\"role_unknown\":\"This page does not know how this zone counts\",\"others\":\"No: Versatile Thermostat's central boiler does not count this thermostat. Tick it there if it heats from the boiler\",\"neither\":\"Not known yet\",\"note\":\"The plugin does not decide about the boiler now; see the Overview\",\"held_off\":\"The entity chosen in the settings holds the heating off\",\"cooling\":\"No: the zone is cooling\",\"lack\":\"{lack} below its setpoint\",\"above\":\"{over} above its setpoint\",\"at\":\"At its setpoint\",\"asked\":\"Asks for {asked} of {power}\",\"power_missing\":\"Its power is not given in Versatile Thermostat\",\"together\":\"The boiler starts when the zones together ask for {power}\",\"no_threshold\":\"Versatile Thermostat has no power threshold\",\"alone_temperature\":\"Starts the boiler by itself from {limit} below its setpoint\",\"alone_power\":\"Starts the boiler by itself when it asks for {limit}\",\"not_alone\":\"Never alone, only helps the others\",\"until_temperature\":\"The call goes on until it is {left} warmer\",\"until_power\":\"Holds the call by itself until it asks for less than {power}\",\"until_power_nothing\":\"Holds the call by itself until it stops asking\",\"until_together\":\"The zones by power hold the call together until they ask for less than {power}\",\"until_together_nothing\":\"The zones by power hold the call together until they stop asking\",\"until_others\":\"The call goes on while other zones are heated, then by its setting\"},\"tile\":{\"title\":\"Zones\",\"none\":\"No Versatile Thermostat thermostat found\",\"thermostats\":{\"one\":\"{count} thermostat\",\"few\":\"{count} thermostats\",\"many\":\"{count} thermostats\",\"other\":\"{count} thermostats\"},\"head\":\"{total}, heating: {heating}\",\"state\":{\"full\":\"Needs heat and counts\",\"none\":\"Does not count now\",\"unknown\":\"Not known\",\"heating\":\"Heating\",\"idle\":\"Not heating\",\"off\":\"Off\",\"unavailable\":\"Unavailable\"},\"count_item\":\"{label}: {n}\",\"bar\":\"Thermostats by state: {parts}\",\"not_running\":\"The plugin is not running, Versatile Thermostat decides. The counts are from Home Assistant\",\"unreadable\":\"The plugin's answer cannot be read now; the counts are from Home Assistant\",\"defer\":\"The plugin gives no answer now, Versatile Thermostat decides. The counts are from Home Assistant\",\"not_used\":\"The boiler does not follow the plugin now; the plugin's other tile says why\",\"alerts\":\"Alerts\",\"alert_open\":\"Open this thermostat\",\"alert\":{\"safety_detected\":\"safety mode\",\"heating_failure\":\"heating failure\",\"cooling_failure\":\"cooling failure\",\"underlying_unavailable\":\"equipment unavailable\",\"overpowering_detected\":\"too much power drawn\",\"not_ready\":\"thermostat not ready\",\"inhibition\":\"control withdrawn by a plugin\"}},\"zones\":{\"note\":{\"waiting\":\"Versatile Thermostat has not asked the plugin yet, so its answer does not count yet\"}},\"tab\":{\"title\":\"Zone Boiler Demand\",\"overview\":\"Overview\",\"settings\":\"Settings\"},\"overview\":{\"now\":\"Now\",\"near\":\"How near the boiler is to starting\",\"until\":\"How long the call goes on\",\"day\":\"The last hours\",\"zones\":\"Zones\",\"repairs\":\"Problems the plugin reports\",\"no_zones\":\"No zone to show\",\"gauge\":{\"none\":\"Nothing to show now.\",\"start_power\":\"starts at {power}\",\"start_together\":\"starts at {power} together\",\"ends_under\":\"stops under {power}\",\"ends_together\":\"held together down to {power}\",\"ends_at_start\":\"stops below it\",\"ends_at_nothing\":\"stops when nobody asks\",\"start_temperature\":\"starts at the mark\",\"no_threshold\":\"no power threshold in VT\",\"ran\":\"the call goes on\",\"unknown\":\"not known\",\"little\":\"too little\",\"little_said\":\"too little to start the boiler\",\"enough\":\"enough\",\"enough_said\":\"enough to start the boiler\",\"nobody\":\"nobody asks\",\"nobody_said\":\"nobody asks\",\"warming\":\"heating\",\"warming_said\":\"the zones are heating\"},\"zone\":{\"asked\":\"{asked} of {power}\",\"missing\":\"{lack} missing\",\"above\":\"{over} above setpoint\",\"at\":\"at its setpoint\",\"power_missing\":\"no power in VT\",\"setpoint\":\"set to {setpoint}\",\"unknown\":\"temperature not known\",\"calls\":\"calls the boiler\",\"no_threshold\":\"no power threshold in VT\",\"not_alone\":\"never alone\",\"alone\":\"alone from {limit}\",\"status\":{\"closed\":\"valve closed\",\"opening_unknown\":\"not known if open\",\"held_open\":\"valve open, but not asking\",\"unsure\":\"thermometer silent\",\"no_way\":\"way of calling not chosen\",\"no_percent\":\"does not say how much it asks for\",\"unreadable\":\"cannot be read\",\"zone_off\":\"off\",\"window_open\":\"window open\",\"cooling\":\"cooling\",\"skipped\":\"off or window open\",\"none\":\"not asking\",\"unknown\":\"not known\"}}},\"chart\":{\"empty\":\"The chart fills with time: nothing has been recorded yet.\",\"unreadable\":\"The record of the last 24 hours cannot be read now; trying again.\",\"no_record\":\"No record to show.\",\"failed\":\"The record could not be refreshed; this is how it was at {time}.\",\"now\":\"now\",\"hint\":\"Tap the chart to read a moment in words, or focus it and use the arrow keys.\",\"range\":\"Hours to show\",\"since\":\"The record begins: {time}.\",\"slider\":\"Chart of the last hours\",\"levels_title\":\"How near the boiler was to starting\",\"levels_aria\":\"How near the open zones were to starting the boiler over the last hours. The rows below say what each zone and the boiler's call did.\",\"levels_aria_compact\":\"How near the open zones were to starting the boiler over the last hours.\",\"start_label\":\"the boiler starts\",\"end_label\":\"the boiler stops\",\"end_label_power\":\"stops by power\",\"end_label_together\":\"held together to here\",\"zones_title\":\"Zones\",\"call_row\":\"Boiler call (the plugin's call, not the flame)\",\"legend\":{\"title\":\"Legend\",\"full\":\"Needs heat and counts\",\"uncounted\":\"Needs heat, does not count\",\"none\":\"Needs none\",\"nodata\":\"No data\",\"vt\":\"Versatile Thermostat or another plugin decided\"},\"state\":{\"none\":\"needs none\",\"full\":\"needs heat and counts\",\"full_uncounted\":\"needs heat, does not count\",\"unknown\":\"no data\",\"nodata\":\"no data\"},\"call\":{\"heat\":\"the plugin calls the boiler\",\"idle\":\"the plugin does not call the boiler\",\"vt\":\"Versatile Thermostat or another plugin decided\",\"nodata\":\"no data\"},\"duration\":{\"less\":\"under a minute\",\"minutes\":\"{m} min\",\"hours\":\"{h} h\",\"both\":\"{h} h {m} min\"},\"level\":{\"power\":\"{asked} of {start}\",\"no_threshold\":\"{asked}, no power threshold in VT\",\"enough\":\"enough\",\"little\":\"too little\",\"none\":\"no zone counts\"},\"readout\":{\"title\":\"The chosen moment: {time}\",\"note\":\"In brackets: from when to when it was so.\",\"zone\":\"{state} ({range})\",\"call_label\":\"Boiler call\",\"call\":\"{state} ({range})\",\"unknown\":\"no data ({range})\"}},\"cards\":{\"boiler\":{\"title\":\"Zone Boiler Demand: boiler\",\"description\":\"Whether the plugin calls the boiler and why, how near it is, and which zones count.\"},\"chart\":{\"title\":\"Zone Boiler Demand: chart\",\"description\":\"How near a start was, each zone and the call to the boiler over the last hour, 6 hours or day.\"},\"zones\":{\"title\":\"Zone Boiler Demand: zones\",\"description\":\"Each zone with the reason it gives, its temperature and its setpoint.\",\"none_on\":\"No zone is on\"},\"form\":{\"title\":\"Title\",\"title_help\":\"Leave it empty to use the card's own title.\",\"hours\":\"Hours shown when the card opens\",\"hide_off\":\"Hide zones that are off\"},\"error\":{\"config\":\"The card's settings cannot be used.\",\"title\":\"The title must be text.\",\"hours\":\"Hours must be 1, 6 or 24.\",\"hide_off\":\"“Hide zones that are off” must be on or off.\"}},\"settings\":{\"unauthorized\":\"Only administrators can change these settings.\",\"unreadable\":\"The settings cannot be read now.\",\"retry\":\"Try again\",\"save\":\"Save\",\"saving\":\"Saving…\",\"undo\":\"Undo\",\"unsaved\":\"Unsaved changes are lost when you leave this page.\",\"saved\":\"Saved.\",\"page_refused\":\"Nothing was saved. Fix the marked settings and save again.\",\"page_error\":\"Nothing was saved: this page could not be saved. Try again.\",\"save_failed\":\"The settings could not be saved. Nothing was marked as saved; try again.\",\"reread_failed\":\"The settings could not be read again. What you see is as it was.\",\"not_a_number\":\"This is not a number. Write digits, with a comma or a point for the decimals.\",\"ambiguous\":\"Write this without a thousands mark: 1500, or 1.5\",\"empty\":\"Enter a value.\",\"choose\":\"choose\",\"read_only\":\"This setting cannot be changed here. Change it in the plugin's options in Home Assistant.\",\"empty_value\":\"empty\",\"on\":\"on\",\"off\":\"off\",\"changed\":\"The settings were changed elsewhere in the meantime. Nothing was saved. They have been read again, so enter your changes again.\",\"bad_page\":\"This page of settings is no longer offered. The settings have been read again.\",\"lost\":\"What you had typed and not saved:\",\"lost_item\":\"{page}: {name}: {value}\"}}"), Gt = /*#__PURE__*/ JSON.parse("{\"loading\":\"Ładowanie…\",\"not_running\":\"Wtyczka nie działa\",\"unreadable\":\"Nie da się teraz odczytać; próbuję dalej\",\"problem_unknown\":\"Problem, którego ta strona nie zna\",\"repair_unknown\":\"Zgłoszono problem; zajrzyj do Napraw\",\"way\":{\"power\":\"Według mocy\",\"temperature\":\"Według temperatury\"},\"house\":{\"title\":\"Zone Boiler Demand: o co proszą strefy\",\"head\":{\"heat\":\"Ciepło potrzebne\",\"no_heat\":\"Ciepło niepotrzebne\",\"not_called\":\"Kocioł nie jest wzywany\",\"defer\":\"Teraz brak odpowiedzi\"},\"why\":{\"all_off\":\"Wszystkie strefy są wyłączone\",\"none_readable_asks\":\"Żadna ze stref, które da się odczytać, nie prosi o ciepło\",\"no_zone\":\"Nie ma stref, które mogłyby prosić. Zaznacz w Versatile Thermostat strefy ogrzewane z kotła\",\"last_failed\":\"To ostatnia odpowiedź; najnowsze sprawdzenie się nie udało\",\"last_blind\":\"To ostatnia odpowiedź; nie da się teraz odczytać Versatile Thermostat\",\"defer_failed\":\"Sprawdzenie się nie udało\",\"defer_blind\":\"Nie da się odczytać Versatile Thermostat\",\"defer_bad_params\":\"Ustawień nie da się użyć\",\"defer_no_clock\":\"Zegara nie da się użyć\",\"defer_other\":\"Wtyczka czeka, aż znowu będzie mogła ocenić\",\"unknown\":\"Ta strona nie zna powodu\",\"only_not_alone\":\"Ciepła potrzebuje tylko jedna strefa, a ona nie może sama wołać kotła\"},\"control\":{\"active\":\"Versatile Thermostat słucha tej wtyczki\",\"waiting\":\"Versatile Thermostat nie pyta teraz tej wtyczki\",\"unsupported\":\"Ta odpowiedź nie jest używana: decydują progi Versatile Thermostat. Zaktualizuj Versatile Thermostat albo zajrzyj do Napraw\",\"taken\":\"Ta odpowiedź nie jest używana: decyduje inna wtyczka\",\"not_configured\":\"Ta odpowiedź nie jest używana: w Versatile Thermostat nie ustawiono kotła centralnego\",\"unknown\":\"Ta strona nie wie, jak Versatile Thermostat traktuje tę odpowiedź\"},\"boiler\":{\"on\":\"Kocioł jest włączony\",\"off\":\"Kocioł jest wyłączony\",\"unknown\":\"Stan kotła nieznany\",\"not_ready\":\"Versatile Thermostat zgłasza, że kocioł nie jest gotowy\",\"starts_in\":\"Ruszy najdalej za {n} s\"},\"vt_limits\":{\"head\":\"Teraz decydują progi Versatile Thermostat\",\"devices\":\"aktywne urządzenia {count}, próg {n}\",\"power\":\"moc {p}, próg {m}\"},\"vt_callers\":{\"heating\":\"Teraz grzeją: {names}\",\"none\":\"Teraz nie grzeje żaden termostat\"},\"zones\":{\"counted\":\"Strefy, które się liczą: {n} z {m}\",\"closed\":\"Potrzebują ciepła, ale są zamknięte\",\"opening_unknown\":\"Potrzebują ciepła, ale nie wiadomo, czy są otwarte\",\"unreadable\":\"Nie da się odczytać\",\"not_checked\":\"Strefy teraz niesprawdzone\",\"held_open\":\"Nie liczą się: zawór jest otwarty, ale strefa o to nie prosi\",\"silent\":\"Ich termometr milczy: nie liczą się\",\"no_way\":\"Nie wybrano mechanizmu\",\"no_percent\":\"Nie podają, o ile mocy proszą: nie wołają\",\"no_power\":\"Nie uruchomią kotła: w Versatile Thermostat brakuje progu mocy lub ich mocy\",\"not_alone\":\"Nie mogą same wołać kotła, a do startu liczą się najwyżej za tyle, co pozostałe razem\"},\"more\":\"Więcej na stronie „Podgląd”\",\"limits\":{\"taken_back\":\"Kocioł jeszcze nie ruszył: gdy potrzeba minie, wezwanie od razu się cofnie.\"},\"end\":{\"temperature\":\"{zone}: aż będzie cieplej o {left}\",\"power\":\"{zone}: aż poprosi o mniej niż {power}\",\"power_nothing\":\"{zone}: aż przestanie prosić\",\"together\":\"Strefy według mocy: aż poproszą razem o mniej niż {power}\",\"together_nothing\":\"Strefy według mocy: aż przestaną prosić\",\"unknown\":\"{zone}: teraz nie wiadomo\",\"others\":\"{zone}: dopóki grzeją się inne strefy, potem według jej ustawienia\",\"along\":\"{zone}: tylko grzeje się przy okazji, wezwanie na nią nie czeka\"}},\"zone\":{\"title\":\"Zone Boiler Demand: czy ta strefa prosi o ciepło?\",\"failed\":\"Teraz nie wiadomo: ostatnie sprawdzenie się nie udało\",\"unknown\":\"Teraz nie wiadomo\",\"off\":\"Nie: strefa jest wyłączona\",\"window_open\":\"Nie: okno jest otwarte\",\"skipped\":\"Nie: strefa jest wyłączona albo okno jest otwarte\",\"role_unknown\":\"Ta strona nie wie, jak liczy się ta strefa\",\"others\":\"Nie: kocioł centralny w Versatile Thermostat nie liczy tego termostatu. Zaznacz go tam, jeśli grzeje z kotła\",\"neither\":\"Jeszcze nie wiadomo\",\"note\":\"Wtyczka nie decyduje teraz o kotle; zobacz stronę Podgląd\",\"held_off\":\"Encja wybrana w ustawieniach wstrzymuje ogrzewanie\",\"cooling\":\"Nie: strefa chłodzi\",\"lack\":\"Brakuje {lack} do nastawy\",\"above\":\"{over} powyżej nastawy\",\"at\":\"Ma tyle, ile ustawiono\",\"asked\":\"Prosi o {asked} z {power}\",\"power_missing\":\"W Versatile Thermostat nie ma podanej jej mocy\",\"together\":\"Kocioł rusza, gdy strefy proszą razem o {power}\",\"no_threshold\":\"W Versatile Thermostat nie ma progu mocy\",\"alone_temperature\":\"Sama uruchamia kocioł, gdy brakuje jej {limit}\",\"alone_power\":\"Sama uruchamia kocioł, gdy prosi o {limit}\",\"not_alone\":\"Nigdy sama, tylko pomaga innym\",\"until_temperature\":\"Wezwanie trwa, aż będzie cieplej o {left}\",\"until_power\":\"Sama trzyma wezwanie, aż poprosi o mniej niż {power}\",\"until_power_nothing\":\"Sama trzyma wezwanie, aż przestanie prosić\",\"until_together\":\"Strefy według mocy razem trzymają wezwanie, aż poproszą o mniej niż {power}\",\"until_together_nothing\":\"Strefy według mocy razem trzymają wezwanie, aż przestaną prosić\",\"until_others\":\"Wezwanie trwa, dopóki grzeją się inne strefy, potem według jej ustawienia\"},\"tile\":{\"title\":\"Strefy\",\"none\":\"Nie znaleziono termostatów Versatile Thermostat\",\"thermostats\":{\"one\":\"{count} termostat\",\"few\":\"{count} termostaty\",\"many\":\"{count} termostatów\",\"other\":\"{count} termostatu\"},\"head\":\"{total}, grzeją: {heating}\",\"state\":{\"full\":\"Potrzebuje ciepła i się liczy\",\"none\":\"Nie liczy się teraz\",\"unknown\":\"Nie wiadomo\",\"heating\":\"Grzeją\",\"idle\":\"Nie grzeją\",\"off\":\"Wyłączone\",\"unavailable\":\"Niedostępne\"},\"count_item\":\"{label}: {n}\",\"bar\":\"Termostaty według stanu: {parts}\",\"not_running\":\"Wtyczka nie działa, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta\",\"unreadable\":\"Nie da się teraz odczytać odpowiedzi wtyczki; liczby pochodzą z Home Assistanta\",\"defer\":\"Wtyczka nie daje teraz odpowiedzi, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta\",\"not_used\":\"Kocioł nie słucha teraz wtyczki; powód podaje jej drugi kafelek\",\"alerts\":\"Alerty\",\"alert_open\":\"Otwórz ten termostat\",\"alert\":{\"safety_detected\":\"tryb bezpieczny\",\"heating_failure\":\"awaria grzania\",\"cooling_failure\":\"awaria chłodzenia\",\"underlying_unavailable\":\"niedostępne urządzenie\",\"overpowering_detected\":\"za duży pobór mocy\",\"not_ready\":\"termostat niegotowy\",\"inhibition\":\"wtyczka wstrzymała sterowanie\"}},\"zones\":{\"note\":{\"waiting\":\"Versatile Thermostat jeszcze nie zapytał wtyczki, więc jej odpowiedź jeszcze nie działa\"}},\"tab\":{\"title\":\"Zone Boiler Demand\",\"overview\":\"Podgląd\",\"settings\":\"Ustawienia\"},\"overview\":{\"now\":\"Teraz\",\"near\":\"Jak blisko do startu kotła\",\"until\":\"Do kiedy trwa wezwanie\",\"day\":\"Ostatnie godziny\",\"zones\":\"Strefy\",\"repairs\":\"Problemy zgłoszone przez wtyczkę\",\"no_zones\":\"Brak stref do pokazania\",\"gauge\":{\"none\":\"Teraz nie ma czego pokazać.\",\"start_power\":\"rusza od {power}\",\"start_together\":\"razem rusza od {power}\",\"ends_under\":\"staje poniżej {power}\",\"ends_together\":\"razem trzymają do {power}\",\"ends_at_start\":\"poniżej staje\",\"ends_at_nothing\":\"staje, gdy nikt nie prosi\",\"start_temperature\":\"start od kreski\",\"no_threshold\":\"brak progu mocy w VT\",\"ran\":\"wezwanie trwa\",\"unknown\":\"nie wiadomo\",\"little\":\"za mało\",\"little_said\":\"za mało, żeby uruchomić kocioł\",\"enough\":\"dość\",\"enough_said\":\"dość, żeby uruchomić kocioł\",\"nobody\":\"nikt nie prosi\",\"nobody_said\":\"nikt nie prosi\",\"warming\":\"grzeją się\",\"warming_said\":\"strefy się grzeją\"},\"zone\":{\"asked\":\"{asked} z {power}\",\"missing\":\"brakuje {lack}\",\"above\":\"{over} powyżej nastawy\",\"at\":\"tyle, ile ustawiono\",\"power_missing\":\"brak mocy w VT\",\"setpoint\":\"nastawa {setpoint}\",\"unknown\":\"temperatura nieznana\",\"calls\":\"woła kocioł\",\"no_threshold\":\"brak progu mocy w VT\",\"not_alone\":\"nigdy sama\",\"alone\":\"sama od {limit}\",\"status\":{\"closed\":\"zawór zamknięty\",\"opening_unknown\":\"nie wiadomo, czy otwarta\",\"held_open\":\"zawór otwarty, ale nie prosi\",\"unsure\":\"termometr milczy\",\"no_way\":\"nie wybrano mechanizmu\",\"no_percent\":\"nie podaje, o ile mocy prosi\",\"unreadable\":\"nie da się odczytać\",\"zone_off\":\"wyłączona\",\"window_open\":\"otwarte okno\",\"cooling\":\"chłodzi\",\"skipped\":\"wyłączona lub otwarte okno\",\"none\":\"nie prosi\",\"unknown\":\"nie wiadomo\"}}},\"chart\":{\"empty\":\"Wykres wypełni się z czasem: nic jeszcze nie zapisano.\",\"unreadable\":\"Nie da się teraz odczytać zapisu z ostatnich 24 godzin; próbuję dalej.\",\"no_record\":\"Brak zapisu do pokazania.\",\"failed\":\"Nie udało się odświeżyć zapisu; to stan z {time}.\",\"now\":\"teraz\",\"hint\":\"Dotknij wykresu, żeby przeczytać wybraną chwilę, albo wejdź w niego i użyj strzałek.\",\"range\":\"Ile godzin pokazać\",\"since\":\"Początek zapisu: {time}.\",\"slider\":\"Wykres ostatnich godzin\",\"levels_title\":\"Jak blisko startu kotła\",\"levels_aria\":\"Jak blisko startu kotła były otwarte strefy w ostatnich godzinach. Wiersze niżej mówią, co robiła każda strefa i wezwanie kotła.\",\"levels_aria_compact\":\"Jak blisko startu kotła były otwarte strefy w ostatnich godzinach.\",\"start_label\":\"kocioł rusza\",\"end_label\":\"kocioł staje\",\"end_label_power\":\"staje według mocy\",\"end_label_together\":\"razem trzymają dotąd\",\"zones_title\":\"Strefy\",\"call_row\":\"Wezwanie kotła (wezwanie wtyczki, nie płomień)\",\"legend\":{\"title\":\"Legenda\",\"full\":\"Potrzebuje ciepła i się liczy\",\"uncounted\":\"Potrzebuje ciepła, ale się nie liczy\",\"none\":\"Nie potrzebuje\",\"nodata\":\"Brak danych\",\"vt\":\"Decydował Versatile Thermostat lub inna wtyczka\"},\"state\":{\"none\":\"nie potrzebuje\",\"full\":\"potrzebuje ciepła i się liczy\",\"full_uncounted\":\"potrzebuje ciepła, ale się nie liczy\",\"unknown\":\"brak danych\",\"nodata\":\"brak danych\"},\"call\":{\"heat\":\"wtyczka wzywa kocioł\",\"idle\":\"wtyczka nie wzywa kotła\",\"vt\":\"decydował Versatile Thermostat lub inna wtyczka\",\"nodata\":\"brak danych\"},\"duration\":{\"less\":\"mniej niż minutę\",\"minutes\":\"{m} min\",\"hours\":\"{h} godz.\",\"both\":\"{h} godz. {m} min\"},\"level\":{\"power\":\"{asked} z {start}\",\"no_threshold\":\"{asked}, brak progu mocy w VT\",\"enough\":\"dość\",\"little\":\"za mało\",\"none\":\"żadna strefa się nie liczy\"},\"readout\":{\"title\":\"Wybrana chwila: {time}\",\"note\":\"W nawiasie: od kiedy do kiedy tak było.\",\"zone\":\"{state} ({range})\",\"call_label\":\"Wezwanie kotła\",\"call\":\"{state} ({range})\",\"unknown\":\"brak danych ({range})\"}},\"cards\":{\"boiler\":{\"title\":\"Zone Boiler Demand: kocioł\",\"description\":\"Czy wtyczka wzywa kocioł i dlaczego, jak blisko do startu i które strefy się liczą.\"},\"chart\":{\"title\":\"Zone Boiler Demand: wykres\",\"description\":\"Jak blisko było do startu, każda strefa i wezwanie kotła z ostatniej godziny, 6 godzin lub doby.\"},\"zones\":{\"title\":\"Zone Boiler Demand: strefy\",\"description\":\"Każda strefa: czy i dlaczego prosi o ciepło, jej temperatura i temperatura zadana.\",\"none_on\":\"Żadna strefa nie jest włączona\"},\"form\":{\"title\":\"Tytuł\",\"title_help\":\"Zostaw puste, a karta będzie miała swój zwykły tytuł.\",\"hours\":\"Ile ostatnich godzin pokazać po otwarciu\",\"hide_off\":\"Ukryj wyłączone strefy\"},\"error\":{\"config\":\"Nie da się użyć ustawień karty.\",\"title\":\"Tytuł musi być tekstem.\",\"hours\":\"Liczba godzin musi wynosić 1, 6 albo 24.\",\"hide_off\":\"„Ukryj wyłączone strefy” musi być włączone albo wyłączone.\"}},\"settings\":{\"unauthorized\":\"Ustawienia mogą zmieniać tylko administratorzy.\",\"unreadable\":\"Nie da się teraz odczytać ustawień.\",\"retry\":\"Spróbuj jeszcze raz\",\"save\":\"Zapisz\",\"saving\":\"Zapisuję…\",\"undo\":\"Cofnij\",\"unsaved\":\"Niezapisane zmiany przepadną po wyjściu ze strony.\",\"saved\":\"Zapisano.\",\"page_refused\":\"Nic nie zapisano. Popraw zaznaczone ustawienia i zapisz jeszcze raz.\",\"page_error\":\"Nic nie zapisano: tej strony nie dało się zapisać. Spróbuj jeszcze raz.\",\"save_failed\":\"Nie udało się zapisać ustawień. Nic nie jest oznaczone jako zapisane; spróbuj jeszcze raz.\",\"reread_failed\":\"Nie udało się odczytać ustawień jeszcze raz. Widzisz je tak, jak były.\",\"not_a_number\":\"To nie jest liczba. Wpisz cyfry, ułamek po przecinku lub kropce.\",\"ambiguous\":\"Wpisz bez znaku tysięcy: 1500 albo 1,5\",\"empty\":\"Wpisz wartość.\",\"choose\":\"wybierz\",\"read_only\":\"Tego ustawienia nie można tu zmienić. Zmienisz je w opcjach wtyczki w Home Assistant.\",\"empty_value\":\"puste\",\"on\":\"włączone\",\"off\":\"wyłączone\",\"changed\":\"Ustawienia zmieniono w międzyczasie w innym miejscu. Nic nie zapisano. Odczytano je jeszcze raz, więc wpisz swoje zmiany od nowa.\",\"bad_page\":\"Ta strona ustawień nie jest już dostępna. Ustawienia odczytano jeszcze raz.\",\"lost\":\"Wpisane, a niezapisane wartości:\",\"lost_item\":\"{page}: {name}: {value}\"}}");
// src/catalogs.ts
function Kt(e, t = "") {
	let n = {};
	for (let [r, i] of Object.entries(e)) typeof i == "string" ? n[`${t}${r}`] = i : Object.assign(n, Kt(i, `${t}${r}.`));
	return n;
}
var qt = Kt({
	entity: Bt,
	issues: Vt,
	dashboard: Wt
}), Jt = { pl: Kt({
	entity: Ht,
	issues: Ut,
	dashboard: Gt
}) };
function Yt(e) {
	return e.trim().toLowerCase().replace(/_/g, "-");
}
function Xt(e) {
	let t = Yt(e), n = t.split("-")[0] ?? t;
	return [...new Set([
		t,
		n,
		"en"
	].filter((e) => e !== ""))];
}
var Zt = new Map([["en", qt], ...Object.entries(Jt)]);
function Qt(e, t, n = {}) {
	for (let r of Xt(e)) {
		let e = Zt.get(r)?.[t];
		if (e !== void 0) return e.replace(/\{(\w+)\}/g, (e, t) => {
			let r = n[t];
			return r === void 0 ? e : String(r);
		});
	}
	return t;
}
// src/shared.ts
var $t = () => "en", en = Qt;
function tn(e) {
	$t = () => e.language, en = (t, n, r) => e.resolve(t, n, r);
}
function z(e, t) {
	return t?.language || e || $t();
}
function B(e) {
	return (t, n) => en(e, t, n);
}
var nn = 1.5;
function V(e, t) {
	return e === null || !Number.isFinite(e) ? "—" : `${H(e, t, 0)}\u00a0W`;
}
function rn(e, t) {
	return new Intl.PluralRules(an(t)).select(e);
}
function an(e) {
	try {
		return Intl.getCanonicalLocales(e)[0] ?? "en";
	} catch (e) {
		if (e instanceof RangeError) return "en";
		throw e;
	}
}
function H(e, t, n, r = 0) {
	let i = new Intl.NumberFormat(an(t), {
		numberingSystem: "latn",
		minimumFractionDigits: r,
		maximumFractionDigits: n,
		useGrouping: !1
	}).format(e);
	return /^-0([.,]0+)?$/.test(i) ? i.slice(1) : i;
}
// src/history.ts
var on = "vtherm_zone_boiler_demand/history", sn = 3e5, cn = 6e4, ln = [
	"none",
	"full",
	"full_uncounted",
	"unknown"
];
function un(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function dn(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function fn(e) {
	let t = dn(e);
	return t === null || t < 0 ? null : t;
}
function pn(e, t) {
	let n = dn(e);
	if (n === null) throw new I(t);
	return n;
}
function mn(e, t) {
	let n = e[t];
	if (!Array.isArray(n)) throw new I(t);
	return n;
}
function hn(e) {
	if (!un(e) || typeof e.id != "string" || typeof e.title != "string") throw new I("zones");
	return {
		id: e.id,
		title: e.title.trim() === "" ? e.id : e.title
	};
}
function gn(e) {
	return e === "plugin" || e === "vt" ? e : "unknown";
}
function _n(e, t) {
	if (!Array.isArray(e) || e.length < 7 || !Array.isArray(e[6])) throw new I("points");
	let n = [];
	for (let r of e[6]) {
		if (!Array.isArray(r) || r.length !== 2) throw new I("points");
		let [e, i] = r;
		if (typeof e != "number" || !Number.isInteger(e) || e < 0 || e >= t) throw new I("points");
		n.push({
			zone: e,
			mark: typeof i == "string" && ln.includes(i) ? i : "unknown"
		});
	}
	let r = fn(e[3]) || null, i = fn(e[7]);
	return {
		at: pn(e[0], "points"),
		shortage: fn(e[1]),
		askedW: fn(e[2]),
		thresholdW: r,
		call: typeof e[4] == "boolean" ? e[4] : null,
		decidedBy: gn(e[5]),
		changes: n,
		endW: r === null || i === null || i > r ? null : i
	};
}
function vn(e) {
	if (!un(e)) throw new I("answer");
	let t = pn(e.from, "from"), n = pn(e.to, "to");
	if (!(t < n)) throw new I("from");
	let r = mn(e, "zones").map(hn), i = mn(e, "points").map((e) => _n(e, r.length));
	for (let e = 1; e < i.length; e += 1) {
		let t = i[e - 1], n = i[e];
		if (t !== void 0 && n !== void 0 && n.at < t.at) throw new I("points");
	}
	let a = [];
	for (let t of mn(e, "gaps")) {
		if (!Array.isArray(t) || t.length < 2) throw new I("gaps");
		let e = pn(t[0], "gaps"), n = pn(t[1], "gaps");
		e < n && a.push([e, n]);
	}
	return {
		from: t,
		to: n,
		zones: r,
		points: i,
		gaps: a
	};
}
var yn = class {
	constructor(e, t) {
		this.host = e, this.retryMs = t, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.giveUps = /* @__PURE__ */ new Set(), this.onVisibility = () => {
			this.connected && globalThis.document?.visibilityState === "visible" && (this.goodAt !== void 0 && Date.now() - this.goodAt < 3e5 || (this.ask(), this.host.requestUpdate()));
		}, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.ask(), sn)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
	}
	hostDisconnected() {
		this.connected = !1, this.started = !1, globalThis.document?.removeEventListener("visibilitychange", this.onVisibility), this.timer !== void 0 && clearInterval(this.timer), this.timer = void 0;
		for (let e of this.giveUps) clearTimeout(e);
		this.giveUps.clear(), clearTimeout(this.retry), this.latest += 1, this.applied = this.latest;
	}
	hostUpdate() {
		this.connected && this.host.hass !== void 0 && this.begin();
	}
	begin() {
		!this.started && this.connected && this.host.hass !== void 0 && (this.started = !0, this.ask());
	}
	async ask() {
		let e = this.host.hass;
		if (!this.connected || e === void 0) return;
		this.latest += 1;
		let t = this.latest, n, r;
		try {
			let t = new Promise((e, t) => {
				r = setTimeout(() => t({ code: "timeout" }), cn), this.giveUps.add(r);
			});
			n = vn(await Promise.race([e.callWS({ type: on }), t]));
		} catch (e) {
			if (!this.connected || t < this.applied) return;
			this.applied = t;
			let n = Rt(e);
			typeof n == "string" && Lt.includes(n) ? (this.goodAt = void 0, this.show({ kind: "not_running" })) : this.shown.kind === "view" ? this.show({
				kind: "view",
				view: this.shown.view,
				failed: !0
			}) : this.show({ kind: "unreadable" }), this.retryMs !== void 0 && (clearTimeout(this.retry), this.retry = setTimeout(() => void this.ask(), this.retryMs));
			return;
		} finally {
			clearTimeout(r), r !== void 0 && this.giveUps.delete(r);
		}
		!this.connected || t < this.applied || (this.applied = t, this.goodAt = Date.now(), clearTimeout(this.retry), this.show({
			kind: "view",
			view: n,
			failed: !1
		}));
	}
	get failing() {
		let e = this.shown;
		return (e.kind === "not_running" || e.kind === "unreadable" || e.kind === "view" && e.failed) && this.latest === this.applied;
	}
	get old() {
		return this.goodAt !== void 0 && Date.now() - this.goodAt > 6e5;
	}
	show(e) {
		this.shown = e, this.host.requestUpdate();
	}
};
function bn(e, t, n) {
	let r = e.map(([e, r]) => [Math.max(e, t), Math.min(r, n)]).filter(([e, t]) => e < t).sort((e, t) => e[0] - t[0] || e[1] - t[1]), i = [];
	for (let e of r) {
		let t = i[i.length - 1];
		t !== void 0 && e[0] <= t[1] ? t[1] = Math.max(t[1], e[1]) : i.push([e[0], e[1]]);
	}
	return i;
}
function xn(e) {
	let { from: t, to: n } = e, r = bn(e.gaps, t, n), i = /* @__PURE__ */ new Set([t, n]);
	for (let r of e.points) r.at > t && r.at < n && i.add(r.at);
	for (let [e, t] of r) i.add(e), i.add(t);
	let a = [...i].sort((e, t) => e - t), o = [], s = -1, c = 0;
	for (let i = 0; i + 1 < a.length; i += 1) {
		let l = a[i] ?? t, u = a[i + 1] ?? n;
		for (; s + 1 < e.points.length && (e.points[s + 1]?.at ?? Infinity) <= l;) s += 1;
		for (; c < r.length && (r[c]?.[1] ?? Infinity) <= l;) c += 1;
		let d = c < r.length && (r[c]?.[0] ?? Infinity) <= l;
		o.push({
			from: l,
			to: u,
			index: d || s < 0 ? null : s
		});
	}
	return o;
}
function Sn(e, t) {
	let n = [];
	for (let r of e) {
		let e = n[n.length - 1];
		e !== void 0 && t(e, r) ? e.to = r.to : n.push({ ...r });
	}
	return n;
}
function Cn(e) {
	return e.decidedBy === "vt" ? "vt" : e.decidedBy === "unknown" || e.call === null ? "nodata" : e.call ? "heat" : "idle";
}
function wn(e) {
	let t = [];
	return e.some((e) => e.askedW !== null) && t.push("percent"), e.some((e) => e.shortage !== null) && t.push("temperature"), t;
}
function Tn(e, t) {
	return e.gap ? null : t === "temperature" ? e.shortage : e.askedW === null || e.thresholdW === null ? null : e.askedW / e.thresholdW;
}
function En(e) {
	return e.gap || e.decidedBy !== "plugin" || e.endW === null || e.thresholdW === null ? null : e.endW / e.thresholdW;
}
function Dn(e) {
	return En(e) !== null && e.call === !0 && e.askedW !== null && e.askedW < (e.endW ?? 0);
}
function On(e) {
	let t = xn(e), n = [], r = e.zones.map(() => "unknown");
	for (let t of e.points) {
		for (let e of t.changes) r[e.zone] = e.mark;
		n.push(r.slice());
	}
	let i = [], a = [], o = e.zones.map(() => []);
	for (let r of t) {
		let t = r.index === null ? void 0 : e.points[r.index], s = r.index === null ? void 0 : n[r.index];
		i.push({
			from: r.from,
			to: r.to,
			gap: t === void 0,
			shortage: t?.shortage ?? null,
			askedW: t?.askedW ?? null,
			thresholdW: t?.thresholdW ?? null,
			endW: t?.endW ?? null,
			call: t?.call ?? null,
			decidedBy: t?.decidedBy ?? "unknown"
		}), a.push({
			from: r.from,
			to: r.to,
			kind: t === void 0 ? "nodata" : Cn(t)
		}), o.forEach((e, t) => {
			e.push({
				from: r.from,
				to: r.to,
				kind: s?.[t] ?? "nodata"
			});
		});
	}
	let s = Sn(i, (e, t) => e.gap === t.gap && e.shortage === t.shortage && e.askedW === t.askedW && e.thresholdW === t.thresholdW && e.endW === t.endW && e.call === t.call && e.decidedBy === t.decidedBy);
	return {
		from: e.from,
		to: e.to,
		empty: e.points.length === 0,
		levels: s,
		ways: wn(s),
		zones: e.zones.map((e, t) => ({
			id: e.id,
			title: e.title,
			spans: Sn(o[t] ?? [], (e, t) => e.kind === t.kind)
		})),
		call: Sn(a, (e, t) => e.kind === t.kind)
	};
}
var kn = [
	1,
	6,
	24
], An = 900;
function jn(e) {
	let t = [
		e.levels.find((e) => e.askedW !== null || e.shortage !== null || e.decidedBy === "vt"),
		e.call.find((e) => e.kind !== "nodata"),
		...e.zones.map((e) => e.spans.find((e) => e.kind !== "nodata" && e.kind !== "unknown"))
	].flatMap((e) => e === void 0 ? [] : [e.from]);
	return t.length === 0 ? e.from : Math.min(...t);
}
function Mn(e, t) {
	return e.filter((e) => e.to > t).map((e) => e.from < t ? {
		...e,
		from: t
	} : e);
}
function Nn(e, t) {
	let n = Math.min(Math.max(e.to - t * 3600, jn(e)), e.to - An), r = Math.max(e.from, n);
	if (r === e.from) return e;
	let i = Mn(e.levels, r);
	return {
		...e,
		from: r,
		levels: i,
		ways: wn(i),
		zones: e.zones.map((e) => ({
			...e,
			spans: Mn(e.spans, r)
		})),
		call: Mn(e.call, r)
	};
}
function Pn(e, t) {
	let n = 0, r = e.length - 1;
	for (; n < r;) {
		let i = n + r + 1 >> 1;
		(e[i]?.from ?? Infinity) <= t ? n = i : r = i - 1;
	}
	return Math.min(n, e.length - 1);
}
function Fn(e, t) {
	return e[Pn(e, t)];
}
var In = {
	full: 5,
	full_uncounted: 4,
	unknown: 3,
	nodata: 2,
	none: 1
}, Ln = {
	heat: 4,
	vt: 3,
	nodata: 2,
	idle: 1
};
function Rn(e, t, n, r, i) {
	let a = Math.max(1, Math.floor(r));
	if (e.length <= a * 2) return [...e];
	let o = (n - t) / a, s = [], c = 0;
	for (let r = 0; r < a; r += 1) {
		let l = t + r * o, u = r === a - 1 ? n : l + o;
		for (; c < e.length && (e[c]?.to ?? Infinity) <= l;) c += 1;
		let d;
		for (let t = c; t < e.length; t += 1) {
			let n = e[t];
			if (n === void 0 || n.from >= u) break;
			(d === void 0 || i[n.kind] > i[d]) && (d = n.kind);
		}
		if (d === void 0) continue;
		let f = s[s.length - 1];
		f !== void 0 && f.kind === d ? f.to = u : s.push({
			from: l,
			to: u,
			kind: d
		});
	}
	return s;
}
var zn = (e, t, n, r) => Rn(e, t, n, r, In), Bn = (e, t, n, r) => Rn(e, t, n, r, Ln), Vn = /* @__PURE__ */ new Map();
function Hn(e, t, n) {
	let r = `${n}|${e}`, i = Vn.get(r);
	return i === void 0 && (i = new Intl.DateTimeFormat(an(e), t), Vn.set(r, i)), i;
}
function Un(e, t) {
	return Hn(t, {
		hour: "2-digit",
		minute: "2-digit"
	}, "clock").format(/* @__PURE__ */ new Date(e * 1e3));
}
function U(e, t, n) {
	return Wn(e, t, n) ? Un(e, n) : Gn(e, n);
}
function Wn(e, t, n) {
	let r = Hn(n, {
		year: "numeric",
		month: "numeric",
		day: "numeric"
	}, "day");
	return r.format(/* @__PURE__ */ new Date(e * 1e3)) === r.format(/* @__PURE__ */ new Date(t * 1e3));
}
function Gn(e, t) {
	return `${Hn(t, { weekday: "short" }, "week").format(/* @__PURE__ */ new Date(e * 1e3))} ${Un(e, t)}`;
}
var Kn = [
	1 / 12,
	1 / 6,
	1 / 4,
	1 / 2,
	1,
	2,
	3,
	4,
	6
];
function qn(e, t, n) {
	return Kn.find((r) => (t - e) / (r * 3600) <= n) ?? 6;
}
function Jn(e, t, n, r) {
	let i = [], a = /* @__PURE__ */ new Date(e * 1e3);
	if (a.setMinutes(0, 0, 0), n < 1) {
		let o = Math.round(n * 60) * 60, s = Math.floor((t - a.getTime() / 1e3) / o);
		for (let t = 0; t <= Math.min(s, 60); t += 1) {
			let n = a.getTime() / 1e3 + t * o;
			n >= e && i.push({
				at: n,
				label: Un(n, r)
			});
		}
		return i;
	}
	for (let o = 0; o < 27 && a.getTime() / 1e3 <= t; o += 1) {
		let t = a.getTime() / 1e3;
		t >= e && a.getHours() % n === 0 && i.push({
			at: t,
			label: Un(t, r)
		}), a.setHours(a.getHours() + 1);
	}
	return i;
}
function Yn(e, t, n) {
	let r = Math.round(e / 60);
	if (!(r >= 1)) return t("dashboard.chart.duration.less");
	let i = Math.floor(r / 60), a = r % 60, o = {
		h: H(i, n, 0),
		m: H(a, n, 0)
	};
	return t(i === 0 ? "dashboard.chart.duration.minutes" : a === 0 ? "dashboard.chart.duration.hours" : "dashboard.chart.duration.both", o);
}
function Xn(e, t, n, r) {
	let i = /* @__PURE__ */ new Map();
	for (let t of e) i.set(t.kind, (i.get(t.kind) ?? 0) + (t.to - t.from));
	return [...i.entries()].sort((e, t) => t[1] - e[1]).map(([e, i]) => `${t(e)}: ${Yn(i, n, r)}`).join("; ");
}
var Zn = [
	"none",
	"full",
	"full_uncounted",
	"unknown",
	"nodata"
];
function Qn(e, t) {
	return t(`dashboard.chart.state.${Zn.includes(e) ? e : "unknown"}`);
}
function $n(e, t) {
	return t(`dashboard.chart.call.${e}`);
}
function er(e, t, n, r) {
	return Wn(e, t, r) ? `${U(e, n, r)}–${Un(t, r)}` : `${Gn(e, r)}–${Gn(t, r)}`;
}
function tr(e, t, n, r) {
	if (e.gap) return null;
	if (t === "temperature") return e.shortage === null ? null : n(`dashboard.chart.level.${e.shortage >= 1 ? "enough" : e.shortage > 0 ? "little" : "none"}`);
	if (e.askedW === null) return null;
	let i = V(e.askedW, r);
	if (e.thresholdW === null) return n("dashboard.chart.level.no_threshold", { asked: i });
	let a = n("dashboard.chart.level.power", {
		asked: i,
		start: V(e.thresholdW, r)
	}), o = En(e);
	return o === null || Dn(e) ? a : `${a}, ${n(`dashboard.overview.gauge.${o <= 0 ? "ends_at_nothing" : o < 1 ? "ends_under" : "ends_at_start"}`, { power: V(e.endW, r) })}`;
}
function nr(e, t) {
	return t(`dashboard.way.${e === "percent" ? "power" : "temperature"}`);
}
function rr(e, t, n, r, i = e.ways) {
	let a = Number.isFinite(t) ? Math.min(Math.max(t, e.from), e.to) : e.to, o = e.to, s = [], c = Pn(e.levels, a), l = e.levels[c];
	if (l !== void 0) {
		for (let t of i) {
			let i = tr(l, t, n, r), a = (a) => {
				let o = e.levels[a];
				return o !== void 0 && tr(o, t, n, r) === i;
			}, [u, d] = [c, c];
			for (; a(u - 1);) --u;
			for (; a(d + 1);) d += 1;
			let f = er(e.levels[u]?.from ?? l.from, e.levels[d]?.to ?? l.to, o, r);
			s.push({
				label: nr(t, n),
				text: i === null ? n("dashboard.chart.readout.unknown", { range: f }) : n("dashboard.chart.readout.zone", {
					state: i,
					range: f
				})
			});
		}
		!l.gap && l.decidedBy === "vt" && s.push({
			label: null,
			text: n("dashboard.chart.legend.vt")
		});
	}
	for (let t of e.zones) {
		let e = Fn(t.spans, a);
		e !== void 0 && s.push({
			label: t.title,
			text: n("dashboard.chart.readout.zone", {
				state: Qn(e.kind, n),
				range: er(e.from, e.to, o, r)
			})
		});
	}
	let u = Fn(e.call, a);
	return u !== void 0 && s.push({
		label: n("dashboard.chart.readout.call_label"),
		text: n("dashboard.chart.readout.call", {
			state: $n(u.kind, n),
			range: er(u.from, u.to, o, r)
		})
	}), {
		time: U(a, o, r),
		lines: s
	};
}
function ir(e) {
	return [e.time, ...e.lines.map((e) => e.label === null ? e.text : `${e.label}: ${e.text}`)].join(". ");
}
// src/chart.ts
var ar = "vtherm-zone-boiler-demand-chart", or = 12, sr = 12, cr = 240, lr = 640, ur = 170, dr = 140, fr = 110, pr = 36, mr = 3, hr = 1.5, gr = 90, _r = 480, vr = 7.5, yr = 21, br = 2, xr = 6, Sr = 5, Cr = 1.5, wr = 190, Tr = 22, Er = 7, Dr = 8, Or = 8, kr = [
	{
		upTo: 3600,
		step: 60,
		big: 600
	},
	{
		upTo: 21600,
		step: 300,
		big: 1800
	},
	{
		upTo: Infinity,
		step: 900,
		big: 3600
	}
], Ar = 0, W = (e) => Math.round(e * 10) / 10;
function jr(e) {
	return k`<defs>
    <pattern id="${e}-dots" width="4" height="4" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="0.9" class="fill-heat"></circle>
    </pattern>
    <pattern id="${e}-vt" width="6" height="6" patternUnits="userSpaceOnUse">
      <path d="M0 3 H6" class="line-grey"></path>
    </pattern>
  </defs>`;
}
function Mr(e, t, n, r) {
	let i = "", a = !1;
	for (let o of e) {
		let e = t(o);
		e === null ? a = !1 : (i += a ? `V${W(r(e))}H${W(n(o.to))}` : `M${W(n(o.from))} ${W(r(e))}H${W(n(o.to))}`, a = !0);
	}
	return i;
}
function Nr(e, t, n, r, i) {
	let a = "", o = !1;
	for (let s of e) {
		let e = t(s);
		e === null ? (o && (a += `V${W(i)}Z`), o = !1) : (a += o ? `V${W(r(e))}H${W(n(s.to))}` : `M${W(n(s.from))} ${W(i)}V${W(r(e))}H${W(n(s.to))}`, o = !0);
	}
	return o && (a += `V${W(i)}Z`), a;
}
function Pr(e, t) {
	return e === "temperature" && t.length > 1;
}
function Fr(e, t) {
	let n = [];
	for (let r of e) {
		if (!t(r)) continue;
		let e = n[n.length - 1];
		e !== void 0 && e.to === r.from ? e.to = r.to : n.push({
			from: r.from,
			to: r.to
		});
	}
	return n;
}
function Ir(e) {
	return e.reduce((e, t) => e === null || t.to - t.from >= e.to - e.from ? t : e, null);
}
var Lr = C`
  :host {
    display: block;
    min-width: 0;
    --zbd-heat: var(--state-climate-heat-color, var(--warning-color, #ff9800));
    --zbd-grey: var(--secondary-text-color, #727272);
    --zbd-line: var(--divider-color, #cccccc);
    --zbd-ground: var(--ha-card-background, var(--card-background-color, #ffffff));
    color: var(--primary-text-color);
  }
  .plot {
    position: relative;
    min-width: 0;
    outline: none;
  }
  .plot:focus-visible {
    outline: 2px solid var(--primary-color);
    outline-offset: 2px;
  }
  svg {
    display: block;
    max-width: 100%;
    overflow: hidden;
  }
  .fill-heat {
    fill: var(--zbd-heat);
  }
  .line-grey {
    stroke: var(--zbd-grey);
    stroke-width: 1;
    fill: none;
    opacity: 0.7;
  }
  .grid {
    stroke: var(--zbd-line);
    stroke-width: 1;
    fill: none;
  }
  .axis-text {
    fill: var(--secondary-text-color);
    font-size: 11px;
  }
  .level-area {
    fill: var(--zbd-heat);
    opacity: 0.22;
  }
  .level-line {
    stroke: var(--zbd-heat);
    stroke-width: 1.5;
    fill: none;
    stroke-linejoin: round;
  }
  .level-line.dotted {
    stroke-width: 3.5;
    stroke-linecap: round;
    stroke-dasharray: 0.1 6;
  }
  .start {
    stroke: var(--primary-text-color);
    stroke-width: 2.5;
    stroke-dasharray: 9 4;
    fill: none;
  }
  .end {
    stroke: var(--primary-text-color);
    stroke-width: 1.25;
    stroke-dasharray: 4 4;
    fill: none;
  }
  .halo {
    stroke: var(--zbd-ground);
    stroke-width: 4;
    fill: none;
    opacity: 0.85;
  }
  .halo.fine {
    stroke-width: 3;
  }
  .start-text,
  .end-text {
    fill: var(--primary-text-color);
    stroke: var(--zbd-ground);
    stroke-width: 4;
    stroke-linejoin: round;
    paint-order: stroke;
    font-size: 12px;
    font-weight: 600;
  }
  .end-text {
    font-weight: 400;
  }
  .nodata {
    fill: var(--zbd-grey);
    opacity: 0.13;
  }
  .band-vt {
    opacity: 0.9;
  }
  .heat {
    fill: var(--zbd-heat);
  }
  .outline {
    stroke: var(--zbd-heat);
    stroke-width: 1.5;
  }
  .baseline {
    fill: var(--zbd-grey);
  }
  .cursor {
    stroke: var(--primary-text-color);
    stroke-width: 1;
    fill: none;
  }
  .row-label {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0 12px;
    margin: 8px 0 2px;
    font-size: 13px;
    font-weight: 600;
    overflow-wrap: anywhere;
  }
  .row-label span {
    min-width: 0;
  }
  .row-state {
    font-weight: 400;
    color: var(--secondary-text-color);
  }
  .ranges {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin: 0 0 6px;
  }
  .ranges button {
    min-height: 36px;
    padding: 0 14px;
    border: 0;
    border-radius: 999px;
    background: var(--secondary-background-color, rgba(0, 0, 0, 0.06));
    color: var(--primary-text-color);
    font: inherit;
    font-size: 13px;
    font-weight: 600;
    white-space: nowrap;
    cursor: pointer;
  }
  .ranges button[aria-pressed="true"] {
    background: var(--primary-color);
    color: var(--text-primary-color, #ffffff);
  }
  .ranges button:focus-visible {
    outline: 2px solid var(--primary-color);
    outline-offset: 2px;
  }
  .note {
    margin: 0 0 6px;
    font-size: 13px;
    color: var(--secondary-text-color);
  }
  .title {
    margin: 10px 0 4px;
    font-size: 0.9rem;
    font-weight: 600;
  }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 16px;
    margin: 10px 0 0;
    padding: 0;
    list-style: none;
    font-size: 13px;
    color: var(--secondary-text-color);
  }
  .legend.lines {
    margin: 0 0 4px;
  }
  .legend li {
    display: flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
  }
  .sw {
    flex: none;
    box-sizing: border-box;
    width: 22px;
    height: 14px;
    --heat: var(--zbd-heat);
  }
  .sw.full {
    background: var(--heat);
  }
  .sw.uncounted {
    background: radial-gradient(circle, var(--heat) 0 1px, transparent 1.5px) 0 0 / 4px 4px;
    border: 1.5px solid var(--heat);
  }
  .sw.none {
    height: 2px;
    background: var(--zbd-grey);
  }
  .sw.nodata {
    background: var(--zbd-grey);
    opacity: 0.3;
  }
  .sw.vt {
    background: repeating-linear-gradient(0deg, var(--zbd-grey) 0 1px, transparent 1px 6px);
    border: 1px solid var(--zbd-line);
  }
  .sw.line {
    height: 0;
    border-top: 2px solid var(--heat);
  }
  .sw.dotted {
    height: 4px;
    background: radial-gradient(circle, var(--heat) 0 1.7px, transparent 2.2px) 0 0 / 6px 4px;
  }
  .sw.dashed {
    height: 0;
    border-top: 3px dashed var(--primary-text-color);
  }
  .readout ul {
    margin: 0;
    padding: 0;
    list-style: none;
    font-size: 13px;
    line-height: 1.5;
  }
  .about {
    margin: 0 0 4px;
    font-size: 13px;
    color: var(--secondary-text-color);
  }
  .readout li {
    overflow-wrap: anywhere;
  }
  .hint {
    margin: 10px 0 0;
    font-size: 13px;
    color: var(--secondary-text-color);
  }
  .empty {
    margin: 8px 0;
    color: var(--secondary-text-color);
  }
`, Rr = class extends P {
	static {
		this.properties = {
			history: { attribute: !1 },
			language: { attribute: !1 },
			narrow: { attribute: !1 },
			failed: { attribute: !1 },
			compact: { attribute: !1 },
			width: { state: !0 },
			cursor: { state: !0 },
			hours: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.whole = null, this.model = null, this.modelFor = null, this.drawings = /* @__PURE__ */ new Map(), this.cacheKey = [], this.uid = ++Ar, this.history = null, this.language = "en", this.narrow = !1, this.failed = !1, this.compact = !1, this.width = lr, this.cursor = null, this.hours = 6;
	}
	get range() {
		return kn.includes(this.hours) ? this.hours : 6;
	}
	connectedCallback() {
		super.connectedCallback(), typeof ResizeObserver < "u" && (this.observer = new ResizeObserver(() => this.measure()), this.observer.observe(this));
	}
	disconnectedCallback() {
		this.observer?.disconnect(), this.observer = void 0, super.disconnectedCallback();
	}
	measure() {
		let e = Math.floor(this.clientWidth);
		e > 0 && (this.width = Math.max(cr, e));
	}
	willUpdate(e) {
		this.hours = this.range;
		let t = e.has("history") && this.history !== this.modelFor;
		t && (this.modelFor = this.history, this.whole = this.history === null ? null : On(this.history)), (t || e.has("hours")) && (this.model = this.whole === null ? null : Nn(this.whole, this.range)), this.cursor !== null && this.model !== null && this.cursor < this.model.from && (this.cursor = null);
	}
	get slim() {
		return this.narrow || this.width < _r;
	}
	get plotWidth() {
		return this.width - or - sr;
	}
	x(e) {
		let t = this.model;
		return t === null ? or : or + (e - t.from) / (t.to - t.from) * this.plotWidth;
	}
	timeAt(e) {
		let t = this.model, n = this.renderRoot.querySelector(".plot");
		if (t === null || n === null) return null;
		let r = e - n.getBoundingClientRect().left, i = Math.min(1, Math.max(0, (r - or) / this.plotWidth));
		return t.from + i * (t.to - t.from);
	}
	pick(e) {
		let t = this.timeAt(e.clientX);
		t !== null && (this.cursor = t);
	}
	hover(e) {
		e.pointerType === "mouse" && this.pick(e);
	}
	move(e) {
		let t = this.model;
		if (t === null) return;
		let n = this.cursor ?? t.to, r = t.to - t.from, { step: i, big: a } = kr.find((e) => r <= e.upTo) ?? {
			step: 900,
			big: 3600
		}, o = null;
		if (e.key === "ArrowLeft" || e.key === "ArrowDown") o = n - i;
		else if (e.key === "ArrowRight" || e.key === "ArrowUp") o = n + i;
		else if (e.key === "PageDown") o = n - a;
		else if (e.key === "PageUp") o = n + a;
		else if (e.key === "Home") o = t.from;
		else if (e.key === "End") o = t.to;
		else if (e.key === "Escape") {
			this.cursor = null;
			return;
		}
		o !== null && (e.preventDefault(), this.cursor = Math.min(t.to, Math.max(t.from, o)));
	}
	verticals(e, t, n) {
		return this.ticks(e).map((e) => k`<line class="grid" x1=${W(this.x(e.at))} x2=${W(this.x(e.at))} y1=${t} y2=${n}></line>`);
	}
	ticks(e) {
		return Jn(e.from, e.to, qn(e.from, e.to, this.slim ? 4 : 6), this.language);
	}
	noData(e, t, n) {
		let r = this.x(e.from), i = Math.max(hr, this.x(e.to) - r), a = B(this.language)("dashboard.chart.legend.nodata");
		return k`<rect class="nodata" x=${W(r)} y=${t} width=${W(i)} height=${n}></rect>
      ${i < gr ? j : k`<text class="axis-text" x=${W(r + i / 2)} y=${W(t + n / 2 + 4)} text-anchor="middle">${a}</text>`}`;
	}
	cursorLine(e, t) {
		if (this.cursor === null) return j;
		let n = W(this.x(this.cursor));
		return k`<line class="cursor" x1=${n} x2=${n} y1=${e} y2=${t}></line>`;
	}
	levelsChart(e, t, n) {
		let r = this.compact ? fr : this.slim ? dr : ur, i = Dr, a = r - Or, o = this.cached("levels", () => {
			let r = (e) => a - e / nn * (a - i), o = (e) => this.x(e), s = `zbd${this.uid}-levels`, c = (a - i) / nn, l = (e) => (t.includes("percent") ? En(e) : null) || null, u = (e) => {
				let t = l(e);
				return t === null || t >= 1 ? null : Math.max(Math.min(t, 1 - xr / c), Sr / c);
			}, d = (e) => (t) => {
				let n = Tn(t, e), r = e === "percent" ? u(t) : null;
				return n === null ? null : r === null ? Math.min(n, nn) : n < (l(t) ?? 0) ? Math.min(n, r - Cr / c) : Math.min(Math.max(n, r), nn);
			}, f = Fr(e.levels, (e) => e.gap || e.askedW === null && e.shortage === null && e.decidedBy !== "vt"), p = (e) => !e.gap && e.decidedBy === "plugin" && (e.shortage !== null || e.thresholdW !== null), m = Mr(e.levels, (e) => p(e) ? 1 : null, o, r), ee = Mr(e.levels, u, o, r), h = this.width - sr, g = yr / c, _ = n("dashboard.chart.start_label"), v = (n, r) => {
				let i = n === null ? -1 : e.levels.findIndex((e) => e.from >= n.from), a = e.levels[i];
				if (n === null || a === void 0) return null;
				let s = _.length * vr, l = t.map(d), u = (t, r, i, a) => {
					let [u, d] = [o(r.from) + 6, o(r.from) + 6 + s];
					if (d > h) return Infinity;
					let f = i === "over" ? 1 : 1 - g, p = Math.max(0, d - o(n.to));
					for (let n of l) {
						let r = null;
						for (let i = t; p < a && i < e.levels.length; i += 1) {
							let t = e.levels[i];
							if (t === void 0 || o(t.from) >= d) break;
							let a = n(t);
							a !== null && a > f + 1e-6 && a < f + g - 1e-6 && (p += Math.max(0, Math.min(o(t.to), d) - Math.max(o(t.from), u))), a !== null && r !== null && (p += Math.max(0, Math.min(Math.max(a, r), f + g) - Math.max(Math.min(a, r), f) - 1e-6) * c), r = a;
						}
					}
					return p;
				}, f = {
					one: a,
					side: r[0] ?? "over",
					hides: Infinity
				};
				for (let t of r) {
					let r = -Infinity;
					for (let a = i; f.hides > 0 && a < e.levels.length; a += 1) {
						let i = e.levels[a];
						if (i === void 0 || i.from >= n.to) break;
						if (o(i.from) - r < br) continue;
						r = o(i.from);
						let s = u(a, i, t, f.hides);
						s < f.hides && (f = {
							one: i,
							side: t,
							hides: s
						});
					}
				}
				return f;
			}, y = (e, t, n, i) => {
				if (n === null) return j;
				let a = W(o(n.one.from)) + 6, s = a + t.length * vr <= h;
				return k`<text class=${e} x=${s ? a : h} text-anchor=${s ? "start" : "end"} y=${W(r(i) + (n.side === "over" ? -7 : 16))}>${t}</text>`;
			}, b = Fr(e.levels, (e) => l(e) !== null), x = v(Ir(Fr(e.levels, p)), b.length === 0 ? ["over", "under"] : ["over"]), S = n(`dashboard.chart.${t.length > 1 ? "end_label_power" : e.levels.some(Dn) ? "end_label_together" : "end_label"}`), te = b.find((e) => x !== null && e.from <= x.one.from && o(e.to) >= o(x.one.from) + 6 + S.length * vr), ne = Ir(b), re = te === void 0 ? e.levels.find((e) => ne !== null && e.from >= ne.from) : x?.one, ie = re === void 0 ? 1 : u(re) ?? 1, ae = y("start-text", _, x, 1), oe = y("end-text", S, re === void 0 ? null : {
				one: re,
				side: ie < g ? "over" : "under"
			}, ie), se = Fr(e.levels, (e) => !e.gap && e.askedW !== null && e.thresholdW === null && e.shortage === null), ce = (e) => o(e.to) - o(e.from) < wr ? j : k`<text class="axis-text" x=${W((o(e.from) + o(e.to)) / 2)} y=${W((i + a) / 2 + 4)} text-anchor="middle">${n("dashboard.overview.gauge.no_threshold")}</text>`, le = e.levels.filter((e) => !e.gap && e.decidedBy === "vt");
			return k`${jr(s)}
      <line class="grid" x1=${or} x2=${this.width - sr} y1=${W(r(0))} y2=${W(r(0))}></line>
      ${this.verticals(e, i, a)}
      ${f.map((e) => this.noData(e, i, a - i))}
      ${le.map((e) => k`<rect class="band-vt" x=${W(o(e.from))} y=${i} width=${W(Math.max(.6, o(e.to) - o(e.from)))} height=${a - i} fill="url(#${s}-vt)"></rect>`)}
      ${se.map(ce)}
      ${t.map((n) => Pr(n, t) ? k`<path class="level-line dotted" d=${Mr(e.levels, d(n), o, r)}></path>` : k`<path class="level-area" d=${Nr(e.levels, d(n), o, r, r(0))}></path>
              <path class="level-line" d=${Mr(e.levels, d(n), o, r)}></path>`)}
      ${ee === "" ? j : k`<path class="halo fine" d=${ee}></path><path class="end" d=${ee}></path>`}
      <path class="halo" d=${m}></path>
      <path class="start" d=${m}></path>
      ${oe} ${ae}`;
		});
		return O`<svg
      width=${this.width}
      height=${r}
      viewBox="0 0 ${this.width} ${r}"
      role="img"
      aria-label=${n(this.compact ? "dashboard.chart.levels_aria_compact" : "dashboard.chart.levels_aria")}
    >
      ${o} ${this.cursorLine(i, a)}
    </svg>`;
	}
	bar(e, t, n, r) {
		let i = (t) => {
			let n = W(this.x(t.from)), r = W(Math.max(hr, this.x(t.to) - this.x(t.from)));
			switch (t.kind) {
				case "full":
				case "heat": return k`<rect class="heat" x=${n} y=${mr} width=${r} height=${30}></rect>`;
				case "full_uncounted": return k`<rect class="outline" x=${n} y=${mr} width=${r} height=${30} fill="url(#${e}-dots)"></rect>`;
				case "vt": return k`<rect x=${n} y=${mr} width=${r} height=${30} fill="url(#${e}-vt)"></rect>`;
				case "none":
				case "idle": return k`<rect class="baseline" x=${n} y=${31} width=${r} height="2"></rect>`;
				default: return this.noData(t, mr, 30);
			}
		}, a = this.cached(e, () => ({
			label: r(),
			body: k`${jr(e)} ${this.verticals(n, 0, pr)} ${t().map(i)}`
		}));
		return O`<svg
      width=${this.width}
      height=${pr}
      viewBox="0 0 ${this.width} ${pr}"
      role="img"
      aria-label=${a.label}
    >
      ${a.body} ${this.cursorLine(0, pr)}
    </svg>`;
	}
	axis(e, t) {
		let n = this.width - sr;
		return this.cached(`axis|${t}`, () => {
			let r = (e) => Math.max(44, (e.length / 2 + t.length) * Er + 8), i = this.ticks(e).filter((e) => this.x(e.at) < n - r(e.label));
			return O`<svg width=${this.width} height=${Tr} viewBox="0 0 ${this.width} ${Tr}" aria-hidden="true">
        ${i.map((e) => {
				let t = this.x(e.at) < e.label.length * Er / 2;
				return k`<text class="axis-text" x=${t ? 0 : W(this.x(e.at))} y="14" text-anchor=${t ? "start" : "middle"}>${e.label}</text>`;
			})}
        <text class="axis-text" x=${n} y="14" text-anchor="end">${t}</text>
      </svg>`;
		});
	}
	lineMarks(e, t) {
		return e.map((n) => O`<li><span class="sw ${Pr(n, e) ? "dotted" : "line"}"></span>${nr(n, t)}</li>`);
	}
	legend(e, t, n) {
		let r = (e, t) => t ? O`<li><span class="sw ${e}"></span>${n(`dashboard.chart.legend.${e}`)}</li>` : j, i = (t) => e.zones.some((e) => e.spans.some((e) => e.kind === t)), a = i("unknown") || i("nodata") || e.call.some((e) => e.kind === "nodata") || e.levels.some((e) => e.gap);
		return O`<h4 class="title">${n("dashboard.chart.legend.title")}</h4>
    <ul class="legend" aria-label=${n("dashboard.chart.legend.title")}>
      ${this.lineMarks(t, n)}
      ${r("full", i("full"))} ${r("uncounted", i("full_uncounted"))} ${r("none", i("none"))}
      ${r("nodata", a)} ${r("vt", e.levels.some((e) => !e.gap && e.decidedBy === "vt"))}
    </ul>`;
	}
	readout(e, t, n) {
		if (this.cursor === null) return O`<p class="hint">${n("dashboard.chart.hint")}</p>`;
		let r = rr(e, this.cursor, n, this.language, t);
		return O`<div class="readout">
      <h4 class="title time">${n("dashboard.chart.readout.title", { time: r.time })}</h4>
      <p class="about">${n("dashboard.chart.readout.note")}</p>
      <ul>
      ${r.lines.map((e) => O`<li>${e.label === null ? "" : O`<strong>${e.label}:</strong> `}${e.text}</li>`)}
      </ul>
    </div>`;
	}
	sync(e) {
		let t = [
			e,
			this.width,
			this.narrow,
			this.language,
			this.compact
		];
		(t.length !== this.cacheKey.length || t.some((e, t) => e !== this.cacheKey[t])) && (this.cacheKey = t, this.drawings.clear());
	}
	cached(e, t) {
		if (this.drawings.has(e)) return this.drawings.get(e);
		let n = t();
		return this.drawings.set(e, n), n;
	}
	ranges(e) {
		return O`<div class="ranges" role="group" aria-label=${e("dashboard.chart.range")}>
      ${kn.map((t) => O`<button type="button" aria-pressed=${this.range === t ? "true" : "false"} @click=${() => this.hours = t}>
            ${e("dashboard.chart.duration.hours", { h: H(t, this.language, 0) })}
          </button>`)}
    </div>`;
	}
	render() {
		let e = B(this.language), t = this.model, n = this.whole;
		if (t === null || n === null) return O``;
		if (t.empty) return O`<p class="empty">${e("dashboard.chart.empty")}</p>`;
		this.sync(t);
		let r = Math.max(1, Math.floor(this.plotWidth)), i = Date.now() / 1e3, a = this.failed ? U(t.to, i, this.language) : e("dashboard.chart.now"), o = this.cursor ?? t.to, s = this.cursor === null ? U(t.to, i, this.language) : U(o, t.to, this.language), c = (e, n, r, i, a) => O`<div class="row-label"><span>${r}</span><span class="row-state">${s}: ${i}</span></div>
        ${this.bar(e, n, t, () => `${r}: ${a()}`)}`, l = () => c(`zbd${this.uid}-call`, () => Bn(t.call, t.from, t.to, r), e("dashboard.chart.call_row"), $n(Fn(t.call, o)?.kind ?? "nodata", e), () => Xn(t.call, (t) => $n(t, e), e, this.language));
		if (this.compact) return O`<h4 class="title">${e("dashboard.chart.levels_title")}</h4>
        ${t.ways.length < 2 ? j : O`<ul class="legend lines">${this.lineMarks(t.ways, e)}</ul>`}
        ${this.levelsChart(t, t.ways, e)} ${l()} ${this.axis(t, a)}`;
		let u = t.from > t.to - this.range * 3600 + 60;
		return O`
      ${this.ranges(e)}
      ${u ? O`<p class="about">${e("dashboard.chart.since", { time: U(jn(n), t.to, this.language) })}</p>` : j}
      ${this.failed ? O`<p class="note">${e("dashboard.chart.failed", { time: a })}</p>` : j}
      <div
        class="plot"
        tabindex="0"
        role="slider"
        aria-label=${e("dashboard.chart.slider")}
        aria-valuemin=${t.from}
        aria-valuemax=${t.to}
        aria-valuenow=${o}
        aria-valuetext=${ir(rr(n, o, e, this.language, t.ways))}
        @click=${this.pick}
        @pointermove=${this.hover}
        @keydown=${this.move}
      >
        <h4 class="title">${e("dashboard.chart.levels_title")}</h4>
        ${this.levelsChart(t, t.ways, e)}
        ${t.zones.length === 0 ? j : O`<h4 class="title">${e("dashboard.chart.zones_title")}</h4>`}
        ${t.zones.map((n, i) => c(`zbd${this.uid}-z${i}`, () => zn(n.spans, t.from, t.to, r), n.title, Qn(Fn(n.spans, o)?.kind ?? "unknown", e), () => Xn(n.spans, (t) => Qn(t, e), e, this.language)))}
        ${l()}
        ${this.axis(t, a)}
      </div>
      ${this.readout(n, t.ways, e)} ${this.legend(t, t.ways, e)}
    `;
	}
	static {
		this.styles = Lr;
	}
};
function zr() {
	customElements.get("vtherm-zone-boiler-demand-chart") || customElements.define(ar, Rr);
}
// src/wording.ts
var Br = {
	calls: ["flame", "heat"],
	adds: ["flame", "heat"],
	held_open: ["pause", "idle"],
	warm: ["pause", "idle"],
	quiet: ["pause", "idle"],
	no_way: ["warning", "warning"],
	closed: ["warning", "warning"],
	opening_unknown: ["warning", "warning"],
	unsure: ["warning", "warning"],
	no_percent: ["warning", "warning"],
	no_power: ["warning", "warning"]
}, Vr = [
	"alone",
	"together",
	"lasting"
], Hr = {
	nothing: ["pause", "idle"],
	below_limit: ["pause", "idle"],
	not_alone: ["warning", "warning"],
	too_short: ["pause", "idle"],
	not_open: ["pause", "idle"],
	resting: ["pause", "idle"],
	held_off: ["pause", "idle"],
	all_silent: ["warning", "warning"],
	opening_unknown: ["warning", "warning"],
	no_zone_data: ["warning", "warning"]
}, Ur = "—", Wr = /\{\w+\}/, Gr = "entity.binary_sensor.heat_call.state_attributes.reason.state.", Kr = "entity.sensor.zone_request.state_attributes.role.state.", qr = "entity.sensor.zone_request.state_attributes.problem.state.";
function Jr(e, t, n) {
	let r = e(t, n);
	return r === t || Wr.test(r) ? null : r;
}
function Yr(e, t, n, r = 0) {
	return e === null ? Ur : H(e, t, n, r);
}
function Xr(e, t, n, r, i = 0) {
	return e === null ? Ur : `${H(e, n, r, i)}\u00a0${t}`.trim();
}
function Zr(e, t) {
	return Jr(e, `${qr}${t}`) ?? e("dashboard.problem_unknown");
}
function Qr(e, t, n) {
	return Jr(e, `issues.${t}.title`, n) ?? e("dashboard.repair_unknown");
}
function G(e, t, n) {
	return {
		icon: e,
		text: n,
		tone: t
	};
}
function $r(e, t) {
	let n = t(`dashboard.${e.kind}`);
	return e.kind === "not_running" ? G("warning", "warning", n) : G("unknown", "unknown", n);
}
function ei(e, t, n, r) {
	if (e.way === "percent") return e.power_w === null ? n("dashboard.overview.zone.power_missing") : e.asked_w === null ? null : n("dashboard.overview.zone.asked", {
		asked: V(e.asked_w, r),
		power: V(e.power_w, r)
	});
	if (e.shortfall === null) return null;
	let i = Xr(Math.abs(e.shortfall), t.unit, r, 2);
	return e.shortfall > 0 ? n("dashboard.overview.zone.missing", { lack: i }) : e.shortfall < 0 ? n("dashboard.overview.zone.above", { over: i }) : n("dashboard.overview.zone.at");
}
function ti(e, t, n) {
	if (!e.may_call) return null;
	if (e.way === "temperature") return e.own_limit === null ? null : Xr(e.own_limit, t.unit, n, 2);
	if (e.way !== "percent" || e.own_limit_w === null) return null;
	let r = t.house?.threshold_w ?? null;
	return r !== null && e.own_limit_w >= r ? null : V(e.own_limit_w, n);
}
function ni(e, t, n, r) {
	return e.way !== "percent" || e.power_w === null ? ei(e, t, n, r) : e.asked_w === null ? null : V(e.asked_w, r);
}
function ri(e) {
	let t = (e) => (e.way === "percent" ? e.asked_w : e.fill) ?? 0, n = (e) => e.way === "percent" ? 0 : 1;
	return e.filter(R).sort((e, r) => n(e) - n(r) || t(r) - t(e));
}
function ii(e) {
	let t = e.filter((e) => !R(e)), n = (e) => t.filter((t) => t.role === e);
	return {
		counted: ri(e),
		closed: n("closed"),
		openingUnknown: n("opening_unknown"),
		heldOpen: n("held_open"),
		silent: n("unsure"),
		noWay: n("no_way"),
		noPercent: n("no_percent"),
		noPower: n("no_power"),
		notAlone: e.filter((e) => !e.may_call),
		unreadable: n("unreadable")
	};
}
function ai(e, t, n, r) {
	let i = [];
	if (e.role !== null && e.role !== "unreadable" && t.reason !== "evaluation_failed") {
		let a = (e) => Xr(e, t.unit, r, 2);
		e.temperature !== null && i.push(a(e.temperature)), e.setpoint !== null && e.blocked !== "zone_off" && i.push(n("dashboard.overview.zone.setpoint", { setpoint: a(e.setpoint) }).replaceAll(" ", "\xA0"));
	}
	return i.length === 0 ? n("dashboard.overview.zone.unknown") : i.join(", ");
}
function oi(e) {
	return e.length > 0 && e.every((e) => e.blocked === "zone_off");
}
function si(e) {
	let t = e.filter((e) => e.state === "asks");
	return t.length === 1 && t[0]?.may_call === !1;
}
function ci(e, t, n) {
	let r = e.reason, i = r === "evaluation_failed", a = r === "vt_not_readable", o = Jr(n, `${Gr}${r}`);
	if (e.answer === "heat") {
		let e;
		return e = Vr.includes(r) && o !== null ? o : n(i ? "dashboard.house.why.last_failed" : a ? "dashboard.house.why.last_blind" : "dashboard.house.why.unknown"), {
			head: G("flame", "heat", n("dashboard.house.head.heat")),
			why: e
		};
	}
	if (e.answer === "idle") {
		let s = Object.hasOwn(Hr, r) ? Hr[r] : void 0, [c, l] = s ?? ["warning", "warning"], u;
		if (u = i ? n("dashboard.house.why.last_failed") : a ? n("dashboard.house.why.last_blind") : s === void 0 || o === null ? n("dashboard.house.why.unknown") : o, r === "nothing") {
			if (oi(e.zones)) u = n("dashboard.house.why.all_off");
			else if (t) return {
				head: G(c, l, n("dashboard.house.head.not_called")),
				why: n("dashboard.house.why.none_readable_asks")
			};
			return {
				head: G(c, l, n("dashboard.house.head.no_heat")),
				why: u
			};
		}
		return r === "no_zone_data" && e.zones.length === 0 && (u = n("dashboard.house.why.no_zone")), (r === "below_limit" || r === "not_alone" || r === "too_short" || r === "not_open") && si(e.zones) && ([c, l] = ["warning", "warning"], u = n("dashboard.house.why.only_not_alone")), {
			head: G(c, l, n("dashboard.house.head.not_called")),
			why: u
		};
	}
	let s;
	return s = n(i ? "dashboard.house.why.defer_failed" : a ? "dashboard.house.why.defer_blind" : r === "bad_params" ? "dashboard.house.why.defer_bad_params" : r === "no_clock" ? "dashboard.house.why.defer_no_clock" : "dashboard.house.why.defer_other"), {
		head: G("unknown", "unknown", n("dashboard.house.head.defer")),
		why: s
	};
}
function li(e, t) {
	switch (e) {
		case "active": return G("check", "idle", t("dashboard.house.control.active"));
		case "waiting": return G("unknown", "unknown", t("dashboard.house.control.waiting"));
		case "unsupported":
		case "taken":
		case "not_configured": return G("warning", "warning", t(`dashboard.house.control.${e}`));
		default: return G("unknown", "unknown", t("dashboard.house.control.unknown"));
	}
}
function ui(e, t, n) {
	let r = [];
	if (e.state === "on" ? r.push(G("flame", "heat", t("dashboard.house.boiler.on"))) : e.state === "off" ? r.push(G("pause", "idle", t("dashboard.house.boiler.off"))) : r.push(G("unknown", "unknown", t("dashboard.house.boiler.unknown"))), e.notReady && r.push(G("warning", "warning", t("dashboard.house.boiler.not_ready"))), e.startsIn !== null && e.startsIn > 0) {
		let i = H(Math.round(e.startsIn), n, 0), a = t("dashboard.house.boiler.starts_in", { n: i }).replace(`${i} `, `${i}\u00a0`);
		r.push(G("pause", "idle", a));
	}
	return r;
}
function di(e) {
	return e.way === "percent" ? "power" : "temperature";
}
function fi(e, t, n) {
	return e.way !== "temperature" || e.to_end === null ? null : Xr(e.to_end, t.unit, n, 2);
}
function pi(e, t, n, r, i = {}) {
	return t === null ? [] : [t > 0 ? n(e, {
		...i,
		power: V(t, r)
	}) : n(`${e}_nothing`, i)];
}
function mi(e, t, n, r) {
	let i = { zone: e.title };
	if (e.way === "percent") return pi("dashboard.house.end.power", e.end_w, n, r, i);
	if (!e.holds) return [n("dashboard.house.end.along", i)];
	if (!e.may_call) return [n("dashboard.house.end.others", i)];
	let a = fi(e, t, r);
	return [a === null ? n("dashboard.house.end.unknown", i) : n("dashboard.house.end.temperature", {
		...i,
		left: a
	})];
}
function hi(e) {
	return e.house?.ran === !0 && e.reason !== "held_off";
}
function gi(e, t, n) {
	let r = e.zones.filter((e) => e.member !== null);
	return e.house?.ran === !0 ? hi(e) ? [...pi("dashboard.house.end.together", e.house.end_w, t, n), ...r.flatMap((r) => mi(r, e, t, n))] : [] : r.length > 0 ? [t("dashboard.house.limits.taken_back")] : [];
}
function _i(e, t, n) {
	let r = [];
	e.countThreshold !== null && e.countThreshold > 0 && r.push(t("dashboard.house.vt_limits.devices", {
		count: Yr(e.count, n, 0),
		n: H(e.countThreshold, n, 2)
	})), e.powerThreshold !== null && e.powerThreshold > 0 && r.push(t("dashboard.house.vt_limits.power", {
		p: e.power === null ? Ur : `${H(e.power, n, 2)}\u00a0${e.powerUnit}`.trim(),
		m: H(e.powerThreshold, n, 2)
	}));
	let i = t("dashboard.house.vt_limits.head");
	return G("warning", "warning", r.length === 0 ? i : `${i}: ${r.join("; ")}`);
}
function vi(e, t) {
	return Array.isArray(e.callers) ? e.callers.length === 0 ? t("dashboard.house.vt_callers.none") : t("dashboard.house.vt_callers.heating", { names: e.callers.join(", ") }) : null;
}
function yi(e, t, n, r) {
	let i = ui(t, n, r);
	if (e.kind !== "view") return {
		repairs: [],
		head: $r(e, n),
		why: null,
		decides: null,
		boiler: i,
		limits: [],
		vtLimits: e.kind === "not_running" && t.present ? _i(t, n, r) : null,
		vtCallers: e.kind === "not_running" && t.present ? vi(t, n) : null,
		zones: null
	};
	let a = e.view, o = a.reason === "evaluation_failed" ? null : ii(a.zones), { head: s, why: c } = ci(a, o !== null && [
		o.unreadable,
		o.silent,
		o.noWay,
		o.noPercent,
		o.noPower
	].some((e) => e.length > 0), n), l = a.control === "active" || a.control === "waiting", u = a.house !== null && a.control === "active" && a.answer !== "defer" && o !== null ? gi(a, n, r) : [], d = a.control === "unsupported" || a.answer === "defer" && l;
	return {
		repairs: a.issues.map((e) => Qr(n, e.key, e.placeholders)),
		head: s,
		why: c,
		decides: a.answer === "defer" && a.control === "active" ? null : li(a.control, n),
		boiler: i,
		limits: u,
		vtLimits: d && t.present ? _i(t, n, r) : null,
		vtCallers: d && t.present ? vi(t, n) : null,
		zones: o === null ? null : {
			counted: o.counted.map((e) => {
				let t = ni(e, a, n, r);
				return t === null ? e.title : `${e.title} (${t})`;
			}),
			total: a.zones.length,
			closed: o.closed.map((e) => e.title),
			openingUnknown: o.openingUnknown.map((e) => e.title),
			heldOpen: o.heldOpen.map((e) => e.title),
			silent: o.silent.map((e) => e.title),
			noWay: o.noWay.map((e) => e.title),
			noPercent: o.noPercent.map((e) => e.title),
			noPower: o.noPower.map((e) => e.title),
			notAlone: o.notAlone.map((e) => e.title),
			unreadable: o.unreadable.map((e) => e.title)
		}
	};
}
function bi(e, t, n, r) {
	if (e.way === "percent") return e.power_w === null ? n("dashboard.zone.power_missing") : e.asked_w === null ? null : n("dashboard.zone.asked", {
		asked: V(e.asked_w, r),
		power: V(e.power_w, r)
	});
	if (e.shortfall === null) return null;
	let i = Xr(Math.abs(e.shortfall), t.unit, r, 2);
	return e.shortfall > 0 ? n("dashboard.zone.lack", { lack: i }) : e.shortfall < 0 ? n("dashboard.zone.above", { over: i }) : n("dashboard.zone.at");
}
function xi(e, t, n, r) {
	if (e.way === null) return [];
	if (t.house !== null && hi(t) && e.holds) {
		if (e.way === "percent") return [...pi("dashboard.zone.until_together", t.house.end_w, n, r), ...pi("dashboard.zone.until_power", e.end_w, n, r)];
		if (!e.may_call) return [n("dashboard.zone.until_others")];
		let i = fi(e, t, r);
		return i === null ? [] : [n("dashboard.zone.until_temperature", { left: i })];
	}
	let i = [], a = ti(e, t, r);
	if (e.way === "percent" && t.house !== null && t.answer !== "defer") {
		let e = t.house.threshold_w;
		e === null ? a === null && i.push(n("dashboard.zone.no_threshold")) : i.push(n("dashboard.zone.together", { power: V(e, r) }));
	}
	return e.may_call ? a !== null && i.push(n(`dashboard.zone.alone_${di(e)}`, { limit: a })) : i.push(n("dashboard.zone.not_alone")), i;
}
function Si(e, t) {
	if (e.role !== "adds" || e.member !== null) return !1;
	if (e.way !== "percent") return (e.fill ?? 0) <= 0;
	let n = t.zones.some((t) => t !== e && t.way === "percent" && R(t));
	return !R(e) || !e.may_call && !n;
}
function Ci(e, t, n, r) {
	if (e.kind !== "view") return {
		head: $r(e, n),
		why: [],
		limits: [],
		note: null
	};
	let i = e.view, a = i.control === "active" && i.answer !== "defer" ? null : n("dashboard.zone.note"), o = (e) => ({
		head: e,
		why: [],
		limits: [],
		note: a
	});
	if (i.reason === "evaluation_failed") return o(G("unknown", "unknown", n("dashboard.zone.failed")));
	let s = i.zones.find((e) => e.id === t);
	if (s === void 0) return i.others.includes(t) ? o(G("pause", "idle", n("dashboard.zone.others"))) : o(G("unknown", "unknown", n("dashboard.zone.neither")));
	let c = s.problem === null ? [] : [Zr(n, s.problem)];
	if (s.role === null || s.role === "unreadable") return {
		...o(G("unknown", "unknown", n("dashboard.zone.unknown"))),
		why: c
	};
	if (s.state === "skipped") {
		let e = s.blocked === "window_open" || s.blocked === "cooling";
		return {
			...o(G("pause", "idle", n(`dashboard.zone.${s.blocked === "zone_off" ? "off" : e ? s.blocked : "skipped"}`))),
			why: c
		};
	}
	let l = Object.hasOwn(Br, s.role) ? Br[s.role] : void 0, u = Jr(n, `${Kr}${s.role}`);
	if (l === void 0 || u === null) return {
		...o(G("unknown", "unknown", n("dashboard.zone.role_unknown"))),
		why: c
	};
	let [d, f] = Si(s, i) ? ["pause", "idle"] : l, p = bi(s, i, n, r), m = p === null ? c : [p, ...c], ee = i.reason === "held_off" ? n("dashboard.zone.held_off") : null;
	return {
		head: G(d, f, u),
		why: m,
		limits: xi(s, i, n, r),
		note: a ?? ee
	};
}
// src/gauge.ts
var wi = 2;
function Ti(e, t, n) {
	let r = e.house;
	if (r === null || e.answer === "defer" || e.reason === "no_zone_data" || e.reason === "vt_not_readable") return null;
	let i = t.filter((e) => e.state !== "skipped");
	if (i.length === 0) return 0;
	let a = n === "percent" ? r.asked_w : r.shortage_fill;
	return a === null || i.every((e) => e.state === null) || a <= 0 && n === "percent" && i.some((e) => e.role === "no_power" && e.asked_w === null) ? null : Math.max(0, a);
}
function Ei(e, t, n, r) {
	let i = e.zones.filter((e) => e.way === t), a = Ti(e, i, t), o = e.control === "active", s = hi(e), c = (e, t) => n(`dashboard.overview.gauge.${e}`, t), l = n(`dashboard.way.${t === "percent" ? "power" : "temperature"}`), u = e.house?.threshold_w ?? null, d = t === "percent" ? u : 1, f = i.reduce((e, t) => e + (t.power_w ?? 0), 0), p = d === null ? 1 / Math.max(f, a ?? 0, 1) : 1 / (wi * d), m = e.answer === "defer" ? null : e.house?.hysteresis_w ?? null, ee = s && (e.house?.end_w ?? null) === null, h = t === "temperature" || u === null || m === null || ee ? null : Math.max(u - m, 0), g = s && i.some((e) => e.holds), _, v;
	if (a === null) _ = c("unknown"), v = _;
	else if (t === "percent") _ = V(a, r), v = _;
	else {
		let e = a >= 1 ? "enough" : "little";
		g ? e = "warming" : a === 0 && !i.some((e) => e.state === "asks") && (e = "nobody"), _ = c(e), v = c(`${e}_said`);
	}
	let y = o && d !== null ? d * p : null, b = y !== null && h !== null && h > 0 && h < (u ?? 0) ? Math.max(Math.min(h * p, y - Mi), 0) : null, x = a === null ? null : Math.min(1, a * p);
	x !== null && a !== null && b !== null && h !== null && (x = a < h ? Math.min(x, b) : Math.max(x, b));
	let S = [];
	if (o) {
		if (t === "temperature") S.push({
			line: "start",
			text: c("start_temperature")
		}), g && S.push({
			line: null,
			text: c("ran")
		});
		else if (u !== null) {
			let t = i.some((t) => ti(t, e, r) !== null);
			S.push({
				line: "start",
				text: c(t ? "start_together" : "start_power", { power: V(u, r) })
			});
			let n = s && e.zones.some((e) => e.holds && (e.way === "temperature" || e.end_w !== null)), a = null;
			h !== null && n ? a = h > 0 ? "ends_together" : null : h !== null && (a = h <= 0 ? "ends_at_nothing" : h < u ? "ends_under" : "ends_at_start"), a !== null && S.push({
				line: b === null ? null : "end",
				text: c(a, { power: V(h, r) })
			});
		} else e.answer !== "defer" && S.push({
			line: null,
			text: c("no_threshold")
		});
	}
	let te = S.length === 0 ? null : S.map((e) => e.text).join(", "), ne = t === "temperature" ? o && g ? c("ran") : null : te;
	return {
		way: t,
		title: l,
		filled: x,
		start: y,
		end: b,
		value: _,
		captions: S,
		caption: te,
		label: `${l}: ${[v, ...ne === null ? [] : [ne]].join("; ")}`
	};
}
function Di(e, t, n) {
	if (e.house === null || e.reason === "evaluation_failed") return null;
	let r = ["percent", "temperature"].filter((t) => e.zones.some((e) => e.way === t));
	return r.length === 0 ? null : {
		heading: t(`dashboard.overview.${hi(e) && e.control === "active" ? "until" : "near"}`),
		list: r.map((r) => Ei(e, r, t, n)),
		why: e.control === "active" ? null : li(e.control, t).text
	};
}
function Oi(e) {
	return e !== null && e.list.some((e) => e.filled !== null) ? e : null;
}
function ki(e, t, n) {
	let r = Math.PI * (1 - Math.min(1, Math.max(0, e)));
	return {
		x: t + n * Math.cos(r),
		y: t - n * Math.sin(r)
	};
}
var Ai = 100, ji = 78, Mi = 8 / (Math.PI * ji), Ni = [
	{
		upTo: 5,
		size: "big"
	},
	{
		upTo: 6,
		size: "big words"
	},
	{
		upTo: 9,
		size: "big long"
	},
	{
		upTo: Infinity,
		size: "big longest"
	}
];
function Pi(e) {
	let t = (e, t) => {
		let [n, r] = [ki(e, Ai, ji), ki(t, Ai, ji)];
		return `M${n.x} ${n.y}A${ji} ${ji} 0 0 1 ${r.x} ${r.y}`;
	}, n = e.filled ?? 0, r = (e, t, n) => {
		let r = ki(e, Ai, 71 - n), i = ki(e, Ai, 85 + n);
		return k`<line class=${t} x1=${r.x} y1=${r.y} x2=${i.x} y2=${i.y}></line>`;
	}, i = Ni.find((t) => e.value.length <= t.upTo)?.size ?? "big";
	return O`<div class="gauge-one">
    <p class="gauge-title" aria-hidden="true">${e.title}</p>
    <svg class="gauge" viewBox="0 6 200 100" role="img" aria-label=${e.label}>
      <path class="track" d=${t(0, 1)}></path>
      ${n <= 0 ? j : k`<path class="filled" d=${t(0, n)}></path>`}
      ${e.end === null ? j : k`${r(e.end, "end-halo", 2)}${r(e.end, "end", 2)}`}
      ${e.start === null ? j : k`${r(e.start, "halo", 6)}${r(e.start, "start", 6)}`}
      <text class=${i} x=${Ai} y="90" text-anchor="middle">${e.value}</text>
    </svg>
    ${e.captions.length === 0 ? j : O`<p class="grey small gauge-caption" aria-hidden="true">
          ${e.captions.map((e) => O`<span>${e.line === null ? j : O`<i class=${e.line}></i>`}${e.text}</span> `)}
        </p>`}
  </div>`;
}
function Fi(e, t = !0) {
	return O`<div class="gauges">${e.list.map(Pi)}</div>
    ${e.why === null || !t ? j : O`<p class="grey small why">${e.why}</p>`}`;
}
var Ii = C`
  .gauges {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 170px), 1fr));
    gap: 12px 24px;
    margin-bottom: 8px;
    min-width: 0;
  }
  .gauge-one {
    min-width: 0;
    text-align: center;
  }
  .gauge-title {
    margin-top: 6px;
    font-weight: 600;
    font-size: 0.9rem;
  }
  .gauge {
    display: block;
    width: 100%;
    max-width: 260px;
    height: auto;
    margin: 0 auto;
  }
  .gauge .track {
    fill: none;
    stroke: var(--divider-color, #cccccc);
    stroke-width: 14;
    stroke-linecap: butt;
  }
  .gauge .filled {
    fill: none;
    stroke: var(--state-climate-heat-color, var(--warning-color, #ff9800));
    stroke-width: 14;
    stroke-linecap: butt;
  }
  .gauge .end-halo,
  .gauge .halo {
    stroke: var(--ha-card-background, var(--card-background-color, #ffffff));
    stroke-width: 7;
  }
  .gauge .end-halo {
    stroke-width: 4;
  }
  .gauge .start,
  .gauge .end {
    stroke: var(--primary-text-color);
    stroke-width: 3;
  }
  .gauge .end {
    stroke-width: 1.5;
  }
  .gauge-caption {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 2px 14px;
  }
  .gauge-caption i {
    display: inline-block;
    height: 1em;
    margin-inline-end: 6px;
    vertical-align: -0.15em;
    border: 0 solid var(--primary-text-color);
  }
  .gauge-caption i.start {
    border-inline-start-width: 4px;
  }
  .gauge-caption i.end {
    border-inline-start-width: 2px;
  }
  .gauge .big {
    fill: var(--primary-text-color);
    font-size: 30px;
    font-weight: 600;
  }
  .gauge .big.words {
    font-size: 26px;
  }
  .gauge .big.long {
    font-size: 23px;
  }
  .gauge .big.longest {
    font-size: 17px;
  }
  @media (forced-colors: active) {
    .gauge .track {
      stroke: GrayText;
      stroke-width: 2;
    }
    .gauge .big {
      fill: CanvasText;
    }
    .gauge .start,
    .gauge .end {
      stroke: CanvasText;
    }
    .gauge .halo,
    .gauge .end-halo {
      stroke: Canvas;
    }
  }
`, Li = "/config/repairs", Ri = {
	flame: ["M12 3c1 3.5 5 5.5 5 10a5 5 0 0 1-10 0c0-2.2 1-3.6 2.2-4.8.3 1.6 1 2.6 2 3.1C11 9 11.3 6 12 3z"],
	check: ["M5 12.5l4.5 4.5L19 7.5"],
	pause: ["M9 6v12", "M15 6v12"],
	warning: [
		"M12 4 21 19H3z",
		"M12 10v4",
		"M12 16.5v.01"
	],
	unknown: [
		"M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z",
		"M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7",
		"M12 17v.01"
	]
};
function zi(e) {
	return O`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${(Ri[e] ?? Ri.unknown ?? []).map((e) => k`<path d=${e}></path>`)}</svg>`;
}
function K(e, t = "") {
	return O`<div class="line ${e.tone} ${t}">${zi(e.icon)}<span class="text">${e.text}</span></div>`;
}
var Bi = C`
  :host {
    display: block;
    box-sizing: border-box;
    min-width: 0;
    padding: 16px;
    color: var(--primary-text-color);
    container-type: inline-size;
  }
  h3 {
    margin: 0 0 8px;
    font-size: 1rem;
    font-weight: 600;
    line-height: 1.3;
    color: var(--primary-text-color);
    overflow-wrap: anywhere;
  }
  .stack {
    display: flex;
    flex-direction: column;
    gap: 6px;
    min-width: 0;
  }
  .line {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    min-width: 0;
  }
  .line .text {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .line.head .text {
    font-weight: 600;
  }
  .icon {
    flex: none;
    width: 20px;
    height: 20px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .heat .icon {
    color: var(--state-climate-heat-color, var(--warning-color));
  }
  .idle .icon,
  .unknown .icon {
    color: var(--secondary-text-color);
  }
  .warning .icon {
    color: var(--warning-color);
  }
  .grey,
  .grey .text {
    color: var(--secondary-text-color);
  }
  .small {
    font-size: 13px;
    line-height: 1.35;
    overflow-wrap: anywhere;
  }
  p {
    margin: 0;
    overflow-wrap: anywhere;
  }
  a.repair {
    color: inherit;
    text-decoration: none;
  }
  a.repair:hover .text,
  a.repair:focus-visible .text {
    text-decoration: underline;
  }
  h4 {
    margin: 8px 0 0;
    font-size: 0.9rem;
    font-weight: 600;
    color: var(--primary-text-color);
    overflow-wrap: anywhere;
  }
`;
function q(e, t) {
	return t.length === 0 ? j : O`<p class="grey small">${e}: ${t.join(", ")}</p>`;
}
function Vi(e, t) {
	return O`<p class="counted">
    <strong>${t("dashboard.house.zones.counted", {
		n: e.counted.length,
		m: e.total
	})}</strong>${e.counted.length === 0 ? j : O`<span class="names">: ${e.counted.join(", ")}</span>`}
  </p>`;
}
function Hi(e, t, n) {
	let r = e.zones;
	return r === null ? t.kind === "view" ? O`<p class="grey small">${n("dashboard.house.zones.not_checked")}</p>` : j : O`
    ${Vi(r, n)}
    ${q(n("dashboard.house.zones.closed"), r.closed)}
    ${q(n("dashboard.house.zones.opening_unknown"), r.openingUnknown)}
    ${q(n("dashboard.house.zones.held_open"), r.heldOpen)}
    ${q(n("dashboard.house.zones.silent"), r.silent)}
    ${q(n("dashboard.house.zones.no_way"), r.noWay)}
    ${q(n("dashboard.house.zones.no_percent"), r.noPercent)}
    ${q(n("dashboard.house.zones.no_power"), r.noPower)}
    ${q(n("dashboard.house.zones.not_alone"), r.notAlone)}
    ${q(n("dashboard.house.zones.unreadable"), r.unreadable)}
  `;
}
// src/zone_list.ts
var Ui = [
	"closed",
	"opening_unknown",
	"held_open",
	"unsure",
	"no_way",
	"no_percent",
	"unreadable"
];
function Wi(e, t, n, r) {
	let i = (e) => n(`dashboard.overview.zone.${e}`);
	if (e.state === "skipped") return {
		asks: i(e.blocked === "zone_off" || e.blocked === "window_open" || e.blocked === "cooling" ? `status.${e.blocked}` : "status.skipped"),
		under: []
	};
	let a = e.role ?? "unreadable", o = ei(e, t, n, r);
	if (Ui.includes(a)) {
		let t = e.problem === null ? e.state === "asks" ? o : null : Zr(n, e.problem);
		return {
			asks: i(`status.${a}`),
			under: t === null ? [] : [t]
		};
	}
	if (a === "warm" || a === "quiet") return {
		asks: i("status.none"),
		under: []
	};
	if (![
		"calls",
		"adds",
		"no_power"
	].includes(a)) return {
		asks: i("status.unknown"),
		under: []
	};
	let s = [], c = ti(e, t, r);
	return a === "calls" && s.push(i("calls")), e.way === "percent" && e.power_w !== null && c === null && t.answer !== "defer" && t.house?.threshold_w === null && s.push(i("no_threshold")), e.may_call ? c !== null && s.push(n("dashboard.overview.zone.alone", { limit: c })) : s.push(i("not_alone")), {
		asks: o ?? i("status.unknown"),
		under: s
	};
}
function Gi(e, t, n, r = !1) {
	if (e.kind !== "view") return [];
	let i = e.view, a = new Intl.Collator(an(n));
	return i.zones.filter((e) => !(r && e.state === "skipped" && e.blocked === "zone_off")).sort((e, t) => a.compare(e.title, t.title) || (e.id < t.id ? -1 : +(e.id > t.id))).map((e) => ({
		id: e.id,
		title: e.title,
		...Wi(e, i, t, n),
		counts: R(e),
		temperature: ai(e, i, t, n)
	}));
}
function Ki(e, t, n, r = !1) {
	if (e.kind === "loading") return O`<p class="grey">${n("dashboard.loading")}</p>`;
	if (e.kind === "unreadable") return O`<p class="grey">${n("dashboard.unreadable")}</p>`;
	if (t.length === 0) {
		let t = e.kind === "view" && e.view.reason === "evaluation_failed", i = r && e.kind === "view" && e.view.zones.length > 0, a = "dashboard.overview.no_zones";
		return t ? a = "dashboard.house.zones.not_checked" : i && (a = "dashboard.cards.zones.none_on"), O`<p class="grey">${n(a)}</p>`;
	}
	return O`<ul class="zones">
    ${t.map((e) => O`<li>
        <div>
          <span class="name">${e.title}</span>
          <span class=${e.counts ? "asks counts" : "asks"}>${e.asks}</span>
        </div>
        <div class="more">
          <span class="temperature">${e.temperature}</span>
          ${e.under.length === 0 ? j : O`<span class="under">${e.under.map((e) => O`<span>${e}</span>`)}</span>`}
        </div>
      </li>`)}
  </ul>`;
}
var qi = C`
  .zones {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .zones li {
    padding: 10px 0;
    min-width: 0;
    border-top: 1px solid var(--divider-color, #cccccc);
  }
  .zones li:first-child {
    border-top: 0;
  }
  .zones li > div {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 0 12px;
    min-width: 0;
  }
  .zones li span {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .zones .name {
    flex: 1 1 8em;
    font-weight: 600;
  }
  .zones .asks,
  .zones .under {
    margin-left: auto;
    text-align: end;
  }
  .zones .asks,
  .zones .more {
    color: var(--secondary-text-color);
  }
  .zones .asks.counts {
    color: var(--primary-text-color);
    font-weight: 600;
  }
  .zones .more {
    font-size: 13px;
    line-height: 1.35;
  }
  .zones .under span {
    display: block;
  }
  /* Room for two columns: a figure stays near its name. */
  @container (min-width: 760px) {
    .zones {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      column-gap: 48px;
    }
    .zones li:nth-child(2) {
      border-top: 0;
    }
  }
`, Ji = "vtherm-zone-boiler-demand-overview", Yi = [
	Bi,
	Ii,
	qi,
	C`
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
    }
    .top {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px;
    }
    .page.narrow .top {
      grid-template-columns: minmax(0, 1fr);
    }
    @container (max-width: 640px) {
      .top {
        grid-template-columns: minmax(0, 1fr);
      }
    }
    section.card {
      box-sizing: border-box;
      min-width: 0;
      padding: 16px;
      border: 1px solid var(--divider-color, #cccccc);
      border-radius: var(--ha-card-border-radius, 12px);
      background: var(--card-background-color, transparent);
    }
    section.card h3 {
      margin: 0 0 8px;
    }
    .grey {
      color: var(--secondary-text-color);
    }
  `
], Xi = class extends P {
	static {
		this.properties = {
			narrow: { attribute: !1 },
			language: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.poll = new zt(this, (e) => {
			(e || this.history.failing) && this.history.ask();
		}), this.history = new yn(this), this.narrow = !1, this.language = void 0;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = z(this.language, this.current);
		this.current = e, z(this.language, e) !== t && this.requestUpdate(), this.poll.begin(), this.history.begin();
	}
	render() {
		let e = z(this.language, this.current), t = B(e), n = this.poll.shown, r = this.history.shown;
		if (n.kind === "not_running") return O`<div class="page">${K({
			icon: "warning",
			text: t("dashboard.not_running"),
			tone: "warning"
		})}</div>`;
		let i = yi(n, Ct(this.current, void 0), t, e), a = n.kind === "view" ? Di(n.view, t, e) : null, o = Gi(n, t, e);
		return O`
      <div class=${this.narrow ? "page narrow" : "page"}>
        ${i.repairs.length === 0 ? j : O`<section aria-label=${t("dashboard.overview.repairs")}>
              ${i.repairs.map((e) => O`<a class="repair" href=${Li}>${K({
			icon: "warning",
			text: e,
			tone: "warning"
		})}</a>`)}
            </section>`}
        <div class="top">
          <section class="card">
            <h3>${t("dashboard.overview.now")}</h3>
            <div class="stack">
              ${K(i.head, "head")} ${i.why === null ? j : O`<p class="why">${i.why}</p>`}
              ${i.decides === null ? j : K(i.decides, "small")}
            </div>
          </section>
          <section class="card">
            <h3>${a?.heading ?? t("dashboard.overview.near")}</h3>
            ${a === null ? O`<p class="grey">${t("dashboard.overview.gauge.none")}</p>` : Fi(a)}
            <div class="stack">
              ${i.zones === null || Oi(a) === null ? j : Vi(i.zones, t)}
              ${i.limits.map((e) => O`<p class="grey small">${e}</p>`)}
            </div>
          </section>
        </div>
        <section class="card">
          <h3>${t("dashboard.overview.day")}</h3>
          ${this.day(r, t, e)}
        </section>
        <section class="card">
          <h3>${t("dashboard.overview.zones")}</h3>
          ${Ki(n, o, t)}
        </section>
      </div>
    `;
	}
	day(e, t, n) {
		return e.kind === "loading" ? O`<p class="grey">${t("dashboard.loading")}</p>` : e.kind === "unreadable" ? O`<p class="grey">${t("dashboard.chart.unreadable")}</p>` : e.kind === "not_running" ? O`<p class="grey">${t("dashboard.chart.no_record")}</p>` : e.kind === "view" ? O`<vtherm-zone-boiler-demand-chart
      .history=${e.view}
      .language=${n}
      .narrow=${this.narrow}
      .failed=${e.failed || this.history.old}
    ></vtherm-zone-boiler-demand-chart>` : O``;
	}
	static {
		this.styles = Yi;
	}
};
function Zi() {
	zr(), customElements.get("vtherm-zone-boiler-demand-overview") || customElements.define(Ji, Xi);
}
// node_modules/lit-html/directive.js
var Qi = {
	ATTRIBUTE: 1,
	CHILD: 2,
	PROPERTY: 3,
	BOOLEAN_ATTRIBUTE: 4,
	EVENT: 5,
	ELEMENT: 6
}, $i = (e) => (...t) => ({
	_$litDirective$: e,
	values: t
}), ea = class {
	constructor(e) {}
	get _$AU() {
		return this._$AM._$AU;
	}
	_$AT(e, t, n) {
		this._$Ct = e, this._$AM = t, this._$Ci = n;
	}
	_$AS(e, t) {
		return this.update(e, t);
	}
	update(e, t) {
		return this.render(...t);
	}
}, { I: ta } = dt, na = (e) => e.strings === void 0, ra = {}, ia = (e, t = ra) => e._$AH = t, aa = $i(class extends ea {
	constructor(e) {
		if (super(e), e.type !== Qi.PROPERTY && e.type !== Qi.ATTRIBUTE && e.type !== Qi.BOOLEAN_ATTRIBUTE) throw Error("The `live` directive is not allowed on child or event bindings");
		if (!na(e)) throw Error("`live` bindings can only contain a single expression");
	}
	render(e) {
		return e;
	}
	update(e, [t]) {
		if (t === A || t === j) return t;
		let n = e.element, r = e.name;
		if (e.type === Qi.PROPERTY) {
			if (t === n[r]) return A;
		} else if (e.type === Qi.BOOLEAN_ATTRIBUTE) {
			if (!!t === n.hasAttribute(r)) return A;
		} else if (e.type === Qi.ATTRIBUTE && n.getAttribute(r) === t + "") return A;
		return ia(e), t;
	}
}), oa = "vtherm-zone-boiler-demand-house", sa = "vtherm-zone-boiler-demand-zone", ca = "/vtherm/vtherm_zone_boiler_demand.tab/vtherm_zone_boiler_demand.tab.overview", la = [
	Bi,
	Ii,
	C`
    .pictures {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
      gap: 8px 24px;
      align-items: center;
    }
    .pictures.narrow {
      grid-template-columns: minmax(0, 1fr);
    }
    @container (max-width: 640px) {
      .pictures {
        grid-template-columns: minmax(0, 1fr);
      }
    }
    a.more {
      align-self: flex-start;
      padding: 6px 0;
      color: var(--primary-color);
      font-weight: 600;
    }
  `
], ua = class extends P {
	static {
		this.properties = {
			narrow: { attribute: !1 },
			language: { attribute: !1 },
			central: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.vt = Ct(void 0, void 0), this.vtKey = "", this.poll = new zt(this, (e) => {
			(e || this.history.failing) && this.history.ask();
		}), this.history = new yn(this), this.narrow = !1, this.language = void 0, this.central = void 0;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = z(this.language, this.current);
		this.current = e, z(this.language, e) !== t && this.requestUpdate(), this.readBoiler(!0), this.poll.begin(), this.history.begin();
	}
	readBoiler(e) {
		let t = Ct(this.current, this.central), n = JSON.stringify(t);
		n !== this.vtKey && (this.vt = t, this.vtKey = n, e && this.requestUpdate());
	}
	willUpdate(e) {
		e.has("central") && this.readBoiler(!1);
	}
	render() {
		let e = z(this.language, this.current), t = B(e), n = this.poll.shown, r = yi(n, this.vt, t, e);
		return O`
      <h3>${t("dashboard.house.title")}</h3>
      <div class="stack">
        ${r.repairs.map((e) => O`<a class="repair" href=${Li}>${K({
			icon: "warning",
			text: e,
			tone: "warning"
		})}</a>`)}
        ${K(r.head, "head")}
        ${r.why === null ? j : O`<p class="why">${r.why}</p>`}
        ${r.decides === null || r.decides.icon === "check" ? j : K(r.decides, "small")}
        ${r.boiler.map((e) => K(e, "small"))} ${this.pictures(t, e)}
        ${r.limits.map((e) => O`<p class="grey small">${e}</p>`)}
        ${r.vtLimits === null ? j : K(r.vtLimits, "small")}
        ${r.vtCallers === null ? j : O`<p class="grey small">${r.vtCallers}</p>`}
        ${Hi(r, n, t)}
        ${n.kind === "view" ? O`<a class="more" href=${ca}>${t("dashboard.house.more")}</a>` : j}
      </div>
    `;
	}
	pictures(e, t) {
		let n = this.poll.shown;
		if (n.kind !== "view") return j;
		let r = Oi(Di(n.view, e, t)), i = this.history.shown;
		return r === null && i.kind !== "view" ? j : O`<div class=${this.narrow ? "pictures narrow" : "pictures"}>
      ${r === null ? j : O`<div><h4>${r.heading}</h4>${Fi(r, !1)}</div>`}
      ${i.kind === "view" ? O`<vtherm-zone-boiler-demand-chart
            .compact=${!0}
            .history=${i.view}
            .language=${t}
            .narrow=${this.narrow}
            .failed=${i.failed || this.history.old}
          ></vtherm-zone-boiler-demand-chart>` : j}
    </div>`;
	}
	static {
		this.styles = la;
	}
}, da = class extends P {
	static {
		this.properties = {
			thermostatId: { attribute: !1 },
			narrow: { attribute: !1 },
			language: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.poll = new zt(this), this.thermostatId = "", this.narrow = !1, this.language = void 0;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = z(this.language, this.current);
		this.current = e, z(this.language, e) !== t && this.requestUpdate(), this.poll.begin();
	}
	render() {
		let e = z(this.language, this.current), t = B(e), n = Ci(this.poll.shown, this.thermostatId, t, e);
		return O`
      <h3>${t("dashboard.zone.title")}</h3>
      <div class="stack">
        ${K(n.head, "head")}
        ${n.why.map((e) => O`<p class="why">${e}</p>`)}
        ${n.limits.map((e) => O`<p class="grey small">${e}</p>`)}
        ${n.note === null ? j : O`<p class="grey small">${n.note}</p>`}
      </div>
    `;
	}
	static {
		this.styles = Bi;
	}
}, fa = "vtherm-zone-boiler-demand-settings", pa = "vtherm_zone_boiler_demand/settings", ma = "vtherm_zone_boiler_demand/settings/save", J = class extends Error {
	constructor(e) {
		super(`The settings answer has no usable "${e}"`), this.part = e, this.name = "IncompleteSettings";
	}
};
function Y(e, t) {
	if (typeof e != "object" || !e || Array.isArray(e)) throw new J(t);
	return e;
}
function ha(e, t) {
	if (typeof e != "string") throw new J(t);
	return e;
}
function ga(e, t) {
	if (!Array.isArray(e)) throw new J(t);
	return e;
}
function _a(e) {
	if (!Array.isArray(e)) return [];
	let t = [];
	for (let n of e) {
		if (typeof n != "object" || !n) return [];
		let { field: e, value: r } = n;
		if (typeof e != "string" || typeof r != "string" && typeof r != "number" && typeof r != "boolean") return [];
		t.push({
			field: e,
			value: r
		});
	}
	return t;
}
function va(e) {
	let t = Y(e, "field");
	return {
		key: ha(t.key, "field.key"),
		name: ha(t.name, "field.name"),
		description: typeof t.description == "string" ? t.description : "",
		value: t.value ?? null,
		selector: Y(t.selector, "field.selector"),
		when: _a(t.when),
		or_when: _a(t.or_when)
	};
}
function ya(e) {
	let t = Y(e, "section"), n = t.id;
	if (n !== null && typeof n != "string") throw new J("section.id");
	return {
		id: n,
		name: typeof t.name == "string" ? t.name : "",
		description: typeof t.description == "string" ? t.description : "",
		fields: ga(t.fields, "section.fields").map(va)
	};
}
function ba(e) {
	let t = Y(e, "page");
	return {
		id: ha(t.id, "page.id"),
		title: ha(t.title, "page.title"),
		description: typeof t.description == "string" ? t.description : "",
		sections: ga(t.sections, "page.sections").map(ya)
	};
}
function xa(e) {
	let t = Y(e, "answer");
	return {
		revision: ha(t.revision, "revision"),
		unit: typeof t.unit == "string" ? t.unit : "",
		pages: ga(t.pages, "pages").map(ba)
	};
}
function Sa(e) {
	let t = Y(e, "answer");
	if (t.saved === !0) return {
		saved: !0,
		view: t.view
	};
	if (t.saved === !1) return {
		saved: !1,
		errors: { ...Y(t.errors, "errors") }
	};
	throw new J("saved");
}
function Ca(e) {
	return e.sections.flatMap((e) => e.fields);
}
function X(e) {
	let t = Object.entries(e.selector), [n] = t;
	if (t.length !== 1 || n === void 0) return "unsupported";
	let [r, i] = n;
	if (r === "boolean") return "boolean";
	if (r === "number") return "number";
	if (r === "select" && typeof i == "object" && i) {
		let t = i.options;
		return !Array.isArray(t) || wa(e).length !== t.length || i.multiple === !0 ? "unsupported" : "choice";
	}
	return "unsupported";
}
function wa(e) {
	let t = e.selector.select;
	if (typeof t != "object" || !t) return [];
	let n = t.options;
	if (!Array.isArray(n)) return [];
	let r = [];
	for (let e of n) if (typeof e == "string") r.push({
		value: e,
		label: e
	});
	else if (typeof e == "object" && e) {
		let { value: t, label: n } = e;
		typeof t == "string" && r.push({
			value: t,
			label: typeof n == "string" && n !== "" ? n : t
		});
	}
	return r;
}
function Ta(e) {
	let t = e.selector.number;
	if (typeof t != "object" || !t) return "";
	let n = t.unit_of_measurement;
	return typeof n == "string" ? n : "";
}
var Ea = /^([+-])?(\d+(?:[.,٫]\d+)?|[.,٫]\d+)$/, Da = /^[+-]?\d*[1-9]\d*[.,٫]\d{3}$/;
function Oa(e) {
	return e.replace(/[\u200e\u200f\u061c]/g, "").replace(/−/g, "-");
}
function ka(e) {
	let t = Oa(e).trim();
	if (t === "") return { kind: "empty" };
	let n = Ea.exec(t);
	if (n === null) return { kind: "invalid" };
	if (Da.test(t)) return { kind: "ambiguous" };
	let r = Number(`${n[1] ?? ""}${(n[2] ?? "").replace(/[,٫]/, ".")}`);
	return Number.isFinite(r) ? {
		kind: "value",
		value: r === 0 ? 0 : r
	} : { kind: "invalid" };
}
function Aa(e, t) {
	switch (X(e)) {
		case "boolean": return e.value === !0;
		case "number": return typeof e.value == "number" && Number.isFinite(e.value) ? Oa(H(e.value, t, 6)) : "";
		case "choice": return typeof e.value == "string" ? e.value : "";
		default: return;
	}
}
function ja(e, t) {
	let n = {};
	for (let r of e.pages) {
		let e = {};
		for (let n of Ca(r)) {
			let r = Aa(n, t);
			r !== void 0 && (e[n.key] = r);
		}
		n[r.id] = e;
	}
	return n;
}
function Ma(e, t) {
	switch (X(e)) {
		case "boolean": return typeof t == "boolean";
		case "number":
		case "choice": return typeof t == "string";
		default: return !1;
	}
}
function Na(e, t, n) {
	if (t === void 0 || n === void 0) return t === n;
	if (typeof t == "string" && typeof n == "string") {
		if (X(e) !== "number") return t === n;
		let r = ka(t), i = ka(n);
		if (r.kind === "value" && i.kind === "value") return r.value === i.value;
		let a = (e) => e.kind === "invalid" || e.kind === "ambiguous";
		return a(r) || a(i) ? t.trim() === n.trim() : r.kind === i.kind;
	}
	return t === n;
}
function Pa(e, t) {
	let n = Ca(e), r = (e) => {
		let r = n.find((t) => t.key === e);
		return t[e] ?? (r === void 0 ? void 0 : Aa(r, "en"));
	}, i = (e) => e.every((e) => r(e.field) === e.value);
	return n.filter((e) => i(e.when) || e.or_when.length > 0 && i(e.or_when));
}
function Fa(e, t) {
	let n = {}, r = {};
	for (let i of Pa(e, t)) {
		let e = X(i);
		if (e === "unsupported") continue;
		let a = t[i.key] ?? Aa(i, "en");
		if (e === "boolean") n[i.key] = a === !0;
		else if (e === "choice") typeof a == "string" && a !== "" ? n[i.key] = a : i.value !== null && (r[i.key] = "empty");
		else {
			let e = ka(typeof a == "string" ? a : "");
			e.kind === "value" ? n[i.key] = e.value : r[i.key] = e.kind === "invalid" ? "not_a_number" : e.kind === "ambiguous" ? "ambiguous" : "empty";
		}
	}
	return {
		values: n,
		problems: r
	};
}
function Ia(e, t, n) {
	let r = [];
	for (let i of e.pages) {
		let e = new Set(Pa(i, t[i.id] ?? {}));
		for (let a of i.sections) for (let o of a.fields) {
			if (!e.has(o) || X(o) === "unsupported") continue;
			let s = t[i.id]?.[o.key];
			s !== void 0 && !Na(o, s, n[i.id]?.[o.key]) && r.push({
				page: i.id,
				pageTitle: i.title,
				section: a.name,
				field: o,
				value: s
			});
		}
	}
	return r;
}
function La(e, t, n, r) {
	let i = ja(e, n), a = Object.fromEntries(Object.entries(i).map(([e, t]) => [e, { ...t }])), o = [], s = r !== void 0 && r !== e.unit;
	for (let n of t) {
		if (s && X(n.field) === "number" && Ta(n.field) === r) {
			o.push(n);
			continue;
		}
		let t = e.pages.find((e) => e.id === n.page)?.sections.flatMap((e) => e.fields).find((e) => e.key === n.field.key), i = a[n.page];
		t !== void 0 && i !== void 0 && t.key in i && Ma(t, n.value) ? i[t.key] = n.value : o.push(n);
	}
	return {
		baseline: i,
		drafts: a,
		lost: o
	};
}
function Ra(e, t, n) {
	return Pa(e, t[e.id] ?? {}).some((r) => X(r) !== "unsupported" && !Na(r, t[e.id]?.[r.key], n[e.id]?.[r.key]));
}
function za(e, t, n) {
	if (typeof t == "boolean") return n(t ? "dashboard.settings.on" : "dashboard.settings.off");
	let r = (X(e) === "choice" ? ((t) => wa(e).find((e) => e.value === t)?.label ?? t)(t) : t).trim();
	return r === "" ? n("dashboard.settings.empty_value") : r;
}
function Ba(e, t) {
	return t("dashboard.settings.lost_item", {
		page: e.pageTitle,
		name: e.section === "" ? e.field.name : `${e.section}: ${e.field.name}`,
		value: za(e.field, e.value, t)
	});
}
var Va = "/vtherm_zone_boiler_demand_frontend/", Ha = /^!\[([^\[\]]*)\]\(([^()\s]+)\)$/;
function Ua(e) {
	let [, t, n] = Ha.exec(e) ?? [];
	return t === void 0 || n === void 0 ? null : n.startsWith(Va) && n.endsWith(".svg") && !n.includes("..") ? {
		text: t,
		bold: !1,
		picture: n
	} : null;
}
function Wa(e) {
	return e.split(/\n\s*\n/).filter((e) => e.trim() !== "").map((e) => {
		let t = [], n = e.trim(), r = Ua(n);
		if (r !== null) return [r];
		for (let e = /\*\*([^*]+?)\*\*/.exec(n); e !== null; e = /\*\*([^*]+?)\*\*/.exec(n)) e.index > 0 && t.push({
			text: n.slice(0, e.index),
			bold: !1
		}), t.push({
			text: e[1] ?? "",
			bold: !0
		}), n = n.slice(e.index + e[0].length);
		return n !== "" && t.push({
			text: n,
			bold: !1
		}), t;
	});
}
function Ga(e, t, n) {
	let r = Wa(e);
	return r.length === 0 ? j : O`<div class=${t} id=${n ?? j}>
    ${r.map((e) => {
		let [t] = e;
		return t?.picture === void 0 ? O`<p>${e.map((e) => e.bold ? O`<strong>${e.text}</strong>` : e.text)}</p>` : O`<img src=${t.picture} alt=${t.text} loading="lazy" />`;
	})}
  </div>`;
}
var Ka = [Bi, C`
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
    .texts img {
      display: block;
      max-width: 100%;
      height: auto;
      margin: 0 0 8px;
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
  `], qa = class extends P {
	static {
		this.properties = {
			narrow: { attribute: !1 },
			language: { attribute: !1 },
			load: { state: !0 },
			drafts: { state: !0 },
			errors: { state: !0 },
			notes: { state: !0 },
			banner: { state: !0 },
			saving: { state: !0 },
			reading: { state: !0 }
		};
	}
	constructor() {
		super(), this.baseline = {}, this.started = !1, this.connected = !1, this.turn = 0, this.generation = 0, this.again = !1, this.listening = !1, this.onLeave = (e) => {
			e.preventDefault(), e.returnValue = "";
		}, this.narrow = !1, this.language = void 0, this.load = "loading", this.drafts = {}, this.errors = {}, this.notes = {}, this.banner = void 0, this.saving = void 0, this.reading = !1;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = this.langNow();
		this.current = e, this.langNow() !== t && (this.reading ? this.again = !0 : this.view !== void 0 && this.reread(), this.requestUpdate()), this.begin();
	}
	langNow() {
		return z(this.language, this.current);
	}
	connectedCallback() {
		super.connectedCallback(), this.connected = !0, this.begin();
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this.connected = !1, this.started = !1, this.generation += 1, this.turn += 1, this.reading = !1, this.again = !1, this.saving = void 0, this.listen(!1);
	}
	listen(e) {
		e !== this.listening && (this.listening = e, e ? globalThis.addEventListener?.("beforeunload", this.onLeave) : globalThis.removeEventListener?.("beforeunload", this.onLeave));
	}
	updated(e) {
		this.listen(this.connected && this.anyChanged());
	}
	async begin() {
		!this.started && this.connected && this.current !== void 0 && (this.started = !0, this.view === void 0 && await this.reread());
	}
	async fetchView() {
		let e = this.current;
		if (e === void 0) throw new J("hass");
		return xa(await e.callWS({
			type: pa,
			language: this.langNow()
		}));
	}
	typed() {
		return this.view === void 0 ? [] : Ia(this.view, this.drafts, this.baseline);
	}
	anyChanged() {
		let e = this.view;
		return e !== void 0 && e.pages.some((e) => this.changed(e));
	}
	changed(e) {
		return Ra(e, this.drafts, this.baseline);
	}
	adopt(e, t) {
		let n = La(e, t, this.langNow(), this.view?.unit);
		if (n.lost.length > 0) {
			let e = this.t();
			this.banner = {
				kind: "warning",
				text: e("dashboard.settings.lost"),
				list: n.lost.map((t) => Ba(t, e))
			};
		}
		this.view = e, this.baseline = n.baseline, this.drafts = n.drafts, this.load = "ready";
	}
	async reread(e = !0) {
		if (this.reading && this.view !== void 0) return !1;
		let t = this.generation;
		this.turn += 1;
		let n = this.turn;
		this.reading = !0;
		let r = e ? this.typed() : [], i = !1;
		try {
			let e = await this.fetchView();
			if (t !== this.generation || n !== this.turn) return !1;
			this.adopt(e, r), this.reading = !1, i = !0;
		} catch (e) {
			if (t !== this.generation || n !== this.turn) return !1;
			this.reading = !1, this.failedRead(e);
		}
		return this.again && (this.again = !1, await this.reread()), i;
	}
	failedRead(e) {
		let t = Rt(e);
		typeof t == "string" && Lt.includes(t) ? this.load = "not_running" : t === "unauthorized" ? this.load = "unauthorized" : this.view === void 0 ? this.load = "unreadable" : this.banner = {
			kind: "error",
			text: this.t()("dashboard.settings.reread_failed")
		};
	}
	t() {
		return B(this.langNow());
	}
	busy() {
		return this.reading || this.saving !== void 0;
	}
	async retry() {
		this.load = this.view === void 0 ? "loading" : this.load, await this.reread();
	}
	edit(e, t, n) {
		this.drafts = {
			...this.drafts,
			[e.id]: {
				...this.drafts[e.id] ?? {},
				[t]: n
			}
		};
		let r = this.errors[e.id];
		if (r !== void 0 && t in r.fields) {
			let n = { ...r.fields };
			delete n[t], this.errors = {
				...this.errors,
				[e.id]: {
					...r,
					fields: n
				}
			};
		}
		if (e.id in this.notes) {
			let t = { ...this.notes };
			delete t[e.id], this.notes = t;
		}
	}
	undo(e) {
		this.busy() || this.view === void 0 || (this.drafts = {
			...this.drafts,
			[e.id]: { ...this.baseline[e.id] ?? {} }
		}, this.errors = Z(this.errors, e.id), this.notes = Z(this.notes, e.id));
	}
	async save(e) {
		let t = this.current, n = this.view;
		if (t === void 0 || n === void 0 || this.busy()) return;
		let r = this.t(), { values: i, problems: a } = Fa(e, this.drafts[e.id] ?? {});
		if (Object.keys(a).length > 0) {
			let t = Object.fromEntries(Object.entries(a).map(([e, t]) => [e, r(t === "empty" ? "dashboard.settings.empty" : t === "ambiguous" ? "dashboard.settings.ambiguous" : "dashboard.settings.not_a_number")]));
			this.errors = {
				...this.errors,
				[e.id]: {
					top: [r("dashboard.settings.page_refused")],
					fields: t
				}
			}, this.notes = Z(this.notes, e.id), this.focusError(e.id);
			return;
		}
		this.errors = Z(this.errors, e.id), this.notes = Z(this.notes, e.id), this.banner = void 0, this.saving = e.id;
		let o = this.generation, s;
		try {
			s = Sa(await t.callWS({
				type: ma,
				language: this.langNow(),
				revision: n.revision,
				page: e.id,
				values: i
			}));
		} catch (t) {
			if (o !== this.generation) return;
			this.saving = void 0, await this.failedSave(e, t);
			return;
		}
		o === this.generation && (this.saving = void 0, s.saved ? await this.saved(e, s.view) : this.refused(e, s.errors));
	}
	async saved(e, t) {
		let n = this.typed().filter((t) => t.page !== e.id), r = {
			kind: "status",
			text: this.t()("dashboard.settings.saved")
		};
		this.banner = void 0;
		let i;
		try {
			i = xa(t);
		} catch (e) {
			if (!(e instanceof J)) throw e;
		}
		i !== void 0 && this.adopt(i, n), this.errors = Z(this.errors, e.id), this.notes = {
			...this.notes,
			[e.id]: r
		}, i === void 0 && (this.drafts = {
			...this.drafts,
			[e.id]: { ...this.baseline[e.id] ?? {} }
		}, await this.reread());
	}
	refused(e, t) {
		let n = this.t(), r = new Set(Pa(e, this.drafts[e.id] ?? {}).map((e) => e.key)), i = {}, a = [n("dashboard.settings.page_refused")];
		for (let [e, o] of Object.entries(t)) {
			let t = typeof o == "string" && o !== "" ? o : n("dashboard.settings.page_error");
			r.has(e) && e !== "base" ? i[e] = t : a.push(t);
		}
		this.errors = {
			...this.errors,
			[e.id]: {
				top: a,
				fields: i
			}
		}, this.notes = Z(this.notes, e.id), this.focusError(e.id);
	}
	async failedSave(e, t) {
		let n = this.t(), r = Rt(t);
		if (r === "changed") {
			let e = this.typed();
			await this.reread(!1) ? this.banner = {
				kind: "warning",
				text: n("dashboard.settings.changed"),
				list: e.length === 0 ? [] : e.map((e) => Ba(e, n))
			} : this.load === "ready" && (this.banner = {
				kind: "error",
				text: `${n("dashboard.settings.changed")} ${n("dashboard.settings.reread_failed")}`
			});
		} else if (r === "bad_page") {
			let e = this.banner;
			if (await this.reread()) {
				let t = this.banner === e ? [] : this.banner?.list ?? [];
				this.banner = {
					kind: "warning",
					text: n("dashboard.settings.bad_page"),
					list: t
				};
			}
		} else typeof r == "string" && Lt.includes(r) ? this.load = "not_running" : this.notes = r === "unauthorized" ? {
			...this.notes,
			[e.id]: {
				kind: "error",
				text: n("dashboard.settings.unauthorized")
			}
		} : {
			...this.notes,
			[e.id]: {
				kind: "error",
				text: n("dashboard.settings.save_failed")
			}
		};
	}
	cardOf(e) {
		return [...this.shadowRoot?.querySelectorAll("section.card") ?? []].find((t) => t.dataset.page === e);
	}
	focusError(e) {
		this.updateComplete.then(() => this.cardOf(e)?.querySelector("[aria-invalid=\"true\"]")?.focus());
	}
	fieldView(e, t, n, r, i) {
		let a = `f${t}-${r}`, o = this.errors[e.id]?.fields[n.key], s = X(n), c = [
			n.description.trim() === "" ? "" : `${a}-d`,
			s === "number" && Ta(n) !== "" ? `${a}-u` : "",
			o === void 0 ? "" : `${a}-e`
		].filter((e) => e !== "").join(" "), l = this.busy(), u = Ga(n.description, "texts description", `${a}-d`), d = o === void 0 ? j : O`<p class="error" id="${a}-e" role="alert">${o}</p>`, f = this.drafts[e.id]?.[n.key];
		switch (s) {
			case "boolean": return O`<div class="field" data-field=${n.key}>
          <label class="tick"
            ><input
              type="checkbox"
              role="switch"
              id=${a}
              aria-describedby=${c || j}
              .checked=${aa(f === !0)}
              ?disabled=${l}
              @change=${(t) => this.edit(e, n.key, t.target.checked)}
            /><span class="name">${n.name}</span></label
          >
          ${u} ${d}
        </div>`;
			case "number": {
				let t = Ta(n);
				return O`<div class="field" data-field=${n.key}>
          <label class="name" for=${a}>${n.name}</label>
          <div class="row">
            <input
              type="text"
              id=${a}
              inputmode="decimal"
              autocomplete="off"
              spellcheck="false"
              aria-describedby=${c || j}
              aria-invalid=${o === void 0 ? "false" : "true"}
              .value=${aa(typeof f == "string" ? f : "")}
              ?disabled=${l}
              @input=${(t) => this.edit(e, n.key, t.target.value)}
            />
            ${t === "" ? j : O`<span class="unit" id="${a}-u">${t}</span>`}
          </div>
          ${u} ${d}
        </div>`;
			}
			case "choice": return O`<div class="field" data-field=${n.key}>
          <fieldset aria-describedby=${c || j}>
            <legend>${n.name}${f === "" ? O` <span class="hint">(${i("dashboard.settings.choose")})</span>` : j}</legend>
            ${wa(n).map((t, r) => O`<label class="choice"
                ><input
                  type="radio"
                  name=${a}
                  id="${a}-${r}"
                  .checked=${aa(f === t.value)}
                  ?disabled=${l}
                  @change=${() => this.edit(e, n.key, t.value)}
                /><span>${t.label}</span></label
              >`)}
          </fieldset>
          ${u} ${d}
        </div>`;
			default: return O`<div class="field readonly" data-field=${n.key}>
          <span class="name">${n.name}</span>
          <span class="value">${typeof n.value == "string" || typeof n.value == "number" || typeof n.value == "boolean" ? String(n.value) : "—"}</span>
          <span class="description">${i("dashboard.settings.read_only")}</span>
          ${u}
        </div>`;
		}
	}
	noteView(e) {
		return O`<div class="note ${e.kind}" role=${e.kind === "error" ? "alert" : "status"}>
      <p>${e.text}</p>
      ${e.list === void 0 || e.list.length === 0 ? j : O`<ul>${e.list.map((e) => O`<li>${e}</li>`)}</ul>`}
    </div>`;
	}
	card(e, t, n) {
		let r = this.errors[e.id], i = this.notes[e.id], a = this.changed(e), o = this.saving === e.id, s = `h${t}`, c = 0, l = new Set(Pa(e, this.drafts[e.id] ?? {}));
		return O`<section class="card" data-page=${e.id} aria-labelledby=${s}>
      <h3 id=${s}>${e.title}</h3>
      ${Ga(e.description, "texts secondary")}
      ${r === void 0 ? j : r.top.map((e) => O`<p class="error" role="alert">${e}</p>`)}
      ${e.sections.map((r) => O`<div class="section" data-section=${r.id ?? j}>
          ${r.name === "" ? j : O`<h4>${r.name}</h4>`} ${Ga(r.description, "texts secondary")}
          ${r.fields.map((r) => {
			let i = c++;
			return l.has(r) ? this.fieldView(e, t, r, i, n) : j;
		})}
        </div>`)}
      ${a ? O`<p class="unsaved">${n("dashboard.settings.unsaved")}</p>` : j}
      ${i === void 0 ? j : this.noteView(i)}
      ${Ca(e).length === 0 ? j : O`<div class="actions">
            <button type="button" data-action="undo" ?disabled=${this.busy() || !a} @click=${() => this.undo(e)}>
              ${n("dashboard.settings.undo")}
            </button>
            <button
              type="button"
              class="primary"
              data-action="save"
              ?disabled=${this.busy()}
              @click=${() => void this.save(e)}
            >
              ${n(o ? "dashboard.settings.saving" : "dashboard.settings.save")}
            </button>
          </div>`}
    </section>`;
	}
	render() {
		let e = this.t(), t = O`<div class="actions">
      <button type="button" data-action="retry" ?disabled=${this.reading} @click=${() => void this.retry()}>${e("dashboard.settings.retry")}</button>
    </div>`;
		switch (this.load) {
			case "loading": return O`<div class="page"><p class="grey">${e("dashboard.loading")}</p></div>`;
			case "not_running": return O`<div class="page">${K({
				icon: "warning",
				text: e("dashboard.not_running"),
				tone: "warning"
			})}${t}</div>`;
			case "unauthorized": return O`<div class="page">${K({
				icon: "warning",
				text: e("dashboard.settings.unauthorized"),
				tone: "warning"
			})}</div>`;
			case "unreadable": return O`<div class="page"><p class="grey" role="status">${e("dashboard.settings.unreadable")}</p>${t}</div>`;
		}
		let n = this.view;
		return n === void 0 ? O`<div class="page"></div>` : O`<div class=${this.narrow ? "page narrow" : "page"}>
      ${this.banner === void 0 ? j : this.noteView(this.banner)}
      ${n.pages.map((t, n) => this.card(t, n, e))}
    </div>`;
	}
	static {
		this.styles = Ka;
	}
};
function Z(e, t) {
	if (!(t in e)) return e;
	let n = { ...e };
	return delete n[t], n;
}
function Ja() {
	customElements.get("vtherm-zone-boiler-demand-settings") || customElements.define(fa, qa);
}
var Ya = "vtherm_zone_boiler_demand.tab", Xa = "core_complements.top.complements", Za = [{
	name: "overview",
	icon: "mdi:chart-line",
	component: Ji
}, {
	name: "settings",
	icon: "mdi:cog-outline",
	component: fa
}], Qa = (e) => `${Ya}.${e}`, $a = Za.map((e, t) => ({
	id: Qa(e.name),
	tab: Ya,
	title: `dashboard.tab.${e.name}`,
	icon: e.icon,
	component: e.component,
	placement: t === 0 ? { first: !0 } : { after: Qa(Za[t - 1]?.name ?? "") }
})), eo = {
	top_tab: [{
		id: Ya,
		title: "dashboard.tab.title",
		icon: "mdi:home-thermometer-outline",
		placement: { before: Xa }
	}],
	tab_page: $a
}, to = le(qt, { pl: Jt.pl });
tn(to);
var { t: no } = to, ro = [
	{
		id: "safety_detected",
		kind: "error"
	},
	{
		id: "heating_failure",
		kind: "error"
	},
	{
		id: "cooling_failure",
		kind: "error"
	},
	{
		id: "underlying_unavailable",
		kind: "error"
	},
	{
		id: "overpowering_detected",
		kind: "warning"
	},
	{
		id: "not_ready",
		kind: "warning"
	},
	{
		id: "inhibition",
		kind: "warning"
	}
];
function io(e) {
	return ro.find((t) => t.id === e)?.kind ?? "warning";
}
function Q(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function $(e) {
	return Q(e) ? e : {};
}
function ao(e) {
	if (!Q(e)) return [];
	let t = $(e.specific_states), n = Array.isArray(t.messages) ? t.messages : [], r = (e) => n.includes(e), i = t.unavailable_underlying_entities, a = {
		safety_detected: r("safety_detected") || $(e.safety_manager).safety_state === "on",
		heating_failure: $(e.heating_failure_detection_manager).heating_failure_state === "on",
		cooling_failure: $(e.heating_failure_detection_manager).cooling_failure_state === "on",
		underlying_unavailable: r("underlying_unavailable") || Array.isArray(i) && i.length > 0,
		overpowering_detected: r("overpowering_detected"),
		not_ready: r("not_ready") || r("not_initialized") || e.is_ready === !1,
		inhibition: $(t.inhibition).inhibited === !0
	};
	return ro.filter((e) => a[e.id]).map((e) => e.id);
}
function oo(e, t) {
	let n = Q(e.entities) ? e.entities[t] : void 0;
	return Q(n) && typeof n.platform == "string" ? n.platform : void 0;
}
function so(e, t, n) {
	if (!t.startsWith("climate.")) return !1;
	let r = oo(e, t);
	if (r !== void 0) return r === ue;
	let i = $(n.attributes);
	return Q(i.specific_states) && typeof $(i.configuration).is_used_by_central_boiler == "boolean";
}
function co(e, t) {
	let n = Q(e.entities) ? e.entities[t] : void 0, r = Q(n) ? n.device_id : void 0;
	if (typeof r != "string" || !Q(e.devices)) return null;
	let i = e.devices[r], a = Q(i) ? i.identifiers : void 0;
	if (!Array.isArray(a)) return null;
	for (let e of a) if (Array.isArray(e) && e[0] === "versatile_thermostat" && typeof e[1] == "string") return e[1];
	return null;
}
function lo(e, t) {
	return e === "unavailable" || e === "unknown" ? "unavailable" : e === "off" ? "off" : t.hvac_action === "heating" ? "heating" : "idle";
}
var uo = new Intl.Collator("en");
function fo(e, t, n) {
	let r = $(n.attributes), i = lo(typeof n.state == "string" ? n.state : "unavailable", r), a = r.friendly_name;
	return {
		entityId: t,
		entryId: co(e, t),
		title: typeof a == "string" && a.trim() !== "" ? a : t,
		condition: i,
		alerts: i === "unavailable" ? [] : ao(r)
	};
}
function po(e) {
	if (!Q(e) || !Q(e.states)) return [];
	let t = [];
	for (let [n, r] of Object.entries(e.states)) if (Q(r) && so(e, n, r)) try {
		t.push(fo(e, n, r));
	} catch {}
	return t.sort((e, t) => uo.compare(e.title, t.title) || (e.entityId < t.entityId ? -1 : +(e.entityId > t.entityId)));
}
// src/zones_tile.ts
var mo = "vtherm-zone-boiler-demand-zones", ho = new Intl.Collator("en");
function go(e, t) {
	return new Intl.NumberFormat(an(t), {
		maximumFractionDigits: 2,
		useGrouping: !1
	}).format(e);
}
function _o(e, t, n) {
	let r = e(t, n);
	return r === t ? null : r;
}
function vo(e, t, n) {
	let r = rn(e, n), i = { count: go(e, n) };
	return _o(t, `dashboard.tile.thermostats.${r}`, i) ?? _o(t, "dashboard.tile.thermostats.other", i) ?? i.count;
}
function yo(e) {
	if (e.kind !== "view") return null;
	let t = e.view;
	return t.answer === "defer" || t.reason === "evaluation_failed" ? null : t;
}
function bo(e, t, n) {
	return e.kind === "loading" ? {
		text: n("dashboard.loading"),
		tone: "unknown"
	} : e.kind === "not_running" ? {
		text: n("dashboard.tile.not_running"),
		tone: "warning"
	} : e.kind === "unreadable" ? {
		text: n("dashboard.tile.unreadable"),
		tone: "unknown"
	} : t === null ? {
		text: n(e.kind === "view" && e.view.reason === "evaluation_failed" ? "dashboard.tile.unreadable" : "dashboard.tile.defer"),
		tone: "unknown"
	} : t.control === "active" ? null : t.control === "waiting" ? {
		text: n("dashboard.zones.note.waiting"),
		tone: "warning"
	} : {
		text: n("dashboard.tile.not_used"),
		tone: "warning"
	};
}
function xo(e, t, n) {
	if (e.condition === "off" || e.condition === "unavailable") return e.condition;
	let r = e.entryId === null ? void 0 : t.get(e.entryId);
	if (r === void 0) return e.entryId !== null && n.has(e.entryId) ? "none" : "unknown";
	if (R(r)) return "full";
	let i = r.role === "unreadable" || r.role === "unsure" || r.role === "opening_unknown";
	return r.state === null || i ? "unknown" : "none";
}
var So = [
	"full",
	"none",
	"unknown",
	"off",
	"unavailable"
], Co = [
	"heating",
	"idle",
	"off",
	"unavailable"
];
function wo(e) {
	let t = /* @__PURE__ */ new Map();
	for (let n of e?.zones ?? []) t.set(n.id, n);
	return t;
}
function To(e, t, n, r) {
	let i = /* @__PURE__ */ new Map(), a = new Set(t?.others ?? []);
	for (let r of e) {
		let e = t === null ? r.condition : xo(r, n, a);
		i.set(e, (i.get(e) ?? 0) + 1);
	}
	return (t === null ? Co : So).filter((e) => (i.get(e) ?? 0) > 0).map((e) => ({
		kind: e,
		count: i.get(e) ?? 0,
		label: r(`dashboard.tile.state.${e}`)
	}));
}
function Eo(e, t, n) {
	let r = [];
	for (let i of e) {
		let e = (i.entryId === null ? void 0 : t.get(i.entryId))?.title ?? i.title;
		for (let t of i.alerts) {
			let a = _o(n, `dashboard.tile.alert.${t}`);
			a !== null && r.push({
				entityId: i.entityId,
				kind: io(t),
				id: t,
				zone: e,
				alert: a
			});
		}
	}
	let i = (e) => e.kind === "error" ? 0 : 1;
	return r.sort((e, t) => i(e) - i(t) || ho.compare(e.zone, t.zone));
}
function Do(e, t, n, r) {
	let i = yo(e), a = wo(i), o = To(t, i, a, n), s = t.filter((e) => e.condition === "heating").length, c = o.length === 0 ? null : n("dashboard.tile.bar", { parts: o.map((e) => n("dashboard.tile.count_item", {
		label: e.label,
		n: e.count
	})).join(", ") });
	return {
		title: n("dashboard.tile.title"),
		head: t.length === 0 ? n("dashboard.tile.none") : n("dashboard.tile.head", {
			total: vo(t.length, n, r),
			heating: s
		}),
		segments: o,
		barLabel: c,
		note: bo(e, i, n),
		alerts: Eo(t, a, n)
	};
}
var Oo = {
	error: [
		"M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z",
		"M12 7.5v5.5",
		"M12 16.5v.01"
	],
	warning: [
		"M12 4 21 19H3z",
		"M12 10v4",
		"M12 16.5v.01"
	]
};
function ko(e) {
	return O`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${Oo[e].map((e) => k`<path d=${e}></path>`)}</svg>`;
}
var Ao = C`
  :host {
    display: block;
    box-sizing: border-box;
    min-width: 0;
    padding: 16px;
    color: var(--primary-text-color);
  }
  h3 {
    margin: 0 0 8px;
    font-size: 1rem;
    font-weight: 600;
    line-height: 1.3;
    overflow-wrap: anywhere;
  }
  .stack {
    display: flex;
    flex-direction: column;
    gap: 8px;
    min-width: 0;
  }
  p {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .head {
    font-weight: 600;
  }
  .grey {
    color: var(--secondary-text-color);
  }
  .small {
    font-size: 13px;
    line-height: 1.35;
  }
  .warning-note {
    color: var(--warning-color);
  }
  .bar {
    display: flex;
    gap: 2px;
    height: 12px;
    overflow: hidden;
    border-radius: 6px;
  }
  .bar .part {
    min-width: 6px;
  }
  .part,
  .swatch {
    --heat: var(--state-climate-heat-color, var(--warning-color));
  }
  .full,
  .heating {
    background: var(--heat);
  }
  .none,
  .idle {
    background: var(--divider-color, var(--secondary-text-color));
  }
  .unknown {
    background: repeating-linear-gradient(90deg, var(--secondary-text-color) 0 2px, transparent 2px 5px);
  }
  .off {
    background: var(--disabled-text-color, var(--secondary-text-color));
  }
  .unavailable {
    background: transparent;
    box-shadow: inset 0 0 0 2px var(--error-color, var(--warning-color));
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 14px;
    font-size: 13px;
    color: var(--secondary-text-color);
  }
  .legend li {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .swatch {
    flex: none;
    width: 12px;
    height: 12px;
    border-radius: 3px;
  }
  .alerts {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  button.alert {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    width: 100%;
    margin: 0;
    padding: 2px 0;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    text-align: start;
    cursor: pointer;
  }
  button.alert .text {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  button.alert:hover .text,
  button.alert:focus-visible .text {
    text-decoration: underline;
  }
  button.alert:focus-visible {
    outline: 2px solid var(--primary-color);
    outline-offset: 2px;
  }
  .icon {
    flex: none;
    width: 20px;
    height: 20px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .alert.error .icon {
    color: var(--error-color, var(--warning-color));
  }
  .alert.warning .icon {
    color: var(--warning-color);
  }
`, jo = class extends P {
	static {
		this.properties = {
			narrow: { attribute: !1 },
			language: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.thermostats = [], this.thermostatsKey = "[]", this.poll = new zt(this), this.narrow = !1, this.language = void 0;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = z(this.language, this.current);
		this.current = e;
		let n = po(e), r = JSON.stringify(n), i = r !== this.thermostatsKey || z(this.language, e) !== t;
		this.thermostats = n, this.thermostatsKey = r, i && this.requestUpdate(), this.poll.begin();
	}
	open(e) {
		this.dispatchEvent(new CustomEvent("hass-more-info", {
			bubbles: !0,
			composed: !0,
			detail: { entityId: e }
		}));
	}
	render() {
		let e = z(this.language, this.current), t = B(e), n = Do(this.poll.shown, this.thermostats, t, e);
		return O`
      <h3>${n.title}</h3>
      <div class="stack">
        <p class="head">${n.head}</p>
        ${n.barLabel === null ? j : O`
              <div class="bar" role="img" aria-label=${n.barLabel}>
                ${n.segments.map((e) => O`<span class="part ${e.kind}" style=${`flex: ${e.count} 1 0`}></span>`)}
              </div>
              <ul class="legend" aria-hidden="true">
                ${n.segments.map((e) => O`<li><span class="swatch ${e.kind}"></span>${e.label} ${e.count}</li>`)}
              </ul>
            `}
        ${n.note === null ? j : O`<p class="small ${n.note.tone === "warning" ? "warning-note" : "grey"}">${n.note.text}</p>`}
        ${n.alerts.length === 0 ? j : O`<ul class="alerts" aria-label=${t("dashboard.tile.alerts")}>
              ${n.alerts.map((e) => O`<li>
                  <button
                    type="button"
                    class="alert ${e.kind}"
                    title=${t("dashboard.tile.alert_open")}
                    @click=${() => this.open(e.entityId)}
                  >
                    ${ko(e.kind)}<span class="text">${e.zone}: ${e.alert}</span>
                  </button>
                </li>`)}
            </ul>`}
      </div>
    `;
	}
	static {
		this.styles = Ao;
	}
}, Mo = "vtherm_zone_boiler_demand", No = `${Mo}.widget.house`, Po = `${Mo}.widget.zone`, Fo = `${Mo}.remove.boiler_power`, Io = `${Mo}.widget.zones`, Lo = "core.widget.summary", Ro = "core_central_boiler.widget.boiler", zo = "core_central_boiler.widget.boiler_power", Bo = "core_central_boiler.widget.thermostat", Vo = {
	id: Mo,
	translations: to,
	contributions: {
		global_widget: [
			{
				id: No,
				component: oa,
				size: { columns: "full" },
				placement: { replace: Ro }
			},
			{
				id: Fo,
				placement: { remove: zo }
			},
			{
				id: Io,
				component: mo,
				size: {
					columns: 1,
					rows: 2
				},
				placement: { replace: Lo }
			}
		],
		thermostat_widget: [{
			id: Po,
			component: sa,
			size: {
				columns: 1,
				rows: 2
			},
			placement: { replace: Bo }
		}],
		...eo
	}
};
function Ho() {
	customElements.get("vtherm-zone-boiler-demand-house") || customElements.define(oa, ua), customElements.get("vtherm-zone-boiler-demand-zone") || customElements.define(sa, da), customElements.get("vtherm-zone-boiler-demand-zones") || customElements.define(mo, jo), Zi(), Ja();
}
Ho(), re(Vo);
export { No as HOUSE_ID, Mo as PLUGIN_ID, Fo as REMOVE_BOILER_POWER_ID, Ro as VT_BOILER_ID, zo as VT_BOILER_POWER_ID, Lo as VT_SUMMARY_ID, Bo as VT_THERMOSTAT_ID, Io as ZONES_ID, Po as ZONE_ID, Ho as defineElements, Vo as definition };
