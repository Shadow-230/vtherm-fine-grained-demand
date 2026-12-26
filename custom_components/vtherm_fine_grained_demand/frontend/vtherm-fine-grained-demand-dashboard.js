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
function ee(e, t, n, r, i) {
	l(e[t]) || r.push({
		path: `${n}.${t}`,
		message: `'${t}' is required: ${i}`
	});
}
var p = ["general_config", "thermostat_config"];
function te(e, t, n, r) {
	p.includes(e) ? t !== "component" && t !== "dashboard" && r.push({
		path: n,
		message: `'save_actions' must be "component" or "dashboard", got ${u(t)}`
	}) : r.push({
		path: n,
		message: `'save_actions' is only accepted by the contributions of ${p.join(" and ")}`
	});
}
function ne(e, t, n, r, i) {
	p.includes(e) ? i !== void 0 && r.push({
		path: `${n}.${t}`,
		message: i
	}) : r.push({
		path: `${n}.${t}`,
		message: `'${t}' is only accepted by the contributions of ${p.join(" and ")}`
	});
}
var m = ["global_widget", "thermostat_widget"], re = ["columns", "rows"];
function ie(e, r, i, a) {
	if (!m.includes(e)) a.push({
		path: i,
		message: `'size' is only accepted by the contributions of ${m.join(" and ")}`
	});
	else if (!c(r)) a.push({
		path: i,
		message: `'size' must be an object with 'columns' and 'rows', got ${u(r)}`
	});
	else {
		for (let e of Object.keys(r).filter((e) => !re.includes(e))) a.push({
			path: `${i}.${e}`,
			message: `Unknown key '${e}' of 'size', expected ${re.join(" or ")}`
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
function ae(e, t, n, r, o) {
	if (!c(n)) {
		o.push({
			path: r,
			message: "A contribution must be an object"
		});
		return;
	}
	let p = `${e}.`, m = n.id;
	l(m) ? m.startsWith(p) && m.length !== p.length || o.push({
		path: `${r}.id`,
		message: `The identifier ${u(m)} must start with the identifier of the plugin and a dot, followed by a name (${p}<name>)`
	}) : o.push({
		path: `${r}.id`,
		message: "'id' is required and must be a non-empty string"
	});
	for (let e of s) e in n && o.push({
		path: `${r}.${e}`,
		message: "A numeric order is not supported, declare the position with 'placement'"
	});
	let re = !1;
	return "placement" in n && (d(n.placement, `${r}.placement`, o), re = c(n.placement) && "remove" in n.placement), "on_missing" in n && n.on_missing !== "last" && n.on_missing !== "skip" && o.push({
		path: `${r}.on_missing`,
		message: `'on_missing' must be "last" or "skip", got ${u(n.on_missing)}`
	}), "visible" in n && typeof n.visible != "function" && o.push({
		path: `${r}.visible`,
		message: "'visible' must be a function"
	}), re || (i.includes(t) && ee(n, "title", r, o, "the key of the title in the translation catalog of the plugin"), a.includes(t) && ee(n, "component", r, o, "the tag name of the custom element"), t === "tab_page" && ee(n, "tab", r, o, "the identifier of the top tab where the entry is shown"), t === "top_tab" && "zone" in n && n.zone !== "start" && n.zone !== "end" && o.push({
		path: `${r}.zone`,
		message: `'zone' must be "start" or "end", got ${u(n.zone)}`
	}), "save_actions" in n && te(t, n.save_actions, `${r}.save_actions`, o), "status" in n && ne(t, "status", r, o, typeof n.status == "function" ? void 0 : "'status' must be a function"), "feature" in n && ne(t, "feature", r, o, l(n.feature) ? void 0 : "'feature' must be a non-empty string: the key of the value that turns the feature on"), "size" in n && ie(t, n.size, `${r}.size`, o), f(n, "icon", r, o), f(n, "group", r, o)), l(m) ? m : void 0;
}
function oe(t) {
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
			let o = `contributions.${t}[${i}]`, s = ae(l(r) ? r : "", t, e, o, n);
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
function se(e) {
	let t = oe(e);
	if (t.length > 0) throw new r(t);
}
// node_modules/@vtherm/dashboard-sdk/dist/registry.js
var ce = class extends Error {
	constructor() {
		super("The Versatile Thermostat dashboard was not found in this page: window.VThermUiPluginRegistry is missing. A plugin module must be loaded by the dashboard."), this.name = "DashboardNotFoundError";
	}
}, le = "VThermUiPluginRegistry";
function ue() {
	let e = globalThis[le];
	if (e === void 0) throw new ce();
	return e;
}
function de(e) {
	se(e), ue().register(e);
}
// node_modules/@vtherm/dashboard-sdk/dist/translations.js
function fe(e) {
	return e.trim().toLowerCase().replace(/_/g, "-");
}
function pe(e) {
	let t = fe(e), n = t.split("-")[0] ?? t;
	return [...new Set([
		t,
		n,
		"en"
	].filter((e) => e !== ""))];
}
function me(e) {
	return typeof e == "function";
}
function he(e) {
	let t = Object.keys(e), n = e.default, r = Object.prototype.toString.call(e) === "[object Module]" && "default" in e, i = t.length === 1 && t[0] === "default" && typeof n == "object" && !!n && typeof n.other != "string";
	return r || i ? n : e;
}
function ge(e, t, n) {
	return e[new Intl.PluralRules(t).select(n)] ?? e.other;
}
function _e(e, t = {}) {
	let n = /* @__PURE__ */ new Map([["en", e]]), r = /* @__PURE__ */ new Map();
	for (let [e, i] of Object.entries(t)) me(i) ? r.set(fe(e), i) : n.set(fe(e), i);
	let i = [], a = /* @__PURE__ */ new Set(), o = "en", s = (e) => {
		let t = `${e.code}|${e.language}|${e.key}|${e.detail ?? ""}`;
		a.has(t) || (a.add(t), i.push(e));
	}, c = (e, t, r = {}) => {
		let i = pe(e);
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
				}), c = ge(o, a, typeof n == "number" ? n : NaN);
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
			o = e, await Promise.all(pe(e).filter((e) => r.has(e) && !n.has(e)).map(async (e) => {
				try {
					let t = await r.get(e)();
					n.set(e, he(t));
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
var ve = "versatile_thermostat", ye = Object.freeze({
	deviceId: void 0,
	entities: Object.freeze([]),
	climate: void 0,
	byKey: Object.freeze({})
});
function be(e, t) {
	let n = e.devices, r = e.entities;
	if (n === void 0 || r === void 0 || typeof t != "string" || t === "") return ye;
	let i = Object.values(n).find((e) => (e.identifiers ?? []).some((e) => e[0] === "versatile_thermostat" && e[1] === t));
	if (i === void 0) return ye;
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
var xe = globalThis, Se = xe.ShadowRoot && (xe.ShadyCSS === void 0 || xe.ShadyCSS.nativeShadow) && "adoptedStyleSheets" in Document.prototype && "replace" in CSSStyleSheet.prototype, Ce = Symbol(), we = /* @__PURE__ */ new WeakMap(), Te = class {
	constructor(e, t, n) {
		if (this._$cssResult$ = !0, n !== Ce) throw Error("CSSResult is not constructable. Use `unsafeCSS` or `css` instead.");
		this.cssText = e, this.t = t;
	}
	get styleSheet() {
		let e = this.o, t = this.t;
		if (Se && e === void 0) {
			let n = t !== void 0 && t.length === 1;
			n && (e = we.get(t)), e === void 0 && ((this.o = e = new CSSStyleSheet()).replaceSync(this.cssText), n && we.set(t, e));
		}
		return e;
	}
	toString() {
		return this.cssText;
	}
}, Ee = (e) => new Te(typeof e == "string" ? e : e + "", void 0, Ce), De = (e, ...t) => new Te(e.length === 1 ? e[0] : t.reduce((t, n, r) => t + ((e) => {
	if (!0 === e._$cssResult$) return e.cssText;
	if (typeof e == "number") return e;
	throw Error("Value passed to 'css' function must be a 'css' function result: " + e + ". Use 'unsafeCSS' to pass non-literal values, but take care to ensure page security.");
})(n) + e[r + 1], e[0]), e, Ce), Oe = (e, t) => {
	if (Se) e.adoptedStyleSheets = t.map((e) => e instanceof CSSStyleSheet ? e : e.styleSheet);
	else for (let n of t) {
		let t = document.createElement("style"), r = xe.litNonce;
		r !== void 0 && t.setAttribute("nonce", r), t.textContent = n.cssText, e.appendChild(t);
	}
}, ke = Se ? (e) => e : (e) => e instanceof CSSStyleSheet ? ((e) => {
	let t = "";
	for (let n of e.cssRules) t += n.cssText;
	return Ee(t);
})(e) : e, { is: Ae, defineProperty: je, getOwnPropertyDescriptor: Me, getOwnPropertyNames: Ne, getOwnPropertySymbols: Pe, getPrototypeOf: Fe } = Object, Ie = globalThis, Le = Ie.trustedTypes, Re = Le ? Le.emptyScript : "", ze = Ie.reactiveElementPolyfillSupport, Be = (e, t) => e, Ve = {
	toAttribute(e, t) {
		switch (t) {
			case Boolean:
				e = e ? Re : null;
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
}, He = (e, t) => !Ae(e, t), Ue = {
	attribute: !0,
	type: String,
	converter: Ve,
	reflect: !1,
	useDefault: !1,
	hasChanged: He
};
Symbol.metadata ??= Symbol("metadata"), Ie.litPropertyMetadata ??= /* @__PURE__ */ new WeakMap();
var h = class extends HTMLElement {
	static addInitializer(e) {
		this._$Ei(), (this.l ??= []).push(e);
	}
	static get observedAttributes() {
		return this.finalize(), this._$Eh && [...this._$Eh.keys()];
	}
	static createProperty(e, t = Ue) {
		if (t.state && (t.attribute = !1), this._$Ei(), this.prototype.hasOwnProperty(e) && ((t = Object.create(t)).wrapped = !0), this.elementProperties.set(e, t), !t.noAccessor) {
			let n = Symbol(), r = this.getPropertyDescriptor(e, n, t);
			r !== void 0 && je(this.prototype, e, r);
		}
	}
	static getPropertyDescriptor(e, t, n) {
		let { get: r, set: i } = Me(this.prototype, e) ?? {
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
		return this.elementProperties.get(e) ?? Ue;
	}
	static _$Ei() {
		if (this.hasOwnProperty(Be("elementProperties"))) return;
		let e = Fe(this);
		e.finalize(), e.l !== void 0 && (this.l = [...e.l]), this.elementProperties = new Map(e.elementProperties);
	}
	static finalize() {
		if (this.hasOwnProperty(Be("finalized"))) return;
		if (this.finalized = !0, this._$Ei(), this.hasOwnProperty(Be("properties"))) {
			let e = this.properties, t = [...Ne(e), ...Pe(e)];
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
			for (let e of n) t.unshift(ke(e));
		} else e !== void 0 && t.push(ke(e));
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
		return Oe(e, this.constructor.elementStyles), e;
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
			let i = (n.converter?.toAttribute === void 0 ? Ve : n.converter).toAttribute(t, n.type);
			this._$Em = e, i == null ? this.removeAttribute(r) : this.setAttribute(r, i), this._$Em = null;
		}
	}
	_$AK(e, t) {
		let n = this.constructor, r = n._$Eh.get(e);
		if (r !== void 0 && this._$Em !== r) {
			let e = n.getPropertyOptions(r), i = typeof e.converter == "function" ? { fromAttribute: e.converter } : e.converter?.fromAttribute === void 0 ? Ve : e.converter;
			this._$Em = r;
			let a = i.fromAttribute(t, e.type);
			this[r] = a ?? this._$Ej?.get(r) ?? a, this._$Em = null;
		}
	}
	requestUpdate(e, t, n, r = !1, i) {
		if (e !== void 0) {
			let a = this.constructor;
			if (!1 === r && (i = this[e]), n ??= a.getPropertyOptions(e), !((n.hasChanged ?? He)(i, t) || n.useDefault && n.reflect && i === this._$Ej?.get(e) && !this.hasAttribute(a._$Eu(e, n)))) return;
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
h.elementStyles = [], h.shadowRootOptions = { mode: "open" }, h[Be("elementProperties")] = /* @__PURE__ */ new Map(), h[Be("finalized")] = /* @__PURE__ */ new Map(), ze?.({ ReactiveElement: h }), (Ie.reactiveElementVersions ??= []).push("2.1.2");
// node_modules/lit-html/lit-html.js
var We = globalThis, Ge = (e) => e, Ke = We.trustedTypes, qe = Ke ? Ke.createPolicy("lit-html", { createHTML: (e) => e }) : void 0, Je = "$lit$", g = `lit$${Math.random().toFixed(9).slice(2)}$`, Ye = "?" + g, Xe = `<${Ye}>`, _ = document, Ze = () => _.createComment(""), Qe = (e) => e === null || typeof e != "object" && typeof e != "function", $e = Array.isArray, et = (e) => $e(e) || typeof e?.[Symbol.iterator] == "function", tt = "[ 	\n\f\r]", nt = /<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g, rt = /-->/g, it = />/g, v = RegExp(`>|${tt}(?:([^\\s"'>=/]+)(${tt}*=${tt}*(?:[^ \t\n\f\r"'\`<>=]|("|')|))|$)`, "g"), at = /'/g, ot = /"/g, st = /^(?:script|style|textarea|title)$/i, ct = (e) => (t, ...n) => ({
	_$litType$: e,
	strings: t,
	values: n
}), y = ct(1), b = ct(2), x = Symbol.for("lit-noChange"), S = Symbol.for("lit-nothing"), lt = /* @__PURE__ */ new WeakMap(), C = _.createTreeWalker(_, 129);
function ut(e, t) {
	if (!$e(e) || !e.hasOwnProperty("raw")) throw Error("invalid template strings array");
	return qe === void 0 ? t : qe.createHTML(t);
}
var dt = (e, t) => {
	let n = e.length - 1, r = [], i, a = t === 2 ? "<svg>" : t === 3 ? "<math>" : "", o = nt;
	for (let t = 0; t < n; t++) {
		let n = e[t], s, c, l = -1, u = 0;
		for (; u < n.length && (o.lastIndex = u, c = o.exec(n), c !== null);) u = o.lastIndex, o === nt ? c[1] === "!--" ? o = rt : c[1] === void 0 ? c[2] === void 0 ? c[3] !== void 0 && (o = v) : (st.test(c[2]) && (i = RegExp("</" + c[2], "g")), o = v) : o = it : o === v ? c[0] === ">" ? (o = i ?? nt, l = -1) : c[1] === void 0 ? l = -2 : (l = o.lastIndex - c[2].length, s = c[1], o = c[3] === void 0 ? v : c[3] === "\"" ? ot : at) : o === ot || o === at ? o = v : o === rt || o === it ? o = nt : (o = v, i = void 0);
		let d = o === v && e[t + 1].startsWith("/>") ? " " : "";
		a += o === nt ? n + Xe : l >= 0 ? (r.push(s), n.slice(0, l) + Je + n.slice(l) + g + d) : n + g + (l === -2 ? t : d);
	}
	return [ut(e, a + (e[n] || "<?>") + (t === 2 ? "</svg>" : t === 3 ? "</math>" : "")), r];
}, ft = class e {
	constructor({ strings: t, _$litType$: n }, r) {
		let i;
		this.parts = [];
		let a = 0, o = 0, s = t.length - 1, c = this.parts, [l, u] = dt(t, n);
		if (this.el = e.createElement(l, r), C.currentNode = this.el.content, n === 2 || n === 3) {
			let e = this.el.content.firstChild;
			e.replaceWith(...e.childNodes);
		}
		for (; (i = C.nextNode()) !== null && c.length < s;) {
			if (i.nodeType === 1) {
				if (i.hasAttributes()) for (let e of i.getAttributeNames()) if (e.endsWith(Je)) {
					let t = u[o++], n = i.getAttribute(e).split(g), r = /([.?@])?(.*)/.exec(t);
					c.push({
						type: 1,
						index: a,
						name: r[2],
						strings: n,
						ctor: r[1] === "." ? gt : r[1] === "?" ? _t : r[1] === "@" ? vt : ht
					}), i.removeAttribute(e);
				} else e.startsWith(g) && (c.push({
					type: 6,
					index: a
				}), i.removeAttribute(e));
				if (st.test(i.tagName)) {
					let e = i.textContent.split(g), t = e.length - 1;
					if (t > 0) {
						i.textContent = Ke ? Ke.emptyScript : "";
						for (let n = 0; n < t; n++) i.append(e[n], Ze()), C.nextNode(), c.push({
							type: 2,
							index: ++a
						});
						i.append(e[t], Ze());
					}
				}
			} else if (i.nodeType === 8) {
				if (i.data === Ye) c.push({
					type: 2,
					index: a
				});
				else {
					let e = -1;
					for (; (e = i.data.indexOf(g, e + 1)) !== -1;) c.push({
						type: 7,
						index: a
					}), e += g.length - 1;
				}
			}
			a++;
		}
	}
	static createElement(e, t) {
		let n = _.createElement("template");
		return n.innerHTML = e, n;
	}
};
function w(e, t, n = e, r) {
	if (t === x) return t;
	let i = r === void 0 ? n._$Cl : n._$Co?.[r], a = Qe(t) ? void 0 : t._$litDirective$;
	return i?.constructor !== a && (i?._$AO?.(!1), a === void 0 ? i = void 0 : (i = new a(e), i._$AT(e, n, r)), r === void 0 ? n._$Cl = i : (n._$Co ??= [])[r] = i), i !== void 0 && (t = w(e, i._$AS(e, t.values), i, r)), t;
}
var pt = class {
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
		let { el: { content: t }, parts: n } = this._$AD, r = (e?.creationScope ?? _).importNode(t, !0);
		C.currentNode = r;
		let i = C.nextNode(), a = 0, o = 0, s = n[0];
		for (; s !== void 0;) {
			if (a === s.index) {
				let t;
				s.type === 2 ? t = new mt(i, i.nextSibling, this, e) : s.type === 1 ? t = new s.ctor(i, s.name, s.strings, this, e) : s.type === 6 && (t = new yt(i, this, e)), this._$AV.push(t), s = n[++o];
			}
			a !== s?.index && (i = C.nextNode(), a++);
		}
		return C.currentNode = _, r;
	}
	p(e) {
		let t = 0;
		for (let n of this._$AV) n !== void 0 && (n.strings === void 0 ? n._$AI(e[t]) : (n._$AI(e, n, t), t += n.strings.length - 2)), t++;
	}
}, mt = class e {
	get _$AU() {
		return this._$AM?._$AU ?? this._$Cv;
	}
	constructor(e, t, n, r) {
		this.type = 2, this._$AH = S, this._$AN = void 0, this._$AA = e, this._$AB = t, this._$AM = n, this.options = r, this._$Cv = r?.isConnected ?? !0;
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
		e = w(this, e, t), Qe(e) ? e === S || e == null || e === "" ? (this._$AH !== S && this._$AR(), this._$AH = S) : e !== this._$AH && e !== x && this._(e) : e._$litType$ === void 0 ? e.nodeType === void 0 ? et(e) ? this.k(e) : this._(e) : this.T(e) : this.$(e);
	}
	O(e) {
		return this._$AA.parentNode.insertBefore(e, this._$AB);
	}
	T(e) {
		this._$AH !== e && (this._$AR(), this._$AH = this.O(e));
	}
	_(e) {
		this._$AH !== S && Qe(this._$AH) ? this._$AA.nextSibling.data = e : this.T(_.createTextNode(e)), this._$AH = e;
	}
	$(e) {
		let { values: t, _$litType$: n } = e, r = typeof n == "number" ? this._$AC(e) : (n.el === void 0 && (n.el = ft.createElement(ut(n.h, n.h[0]), this.options)), n);
		if (this._$AH?._$AD === r) this._$AH.p(t);
		else {
			let e = new pt(r, this), n = e.u(this.options);
			e.p(t), this.T(n), this._$AH = e;
		}
	}
	_$AC(e) {
		let t = lt.get(e.strings);
		return t === void 0 && lt.set(e.strings, t = new ft(e)), t;
	}
	k(t) {
		$e(this._$AH) || (this._$AH = [], this._$AR());
		let n = this._$AH, r, i = 0;
		for (let a of t) i === n.length ? n.push(r = new e(this.O(Ze()), this.O(Ze()), this, this.options)) : r = n[i], r._$AI(a), i++;
		i < n.length && (this._$AR(r && r._$AB.nextSibling, i), n.length = i);
	}
	_$AR(e = this._$AA.nextSibling, t) {
		for (this._$AP?.(!1, !0, t); e !== this._$AB;) {
			let t = Ge(e).nextSibling;
			Ge(e).remove(), e = t;
		}
	}
	setConnected(e) {
		this._$AM === void 0 && (this._$Cv = e, this._$AP?.(e));
	}
}, ht = class {
	get tagName() {
		return this.element.tagName;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	constructor(e, t, n, r, i) {
		this.type = 1, this._$AH = S, this._$AN = void 0, this.element = e, this.name = t, this._$AM = r, this.options = i, n.length > 2 || n[0] !== "" || n[1] !== "" ? (this._$AH = Array(n.length - 1).fill(/* @__PURE__ */ new String()), this.strings = n) : this._$AH = S;
	}
	_$AI(e, t = this, n, r) {
		let i = this.strings, a = !1;
		if (i === void 0) e = w(this, e, t, 0), a = !Qe(e) || e !== this._$AH && e !== x, a && (this._$AH = e);
		else {
			let r = e, o, s;
			for (e = i[0], o = 0; o < i.length - 1; o++) s = w(this, r[n + o], t, o), s === x && (s = this._$AH[o]), a ||= !Qe(s) || s !== this._$AH[o], s === S ? e = S : e !== S && (e += (s ?? "") + i[o + 1]), this._$AH[o] = s;
		}
		a && !r && this.j(e);
	}
	j(e) {
		e === S ? this.element.removeAttribute(this.name) : this.element.setAttribute(this.name, e ?? "");
	}
}, gt = class extends ht {
	constructor() {
		super(...arguments), this.type = 3;
	}
	j(e) {
		this.element[this.name] = e === S ? void 0 : e;
	}
}, _t = class extends ht {
	constructor() {
		super(...arguments), this.type = 4;
	}
	j(e) {
		this.element.toggleAttribute(this.name, !!e && e !== S);
	}
}, vt = class extends ht {
	constructor(e, t, n, r, i) {
		super(e, t, n, r, i), this.type = 5;
	}
	_$AI(e, t = this) {
		if ((e = w(this, e, t, 0) ?? S) === x) return;
		let n = this._$AH, r = e === S && n !== S || e.capture !== n.capture || e.once !== n.once || e.passive !== n.passive, i = e !== S && (n === S || r);
		r && this.element.removeEventListener(this.name, this, n), i && this.element.addEventListener(this.name, this, e), this._$AH = e;
	}
	handleEvent(e) {
		typeof this._$AH == "function" ? this._$AH.call(this.options?.host ?? this.element, e) : this._$AH.handleEvent(e);
	}
}, yt = class {
	constructor(e, t, n) {
		this.element = e, this.type = 6, this._$AN = void 0, this._$AM = t, this.options = n;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	_$AI(e) {
		w(this, e);
	}
}, bt = {
	M: Je,
	P: g,
	A: Ye,
	C: 1,
	L: dt,
	R: pt,
	D: et,
	V: w,
	I: mt,
	H: ht,
	N: _t,
	U: vt,
	B: gt,
	F: yt
}, xt = We.litHtmlPolyfillSupport;
xt?.(ft, mt), (We.litHtmlVersions ??= []).push("3.3.3");
var St = (e, t, n) => {
	let r = n?.renderBefore ?? t, i = r._$litPart$;
	if (i === void 0) {
		let e = n?.renderBefore ?? null;
		r._$litPart$ = i = new mt(t.insertBefore(Ze(), e), e, void 0, n ?? {});
	}
	return i._$AI(e), i;
}, Ct = globalThis, T = class extends h {
	constructor() {
		super(...arguments), this.renderOptions = { host: this }, this._$Do = void 0;
	}
	createRenderRoot() {
		let e = super.createRenderRoot();
		return this.renderOptions.renderBefore ??= e.firstChild, e;
	}
	update(e) {
		let t = this.render();
		this.hasUpdated || (this.renderOptions.isConnected = this.isConnected), super.update(e), this._$Do = St(t, this.renderRoot, this.renderOptions);
	}
	connectedCallback() {
		super.connectedCallback(), this._$Do?.setConnected(!0);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._$Do?.setConnected(!1);
	}
	render() {
		return x;
	}
};
T._$litElement$ = !0, T.finalized = !0, Ct.litElementHydrateSupport?.({ LitElement: T });
var wt = Ct.litElementPolyfillSupport;
wt?.({ LitElement: T }), (Ct.litElementVersions ??= []).push("4.2.2");
// src/boiler.ts
function Tt() {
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
function E(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function Et(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function Dt(e) {
	let t = e?.state;
	if (typeof t != "string" || t.trim() === "") return null;
	let n = Number(t);
	return Number.isFinite(n) ? n : null;
}
function Ot(e, t) {
	if (t === void 0) return;
	let n = e[t];
	return E(n) && typeof n.state == "string" ? n : void 0;
}
function kt(e, t) {
	let n = Tt(), r = E(e.states) ? e.states : {}, i = be({
		devices: E(e.devices) ? e.devices : void 0,
		entities: E(e.entities) ? e.entities : void 0
	}, t), a = Ot(r, i.byKey.central_boiler_state);
	if (a !== void 0) {
		n.present = !0, (a.state === "on" || a.state === "off") && (n.state = a.state);
		let e = E(a.attributes) ? a.attributes : {};
		n.notReady = e.is_central_boiler_ready === !1;
		let t = E(e.central_boiler_manager) ? e.central_boiler_manager : {};
		t.activation_scheduled === !0 && (n.startsIn = Et(t.delayed_activation_sec)), n.countThreshold = Et(t.nb_active_device_for_boiler_threshold), n.powerThreshold = Et(t.total_power_active_for_boiler_threshold);
	}
	n.count = Dt(Ot(r, i.byKey.nb_device_active_boiler));
	let o = Ot(r, i.byKey.total_power_active_boiler);
	n.power = Dt(o);
	let s = E(o?.attributes) ? o.attributes.unit_of_measurement : void 0;
	return n.powerUnit = typeof s == "string" ? s : "", n;
}
var At = new Intl.Collator("en");
function jt(e) {
	if (!E(e.states)) return null;
	let t = [], n = !1;
	for (let [r, i] of Object.entries(e.states)) {
		if (!r.startsWith("climate.") || !E(i) || !E(i.attributes)) continue;
		let e = i.attributes.configuration;
		if (!E(e) || typeof e.is_used_by_central_boiler != "boolean" || (n = !0, e.is_used_by_central_boiler !== !0)) continue;
		let a = i.attributes.specific_states;
		if (!E(a) || a.is_device_active !== !0 || a.is_sleeping === !0) continue;
		let o = i.attributes.friendly_name;
		t.push(typeof o == "string" && o.trim() !== "" ? o : r);
	}
	return n ? t.sort((e, t) => At.compare(e, t) || (e < t ? -1 : +(e > t))) : null;
}
function Mt(e, t) {
	if (!E(e) || !E(t) || typeof t.entryId != "string" || t.entryId === "") return Tt();
	let n;
	try {
		n = kt(e, t.entryId);
	} catch {
		n = Tt();
	}
	try {
		n.callers = jt(e);
	} catch {
		n.callers = null;
	}
	return n;
}
// src/answer.ts
var Nt = [
	"heat",
	"idle",
	"defer"
], Pt = [
	"none",
	"partial",
	"full",
	"skipped"
], D = class extends Error {
	constructor(e) {
		super(`The answer has no usable ${e}`), this.part = e, this.name = "IncompleteAnswer";
	}
};
function O(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function k(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function A(e) {
	return typeof e == "string" ? e : null;
}
function Ft(e, t) {
	if (!(t in e)) throw new D(t);
	return e[t];
}
function It(e) {
	if (!O(e)) throw new D("zones");
	let t = e.id, n = e.title;
	if (typeof t != "string" || typeof n != "string") throw new D("zones");
	let r = typeof e.state == "string" && Pt.includes(e.state) ? e.state : null;
	return {
		id: t,
		title: n.trim() === "" ? t : n,
		state: r,
		role: A(e.role),
		rule: A(e.rule),
		blocked: A(e.blocked),
		problem: A(e.problem),
		alone: e.alone === !0,
		demand: k(e.demand),
		temperature: k(e.temperature),
		setpoint: k(e.setpoint),
		shortfall: k(e.shortfall),
		waiting_min: k(e.waiting_min)
	};
}
function Lt(e) {
	let t = O(e) ? e : {}, n = {};
	if (O(t.placeholders)) for (let [e, r] of Object.entries(t.placeholders)) (typeof r == "string" || typeof r == "number" && Number.isFinite(r)) && (n[e] = r);
	return {
		id: A(t.id) ?? "",
		key: A(t.key) ?? "",
		placeholders: n
	};
}
function Rt(e) {
	if (e === null) return null;
	if (!O(e)) throw new D("house");
	return {
		requests: k(e.requests),
		power_w: k(e.power_w)
	};
}
function zt(e) {
	if (!O(e)) throw new D("limits");
	return {
		call_on: k(e.call_on),
		call_off: k(e.call_off),
		power_on_w: k(e.power_on_w),
		power_off_w: k(e.power_off_w),
		demand_on: k(e.demand_on),
		demand_off: k(e.demand_off),
		demand_rule: e.demand_rule !== !1,
		wait_on: k(e.wait_on),
		wait_min: k(e.wait_min),
		very_cold_on: k(e.very_cold_on),
		partial_on: k(e.partial_on)
	};
}
function Bt(e, t) {
	let n = Ft(e, t);
	if (!Array.isArray(n)) throw new D(t);
	return n;
}
function Vt(e, t) {
	let n = Ft(e, t);
	if (typeof n != "string") throw new D(t);
	return n;
}
function Ht(e) {
	if (!O(e)) throw new D("answer");
	let t = Ft(e, "answer");
	if (typeof t != "string" || !Nt.includes(t)) throw new D("answer");
	return {
		answer: t,
		reason: Vt(e, "reason"),
		control: Vt(e, "control"),
		unit: Vt(e, "unit"),
		zones: Bt(e, "zones").map(It),
		others: Bt(e, "others").filter((e) => typeof e == "string"),
		issues: Bt(e, "issues").map(Lt),
		house: Rt(Ft(e, "house")),
		limits: zt(Ft(e, "limits"))
	};
}
// src/poll.ts
var Ut = "vtherm_fine_grained_demand/dashboard", Wt = 3e4, Gt = ["not_running", "unknown_command"];
function Kt(e, t = 0) {
	if (typeof e == "string" || typeof e == "number") return e;
	if (typeof e != "object" || !e) return;
	let n = e.error;
	if (n != null && t < 3) {
		let e = Kt(n, t + 1);
		if (e !== void 0) return e;
	}
	let r = e.code;
	return typeof r == "string" || typeof r == "number" ? r : void 0;
}
var qt = class {
	constructor(e, t) {
		this.host = e, this.onGood = t, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.onVisibility = () => {
			globalThis.document?.visibilityState === "visible" && this.expire();
		}, this.failing = !1, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.tick(), Wt)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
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
				view: Ht(await e.callWS({ type: Ut }))
			};
		} catch (e) {
			if (!this.connected || t < this.applied) return;
			this.applied = t, this.failing = !0;
			let n = Kt(e);
			if (typeof n == "string" && Gt.includes(n)) this.last = void 0, this.goodAt = void 0, this.show({ kind: "not_running" });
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
}, Jt = {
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
						requests: "Zones ask for heat",
						held: "Still asking (the votes are not yet down to the stop level)",
						power: "The power criterion",
						no_requests: "No zone asks",
						only_joining: "Only zones that may not call the boiler alone now ask",
						too_weak: "Zones ask, but too weakly to call the boiler",
						no_opening: "Zones ask, but none that may call the boiler is open, or not long enough yet",
						no_zone_data: "No zone to go by: no heat",
						no_clock: "No usable clock",
						bad_params: "The settings cannot be used",
						opening_unknown: "A zone asks, but whether it is open is not known: no heat",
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
				requests: { name: "Sum of the zones' votes" },
				power_criterion: {
					name: "Power criterion",
					state: {
						on: "On",
						off: "Off",
						not_set: "Not used"
					}
				},
				zones_calling: { name: "Zones asking (open)" },
				zones_not_open: { name: "Zones asking but not open" },
				zones_joining: { name: "Zones asking that may not call alone now" },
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
	switch: { zone_may_call: { name: "{zone} may call the boiler" } },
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
				none: "None",
				partial: "Partial",
				full: "Full",
				skipped: "Skipped (off or window open)"
			},
			state_attributes: {
				rule: {
					name: "Rule",
					state: {
						none: "None",
						demand: "Its regulator asks for heat",
						waited: "Below its setpoint for long",
						very_cold: "Very cold: asks until it has warmed up",
						lasting_demand: "Lasting demand",
						partial_shortfall: "Somewhat below its setpoint"
					}
				},
				role: {
					name: "In the boiler call",
					state: {
						counted: "Counted",
						power_only: "Counted by power only",
						opening: "Asks, its valve has just opened: counts after a short delay",
						closed: "Asks, but is closed",
						opening_unknown: "Asks; opening not known",
						joins: "Asks, but may not call the boiler alone now: counts once an open zone that may call asks too",
						quiet: "Adds nothing",
						unreadable: "Not readable"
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
						no_data: "No data"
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
				alone: { name: "May start the boiler alone" },
				may_call: { name: "May call the boiler (its switch)" },
				open: { name: "Really open" },
				demand: { name: "Demand (%)" },
				shortfall: { name: "Below its setpoint" },
				temperature_unit: { name: "Unit of the shortfall" },
				waiting_since: { name: "Waiting since" },
				asking_share: { name: "Share of time at full demand (%)" },
				rogue: { name: "Keeps asking" },
				never: {
					name: "Can never call",
					state: {
						weight_zero: "Counted with no weight",
						no_rule: "No rule can make it ask",
						never_open: "Asks, but is not open long enough"
					}
				}
			}
		}
	}
}, Yt = {
	vt_missing: {
		title: "Versatile Thermostat not found",
		description: "The plugin works with Versatile Thermostat's zones and central boiler, and Versatile Thermostat is not loaded. Install or enable it; the plugin waits for it."
	},
	vt_unsupported: {
		title: "Versatile Thermostat does not let the plugin read its zones",
		description: "This version of Versatile Thermostat does not accept the plugin's link to its thermostats, so no zone can be read and the plugin cannot decide: Versatile Thermostat's thresholds do. Update Versatile Thermostat, then reload it."
	},
	control_unsupported: {
		title: "Versatile Thermostat does not follow the plugin",
		description: "This version of Versatile Thermostat cannot ask a plugin about the boiler, or it refused the plugin (see the log). So the plugin does not reach the boiler, and Versatile Thermostat's thresholds decide. Update Versatile Thermostat. Once it is updated, the plugin decides about the boiler at once."
	},
	control_taken: {
		title: "Another plugin already decides about the boiler",
		description: "Versatile Thermostat lets one plugin decide, and {decider} is registered. Keep one of them, then restart this plugin."
	},
	boiler_left_on: {
		title: "The boiler may be left on",
		description: "Versatile Thermostat's central boiler was turned off while the boiler was on. Nothing switches the boiler off now: turn it off by hand. This message goes when the central boiler is turned on again in Versatile Thermostat, or when Home Assistant restarts."
	},
	boiler_not_configured: {
		title: "Versatile Thermostat's central boiler does not work with the plugin",
		description: "Versatile Thermostat does not ask the plugin, or cannot switch the boiler. Check in Versatile Thermostat that its central boiler has both commands, on and off, and that none of its central boiler's entities is disabled. Then reload Versatile Thermostat."
	},
	thresholds_zero: {
		title: "Versatile Thermostat's thresholds are both off",
		fix_flow: {
			step: { confirm: {
				title: "Set the number of active devices",
				description: "Both thresholds of Versatile Thermostat's central boiler are off. While the plugin does not work there is no heat at all, also after you disable or remove the plugin.\n\nConfirm, and the number of active devices is set to one: while the plugin does not work, Versatile Thermostat may then start the boiler when a zone is heating. You can also set a threshold in Versatile Thermostat yourself."
			} },
			error: {
				thresholds_not_known: "Versatile Thermostat's thresholds cannot be read now. Try again when it is running.",
				thresholds_not_found: "The number of active devices of Versatile Thermostat's central boiler was not found, or it is disabled. Set a threshold in Versatile Thermostat yourself.",
				thresholds_not_taken: "Versatile Thermostat did not take the new value. Try again, or set a threshold in Versatile Thermostat yourself."
			}
		}
	},
	no_zones: {
		title: "Versatile Thermostat's central boiler counts no zone",
		description: "No thermostat is ticked for Versatile Thermostat's central boiler, so the plugin never asks for heat. Tick the zones that heat from the boiler in each thermostat's settings in Versatile Thermostat."
	},
	safety_delay_missing: {
		title: "Versatile Thermostat has no safety delay",
		description: "The plugin does not know when to stop trusting the temperature of these zones: {zones}. Enter “Safety delay” in Versatile Thermostat's advanced settings (central, or the zone's own). Until then the plugin uses {minutes} minutes."
	},
	delays_add_up: {
		title: "The boiler's start delays add up",
		description: "“Time for the valve to open” in the plugin is {opening} s, and “{vt_field}” in Versatile Thermostat is {vt_delay} s. Together the boiler waits up to {total} s. The plugin waits for the valves itself, so you can set 0 in Versatile Thermostat. Then, while the plugin is not working, the boiler starts without a delay. If this is what you want, ignore this repair."
	},
	settings_replaced: {
		title: "Some settings could not be used",
		description: "Some stored settings could not be used and are back at their defaults: {settings}. Open the plugin's options: the menu names the parts concerned; “Save and finish” stores the defaults and this repair goes."
	},
	zone_unlinked: {
		title: "Zone {zone} cannot be reached",
		description: "The plugin cannot read zone {zone} through Versatile Thermostat. Reload Versatile Thermostat; if the thermostat's own entry shows an error, fix it there. Meanwhile the zone asks for nothing."
	},
	zone_not_ready: {
		title: "Zone {zone} is not ready",
		description: "Versatile Thermostat has not reported zone {zone} ready for a long time — often a device of the zone that is unavailable. Check the thermostat's devices. Meanwhile the zone asks for nothing."
	},
	zone_stale: {
		title: "Zone {zone}: its data are too old or unknown",
		description: "The temperature of zone {zone} has not been reported for too long, or its mode is not known. Check its temperature sensor and the thermostat's state in Versatile Thermostat, and that Versatile Thermostat's safety delay is not shorter than the gaps between readings. Meanwhile the zone asks for nothing."
	},
	zone_safety: {
		title: "Zone {zone} is in Versatile Thermostat's safety mode",
		description: "Versatile Thermostat does not trust the data of zone {zone} and keeps it in its safety mode. The plugin does the same: the zone asks for nothing until Versatile Thermostat leaves its safety mode."
	},
	zone_rogue: {
		title: "Zone {zone} keeps asking for heat",
		fix_flow: {
			step: { confirm: {
				title: "Zone {zone} keeps asking for heat",
				description: "Zone {zone} has been at full demand {share} % of its running time over {hours} hours: it keeps asking for more heat than it gets. Possible causes: a setpoint too high for the zone, an emitter too small, a valve that does not open (stuck shut, a failed actuator), a sensor in a cold or draughty spot. Nothing changes in the decision. Once you have fixed the cause, confirm: the plugin counts the zone's time again from zero."
			} },
			abort: {
				entry_missing: "The plugin's configuration is not loaded; try again once it is.",
				zone_gone: "This zone is no longer counted: nothing to reset."
			}
		}
	},
	zone_never_open: {
		title: "Zone {zone} asks for heat, but its valve or relay does not work long enough",
		description: "Zone {zone} has asked for heat for a long time, but its valve is open or its relay on too briefly for the boiler to heat it. With a relay, lengthen the zone's cycle in Versatile Thermostat (its guide suggests a much longer cycle than the default with a boiler), or check “Time for the valve to open” in the plugin. With a valve, check its opening threshold in Versatile Thermostat."
	},
	zone_no_rule: {
		title: "Zone {zone} can never ask for heat",
		description: "Zone {zone} runs, but its temperature or setpoint is unknown and no rule that is on can make it ask for heat. Check its sensor and setpoint in Versatile Thermostat."
	}
}, Xt = {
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
						requests: "Strefy proszą o ciepło",
						held: "Strefy wciąż proszą o ciepło (suma głosów nie spadła jeszcze do progu zakończenia)",
						power: "Kryterium mocy",
						no_requests: "Żadna strefa nie prosi o ciepło",
						only_joining: "Proszą tylko strefy, które teraz nie mogą same wzywać kotła",
						too_weak: "Strefy proszą o ciepło, ale za słabo, by wezwać kocioł",
						no_opening: "Strefy proszą o ciepło, ale żadna, która może wzywać kocioł, nie jest otwarta albo jest otwarta zbyt krótko",
						no_zone_data: "Brak danych z jakiejkolwiek strefy: nie grzać",
						no_clock: "Brak zegara, którego można użyć",
						bad_params: "Ustawień nie da się użyć",
						opening_unknown: "Strefa prosi o ciepło, ale nie wiadomo, czy jest otwarta: nie grzać",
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
				requests: { name: "Suma głosów stref" },
				power_criterion: {
					name: "Kryterium mocy",
					state: {
						on: "Włączone",
						off: "Wyłączone",
						not_set: "Nieużywane"
					}
				},
				zones_calling: { name: "Strefy proszące o ciepło (otwarte)" },
				zones_not_open: { name: "Strefy proszące o ciepło, ale nieotwarte" },
				zones_joining: { name: "Strefy proszące o ciepło, które teraz nie mogą same wzywać kotła" },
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
	switch: { zone_may_call: { name: "Strefa {zone} może wzywać kocioł" } },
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
				none: "Brak",
				partial: "Częściowa",
				full: "Pełna",
				skipped: "Pominięta (strefa wyłączona lub otwarte okno)"
			},
			state_attributes: {
				rule: {
					name: "Reguła",
					state: {
						none: "Brak",
						demand: "Regulator prosi o ciepło",
						waited: "Długo poniżej temperatury zadanej",
						very_cold: "Bardzo zimna: prosi, aż się dogrzeje",
						lasting_demand: "Długotrwałe zapotrzebowanie",
						partial_shortfall: "Trochę poniżej temperatury zadanej"
					}
				},
				role: {
					name: "Udział w wezwaniu kotła",
					state: {
						counted: "Liczona",
						power_only: "Liczona tylko przez kryterium mocy",
						opening: "Prosi o ciepło, zawór dopiero się otworzył: policzy się po krótkiej chwili",
						closed: "Prosi o ciepło, ale jest zamknięta",
						opening_unknown: "Prosi o ciepło; nie wiadomo, czy jest otwarta",
						joins: "Prosi o ciepło, ale teraz nie może sama wzywać kotła: policzy się, gdy poprosi też otwarta strefa, która może",
						quiet: "Nic nie wnosi",
						unreadable: "Nie da się jej odczytać"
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
						no_data: "brak danych"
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
				alone: { name: "Może sama uruchomić kocioł" },
				may_call: { name: "Może wzywać kocioł (jej przełącznik)" },
				open: { name: "Naprawdę otwarta" },
				demand: { name: "Zapotrzebowanie (%)" },
				shortfall: { name: "Niedogrzanie" },
				temperature_unit: { name: "Jednostka niedogrzania" },
				waiting_since: { name: "Czeka od" },
				asking_share: { name: "Udział czasu z pełnym zapotrzebowaniem (%)" },
				rogue: { name: "Prosi o ciepło niemal bez przerwy" },
				never: {
					name: "Nigdy nie wezwie kotła",
					state: {
						weight_zero: "Jest liczona, ale bez wagi",
						no_rule: "Żadna reguła nie sprawi, że poprosi o ciepło",
						never_open: "Prosi o ciepło, ale nie jest otwarta dość długo"
					}
				}
			}
		}
	}
}, Zt = {
	vt_missing: {
		title: "Nie znaleziono Versatile Thermostat",
		description: "Wtyczka pracuje ze strefami i kotłem centralnym Versatile Thermostat, a Versatile Thermostat nie jest załadowany. Zainstaluj go lub włącz; wtyczka na niego czeka."
	},
	vt_unsupported: {
		title: "Versatile Thermostat nie pozwala wtyczce odczytać swoich stref",
		description: "Ta wersja Versatile Thermostat nie przyjmuje połączenia wtyczki z jego termostatami, więc żadnej strefy nie da się odczytać i wtyczka nie może decydować: decydują progi Versatile Thermostat. Zaktualizuj Versatile Thermostat, a potem go przeładuj."
	},
	control_unsupported: {
		title: "Versatile Thermostat nie słucha wtyczki",
		description: "Ta wersja Versatile Thermostat nie umie zapytać wtyczki o kocioł albo odrzuciła wtyczkę (zobacz dziennik). Wtyczka nie sięga więc do kotła, a decydują progi Versatile Thermostat. Zaktualizuj Versatile Thermostat. Gdy będzie zaktualizowany, wtyczka od razu zacznie decydować o kotle."
	},
	control_taken: {
		title: "O kotle decyduje już inna wtyczka",
		description: "Versatile Thermostat pozwala decydować jednej wtyczce, a zarejestrowana jest {decider}. Zostaw jedną z nich, potem uruchom tę wtyczkę ponownie."
	},
	boiler_left_on: {
		title: "Kocioł mógł zostać włączony",
		description: "Kocioł centralny w Versatile Thermostat został wyłączony, gdy kocioł pracował. Teraz nic go nie wyłączy: wyłącz go ręcznie. Ta wiadomość zniknie, gdy kocioł centralny w Versatile Thermostat znów zostanie włączony albo gdy Home Assistant się zrestartuje."
	},
	boiler_not_configured: {
		title: "Kocioł centralny Versatile Thermostat nie współpracuje z wtyczką",
		description: "Versatile Thermostat nie pyta wtyczki albo nie może przełączać kotła. Sprawdź w Versatile Thermostat, czy jego kocioł centralny ma obie komendy, włączenia i wyłączenia, i czy żadna z encji kotła centralnego nie jest wyłączona. Potem przeładuj Versatile Thermostat."
	},
	thresholds_zero: {
		title: "Oba progi Versatile Thermostat są wyłączone",
		fix_flow: {
			step: { confirm: {
				title: "Ustaw liczbę aktywnych urządzeń",
				description: "Oba progi kotła centralnego Versatile Thermostat są wyłączone. Gdy wtyczka nie działa, nie ma żadnego ogrzewania, także po jej wyłączeniu lub usunięciu.\n\nPo potwierdzeniu liczba aktywnych urządzeń zostanie ustawiona na jeden: gdy wtyczka nie działa, Versatile Thermostat może wtedy uruchomić kocioł, gdy jakaś strefa grzeje. Możesz też samodzielnie ustawić próg w Versatile Thermostat."
			} },
			error: {
				thresholds_not_known: "Progów Versatile Thermostat nie da się teraz odczytać. Spróbuj ponownie, gdy będzie działał.",
				thresholds_not_found: "Nie znaleziono liczby aktywnych urządzeń kotła centralnego Versatile Thermostat albo jest wyłączona. Ustaw próg w Versatile Thermostat samodzielnie.",
				thresholds_not_taken: "Versatile Thermostat nie przyjął nowej wartości. Spróbuj ponownie albo ustaw próg w Versatile Thermostat samodzielnie."
			}
		}
	},
	no_zones: {
		title: "Kocioł centralny Versatile Thermostat nie liczy żadnej strefy",
		description: "Żaden termostat nie jest zaznaczony dla kotła centralnego Versatile Thermostat, więc wtyczka nigdy nie prosi o ciepło. Zaznacz kocioł centralny w ustawieniach każdego termostatu strefy grzanej z kotła w Versatile Thermostat."
	},
	safety_delay_missing: {
		title: "Versatile Thermostat nie ma zwłoki trybu bezpiecznego",
		description: "Wtyczka nie wie, po jakim czasie nie ufać temperaturze tych stref: {zones}. Wpisz „Zwłoka trybu bezpiecznego” w ustawieniach zaawansowanych Versatile Thermostat (centralnych albo strefy). Do tego czasu wtyczka przyjmuje {minutes} minut."
	},
	delays_add_up: {
		title: "Opóźnienia startu kotła się sumują",
		description: "„Czas na otwarcie zaworu” we wtyczce to {opening} s, a „{vt_field}” w Versatile Thermostat to {vt_delay} s. Razem kocioł czeka do {total} s. Wtyczka sama czeka na zawory, więc w Versatile Thermostat możesz ustawić 0. Wtedy, gdy wtyczka nie działa, kocioł rusza bez opóźnienia. Jeśli tak ma zostać, zignoruj tę naprawę."
	},
	settings_replaced: {
		title: "Części ustawień nie dało się użyć",
		description: "Części zapisanych ustawień nie dało się użyć i wróciły do domyślnych: {settings}. Otwórz opcje wtyczki: menu wskazuje, których części to dotyczy; „Zapisz i zakończ” zapisuje wartości domyślne i ta naprawa znika."
	},
	zone_unlinked: {
		title: "Nie można dotrzeć do strefy {zone}",
		description: "Wtyczka nie może odczytać strefy {zone} przez Versatile Thermostat. Przeładuj Versatile Thermostat; jeśli wpis samego termostatu pokazuje błąd, napraw go tam. Do tego czasu strefa o nic nie prosi."
	},
	zone_not_ready: {
		title: "Strefa {zone} nie jest gotowa",
		description: "Versatile Thermostat od dawna nie zgłosił gotowości strefy {zone} — często to niedostępne urządzenie strefy. Sprawdź urządzenia termostatu. Do tego czasu strefa o nic nie prosi."
	},
	zone_stale: {
		title: "Strefa {zone}: jej dane są za stare albo nieznane",
		description: "Temperatura strefy {zone} nie była zgłaszana zbyt długo albo jej tryb jest nieznany. Sprawdź jej czujnik temperatury i stan termostatu w Versatile Thermostat oraz czy zwłoka trybu bezpiecznego w Versatile Thermostat nie jest krótsza niż przerwy między odczytami. Do tego czasu strefa o nic nie prosi."
	},
	zone_safety: {
		title: "Strefa {zone} jest w trybie bezpieczeństwa Versatile Thermostat",
		description: "Versatile Thermostat nie ufa danym strefy {zone} i trzyma ją w trybie bezpieczeństwa. Wtyczka robi to samo: strefa o nic nie prosi, dopóki Versatile Thermostat nie wyjdzie z trybu bezpieczeństwa."
	},
	zone_rogue: {
		title: "Strefa {zone} ciągle prosi o ciepło",
		fix_flow: {
			step: { confirm: {
				title: "Strefa {zone} ciągle prosi o ciepło",
				description: "Strefa {zone} miała pełne zapotrzebowanie przez {share} % swojego czasu pracy w ciągu {hours} godz.: ciągle prosi o więcej ciepła, niż dostaje. Możliwe przyczyny: nastawa za wysoka dla strefy, za mały grzejnik, zawór, który się nie otwiera (zablokowany w pozycji zamkniętej, uszkodzony siłownik), czujnik w zimnym lub przewiewnym miejscu. W decyzji nic się nie zmienia. Gdy usuniesz przyczynę, potwierdź: wtyczka zacznie liczyć czas strefy od zera."
			} },
			abort: {
				entry_missing: "Konfiguracja wtyczki nie jest załadowana; spróbuj ponownie, gdy będzie.",
				zone_gone: "Ta strefa nie jest już liczona: nie ma czego zerować."
			}
		}
	},
	zone_never_open: {
		title: "Strefa {zone} prosi o ciepło, ale jej zawór lub przekaźnik działa za krótko",
		description: "Strefa {zone} od dawna prosi o ciepło, ale jej zawór jest otwarty albo przekaźnik włączony za krótko, by kocioł ją ogrzał. Przy przekaźniku wydłuż cykl strefy w Versatile Thermostat (jego poradnik zaleca przy kotle cykl dużo dłuższy od domyślnego) albo sprawdź „Czas na otwarcie zaworu” we wtyczce. Przy zaworze sprawdź jego próg otwarcia w Versatile Thermostat."
	},
	zone_no_rule: {
		title: "Strefa {zone} nigdy nie może poprosić o ciepło",
		description: "Strefa {zone} pracuje, ale jej temperatura lub nastawa jest nieznana, a żadna włączona reguła nie sprawi, że poprosi o ciepło. Sprawdź jej czujnik i nastawę w Versatile Thermostat."
	}
}, Qt = /*#__PURE__*/ JSON.parse("{\"loading\":\"Loading…\",\"not_running\":\"The plugin is not running\",\"unreadable\":\"Cannot be read now; trying again\",\"rule_unknown\":\"A rule this page does not know\",\"problem_unknown\":\"A problem this page does not know\",\"repair_unknown\":\"A problem is reported; see Repairs\",\"house\":{\"title\":\"Fine-Grained Demand: what the zones ask\",\"head\":{\"heat\":\"Heat needed\",\"no_heat\":\"No heat needed\",\"not_called\":\"The boiler is not called\",\"defer\":\"No answer now\"},\"why\":{\"requests\":\"Zones ask for heat\",\"held\":\"Zones still ask for some heat\",\"power\":\"The open zones together take enough heat\",\"no_requests\":\"No zone asks for heat\",\"too_little\":\"What the zones ask for is too little to start the boiler\",\"none_readable_asks\":\"No zone that can be read asks for heat\",\"no_opening\":\"Zones ask, but none that may call the boiler is open, or not long enough yet\",\"too_weak\":\"Zones ask, but too weakly to call the boiler\",\"only_joining\":\"Only zones that may not call the boiler alone now ask\",\"opening_unknown\":\"Zones ask, but it is not known whether they are open\",\"no_zone_data\":\"No zone can be read\",\"no_zone\":\"No zone to ask. Tick the zones that heat from the boiler in Versatile Thermostat\",\"last_failed\":\"The last answer; the newest check failed\",\"last_blind\":\"The last answer; Versatile Thermostat cannot be read now\",\"defer_failed\":\"The check failed\",\"defer_blind\":\"Versatile Thermostat cannot be read\",\"defer_bad_params\":\"The settings cannot be used\",\"defer_no_clock\":\"The clock cannot be used\",\"defer_other\":\"The plugin waits until it can judge again\",\"unknown\":\"The reason is not known to this page\"},\"control\":{\"active\":\"Versatile Thermostat follows this plugin. Its own counts and thresholds are only the backup\",\"waiting\":\"Versatile Thermostat is not asking this plugin now\",\"unsupported\":\"This answer is not used: Versatile Thermostat's thresholds decide. Update Versatile Thermostat, or see Repairs\",\"taken\":\"This answer is not used: another plugin decides\",\"not_configured\":\"This answer is not used: the central boiler is not set up in Versatile Thermostat\",\"unknown\":\"This page does not know how Versatile Thermostat treats this answer\"},\"boiler\":{\"on\":\"The boiler is on\",\"off\":\"The boiler is off\",\"unknown\":\"The boiler's state is not known\",\"not_ready\":\"Versatile Thermostat says the boiler is not ready\",\"starts_in\":\"Starts in up to {n} s\"},\"limits\":{\"requests\":\"Zones' votes: {requests}. The boiler starts from {call_on} and heats while there are more than {call_off}\",\"power\":\"Power asked: {power} W. The boiler starts at {on} W and stops below {off} W\",\"weights\":\"A cold zone has one vote, a slightly cold one half\"},\"vt_limits\":{\"head\":\"Versatile Thermostat's own thresholds decide now\",\"devices\":\"active devices {count}, threshold {n}\",\"power\":\"power {p}, threshold {m}\"},\"vt_callers\":{\"heating\":\"Heating now: {names}\",\"none\":\"No thermostat is heating now\"},\"zones\":{\"counted\":\"Zones that count: {n} of {m}\",\"closed\":\"Not counted, because closed\",\"opening\":\"Not counted yet, because their valve has just opened\",\"opening_unknown\":\"Not counted, because it is not known whether they are open\",\"joining\":\"Ask, but may not call the boiler alone now\",\"unreadable\":\"Cannot be read\",\"not_checked\":\"Zones not checked now\",\"power_only\":\"The power of its heating counts\",\"below\":\"{lack} below\",\"at_setpoint\":\"at its setpoint\"}},\"zone\":{\"title\":\"Fine-Grained Demand: does this zone ask for heat?\",\"failed\":\"Not known now: the last check failed\",\"unknown\":\"Not known now\",\"off\":\"No: the zone is off\",\"window_open\":\"No: its window is open\",\"skipped\":\"No: the zone is off or its window is open\",\"closed_asks\":\"It asks, but does not count: it is closed\",\"unknown_asks\":\"It asks, but does not count: it is not known whether it is open\",\"opening_asks\":\"Asks, its valve has just opened: counts after a short delay\",\"role_unknown\":\"This page does not know how this zone counts\",\"joins\":\"Asks, but may not call the boiler alone now: counts once an open zone that may call asks too\",\"joins_none\":\"Does not ask; may not call the boiler alone now\",\"closed_power\":\"It would count by the power of its heating, but it is closed\",\"unknown_power\":\"It would count by the power of its heating, but it is not known whether it is open\",\"full\":\"Yes, it asks for heat\",\"partial_heat\":\"Partly: it helps keep the heat on\",\"partial_other\":\"Partly: its request alone is usually not enough\",\"power_only\":\"It does not ask, but the power of its heating counts\",\"waiting\":\"Not yet: cooler than its setpoint for {n} min\",\"not_enough\":\"Not enough to ask\",\"not_enough_both\":\"Not enough to ask: close to its setpoint, and its demand is not high\",\"not_enough_close\":\"Not enough to ask: close to its setpoint\",\"not_enough_demand\":\"Not enough to ask: its demand is not high\",\"others\":\"No: Versatile Thermostat's central boiler does not count this thermostat. Tick it there if it heats from the boiler\",\"neither\":\"Not known yet\",\"cooler\":\"Cooler than its setpoint for {n} min\",\"double\":\"This zone counts double\",\"note\":\"The plugin does not decide about the boiler now; see the Overview\",\"demand\":\"Demand: {demand} (asks from {demand_on}, until below {demand_off})\",\"demand_no_rule\":\"Demand: {demand} (the plugin does not react to it now: switched off in the settings)\",\"below\":\"{lack} below its setpoint (asks from {wait_on} after {wait_min} min, from {very_cold_on} without waiting; helps from {partial_on})\",\"below_no_partial\":\"{lack} below its setpoint (asks from {wait_on} after {wait_min} min, from {very_cold_on} without waiting)\",\"at_setpoint\":\"At its setpoint (asks from {wait_on} after {wait_min} min, from {very_cold_on} without waiting; helps from {partial_on})\",\"at_setpoint_no_partial\":\"At its setpoint (asks from {wait_on} after {wait_min} min, from {very_cold_on} without waiting)\"},\"tile\":{\"title\":\"Zones\",\"none\":\"No Versatile Thermostat thermostat found\",\"thermostats\":{\"one\":\"{count} thermostat\",\"few\":\"{count} thermostats\",\"many\":\"{count} thermostats\",\"other\":\"{count} thermostats\"},\"head\":\"{total}, heating: {heating}\",\"state\":{\"full\":\"Full vote\",\"half\":\"Half vote\",\"none\":\"No vote\",\"unknown\":\"Not known\",\"heating\":\"Heating\",\"idle\":\"Not heating\",\"off\":\"Off\",\"unavailable\":\"Unavailable\"},\"count_item\":\"{label}: {n}\",\"bar\":\"Thermostats by state: {parts}\",\"total\":\"Together {requests} votes, the boiler starts from {call_on}\",\"not_running\":\"The plugin is not running, Versatile Thermostat decides. The counts are from Home Assistant\",\"unreadable\":\"The plugin's answer cannot be read now; the counts are from Home Assistant\",\"defer\":\"The plugin gives no answer now, Versatile Thermostat decides. The counts are from Home Assistant\",\"not_used\":\"The boiler does not use these votes now; the plugin's other tile says why\",\"alerts\":\"Alerts\",\"alert_open\":\"Open this thermostat\",\"alert\":{\"safety_detected\":\"safety mode\",\"heating_failure\":\"heating failure\",\"cooling_failure\":\"cooling failure\",\"underlying_unavailable\":\"equipment unavailable\",\"overpowering_detected\":\"too much power drawn\",\"not_ready\":\"thermostat not ready\",\"inhibition\":\"control withdrawn by a plugin\"}},\"zones\":{\"note\":{\"waiting\":\"Versatile Thermostat has not asked the plugin yet, so these votes do not decide\"}},\"tab\":{\"title\":\"Fine-Grained Demand\",\"overview\":\"Overview\",\"settings\":\"Settings\"},\"overview\":{\"now\":\"Now\",\"votes\":\"Votes of the zones\",\"day\":\"The last hours\",\"zones\":\"Zones\",\"repairs\":\"Problems the plugin reports\",\"no_zones\":\"No zone to show\",\"gauge\":{\"start\":\"the boiler starts from {n}\",\"start_unknown\":\"the start limit is not known\",\"aria\":\"Votes: {votes}. The boiler starts from {start}.\",\"aria_unknown\":\"The votes are not known now.\",\"aria_unused\":\"Votes: {votes}. {why}\",\"none\":\"No votes to show now.\"},\"zone\":{\"asks\":\"Asks for heat?\",\"temperature\":\"Temperature\",\"setpoint\":\"set to {setpoint}\",\"missing\":\"{lack} missing\",\"reached\":\"nothing missing\",\"unknown\":\"not known\"}},\"chart\":{\"empty\":\"The chart fills with time: nothing has been recorded yet.\",\"unreadable\":\"The record of the last 24 hours cannot be read now; trying again.\",\"no_record\":\"No record to show.\",\"failed\":\"The record could not be refreshed; this is how it was at {time}.\",\"now\":\"now\",\"hint\":\"Tap the chart to read a moment in words, or focus it and use the arrow keys.\",\"range\":\"Hours to show\",\"since\":\"The record begins at {time}, and so does the chart.\",\"slider\":\"Chart of the last hours\",\"votes_title\":\"Votes and the boiler's start limit\",\"votes_aria\":\"Votes over the last hours, with the start limit as it was then. The rows below say what each zone and the boiler's call did.\",\"limit_label\":\"the boiler starts from {n}\",\"zones_title\":\"Requests of the zones\",\"call_row\":\"Boiler call (the plugin's call, not the flame)\",\"power_title\":\"Power the zones ask for\",\"power_aria\":\"Power over the last hours. The boiler starts at {on} W and stops below {off} W.\",\"power_on\":\"Starts at {n} W\",\"power_off\":\"Stops below {n} W\",\"legend\":{\"title\":\"Legend\",\"votes\":\"Votes\",\"limit_on\":\"The boiler starts from (the limit as it was then)\",\"limit_off\":\"The boiler heats while there are more (the limit as it was then)\",\"full\":\"Has a vote\",\"half\":\"Half a vote\",\"uncounted\":\"Asks, but does not count\",\"none\":\"Does not ask\",\"nodata\":\"No data\",\"vt\":\"Versatile Thermostat or another plugin decided\"},\"state\":{\"none\":\"does not ask\",\"half\":\"half a vote\",\"half_uncounted\":\"asks for half a vote, does not count\",\"full\":\"has a vote\",\"full_uncounted\":\"asks, does not count\",\"unknown\":\"no data\",\"nodata\":\"no data\"},\"call\":{\"heat\":\"the plugin calls the boiler\",\"idle\":\"the plugin does not call the boiler\",\"vt\":\"Versatile Thermostat or another plugin decided\",\"nodata\":\"no data\"},\"duration\":{\"less\":\"under a minute\",\"minutes\":\"{m} min\",\"hours\":\"{h} h\",\"both\":\"{h} h {m} min\"},\"readout\":{\"title\":\"The chosen moment: {time}\",\"note\":\"In brackets: from when to when it was so.\",\"votes_label\":\"Votes\",\"votes\":\"{votes}; the boiler starts from {on} and heats while there are more than {off} ({range})\",\"zone\":\"{state} ({range})\",\"call_label\":\"Boiler call\",\"call\":\"{state} ({range})\",\"power_label\":\"Power\",\"power\":\"{power} W ({range})\",\"unknown\":\"no data ({range})\"}},\"settings\":{\"advanced\":\"Show advanced settings\",\"unauthorized\":\"Only administrators can change these settings.\",\"unreadable\":\"The settings cannot be read now.\",\"retry\":\"Try again\",\"save\":\"Save\",\"saving\":\"Saving…\",\"undo\":\"Undo\",\"unsaved\":\"Unsaved changes are lost when you leave this page.\",\"saved\":\"Saved.\",\"page_refused\":\"Nothing was saved. Fix the marked settings and save again.\",\"page_error\":\"Nothing was saved: this page could not be saved. Try again.\",\"save_failed\":\"The settings could not be saved. Nothing was marked as saved; try again.\",\"reread_failed\":\"The settings could not be read again. What you see is as it was.\",\"not_a_number\":\"This is not a number. Write digits, with a comma or a point for the decimals.\",\"ambiguous\":\"Write this without a thousands mark: 1500, or 1.5\",\"empty\":\"Enter a value.\",\"optional\":\"optional\",\"read_only\":\"This setting cannot be changed here. Change it in the plugin's options in Home Assistant.\",\"empty_value\":\"empty\",\"on\":\"on\",\"off\":\"off\",\"changed\":\"The settings were changed elsewhere in the meantime. Nothing was saved. They have been read again, so enter your changes again.\",\"bad_page\":\"This page of settings is no longer offered. The settings have been read again.\",\"lost\":\"What you had typed and not saved:\",\"lost_item\":\"{page}: {name}: {value}\",\"hidden\":\"Values you typed in settings that are hidden now are kept until you leave this page. They are saved only if you show the advanced settings again and save:\",\"restore_title\":\"Undo your changes in the advanced settings?\",\"restore_text\":\"Saving this page now sets the advanced settings back to their defaults. It cannot be undone.\",\"restore_confirm\":\"Restore defaults\",\"restore_cancel\":\"Do not restore\"}}"), $t = /*#__PURE__*/ JSON.parse("{\"loading\":\"Ładowanie…\",\"not_running\":\"Wtyczka nie działa\",\"unreadable\":\"Nie da się teraz odczytać; próbuję dalej\",\"rule_unknown\":\"Reguła, której ta strona nie zna\",\"problem_unknown\":\"Problem, którego ta strona nie zna\",\"repair_unknown\":\"Zgłoszono problem; zajrzyj do Napraw\",\"house\":{\"title\":\"Fine-Grained Demand: o co proszą strefy\",\"head\":{\"heat\":\"Ciepło potrzebne\",\"no_heat\":\"Ciepło niepotrzebne\",\"not_called\":\"Kocioł nie jest wzywany\",\"defer\":\"Teraz brak odpowiedzi\"},\"why\":{\"requests\":\"Strefy proszą o ciepło\",\"held\":\"Strefy wciąż trochę proszą o ciepło\",\"power\":\"Otwarte strefy razem odbiorą dość ciepła\",\"no_requests\":\"Żadna strefa nie prosi o ciepło\",\"too_little\":\"To, o co proszą strefy, to za mało, by uruchomić kocioł\",\"none_readable_asks\":\"Żadna ze stref, które da się odczytać, nie prosi o ciepło\",\"no_opening\":\"Strefy proszą o ciepło, ale żadna, która może wzywać kocioł, nie jest otwarta albo jest otwarta zbyt krótko\",\"too_weak\":\"Strefy proszą o ciepło, ale za słabo, by wezwać kocioł\",\"only_joining\":\"Proszą tylko strefy, które teraz nie mogą same wzywać kotła\",\"opening_unknown\":\"Strefy proszą o ciepło, ale nie wiadomo, czy są otwarte\",\"no_zone_data\":\"Żadnej strefy nie da się odczytać\",\"no_zone\":\"Nie ma stref, które mogłyby prosić. Zaznacz w Versatile Thermostat strefy ogrzewane z kotła\",\"last_failed\":\"To ostatnia odpowiedź; najnowsze sprawdzenie się nie udało\",\"last_blind\":\"To ostatnia odpowiedź; nie da się teraz odczytać Versatile Thermostat\",\"defer_failed\":\"Sprawdzenie się nie udało\",\"defer_blind\":\"Nie da się odczytać Versatile Thermostat\",\"defer_bad_params\":\"Ustawień nie da się użyć\",\"defer_no_clock\":\"Zegara nie da się użyć\",\"defer_other\":\"Wtyczka czeka, aż znowu będzie mogła ocenić\",\"unknown\":\"Ta strona nie zna powodu\"},\"control\":{\"active\":\"Versatile Thermostat słucha tej wtyczki. Jego własne liczniki i progi to tylko zapas\",\"waiting\":\"Versatile Thermostat nie pyta teraz tej wtyczki\",\"unsupported\":\"Ta odpowiedź nie jest używana: decydują progi Versatile Thermostat. Zaktualizuj Versatile Thermostat albo zajrzyj do Napraw\",\"taken\":\"Ta odpowiedź nie jest używana: decyduje inna wtyczka\",\"not_configured\":\"Ta odpowiedź nie jest używana: w Versatile Thermostat nie ustawiono kotła centralnego\",\"unknown\":\"Ta strona nie wie, jak Versatile Thermostat traktuje tę odpowiedź\"},\"boiler\":{\"on\":\"Kocioł jest włączony\",\"off\":\"Kocioł jest wyłączony\",\"unknown\":\"Stan kotła nieznany\",\"not_ready\":\"Versatile Thermostat zgłasza, że kocioł nie jest gotowy\",\"starts_in\":\"Ruszy najdalej za {n} s\"},\"limits\":{\"requests\":\"Głosy stref: {requests}. Kocioł rusza od {call_on} i grzeje, póki jest ich więcej niż {call_off}\",\"power\":\"Żądana moc: {power} W. Kocioł rusza od {on} W, a staje poniżej {off} W\",\"weights\":\"Zimna strefa ma jeden głos, trochę zimna pół\"},\"vt_limits\":{\"head\":\"Teraz decydują progi Versatile Thermostat\",\"devices\":\"aktywne urządzenia {count}, próg {n}\",\"power\":\"moc {p}, próg {m}\"},\"vt_callers\":{\"heating\":\"Teraz grzeją: {names}\",\"none\":\"Teraz nie grzeje żaden termostat\"},\"zones\":{\"counted\":\"Strefy, które się liczą: {n} z {m}\",\"closed\":\"Nie liczą się, bo są zamknięte\",\"opening\":\"Jeszcze nie liczą się, bo zawór dopiero się otworzył\",\"opening_unknown\":\"Nie liczą się, bo nie wiadomo, czy są otwarte\",\"joining\":\"Proszą, ale teraz nie mogą same wzywać kotła\",\"unreadable\":\"Nie da się odczytać\",\"not_checked\":\"Strefy teraz niesprawdzone\",\"power_only\":\"Liczy się moc jej ogrzewania\",\"below\":\"{lack} poniżej\",\"at_setpoint\":\"nastawa osiągnięta\"}},\"zone\":{\"title\":\"Fine-Grained Demand: czy ta strefa prosi o ciepło?\",\"failed\":\"Teraz nie wiadomo: ostatnie sprawdzenie się nie udało\",\"unknown\":\"Teraz nie wiadomo\",\"off\":\"Nie: strefa jest wyłączona\",\"window_open\":\"Nie: okno jest otwarte\",\"skipped\":\"Nie: strefa jest wyłączona albo okno jest otwarte\",\"closed_asks\":\"Prosi, ale się nie liczy: jest zamknięta\",\"unknown_asks\":\"Prosi, ale się nie liczy: nie wiadomo, czy jest otwarta\",\"opening_asks\":\"Prosi o ciepło, zawór dopiero się otworzył: policzy się po krótkiej chwili\",\"role_unknown\":\"Ta strona nie wie, jak liczy się ta strefa\",\"joins\":\"Prosi o ciepło, ale teraz nie może sama wzywać kotła: policzy się, gdy poprosi też otwarta strefa, która może\",\"joins_none\":\"Nie prosi; teraz nie może sama wzywać kotła\",\"closed_power\":\"Liczyłaby się moc jej ogrzewania, ale jest zamknięta\",\"unknown_power\":\"Liczyłaby się moc jej ogrzewania, ale nie wiadomo, czy jest otwarta\",\"full\":\"Tak, prosi o ciepło\",\"partial_heat\":\"Częściowo: pomaga utrzymać grzanie\",\"partial_other\":\"Częściowo: sama jej prośba zwykle nie wystarcza\",\"power_only\":\"Nie prosi, ale liczy się moc jej ogrzewania\",\"waiting\":\"Jeszcze nie: od {n} min chłodniejsza, niż ustawiono\",\"not_enough\":\"Za mało, by prosić\",\"not_enough_both\":\"Za mało, by prosić: blisko temperatury zadanej, a zapotrzebowanie nie jest duże\",\"not_enough_close\":\"Za mało, by prosić: blisko temperatury zadanej\",\"not_enough_demand\":\"Za mało, by prosić: zapotrzebowanie nie jest duże\",\"others\":\"Nie: kocioł centralny w Versatile Thermostat nie liczy tego termostatu. Zaznacz go tam, jeśli grzeje z kotła\",\"neither\":\"Jeszcze nie wiadomo\",\"cooler\":\"Od {n} min chłodniejsza, niż ustawiono\",\"double\":\"Ta strefa liczy się podwójnie\",\"note\":\"Wtyczka nie decyduje teraz o kotle; zobacz stronę Przegląd\",\"demand\":\"Zapotrzebowanie: {demand} (prosi od {demand_on}, przestaje poniżej {demand_off})\",\"demand_no_rule\":\"Zapotrzebowanie: {demand} (wtyczka na nie teraz nie reaguje: wyłączone w ustawieniach)\",\"below\":\"{lack} poniżej temperatury zadanej (prosi od {wait_on} po {wait_min} min, od {very_cold_on} bez czekania; pomaga od {partial_on})\",\"below_no_partial\":\"{lack} poniżej temperatury zadanej (prosi od {wait_on} po {wait_min} min, od {very_cold_on} bez czekania)\",\"at_setpoint\":\"Ma tyle, ile ustawiono (prosi od {wait_on} po {wait_min} min, od {very_cold_on} bez czekania; pomaga od {partial_on})\",\"at_setpoint_no_partial\":\"Ma tyle, ile ustawiono (prosi od {wait_on} po {wait_min} min, od {very_cold_on} bez czekania)\"},\"tile\":{\"title\":\"Strefy\",\"none\":\"Nie znaleziono termostatów Versatile Thermostat\",\"thermostats\":{\"one\":\"{count} termostat\",\"few\":\"{count} termostaty\",\"many\":\"{count} termostatów\",\"other\":\"{count} termostatu\"},\"head\":\"{total}, grzeją: {heating}\",\"state\":{\"full\":\"Cały głos\",\"half\":\"Pół głosu\",\"none\":\"Bez głosu\",\"unknown\":\"Nie wiadomo\",\"heating\":\"Grzeją\",\"idle\":\"Nie grzeją\",\"off\":\"Wyłączone\",\"unavailable\":\"Niedostępne\"},\"count_item\":\"{label}: {n}\",\"bar\":\"Termostaty według stanu: {parts}\",\"total\":\"Razem głosów: {requests}, kocioł rusza od {call_on}\",\"not_running\":\"Wtyczka nie działa, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta\",\"unreadable\":\"Nie da się teraz odczytać odpowiedzi wtyczki; liczby pochodzą z Home Assistanta\",\"defer\":\"Wtyczka nie daje teraz odpowiedzi, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta\",\"not_used\":\"Kocioł nie używa teraz tych głosów; powód podaje drugi kafelek wtyczki\",\"alerts\":\"Alerty\",\"alert_open\":\"Otwórz ten termostat\",\"alert\":{\"safety_detected\":\"tryb bezpieczny\",\"heating_failure\":\"awaria grzania\",\"cooling_failure\":\"awaria chłodzenia\",\"underlying_unavailable\":\"niedostępne urządzenie\",\"overpowering_detected\":\"za duży pobór mocy\",\"not_ready\":\"termostat niegotowy\",\"inhibition\":\"wtyczka wstrzymała sterowanie\"}},\"zones\":{\"note\":{\"waiting\":\"Versatile Thermostat jeszcze nie zapytał wtyczki, więc te głosy nie decydują\"}},\"tab\":{\"title\":\"Fine-Grained Demand\",\"overview\":\"Podgląd\",\"settings\":\"Ustawienia\"},\"overview\":{\"now\":\"Teraz\",\"votes\":\"Głosy stref\",\"day\":\"Ostatnie godziny\",\"zones\":\"Strefy\",\"repairs\":\"Problemy zgłoszone przez wtyczkę\",\"no_zones\":\"Brak stref do pokazania\",\"gauge\":{\"start\":\"kocioł rusza od {n}\",\"start_unknown\":\"nie znamy progu startu\",\"aria\":\"Głosy: {votes}. Kocioł rusza od {start}.\",\"aria_unknown\":\"Głosów teraz nie znamy.\",\"aria_unused\":\"Głosy: {votes}. {why}\",\"none\":\"Teraz nie ma głosów do pokazania.\"},\"zone\":{\"asks\":\"Prosi o ciepło?\",\"temperature\":\"Temperatura\",\"setpoint\":\"nastawa {setpoint}\",\"missing\":\"brakuje {lack}\",\"reached\":\"nic nie brakuje\",\"unknown\":\"nie wiadomo\"}},\"chart\":{\"empty\":\"Wykres wypełni się z czasem: nic jeszcze nie zapisano.\",\"unreadable\":\"Nie da się teraz odczytać zapisu z ostatnich 24 godzin; próbuję dalej.\",\"no_record\":\"Brak zapisu do pokazania.\",\"failed\":\"Nie udało się odświeżyć zapisu; to stan z {time}.\",\"now\":\"teraz\",\"hint\":\"Dotknij wykresu, żeby przeczytać wybraną chwilę, albo wejdź w niego i użyj strzałek.\",\"range\":\"Ile godzin pokazać\",\"since\":\"Zapis zaczyna się o {time}, więc wykres też.\",\"slider\":\"Wykres ostatnich godzin\",\"votes_title\":\"Głosy i próg startu kotła\",\"votes_aria\":\"Głosy w ostatnich godzinach z progiem startu takim, jaki był wtedy. Wiersze niżej mówią, co robiła każda strefa i wezwanie kotła.\",\"limit_label\":\"kocioł rusza od {n}\",\"zones_title\":\"Prośby stref\",\"call_row\":\"Wezwanie kotła (wezwanie wtyczki, nie płomień)\",\"power_title\":\"Moc, o którą proszą strefy\",\"power_aria\":\"Moc w ostatnich godzinach. Kocioł rusza od {on} W i staje poniżej {off} W.\",\"power_on\":\"Rusza od {n} W\",\"power_off\":\"Staje poniżej {n} W\",\"legend\":{\"title\":\"Legenda\",\"votes\":\"Głosy\",\"limit_on\":\"Kocioł rusza od (taki próg był wtedy)\",\"limit_off\":\"Kocioł grzeje, dopóki jest więcej (taki próg był wtedy)\",\"full\":\"Ma głos\",\"half\":\"Pół głosu\",\"uncounted\":\"Prosi, ale się nie liczy\",\"none\":\"Nie prosi\",\"nodata\":\"Brak danych\",\"vt\":\"Decydował Versatile Thermostat lub inna wtyczka\"},\"state\":{\"none\":\"nie prosi\",\"half\":\"pół głosu\",\"half_uncounted\":\"prosi o pół głosu, ale się nie liczy\",\"full\":\"ma głos\",\"full_uncounted\":\"prosi, ale się nie liczy\",\"unknown\":\"brak danych\",\"nodata\":\"brak danych\"},\"call\":{\"heat\":\"wtyczka wzywa kocioł\",\"idle\":\"wtyczka nie wzywa kotła\",\"vt\":\"decydował Versatile Thermostat lub inna wtyczka\",\"nodata\":\"brak danych\"},\"duration\":{\"less\":\"mniej niż minutę\",\"minutes\":\"{m} min\",\"hours\":\"{h} godz.\",\"both\":\"{h} godz. {m} min\"},\"readout\":{\"title\":\"Wybrana chwila: {time}\",\"note\":\"W nawiasie: od kiedy do kiedy tak było.\",\"votes_label\":\"Głosy\",\"votes\":\"{votes}; kocioł rusza od {on} i grzeje, dopóki jest więcej niż {off} ({range})\",\"zone\":\"{state} ({range})\",\"call_label\":\"Wezwanie kotła\",\"call\":\"{state} ({range})\",\"power_label\":\"Moc\",\"power\":\"{power} W ({range})\",\"unknown\":\"brak danych ({range})\"}},\"settings\":{\"advanced\":\"Pokaż ustawienia zaawansowane\",\"unauthorized\":\"Ustawienia mogą zmieniać tylko administratorzy.\",\"unreadable\":\"Nie da się teraz odczytać ustawień.\",\"retry\":\"Spróbuj jeszcze raz\",\"save\":\"Zapisz\",\"saving\":\"Zapisuję…\",\"undo\":\"Cofnij\",\"unsaved\":\"Niezapisane zmiany przepadną po wyjściu ze strony.\",\"saved\":\"Zapisano.\",\"page_refused\":\"Nic nie zapisano. Popraw zaznaczone ustawienia i zapisz jeszcze raz.\",\"page_error\":\"Nic nie zapisano: tej strony nie dało się zapisać. Spróbuj jeszcze raz.\",\"save_failed\":\"Nie udało się zapisać ustawień. Nic nie jest oznaczone jako zapisane; spróbuj jeszcze raz.\",\"reread_failed\":\"Nie udało się odczytać ustawień jeszcze raz. Widzisz je tak, jak były.\",\"not_a_number\":\"To nie jest liczba. Wpisz cyfry, ułamek po przecinku lub kropce.\",\"ambiguous\":\"Wpisz bez znaku tysięcy: 1500 albo 1,5\",\"empty\":\"Wpisz wartość.\",\"optional\":\"opcjonalne\",\"read_only\":\"Tego ustawienia nie można tu zmienić. Zmienisz je w opcjach wtyczki w Home Assistant.\",\"empty_value\":\"puste\",\"on\":\"włączone\",\"off\":\"wyłączone\",\"changed\":\"Ustawienia zmieniono w międzyczasie w innym miejscu. Nic nie zapisano. Odczytano je jeszcze raz, więc wpisz swoje zmiany od nowa.\",\"bad_page\":\"Ta strona ustawień nie jest już dostępna. Ustawienia odczytano jeszcze raz.\",\"lost\":\"Wpisane, a niezapisane wartości:\",\"lost_item\":\"{page}: {name}: {value}\",\"hidden\":\"Wartości wpisane w ukrytych teraz ustawieniach zostają do wyjścia ze strony. Zapiszą się tylko, gdy znów pokażesz ustawienia zaawansowane i zapiszesz:\",\"restore_title\":\"Cofnąć zmiany w ustawieniach zaawansowanych?\",\"restore_text\":\"Zapis tej strony teraz przywróci ustawienia zaawansowane do domyślnych. Tego nie da się cofnąć.\",\"restore_confirm\":\"Przywróć domyślne\",\"restore_cancel\":\"Nie przywracaj\"}}");
// src/texts.ts
function en(e, t = "") {
	let n = {};
	for (let [r, i] of Object.entries(e)) typeof i == "string" ? n[`${t}${r}`] = i : Object.assign(n, en(i, `${t}${r}.`));
	return n;
}
var tn = _e(en({
	entity: Jt,
	issues: Yt,
	dashboard: Qt
}), { pl: en({
	entity: Xt,
	issues: Zt,
	dashboard: $t
}) }), { t: nn } = tn;
// src/shared.ts
function j(e, t) {
	return t?.language || e || tn.language;
}
function M(e) {
	return (t, n) => tn.resolve(e, t, n);
}
function rn(e) {
	try {
		return Intl.getCanonicalLocales(e)[0] ?? "en";
	} catch (e) {
		if (e instanceof RangeError) return "en";
		throw e;
	}
}
function N(e, t, n, r = 0) {
	let i = new Intl.NumberFormat(rn(t), {
		numberingSystem: "latn",
		minimumFractionDigits: r,
		maximumFractionDigits: n,
		useGrouping: !1
	}).format(e);
	return /^-0([.,]0+)?$/.test(i) ? i.slice(1) : i;
}
// src/history.ts
var an = "vtherm_fine_grained_demand/history", on = 3e5, sn = 6e4, cn = [
	"none",
	"half",
	"half_uncounted",
	"full",
	"full_uncounted",
	"unknown"
];
function ln(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function un(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function P(e) {
	let t = un(e);
	return t === null || t < 0 ? null : t;
}
function F(e, t) {
	let n = un(e);
	if (n === null) throw new D(t);
	return n;
}
function dn(e, t) {
	let n = e[t];
	if (!Array.isArray(n)) throw new D(t);
	return n;
}
function fn(e) {
	if (!ln(e) || typeof e.id != "string" || typeof e.title != "string") throw new D("zones");
	return {
		id: e.id,
		title: e.title.trim() === "" ? e.id : e.title
	};
}
function pn(e) {
	return e === "plugin" || e === "vt" ? e : "unknown";
}
function mn(e, t) {
	if (!Array.isArray(e) || e.length < 7 || !Array.isArray(e[6])) throw new D("points");
	let n = [];
	for (let r of e[6]) {
		if (!Array.isArray(r) || r.length !== 2) throw new D("points");
		let [e, i] = r;
		if (typeof e != "number" || !Number.isInteger(e) || e < 0 || e >= t) throw new D("points");
		n.push({
			zone: e,
			mark: typeof i == "string" && cn.includes(i) ? i : "unknown"
		});
	}
	return {
		at: F(e[0], "points"),
		votes: P(e[1]),
		call: typeof e[2] == "boolean" ? e[2] : null,
		callOn: P(e[3]),
		callOff: P(e[4]),
		decidedBy: pn(e[5]),
		changes: n
	};
}
function hn(e) {
	if (e === null) return null;
	if (!ln(e) || !Array.isArray(e.points)) throw new D("power");
	return {
		onW: P(e.on_w),
		offW: P(e.off_w),
		points: e.points.map((e) => {
			if (!Array.isArray(e) || e.length < 2) throw new D("power");
			return {
				at: F(e[0], "power"),
				watts: P(e[1])
			};
		})
	};
}
function gn(e) {
	if (!ln(e)) throw new D("answer");
	let t = F(e.from, "from"), n = F(e.to, "to");
	if (!(t < n)) throw new D("from");
	let r = dn(e, "zones").map(fn), i = dn(e, "points").map((e) => mn(e, r.length));
	for (let e = 1; e < i.length; e += 1) {
		let t = i[e - 1], n = i[e];
		if (t !== void 0 && n !== void 0 && n.at < t.at) throw new D("points");
	}
	let a = [];
	for (let t of dn(e, "gaps")) {
		if (!Array.isArray(t) || t.length < 2) throw new D("gaps");
		let e = F(t[0], "gaps"), n = F(t[1], "gaps");
		e < n && a.push([e, n]);
	}
	if (!("power" in e)) throw new D("power");
	return {
		from: t,
		to: n,
		zones: r,
		points: i,
		power: hn(e.power),
		gaps: a
	};
}
var _n = class {
	constructor(e) {
		this.host = e, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.giveUps = /* @__PURE__ */ new Set(), this.onVisibility = () => {
			this.connected && globalThis.document?.visibilityState === "visible" && (this.goodAt !== void 0 && Date.now() - this.goodAt < 3e5 || (this.ask(), this.host.requestUpdate()));
		}, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.ask(), on)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
	}
	hostDisconnected() {
		this.connected = !1, this.started = !1, globalThis.document?.removeEventListener("visibilitychange", this.onVisibility), this.timer !== void 0 && clearInterval(this.timer), this.timer = void 0;
		for (let e of this.giveUps) clearTimeout(e);
		this.giveUps.clear(), this.latest += 1, this.applied = this.latest;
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
				r = setTimeout(() => t({ code: "timeout" }), sn), this.giveUps.add(r);
			});
			n = gn(await Promise.race([e.callWS({ type: an }), t]));
		} catch (e) {
			if (!this.connected || t < this.applied) return;
			this.applied = t;
			let n = Kt(e);
			typeof n == "string" && Gt.includes(n) ? (this.goodAt = void 0, this.show({ kind: "not_running" })) : this.shown.kind === "view" ? this.show({
				kind: "view",
				view: this.shown.view,
				failed: !0
			}) : this.show({ kind: "unreadable" });
			return;
		} finally {
			clearTimeout(r), r !== void 0 && this.giveUps.delete(r);
		}
		!this.connected || t < this.applied || (this.applied = t, this.goodAt = Date.now(), this.show({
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
function vn(e, t, n) {
	let r = e.map(([e, r]) => [Math.max(e, t), Math.min(r, n)]).filter(([e, t]) => e < t).sort((e, t) => e[0] - t[0] || e[1] - t[1]), i = [];
	for (let e of r) {
		let t = i[i.length - 1];
		t !== void 0 && e[0] <= t[1] ? t[1] = Math.max(t[1], e[1]) : i.push([e[0], e[1]]);
	}
	return i;
}
function yn(e) {
	let { from: t, to: n } = e, r = vn(e.gaps, t, n), i = /* @__PURE__ */ new Set([t, n]);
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
function bn(e, t) {
	let n = [];
	for (let r of e) {
		let e = n[n.length - 1];
		e !== void 0 && t(e, r) ? e.to = r.to : n.push({ ...r });
	}
	return n;
}
function xn(e) {
	return e.decidedBy === "vt" ? "vt" : e.decidedBy === "unknown" || e.call === null ? "nodata" : e.call ? "heat" : "idle";
}
function Sn(e) {
	let t = yn(e), n = [], r = e.zones.map(() => "unknown");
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
			votes: t?.votes ?? null,
			callOn: t?.callOn ?? null,
			callOff: t?.callOff ?? null,
			decidedBy: t?.decidedBy ?? "unknown"
		}), a.push({
			from: r.from,
			to: r.to,
			kind: t === void 0 ? "nodata" : xn(t)
		}), o.forEach((e, t) => {
			e.push({
				from: r.from,
				to: r.to,
				kind: s?.[t] ?? "nodata"
			});
		});
	}
	let s = null;
	if (e.power !== null) {
		let n = e.power.points, r = -1, i = [];
		for (let e of t) {
			for (; r + 1 < n.length && (n[r + 1]?.at ?? Infinity) <= e.from;) r += 1;
			let t = e.index !== null && r >= 0;
			i.push({
				from: e.from,
				to: e.to,
				watts: t ? n[r]?.watts ?? null : null
			});
		}
		s = {
			onW: e.power.onW,
			offW: e.power.offW,
			spans: bn(i, (e, t) => e.watts === t.watts)
		};
	}
	return {
		from: e.from,
		to: e.to,
		empty: e.points.length === 0,
		votes: bn(i, (e, t) => e.gap === t.gap && e.votes === t.votes && e.callOn === t.callOn && e.callOff === t.callOff && e.decidedBy === t.decidedBy),
		zones: e.zones.map((e, t) => ({
			id: e.id,
			title: e.title,
			spans: bn(o[t] ?? [], (e, t) => e.kind === t.kind)
		})),
		call: bn(a, (e, t) => e.kind === t.kind),
		power: s
	};
}
var Cn = [
	1,
	6,
	24
], wn = 900;
function Tn(e) {
	let t = [
		e.votes.find((e) => !e.gap && (e.votes !== null || e.decidedBy === "vt")),
		e.call.find((e) => e.kind !== "nodata"),
		...e.zones.map((e) => e.spans.find((e) => e.kind !== "nodata" && e.kind !== "unknown"))
	].flatMap((e) => e === void 0 ? [] : [e.from]);
	return t.length === 0 ? e.from : Math.min(...t);
}
function En(e, t) {
	return e.filter((e) => e.to > t).map((e) => e.from < t ? {
		...e,
		from: t
	} : e);
}
function Dn(e, t) {
	let n = Math.min(Math.max(e.to - t * 3600, Tn(e)), e.to - wn), r = Math.max(e.from, n);
	return r === e.from ? e : {
		...e,
		from: r,
		votes: En(e.votes, r),
		zones: e.zones.map((e) => ({
			...e,
			spans: En(e.spans, r)
		})),
		call: En(e.call, r),
		power: e.power === null ? null : {
			...e.power,
			spans: En(e.power.spans, r)
		}
	};
}
function I(e, t) {
	if (e.length === 0) return;
	let n = 0, r = e.length - 1;
	for (; n < r;) {
		let i = n + r + 1 >> 1;
		(e[i]?.from ?? Infinity) <= t ? n = i : r = i - 1;
	}
	return e[n];
}
var On = {
	full: 7,
	full_uncounted: 6,
	half: 5,
	half_uncounted: 4,
	unknown: 3,
	nodata: 2,
	none: 1
}, kn = {
	heat: 4,
	vt: 3,
	nodata: 2,
	idle: 1
};
function An(e, t, n, r, i) {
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
var jn = (e, t, n, r) => An(e, t, n, r, On), Mn = (e, t, n, r) => An(e, t, n, r, kn);
function Nn(e) {
	let t = 0;
	for (let n of e) for (let e of [
		n.votes,
		n.callOn,
		n.callOff
	]) e !== null && e > t && (t = e);
	let n = Math.max(2, Math.ceil(t)), r = n <= 4 ? 1 : n <= 10 ? 2 : Math.ceil(n / 5), i = [];
	for (let e = 0; e <= n; e += r) i.push(e);
	return {
		max: n,
		ticks: i
	};
}
function Pn(e, t, n) {
	let r = Math.max(t ?? 0, n ?? 0);
	for (let t of e) t.watts !== null && t.watts > r && (r = t.watts);
	if (r <= 0) return {
		max: 1,
		ticks: [0, 1]
	};
	let i = 10 ** Math.floor(Math.log10(r)), a = [
		1,
		2,
		5,
		10
	].map((e) => e * i).find((e) => e >= r) ?? 10 * i;
	return {
		max: a,
		ticks: [
			0,
			a / 2,
			a
		]
	};
}
var Fn = /* @__PURE__ */ new Map();
function In(e, t, n) {
	let r = `${n}|${e}`, i = Fn.get(r);
	return i === void 0 && (i = new Intl.DateTimeFormat(rn(e), t), Fn.set(r, i)), i;
}
function Ln(e, t) {
	return In(t, {
		hour: "2-digit",
		minute: "2-digit"
	}, "clock").format(/* @__PURE__ */ new Date(e * 1e3));
}
function Rn(e, t, n) {
	return zn(e, t, n) ? Ln(e, n) : Bn(e, n);
}
function zn(e, t, n) {
	let r = In(n, {
		year: "numeric",
		month: "numeric",
		day: "numeric"
	}, "day");
	return r.format(/* @__PURE__ */ new Date(e * 1e3)) === r.format(/* @__PURE__ */ new Date(t * 1e3));
}
function Bn(e, t) {
	return `${In(t, { weekday: "short" }, "week").format(/* @__PURE__ */ new Date(e * 1e3))} ${Ln(e, t)}`;
}
var Vn = [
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
function Hn(e, t, n) {
	return Vn.find((r) => (t - e) / (r * 3600) <= n) ?? 6;
}
function Un(e, t, n, r) {
	let i = [], a = /* @__PURE__ */ new Date(e * 1e3);
	if (a.setMinutes(0, 0, 0), n < 1) {
		let o = Math.round(n * 60) * 60, s = Math.floor((t - a.getTime() / 1e3) / o);
		for (let t = 0; t <= Math.min(s, 60); t += 1) {
			let n = a.getTime() / 1e3 + t * o;
			n >= e && i.push({
				at: n,
				label: Ln(n, r)
			});
		}
		return i;
	}
	for (let o = 0; o < 27 && a.getTime() / 1e3 <= t; o += 1) {
		let t = a.getTime() / 1e3;
		t >= e && a.getHours() % n === 0 && i.push({
			at: t,
			label: Ln(t, r)
		}), a.setHours(a.getHours() + 1);
	}
	return i;
}
function Wn(e, t, n) {
	let r = Math.round(e / 60);
	if (!(r >= 1)) return t("dashboard.chart.duration.less");
	let i = Math.floor(r / 60), a = r % 60, o = {
		h: N(i, n, 0),
		m: N(a, n, 0)
	};
	return t(i === 0 ? "dashboard.chart.duration.minutes" : a === 0 ? "dashboard.chart.duration.hours" : "dashboard.chart.duration.both", o);
}
function Gn(e, t, n, r) {
	let i = /* @__PURE__ */ new Map();
	for (let t of e) i.set(t.kind, (i.get(t.kind) ?? 0) + (t.to - t.from));
	return [...i.entries()].sort((e, t) => t[1] - e[1]).map(([e, i]) => `${t(e)}: ${Wn(i, n, r)}`).join("; ");
}
var Kn = [
	"none",
	"half",
	"half_uncounted",
	"full",
	"full_uncounted",
	"unknown",
	"nodata"
];
function qn(e, t) {
	return t(`dashboard.chart.state.${Kn.includes(e) ? e : "unknown"}`);
}
function Jn(e, t) {
	return t(`dashboard.chart.call.${e}`);
}
function Yn(e, t, n, r) {
	return zn(e, t, r) ? `${Rn(e, n, r)}–${Ln(t, r)}` : `${Bn(e, r)}–${Bn(t, r)}`;
}
function Xn(e, t, n, r) {
	let i = Number.isFinite(t) ? Math.min(Math.max(t, e.from), e.to) : e.to, a = e.to, o = [], s = I(e.votes, i), c = n("dashboard.chart.readout.votes_label");
	if (s !== void 0) {
		let e = Yn(s.from, s.to, a, r);
		s.gap || s.votes === null ? o.push({
			label: c,
			text: n("dashboard.chart.readout.unknown", { range: e })
		}) : o.push({
			label: c,
			text: n("dashboard.chart.readout.votes", {
				votes: N(s.votes, r, 2),
				on: s.callOn === null ? "—" : N(s.callOn, r, 2),
				off: s.callOff === null ? "—" : N(s.callOff, r, 2),
				range: e
			})
		}), !s.gap && s.decidedBy === "vt" && o.push({
			label: null,
			text: n("dashboard.chart.legend.vt")
		});
	}
	for (let t of e.zones) {
		let e = I(t.spans, i);
		e !== void 0 && o.push({
			label: t.title,
			text: n("dashboard.chart.readout.zone", {
				state: qn(e.kind, n),
				range: Yn(e.from, e.to, a, r)
			})
		});
	}
	let l = I(e.call, i);
	if (l !== void 0 && o.push({
		label: n("dashboard.chart.readout.call_label"),
		text: n("dashboard.chart.readout.call", {
			state: Jn(l.kind, n),
			range: Yn(l.from, l.to, a, r)
		})
	}), e.power !== null) {
		let t = I(e.power.spans, i);
		if (t !== void 0) {
			let e = Yn(t.from, t.to, a, r);
			o.push({
				label: n("dashboard.chart.readout.power_label"),
				text: t.watts === null ? n("dashboard.chart.readout.unknown", { range: e }) : n("dashboard.chart.readout.power", {
					power: N(t.watts, r, 0),
					range: e
				})
			});
		}
	}
	return {
		time: Rn(i, a, r),
		lines: o
	};
}
function Zn(e) {
	return [e.time, ...e.lines.map((e) => e.label === null ? e.text : `${e.label}: ${e.text}`)].join(". ");
}
// src/chart.ts
var Qn = "vtherm-fine-grained-demand-chart", L = 36, $n = 12, er = 240, tr = 640, nr = 170, rr = 140, ir = 84, ar = 36, or = 3, sr = 18, cr = 1.5, lr = 90, ur = 22, dr = 8, fr = 8, pr = [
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
], mr = 0, R = (e) => Math.round(e * 10) / 10;
function hr(e) {
	return b`<defs>
    <pattern id="${e}-half" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="2.5" height="5" class="fill-heat"></rect>
    </pattern>
    <pattern id="${e}-dots" width="4" height="4" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="0.9" class="fill-heat"></circle>
    </pattern>
    <pattern id="${e}-vt" width="6" height="6" patternUnits="userSpaceOnUse">
      <path d="M0 3 H6" class="line-grey"></path>
    </pattern>
  </defs>`;
}
function gr(e, t, n, r) {
	let i = "", a = !1;
	for (let o of e) {
		let e = t(o);
		e === null ? a = !1 : (i += a ? `V${R(r(e))}H${R(n(o.to))}` : `M${R(n(o.from))} ${R(r(e))}H${R(n(o.to))}`, a = !0);
	}
	return i;
}
function _r(e, t, n, r, i) {
	let a = "", o = !1;
	for (let s of e) {
		let e = t(s);
		e === null ? (o && (a += `V${R(i)}Z`), o = !1) : (a += o ? `V${R(r(e))}H${R(n(s.to))}` : `M${R(n(s.from))} ${R(i)}V${R(r(e))}H${R(n(s.to))}`, o = !0);
	}
	return o && (a += `V${R(i)}Z`), a;
}
var vr = De`
  :host {
    display: block;
    min-width: 0;
    --fgd-heat: var(--state-climate-heat-color, var(--warning-color, #ff9800));
    --fgd-grey: var(--secondary-text-color, #727272);
    --fgd-line: var(--divider-color, #cccccc);
    --fgd-ground: var(--ha-card-background, var(--card-background-color, #ffffff));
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
    fill: var(--fgd-heat);
  }
  .line-grey {
    stroke: var(--fgd-grey);
    stroke-width: 1;
    fill: none;
    opacity: 0.7;
  }
  .grid {
    stroke: var(--fgd-line);
    stroke-width: 1;
    fill: none;
  }
  .axis-text {
    fill: var(--secondary-text-color);
    font-size: 11px;
  }
  .votes-area {
    fill: var(--fgd-heat);
    opacity: 0.22;
  }
  .votes-line {
    stroke: var(--fgd-heat);
    stroke-width: 1.5;
    fill: none;
    stroke-linejoin: round;
  }
  .limit-on {
    stroke: var(--primary-text-color);
    stroke-width: 2.5;
    stroke-dasharray: 9 4;
    fill: none;
  }
  .halo {
    stroke: var(--fgd-ground);
    stroke-width: 6;
    fill: none;
    opacity: 0.85;
  }
  .limit-text {
    fill: var(--primary-text-color);
    stroke: var(--fgd-ground);
    stroke-width: 4;
    stroke-linejoin: round;
    paint-order: stroke;
    font-size: 12px;
    font-weight: 600;
  }
  .nodata {
    fill: var(--fgd-grey);
    opacity: 0.13;
  }
  .limit-off {
    stroke: var(--primary-text-color);
    stroke-width: 1.5;
    stroke-dasharray: 1.5 3;
    fill: none;
    opacity: 0.8;
  }
  .band-vt {
    opacity: 0.9;
  }
  .heat {
    fill: var(--fgd-heat);
  }
  .outline {
    stroke: var(--fgd-heat);
    stroke-width: 1.5;
  }
  .baseline {
    fill: var(--fgd-grey);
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
    min-width: 56px;
    min-height: 36px;
    padding: 4px 12px;
    border: 1px solid var(--divider-color, #cccccc);
    border-radius: 18px;
    background: none;
    color: var(--primary-text-color);
    font: inherit;
    font-size: 13px;
    cursor: pointer;
  }
  .ranges button[aria-pressed="true"] {
    border: 2px solid var(--primary-color);
    font-weight: 600;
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
    --heat: var(--fgd-heat);
  }
  .sw.full {
    background: var(--heat);
  }
  .sw.half {
    background: repeating-linear-gradient(135deg, var(--heat) 0 2px, transparent 2px 5px);
    border: 1px solid var(--heat);
  }
  .sw.uncounted {
    background: radial-gradient(circle, var(--heat) 0 1px, transparent 1.5px) 0 0 / 4px 4px;
    border: 1.5px solid var(--heat);
  }
  .sw.none {
    height: 2px;
    background: var(--fgd-grey);
  }
  .sw.nodata {
    background: var(--fgd-grey);
    opacity: 0.3;
  }
  .sw.vt {
    background: repeating-linear-gradient(0deg, var(--fgd-grey) 0 1px, transparent 1px 6px);
    border: 1px solid var(--fgd-line);
  }
  .sw.line {
    height: 0;
    border-top: 2px solid var(--heat);
  }
  .sw.dashed {
    height: 0;
    border-top: 3px dashed var(--primary-text-color);
  }
  .sw.dotted {
    height: 0;
    border-top: 2px dotted var(--primary-text-color);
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
`, yr = class extends T {
	static {
		this.properties = {
			history: { attribute: !1 },
			language: { attribute: !1 },
			narrow: { attribute: !1 },
			failed: { attribute: !1 },
			width: { state: !0 },
			cursor: { state: !0 },
			range: { state: !0 }
		};
	}
	constructor() {
		super(), this.whole = null, this.model = null, this.modelFor = null, this.drawings = /* @__PURE__ */ new Map(), this.cacheKey = [], this.uid = ++mr, this.history = null, this.language = "en", this.narrow = !1, this.failed = !1, this.width = tr, this.cursor = null, this.range = 6;
	}
	connectedCallback() {
		super.connectedCallback(), typeof ResizeObserver < "u" && (this.observer = new ResizeObserver(() => this.measure()), this.observer.observe(this));
	}
	disconnectedCallback() {
		this.observer?.disconnect(), this.observer = void 0, super.disconnectedCallback();
	}
	measure() {
		let e = Math.floor(this.clientWidth);
		e > 0 && (this.width = Math.max(er, e));
	}
	willUpdate(e) {
		let t = e.has("history") && this.history !== this.modelFor;
		t && (this.modelFor = this.history, this.whole = this.history === null ? null : Sn(this.history)), (t || e.has("range")) && (this.model = this.whole === null ? null : Dn(this.whole, this.range)), this.cursor !== null && this.model !== null && this.cursor < this.model.from && (this.cursor = null);
	}
	get plotWidth() {
		return this.width - L - $n;
	}
	x(e) {
		let t = this.model;
		return t === null ? L : L + (e - t.from) / (t.to - t.from) * this.plotWidth;
	}
	timeAt(e) {
		let t = this.model, n = this.renderRoot.querySelector(".plot");
		if (t === null || n === null) return null;
		let r = e - n.getBoundingClientRect().left, i = Math.min(1, Math.max(0, (r - L) / this.plotWidth));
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
		let n = this.cursor ?? t.to, r = t.to - t.from, { step: i, big: a } = pr.find((e) => r <= e.upTo) ?? {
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
		return this.ticks(e).map((e) => b`<line class="grid" x1=${R(this.x(e.at))} x2=${R(this.x(e.at))} y1=${t} y2=${n}></line>`);
	}
	ticks(e) {
		return Un(e.from, e.to, Hn(e.from, e.to, this.narrow ? 4 : 6), this.language);
	}
	noData(e, t, n) {
		let r = this.x(e.from), i = Math.max(cr, this.x(e.to) - r), a = M(this.language)("dashboard.chart.legend.nodata");
		return b`<rect class="nodata" x=${R(r)} y=${t} width=${R(i)} height=${n}></rect>
      ${i < lr ? S : b`<text class="axis-text" x=${R(r + i / 2)} y=${R(t + n / 2 + 4)} text-anchor="middle">${a}</text>`}`;
	}
	cursorLine(e, t) {
		if (this.cursor === null) return S;
		let n = R(this.x(this.cursor));
		return b`<line class="cursor" x1=${n} x2=${n} y1=${e} y2=${t}></line>`;
	}
	votesChart(e, t) {
		let n = this.narrow ? rr : nr, r = dr, i = n - fr, a = this.cached("votes", () => {
			let n = Nn(e.votes), a = (e) => i - e / n.max * (i - r), o = (e) => this.x(e), s = `fgd${this.uid}-votes`, c = (e) => e.gap ? null : e.votes, l = (e) => (t) => t.gap ? null : e(t), u = [];
			for (let t of e.votes) {
				if (!t.gap && (t.votes !== null || t.decidedBy === "vt")) continue;
				let e = u[u.length - 1];
				e !== void 0 && e.to === t.from ? e.to = t.to : u.push({
					from: t.from,
					to: t.to
				});
			}
			let d = gr(e.votes, l((e) => e.callOn), o, a), f = e.votes.find((e) => !e.gap && e.callOn !== null), ee = (e, n) => {
				let r = a(n) - 7;
				return b`<text class="limit-text" x=${R(o(e.from)) + 6} y=${R(r < 20 ? a(n) + 17 : r)}>${t("dashboard.chart.limit_label", { n: N(n, this.language, 2) })}</text>`;
			}, p = e.votes.filter((e) => !e.gap && e.decidedBy === "vt"), te = (e, t, n) => b`<rect class=${n} x=${R(o(e.from))} y=${r} width=${R(Math.max(.6, o(e.to) - o(e.from)))} height=${i - r} fill=${t}></rect>`;
			return b`${hr(s)}
      ${n.ticks.map((e) => b`<line class="grid" x1=${L} x2=${this.width - $n} y1=${R(a(e))} y2=${R(a(e))}></line>
          <text class="axis-text" x=${30} y=${R(a(e)) + 4} text-anchor="end">${N(e, this.language, 0)}</text>`)}
      ${this.verticals(e, r, i)}
      ${u.map((e) => this.noData(e, r, i - r))}
      ${p.map((e) => te(e, `url(#${s}-vt)`, "band-vt"))}
      <path class="votes-area" d=${_r(e.votes, c, o, a, a(0))}></path>
      <path class="votes-line" d=${gr(e.votes, c, o, a)}></path>
      <path class="limit-off" d=${gr(e.votes, l((e) => e.callOff), o, a)}></path>
      <path class="halo" d=${d}></path>
      <path class="limit-on" d=${d}></path>
      ${f === void 0 || f.callOn === null ? S : ee(f, f.callOn)}`;
		});
		return y`<svg
      width=${this.width}
      height=${n}
      viewBox="0 0 ${this.width} ${n}"
      role="img"
      aria-label=${t("dashboard.chart.votes_aria")}
    >
      ${a} ${this.cursorLine(r, i)}
    </svg>`;
	}
	bar(e, t, n, r) {
		let i = (t) => {
			let n = R(this.x(t.from)), r = R(Math.max(cr, this.x(t.to) - this.x(t.from)));
			switch (t.kind) {
				case "full":
				case "heat": return b`<rect class="heat" x=${n} y=${or} width=${r} height=${30}></rect>`;
				case "half": return b`<rect class="outline" x=${n} y=${sr} width=${r} height=${15} fill="url(#${e}-half)"></rect>`;
				case "full_uncounted": return b`<rect class="outline" x=${n} y=${or} width=${r} height=${30} fill="url(#${e}-dots)"></rect>`;
				case "half_uncounted": return b`<rect class="outline" x=${n} y=${sr} width=${r} height=${15} fill="url(#${e}-dots)"></rect>`;
				case "vt": return b`<rect x=${n} y=${or} width=${r} height=${30} fill="url(#${e}-vt)"></rect>`;
				case "none":
				case "idle": return b`<rect class="baseline" x=${n} y=${31} width=${r} height="2"></rect>`;
				default: return this.noData(t, or, 30);
			}
		}, a = this.cached(e, () => ({
			label: r(),
			body: b`${hr(e)} ${this.verticals(n, 0, ar)} ${t().map(i)}`
		}));
		return y`<svg
      width=${this.width}
      height=${ar}
      viewBox="0 0 ${this.width} ${ar}"
      role="img"
      aria-label=${a.label}
    >
      ${a.body} ${this.cursorLine(0, ar)}
    </svg>`;
	}
	powerChart(e, t) {
		let n = e.power;
		if (n === null) return S;
		let r = dr, i = this.cached("power", () => {
			let t = Pn(n.spans, n.onW, n.offW), i = (e) => 76 - e / t.max * 68, a = `fgd${this.uid}-power`, o = n.spans.filter((e) => e.watts === null), s = (e) => e === null ? S : b`<line class=${e === n.onW ? "limit-on" : "limit-off"} x1=${L} x2=${this.width - $n} y1=${R(i(e))} y2=${R(i(e))}></line>`, c = n.spans.map((e) => ({
				from: e.from,
				to: e.to,
				gap: e.watts === null,
				votes: e.watts,
				callOn: null,
				callOff: null,
				decidedBy: "unknown"
			})), l = (e) => this.x(e), u = (e) => e.votes;
			return b`${hr(a)}
        ${t.ticks.map((e) => b`<line class="grid" x1=${L} x2=${this.width - $n} y1=${R(i(e))} y2=${R(i(e))}></line>
            <text class="axis-text" x=${30} y=${R(i(e)) + 4} text-anchor="end">${N(e, this.language, 0)}</text>`)}
        ${this.verticals(e, r, 76)}
        ${o.map((e) => this.noData(e, r, 68))}
        <path class="votes-area" d=${_r(c, u, l, i, i(0))}></path>
        <path class="votes-line" d=${gr(c, u, l, i)}></path>
        ${s(n.offW)} ${s(n.onW)}`;
		});
		return y`
      <h4 class="title">${t("dashboard.chart.power_title")}</h4>
      <svg
        width=${this.width}
        height=${ir}
        viewBox="0 0 ${this.width} ${ir}"
        role="img"
        aria-label=${t("dashboard.chart.power_aria", {
			on: n.onW === null ? "—" : N(n.onW, this.language, 0),
			off: n.offW === null ? "—" : N(n.offW, this.language, 0)
		})}
      >
        ${i} ${this.cursorLine(r, 76)}
      </svg>
      <ul class="legend">
        <li><span class="sw dashed"></span>${t("dashboard.chart.power_on", { n: n.onW === null ? "—" : N(n.onW, this.language, 0) })}</li>
        <li><span class="sw dotted"></span>${t("dashboard.chart.power_off", { n: n.offW === null ? "—" : N(n.offW, this.language, 0) })}</li>
      </ul>
    `;
	}
	axis(e, t) {
		let n = this.width - $n;
		return this.cached(`axis|${t}`, () => {
			let r = this.ticks(e).filter((e) => this.x(e.at) < n - 44);
			return y`<svg width=${this.width} height=${ur} viewBox="0 0 ${this.width} ${ur}" aria-hidden="true">
        ${r.map((e) => b`<text class="axis-text" x=${R(this.x(e.at))} y="14" text-anchor="middle">${e.label}</text>`)}
        <text class="axis-text" x=${n} y="14" text-anchor="end">${t}</text>
      </svg>`;
		});
	}
	legend(e) {
		let t = (t, n) => y`<li><span class="sw ${t}"></span>${e(n)}</li>`;
		return y`<h4 class="title">${e("dashboard.chart.legend.title")}</h4>
    <ul class="legend" aria-label=${e("dashboard.chart.legend.title")}>
      ${t("line", "dashboard.chart.legend.votes")} ${t("dashed", "dashboard.chart.legend.limit_on")}
      ${t("dotted", "dashboard.chart.legend.limit_off")} ${t("full", "dashboard.chart.legend.full")}
      ${t("half", "dashboard.chart.legend.half")} ${t("uncounted", "dashboard.chart.legend.uncounted")}
      ${t("none", "dashboard.chart.legend.none")} ${t("nodata", "dashboard.chart.legend.nodata")}
      ${t("vt", "dashboard.chart.legend.vt")}
    </ul>`;
	}
	readout(e, t) {
		if (this.cursor === null) return y`<p class="hint">${t("dashboard.chart.hint")}</p>`;
		let n = Xn(e, this.cursor, t, this.language);
		return y`<div class="readout">
      <h4 class="title time">${t("dashboard.chart.readout.title", { time: n.time })}</h4>
      <p class="about">${t("dashboard.chart.readout.note")}</p>
      <ul>
      ${n.lines.map((e) => y`<li>${e.label === null ? "" : y`<strong>${e.label}:</strong> `}${e.text}</li>`)}
      </ul>
    </div>`;
	}
	sync(e) {
		let t = [
			e,
			this.width,
			this.narrow,
			this.language
		];
		(t.length !== this.cacheKey.length || t.some((e, t) => e !== this.cacheKey[t])) && (this.cacheKey = t, this.drawings.clear());
	}
	cached(e, t) {
		if (this.drawings.has(e)) return this.drawings.get(e);
		let n = t();
		return this.drawings.set(e, n), n;
	}
	ranges(e) {
		return y`<div class="ranges" role="group" aria-label=${e("dashboard.chart.range")}>
      ${Cn.map((t) => y`<button type="button" aria-pressed=${this.range === t ? "true" : "false"} @click=${() => this.range = t}>
            ${e("dashboard.chart.duration.hours", { h: N(t, this.language, 0) })}
          </button>`)}
    </div>`;
	}
	render() {
		let e = M(this.language), t = this.model, n = this.whole;
		if (t === null || n === null) return y``;
		if (t.empty) return y`<p class="empty">${e("dashboard.chart.empty")}</p>`;
		this.sync(t);
		let r = Math.max(1, Math.floor(this.plotWidth)), i = Date.now() / 1e3, a = this.failed ? Rn(t.to, i, this.language) : e("dashboard.chart.now"), o = this.cursor ?? t.to, s = this.cursor === null ? a : Rn(o, t.to, this.language), c = (e, n, r, i, a) => y`<div class="row-label"><span>${r}</span><span class="row-state">${s}: ${i}</span></div>
        ${this.bar(e, n, t, () => `${r}: ${a()}`)}`, l = t.from > t.to - this.range * 3600 + 60;
		return y`
      ${this.ranges(e)}
      ${l ? y`<p class="about">${e("dashboard.chart.since", { time: Rn(t.from, t.to, this.language) })}</p>` : S}
      ${this.failed ? y`<p class="note">${e("dashboard.chart.failed", { time: a })}</p>` : S}
      <div
        class="plot"
        tabindex="0"
        role="slider"
        aria-label=${e("dashboard.chart.slider")}
        aria-valuemin=${t.from}
        aria-valuemax=${t.to}
        aria-valuenow=${o}
        aria-valuetext=${Zn(Xn(n, o, e, this.language))}
        @click=${this.pick}
        @pointermove=${this.hover}
        @keydown=${this.move}
      >
        <h4 class="title">${e("dashboard.chart.votes_title")}</h4>
        ${this.votesChart(t, e)}
        ${t.zones.length === 0 ? S : y`<h4 class="title">${e("dashboard.chart.zones_title")}</h4>`}
        ${t.zones.map((n, i) => c(`fgd${this.uid}-z${i}`, () => jn(n.spans, t.from, t.to, r), n.title, qn(I(n.spans, o)?.kind ?? "unknown", e), () => Gn(n.spans, (t) => qn(t, e), e, this.language)))}
        ${c(`fgd${this.uid}-call`, () => Mn(t.call, t.from, t.to, r), e("dashboard.chart.call_row"), Jn(I(t.call, o)?.kind ?? "nodata", e), () => Gn(t.call, (t) => Jn(t, e), e, this.language))}
        ${this.axis(t, a)} ${this.powerChart(t, e)}
      </div>
      ${this.readout(n, e)} ${this.legend(e)}
    `;
	}
	static {
		this.styles = vr;
	}
};
function br() {
	customElements.get("vtherm-fine-grained-demand-chart") || customElements.define(Qn, yr);
}
// src/wording.ts
var xr = [
	"counted",
	"power_only",
	"closed",
	"opening",
	"opening_unknown",
	"joins",
	"quiet"
], z = "—", Sr = /\{\w+\}/, Cr = "entity.sensor.zone_request.state_attributes.rule.state.", wr = "entity.sensor.zone_request.state_attributes.problem.state.";
function Tr(e, t, n) {
	let r = e(t, n);
	return r === t || Sr.test(r) ? null : r;
}
function B(e, t, n, r = 0) {
	return e === null ? z : N(e, t, n, r);
}
function Er(e, t) {
	return e === null ? z : `${N(e, t, 0)}%`;
}
function V(e, t, n, r, i = 0) {
	return e === null ? z : `${N(e, n, r, i)} ${t}`.trim();
}
function Dr(e, t) {
	return t === null || t === "none" ? null : Tr(e, `${Cr}${t}`) ?? e("dashboard.rule_unknown");
}
function Or(e, t) {
	return Tr(e, `${wr}${t}`) ?? e("dashboard.problem_unknown");
}
function kr(e, t, n) {
	return Tr(e, `issues.${t}.title`, n) ?? e("dashboard.repair_unknown");
}
function H(e, t, n) {
	return {
		icon: e,
		text: n,
		tone: t
	};
}
function Ar(e, t) {
	let n = t(`dashboard.${e.kind}`);
	return e.kind === "not_running" ? H("warning", "warning", n) : H("unknown", "unknown", n);
}
function jr(e) {
	return {
		counted: e.filter((e) => e.role === "counted" || e.role === "power_only"),
		closed: e.filter((e) => e.role === "closed"),
		opening: e.filter((e) => e.role === "opening"),
		openingUnknown: e.filter((e) => e.role === "opening_unknown"),
		joining: e.filter((e) => e.role === "joins" && (e.state === "full" || e.state === "partial")),
		unreadable: e.filter((e) => e.role === "unreadable")
	};
}
function Mr(e, t, n, r) {
	return e.shortfall === null ? z : e.shortfall <= 0 ? n("dashboard.house.zones.at_setpoint") : n("dashboard.house.zones.below", { lack: V(e.shortfall, t.unit, r, 2, 1) });
}
function Nr(e, t, n, r) {
	let i = [];
	if (e.state !== null && e.role !== "unreadable" && t.reason !== "evaluation_failed") {
		let a = (e, n) => V(e, t.unit, r, 2, n);
		e.temperature !== null && i.push(a(e.temperature, 0)), e.setpoint !== null && e.blocked !== "zone_off" && i.push(n("dashboard.overview.zone.setpoint", { setpoint: a(e.setpoint, 0) })), e.shortfall !== null && e.state !== "skipped" && i.push(e.shortfall > 0 ? n("dashboard.overview.zone.missing", { lack: a(e.shortfall, 1) }) : n("dashboard.overview.zone.reached"));
	}
	return i.length === 0 ? n("dashboard.overview.zone.unknown") : i.join(", ");
}
function Pr(e, t) {
	return e.role === "power_only" ? t("dashboard.house.zones.power_only") : Dr(t, e.rule) ?? z;
}
function Fr(e, t, n) {
	let r = e.reason, i = r === "evaluation_failed", a = r === "vt_not_readable";
	if (e.answer === "heat") {
		let e = n(r === "requests" || r === "held" || r === "power" ? `dashboard.house.why.${r}` : i ? "dashboard.house.why.last_failed" : a ? "dashboard.house.why.last_blind" : "dashboard.house.why.unknown");
		return {
			head: H("flame", "heat", n("dashboard.house.head.heat")),
			why: e
		};
	}
	if (e.answer === "idle") {
		if (r === "no_requests" && t === "none") return {
			head: H("pause", "idle", n("dashboard.house.head.no_heat")),
			why: n("dashboard.house.why.no_requests")
		};
		let o = r === "no_requests", s;
		s = n(o ? `dashboard.house.why.${t === "unreadable" ? "none_readable_asks" : "too_little"}` : r === "no_opening" || r === "opening_unknown" || r === "too_weak" || r === "only_joining" ? `dashboard.house.why.${r}` : r === "no_zone_data" ? e.zones.length > 0 ? "dashboard.house.why.no_zone_data" : "dashboard.house.why.no_zone" : i ? "dashboard.house.why.last_failed" : a ? "dashboard.house.why.last_blind" : "dashboard.house.why.unknown");
		let c = o || r === "only_joining";
		return {
			head: H(c ? "pause" : "warning", c ? "idle" : "warning", n("dashboard.house.head.not_called")),
			why: s
		};
	}
	let o;
	return o = n(i ? "dashboard.house.why.defer_failed" : a ? "dashboard.house.why.defer_blind" : r === "bad_params" ? "dashboard.house.why.defer_bad_params" : r === "no_clock" ? "dashboard.house.why.defer_no_clock" : "dashboard.house.why.defer_other"), {
		head: H("unknown", "unknown", n("dashboard.house.head.defer")),
		why: o
	};
}
function Ir(e, t) {
	switch (e) {
		case "active": return H("check", "idle", t("dashboard.house.control.active"));
		case "waiting": return H("unknown", "unknown", t("dashboard.house.control.waiting"));
		case "unsupported":
		case "taken":
		case "not_configured": return H("warning", "warning", t(`dashboard.house.control.${e}`));
		default: return H("unknown", "unknown", t("dashboard.house.control.unknown"));
	}
}
function Lr(e, t, n) {
	let r = [];
	if (e.state === "on" ? r.push(H("flame", "heat", t("dashboard.house.boiler.on"))) : e.state === "off" ? r.push(H("pause", "idle", t("dashboard.house.boiler.off"))) : r.push(H("unknown", "unknown", t("dashboard.house.boiler.unknown"))), e.notReady && r.push(H("warning", "warning", t("dashboard.house.boiler.not_ready"))), e.startsIn !== null && e.startsIn > 0) {
		let i = N(Math.round(e.startsIn), n, 0);
		r.push(H("pause", "idle", t("dashboard.house.boiler.starts_in", { n: i })));
	}
	return r;
}
function Rr(e, t, n, r) {
	let i = [n("dashboard.house.limits.requests", {
		requests: B(e.requests, r, 2),
		call_on: B(t.call_on, r, 2),
		call_off: B(t.call_off, r, 2)
	}), n("dashboard.house.limits.weights")];
	return t.power_on_w !== null && i.push(n("dashboard.house.limits.power", {
		power: B(e.power_w, r, 0),
		on: B(t.power_on_w, r, 0),
		off: B(t.power_off_w, r, 0)
	})), i;
}
function zr(e, t, n) {
	let r = [];
	e.countThreshold !== null && e.countThreshold > 0 && r.push(t("dashboard.house.vt_limits.devices", {
		count: B(e.count, n, 0),
		n: N(e.countThreshold, n, 2)
	})), e.powerThreshold !== null && e.powerThreshold > 0 && r.push(t("dashboard.house.vt_limits.power", {
		p: e.power === null ? z : `${N(e.power, n, 2)} ${e.powerUnit}`.trim(),
		m: N(e.powerThreshold, n, 2)
	}));
	let i = t("dashboard.house.vt_limits.head");
	return H("warning", "warning", r.length === 0 ? i : `${i}: ${r.join("; ")}`);
}
function Br(e, t) {
	return Array.isArray(e.callers) ? e.callers.length === 0 ? t("dashboard.house.vt_callers.none") : t("dashboard.house.vt_callers.heating", { names: e.callers.join(", ") }) : null;
}
function Vr(e, t, n, r) {
	let i = Lr(t, n, r);
	if (e.kind !== "view") return {
		repairs: [],
		head: Ar(e, n),
		why: null,
		decides: null,
		boiler: i,
		limits: [],
		vtLimits: e.kind === "not_running" && t.present ? zr(t, n, r) : null,
		vtCallers: e.kind === "not_running" && t.present ? Br(t, n) : null,
		zones: null
	};
	let a = e.view, o = a.reason === "evaluation_failed" ? null : jr(a.zones), s = "none";
	o !== null && (o.counted.length + o.closed.length + o.opening.length + o.openingUnknown.length + o.joining.length > 0 ? s = "some" : o.unreadable.length > 0 && (s = "unreadable"));
	let { head: c, why: l } = Fr(a, s, n), u = a.control === "active" || a.control === "waiting", d = a.house !== null && a.control === "active" && a.answer !== "defer", f = a.control === "unsupported" || a.answer === "defer" && u;
	return {
		repairs: a.issues.map((e) => kr(n, e.key, e.placeholders)),
		head: c,
		why: l,
		decides: a.answer === "defer" && a.control === "active" ? null : Ir(a.control, n),
		boiler: i,
		limits: d && a.house !== null ? Rr(a.house, a.limits, n, r) : [],
		vtLimits: f && t.present ? zr(t, n, r) : null,
		vtCallers: f && t.present ? Br(t, n) : null,
		zones: o === null ? null : {
			counted: o.counted.map((e) => ({
				title: e.title,
				rule: Pr(e, n),
				lack: Mr(e, a, n, r)
			})),
			total: a.zones.length,
			closed: o.closed.map((e) => e.title),
			opening: o.opening.map((e) => e.title),
			openingUnknown: o.openingUnknown.map((e) => e.title),
			joining: o.joining.map((e) => e.title),
			unreadable: o.unreadable.map((e) => e.title)
		}
	};
}
function Hr(e, t, n, r) {
	let i = t.limits, a = i.demand_rule ? n("dashboard.zone.demand", {
		demand: Er(e.demand, r),
		demand_on: Er(i.demand_on, r),
		demand_off: Er(i.demand_off, r)
	}) : n("dashboard.zone.demand_no_rule", { demand: Er(e.demand, r) }), o = e.shortfall !== null && e.shortfall <= 0, s = {
		lack: V(e.shortfall, t.unit, r, 2, 1),
		wait_on: V(i.wait_on, t.unit, r, 2),
		wait_min: B(i.wait_min, r, 0),
		very_cold_on: V(i.very_cold_on, t.unit, r, 2),
		partial_on: V(i.partial_on, t.unit, r, 2)
	}, c = i.partial_on !== null;
	return [a, n(`dashboard.zone.${o ? "at_setpoint" : "below"}${c ? "" : "_no_partial"}`, s)];
}
function Ur(e, t, n, r) {
	let i = e.state === "partial" || e.state === "full", a = {
		rule: !1,
		cooler: !1,
		counted: !1
	};
	if (e.role === "opening" && i) return {
		head: H("pause", "idle", n("dashboard.zone.opening_asks")),
		...a,
		rule: !0
	};
	if (e.role === "closed" || e.role === "opening_unknown") {
		let t = e.role === "closed";
		return i ? {
			head: H("warning", "warning", n(`dashboard.zone.${t ? "closed_asks" : "unknown_asks"}`)),
			...a,
			rule: !0
		} : {
			head: H("pause", "idle", n(`dashboard.zone.${t ? "closed_power" : "unknown_power"}`)),
			...a
		};
	}
	if (e.role === "joins") return i ? {
		head: H("pause", "idle", n("dashboard.zone.joins")),
		...a,
		rule: !0
	} : {
		head: H("pause", "idle", n("dashboard.zone.joins_none")),
		...a
	};
	if (e.role === "power_only") return {
		head: H("flame", "heat", n("dashboard.zone.power_only")),
		...a
	};
	if (e.state === "full") return {
		head: H("flame", "heat", n("dashboard.zone.full")),
		rule: !0,
		cooler: !1,
		counted: !0
	};
	if (e.state === "partial") return {
		head: H("flame", "heat", n(`dashboard.zone.${t.answer === "heat" ? "partial_heat" : "partial_other"}`)),
		rule: !0,
		cooler: !0,
		counted: !0
	};
	if (e.waiting_min !== null) return {
		head: H("pause", "idle", n("dashboard.zone.waiting", { n: N(e.waiting_min, r, 0) })),
		...a
	};
	let o = e.shortfall !== null, s = e.demand !== null, c = "not_enough";
	return o && s ? c = "not_enough_both" : o ? c = "not_enough_close" : s && (c = "not_enough_demand"), {
		head: H("pause", "idle", n(`dashboard.zone.${c}`)),
		...a
	};
}
function Wr(e, t, n, r) {
	if (e.kind !== "view") return {
		head: Ar(e, n),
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
	if (i.reason === "evaluation_failed") return o(H("unknown", "unknown", n("dashboard.zone.failed")));
	let s = i.zones.find((e) => e.id === t);
	if (s === void 0) return i.others.includes(t) ? o(H("pause", "idle", n("dashboard.zone.others"))) : o(H("unknown", "unknown", n("dashboard.zone.neither")));
	if (s.state === null || s.role === "unreadable") {
		let e = s.problem === null ? [] : [Or(n, s.problem)];
		return {
			head: H("unknown", "unknown", n("dashboard.zone.unknown")),
			why: e,
			limits: [],
			note: a
		};
	}
	if (s.state === "skipped") return o(H("pause", "idle", n(`dashboard.zone.${s.blocked === "zone_off" ? "off" : s.blocked === "window_open" ? "window_open" : "skipped"}`)));
	if (s.role === null || !xr.includes(s.role)) return {
		head: H("unknown", "unknown", n("dashboard.zone.role_unknown")),
		why: [],
		limits: [],
		note: a
	};
	let c = Ur(s, i, n, r), l = [];
	if (c.rule) {
		let e = Dr(n, s.rule);
		e !== null && l.push(e);
	}
	return c.cooler && s.waiting_min !== null && l.push(n("dashboard.zone.cooler", { n: N(s.waiting_min, r, 0) })), c.counted && s.alone && l.push(n("dashboard.zone.double")), {
		head: c.head,
		why: l,
		limits: Hr(s, i, n, r),
		note: a
	};
}
// src/widgets.ts
var Gr = "vtherm-fine-grained-demand-house", Kr = "vtherm-fine-grained-demand-zone", qr = "/config/repairs", Jr = {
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
function Yr(e) {
	return y`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${(Jr[e] ?? Jr.unknown ?? []).map((e) => b`<path d=${e}></path>`)}</svg>`;
}
function U(e, t = "") {
	return y`<div class="line ${e.tone} ${t}">${Yr(e.icon)}<span class="text">${e.text}</span></div>`;
}
var Xr = De`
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
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  li {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr) auto;
    gap: 2px 12px;
    align-items: baseline;
  }
  li .name {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  li .rule {
    min-width: 0;
    color: var(--secondary-text-color);
    overflow-wrap: anywhere;
  }
  li .lack {
    text-align: end;
    white-space: nowrap;
  }
  /* One column: the rule under the zone's name, the lack on the right. */
  ul.narrow li {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  ul.narrow li .rule {
    grid-column: 1;
    grid-row: 2;
  }
  ul.narrow li .lack {
    grid-column: 2;
    grid-row: 1;
    white-space: normal;
  }
  @container (max-width: 440px) {
    li {
      grid-template-columns: minmax(0, 1fr) auto;
    }
    li .rule {
      grid-column: 1;
      grid-row: 2;
    }
    li .lack {
      grid-column: 2;
      grid-row: 1;
      white-space: normal;
    }
  }
`, Zr = class extends T {
	static {
		this.properties = {
			narrow: { attribute: !1 },
			language: { attribute: !1 },
			central: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.vt = Mt(void 0, void 0), this.vtKey = "", this.poll = new qt(this), this.narrow = !1, this.language = void 0, this.central = void 0;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = j(this.language, this.current);
		this.current = e, j(this.language, e) !== t && this.requestUpdate(), this.readBoiler(!0), this.poll.begin();
	}
	readBoiler(e) {
		let t = Mt(this.current, this.central), n = JSON.stringify(t);
		n !== this.vtKey && (this.vt = t, this.vtKey = n, e && this.requestUpdate());
	}
	willUpdate(e) {
		e.has("central") && this.readBoiler(!1);
	}
	render() {
		let e = j(this.language, this.current), t = M(e), n = this.poll.shown, r = Vr(n, this.vt, t, e), i = r.zones;
		return y`
      <h3>${t("dashboard.house.title")}</h3>
      <div class="stack">
        ${r.repairs.map((e) => y`<a class="repair" href=${qr}>${U({
			icon: "warning",
			text: e,
			tone: "warning"
		})}</a>`)}
        ${U(r.head, "head")}
        ${r.why === null ? S : y`<p class="why">${r.why}</p>`}
        ${r.decides === null ? S : U(r.decides, "small")}
        ${r.boiler.map((e) => U(e, "small"))}
        ${r.limits.map((e) => y`<p class="grey small">${e}</p>`)}
        ${r.vtLimits === null ? S : U(r.vtLimits, "small")}
        ${r.vtCallers === null ? S : y`<p class="grey small">${r.vtCallers}</p>`}
        ${i === null ? n.kind === "view" ? y`<p class="grey small">${t("dashboard.house.zones.not_checked")}</p>` : S : y`
              <h4>${t("dashboard.house.zones.counted", {
			n: i.counted.length,
			m: i.total
		})}</h4>
              <ul class=${this.narrow ? "rows narrow" : "rows"}>
                ${i.counted.map((e) => y`<li>
                      <span class="name">${e.title}</span>
                      <span class="rule">${e.rule}</span>
                      <span class="lack">${e.lack}</span>
                    </li>`)}
              </ul>
              ${this.names(t("dashboard.house.zones.closed"), i.closed)}
              ${this.names(t("dashboard.house.zones.opening"), i.opening)}
              ${this.names(t("dashboard.house.zones.opening_unknown"), i.openingUnknown)}
              ${this.names(t("dashboard.house.zones.joining"), i.joining)}
              ${this.names(t("dashboard.house.zones.unreadable"), i.unreadable)}
            `}
      </div>
    `;
	}
	names(e, t) {
		return t.length === 0 ? S : y`<p class="grey small">${e}: ${t.join(", ")}</p>`;
	}
	static {
		this.styles = Xr;
	}
}, Qr = class extends T {
	static {
		this.properties = {
			thermostatId: { attribute: !1 },
			narrow: { attribute: !1 },
			language: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.poll = new qt(this), this.thermostatId = "", this.narrow = !1, this.language = void 0;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = j(this.language, this.current);
		this.current = e, j(this.language, e) !== t && this.requestUpdate(), this.poll.begin();
	}
	render() {
		let e = j(this.language, this.current), t = M(e), n = Wr(this.poll.shown, this.thermostatId, t, e);
		return y`
      <h3>${t("dashboard.zone.title")}</h3>
      <div class="stack">
        ${U(n.head, "head")}
        ${n.why.map((e) => y`<p class="why">${e}</p>`)}
        ${n.limits.map((e) => y`<p class="grey small">${e}</p>`)}
        ${n.note === null ? S : y`<p class="grey small">${n.note}</p>`}
      </div>
    `;
	}
	static {
		this.styles = Xr;
	}
}, $r = "vtherm-fine-grained-demand-overview", ei = "—";
function ti(e, t, n) {
	if (e.house === null || e.reason === "evaluation_failed") return null;
	let r = e.answer === "defer" || e.reason === "no_zone_data" && e.zones.length > 0 ? null : e.house.requests, i = e.control === "active", a = i ? e.limits.call_on : null, o = Math.max(2, Math.ceil(r ?? 0), Math.ceil((a ?? 0) + 1)), s = r === null ? ei : N(r, n, 2), c = a === null ? null : N(a, n, 2), l;
	l = i ? c === null ? t("dashboard.overview.gauge.start_unknown") : t("dashboard.overview.gauge.start", { n: c }) : Ir(e.control, t).text;
	let u;
	return u = r === null ? t("dashboard.overview.gauge.aria_unknown") : i ? t("dashboard.overview.gauge.aria", {
		votes: s,
		start: c ?? ei
	}) : t("dashboard.overview.gauge.aria_unused", {
		votes: s,
		why: l
	}), i ? {
		max: o,
		value: r,
		start: a,
		valueText: s,
		caption: l,
		label: u
	} : {
		max: o,
		value: r,
		start: a,
		valueText: s,
		caption: l,
		label: u,
		why: l
	};
}
function ni(e, t, n) {
	if (e.kind !== "view") return [];
	let r = e.view, i = new Intl.Collator(rn(n));
	return [...r.zones].sort((e, t) => i.compare(e.title, t.title) || (e.id < t.id ? -1 : +(e.id > t.id))).map((i) => {
		let a = Wr(e, i.id, t, n);
		return {
			id: i.id,
			title: i.title,
			reason: a.head.text,
			detail: a.why.length === 0 ? null : a.why.join(" · "),
			temperature: Nr(i, r, t, n)
		};
	});
}
function ri(e, t, n, r) {
	let i = Math.PI * (1 - Math.min(1, Math.max(0, e / t)));
	return {
		x: n + r * Math.cos(i),
		y: n - r * Math.sin(i)
	};
}
var ii = [Xr, De`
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
    .gauge {
      display: block;
      width: 100%;
      max-width: 320px;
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
    .gauge .start {
      stroke: var(--primary-text-color);
      stroke-width: 3;
    }
    .gauge .big {
      fill: var(--primary-text-color);
      font-size: 26px;
      font-weight: 600;
    }
    .gauge .small {
      fill: var(--secondary-text-color);
      font-size: 12px;
    }
    .zones {
      margin: 0;
      padding: 0;
      list-style: none;
    }
    .zones li {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 3fr);
      gap: 4px 12px;
      padding: 10px 0;
      min-width: 0;
    }
    .zones li + li {
      border-top: 1px solid var(--divider-color, #cccccc);
    }
    .zones .name {
      font-weight: 600;
      overflow-wrap: anywhere;
    }
    .zones dl {
      display: grid;
      grid-template-columns: 9em minmax(0, 1fr);
      gap: 2px 12px;
      margin: 0;
      min-width: 0;
    }
    .zones dt {
      color: var(--secondary-text-color);
      overflow-wrap: anywhere;
    }
    .zones dd {
      margin: 0;
      min-width: 0;
      overflow-wrap: anywhere;
    }
    .zones .detail {
      display: block;
      color: var(--secondary-text-color);
      font-size: 13px;
    }
    .page.narrow .zones li {
      grid-template-columns: minmax(0, 1fr);
    }
    @container (max-width: 640px) {
      .zones li {
        grid-template-columns: minmax(0, 1fr);
      }
    }
    .grey {
      color: var(--secondary-text-color);
    }
  `], ai = class extends T {
	static {
		this.properties = {
			narrow: { attribute: !1 },
			language: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.poll = new qt(this, (e) => {
			(e || this.history.failing) && this.history.ask();
		}), this.history = new _n(this), this.narrow = !1, this.language = void 0;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = j(this.language, this.current);
		this.current = e, j(this.language, e) !== t && this.requestUpdate(), this.poll.begin(), this.history.begin();
	}
	gauge(e) {
		let t = ri(0, e.max, 100, 78), n = ri(e.max, e.max, 100, 78), r = `M${t.x} ${t.y}A78 78 0 0 1 ${n.x} ${n.y}`, i = "";
		if (e.value !== null && e.value > 0) {
			let n = ri(e.value, e.max, 100, 78);
			i = `M${t.x} ${t.y}A78 78 0 0 1 ${n.x} ${n.y}`;
		}
		let a = S;
		if (e.start !== null) {
			let t = ri(e.start, e.max, 100, 65), n = ri(e.start, e.max, 100, 91);
			a = b`<line class="start" x1=${t.x} y1=${t.y} x2=${n.x} y2=${n.y}></line>`;
		}
		return y`<svg class="gauge" viewBox="0 0 200 125" role="img" aria-label=${e.label}>
      <path class="track" d=${r}></path>
      ${i === "" ? S : b`<path class="filled" d=${i}></path>`} ${a}
      <text class="big" x=${100} y="88" text-anchor="middle">${e.valueText}</text>
      ${e.why === void 0 ? b`<text class="small" x=${100} y="108" text-anchor="middle">${e.caption}</text>` : S}
    </svg>${e.why === void 0 ? S : y`<p class="grey small why">${e.why}</p>`}`;
	}
	render() {
		let e = j(this.language, this.current), t = M(e), n = this.poll.shown, r = this.history.shown;
		if (n.kind === "not_running") return y`<div class="page">${U({
			icon: "warning",
			text: t("dashboard.not_running"),
			tone: "warning"
		})}</div>`;
		let i = Vr(n, Mt(this.current, void 0), t, e), a = n.kind === "view" ? ti(n.view, t, e) : null, o = ni(n, t, e);
		return y`
      <div class=${this.narrow ? "page narrow" : "page"}>
        ${i.repairs.length === 0 ? S : y`<section aria-label=${t("dashboard.overview.repairs")}>
              ${i.repairs.map((e) => y`<a class="repair" href=${qr}>${U({
			icon: "warning",
			text: e,
			tone: "warning"
		})}</a>`)}
            </section>`}
        <div class="top">
          <section class="card">
            <h3>${t("dashboard.overview.now")}</h3>
            <div class="stack">
              ${U(i.head, "head")} ${i.why === null ? S : y`<p class="why">${i.why}</p>`}
              ${i.decides === null ? S : U(i.decides, "small")}
              ${i.limits.map((e) => y`<p class="grey small">${e}</p>`)}
            </div>
          </section>
          <section class="card">
            <h3>${t("dashboard.overview.votes")}</h3>
            ${a === null ? y`<p class="grey">${t("dashboard.overview.gauge.none")}</p>` : this.gauge(a)}
          </section>
        </div>
        <section class="card">
          <h3>${t("dashboard.overview.day")}</h3>
          ${this.day(r, t, e)}
        </section>
        <section class="card">
          <h3>${t("dashboard.overview.zones")}</h3>
          ${this.zones(n, o, t)}
        </section>
      </div>
    `;
	}
	day(e, t, n) {
		return e.kind === "loading" ? y`<p class="grey">${t("dashboard.loading")}</p>` : e.kind === "unreadable" ? y`<p class="grey">${t("dashboard.chart.unreadable")}</p>` : e.kind === "not_running" ? y`<p class="grey">${t("dashboard.chart.no_record")}</p>` : e.kind === "view" ? y`<vtherm-fine-grained-demand-chart
      .history=${e.view}
      .language=${n}
      .narrow=${this.narrow}
      .failed=${e.failed || this.history.old}
    ></vtherm-fine-grained-demand-chart>` : y``;
	}
	zones(e, t, n) {
		return e.kind === "loading" ? y`<p class="grey">${n("dashboard.loading")}</p>` : e.kind === "unreadable" ? y`<p class="grey">${n("dashboard.unreadable")}</p>` : t.length === 0 ? y`<p class="grey">${n(e.kind === "view" && e.view.reason === "evaluation_failed" ? "dashboard.house.zones.not_checked" : "dashboard.overview.no_zones")}</p>` : y`<ul class="zones">
      ${t.map((e) => y`<li>
          <span class="name">${e.title}</span>
          <dl>
            <dt>${n("dashboard.overview.zone.asks")}</dt>
            <dd class="reason">${e.reason}${e.detail === null ? S : y`<span class="detail">${e.detail}</span>`}</dd>
            <dt>${n("dashboard.overview.zone.temperature")}</dt>
            <dd class="temperature">${e.temperature}</dd>
          </dl>
        </li>`)}
    </ul>`;
	}
	static {
		this.styles = ii;
	}
};
function oi() {
	br(), customElements.get("vtherm-fine-grained-demand-overview") || customElements.define($r, ai);
}
// node_modules/lit-html/directive.js
var W = {
	ATTRIBUTE: 1,
	CHILD: 2,
	PROPERTY: 3,
	BOOLEAN_ATTRIBUTE: 4,
	EVENT: 5,
	ELEMENT: 6
}, si = (e) => (...t) => ({
	_$litDirective$: e,
	values: t
}), ci = class {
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
}, { I: li } = bt, ui = (e) => e.strings === void 0, di = {}, fi = (e, t = di) => e._$AH = t, pi = si(class extends ci {
	constructor(e) {
		if (super(e), e.type !== W.PROPERTY && e.type !== W.ATTRIBUTE && e.type !== W.BOOLEAN_ATTRIBUTE) throw Error("The `live` directive is not allowed on child or event bindings");
		if (!ui(e)) throw Error("`live` bindings can only contain a single expression");
	}
	render(e) {
		return e;
	}
	update(e, [t]) {
		if (t === x || t === S) return t;
		let n = e.element, r = e.name;
		if (e.type === W.PROPERTY) {
			if (t === n[r]) return x;
		} else if (e.type === W.BOOLEAN_ATTRIBUTE) {
			if (!!t === n.hasAttribute(r)) return x;
		} else if (e.type === W.ATTRIBUTE && n.getAttribute(r) === t + "") return x;
		return fi(e), t;
	}
}), mi = "vtherm-fine-grained-demand-settings", hi = "vtherm_fine_grained_demand/settings", gi = "vtherm_fine_grained_demand/settings/save", _i = "simple", vi = "advanced", G = class extends Error {
	constructor(e) {
		super(`The settings answer has no usable "${e}"`), this.part = e, this.name = "IncompleteSettings";
	}
};
function K(e, t) {
	if (typeof e != "object" || !e || Array.isArray(e)) throw new G(t);
	return e;
}
function q(e, t) {
	if (typeof e != "string") throw new G(t);
	return e;
}
function yi(e, t) {
	if (!Array.isArray(e)) throw new G(t);
	return e;
}
function bi(e) {
	let t = K(e, "field");
	return {
		key: q(t.key, "field.key"),
		name: q(t.name, "field.name"),
		description: typeof t.description == "string" ? t.description : "",
		value: t.value ?? null,
		selector: K(t.selector, "field.selector"),
		optional: t.optional === !0
	};
}
function xi(e) {
	let t = K(e, "section"), n = t.id;
	if (n !== null && typeof n != "string") throw new G("section.id");
	return {
		id: n,
		name: typeof t.name == "string" ? t.name : "",
		description: typeof t.description == "string" ? t.description : "",
		fields: yi(t.fields, "section.fields").map(bi)
	};
}
function Si(e) {
	let t = K(e, "page");
	return {
		id: q(t.id, "page.id"),
		title: q(t.title, "page.title"),
		description: typeof t.description == "string" ? t.description : "",
		sections: yi(t.sections, "page.sections").map(xi)
	};
}
function Ci(e) {
	let t = K(e, "answer");
	return {
		revision: q(t.revision, "revision"),
		level: q(t.level, "level"),
		stored_level: q(t.stored_level, "stored_level"),
		unit: typeof t.unit == "string" ? t.unit : "",
		pages: yi(t.pages, "pages").map(Si)
	};
}
function wi(e) {
	let t = K(e, "answer");
	if (t.saved === !0) return {
		saved: !0,
		view: t.view
	};
	if (t.saved === !1) return {
		saved: !1,
		errors: { ...K(t.errors, "errors") }
	};
	throw new G("saved");
}
function J(e) {
	return e.sections.flatMap((e) => e.fields);
}
function Y(e) {
	let t = Object.entries(e.selector), [n] = t;
	if (t.length !== 1 || n === void 0) return "unsupported";
	let [r, i] = n;
	if (r === "boolean") return "boolean";
	if (r === "number") return "number";
	if (r === "select" && typeof i == "object" && i) {
		let t = i.options;
		return !Array.isArray(t) || Ti(e).length !== t.length ? "unsupported" : i.multiple === !0 ? "multiple" : "choice";
	}
	return "unsupported";
}
function Ti(e) {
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
function Ei(e) {
	let t = e.selector.number;
	if (typeof t != "object" || !t) return "";
	let n = t.unit_of_measurement;
	return typeof n == "string" ? n : "";
}
var Di = /^([+-])?(\d+(?:[.,٫]\d+)?|[.,٫]\d+)$/, Oi = /^[+-]?\d*[1-9]\d*[.,٫]\d{3}$/;
function ki(e) {
	return e.replace(/[\u200e\u200f\u061c]/g, "").replace(/−/g, "-");
}
function Ai(e) {
	let t = ki(e).trim();
	if (t === "") return { kind: "empty" };
	let n = Di.exec(t);
	if (n === null) return { kind: "invalid" };
	if (Oi.test(t)) return { kind: "ambiguous" };
	let r = Number(`${n[1] ?? ""}${(n[2] ?? "").replace(/[,٫]/, ".")}`);
	return Number.isFinite(r) ? {
		kind: "value",
		value: r === 0 ? 0 : r
	} : { kind: "invalid" };
}
function ji(e, t) {
	switch (Y(e)) {
		case "boolean": return e.value === !0;
		case "number": return typeof e.value == "number" && Number.isFinite(e.value) ? ki(N(e.value, t, 6)) : "";
		case "choice": return typeof e.value == "string" ? e.value : "";
		case "multiple": return Array.isArray(e.value) ? e.value.filter((e) => typeof e == "string") : [];
		default: return;
	}
}
function Mi(e, t) {
	let n = {};
	for (let r of e.pages) {
		let e = {};
		for (let n of J(r)) {
			if (n.key === "level") continue;
			let r = ji(n, t);
			r !== void 0 && (e[n.key] = r);
		}
		n[r.id] = e;
	}
	return n;
}
function Ni(e, t) {
	switch (Y(e)) {
		case "boolean": return typeof t == "boolean";
		case "number":
		case "choice": return typeof t == "string";
		case "multiple": return Array.isArray(t);
		default: return !1;
	}
}
function Pi(e, t, n) {
	if (t === void 0 || n === void 0) return t === n;
	if (typeof t == "string" && typeof n == "string") {
		if (Y(e) !== "number") return t === n;
		let r = Ai(t), i = Ai(n);
		if (r.kind === "value" && i.kind === "value") return r.value === i.value;
		let a = (e) => e.kind === "invalid" || e.kind === "ambiguous";
		return a(r) || a(i) ? t.trim() === n.trim() : r.kind === i.kind;
	}
	if (Array.isArray(t) && Array.isArray(n)) {
		let e = new Set(n);
		return t.length === n.length && t.every((t) => e.has(t));
	}
	return t === n;
}
function Fi(e, t, n) {
	let r = {}, i = {};
	for (let a of J(e)) {
		let e = Y(a);
		if (e === "unsupported") continue;
		if (a.key === "level") {
			r[a.key] = n;
			continue;
		}
		let o = t[a.key] ?? ji(a, "en");
		if (e === "boolean") r[a.key] = o === !0;
		else if (e === "multiple") r[a.key] = Array.isArray(o) ? [...o] : [];
		else if (e === "choice") typeof o == "string" && o !== "" ? r[a.key] = o : i[a.key] = "empty";
		else {
			let e = Ai(typeof o == "string" ? o : "");
			e.kind === "value" ? r[a.key] = e.value : e.kind === "empty" && a.optional ? r[a.key] = null : i[a.key] = e.kind === "invalid" ? "not_a_number" : e.kind === "ambiguous" ? "ambiguous" : "empty";
		}
	}
	return {
		values: r,
		problems: i
	};
}
function Ii(e) {
	let t = /* @__PURE__ */ new Set();
	for (let n of J(e)) if (Y(n) === "multiple") for (let e of Ti(n)) t.add(e.value);
	return [...t];
}
function Li(e, t) {
	return t.length > 0 || J(e).some((e) => e.key === "alone");
}
function Ri(e, t, n) {
	let r = [];
	for (let i of e.pages) for (let e of J(i)) {
		if (e.key === "level" || Y(e) === "unsupported") continue;
		let a = t[i.id]?.[e.key];
		a !== void 0 && !Pi(e, a, n[i.id]?.[e.key]) && r.push({
			page: i.id,
			pageTitle: i.title,
			field: e,
			value: a
		});
	}
	return r;
}
function zi(e, t, n, r) {
	let i = Mi(e, n), a = Object.fromEntries(Object.entries(i).map(([e, t]) => [e, { ...t }])), o = [], s = [], c = r !== void 0 && r !== e.unit;
	for (let n of t) {
		if (c && Y(n.field) === "number" && Ei(n.field) === r) {
			s.push(n);
			continue;
		}
		let t = e.pages.find((e) => e.id === n.page)?.sections.flatMap((e) => e.fields).find((e) => e.key === n.field.key), i = a[n.page];
		t !== void 0 && i !== void 0 && t.key in i && Ni(t, n.value) ? i[t.key] = n.value : o.push(n);
	}
	return {
		baseline: i,
		drafts: a,
		parked: o,
		lost: s
	};
}
function Bi(e, t, n, r, i) {
	for (let a of J(e)) if (a.key === "level") {
		if (r !== i) return !0;
	} else if (Y(a) !== "unsupported" && !Pi(a, t[e.id]?.[a.key], n[e.id]?.[a.key])) return !0;
	return !1;
}
function Vi(e, t, n) {
	if (typeof t == "boolean") return n(t ? "dashboard.settings.on" : "dashboard.settings.off");
	let r = (t) => Ti(e).find((e) => e.value === t)?.label ?? t;
	if (typeof t == "string") {
		let i = (Y(e) === "choice" ? r(t) : t).trim();
		return i === "" ? n("dashboard.settings.empty_value") : i;
	}
	return t.length === 0 ? n("dashboard.settings.empty_value") : t.map(r).join(", ");
}
function Hi(e, t) {
	return t("dashboard.settings.lost_item", {
		page: e.pageTitle,
		name: e.field.name,
		value: Vi(e.field, e.value, t)
	});
}
function Ui(e) {
	return e.split(/\n\s*\n/).filter((e) => e.trim() !== "").map((e) => {
		let t = [], n = e.trim();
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
function Wi(e, t, n) {
	let r = Ui(e);
	return r.length === 0 ? S : y`<div class=${t} id=${n ?? S}>
    ${r.map((e) => y`<p>${e.map((e) => e.bold ? y`<strong>${e.text}</strong>` : e.text)}</p>`)}
  </div>`;
}
var Gi = [Xr, De`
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
  `], Ki = class extends T {
	static {
		this.properties = {
			narrow: { attribute: !1 },
			language: { attribute: !1 },
			load: { state: !0 },
			level: { state: !0 },
			drafts: { state: !0 },
			errors: { state: !0 },
			notes: { state: !0 },
			banner: { state: !0 },
			confirming: { state: !0 },
			saving: { state: !0 },
			reading: { state: !0 },
			parked: { state: !0 }
		};
	}
	constructor() {
		super(), this.baseline = {}, this.started = !1, this.connected = !1, this.turn = 0, this.generation = 0, this.again = !1, this.listening = !1, this.onLeave = (e) => {
			e.preventDefault(), e.returnValue = "";
		}, this.narrow = !1, this.language = void 0, this.load = "loading", this.level = _i, this.drafts = {}, this.errors = {}, this.notes = {}, this.banner = void 0, this.confirming = void 0, this.saving = void 0, this.reading = !1, this.parked = [];
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = this.langNow();
		this.current = e, this.langNow() !== t && (this.reading ? this.again = !0 : this.view !== void 0 && this.reread(this.level), this.requestUpdate()), this.begin();
	}
	langNow() {
		return j(this.language, this.current);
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
		!this.started && this.connected && this.current !== void 0 && (this.started = !0, this.view === void 0 && await this.reread(void 0));
	}
	async fetchView(e) {
		let t = this.current;
		if (t === void 0) throw new G("hass");
		return Ci(await t.callWS({
			type: hi,
			language: this.langNow(),
			...e === void 0 ? {} : { level: e }
		}));
	}
	typed() {
		return this.view === void 0 ? [...this.parked] : [...Ri(this.view, this.drafts, this.baseline), ...this.parked];
	}
	anyChanged() {
		let e = this.view;
		return e === void 0 ? !1 : this.parked.length > 0 || e.pages.some((e) => this.changed(e));
	}
	changed(e) {
		return this.view !== void 0 && Bi(e, this.drafts, this.baseline, this.level, this.view.stored_level);
	}
	adopt(e, t) {
		let n = zi(e, t, this.langNow(), this.view?.unit);
		if (n.lost.length > 0) {
			let e = this.t();
			this.banner = {
				kind: "warning",
				text: e("dashboard.settings.lost"),
				list: n.lost.map((t) => Hi(t, e))
			};
		}
		this.view = e, this.level = e.level, this.baseline = n.baseline, this.drafts = n.drafts, this.parked = n.parked, this.load = "ready";
	}
	async reread(e, t = !0) {
		if (this.reading && this.view !== void 0) return !1;
		let n = this.generation;
		this.turn += 1;
		let r = this.turn;
		this.reading = !0;
		let i = t ? this.typed() : [], a = !1;
		try {
			let t = await this.fetchView(e);
			if (n !== this.generation || r !== this.turn) return !1;
			this.adopt(t, i), this.reading = !1, a = !0;
		} catch (e) {
			if (n !== this.generation || r !== this.turn) return !1;
			this.reading = !1, this.failedRead(e);
		}
		return this.again && (this.again = !1, await this.reread(this.view === void 0 ? void 0 : this.level)), a;
	}
	failedRead(e) {
		let t = Kt(e);
		typeof t == "string" && Gt.includes(t) ? this.load = "not_running" : t === "unauthorized" ? this.load = "unauthorized" : this.view === void 0 ? this.load = "unreadable" : this.banner = {
			kind: "error",
			text: this.t()("dashboard.settings.reread_failed")
		};
	}
	t() {
		return M(this.langNow());
	}
	busy() {
		return this.reading || this.saving !== void 0;
	}
	async retry() {
		this.load = this.view === void 0 ? "loading" : this.load, await this.reread(this.view === void 0 ? void 0 : this.level);
	}
	async switchLevel(e) {
		let t = e ? vi : _i;
		t === this.level || this.busy() ? this.requestUpdate() : (this.banner = void 0, await this.reread(t) || this.requestUpdate());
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
		if (this.busy() || this.view === void 0) return;
		let t = this.view;
		this.drafts = {
			...this.drafts,
			[e.id]: { ...this.baseline[e.id] ?? {} }
		}, this.errors = X(this.errors, e.id), this.notes = X(this.notes, e.id), this.confirming === e.id && (this.confirming = void 0), J(e).some((e) => e.key === "level") && this.level !== t.stored_level && this.reread(t.stored_level);
	}
	async save(e, t = !1) {
		let n = this.current, r = this.view;
		if (n === void 0 || r === void 0 || this.busy()) return;
		let i = this.t(), { values: a, problems: o } = Fi(e, this.drafts[e.id] ?? {}, this.level);
		if (Object.keys(o).length > 0) {
			let t = Object.fromEntries(Object.entries(o).map(([e, t]) => [e, i(t === "empty" ? "dashboard.settings.empty" : t === "ambiguous" ? "dashboard.settings.ambiguous" : "dashboard.settings.not_a_number")]));
			this.errors = {
				...this.errors,
				[e.id]: {
					top: [i("dashboard.settings.page_refused")],
					fields: t
				}
			}, this.notes = X(this.notes, e.id), this.focusError(e.id);
			return;
		}
		if (a.restore_defaults === !0 && !t) {
			this.confirming = e.id, this.updateComplete.then(() => this.cardOf(e.id)?.querySelector(".confirm button")?.focus());
			return;
		}
		this.confirming = void 0, this.errors = X(this.errors, e.id), this.notes = X(this.notes, e.id), this.banner = void 0, this.saving = e.id;
		let s = this.generation, c = Ii(e), l;
		try {
			l = wi(await n.callWS({
				type: gi,
				language: this.langNow(),
				revision: r.revision,
				level: this.level,
				page: e.id,
				values: a,
				...Li(e, c) ? { offered: c } : {}
			}));
		} catch (t) {
			if (s !== this.generation) return;
			this.saving = void 0, await this.failedSave(e, t);
			return;
		}
		s === this.generation && (this.saving = void 0, l.saved ? await this.saved(e, l.view) : this.refused(e, l.errors));
	}
	async saved(e, t) {
		let n = [...(this.view === void 0 ? [] : Ri(this.view, this.drafts, this.baseline)).filter((t) => t.page !== e.id), ...this.parked], r = {
			kind: "status",
			text: this.t()("dashboard.settings.saved")
		};
		this.banner = void 0;
		let i;
		try {
			i = Ci(t);
		} catch (e) {
			if (!(e instanceof G)) throw e;
		}
		i !== void 0 && this.adopt(i, n), this.errors = X(this.errors, e.id), this.notes = {
			...this.notes,
			[e.id]: r
		}, i === void 0 && (this.drafts = {
			...this.drafts,
			[e.id]: { ...this.baseline[e.id] ?? {} }
		}, await this.reread(this.level));
	}
	refused(e, t) {
		let n = this.t(), r = new Set(J(e).map((e) => e.key)), i = {}, a = [n("dashboard.settings.page_refused")];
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
		}, this.notes = X(this.notes, e.id), this.focusError(e.id);
	}
	async failedSave(e, t) {
		let n = this.t(), r = Kt(t);
		if (r === "changed") {
			let e = this.typed();
			await this.reread(this.level, !1) ? this.banner = {
				kind: "warning",
				text: n("dashboard.settings.changed"),
				list: e.length === 0 ? [] : e.map((e) => Hi(e, n))
			} : this.load === "ready" && (this.banner = {
				kind: "error",
				text: `${n("dashboard.settings.changed")} ${n("dashboard.settings.reread_failed")}`
			});
		} else r === "bad_page" ? await this.reread(this.level) && (this.banner = {
			kind: "warning",
			text: n("dashboard.settings.bad_page")
		}) : typeof r == "string" && Gt.includes(r) ? this.load = "not_running" : this.notes = r === "unauthorized" ? {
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
		let a = `f${t}-${r}`, o = this.errors[e.id]?.fields[n.key], s = Y(n), c = [
			n.description.trim() === "" ? "" : `${a}-d`,
			s === "number" && Ei(n) !== "" ? `${a}-u` : "",
			o === void 0 ? "" : `${a}-e`
		].filter((e) => e !== "").join(" "), l = this.busy(), u = Wi(n.description, "texts description", `${a}-d`), d = o === void 0 ? S : y`<p class="error" id="${a}-e" role="alert">${o}</p>`, f = this.drafts[e.id]?.[n.key];
		if (n.key === "level" && s === "choice") return y`<div class="field" data-field=${n.key}>
        <label class="tick"
          ><input
            type="checkbox"
            role="switch"
            id=${a}
            aria-describedby=${c || S}
            .checked=${pi(this.level === vi)}
            ?disabled=${l}
            @change=${(e) => void this.switchLevel(e.target.checked)}
          /><span class="name">${i("dashboard.settings.advanced")}</span></label
        >
        ${u}
      </div>`;
		switch (s) {
			case "boolean": return y`<div class="field" data-field=${n.key}>
          <label class="tick"
            ><input
              type="checkbox"
              role="switch"
              id=${a}
              aria-describedby=${c || S}
              .checked=${pi(f === !0)}
              ?disabled=${l}
              @change=${(t) => this.edit(e, n.key, t.target.checked)}
            /><span class="name">${n.name}</span></label
          >
          ${u} ${d}
        </div>`;
			case "number": {
				let t = Ei(n);
				return y`<div class="field" data-field=${n.key}>
          <label class="name" for=${a}>${n.name}${n.optional ? y` <span class="hint">(${i("dashboard.settings.optional")})</span>` : S}</label>
          <div class="row">
            <input
              type="text"
              id=${a}
              inputmode="decimal"
              autocomplete="off"
              spellcheck="false"
              aria-describedby=${c || S}
              aria-invalid=${o === void 0 ? "false" : "true"}
              .value=${pi(typeof f == "string" ? f : "")}
              ?disabled=${l}
              @input=${(t) => this.edit(e, n.key, t.target.value)}
            />
            ${t === "" ? S : y`<span class="unit" id="${a}-u">${t}</span>`}
          </div>
          ${u} ${d}
        </div>`;
			}
			case "choice":
			case "multiple": {
				let t = s === "multiple", r = Array.isArray(f) ? f : [];
				return y`<div class="field" data-field=${n.key}>
          <fieldset aria-describedby=${c || S}>
            <legend>${n.name}</legend>
            ${Ti(n).map((i, o) => {
					let s = t ? r.includes(i.value) : f === i.value;
					return y`<label class="choice"
                ><input
                  type=${t ? "checkbox" : "radio"}
                  name=${a}
                  id="${a}-${o}"
                  .checked=${pi(s)}
                  ?disabled=${l}
                  @change=${(a) => {
						let o = a.target.checked;
						if (!t) this.edit(e, n.key, i.value);
						else {
							let t = new Set(r);
							o ? t.add(i.value) : t.delete(i.value), this.edit(e, n.key, Ti(n).map((e) => e.value).filter((e) => t.has(e)));
						}
					}}
                /><span>${i.label}</span></label
              >`;
				})}
          </fieldset>
          ${u} ${d}
        </div>`;
			}
			default: return y`<div class="field readonly" data-field=${n.key}>
          <span class="name">${n.name}</span>
          <span class="value">${typeof n.value == "string" || typeof n.value == "number" || typeof n.value == "boolean" ? String(n.value) : "—"}</span>
          <span class="description">${i("dashboard.settings.read_only")}</span>
          ${u}
        </div>`;
		}
	}
	noteView(e) {
		return y`<div class="note ${e.kind}" role=${e.kind === "error" ? "alert" : "status"}>
      <p>${e.text}</p>
      ${e.list === void 0 || e.list.length === 0 ? S : y`<ul>${e.list.map((e) => y`<li>${e}</li>`)}</ul>`}
    </div>`;
	}
	card(e, t, n) {
		let r = this.errors[e.id], i = this.notes[e.id], a = this.changed(e), o = this.saving === e.id, s = `h${t}`, c = 0;
		return y`<section class="card" data-page=${e.id} aria-labelledby=${s}>
      <h3 id=${s}>${e.title}</h3>
      ${Wi(e.description, "texts secondary")}
      ${r === void 0 ? S : r.top.map((e) => y`<p class="error" role="alert">${e}</p>`)}
      ${e.sections.map((r) => y`<div class="section" data-section=${r.id ?? S}>
          ${r.name === "" ? S : y`<h4>${r.name}</h4>`} ${Wi(r.description, "texts secondary")}
          ${r.fields.map((r) => this.fieldView(e, t, r, c++, n))}
        </div>`)}
      ${this.confirming === e.id ? y`<div class="confirm" role="alertdialog" aria-labelledby="confirm-title" aria-describedby="confirm-text">
            <h4 id="confirm-title">${n("dashboard.settings.restore_title")}</h4>
            <p id="confirm-text">${n("dashboard.settings.restore_text")}</p>
            <div class="actions">
              <button type="button" data-action="restore-cancel" @click=${() => this.confirming = void 0}>
                ${n("dashboard.settings.restore_cancel")}
              </button>
              <button type="button" class="primary" data-action="restore-confirm" @click=${() => void this.save(e, !0)}>
                ${n("dashboard.settings.restore_confirm")}
              </button>
            </div>
          </div>` : S}
      ${a ? y`<p class="unsaved">${n("dashboard.settings.unsaved")}</p>` : S}
      ${i === void 0 ? S : this.noteView(i)}
      ${J(e).length === 0 ? S : y`<div class="actions">
            <button type="button" data-action="undo" ?disabled=${this.busy() || !a} @click=${() => this.undo(e)}>
              ${n("dashboard.settings.undo")}
            </button>
            <button
              type="button"
              class="primary"
              data-action="save"
              ?disabled=${this.busy() || this.confirming === e.id}
              @click=${() => void this.save(e)}
            >
              ${n(o ? "dashboard.settings.saving" : "dashboard.settings.save")}
            </button>
          </div>`}
    </section>`;
	}
	render() {
		let e = this.t(), t = y`<div class="actions">
      <button type="button" data-action="retry" ?disabled=${this.reading} @click=${() => void this.retry()}>${e("dashboard.settings.retry")}</button>
    </div>`;
		switch (this.load) {
			case "loading": return y`<div class="page"><p class="grey">${e("dashboard.loading")}</p></div>`;
			case "not_running": return y`<div class="page">${U({
				icon: "warning",
				text: e("dashboard.not_running"),
				tone: "warning"
			})}${t}</div>`;
			case "unauthorized": return y`<div class="page">${U({
				icon: "warning",
				text: e("dashboard.settings.unauthorized"),
				tone: "warning"
			})}</div>`;
			case "unreadable": return y`<div class="page"><p class="grey" role="status">${e("dashboard.settings.unreadable")}</p>${t}</div>`;
		}
		let n = this.view;
		return n === void 0 ? y`<div class="page"></div>` : y`<div class=${this.narrow ? "page narrow" : "page"}>
      ${this.banner === void 0 ? S : this.noteView(this.banner)}
      ${this.parked.length === 0 ? S : this.noteView({
			kind: "warning",
			text: e("dashboard.settings.hidden"),
			list: this.parked.map((t) => Hi(t, e))
		})}
      ${n.pages.map((t, n) => this.card(t, n, e))}
    </div>`;
	}
	static {
		this.styles = Gi;
	}
};
function X(e, t) {
	if (!(t in e)) return e;
	let n = { ...e };
	return delete n[t], n;
}
function qi() {
	customElements.get("vtherm-fine-grained-demand-settings") || customElements.define(mi, Ki);
}
var Ji = "vtherm_fine_grained_demand.tab", Yi = "core_complements.top.complements", Xi = [{
	name: "overview",
	icon: "mdi:chart-line",
	component: $r
}, {
	name: "settings",
	icon: "mdi:cog-outline",
	component: mi
}], Zi = (e) => `${Ji}.${e}`, Qi = Xi.map((e, t) => ({
	id: Zi(e.name),
	tab: Ji,
	title: `dashboard.tab.${e.name}`,
	icon: e.icon,
	component: e.component,
	placement: t === 0 ? { first: !0 } : { after: Zi(Xi[t - 1]?.name ?? "") }
})), $i = {
	top_tab: [{
		id: Ji,
		title: "dashboard.tab.title",
		icon: "mdi:home-thermometer-outline",
		placement: { before: Yi }
	}],
	tab_page: Qi
}, ea = [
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
function ta(e) {
	return ea.find((t) => t.id === e)?.kind ?? "warning";
}
function Z(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function Q(e) {
	return Z(e) ? e : {};
}
function na(e) {
	if (!Z(e)) return [];
	let t = Q(e.specific_states), n = Array.isArray(t.messages) ? t.messages : [], r = (e) => n.includes(e), i = t.unavailable_underlying_entities, a = {
		safety_detected: r("safety_detected") || Q(e.safety_manager).safety_state === "on",
		heating_failure: Q(e.heating_failure_detection_manager).heating_failure_state === "on",
		cooling_failure: Q(e.heating_failure_detection_manager).cooling_failure_state === "on",
		underlying_unavailable: r("underlying_unavailable") || Array.isArray(i) && i.length > 0,
		overpowering_detected: r("overpowering_detected"),
		not_ready: r("not_ready") || r("not_initialized") || e.is_ready === !1,
		inhibition: Q(t.inhibition).inhibited === !0
	};
	return ea.filter((e) => a[e.id]).map((e) => e.id);
}
function ra(e, t) {
	let n = Z(e.entities) ? e.entities[t] : void 0;
	return Z(n) && typeof n.platform == "string" ? n.platform : void 0;
}
function ia(e, t, n) {
	if (!t.startsWith("climate.")) return !1;
	let r = ra(e, t);
	if (r !== void 0) return r === ve;
	let i = Q(n.attributes);
	return Z(i.specific_states) && typeof Q(i.configuration).is_used_by_central_boiler == "boolean";
}
function aa(e, t) {
	let n = Z(e.entities) ? e.entities[t] : void 0, r = Z(n) ? n.device_id : void 0;
	if (typeof r != "string" || !Z(e.devices)) return null;
	let i = e.devices[r], a = Z(i) ? i.identifiers : void 0;
	if (!Array.isArray(a)) return null;
	for (let e of a) if (Array.isArray(e) && e[0] === "versatile_thermostat" && typeof e[1] == "string") return e[1];
	return null;
}
function oa(e, t) {
	return e === "unavailable" || e === "unknown" ? "unavailable" : e === "off" ? "off" : t.hvac_action === "heating" ? "heating" : "idle";
}
var sa = new Intl.Collator("en");
function ca(e, t, n) {
	let r = Q(n.attributes), i = oa(typeof n.state == "string" ? n.state : "unavailable", r), a = r.friendly_name;
	return {
		entityId: t,
		entryId: aa(e, t),
		title: typeof a == "string" && a.trim() !== "" ? a : t,
		condition: i,
		alerts: i === "unavailable" ? [] : na(r)
	};
}
function la(e) {
	if (!Z(e) || !Z(e.states)) return [];
	let t = [];
	for (let [n, r] of Object.entries(e.states)) if (Z(r) && ia(e, n, r)) try {
		t.push(ca(e, n, r));
	} catch {}
	return t.sort((e, t) => sa.compare(e.title, t.title) || (e.entityId < t.entityId ? -1 : +(e.entityId > t.entityId)));
}
// src/zones_tile.ts
var ua = "vtherm-fine-grained-demand-zones", da = new Intl.Collator("en");
function fa(e, t) {
	return new Intl.NumberFormat(rn(t), {
		maximumFractionDigits: 2,
		useGrouping: !1
	}).format(e);
}
function pa(e, t, n) {
	let r = e(t, n);
	return r === t ? null : r;
}
function ma(e, t, n) {
	let r = "other";
	try {
		r = new Intl.PluralRules(rn(n)).select(e);
	} catch (e) {
		if (!(e instanceof RangeError)) throw e;
	}
	let i = { count: fa(e, n) };
	return pa(t, `dashboard.tile.thermostats.${r}`, i) ?? pa(t, "dashboard.tile.thermostats.other", i) ?? i.count;
}
function ha(e) {
	if (e.kind !== "view") return null;
	let t = e.view;
	return t.answer === "defer" || t.reason === "evaluation_failed" ? null : t;
}
function ga(e, t, n) {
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
function _a(e, t, n) {
	if (e.condition === "off" || e.condition === "unavailable") return e.condition;
	let r = e.entryId === null ? void 0 : t.get(e.entryId);
	return r === void 0 ? e.entryId !== null && n.has(e.entryId) ? "none" : "unknown" : r.state === null ? "unknown" : r.role === "counted" && r.state === "full" ? "full" : r.role === "counted" && r.state === "partial" ? "half" : "none";
}
var va = [
	"full",
	"half",
	"none",
	"unknown",
	"off",
	"unavailable"
], ya = [
	"heating",
	"idle",
	"off",
	"unavailable"
];
function ba(e) {
	let t = /* @__PURE__ */ new Map();
	for (let n of e?.zones ?? []) t.set(n.id, n);
	return t;
}
function xa(e, t, n, r) {
	let i = /* @__PURE__ */ new Map(), a = new Set(t?.others ?? []);
	for (let r of e) {
		let e = t === null ? r.condition : _a(r, n, a);
		i.set(e, (i.get(e) ?? 0) + 1);
	}
	return (t === null ? ya : va).filter((e) => (i.get(e) ?? 0) > 0).map((e) => ({
		kind: e,
		count: i.get(e) ?? 0,
		label: r(`dashboard.tile.state.${e}`)
	}));
}
function Sa(e, t, n) {
	if (e === null || e.control !== "active" || e.house === null) return null;
	let r = e.house.requests, i = e.limits.call_on;
	return r === null || i === null ? null : t("dashboard.tile.total", {
		requests: fa(r, n),
		call_on: fa(i, n)
	});
}
function Ca(e, t, n) {
	let r = [];
	for (let i of e) {
		let e = (i.entryId === null ? void 0 : t.get(i.entryId))?.title ?? i.title;
		for (let t of i.alerts) {
			let a = pa(n, `dashboard.tile.alert.${t}`);
			a !== null && r.push({
				entityId: i.entityId,
				kind: ta(t),
				id: t,
				zone: e,
				alert: a
			});
		}
	}
	let i = (e) => e.kind === "error" ? 0 : 1;
	return r.sort((e, t) => i(e) - i(t) || da.compare(e.zone, t.zone));
}
function wa(e, t, n, r, i = !1) {
	let a = ha(e), o = ba(a), s = xa(t, a, o, n), c = t.filter((e) => e.condition === "heating").length, l = s.length === 0 ? null : n("dashboard.tile.bar", { parts: s.map((e) => n("dashboard.tile.count_item", {
		label: e.label,
		n: e.count
	})).join(", ") });
	return {
		title: n("dashboard.tile.title"),
		head: t.length === 0 ? n("dashboard.tile.none") : n("dashboard.tile.head", {
			total: ma(t.length, n, r),
			heating: c
		}),
		segments: s,
		barLabel: l,
		total: i ? Sa(a, n, r) : null,
		note: ga(e, a, n),
		alerts: Ca(t, o, n)
	};
}
var Ta = {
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
function Ea(e) {
	return y`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${Ta[e].map((e) => b`<path d=${e}></path>`)}</svg>`;
}
var Da = De`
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
  .half {
    background: repeating-linear-gradient(135deg, var(--heat) 0 3px, transparent 3px 6px);
    box-shadow: inset 0 0 0 1px var(--heat);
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
`, Oa = class extends T {
	static {
		this.properties = {
			narrow: { attribute: !1 },
			language: { attribute: !1 },
			showTotal: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.thermostats = [], this.thermostatsKey = "[]", this.poll = new qt(this), this.narrow = !1, this.language = void 0, this.showTotal = !1;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = j(this.language, this.current);
		this.current = e;
		let n = la(e), r = JSON.stringify(n), i = r !== this.thermostatsKey || j(this.language, e) !== t;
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
		let e = j(this.language, this.current), t = M(e), n = wa(this.poll.shown, this.thermostats, t, e, this.showTotal);
		return y`
      <h3>${n.title}</h3>
      <div class="stack">
        <p class="head">${n.head}</p>
        ${n.barLabel === null ? S : y`
              <div class="bar" role="img" aria-label=${n.barLabel}>
                ${n.segments.map((e) => y`<span class="part ${e.kind}" style=${`flex: ${e.count} 1 0`}></span>`)}
              </div>
              <ul class="legend" aria-hidden="true">
                ${n.segments.map((e) => y`<li><span class="swatch ${e.kind}"></span>${e.label} ${e.count}</li>`)}
              </ul>
            `}
        ${n.total === null ? S : y`<p class="small">${n.total}</p>`}
        ${n.note === null ? S : y`<p class="small ${n.note.tone === "warning" ? "warning-note" : "grey"}">${n.note.text}</p>`}
        ${n.alerts.length === 0 ? S : y`<ul class="alerts" aria-label=${t("dashboard.tile.alerts")}>
              ${n.alerts.map((e) => y`<li>
                  <button
                    type="button"
                    class="alert ${e.kind}"
                    title=${t("dashboard.tile.alert_open")}
                    @click=${() => this.open(e.entityId)}
                  >
                    ${Ea(e.kind)}<span class="text">${e.zone}: ${e.alert}</span>
                  </button>
                </li>`)}
            </ul>`}
      </div>
    `;
	}
	static {
		this.styles = Da;
	}
}, $ = "vtherm_fine_grained_demand", ka = `${$}.widget.house`, Aa = `${$}.widget.zone`, ja = `${$}.remove.boiler_power`, Ma = `${$}.widget.zones`, Na = "core.widget.summary", Pa = "core_central_boiler.widget.boiler", Fa = "core_central_boiler.widget.boiler_power", Ia = "core_central_boiler.widget.thermostat", La = {
	id: $,
	translations: tn,
	contributions: {
		global_widget: [
			{
				id: ka,
				component: Gr,
				size: { columns: "full" },
				placement: { replace: Pa }
			},
			{
				id: ja,
				placement: { remove: Fa }
			},
			{
				id: Ma,
				component: ua,
				size: {
					columns: 1,
					rows: 2
				},
				placement: { replace: Na }
			}
		],
		thermostat_widget: [{
			id: Aa,
			component: Kr,
			size: {
				columns: 1,
				rows: 2
			},
			placement: { replace: Ia }
		}],
		...$i
	}
};
function Ra() {
	customElements.get("vtherm-fine-grained-demand-house") || customElements.define(Gr, Zr), customElements.get("vtherm-fine-grained-demand-zone") || customElements.define(Kr, Qr), customElements.get("vtherm-fine-grained-demand-zones") || customElements.define(ua, Oa), oi(), qi();
}
Ra(), de(La);
export { ka as HOUSE_ID, $ as PLUGIN_ID, ja as REMOVE_BOILER_POWER_ID, Pa as VT_BOILER_ID, Fa as VT_BOILER_POWER_ID, Na as VT_SUMMARY_ID, Ia as VT_THERMOSTAT_ID, Ma as ZONES_ID, Aa as ZONE_ID, Ra as defineElements, La as definition };
