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
function te(e, t, n, r, i) {
	m.includes(e) ? i !== void 0 && r.push({
		path: `${n}.${t}`,
		message: i
	}) : r.push({
		path: `${n}.${t}`,
		message: `'${t}' is only accepted by the contributions of ${m.join(" and ")}`
	});
}
var h = ["global_widget", "thermostat_widget"], ne = ["columns", "rows"];
function re(e, r, i, a) {
	if (!h.includes(e)) a.push({
		path: i,
		message: `'size' is only accepted by the contributions of ${h.join(" and ")}`
	});
	else if (!c(r)) a.push({
		path: i,
		message: `'size' must be an object with 'columns' and 'rows', got ${u(r)}`
	});
	else {
		for (let e of Object.keys(r).filter((e) => !ne.includes(e))) a.push({
			path: `${i}.${e}`,
			message: `Unknown key '${e}' of 'size', expected ${ne.join(" or ")}`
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
function ie(e, t, n, r, o) {
	if (!c(n)) {
		o.push({
			path: r,
			message: "A contribution must be an object"
		});
		return;
	}
	let m = `${e}.`, h = n.id;
	l(h) ? h.startsWith(m) && h.length !== m.length || o.push({
		path: `${r}.id`,
		message: `The identifier ${u(h)} must start with the identifier of the plugin and a dot, followed by a name (${m}<name>)`
	}) : o.push({
		path: `${r}.id`,
		message: "'id' is required and must be a non-empty string"
	});
	for (let e of s) e in n && o.push({
		path: `${r}.${e}`,
		message: "A numeric order is not supported, declare the position with 'placement'"
	});
	let ne = !1;
	return "placement" in n && (d(n.placement, `${r}.placement`, o), ne = c(n.placement) && "remove" in n.placement), "on_missing" in n && n.on_missing !== "last" && n.on_missing !== "skip" && o.push({
		path: `${r}.on_missing`,
		message: `'on_missing' must be "last" or "skip", got ${u(n.on_missing)}`
	}), "visible" in n && typeof n.visible != "function" && o.push({
		path: `${r}.visible`,
		message: "'visible' must be a function"
	}), ne || (i.includes(t) && p(n, "title", r, o, "the key of the title in the translation catalog of the plugin"), a.includes(t) && p(n, "component", r, o, "the tag name of the custom element"), t === "tab_page" && p(n, "tab", r, o, "the identifier of the top tab where the entry is shown"), t === "top_tab" && "zone" in n && n.zone !== "start" && n.zone !== "end" && o.push({
		path: `${r}.zone`,
		message: `'zone' must be "start" or "end", got ${u(n.zone)}`
	}), "save_actions" in n && ee(t, n.save_actions, `${r}.save_actions`, o), "status" in n && te(t, "status", r, o, typeof n.status == "function" ? void 0 : "'status' must be a function"), "feature" in n && te(t, "feature", r, o, l(n.feature) ? void 0 : "'feature' must be a non-empty string: the key of the value that turns the feature on"), "size" in n && re(t, n.size, `${r}.size`, o), f(n, "icon", r, o), f(n, "group", r, o)), l(h) ? h : void 0;
}
function ae(t) {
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
			let o = `contributions.${t}[${i}]`, s = ie(l(r) ? r : "", t, e, o, n);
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
function oe(e) {
	let t = ae(e);
	if (t.length > 0) throw new r(t);
}
// node_modules/@vtherm/dashboard-sdk/dist/registry.js
var se = class extends Error {
	constructor() {
		super("The Versatile Thermostat dashboard was not found in this page: window.VThermUiPluginRegistry is missing. A plugin module must be loaded by the dashboard."), this.name = "DashboardNotFoundError";
	}
}, ce = "VThermUiPluginRegistry";
function le() {
	let e = globalThis[ce];
	if (e === void 0) throw new se();
	return e;
}
function ue(e) {
	oe(e), le().register(e);
}
// node_modules/@vtherm/dashboard-sdk/dist/translations.js
function de(e) {
	return e.trim().toLowerCase().replace(/_/g, "-");
}
function fe(e) {
	let t = de(e), n = t.split("-")[0] ?? t;
	return [...new Set([
		t,
		n,
		"en"
	].filter((e) => e !== ""))];
}
function pe(e) {
	return typeof e == "function";
}
function me(e) {
	let t = Object.keys(e), n = e.default, r = Object.prototype.toString.call(e) === "[object Module]" && "default" in e, i = t.length === 1 && t[0] === "default" && typeof n == "object" && !!n && typeof n.other != "string";
	return r || i ? n : e;
}
function he(e, t, n) {
	return e[new Intl.PluralRules(t).select(n)] ?? e.other;
}
function ge(e, t = {}) {
	let n = /* @__PURE__ */ new Map([["en", e]]), r = /* @__PURE__ */ new Map();
	for (let [e, i] of Object.entries(t)) pe(i) ? r.set(de(e), i) : n.set(de(e), i);
	let i = [], a = /* @__PURE__ */ new Set(), o = "en", s = (e) => {
		let t = `${e.code}|${e.language}|${e.key}|${e.detail ?? ""}`;
		a.has(t) || (a.add(t), i.push(e));
	}, c = (e, t, r = {}) => {
		let i = fe(e);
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
				}), c = he(o, a, typeof n == "number" ? n : NaN);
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
			o = e, await Promise.all(fe(e).filter((e) => r.has(e) && !n.has(e)).map(async (e) => {
				try {
					let t = await r.get(e)();
					n.set(e, me(t));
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
var _e = "versatile_thermostat", ve = Object.freeze({
	deviceId: void 0,
	entities: Object.freeze([]),
	climate: void 0,
	byKey: Object.freeze({})
});
function ye(e, t) {
	let n = e.devices, r = e.entities;
	if (n === void 0 || r === void 0 || typeof t != "string" || t === "") return ve;
	let i = Object.values(n).find((e) => (e.identifiers ?? []).some((e) => e[0] === "versatile_thermostat" && e[1] === t));
	if (i === void 0) return ve;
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
var be = globalThis, xe = be.ShadowRoot && (be.ShadyCSS === void 0 || be.ShadyCSS.nativeShadow) && "adoptedStyleSheets" in Document.prototype && "replace" in CSSStyleSheet.prototype, Se = Symbol(), Ce = /* @__PURE__ */ new WeakMap(), we = class {
	constructor(e, t, n) {
		if (this._$cssResult$ = !0, n !== Se) throw Error("CSSResult is not constructable. Use `unsafeCSS` or `css` instead.");
		this.cssText = e, this.t = t;
	}
	get styleSheet() {
		let e = this.o, t = this.t;
		if (xe && e === void 0) {
			let n = t !== void 0 && t.length === 1;
			n && (e = Ce.get(t)), e === void 0 && ((this.o = e = new CSSStyleSheet()).replaceSync(this.cssText), n && Ce.set(t, e));
		}
		return e;
	}
	toString() {
		return this.cssText;
	}
}, Te = (e) => new we(typeof e == "string" ? e : e + "", void 0, Se), g = (e, ...t) => new we(e.length === 1 ? e[0] : t.reduce((t, n, r) => t + ((e) => {
	if (!0 === e._$cssResult$) return e.cssText;
	if (typeof e == "number") return e;
	throw Error("Value passed to 'css' function must be a 'css' function result: " + e + ". Use 'unsafeCSS' to pass non-literal values, but take care to ensure page security.");
})(n) + e[r + 1], e[0]), e, Se), Ee = (e, t) => {
	if (xe) e.adoptedStyleSheets = t.map((e) => e instanceof CSSStyleSheet ? e : e.styleSheet);
	else for (let n of t) {
		let t = document.createElement("style"), r = be.litNonce;
		r !== void 0 && t.setAttribute("nonce", r), t.textContent = n.cssText, e.appendChild(t);
	}
}, De = xe ? (e) => e : (e) => e instanceof CSSStyleSheet ? ((e) => {
	let t = "";
	for (let n of e.cssRules) t += n.cssText;
	return Te(t);
})(e) : e, { is: Oe, defineProperty: ke, getOwnPropertyDescriptor: Ae, getOwnPropertyNames: je, getOwnPropertySymbols: Me, getPrototypeOf: Ne } = Object, Pe = globalThis, Fe = Pe.trustedTypes, Ie = Fe ? Fe.emptyScript : "", Le = Pe.reactiveElementPolyfillSupport, Re = (e, t) => e, ze = {
	toAttribute(e, t) {
		switch (t) {
			case Boolean:
				e = e ? Ie : null;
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
}, Be = (e, t) => !Oe(e, t), Ve = {
	attribute: !0,
	type: String,
	converter: ze,
	reflect: !1,
	useDefault: !1,
	hasChanged: Be
};
Symbol.metadata ??= Symbol("metadata"), Pe.litPropertyMetadata ??= /* @__PURE__ */ new WeakMap();
var _ = class extends HTMLElement {
	static addInitializer(e) {
		this._$Ei(), (this.l ??= []).push(e);
	}
	static get observedAttributes() {
		return this.finalize(), this._$Eh && [...this._$Eh.keys()];
	}
	static createProperty(e, t = Ve) {
		if (t.state && (t.attribute = !1), this._$Ei(), this.prototype.hasOwnProperty(e) && ((t = Object.create(t)).wrapped = !0), this.elementProperties.set(e, t), !t.noAccessor) {
			let n = Symbol(), r = this.getPropertyDescriptor(e, n, t);
			r !== void 0 && ke(this.prototype, e, r);
		}
	}
	static getPropertyDescriptor(e, t, n) {
		let { get: r, set: i } = Ae(this.prototype, e) ?? {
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
		return this.elementProperties.get(e) ?? Ve;
	}
	static _$Ei() {
		if (this.hasOwnProperty(Re("elementProperties"))) return;
		let e = Ne(this);
		e.finalize(), e.l !== void 0 && (this.l = [...e.l]), this.elementProperties = new Map(e.elementProperties);
	}
	static finalize() {
		if (this.hasOwnProperty(Re("finalized"))) return;
		if (this.finalized = !0, this._$Ei(), this.hasOwnProperty(Re("properties"))) {
			let e = this.properties, t = [...je(e), ...Me(e)];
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
			for (let e of n) t.unshift(De(e));
		} else e !== void 0 && t.push(De(e));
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
		return Ee(e, this.constructor.elementStyles), e;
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
			let i = (n.converter?.toAttribute === void 0 ? ze : n.converter).toAttribute(t, n.type);
			this._$Em = e, i == null ? this.removeAttribute(r) : this.setAttribute(r, i), this._$Em = null;
		}
	}
	_$AK(e, t) {
		let n = this.constructor, r = n._$Eh.get(e);
		if (r !== void 0 && this._$Em !== r) {
			let e = n.getPropertyOptions(r), i = typeof e.converter == "function" ? { fromAttribute: e.converter } : e.converter?.fromAttribute === void 0 ? ze : e.converter;
			this._$Em = r;
			let a = i.fromAttribute(t, e.type);
			this[r] = a ?? this._$Ej?.get(r) ?? a, this._$Em = null;
		}
	}
	requestUpdate(e, t, n, r = !1, i) {
		if (e !== void 0) {
			let a = this.constructor;
			if (!1 === r && (i = this[e]), n ??= a.getPropertyOptions(e), !((n.hasChanged ?? Be)(i, t) || n.useDefault && n.reflect && i === this._$Ej?.get(e) && !this.hasAttribute(a._$Eu(e, n)))) return;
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
_.elementStyles = [], _.shadowRootOptions = { mode: "open" }, _[Re("elementProperties")] = /* @__PURE__ */ new Map(), _[Re("finalized")] = /* @__PURE__ */ new Map(), Le?.({ ReactiveElement: _ }), (Pe.reactiveElementVersions ??= []).push("2.1.2");
// node_modules/lit-html/lit-html.js
var He = globalThis, Ue = (e) => e, We = He.trustedTypes, Ge = We ? We.createPolicy("lit-html", { createHTML: (e) => e }) : void 0, Ke = "$lit$", v = `lit$${Math.random().toFixed(9).slice(2)}$`, qe = "?" + v, Je = `<${qe}>`, y = document, Ye = () => y.createComment(""), b = (e) => e === null || typeof e != "object" && typeof e != "function", Xe = Array.isArray, Ze = (e) => Xe(e) || typeof e?.[Symbol.iterator] == "function", Qe = "[ 	\n\f\r]", x = /<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g, $e = /-->/g, et = />/g, S = RegExp(`>|${Qe}(?:([^\\s"'>=/]+)(${Qe}*=${Qe}*(?:[^ \t\n\f\r"'\`<>=]|("|')|))|$)`, "g"), tt = /'/g, nt = /"/g, rt = /^(?:script|style|textarea|title)$/i, it = (e) => (t, ...n) => ({
	_$litType$: e,
	strings: t,
	values: n
}), C = it(1), w = it(2), T = Symbol.for("lit-noChange"), E = Symbol.for("lit-nothing"), at = /* @__PURE__ */ new WeakMap(), D = y.createTreeWalker(y, 129);
function ot(e, t) {
	if (!Xe(e) || !e.hasOwnProperty("raw")) throw Error("invalid template strings array");
	return Ge === void 0 ? t : Ge.createHTML(t);
}
var st = (e, t) => {
	let n = e.length - 1, r = [], i, a = t === 2 ? "<svg>" : t === 3 ? "<math>" : "", o = x;
	for (let t = 0; t < n; t++) {
		let n = e[t], s, c, l = -1, u = 0;
		for (; u < n.length && (o.lastIndex = u, c = o.exec(n), c !== null);) u = o.lastIndex, o === x ? c[1] === "!--" ? o = $e : c[1] === void 0 ? c[2] === void 0 ? c[3] !== void 0 && (o = S) : (rt.test(c[2]) && (i = RegExp("</" + c[2], "g")), o = S) : o = et : o === S ? c[0] === ">" ? (o = i ?? x, l = -1) : c[1] === void 0 ? l = -2 : (l = o.lastIndex - c[2].length, s = c[1], o = c[3] === void 0 ? S : c[3] === "\"" ? nt : tt) : o === nt || o === tt ? o = S : o === $e || o === et ? o = x : (o = S, i = void 0);
		let d = o === S && e[t + 1].startsWith("/>") ? " " : "";
		a += o === x ? n + Je : l >= 0 ? (r.push(s), n.slice(0, l) + Ke + n.slice(l) + v + d) : n + v + (l === -2 ? t : d);
	}
	return [ot(e, a + (e[n] || "<?>") + (t === 2 ? "</svg>" : t === 3 ? "</math>" : "")), r];
}, ct = class e {
	constructor({ strings: t, _$litType$: n }, r) {
		let i;
		this.parts = [];
		let a = 0, o = 0, s = t.length - 1, c = this.parts, [l, u] = st(t, n);
		if (this.el = e.createElement(l, r), D.currentNode = this.el.content, n === 2 || n === 3) {
			let e = this.el.content.firstChild;
			e.replaceWith(...e.childNodes);
		}
		for (; (i = D.nextNode()) !== null && c.length < s;) {
			if (i.nodeType === 1) {
				if (i.hasAttributes()) for (let e of i.getAttributeNames()) if (e.endsWith(Ke)) {
					let t = u[o++], n = i.getAttribute(e).split(v), r = /([.?@])?(.*)/.exec(t);
					c.push({
						type: 1,
						index: a,
						name: r[2],
						strings: n,
						ctor: r[1] === "." ? ft : r[1] === "?" ? pt : r[1] === "@" ? mt : dt
					}), i.removeAttribute(e);
				} else e.startsWith(v) && (c.push({
					type: 6,
					index: a
				}), i.removeAttribute(e));
				if (rt.test(i.tagName)) {
					let e = i.textContent.split(v), t = e.length - 1;
					if (t > 0) {
						i.textContent = We ? We.emptyScript : "";
						for (let n = 0; n < t; n++) i.append(e[n], Ye()), D.nextNode(), c.push({
							type: 2,
							index: ++a
						});
						i.append(e[t], Ye());
					}
				}
			} else if (i.nodeType === 8) {
				if (i.data === qe) c.push({
					type: 2,
					index: a
				});
				else {
					let e = -1;
					for (; (e = i.data.indexOf(v, e + 1)) !== -1;) c.push({
						type: 7,
						index: a
					}), e += v.length - 1;
				}
			}
			a++;
		}
	}
	static createElement(e, t) {
		let n = y.createElement("template");
		return n.innerHTML = e, n;
	}
};
function O(e, t, n = e, r) {
	if (t === T) return t;
	let i = r === void 0 ? n._$Cl : n._$Co?.[r], a = b(t) ? void 0 : t._$litDirective$;
	return i?.constructor !== a && (i?._$AO?.(!1), a === void 0 ? i = void 0 : (i = new a(e), i._$AT(e, n, r)), r === void 0 ? n._$Cl = i : (n._$Co ??= [])[r] = i), i !== void 0 && (t = O(e, i._$AS(e, t.values), i, r)), t;
}
var lt = class {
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
		let { el: { content: t }, parts: n } = this._$AD, r = (e?.creationScope ?? y).importNode(t, !0);
		D.currentNode = r;
		let i = D.nextNode(), a = 0, o = 0, s = n[0];
		for (; s !== void 0;) {
			if (a === s.index) {
				let t;
				s.type === 2 ? t = new ut(i, i.nextSibling, this, e) : s.type === 1 ? t = new s.ctor(i, s.name, s.strings, this, e) : s.type === 6 && (t = new ht(i, this, e)), this._$AV.push(t), s = n[++o];
			}
			a !== s?.index && (i = D.nextNode(), a++);
		}
		return D.currentNode = y, r;
	}
	p(e) {
		let t = 0;
		for (let n of this._$AV) n !== void 0 && (n.strings === void 0 ? n._$AI(e[t]) : (n._$AI(e, n, t), t += n.strings.length - 2)), t++;
	}
}, ut = class e {
	get _$AU() {
		return this._$AM?._$AU ?? this._$Cv;
	}
	constructor(e, t, n, r) {
		this.type = 2, this._$AH = E, this._$AN = void 0, this._$AA = e, this._$AB = t, this._$AM = n, this.options = r, this._$Cv = r?.isConnected ?? !0;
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
		e = O(this, e, t), b(e) ? e === E || e == null || e === "" ? (this._$AH !== E && this._$AR(), this._$AH = E) : e !== this._$AH && e !== T && this._(e) : e._$litType$ === void 0 ? e.nodeType === void 0 ? Ze(e) ? this.k(e) : this._(e) : this.T(e) : this.$(e);
	}
	O(e) {
		return this._$AA.parentNode.insertBefore(e, this._$AB);
	}
	T(e) {
		this._$AH !== e && (this._$AR(), this._$AH = this.O(e));
	}
	_(e) {
		this._$AH !== E && b(this._$AH) ? this._$AA.nextSibling.data = e : this.T(y.createTextNode(e)), this._$AH = e;
	}
	$(e) {
		let { values: t, _$litType$: n } = e, r = typeof n == "number" ? this._$AC(e) : (n.el === void 0 && (n.el = ct.createElement(ot(n.h, n.h[0]), this.options)), n);
		if (this._$AH?._$AD === r) this._$AH.p(t);
		else {
			let e = new lt(r, this), n = e.u(this.options);
			e.p(t), this.T(n), this._$AH = e;
		}
	}
	_$AC(e) {
		let t = at.get(e.strings);
		return t === void 0 && at.set(e.strings, t = new ct(e)), t;
	}
	k(t) {
		Xe(this._$AH) || (this._$AH = [], this._$AR());
		let n = this._$AH, r, i = 0;
		for (let a of t) i === n.length ? n.push(r = new e(this.O(Ye()), this.O(Ye()), this, this.options)) : r = n[i], r._$AI(a), i++;
		i < n.length && (this._$AR(r && r._$AB.nextSibling, i), n.length = i);
	}
	_$AR(e = this._$AA.nextSibling, t) {
		for (this._$AP?.(!1, !0, t); e !== this._$AB;) {
			let t = Ue(e).nextSibling;
			Ue(e).remove(), e = t;
		}
	}
	setConnected(e) {
		this._$AM === void 0 && (this._$Cv = e, this._$AP?.(e));
	}
}, dt = class {
	get tagName() {
		return this.element.tagName;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	constructor(e, t, n, r, i) {
		this.type = 1, this._$AH = E, this._$AN = void 0, this.element = e, this.name = t, this._$AM = r, this.options = i, n.length > 2 || n[0] !== "" || n[1] !== "" ? (this._$AH = Array(n.length - 1).fill(/* @__PURE__ */ new String()), this.strings = n) : this._$AH = E;
	}
	_$AI(e, t = this, n, r) {
		let i = this.strings, a = !1;
		if (i === void 0) e = O(this, e, t, 0), a = !b(e) || e !== this._$AH && e !== T, a && (this._$AH = e);
		else {
			let r = e, o, s;
			for (e = i[0], o = 0; o < i.length - 1; o++) s = O(this, r[n + o], t, o), s === T && (s = this._$AH[o]), a ||= !b(s) || s !== this._$AH[o], s === E ? e = E : e !== E && (e += (s ?? "") + i[o + 1]), this._$AH[o] = s;
		}
		a && !r && this.j(e);
	}
	j(e) {
		e === E ? this.element.removeAttribute(this.name) : this.element.setAttribute(this.name, e ?? "");
	}
}, ft = class extends dt {
	constructor() {
		super(...arguments), this.type = 3;
	}
	j(e) {
		this.element[this.name] = e === E ? void 0 : e;
	}
}, pt = class extends dt {
	constructor() {
		super(...arguments), this.type = 4;
	}
	j(e) {
		this.element.toggleAttribute(this.name, !!e && e !== E);
	}
}, mt = class extends dt {
	constructor(e, t, n, r, i) {
		super(e, t, n, r, i), this.type = 5;
	}
	_$AI(e, t = this) {
		if ((e = O(this, e, t, 0) ?? E) === T) return;
		let n = this._$AH, r = e === E && n !== E || e.capture !== n.capture || e.once !== n.once || e.passive !== n.passive, i = e !== E && (n === E || r);
		r && this.element.removeEventListener(this.name, this, n), i && this.element.addEventListener(this.name, this, e), this._$AH = e;
	}
	handleEvent(e) {
		typeof this._$AH == "function" ? this._$AH.call(this.options?.host ?? this.element, e) : this._$AH.handleEvent(e);
	}
}, ht = class {
	constructor(e, t, n) {
		this.element = e, this.type = 6, this._$AN = void 0, this._$AM = t, this.options = n;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	_$AI(e) {
		O(this, e);
	}
}, gt = {
	M: Ke,
	P: v,
	A: qe,
	C: 1,
	L: st,
	R: lt,
	D: Ze,
	V: O,
	I: ut,
	H: dt,
	N: pt,
	U: mt,
	B: ft,
	F: ht
}, _t = He.litHtmlPolyfillSupport;
_t?.(ct, ut), (He.litHtmlVersions ??= []).push("3.3.3");
var vt = (e, t, n) => {
	let r = n?.renderBefore ?? t, i = r._$litPart$;
	if (i === void 0) {
		let e = n?.renderBefore ?? null;
		r._$litPart$ = i = new ut(t.insertBefore(Ye(), e), e, void 0, n ?? {});
	}
	return i._$AI(e), i;
}, yt = globalThis, k = class extends _ {
	constructor() {
		super(...arguments), this.renderOptions = { host: this }, this._$Do = void 0;
	}
	createRenderRoot() {
		let e = super.createRenderRoot();
		return this.renderOptions.renderBefore ??= e.firstChild, e;
	}
	update(e) {
		let t = this.render();
		this.hasUpdated || (this.renderOptions.isConnected = this.isConnected), super.update(e), this._$Do = vt(t, this.renderRoot, this.renderOptions);
	}
	connectedCallback() {
		super.connectedCallback(), this._$Do?.setConnected(!0);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._$Do?.setConnected(!1);
	}
	render() {
		return T;
	}
};
k._$litElement$ = !0, k.finalized = !0, yt.litElementHydrateSupport?.({ LitElement: k });
var bt = yt.litElementPolyfillSupport;
bt?.({ LitElement: k }), (yt.litElementVersions ??= []).push("4.2.2");
// src/boiler.ts
function xt() {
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
function A(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function St(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function Ct(e) {
	let t = e?.state;
	if (typeof t != "string" || t.trim() === "") return null;
	let n = Number(t);
	return Number.isFinite(n) ? n : null;
}
function wt(e, t) {
	if (t === void 0) return;
	let n = e[t];
	return A(n) && typeof n.state == "string" ? n : void 0;
}
function Tt(e, t) {
	let n = xt(), r = A(e.states) ? e.states : {}, i = ye({
		devices: A(e.devices) ? e.devices : void 0,
		entities: A(e.entities) ? e.entities : void 0
	}, t), a = wt(r, i.byKey.central_boiler_state);
	if (a !== void 0) {
		n.present = !0, (a.state === "on" || a.state === "off") && (n.state = a.state);
		let e = A(a.attributes) ? a.attributes : {};
		n.notReady = e.is_central_boiler_ready === !1;
		let t = A(e.central_boiler_manager) ? e.central_boiler_manager : {};
		t.activation_scheduled === !0 && (n.startsIn = St(t.delayed_activation_sec)), n.countThreshold = St(t.nb_active_device_for_boiler_threshold), n.powerThreshold = St(t.total_power_active_for_boiler_threshold);
	}
	n.count = Ct(wt(r, i.byKey.nb_device_active_boiler));
	let o = wt(r, i.byKey.total_power_active_boiler);
	n.power = Ct(o);
	let s = A(o?.attributes) ? o.attributes.unit_of_measurement : void 0;
	return n.powerUnit = typeof s == "string" ? s : "", n;
}
var Et = new Intl.Collator("en");
function Dt(e) {
	if (!A(e.states)) return null;
	let t = [], n = !1;
	for (let [r, i] of Object.entries(e.states)) {
		if (!r.startsWith("climate.") || !A(i) || !A(i.attributes)) continue;
		let e = i.attributes.configuration;
		if (!A(e) || typeof e.is_used_by_central_boiler != "boolean" || (n = !0, e.is_used_by_central_boiler !== !0)) continue;
		let a = i.attributes.specific_states;
		if (!A(a) || a.is_device_active !== !0 || a.is_sleeping === !0) continue;
		let o = i.attributes.friendly_name;
		t.push(typeof o == "string" && o.trim() !== "" ? o : r);
	}
	return n ? t.sort((e, t) => Et.compare(e, t) || (e < t ? -1 : +(e > t))) : null;
}
function Ot(e, t) {
	if (!A(e) || !A(t) || typeof t.entryId != "string" || t.entryId === "") return xt();
	let n;
	try {
		n = Tt(e, t.entryId);
	} catch {
		n = xt();
	}
	try {
		n.callers = Dt(e);
	} catch {
		n.callers = null;
	}
	return n;
}
// src/answer.ts
var kt = [
	"heat",
	"idle",
	"defer"
], At = [
	"none",
	"asks",
	"skipped"
], j = class extends Error {
	constructor(e) {
		super(`The answer has no usable ${e}`), this.part = e, this.name = "IncompleteAnswer";
	}
};
function M(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function N(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function jt(e) {
	return typeof e == "string" ? e : null;
}
function Mt(e, t) {
	if (!(t in e)) throw new j(t);
	return e[t];
}
function Nt(e) {
	if (!M(e)) throw new j("zones");
	let t = e.id, n = e.title;
	if (typeof t != "string" || typeof n != "string") throw new j("zones");
	let r = typeof e.state == "string" && At.includes(e.state) ? e.state : null;
	return {
		id: t,
		title: n.trim() === "" ? t : n,
		state: r,
		role: jt(e.role),
		way: e.way === "temperature" || e.way === "percent" ? e.way : null,
		blocked: jt(e.blocked),
		problem: jt(e.problem),
		may_call: e.may_call !== !1,
		member: e.member === "caller" || e.member === "joined" ? e.member : null,
		demand: N(e.demand),
		temperature: N(e.temperature),
		setpoint: N(e.setpoint),
		shortfall: N(e.shortfall),
		points: N(e.points),
		power_w: N(e.power_w),
		own_limit: N(e.own_limit),
		holds: e.holds === !0,
		to_end: N(e.to_end)
	};
}
function Pt(e) {
	let t = M(e) ? e : {}, n = {};
	if (M(t.placeholders)) for (let [e, r] of Object.entries(t.placeholders)) (typeof r == "string" || typeof r == "number" && Number.isFinite(r)) && (n[e] = r);
	return {
		id: jt(t.id) ?? "",
		key: jt(t.key) ?? "",
		placeholders: n
	};
}
function Ft(e) {
	if (e === null) return null;
	if (!M(e)) throw new j("house");
	return {
		points: N(e.points),
		threshold_w: N(e.threshold_w),
		ran: e.ran === !0
	};
}
function It(e, t) {
	let n = Mt(e, t);
	if (!Array.isArray(n)) throw new j(t);
	return n;
}
function Lt(e, t) {
	let n = Mt(e, t);
	if (typeof n != "string") throw new j(t);
	return n;
}
function Rt(e) {
	if (!M(e)) throw new j("answer");
	let t = Mt(e, "answer");
	if (typeof t != "string" || !kt.includes(t)) throw new j("answer");
	return {
		answer: t,
		reason: Lt(e, "reason"),
		control: Lt(e, "control"),
		unit: Lt(e, "unit"),
		zones: It(e, "zones").map(Nt),
		others: It(e, "others").filter((e) => typeof e == "string"),
		issues: It(e, "issues").map(Pt),
		house: Ft(Mt(e, "house"))
	};
}
// src/poll.ts
var zt = "vtherm_zone_boiler_demand/dashboard", Bt = 3e4, Vt = ["not_running", "unknown_command"];
function Ht(e, t = 0) {
	if (typeof e == "string" || typeof e == "number") return e;
	if (typeof e != "object" || !e) return;
	let n = e.error;
	if (n != null && t < 3) {
		let e = Ht(n, t + 1);
		if (e !== void 0) return e;
	}
	let r = e.code;
	return typeof r == "string" || typeof r == "number" ? r : void 0;
}
var Ut = class {
	constructor(e, t) {
		this.host = e, this.onGood = t, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.onVisibility = () => {
			globalThis.document?.visibilityState === "visible" && this.expire();
		}, this.failing = !1, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.tick(), Bt)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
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
				view: Rt(await e.callWS({ type: zt }))
			};
		} catch (e) {
			if (!this.connected || t < this.applied) return;
			this.applied = t, this.failing = !0;
			let n = Ht(e);
			if (typeof n == "string" && Vt.includes(n)) this.last = void 0, this.goodAt = void 0, this.show({ kind: "not_running" });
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
}, Wt = {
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
						alone: "One zone has enough points and calls the boiler by itself",
						together: "The open zones have enough points together",
						lasting: "The call lasts until the zones in it have had enough",
						nothing: "No zone that can call needs heat",
						below_limit: "Zones need heat, but have fewer than 100 points together",
						too_short: "Zones need enough heat, but not for long enough yet",
						resting: "The call goes on, but the relays of its zones are off for now: no heat until one is on again",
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
				points: { name: "Points (the boiler starts at 100)" },
				vt_power_threshold: { name: "Power threshold from Versatile Thermostat (W)" },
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
						percent: "By VT's per cent",
						not_chosen: "Not chosen"
					}
				},
				role: {
					name: "In the boiler call",
					state: {
						calls: "Calls the boiler until it has had enough",
						adds: "Counts together with the other zones",
						held_open: "Its valve is open, but not at its request: does not count",
						no_power: "Needs heat, but the power threshold or its own power is missing in VT: does not start the boiler by itself",
						closed: "Needs heat, but its valve is closed",
						opening_unknown: "Needs heat; not known whether its valve is open",
						warm: "Warm enough, does not call",
						quiet: "Needs no heat",
						unsure: "Its thermometer is silent: the zone does not count until it reports again",
						no_percent: "Set to per cent, but its thermostat gives none: does not call",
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
				points: { name: "The zone's points" },
				own_limit: { name: "Own limit" },
				to_end: { name: "Left until it has had enough" },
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
}, Gt = /*#__PURE__*/ JSON.parse("{\"vt_missing\":{\"title\":\"Versatile Thermostat not found\",\"description\":\"The plugin works with Versatile Thermostat's zones and central boiler, and Versatile Thermostat is not loaded. Install or enable version {required} or newer; the plugin waits for it.\"},\"control_unsupported\":{\"title\":\"Versatile Thermostat does not follow the plugin\",\"description\":\"The plugin needs Versatile Thermostat {required} or newer; you have {version}. An older one cannot ask the plugin about the boiler, or does not let it read the zones, so Versatile Thermostat's own thresholds decide. Update Versatile Thermostat and restart Home Assistant: the plugin then decides about the boiler at once. If yours is already {required} or newer, it refused the plugin: see the log.\"},\"control_taken\":{\"title\":\"Another plugin already decides about the boiler\",\"description\":\"Versatile Thermostat lets one plugin decide, and {decider} is registered. Keep one of them, then restart this plugin.\"},\"boiler_left_on\":{\"title\":\"The boiler may be left on\",\"description\":\"Versatile Thermostat's central boiler was turned off while the boiler was on. Nothing switches the boiler off now: turn it off by hand. This message goes when the central boiler is turned on again in Versatile Thermostat, or when Home Assistant restarts.\"},\"boiler_not_configured\":{\"title\":\"Versatile Thermostat's central boiler does not work with the plugin\",\"description\":\"Versatile Thermostat does not ask the plugin, or cannot switch the boiler. Check in Versatile Thermostat that its central boiler has both commands, on and off, and that none of its central boiler's entities is disabled. Then reload Versatile Thermostat.\"},\"thresholds_zero\":{\"title\":\"Versatile Thermostat's thresholds are both off\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Set the number of active devices\",\"description\":\"Both thresholds of Versatile Thermostat's central boiler are off. While the plugin does not work there is no heat at all, also after you disable or remove the plugin.\\n\\nConfirm, and the number of active devices is set to one: while the plugin does not work, Versatile Thermostat may then start the boiler when a zone is heating. You can also set a threshold in Versatile Thermostat yourself.\"}},\"error\":{\"thresholds_not_known\":\"Versatile Thermostat's thresholds cannot be read now. Try again when it is running.\",\"thresholds_not_found\":\"The number of active devices of Versatile Thermostat's central boiler was not found, or it is disabled. Set a threshold in Versatile Thermostat yourself.\",\"thresholds_not_taken\":\"Versatile Thermostat did not take the new value. Try again, or set a threshold in Versatile Thermostat yourself.\"}}},\"no_zones\":{\"title\":\"Versatile Thermostat's central boiler counts no zone\",\"description\":\"No thermostat is ticked for Versatile Thermostat's central boiler, so the plugin never asks for heat. Tick the zones that heat from the boiler in each thermostat's settings in Versatile Thermostat.\"},\"safety_delay_missing\":{\"title\":\"Versatile Thermostat has no safety delay\",\"description\":\"The plugin does not know when to stop trusting the temperature of these zones: {zones}. Enter “Safety delay” in Versatile Thermostat's advanced settings (central, or the zone's own). Until then the plugin uses {minutes} minutes.\"},\"way_missing\":{\"title\":\"Choose how these zones call the boiler\",\"description\":\"No way of calling is chosen for: {zones}. Until you choose it, these zones do not call the boiler and may get cold. In the plugin's settings, on the page “Zones”, choose “Way of calling” for each of them. By temperature fits every thermostat.\"},\"power_threshold_missing\":{\"title\":\"Versatile Thermostat's power threshold is off\",\"description\":\"These zones call by per cent: {zones}. Without a power threshold in Versatile Thermostat's central boiler they do not start the boiler. Set its entity “Power activation threshold”, give a zone that may call alone a per cent of its own, or let it call by temperature. If the threshold is set, check that this entity is not disabled.\"},\"power_threshold_high\":{\"title\":\"Versatile Thermostat's power threshold is out of reach\",\"description\":\"The zones that call by per cent have {power} W together: {zones}. The power threshold in Versatile Thermostat is {threshold} W, so they never start the boiler. Lower it (its entity “Power activation threshold”; look at its unit too), give a zone that may call alone a per cent of its own, or let it call by temperature.\"},\"power_needed\":{\"title\":\"Zones without a power do not start the boiler\",\"description\":\"These zones call by per cent and have no power in Versatile Thermostat, or only its default value: {zones}. They get no points, so they do not start the boiler. Enter “Device power” in the settings of each of these thermostats in Versatile Thermostat (one kilowatt in watts), or give a zone that may call alone a per cent of its own.\"},\"power_missing\":{\"title\":\"The power of some zones is not given\",\"description\":\"These zones have no power in Versatile Thermostat, or only its default value: {zones}. A zone that calls by temperature then counts as a middle one: a big one calls the boiler too late, a small one too soon. By per cent such a zone adds no points to those of the others. Enter “Device power” in the settings of each of these thermostats in Versatile Thermostat; one kilowatt has to be entered in watts.\"},\"no_valve_time\":{\"title\":\"The boiler may start before the valves are open\",\"description\":\"“Activation delay” of the central boiler in Versatile Thermostat is zero or not given. The pump may then push against closed valves. Set it to the time your slowest valve needs to open. The plugin has no delay of its own, it relies on this one. Give every thermostat with a relay a cycle of 30 minutes, radiators too: with a short one the boiler can switch on and off in every cycle. Ignore this repair only if you have no relays and your valves open at once.\"},\"opening_unknown\":{\"title\":\"No zone says whether its valve is open\",\"description\":\"The boiler starts only when at least one valve is known to be open, so that the pump does not push against closed valves. Now the boiler is not called and the home may get cold. Check the valves, relays and heads, then reload Versatile Thermostat.\"},\"all_silent\":{\"title\":\"No thermometer reports any more\",\"description\":\"No zone in use has a fresh temperature, so the boiler is not called and the home may get cold. Check the thermometers, their batteries and their connection.\"},\"settings_replaced\":{\"title\":\"Some settings could not be used\",\"description\":\"Some stored settings could not be used and are back at their defaults: {settings}. Open the plugin's options: the menu names the parts concerned; “Save and finish” stores the defaults and this repair goes.\"},\"zone_unlinked\":{\"title\":\"Zone {zone} cannot be reached\",\"description\":\"The plugin cannot read zone {zone} through Versatile Thermostat. Reload Versatile Thermostat; if the thermostat's own entry shows an error, fix it there. Meanwhile the zone asks for nothing.\"},\"zone_not_ready\":{\"title\":\"Zone {zone} is not ready\",\"description\":\"Versatile Thermostat has not reported zone {zone} ready for a long time — often a device of the zone that is unavailable. Check the thermostat's devices. Meanwhile the zone asks for nothing.\"},\"zone_stale\":{\"title\":\"Zone {zone}: its data are too old or unknown\",\"description\":\"The temperature of zone {zone} has not been reported for too long, or its mode is not known. Check its temperature sensor and the thermostat's state in Versatile Thermostat, and that Versatile Thermostat's safety delay is not shorter than the gaps between readings. While this lasts the zone does not count: it calls the boiler neither alone nor with others.\"},\"zone_safety\":{\"title\":\"Zone {zone} is in Versatile Thermostat's safety mode\",\"description\":\"Versatile Thermostat does not trust the data of zone {zone} and keeps it in its safety mode. The plugin does the same: the zone asks for nothing until Versatile Thermostat leaves its safety mode.\"},\"zone_no_percent\":{\"title\":\"Zone {zone} cannot call the boiler by per cent\",\"description\":\"Zone {zone} is set to call by Versatile Thermostat's per cent, but its thermostat gives none. Until you change it, the zone does not call the boiler and may get cold. In the plugin's settings, on the page “Zones”, choose “Way of calling” by temperature for it.\"},\"zone_cold\":{\"title\":\"Zone {zone} is far below its setpoint and gets no heat\",\"description\":\"For an hour the boiler has not run while this zone's valve was open. Possible causes: the zone may not call it alone, its own limit or per cent is too high, by per cent it does not reach Versatile Thermostat's power threshold by itself, or its valve does not open or shuts before “Activation delay” in Versatile Thermostat is over. Check the zone's settings in the plugin and its valve. The plugin does not protect it from frost.\"},\"zone_rogue\":{\"title\":\"Zone {zone} keeps asking for heat\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Zone {zone} keeps asking for heat\",\"description\":\"Zone {zone} has been at full demand {share} % of its running time over {hours} hours: it keeps asking for more heat than it gets. Possible causes: a setpoint too high for the zone, an emitter too small, a valve that does not open (stuck shut, a failed actuator), a sensor in a cold or draughty spot. Nothing changes in the decision. Once you have fixed the cause, confirm: the plugin counts the zone's time again from zero.\"}},\"abort\":{\"entry_missing\":\"The plugin's configuration is not loaded; try again once it is.\",\"zone_gone\":\"This zone is no longer counted: nothing to reset.\"}}},\"zone_never_open\":{\"title\":\"Zone {zone} asks for heat, but its valve or relay does not work long enough\",\"description\":\"Zone {zone} has asked for heat for a long time, but its valve is open or its relay on too briefly for the boiler to heat it. With a relay, for a radiator as for a floor, set the zone's cycle in Versatile Thermostat to 30 minutes: the relay must stay on for longer than “Activation delay” there. With a valve, check its opening threshold in Versatile Thermostat.\"},\"zone_no_rule\":{\"title\":\"Zone {zone} can never call the boiler\",\"description\":\"Zone {zone} is on, but Versatile Thermostat gives no request for heat from it, so the plugin cannot tell when its valve is needed. Check the thermostat and its devices in Versatile Thermostat.\"}}"), Kt = {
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
						alone: "Jedna strefa ma dość punktów i sama woła kocioł",
						together: "Otwarte strefy mają razem dość punktów",
						lasting: "Wezwanie trwa, aż strefy, które w nim są, będą miały dość",
						nothing: "Żadna strefa, która może wołać, nie potrzebuje ciepła",
						below_limit: "Strefy potrzebują ciepła, ale mają razem mniej niż 100 punktów",
						too_short: "Strefy potrzebują dość ciepła, ale jeszcze za krótko",
						resting: "Wezwanie trwa, ale przekaźniki jego stref są teraz wyłączone: nie grzać, aż któryś się włączy",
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
				points: { name: "Punkty (kocioł rusza od 100)" },
				vt_power_threshold: { name: "Próg mocy z Versatile Thermostat (W)" },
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
						percent: "według procentów z VT",
						not_chosen: "Nie wybrano"
					}
				},
				role: {
					name: "Udział w wezwaniu kotła",
					state: {
						calls: "Woła kocioł, aż będzie miała dość",
						adds: "Liczy się razem z innymi strefami",
						held_open: "Jej zawór jest otwarty, ale nie na jej prośbę: nie liczy się",
						no_power: "Potrzebuje ciepła, ale brakuje progu mocy lub jej mocy w VT: sama nie uruchomi kotła",
						closed: "Potrzebuje ciepła, ale jej zawór jest zamknięty",
						opening_unknown: "Potrzebuje ciepła; nie wiadomo, czy jej zawór jest otwarty",
						warm: "Dość ciepło, nie woła",
						quiet: "Nie potrzebuje ciepła",
						unsure: "Jej termometr milczy: strefa się nie liczy, aż znowu się odezwie",
						no_percent: "Ustawiona na procenty, ale jej termostat ich nie podaje: nie woła",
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
				points: { name: "Punkty strefy" },
				own_limit: { name: "Własny próg" },
				to_end: { name: "Ile zostało, aż będzie miała dość" },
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
}, qt = /*#__PURE__*/ JSON.parse("{\"vt_missing\":{\"title\":\"Nie znaleziono Versatile Thermostat\",\"description\":\"Wtyczka pracuje ze strefami i kotłem centralnym Versatile Thermostat, a Versatile Thermostat nie jest załadowany. Zainstaluj lub włącz wersję {required} lub nowszą; wtyczka na niego czeka.\"},\"control_unsupported\":{\"title\":\"Versatile Thermostat nie słucha wtyczki\",\"description\":\"Wtyczka potrzebuje Versatile Thermostat {required} lub nowszego; masz {version}. Starszy nie umie zapytać wtyczki o kocioł albo nie pozwala jej odczytać stref, więc decydują własne progi Versatile Thermostat. Zaktualizuj Versatile Thermostat i uruchom ponownie Home Assistant: wtyczka od razu zacznie decydować o kotle. Jeśli masz już {required} lub nowszy, odrzucił on wtyczkę: zobacz dziennik.\"},\"control_taken\":{\"title\":\"O kotle decyduje już inna wtyczka\",\"description\":\"Versatile Thermostat pozwala decydować jednej wtyczce, a zarejestrowana jest {decider}. Zostaw jedną z nich, potem uruchom tę wtyczkę ponownie.\"},\"boiler_left_on\":{\"title\":\"Kocioł mógł zostać włączony\",\"description\":\"Kocioł centralny w Versatile Thermostat został wyłączony, gdy kocioł pracował. Teraz nic go nie wyłączy: wyłącz go ręcznie. Ta wiadomość zniknie, gdy kocioł centralny w Versatile Thermostat znów zostanie włączony albo gdy Home Assistant się zrestartuje.\"},\"boiler_not_configured\":{\"title\":\"Kocioł centralny Versatile Thermostat nie współpracuje z wtyczką\",\"description\":\"Versatile Thermostat nie pyta wtyczki albo nie może przełączać kotła. Sprawdź w Versatile Thermostat, czy jego kocioł centralny ma obie komendy, włączenia i wyłączenia, i czy żadna z encji kotła centralnego nie jest wyłączona. Potem przeładuj Versatile Thermostat.\"},\"thresholds_zero\":{\"title\":\"Oba progi Versatile Thermostat są wyłączone\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Ustaw liczbę aktywnych urządzeń\",\"description\":\"Oba progi kotła centralnego Versatile Thermostat są wyłączone. Gdy wtyczka nie działa, nie ma żadnego ogrzewania, także po jej wyłączeniu lub usunięciu.\\n\\nPo potwierdzeniu liczba aktywnych urządzeń zostanie ustawiona na jeden: gdy wtyczka nie działa, Versatile Thermostat może wtedy uruchomić kocioł, gdy jakaś strefa grzeje. Możesz też samodzielnie ustawić próg w Versatile Thermostat.\"}},\"error\":{\"thresholds_not_known\":\"Progów Versatile Thermostat nie da się teraz odczytać. Spróbuj ponownie, gdy będzie działał.\",\"thresholds_not_found\":\"Nie znaleziono liczby aktywnych urządzeń kotła centralnego Versatile Thermostat albo jest wyłączona. Ustaw próg w Versatile Thermostat samodzielnie.\",\"thresholds_not_taken\":\"Versatile Thermostat nie przyjął nowej wartości. Spróbuj ponownie albo ustaw próg w Versatile Thermostat samodzielnie.\"}}},\"no_zones\":{\"title\":\"Kocioł centralny Versatile Thermostat nie liczy żadnej strefy\",\"description\":\"Żaden termostat nie jest zaznaczony dla kotła centralnego Versatile Thermostat, więc wtyczka nigdy nie prosi o ciepło. Zaznacz kocioł centralny w ustawieniach każdego termostatu strefy grzanej z kotła w Versatile Thermostat.\"},\"safety_delay_missing\":{\"title\":\"Versatile Thermostat nie ma zwłoki trybu bezpiecznego\",\"description\":\"Wtyczka nie wie, po jakim czasie nie ufać temperaturze tych stref: {zones}. Wpisz „Zwłoka trybu bezpiecznego” w ustawieniach zaawansowanych Versatile Thermostat (centralnych albo strefy). Do tego czasu wtyczka przyjmuje {minutes} minut.\"},\"way_missing\":{\"title\":\"Wybierz, jak te strefy mają wołać kocioł\",\"description\":\"Nie wybrano mechanizmu dla: {zones}. Dopóki go nie wybierzesz, te strefy nie wołają kotła i mogą wystygnąć. W ustawieniach wtyczki, na stronie „Strefy”, wybierz „Mechanizm” dla każdej z nich. Mechanizm według temperatury pasuje do każdego termostatu.\"},\"power_threshold_missing\":{\"title\":\"Próg mocy w Versatile Thermostat jest wyłączony\",\"description\":\"Te strefy wołają według procentów: {zones}. Bez progu mocy w kotle centralnym Versatile Thermostat nie uruchomią kotła. Ustaw jego encję „Power activation threshold”, podaj własny procent strefie, która może wołać sama, albo wybierz dla niej wołanie według temperatury. Jeśli próg jest ustawiony, sprawdź, czy ta encja nie jest wyłączona.\"},\"power_threshold_high\":{\"title\":\"Próg mocy w Versatile Thermostat jest nieosiągalny\",\"description\":\"Strefy, które wołają według procentów, mają razem {power} W: {zones}. Próg mocy w Versatile Thermostat wynosi {threshold} W, więc nigdy nie uruchomią kotła. Zmniejsz go (jego encja „Power activation threshold”; sprawdź też jej jednostkę), podaj własny procent strefie, która może wołać sama, albo wybierz dla niej wołanie według temperatury.\"},\"power_needed\":{\"title\":\"Strefy bez podanej mocy nie uruchomią kotła\",\"description\":\"Te strefy wołają według procentów, a w Versatile Thermostat nie mają podanej mocy albo mają tylko wartość domyślną: {zones}. Nie dostają punktów, więc nie uruchomią kotła. Wpisz „Moc urządzenia” w ustawieniach każdego z tych termostatów w Versatile Thermostat (jeden kilowat w watach) albo podaj własny procent strefie, która może wołać sama.\"},\"power_missing\":{\"title\":\"Nie podano mocy niektórych stref\",\"description\":\"Te strefy nie mają w Versatile Thermostat podanej mocy albo mają tylko wartość domyślną: {zones}. Strefa, która woła według temperatury, liczy się wtedy jak średnia: duża zawoła kocioł za późno, mała za wcześnie. Według procentów taka strefa nie dokłada innym punktów. Wpisz „Moc urządzenia” w ustawieniach każdego z tych termostatów w Versatile Thermostat; jeden kilowat wpisz w watach.\"},\"no_valve_time\":{\"title\":\"Kocioł może ruszyć, zanim zawory się otworzą\",\"description\":\"„Opóźnienie załączenia” kotła centralnego w Versatile Thermostat wynosi zero albo go nie podano. Pompa może wtedy tłoczyć wodę na zamknięte zawory. Ustaw tam czas, którego najwolniejszy zawór potrzebuje, żeby się otworzyć. Wtyczka nie ma własnego opóźnienia, polega na tym jednym. Każdemu termostatowi z przekaźnikiem, także przy grzejnikach, ustaw cykl 30 minut: przy krótkim kocioł może się włączać i wyłączać w każdym cyklu. Zignoruj tę naprawę tylko wtedy, gdy nie masz przekaźników, a zawory otwierają się od razu.\"},\"opening_unknown\":{\"title\":\"Żadna strefa nie mówi, czy jej zawór jest otwarty\",\"description\":\"Kocioł rusza tylko wtedy, gdy wiadomo, że choć jeden zawór jest otwarty, żeby pompa nie tłoczyła wody na zamknięte zawory. Teraz kocioł nie jest wołany i dom może wystygnąć. Sprawdź zawory, przekaźniki i głowice, a potem przeładuj Versatile Thermostat.\"},\"all_silent\":{\"title\":\"Żaden termometr się nie odzywa\",\"description\":\"Żadna działająca strefa nie ma świeżej temperatury, więc kocioł nie jest wołany i dom może wystygnąć. Sprawdź termometry, ich baterie i łączność.\"},\"settings_replaced\":{\"title\":\"Części ustawień nie dało się użyć\",\"description\":\"Części zapisanych ustawień nie dało się użyć i wróciły do domyślnych: {settings}. Otwórz opcje wtyczki: menu wskazuje, których części to dotyczy; „Zapisz i zakończ” zapisuje wartości domyślne i ta naprawa znika.\"},\"zone_unlinked\":{\"title\":\"Nie można dotrzeć do strefy {zone}\",\"description\":\"Wtyczka nie może odczytać strefy {zone} przez Versatile Thermostat. Przeładuj Versatile Thermostat; jeśli wpis samego termostatu pokazuje błąd, napraw go tam. Do tego czasu strefa o nic nie prosi.\"},\"zone_not_ready\":{\"title\":\"Strefa {zone} nie jest gotowa\",\"description\":\"Versatile Thermostat od dawna nie zgłosił gotowości strefy {zone} — często to niedostępne urządzenie strefy. Sprawdź urządzenia termostatu. Do tego czasu strefa o nic nie prosi.\"},\"zone_stale\":{\"title\":\"Strefa {zone}: jej dane są za stare albo nieznane\",\"description\":\"Temperatura strefy {zone} nie była zgłaszana zbyt długo albo jej tryb jest nieznany. Sprawdź jej czujnik temperatury i stan termostatu w Versatile Thermostat oraz czy zwłoka trybu bezpiecznego w Versatile Thermostat nie jest krótsza niż przerwy między odczytami. Dopóki to trwa, strefa się nie liczy: nie woła kotła ani sama, ani z innymi.\"},\"zone_safety\":{\"title\":\"Strefa {zone} jest w trybie bezpieczeństwa Versatile Thermostat\",\"description\":\"Versatile Thermostat nie ufa danym strefy {zone} i trzyma ją w trybie bezpieczeństwa. Wtyczka robi to samo: strefa o nic nie prosi, dopóki Versatile Thermostat nie wyjdzie z trybu bezpieczeństwa.\"},\"zone_no_percent\":{\"title\":\"Strefa {zone} nie może wołać kotła według procentów\",\"description\":\"Strefa {zone} ma wołać według procentów z Versatile Thermostat, ale jej termostat ich nie podaje. Dopóki tego nie zmienisz, strefa nie woła kotła i może wystygnąć. W ustawieniach wtyczki, na stronie „Strefy”, wybierz dla niej „Mechanizm” według temperatury.\"},\"zone_cold\":{\"title\":\"Strefa {zone} jest dużo poniżej nastawy i nie dostaje ciepła\",\"description\":\"Od godziny kocioł ani razu nie pracował przy otwartym zaworze tej strefy. Możliwe przyczyny: strefa nie może wołać go sama, jej własny próg lub procent jest za wysoki, według procentów sama nie osiąga progu mocy z Versatile Thermostat albo jej zawór się nie otwiera lub zamyka się, zanim minie „Opóźnienie załączenia” w Versatile Thermostat. Sprawdź ustawienia tej strefy we wtyczce i jej zawór. Wtyczka nie chroni jej przed mrozem.\"},\"zone_rogue\":{\"title\":\"Strefa {zone} ciągle prosi o ciepło\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Strefa {zone} ciągle prosi o ciepło\",\"description\":\"Strefa {zone} miała pełne zapotrzebowanie przez {share} % swojego czasu pracy w ciągu {hours} godz.: ciągle prosi o więcej ciepła, niż dostaje. Możliwe przyczyny: nastawa za wysoka dla strefy, za mały grzejnik, zawór, który się nie otwiera (zablokowany w pozycji zamkniętej, uszkodzony siłownik), czujnik w zimnym lub przewiewnym miejscu. W decyzji nic się nie zmienia. Gdy usuniesz przyczynę, potwierdź: wtyczka zacznie liczyć czas strefy od zera.\"}},\"abort\":{\"entry_missing\":\"Konfiguracja wtyczki nie jest załadowana; spróbuj ponownie, gdy będzie.\",\"zone_gone\":\"Ta strefa nie jest już liczona: nie ma czego zerować.\"}}},\"zone_never_open\":{\"title\":\"Strefa {zone} prosi o ciepło, ale jej zawór lub przekaźnik działa za krótko\",\"description\":\"Strefa {zone} od dawna prosi o ciepło, ale jej zawór jest otwarty albo przekaźnik włączony za krótko, by kocioł ją ogrzał. Przy przekaźniku, do grzejnika tak samo jak do podłogówki, ustaw strefie w Versatile Thermostat cykl 30 minut: przekaźnik musi być włączony dłużej, niż wynosi tam „Opóźnienie załączenia”. Przy zaworze sprawdź jego próg otwarcia w Versatile Thermostat.\"},\"zone_no_rule\":{\"title\":\"Strefa {zone} nigdy nie zawoła kotła\",\"description\":\"Strefa {zone} jest włączona, ale Versatile Thermostat nie podaje jej prośby o ciepło, więc wtyczka nie wie, kiedy jej zawór jest potrzebny. Sprawdź termostat i jego urządzenia w Versatile Thermostat.\"}}"), Jt = /*#__PURE__*/ JSON.parse("{\"loading\":\"Loading…\",\"not_running\":\"The plugin is not running\",\"unreadable\":\"Cannot be read now; trying again\",\"problem_unknown\":\"A problem this page does not know\",\"repair_unknown\":\"A problem is reported; see Repairs\",\"points\":{\"one\":\"point\",\"few\":\"points\",\"many\":\"points\",\"other\":\"points\"},\"points_short\":{\"one\":\"pt\",\"few\":\"pts\",\"many\":\"pts\",\"other\":\"pts\"},\"house\":{\"title\":\"Zone Boiler Demand: what the zones ask\",\"head\":{\"heat\":\"Heat needed\",\"no_heat\":\"No heat needed\",\"not_called\":\"The boiler is not called\",\"defer\":\"No answer now\"},\"why\":{\"all_off\":\"All zones are off\",\"none_readable_asks\":\"No zone that can be read asks for heat\",\"no_zone\":\"No zone to ask. Tick the zones that heat from the boiler in Versatile Thermostat\",\"last_failed\":\"The last answer; the newest check failed\",\"last_blind\":\"The last answer; Versatile Thermostat cannot be read now\",\"defer_failed\":\"The check failed\",\"defer_blind\":\"Versatile Thermostat cannot be read\",\"defer_bad_params\":\"The settings cannot be used\",\"defer_no_clock\":\"The clock cannot be used\",\"defer_other\":\"The plugin waits until it can judge again\",\"unknown\":\"The reason is not known to this page\",\"not_alone\":\"Only one zone needs heat, and it may not call the boiler alone\"},\"control\":{\"active\":\"Versatile Thermostat follows this plugin. It decides by its own thresholds only while the plugin does not answer\",\"waiting\":\"Versatile Thermostat is not asking this plugin now\",\"unsupported\":\"This answer is not used: Versatile Thermostat's thresholds decide. Update Versatile Thermostat, or see Repairs\",\"taken\":\"This answer is not used: another plugin decides\",\"not_configured\":\"This answer is not used: the central boiler is not set up in Versatile Thermostat\",\"unknown\":\"This page does not know how Versatile Thermostat treats this answer\"},\"boiler\":{\"on\":\"The boiler is on\",\"off\":\"The boiler is off\",\"unknown\":\"The boiler's state is not known\",\"not_ready\":\"Versatile Thermostat says the boiler is not ready\",\"starts_in\":\"Starts in up to {n} s\"},\"vt_limits\":{\"head\":\"Versatile Thermostat's own thresholds decide now\",\"devices\":\"active devices {count}, threshold {n}\",\"power\":\"power {p}, threshold {m}\"},\"vt_callers\":{\"heating\":\"Heating now: {names}\",\"none\":\"No thermostat is heating now\"},\"zones\":{\"counted\":\"Zones that count: {n} of {m}\",\"closed\":\"Need heat, but are closed\",\"opening_unknown\":\"Need heat, but it is not known whether they are open\",\"unreadable\":\"Cannot be read\",\"not_checked\":\"Zones not checked now\",\"held_open\":\"Not counted: their valve is open, but the zone does not ask for it\",\"silent\":\"Their thermometer is silent: they do not count\",\"no_way\":\"Way of calling not chosen\",\"no_percent\":\"Set to per cent, but their thermostat gives none: they do not call\",\"no_power\":\"They have no points: the power threshold or their power is missing in Versatile Thermostat\",\"not_alone\":\"May not call the boiler alone\"},\"more\":\"More on the page “Overview”\",\"limits\":{\"sum\":\"The points of the open zones add up.\",\"power\":\"For the zones by per cent, {n} points are {power}: Versatile Thermostat's power threshold.\",\"capped\":\"A zone that may not call alone now has at most as many points as the others together.\",\"taken_back\":\"The boiler has not started yet: the call is taken back at once when the need goes.\"},\"end\":{\"temperature\":\"{zone}: until it is {left} warmer\",\"percent\":\"{zone}: until its request falls by {left}\",\"unknown\":\"{zone}: not known now\",\"others\":\"{zone}: while other zones are heated, then by its setting\",\"along\":\"{zone}: only heated along, the call does not wait for it\"}},\"zone\":{\"title\":\"Zone Boiler Demand: does this zone ask for heat?\",\"failed\":\"Not known now: the last check failed\",\"unknown\":\"Not known now\",\"off\":\"No: the zone is off\",\"window_open\":\"No: its window is open\",\"skipped\":\"No: the zone is off or its window is open\",\"role_unknown\":\"This page does not know how this zone counts\",\"others\":\"No: Versatile Thermostat's central boiler does not count this thermostat. Tick it there if it heats from the boiler\",\"neither\":\"Not known yet\",\"note\":\"The plugin does not decide about the boiler now; see the Overview\",\"cooling\":\"No: the zone is cooling\",\"lack\":\"By temperature: {lack} below its setpoint\",\"above\":\"By temperature: {over} above its setpoint\",\"at\":\"By temperature: at its setpoint\",\"request\":\"By per cent: asks for {demand}\",\"request_power\":\"By per cent: asks for {demand} of {power}\",\"part\":\"Gives {points}; the boiler starts from\xA0{n}\",\"held\":\"Has at most as many points as the other zones together\",\"held_under\":\"Under {limit} it has at most as many points as the other zones together\",\"alone_k\":\"Starts the boiler by itself from {limit} below its setpoint\",\"alone_pct\":\"Starts the boiler by itself from a request of {limit}\",\"alone_never\":\"Never reaches Versatile Thermostat's power threshold alone, only helps the others\",\"not_alone\":\"May not call the boiler alone (set in the plugin)\",\"until_k\":\"The call goes on until it is {left} warmer\",\"until_pct\":\"The call goes on until its request falls by {left}\",\"until_others\":\"The call goes on while other zones are heated, then by its setting\"},\"tile\":{\"title\":\"Zones\",\"none\":\"No Versatile Thermostat thermostat found\",\"thermostats\":{\"one\":\"{count} thermostat\",\"few\":\"{count} thermostats\",\"many\":\"{count} thermostats\",\"other\":\"{count} thermostats\"},\"head\":\"{total}, heating: {heating}\",\"state\":{\"full\":\"Needs heat and counts\",\"none\":\"Does not count now\",\"unknown\":\"Not known\",\"heating\":\"Heating\",\"idle\":\"Not heating\",\"off\":\"Off\",\"unavailable\":\"Unavailable\"},\"count_item\":\"{label}: {n}\",\"bar\":\"Thermostats by state: {parts}\",\"not_running\":\"The plugin is not running, Versatile Thermostat decides. The counts are from Home Assistant\",\"unreadable\":\"The plugin's answer cannot be read now; the counts are from Home Assistant\",\"defer\":\"The plugin gives no answer now, Versatile Thermostat decides. The counts are from Home Assistant\",\"not_used\":\"The boiler does not follow the plugin now; the plugin's other tile says why\",\"alerts\":\"Alerts\",\"alert_open\":\"Open this thermostat\",\"alert\":{\"safety_detected\":\"safety mode\",\"heating_failure\":\"heating failure\",\"cooling_failure\":\"cooling failure\",\"underlying_unavailable\":\"equipment unavailable\",\"overpowering_detected\":\"too much power drawn\",\"not_ready\":\"thermostat not ready\",\"inhibition\":\"control withdrawn by a plugin\"}},\"zones\":{\"note\":{\"waiting\":\"Versatile Thermostat has not asked the plugin yet, so its answer does not count yet\"}},\"tab\":{\"title\":\"Zone Boiler Demand\",\"overview\":\"Overview\",\"settings\":\"Settings\"},\"overview\":{\"now\":\"Now\",\"votes\":\"How near the boiler is to starting\",\"day\":\"The last hours\",\"zones\":\"Zones\",\"repairs\":\"Problems the plugin reports\",\"no_zones\":\"No zone to show\",\"gauge\":{\"start\":\"the boiler starts from {n}\",\"aria\":\"Now {value}: {why}\",\"aria_unknown\":\"How many points the zones have is not known now.\",\"none\":\"Nothing to show now.\",\"ran\":\"the call goes on, zones: {n}\"},\"zone\":{\"asks\":\"Needs heat?\",\"temperature\":\"Temperature\",\"setpoint\":\"set to {setpoint}\",\"missing\":\"{lack} missing\",\"reached\":\"nothing missing\",\"unknown\":\"not known\"}},\"chart\":{\"empty\":\"The chart fills with time: nothing has been recorded yet.\",\"unreadable\":\"The record of the last 24 hours cannot be read now; trying again.\",\"no_record\":\"No record to show.\",\"failed\":\"The record could not be refreshed; this is how it was at {time}.\",\"now\":\"now\",\"hint\":\"Tap the chart to read a moment in words, or focus it and use the arrow keys.\",\"range\":\"Hours to show\",\"since\":\"The record begins: {time}.\",\"slider\":\"Chart of the last hours\",\"votes_title\":\"Points of the open zones together\",\"votes_aria\":\"The points of the open zones together over the last hours. The boiler starts from {n}. The rows below say what each zone and the boiler's call did.\",\"votes_aria_compact\":\"The points of the open zones together over the last hours. The boiler starts from {n}.\",\"limit_label\":\"the boiler starts from {n}\",\"zones_title\":\"Zones\",\"call_row\":\"Boiler call (the plugin's call, not the flame)\",\"legend\":{\"title\":\"Legend\",\"votes\":\"Points together\",\"limit_on\":\"From here the boiler starts\",\"full\":\"Needs heat and counts\",\"uncounted\":\"Needs heat, does not count\",\"none\":\"Needs none\",\"nodata\":\"No data\",\"vt\":\"Versatile Thermostat or another plugin decided\"},\"state\":{\"none\":\"needs none\",\"full\":\"needs heat and counts\",\"full_uncounted\":\"needs heat, does not count\",\"unknown\":\"no data\",\"nodata\":\"no data\"},\"call\":{\"heat\":\"the plugin calls the boiler\",\"idle\":\"the plugin does not call the boiler\",\"vt\":\"Versatile Thermostat or another plugin decided\",\"nodata\":\"no data\"},\"duration\":{\"less\":\"under a minute\",\"minutes\":\"{m} min\",\"hours\":\"{h} h\",\"both\":\"{h} h {m} min\"},\"readout\":{\"title\":\"The chosen moment: {time}\",\"note\":\"In brackets: from when to when it was so.\",\"votes_label\":\"Points together\",\"votes\":\"{votes}; the boiler starts from {on} ({range})\",\"zone\":\"{state} ({range})\",\"call_label\":\"Boiler call\",\"call\":\"{state} ({range})\",\"unknown\":\"no data ({range})\"}},\"cards\":{\"boiler\":{\"title\":\"Zone Boiler Demand: boiler\",\"description\":\"Whether the plugin calls the boiler and why, how near it is, and which zones count.\"},\"chart\":{\"title\":\"Zone Boiler Demand: chart\",\"description\":\"How near a start was, each zone and the call to the boiler over the last hour, 6 hours or day.\"},\"zones\":{\"title\":\"Zone Boiler Demand: zones\",\"description\":\"Each zone with the reason it gives, its temperature and its setpoint.\",\"none_on\":\"No zone is on\"},\"form\":{\"title\":\"Title\",\"title_help\":\"Leave it empty to use the card's own title.\",\"hours\":\"Hours shown when the card opens\",\"hide_off\":\"Hide zones that are off\"},\"error\":{\"config\":\"The card's settings cannot be used.\",\"title\":\"The title must be text.\",\"hours\":\"Hours must be 1, 6 or 24.\",\"hide_off\":\"“Hide zones that are off” must be on or off.\"}},\"settings\":{\"unauthorized\":\"Only administrators can change these settings.\",\"unreadable\":\"The settings cannot be read now.\",\"retry\":\"Try again\",\"save\":\"Save\",\"saving\":\"Saving…\",\"undo\":\"Undo\",\"unsaved\":\"Unsaved changes are lost when you leave this page.\",\"saved\":\"Saved.\",\"page_refused\":\"Nothing was saved. Fix the marked settings and save again.\",\"page_error\":\"Nothing was saved: this page could not be saved. Try again.\",\"save_failed\":\"The settings could not be saved. Nothing was marked as saved; try again.\",\"reread_failed\":\"The settings could not be read again. What you see is as it was.\",\"not_a_number\":\"This is not a number. Write digits, with a comma or a point for the decimals.\",\"ambiguous\":\"Write this without a thousands mark: 1500, or 1.5\",\"empty\":\"Enter a value.\",\"choose\":\"choose\",\"read_only\":\"This setting cannot be changed here. Change it in the plugin's options in Home Assistant.\",\"empty_value\":\"empty\",\"on\":\"on\",\"off\":\"off\",\"changed\":\"The settings were changed elsewhere in the meantime. Nothing was saved. They have been read again, so enter your changes again.\",\"bad_page\":\"This page of settings is no longer offered. The settings have been read again.\",\"lost\":\"What you had typed and not saved:\",\"lost_item\":\"{page}: {name}: {value}\"}}"), Yt = /*#__PURE__*/ JSON.parse("{\"loading\":\"Ładowanie…\",\"not_running\":\"Wtyczka nie działa\",\"unreadable\":\"Nie da się teraz odczytać; próbuję dalej\",\"problem_unknown\":\"Problem, którego ta strona nie zna\",\"repair_unknown\":\"Zgłoszono problem; zajrzyj do Napraw\",\"points\":{\"one\":\"punkt\",\"few\":\"punkty\",\"many\":\"punktów\",\"other\":\"punktu\"},\"points_short\":{\"one\":\"pkt\",\"few\":\"pkt\",\"many\":\"pkt\",\"other\":\"pkt\"},\"house\":{\"title\":\"Zone Boiler Demand: o co proszą strefy\",\"head\":{\"heat\":\"Ciepło potrzebne\",\"no_heat\":\"Ciepło niepotrzebne\",\"not_called\":\"Kocioł nie jest wzywany\",\"defer\":\"Teraz brak odpowiedzi\"},\"why\":{\"all_off\":\"Wszystkie strefy są wyłączone\",\"none_readable_asks\":\"Żadna ze stref, które da się odczytać, nie prosi o ciepło\",\"no_zone\":\"Nie ma stref, które mogłyby prosić. Zaznacz w Versatile Thermostat strefy ogrzewane z kotła\",\"last_failed\":\"To ostatnia odpowiedź; najnowsze sprawdzenie się nie udało\",\"last_blind\":\"To ostatnia odpowiedź; nie da się teraz odczytać Versatile Thermostat\",\"defer_failed\":\"Sprawdzenie się nie udało\",\"defer_blind\":\"Nie da się odczytać Versatile Thermostat\",\"defer_bad_params\":\"Ustawień nie da się użyć\",\"defer_no_clock\":\"Zegara nie da się użyć\",\"defer_other\":\"Wtyczka czeka, aż znowu będzie mogła ocenić\",\"unknown\":\"Ta strona nie zna powodu\",\"not_alone\":\"Ciepła potrzebuje tylko jedna strefa, a ona nie może sama wołać kotła\"},\"control\":{\"active\":\"Versatile Thermostat słucha tej wtyczki. Sam decyduje według swoich progów tylko wtedy, gdy ona nie odpowiada\",\"waiting\":\"Versatile Thermostat nie pyta teraz tej wtyczki\",\"unsupported\":\"Ta odpowiedź nie jest używana: decydują progi Versatile Thermostat. Zaktualizuj Versatile Thermostat albo zajrzyj do Napraw\",\"taken\":\"Ta odpowiedź nie jest używana: decyduje inna wtyczka\",\"not_configured\":\"Ta odpowiedź nie jest używana: w Versatile Thermostat nie ustawiono kotła centralnego\",\"unknown\":\"Ta strona nie wie, jak Versatile Thermostat traktuje tę odpowiedź\"},\"boiler\":{\"on\":\"Kocioł jest włączony\",\"off\":\"Kocioł jest wyłączony\",\"unknown\":\"Stan kotła nieznany\",\"not_ready\":\"Versatile Thermostat zgłasza, że kocioł nie jest gotowy\",\"starts_in\":\"Ruszy najdalej za {n} s\"},\"vt_limits\":{\"head\":\"Teraz decydują progi Versatile Thermostat\",\"devices\":\"aktywne urządzenia {count}, próg {n}\",\"power\":\"moc {p}, próg {m}\"},\"vt_callers\":{\"heating\":\"Teraz grzeją: {names}\",\"none\":\"Teraz nie grzeje żaden termostat\"},\"zones\":{\"counted\":\"Strefy, które się liczą: {n} z {m}\",\"closed\":\"Potrzebują ciepła, ale są zamknięte\",\"opening_unknown\":\"Potrzebują ciepła, ale nie wiadomo, czy są otwarte\",\"unreadable\":\"Nie da się odczytać\",\"not_checked\":\"Strefy teraz niesprawdzone\",\"held_open\":\"Nie liczą się: zawór jest otwarty, ale strefa o to nie prosi\",\"silent\":\"Ich termometr milczy: nie liczą się\",\"no_way\":\"Nie wybrano mechanizmu\",\"no_percent\":\"Ustawione na procenty, ale termostat ich nie podaje: nie wołają\",\"no_power\":\"Nie mają punktów: w Versatile Thermostat brakuje progu mocy lub ich mocy\",\"not_alone\":\"Nie mogą same wołać kotła\"},\"more\":\"Więcej na stronie „Podgląd”\",\"limits\":{\"sum\":\"Punkty otwartych stref się dodają.\",\"power\":\"Dla stref według procentów {n} punktów to {power}: próg mocy z Versatile Thermostat.\",\"capped\":\"Strefa, która nie może teraz wołać sama, ma najwyżej tyle punktów, ile pozostałe razem.\",\"taken_back\":\"Kocioł jeszcze nie ruszył: gdy potrzeba minie, wezwanie od razu się cofnie.\"},\"end\":{\"temperature\":\"{zone}: aż ogrzeje się jeszcze o {left}\",\"percent\":\"{zone}: aż jej prośba spadnie jeszcze o {left}\",\"unknown\":\"{zone}: teraz nie wiadomo\",\"others\":\"{zone}: dopóki grzeją się inne strefy, potem według jej ustawienia\",\"along\":\"{zone}: tylko grzeje się przy okazji, wezwanie na nią nie czeka\"}},\"zone\":{\"title\":\"Zone Boiler Demand: czy ta strefa prosi o ciepło?\",\"failed\":\"Teraz nie wiadomo: ostatnie sprawdzenie się nie udało\",\"unknown\":\"Teraz nie wiadomo\",\"off\":\"Nie: strefa jest wyłączona\",\"window_open\":\"Nie: okno jest otwarte\",\"skipped\":\"Nie: strefa jest wyłączona albo okno jest otwarte\",\"role_unknown\":\"Ta strona nie wie, jak liczy się ta strefa\",\"others\":\"Nie: kocioł centralny w Versatile Thermostat nie liczy tego termostatu. Zaznacz go tam, jeśli grzeje z kotła\",\"neither\":\"Jeszcze nie wiadomo\",\"note\":\"Wtyczka nie decyduje teraz o kotle; zobacz stronę Podgląd\",\"cooling\":\"Nie: strefa chłodzi\",\"lack\":\"Według temperatury: brakuje {lack} do nastawy\",\"above\":\"Według temperatury: {over} powyżej nastawy\",\"at\":\"Według temperatury: ma tyle, ile ustawiono\",\"request\":\"Według procentów: prosi o {demand}\",\"request_power\":\"Według procentów: prosi o {demand} z\xA0{power}\",\"part\":\"Daje {points}; kocioł rusza od\xA0{n}\",\"held\":\"Ma najwyżej tyle punktów, ile inne strefy razem\",\"held_under\":\"Poniżej {limit} ma najwyżej tyle punktów, ile inne strefy razem\",\"alone_k\":\"Sama uruchamia kocioł, gdy brakuje jej {limit}\",\"alone_pct\":\"Sama uruchamia kocioł od prośby {limit}\",\"alone_never\":\"Sama nie osiągnie progu mocy z Versatile Thermostat, tylko pomaga innym\",\"not_alone\":\"Nie może sama wołać kotła (tak ustawiono we wtyczce)\",\"until_k\":\"Wezwanie trwa, aż ogrzeje się jeszcze o {left}\",\"until_pct\":\"Wezwanie trwa, aż jej prośba spadnie jeszcze o {left}\",\"until_others\":\"Wezwanie trwa, dopóki grzeją się inne strefy, potem według jej ustawienia\"},\"tile\":{\"title\":\"Strefy\",\"none\":\"Nie znaleziono termostatów Versatile Thermostat\",\"thermostats\":{\"one\":\"{count} termostat\",\"few\":\"{count} termostaty\",\"many\":\"{count} termostatów\",\"other\":\"{count} termostatu\"},\"head\":\"{total}, grzeją: {heating}\",\"state\":{\"full\":\"Potrzebuje ciepła i się liczy\",\"none\":\"Nie liczy się teraz\",\"unknown\":\"Nie wiadomo\",\"heating\":\"Grzeją\",\"idle\":\"Nie grzeją\",\"off\":\"Wyłączone\",\"unavailable\":\"Niedostępne\"},\"count_item\":\"{label}: {n}\",\"bar\":\"Termostaty według stanu: {parts}\",\"not_running\":\"Wtyczka nie działa, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta\",\"unreadable\":\"Nie da się teraz odczytać odpowiedzi wtyczki; liczby pochodzą z Home Assistanta\",\"defer\":\"Wtyczka nie daje teraz odpowiedzi, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta\",\"not_used\":\"Kocioł nie słucha teraz wtyczki; powód podaje jej drugi kafelek\",\"alerts\":\"Alerty\",\"alert_open\":\"Otwórz ten termostat\",\"alert\":{\"safety_detected\":\"tryb bezpieczny\",\"heating_failure\":\"awaria grzania\",\"cooling_failure\":\"awaria chłodzenia\",\"underlying_unavailable\":\"niedostępne urządzenie\",\"overpowering_detected\":\"za duży pobór mocy\",\"not_ready\":\"termostat niegotowy\",\"inhibition\":\"wtyczka wstrzymała sterowanie\"}},\"zones\":{\"note\":{\"waiting\":\"Versatile Thermostat jeszcze nie zapytał wtyczki, więc jej odpowiedź jeszcze nie działa\"}},\"tab\":{\"title\":\"Zone Boiler Demand\",\"overview\":\"Podgląd\",\"settings\":\"Ustawienia\"},\"overview\":{\"now\":\"Teraz\",\"votes\":\"Jak blisko do startu kotła\",\"day\":\"Ostatnie godziny\",\"zones\":\"Strefy\",\"repairs\":\"Problemy zgłoszone przez wtyczkę\",\"no_zones\":\"Brak stref do pokazania\",\"gauge\":{\"start\":\"kocioł rusza od {n}\",\"aria\":\"Teraz {value}: {why}\",\"aria_unknown\":\"Nie wiadomo teraz, ile punktów mają strefy.\",\"none\":\"Teraz nie ma czego pokazać.\",\"ran\":\"wezwanie trwa, stref: {n}\"},\"zone\":{\"asks\":\"Potrzebuje ciepła?\",\"temperature\":\"Temperatura\",\"setpoint\":\"nastawa {setpoint}\",\"missing\":\"brakuje {lack}\",\"reached\":\"niczego nie brakuje\",\"unknown\":\"nie wiadomo\"}},\"chart\":{\"empty\":\"Wykres wypełni się z czasem: nic jeszcze nie zapisano.\",\"unreadable\":\"Nie da się teraz odczytać zapisu z ostatnich 24 godzin; próbuję dalej.\",\"no_record\":\"Brak zapisu do pokazania.\",\"failed\":\"Nie udało się odświeżyć zapisu; to stan z {time}.\",\"now\":\"teraz\",\"hint\":\"Dotknij wykresu, żeby przeczytać wybraną chwilę, albo wejdź w niego i użyj strzałek.\",\"range\":\"Ile godzin pokazać\",\"since\":\"Początek zapisu: {time}.\",\"slider\":\"Wykres ostatnich godzin\",\"votes_title\":\"Punkty otwartych stref razem\",\"votes_aria\":\"Punkty otwartych stref razem w ostatnich godzinach. Kocioł rusza od {n}. Wiersze niżej mówią, co robiła każda strefa i wezwanie kotła.\",\"votes_aria_compact\":\"Punkty otwartych stref razem w ostatnich godzinach. Kocioł rusza od {n}.\",\"limit_label\":\"kocioł rusza od {n}\",\"zones_title\":\"Strefy\",\"call_row\":\"Wezwanie kotła (wezwanie wtyczki, nie płomień)\",\"legend\":{\"title\":\"Legenda\",\"votes\":\"Punkty razem\",\"limit_on\":\"Odtąd rusza kocioł\",\"full\":\"Potrzebuje ciepła i się liczy\",\"uncounted\":\"Potrzebuje ciepła, ale się nie liczy\",\"none\":\"Nie potrzebuje\",\"nodata\":\"Brak danych\",\"vt\":\"Decydował Versatile Thermostat lub inna wtyczka\"},\"state\":{\"none\":\"nie potrzebuje\",\"full\":\"potrzebuje ciepła i się liczy\",\"full_uncounted\":\"potrzebuje ciepła, ale się nie liczy\",\"unknown\":\"brak danych\",\"nodata\":\"brak danych\"},\"call\":{\"heat\":\"wtyczka wzywa kocioł\",\"idle\":\"wtyczka nie wzywa kotła\",\"vt\":\"decydował Versatile Thermostat lub inna wtyczka\",\"nodata\":\"brak danych\"},\"duration\":{\"less\":\"mniej niż minutę\",\"minutes\":\"{m} min\",\"hours\":\"{h} godz.\",\"both\":\"{h} godz. {m} min\"},\"readout\":{\"title\":\"Wybrana chwila: {time}\",\"note\":\"W nawiasie: od kiedy do kiedy tak było.\",\"votes_label\":\"Punkty razem\",\"votes\":\"{votes}; kocioł rusza od {on} ({range})\",\"zone\":\"{state} ({range})\",\"call_label\":\"Wezwanie kotła\",\"call\":\"{state} ({range})\",\"unknown\":\"brak danych ({range})\"}},\"cards\":{\"boiler\":{\"title\":\"Zone Boiler Demand: kocioł\",\"description\":\"Czy wtyczka wzywa kocioł i dlaczego, jak blisko do startu i które strefy się liczą.\"},\"chart\":{\"title\":\"Zone Boiler Demand: wykres\",\"description\":\"Jak blisko było do startu, każda strefa i wezwanie kotła z ostatniej godziny, 6 godzin lub doby.\"},\"zones\":{\"title\":\"Zone Boiler Demand: strefy\",\"description\":\"Każda strefa: czy i dlaczego prosi o ciepło, jej temperatura i temperatura zadana.\",\"none_on\":\"Żadna strefa nie jest włączona\"},\"form\":{\"title\":\"Tytuł\",\"title_help\":\"Zostaw puste, a karta będzie miała swój zwykły tytuł.\",\"hours\":\"Ile ostatnich godzin pokazać po otwarciu\",\"hide_off\":\"Ukryj wyłączone strefy\"},\"error\":{\"config\":\"Nie da się użyć ustawień karty.\",\"title\":\"Tytuł musi być tekstem.\",\"hours\":\"Liczba godzin musi wynosić 1, 6 albo 24.\",\"hide_off\":\"„Ukryj wyłączone strefy” musi być włączone albo wyłączone.\"}},\"settings\":{\"unauthorized\":\"Ustawienia mogą zmieniać tylko administratorzy.\",\"unreadable\":\"Nie da się teraz odczytać ustawień.\",\"retry\":\"Spróbuj jeszcze raz\",\"save\":\"Zapisz\",\"saving\":\"Zapisuję…\",\"undo\":\"Cofnij\",\"unsaved\":\"Niezapisane zmiany przepadną po wyjściu ze strony.\",\"saved\":\"Zapisano.\",\"page_refused\":\"Nic nie zapisano. Popraw zaznaczone ustawienia i zapisz jeszcze raz.\",\"page_error\":\"Nic nie zapisano: tej strony nie dało się zapisać. Spróbuj jeszcze raz.\",\"save_failed\":\"Nie udało się zapisać ustawień. Nic nie jest oznaczone jako zapisane; spróbuj jeszcze raz.\",\"reread_failed\":\"Nie udało się odczytać ustawień jeszcze raz. Widzisz je tak, jak były.\",\"not_a_number\":\"To nie jest liczba. Wpisz cyfry, ułamek po przecinku lub kropce.\",\"ambiguous\":\"Wpisz bez znaku tysięcy: 1500 albo 1,5\",\"empty\":\"Wpisz wartość.\",\"choose\":\"wybierz\",\"read_only\":\"Tego ustawienia nie można tu zmienić. Zmienisz je w opcjach wtyczki w Home Assistant.\",\"empty_value\":\"puste\",\"on\":\"włączone\",\"off\":\"wyłączone\",\"changed\":\"Ustawienia zmieniono w międzyczasie w innym miejscu. Nic nie zapisano. Odczytano je jeszcze raz, więc wpisz swoje zmiany od nowa.\",\"bad_page\":\"Ta strona ustawień nie jest już dostępna. Ustawienia odczytano jeszcze raz.\",\"lost\":\"Wpisane, a niezapisane wartości:\",\"lost_item\":\"{page}: {name}: {value}\"}}");
// src/catalogs.ts
function Xt(e, t = "") {
	let n = {};
	for (let [r, i] of Object.entries(e)) typeof i == "string" ? n[`${t}${r}`] = i : Object.assign(n, Xt(i, `${t}${r}.`));
	return n;
}
var Zt = Xt({
	entity: Wt,
	issues: Gt,
	dashboard: Jt
}), Qt = { pl: Xt({
	entity: Kt,
	issues: qt,
	dashboard: Yt
}) };
function $t(e) {
	return e.trim().toLowerCase().replace(/_/g, "-");
}
function en(e) {
	let t = $t(e), n = t.split("-")[0] ?? t;
	return [...new Set([
		t,
		n,
		"en"
	].filter((e) => e !== ""))];
}
var tn = new Map([["en", Zt], ...Object.entries(Qt)]);
function nn(e, t, n = {}) {
	for (let r of en(e)) {
		let e = tn.get(r)?.[t];
		if (e !== void 0) return e.replace(/\{(\w+)\}/g, (e, t) => {
			let r = n[t];
			return r === void 0 ? e : String(r);
		});
	}
	return t;
}
// src/shared.ts
var rn = () => "en", an = nn;
function on(e) {
	rn = () => e.language, an = (t, n, r) => e.resolve(t, n, r);
}
function P(e, t) {
	return t?.language || e || rn();
}
function F(e) {
	return (t, n) => an(e, t, n);
}
function I(e, t) {
	return e === null || !Number.isFinite(e) ? "—" : z(Math.floor(e), t, 0);
}
function sn(e, t, n, r = !1) {
	let i = `dashboard.${r ? "points_short" : "points"}.`, a = `${i}${cn(Math.floor(e), n)}`, o = t(a);
	return o === a ? t(`${i}other`) : o;
}
function L(e, t, n, r = !1) {
	let i = I(e, n);
	return e === null || !Number.isFinite(e) ? i : `${i}\u00a0${sn(e, t, n, r)}`;
}
function cn(e, t) {
	return new Intl.PluralRules(R(t)).select(e);
}
function R(e) {
	try {
		return Intl.getCanonicalLocales(e)[0] ?? "en";
	} catch (e) {
		if (e instanceof RangeError) return "en";
		throw e;
	}
}
function z(e, t, n, r = 0) {
	let i = new Intl.NumberFormat(R(t), {
		numberingSystem: "latn",
		minimumFractionDigits: r,
		maximumFractionDigits: n,
		useGrouping: !1
	}).format(e);
	return /^-0([.,]0+)?$/.test(i) ? i.slice(1) : i;
}
// src/history.ts
var ln = "vtherm_zone_boiler_demand/history", un = 3e5, dn = 6e4, fn = [
	"none",
	"full",
	"full_uncounted",
	"unknown"
];
function pn(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function mn(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function hn(e) {
	let t = mn(e);
	return t === null || t < 0 ? null : t;
}
function gn(e, t) {
	let n = mn(e);
	if (n === null) throw new j(t);
	return n;
}
function _n(e, t) {
	let n = e[t];
	if (!Array.isArray(n)) throw new j(t);
	return n;
}
function vn(e) {
	if (!pn(e) || typeof e.id != "string" || typeof e.title != "string") throw new j("zones");
	return {
		id: e.id,
		title: e.title.trim() === "" ? e.id : e.title
	};
}
function yn(e) {
	return e === "plugin" || e === "vt" ? e : "unknown";
}
function bn(e, t) {
	if (!Array.isArray(e) || e.length < 7 || !Array.isArray(e[6])) throw new j("points");
	let n = [];
	for (let r of e[6]) {
		if (!Array.isArray(r) || r.length !== 2) throw new j("points");
		let [e, i] = r;
		if (typeof e != "number" || !Number.isInteger(e) || e < 0 || e >= t) throw new j("points");
		n.push({
			zone: e,
			mark: typeof i == "string" && fn.includes(i) ? i : "unknown"
		});
	}
	return {
		at: gn(e[0], "points"),
		votes: hn(e[1]),
		call: typeof e[2] == "boolean" ? e[2] : null,
		callOn: hn(e[3]),
		decidedBy: yn(e[5]),
		changes: n
	};
}
function xn(e) {
	if (!pn(e)) throw new j("answer");
	let t = gn(e.from, "from"), n = gn(e.to, "to");
	if (!(t < n)) throw new j("from");
	let r = _n(e, "zones").map(vn), i = _n(e, "points").map((e) => bn(e, r.length));
	for (let e = 1; e < i.length; e += 1) {
		let t = i[e - 1], n = i[e];
		if (t !== void 0 && n !== void 0 && n.at < t.at) throw new j("points");
	}
	let a = [];
	for (let t of _n(e, "gaps")) {
		if (!Array.isArray(t) || t.length < 2) throw new j("gaps");
		let e = gn(t[0], "gaps"), n = gn(t[1], "gaps");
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
var Sn = class {
	constructor(e, t) {
		this.host = e, this.retryMs = t, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.giveUps = /* @__PURE__ */ new Set(), this.onVisibility = () => {
			this.connected && globalThis.document?.visibilityState === "visible" && (this.goodAt !== void 0 && Date.now() - this.goodAt < 3e5 || (this.ask(), this.host.requestUpdate()));
		}, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.ask(), un)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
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
				r = setTimeout(() => t({ code: "timeout" }), dn), this.giveUps.add(r);
			});
			n = xn(await Promise.race([e.callWS({ type: ln }), t]));
		} catch (e) {
			if (!this.connected || t < this.applied) return;
			this.applied = t;
			let n = Ht(e);
			typeof n == "string" && Vt.includes(n) ? (this.goodAt = void 0, this.show({ kind: "not_running" })) : this.shown.kind === "view" ? this.show({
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
function Cn(e, t, n) {
	let r = e.map(([e, r]) => [Math.max(e, t), Math.min(r, n)]).filter(([e, t]) => e < t).sort((e, t) => e[0] - t[0] || e[1] - t[1]), i = [];
	for (let e of r) {
		let t = i[i.length - 1];
		t !== void 0 && e[0] <= t[1] ? t[1] = Math.max(t[1], e[1]) : i.push([e[0], e[1]]);
	}
	return i;
}
function wn(e) {
	let { from: t, to: n } = e, r = Cn(e.gaps, t, n), i = /* @__PURE__ */ new Set([t, n]);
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
function Tn(e, t) {
	let n = [];
	for (let r of e) {
		let e = n[n.length - 1];
		e !== void 0 && t(e, r) ? e.to = r.to : n.push({ ...r });
	}
	return n;
}
function En(e) {
	return e.decidedBy === "vt" ? "vt" : e.decidedBy === "unknown" || e.call === null ? "nodata" : e.call ? "heat" : "idle";
}
function Dn(e) {
	let t = wn(e), n = [], r = e.zones.map(() => "unknown");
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
			decidedBy: t?.decidedBy ?? "unknown"
		}), a.push({
			from: r.from,
			to: r.to,
			kind: t === void 0 ? "nodata" : En(t)
		}), o.forEach((e, t) => {
			e.push({
				from: r.from,
				to: r.to,
				kind: s?.[t] ?? "nodata"
			});
		});
	}
	return {
		from: e.from,
		to: e.to,
		empty: e.points.length === 0,
		votes: Tn(i, (e, t) => e.gap === t.gap && e.votes === t.votes && e.callOn === t.callOn && e.decidedBy === t.decidedBy),
		zones: e.zones.map((e, t) => ({
			id: e.id,
			title: e.title,
			spans: Tn(o[t] ?? [], (e, t) => e.kind === t.kind)
		})),
		call: Tn(a, (e, t) => e.kind === t.kind)
	};
}
var On = [
	1,
	6,
	24
], kn = 900;
function An(e) {
	let t = [
		e.votes.find((e) => !e.gap && (e.votes !== null || e.decidedBy === "vt")),
		e.call.find((e) => e.kind !== "nodata"),
		...e.zones.map((e) => e.spans.find((e) => e.kind !== "nodata" && e.kind !== "unknown"))
	].flatMap((e) => e === void 0 ? [] : [e.from]);
	return t.length === 0 ? e.from : Math.min(...t);
}
function jn(e, t) {
	return e.filter((e) => e.to > t).map((e) => e.from < t ? {
		...e,
		from: t
	} : e);
}
function Mn(e, t) {
	let n = Math.min(Math.max(e.to - t * 3600, An(e)), e.to - kn), r = Math.max(e.from, n);
	return r === e.from ? e : {
		...e,
		from: r,
		votes: jn(e.votes, r),
		zones: e.zones.map((e) => ({
			...e,
			spans: jn(e.spans, r)
		})),
		call: jn(e.call, r)
	};
}
function Nn(e, t) {
	if (e.length === 0) return;
	let n = 0, r = e.length - 1;
	for (; n < r;) {
		let i = n + r + 1 >> 1;
		(e[i]?.from ?? Infinity) <= t ? n = i : r = i - 1;
	}
	return e[n];
}
var Pn = {
	full: 5,
	full_uncounted: 4,
	unknown: 3,
	nodata: 2,
	none: 1
}, Fn = {
	heat: 4,
	vt: 3,
	nodata: 2,
	idle: 1
};
function In(e, t, n, r, i) {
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
var Ln = (e, t, n, r) => In(e, t, n, r, Pn), Rn = (e, t, n, r) => In(e, t, n, r, Fn);
function zn(e) {
	return {
		max: 150,
		ticks: [
			0,
			50,
			100,
			150
		],
		over: e.some((e) => !e.gap && e.votes !== null && e.votes > 150)
	};
}
var Bn = /* @__PURE__ */ new Map();
function Vn(e, t, n) {
	let r = `${n}|${e}`, i = Bn.get(r);
	return i === void 0 && (i = new Intl.DateTimeFormat(R(e), t), Bn.set(r, i)), i;
}
function Hn(e, t) {
	return Vn(t, {
		hour: "2-digit",
		minute: "2-digit"
	}, "clock").format(/* @__PURE__ */ new Date(e * 1e3));
}
function B(e, t, n) {
	return Un(e, t, n) ? Hn(e, n) : Wn(e, n);
}
function Un(e, t, n) {
	let r = Vn(n, {
		year: "numeric",
		month: "numeric",
		day: "numeric"
	}, "day");
	return r.format(/* @__PURE__ */ new Date(e * 1e3)) === r.format(/* @__PURE__ */ new Date(t * 1e3));
}
function Wn(e, t) {
	return `${Vn(t, { weekday: "short" }, "week").format(/* @__PURE__ */ new Date(e * 1e3))} ${Hn(e, t)}`;
}
var Gn = [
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
function Kn(e, t, n) {
	return Gn.find((r) => (t - e) / (r * 3600) <= n) ?? 6;
}
function qn(e, t, n, r) {
	let i = [], a = /* @__PURE__ */ new Date(e * 1e3);
	if (a.setMinutes(0, 0, 0), n < 1) {
		let o = Math.round(n * 60) * 60, s = Math.floor((t - a.getTime() / 1e3) / o);
		for (let t = 0; t <= Math.min(s, 60); t += 1) {
			let n = a.getTime() / 1e3 + t * o;
			n >= e && i.push({
				at: n,
				label: Hn(n, r)
			});
		}
		return i;
	}
	for (let o = 0; o < 27 && a.getTime() / 1e3 <= t; o += 1) {
		let t = a.getTime() / 1e3;
		t >= e && a.getHours() % n === 0 && i.push({
			at: t,
			label: Hn(t, r)
		}), a.setHours(a.getHours() + 1);
	}
	return i;
}
function Jn(e, t, n) {
	let r = Math.round(e / 60);
	if (!(r >= 1)) return t("dashboard.chart.duration.less");
	let i = Math.floor(r / 60), a = r % 60, o = {
		h: z(i, n, 0),
		m: z(a, n, 0)
	};
	return t(i === 0 ? "dashboard.chart.duration.minutes" : a === 0 ? "dashboard.chart.duration.hours" : "dashboard.chart.duration.both", o);
}
function Yn(e, t, n, r) {
	let i = /* @__PURE__ */ new Map();
	for (let t of e) i.set(t.kind, (i.get(t.kind) ?? 0) + (t.to - t.from));
	return [...i.entries()].sort((e, t) => t[1] - e[1]).map(([e, i]) => `${t(e)}: ${Jn(i, n, r)}`).join("; ");
}
var Xn = [
	"none",
	"full",
	"full_uncounted",
	"unknown",
	"nodata"
];
function Zn(e, t) {
	return t(`dashboard.chart.state.${Xn.includes(e) ? e : "unknown"}`);
}
function Qn(e, t) {
	return t(`dashboard.chart.call.${e}`);
}
function $n(e, t, n, r) {
	return Un(e, t, r) ? `${B(e, n, r)}–${Hn(t, r)}` : `${Wn(e, r)}–${Wn(t, r)}`;
}
function er(e, t, n, r) {
	let i = Number.isFinite(t) ? Math.min(Math.max(t, e.from), e.to) : e.to, a = e.to, o = [], s = Nn(e.votes, i), c = n("dashboard.chart.readout.votes_label");
	if (s !== void 0) {
		let e = $n(s.from, s.to, a, r);
		s.gap || s.votes === null ? o.push({
			label: c,
			text: n("dashboard.chart.readout.unknown", { range: e })
		}) : o.push({
			label: c,
			text: n("dashboard.chart.readout.votes", {
				votes: L(s.votes, n, r),
				on: I(s.callOn, r),
				range: e
			})
		}), !s.gap && s.decidedBy === "vt" && o.push({
			label: null,
			text: n("dashboard.chart.legend.vt")
		});
	}
	for (let t of e.zones) {
		let e = Nn(t.spans, i);
		e !== void 0 && o.push({
			label: t.title,
			text: n("dashboard.chart.readout.zone", {
				state: Zn(e.kind, n),
				range: $n(e.from, e.to, a, r)
			})
		});
	}
	let l = Nn(e.call, i);
	return l !== void 0 && o.push({
		label: n("dashboard.chart.readout.call_label"),
		text: n("dashboard.chart.readout.call", {
			state: Qn(l.kind, n),
			range: $n(l.from, l.to, a, r)
		})
	}), {
		time: B(i, a, r),
		lines: o
	};
}
function tr(e) {
	return [e.time, ...e.lines.map((e) => e.label === null ? e.text : `${e.label}: ${e.text}`)].join(". ");
}
// src/chart.ts
var nr = "vtherm-zone-boiler-demand-chart", rr = 36, ir = 12, ar = 240, or = 640, sr = 170, cr = 140, lr = 110, ur = 36, dr = 3, fr = 1.5, pr = 90, mr = 480, hr = 170, gr = 22, _r = 7, vr = 8, yr = 8, br = [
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
], xr = 0, V = (e) => Math.round(e * 10) / 10;
function Sr(e) {
	return w`<defs>
    <pattern id="${e}-dots" width="4" height="4" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="0.9" class="fill-heat"></circle>
    </pattern>
    <pattern id="${e}-vt" width="6" height="6" patternUnits="userSpaceOnUse">
      <path d="M0 3 H6" class="line-grey"></path>
    </pattern>
  </defs>`;
}
function Cr(e, t, n, r) {
	let i = "", a = !1;
	for (let o of e) {
		let e = t(o);
		e === null ? a = !1 : (i += a ? `V${V(r(e))}H${V(n(o.to))}` : `M${V(n(o.from))} ${V(r(e))}H${V(n(o.to))}`, a = !0);
	}
	return i;
}
function wr(e, t, n, r, i) {
	let a = "", o = !1;
	for (let s of e) {
		let e = t(s);
		e === null ? (o && (a += `V${V(i)}Z`), o = !1) : (a += o ? `V${V(r(e))}H${V(n(s.to))}` : `M${V(n(s.from))} ${V(i)}V${V(r(e))}H${V(n(s.to))}`, o = !0);
	}
	return o && (a += `V${V(i)}Z`), a;
}
var Tr = g`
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
  .votes-area {
    fill: var(--zbd-heat);
    opacity: 0.22;
  }
  .votes-line {
    stroke: var(--zbd-heat);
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
    stroke: var(--zbd-ground);
    stroke-width: 4;
    fill: none;
    opacity: 0.85;
  }
  .limit-text {
    fill: var(--primary-text-color);
    stroke: var(--zbd-ground);
    stroke-width: 4;
    stroke-linejoin: round;
    paint-order: stroke;
    font-size: 12px;
    font-weight: 600;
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
`, Er = class extends k {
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
		super(), this.whole = null, this.model = null, this.modelFor = null, this.drawings = /* @__PURE__ */ new Map(), this.cacheKey = [], this.uid = ++xr, this.history = null, this.language = "en", this.narrow = !1, this.failed = !1, this.compact = !1, this.width = or, this.cursor = null, this.hours = 6;
	}
	get range() {
		return On.includes(this.hours) ? this.hours : 6;
	}
	connectedCallback() {
		super.connectedCallback(), typeof ResizeObserver < "u" && (this.observer = new ResizeObserver(() => this.measure()), this.observer.observe(this));
	}
	disconnectedCallback() {
		this.observer?.disconnect(), this.observer = void 0, super.disconnectedCallback();
	}
	measure() {
		let e = Math.floor(this.clientWidth);
		e > 0 && (this.width = Math.max(ar, e));
	}
	willUpdate(e) {
		this.hours = this.range;
		let t = e.has("history") && this.history !== this.modelFor;
		t && (this.modelFor = this.history, this.whole = this.history === null ? null : Dn(this.history)), (t || e.has("hours")) && (this.model = this.whole === null ? null : Mn(this.whole, this.range)), this.cursor !== null && this.model !== null && this.cursor < this.model.from && (this.cursor = null);
	}
	get slim() {
		return this.narrow || this.width < mr;
	}
	get plotWidth() {
		return this.width - rr - ir;
	}
	x(e) {
		let t = this.model;
		return t === null ? rr : rr + (e - t.from) / (t.to - t.from) * this.plotWidth;
	}
	timeAt(e) {
		let t = this.model, n = this.renderRoot.querySelector(".plot");
		if (t === null || n === null) return null;
		let r = e - n.getBoundingClientRect().left, i = Math.min(1, Math.max(0, (r - rr) / this.plotWidth));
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
		let n = this.cursor ?? t.to, r = t.to - t.from, { step: i, big: a } = br.find((e) => r <= e.upTo) ?? {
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
		return this.ticks(e).map((e) => w`<line class="grid" x1=${V(this.x(e.at))} x2=${V(this.x(e.at))} y1=${t} y2=${n}></line>`);
	}
	ticks(e) {
		return qn(e.from, e.to, Kn(e.from, e.to, this.slim ? 4 : 6), this.language);
	}
	noData(e, t, n) {
		let r = this.x(e.from), i = Math.max(fr, this.x(e.to) - r), a = F(this.language)("dashboard.chart.legend.nodata");
		return w`<rect class="nodata" x=${V(r)} y=${t} width=${V(i)} height=${n}></rect>
      ${i < pr ? E : w`<text class="axis-text" x=${V(r + i / 2)} y=${V(t + n / 2 + 4)} text-anchor="middle">${a}</text>`}`;
	}
	cursorLine(e, t) {
		if (this.cursor === null) return E;
		let n = V(this.x(this.cursor));
		return w`<line class="cursor" x1=${n} x2=${n} y1=${e} y2=${t}></line>`;
	}
	votesChart(e, t) {
		let n = this.compact ? lr : this.slim ? cr : sr, r = vr, i = n - yr, a = this.cached("votes", () => {
			let n = zn(e.votes), a = (e) => i - e / n.max * (i - r), o = (e) => this.x(e), s = `zbd${this.uid}-votes`, c = (e) => e === null ? null : Math.min(e, n.max), l = (e) => e.gap ? null : c(e.votes), u = (e) => (t) => t.gap || t.decidedBy !== "plugin" ? null : c(e(t)), d = [];
			for (let t of e.votes) {
				if (!t.gap && (t.votes !== null || t.decidedBy === "vt")) continue;
				let e = d[d.length - 1];
				e !== void 0 && e.to === t.from ? e.to = t.to : d.push({
					from: t.from,
					to: t.to
				});
			}
			let f = u((e) => e.callOn), p = Cr(e.votes, f, o, a), m = null, ee = null;
			for (let t of e.votes) {
				let e = f(t);
				e !== null && (e !== ee && (m = {
					from: t.from,
					on: e
				}), ee = e);
			}
			let te = ({ from: e, on: n }) => {
				let r = a(n) - 7, i = V(o(e)) + 6, s = this.width - ir, c = i + hr <= s;
				return w`<text class="limit-text" x=${c ? i : s} text-anchor=${c ? "start" : "end"} y=${V(r < 20 ? a(n) + 17 : r)}>${t("dashboard.chart.limit_label", { n: I(n, this.language) })}</text>`;
			}, h = e.votes.filter((e) => !e.gap && e.decidedBy === "vt"), ne = (e, t, n) => w`<rect class=${n} x=${V(o(e.from))} y=${r} width=${V(Math.max(.6, o(e.to) - o(e.from)))} height=${i - r} fill=${t}></rect>`;
			return w`${Sr(s)}
      ${n.ticks.map((e) => w`<line class="grid" x1=${rr} x2=${this.width - ir} y1=${V(a(e))} y2=${V(a(e))}></line>
          <text class="axis-text" x=${30} y=${V(a(e)) + 4} text-anchor="end">${I(e, this.language)}${n.over && e === n.max ? "+" : ""}</text>`)}
      ${this.verticals(e, r, i)}
      ${d.map((e) => this.noData(e, r, i - r))}
      ${h.map((e) => ne(e, `url(#${s}-vt)`, "band-vt"))}
      <path class="votes-area" d=${wr(e.votes, l, o, a, a(0))}></path>
      <path class="votes-line" d=${Cr(e.votes, l, o, a)}></path>
      <path class="halo" d=${p}></path>
      <path class="limit-on" d=${p}></path>
      ${m === null ? E : te(m)}`;
		});
		return C`<svg
      width=${this.width}
      height=${n}
      viewBox="0 0 ${this.width} ${n}"
      role="img"
      aria-label=${t(this.compact ? "dashboard.chart.votes_aria_compact" : "dashboard.chart.votes_aria", { n: 100 })}
    >
      ${a} ${this.cursorLine(r, i)}
    </svg>`;
	}
	bar(e, t, n, r) {
		let i = (t) => {
			let n = V(this.x(t.from)), r = V(Math.max(fr, this.x(t.to) - this.x(t.from)));
			switch (t.kind) {
				case "full":
				case "heat": return w`<rect class="heat" x=${n} y=${dr} width=${r} height=${30}></rect>`;
				case "full_uncounted": return w`<rect class="outline" x=${n} y=${dr} width=${r} height=${30} fill="url(#${e}-dots)"></rect>`;
				case "vt": return w`<rect x=${n} y=${dr} width=${r} height=${30} fill="url(#${e}-vt)"></rect>`;
				case "none":
				case "idle": return w`<rect class="baseline" x=${n} y=${31} width=${r} height="2"></rect>`;
				default: return this.noData(t, dr, 30);
			}
		}, a = this.cached(e, () => ({
			label: r(),
			body: w`${Sr(e)} ${this.verticals(n, 0, ur)} ${t().map(i)}`
		}));
		return C`<svg
      width=${this.width}
      height=${ur}
      viewBox="0 0 ${this.width} ${ur}"
      role="img"
      aria-label=${a.label}
    >
      ${a.body} ${this.cursorLine(0, ur)}
    </svg>`;
	}
	axis(e, t) {
		let n = this.width - ir;
		return this.cached(`axis|${t}`, () => {
			let r = (e) => Math.max(44, (e.length / 2 + t.length) * _r + 8), i = this.ticks(e).filter((e) => this.x(e.at) < n - r(e.label));
			return C`<svg width=${this.width} height=${gr} viewBox="0 0 ${this.width} ${gr}" aria-hidden="true">
        ${i.map((e) => w`<text class="axis-text" x=${V(this.x(e.at))} y="14" text-anchor="middle">${e.label}</text>`)}
        <text class="axis-text" x=${n} y="14" text-anchor="end">${t}</text>
      </svg>`;
		});
	}
	legend(e) {
		let t = (t, n) => C`<li><span class="sw ${t}"></span>${e(n)}</li>`;
		return C`<h4 class="title">${e("dashboard.chart.legend.title")}</h4>
    <ul class="legend" aria-label=${e("dashboard.chart.legend.title")}>
      ${t("line", "dashboard.chart.legend.votes")} ${t("dashed", "dashboard.chart.legend.limit_on")}
      ${t("full", "dashboard.chart.legend.full")} ${t("uncounted", "dashboard.chart.legend.uncounted")}
      ${t("none", "dashboard.chart.legend.none")} ${t("nodata", "dashboard.chart.legend.nodata")}
      ${t("vt", "dashboard.chart.legend.vt")}
    </ul>`;
	}
	readout(e, t) {
		if (this.cursor === null) return C`<p class="hint">${t("dashboard.chart.hint")}</p>`;
		let n = er(e, this.cursor, t, this.language);
		return C`<div class="readout">
      <h4 class="title time">${t("dashboard.chart.readout.title", { time: n.time })}</h4>
      <p class="about">${t("dashboard.chart.readout.note")}</p>
      <ul>
      ${n.lines.map((e) => C`<li>${e.label === null ? "" : C`<strong>${e.label}:</strong> `}${e.text}</li>`)}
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
		return C`<div class="ranges" role="group" aria-label=${e("dashboard.chart.range")}>
      ${On.map((t) => C`<button type="button" aria-pressed=${this.range === t ? "true" : "false"} @click=${() => this.hours = t}>
            ${e("dashboard.chart.duration.hours", { h: z(t, this.language, 0) })}
          </button>`)}
    </div>`;
	}
	render() {
		let e = F(this.language), t = this.model, n = this.whole;
		if (t === null || n === null) return C``;
		if (t.empty) return C`<p class="empty">${e("dashboard.chart.empty")}</p>`;
		this.sync(t);
		let r = Math.max(1, Math.floor(this.plotWidth)), i = Date.now() / 1e3, a = this.failed ? B(t.to, i, this.language) : e("dashboard.chart.now"), o = this.cursor ?? t.to, s = this.cursor === null ? B(t.to, i, this.language) : B(o, t.to, this.language), c = (e, n, r, i, a) => C`<div class="row-label"><span>${r}</span><span class="row-state">${s}: ${i}</span></div>
        ${this.bar(e, n, t, () => `${r}: ${a()}`)}`, l = () => c(`zbd${this.uid}-call`, () => Rn(t.call, t.from, t.to, r), e("dashboard.chart.call_row"), Qn(Nn(t.call, o)?.kind ?? "nodata", e), () => Yn(t.call, (t) => Qn(t, e), e, this.language));
		if (this.compact) return C`<h4 class="title">${e("dashboard.chart.votes_title")}</h4>
        ${this.votesChart(t, e)} ${l()} ${this.axis(t, a)}`;
		let u = t.from > t.to - this.range * 3600 + 60;
		return C`
      ${this.ranges(e)}
      ${u ? C`<p class="about">${e("dashboard.chart.since", { time: B(An(n), t.to, this.language) })}</p>` : E}
      ${this.failed ? C`<p class="note">${e("dashboard.chart.failed", { time: a })}</p>` : E}
      <div
        class="plot"
        tabindex="0"
        role="slider"
        aria-label=${e("dashboard.chart.slider")}
        aria-valuemin=${t.from}
        aria-valuemax=${t.to}
        aria-valuenow=${o}
        aria-valuetext=${tr(er(n, o, e, this.language))}
        @click=${this.pick}
        @pointermove=${this.hover}
        @keydown=${this.move}
      >
        <h4 class="title">${e("dashboard.chart.votes_title")}</h4>
        ${this.votesChart(t, e)}
        ${t.zones.length === 0 ? E : C`<h4 class="title">${e("dashboard.chart.zones_title")}</h4>`}
        ${t.zones.map((n, i) => c(`zbd${this.uid}-z${i}`, () => Ln(n.spans, t.from, t.to, r), n.title, Zn(Nn(n.spans, o)?.kind ?? "unknown", e), () => Yn(n.spans, (t) => Zn(t, e), e, this.language)))}
        ${l()}
        ${this.axis(t, a)}
      </div>
      ${this.readout(n, e)} ${this.legend(e)}
    `;
	}
	static {
		this.styles = Tr;
	}
};
function Dr() {
	customElements.get("vtherm-zone-boiler-demand-chart") || customElements.define(nr, Er);
}
// src/wording.ts
var Or = {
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
}, kr = [
	"alone",
	"together",
	"lasting"
], Ar = {
	nothing: ["pause", "idle"],
	below_limit: ["pause", "idle"],
	too_short: ["pause", "idle"],
	not_open: ["pause", "idle"],
	resting: ["pause", "idle"],
	all_silent: ["warning", "warning"],
	opening_unknown: ["warning", "warning"],
	no_zone_data: ["warning", "warning"]
}, jr = "—", Mr = /\{\w+\}/, Nr = "entity.binary_sensor.heat_call.state_attributes.reason.state.", Pr = "entity.sensor.zone_request.state_attributes.role.state.", Fr = "entity.sensor.zone_request.state_attributes.problem.state.";
function Ir(e, t, n) {
	let r = e(t, n);
	return r === t || Mr.test(r) ? null : r;
}
function Lr(e, t, n, r = 0) {
	return e === null ? jr : z(e, t, n, r);
}
function Rr(e, t) {
	return `${z(e, t, 0)}\u00a0W`;
}
function zr(e, t) {
	return e === null ? jr : `${z(e, t, 1)}%`;
}
function Br(e, t, n, r, i = 0) {
	return e === null ? jr : `${z(e, n, r, i)}\u00a0${t}`.trim();
}
function Vr(e, t) {
	return Ir(e, `${Fr}${t}`) ?? e("dashboard.problem_unknown");
}
function Hr(e, t, n) {
	return Ir(e, `issues.${t}.title`, n) ?? e("dashboard.repair_unknown");
}
function H(e, t, n) {
	return {
		icon: e,
		text: n,
		tone: t
	};
}
function Ur(e, t) {
	let n = t(`dashboard.${e.kind}`);
	return e.kind === "not_running" ? H("warning", "warning", n) : H("unknown", "unknown", n);
}
function Wr(e, t) {
	if (e.role !== "adds" || e.member !== null || e.points === null) return !1;
	if (!e.may_call && e.points === 0) return !0;
	let n = t.house?.threshold_w ?? null;
	return e.way !== "percent" || e.demand === null || e.power_w === null || n === null || n <= 0 ? !1 : e.demand * e.power_w / n > (e.points + 1) * 1.02;
}
function Gr(e) {
	let t = (e) => (e.points ?? 0) > 0 || e.member !== null, n = e.filter((e) => !t(e)), r = (e) => n.filter((t) => t.role === e);
	return {
		counted: e.filter(t).sort((e, t) => (t.points ?? 0) - (e.points ?? 0)),
		closed: r("closed"),
		openingUnknown: r("opening_unknown"),
		heldOpen: r("held_open"),
		silent: r("unsure"),
		noWay: r("no_way"),
		noPercent: r("no_percent"),
		noPower: r("no_power"),
		notAlone: e.filter((e) => !e.may_call),
		unreadable: r("unreadable")
	};
}
function Kr(e, t, n, r) {
	let i = [];
	if (e.role !== null && e.role !== "unreadable" && t.reason !== "evaluation_failed") {
		let a = (e, n) => Br(e, t.unit, r, 2, n);
		e.temperature !== null && i.push(a(e.temperature, 0)), e.setpoint !== null && e.blocked !== "zone_off" && i.push(n("dashboard.overview.zone.setpoint", { setpoint: a(e.setpoint, 0) })), e.shortfall !== null && e.state !== "skipped" && i.push(e.shortfall > 0 ? n("dashboard.overview.zone.missing", { lack: a(e.shortfall, 1) }) : n("dashboard.overview.zone.reached"));
	}
	return i.length === 0 ? n("dashboard.overview.zone.unknown") : i.join(", ");
}
function qr(e) {
	return e.length > 0 && e.every((e) => e.blocked === "zone_off");
}
function Jr(e) {
	let t = e.filter((e) => e.state === "asks");
	return t.length === 1 && t[0]?.may_call === !1;
}
function Yr(e, t, n) {
	let r = e.reason, i = r === "evaluation_failed", a = r === "vt_not_readable", o = Ir(n, `${Nr}${r}`);
	if (e.answer === "heat") {
		let e;
		return e = kr.includes(r) && o !== null ? o : n(i ? "dashboard.house.why.last_failed" : a ? "dashboard.house.why.last_blind" : "dashboard.house.why.unknown"), {
			head: H("flame", "heat", n("dashboard.house.head.heat")),
			why: e
		};
	}
	if (e.answer === "idle") {
		let s = Object.hasOwn(Ar, r) ? Ar[r] : void 0, [c, l] = s ?? ["warning", "warning"], u;
		if (u = i ? n("dashboard.house.why.last_failed") : a ? n("dashboard.house.why.last_blind") : s === void 0 || o === null ? n("dashboard.house.why.unknown") : o, r === "nothing") {
			if (qr(e.zones)) u = n("dashboard.house.why.all_off");
			else if (t) return {
				head: H(c, l, n("dashboard.house.head.not_called")),
				why: n("dashboard.house.why.none_readable_asks")
			};
			return {
				head: H(c, l, n("dashboard.house.head.no_heat")),
				why: u
			};
		}
		return r === "no_zone_data" && e.zones.length === 0 && (u = n("dashboard.house.why.no_zone")), (r === "below_limit" || r === "too_short" || r === "not_open") && Jr(e.zones) && ([c, l] = ["warning", "warning"], u = n("dashboard.house.why.not_alone")), {
			head: H(c, l, n("dashboard.house.head.not_called")),
			why: u
		};
	}
	let s;
	return s = n(i ? "dashboard.house.why.defer_failed" : a ? "dashboard.house.why.defer_blind" : r === "bad_params" ? "dashboard.house.why.defer_bad_params" : r === "no_clock" ? "dashboard.house.why.defer_no_clock" : "dashboard.house.why.defer_other"), {
		head: H("unknown", "unknown", n("dashboard.house.head.defer")),
		why: s
	};
}
function Xr(e, t) {
	switch (e) {
		case "active": return H("check", "idle", t("dashboard.house.control.active"));
		case "waiting": return H("unknown", "unknown", t("dashboard.house.control.waiting"));
		case "unsupported":
		case "taken":
		case "not_configured": return H("warning", "warning", t(`dashboard.house.control.${e}`));
		default: return H("unknown", "unknown", t("dashboard.house.control.unknown"));
	}
}
function Zr(e, t, n) {
	let r = [];
	if (e.state === "on" ? r.push(H("flame", "heat", t("dashboard.house.boiler.on"))) : e.state === "off" ? r.push(H("pause", "idle", t("dashboard.house.boiler.off"))) : r.push(H("unknown", "unknown", t("dashboard.house.boiler.unknown"))), e.notReady && r.push(H("warning", "warning", t("dashboard.house.boiler.not_ready"))), e.startsIn !== null && e.startsIn > 0) {
		let i = z(Math.round(e.startsIn), n, 0), a = t("dashboard.house.boiler.starts_in", { n: i }).replace(`${i} `, `${i}\u00a0`);
		r.push(H("pause", "idle", a));
	}
	return r;
}
function Qr(e, t, n, r) {
	let i = { zone: e.title };
	return e.holds ? e.may_call ? e.way === null || e.to_end === null ? n("dashboard.house.end.unknown", i) : e.way === "percent" ? n("dashboard.house.end.percent", {
		...i,
		left: zr(e.to_end, r)
	}) : n("dashboard.house.end.temperature", {
		...i,
		left: Br(e.to_end, t.unit, r, 2)
	}) : n("dashboard.house.end.others", i) : n("dashboard.house.end.along", i);
}
function $r(e, t, n, r) {
	let i = e.zones.filter((e) => e.member !== null);
	if (e.house?.ran === !0) return i.map((t) => Qr(t, e, n, r));
	if (i.length > 0) return [n("dashboard.house.limits.taken_back")];
	let a = [n("dashboard.house.limits.sum")], o = e.house?.threshold_w ?? null;
	return o !== null && o > 0 && e.zones.some((e) => e.way === "percent" && e.state === "asks") && a.push(n("dashboard.house.limits.power", {
		n: 100,
		power: Rr(o, r)
	})), (t.some((e) => !e.may_call) || e.zones.some((t) => t.may_call && Wr(t, e))) && a.push(n("dashboard.house.limits.capped")), a;
}
function ei(e, t, n) {
	let r = [];
	e.countThreshold !== null && e.countThreshold > 0 && r.push(t("dashboard.house.vt_limits.devices", {
		count: Lr(e.count, n, 0),
		n: z(e.countThreshold, n, 2)
	})), e.powerThreshold !== null && e.powerThreshold > 0 && r.push(t("dashboard.house.vt_limits.power", {
		p: e.power === null ? jr : `${z(e.power, n, 2)}\u00a0${e.powerUnit}`.trim(),
		m: z(e.powerThreshold, n, 2)
	}));
	let i = t("dashboard.house.vt_limits.head");
	return H("warning", "warning", r.length === 0 ? i : `${i}: ${r.join("; ")}`);
}
function ti(e, t) {
	return Array.isArray(e.callers) ? e.callers.length === 0 ? t("dashboard.house.vt_callers.none") : t("dashboard.house.vt_callers.heating", { names: e.callers.join(", ") }) : null;
}
function ni(e, t, n, r) {
	let i = Zr(t, n, r);
	if (e.kind !== "view") return {
		repairs: [],
		head: Ur(e, n),
		why: null,
		decides: null,
		boiler: i,
		limits: [],
		vtLimits: e.kind === "not_running" && t.present ? ei(t, n, r) : null,
		vtCallers: e.kind === "not_running" && t.present ? ti(t, n) : null,
		zones: null
	};
	let a = e.view, o = a.reason === "evaluation_failed" ? null : Gr(a.zones), { head: s, why: c } = Yr(a, o !== null && [
		o.unreadable,
		o.silent,
		o.noWay,
		o.noPercent,
		o.noPower
	].some((e) => e.length > 0), n), l = a.control === "active" || a.control === "waiting", u = a.house !== null && a.control === "active" && a.answer !== "defer" && o !== null ? $r(a, o.counted, n, r) : [], d = a.control === "unsupported" || a.answer === "defer" && l;
	return {
		repairs: a.issues.map((e) => Hr(n, e.key, e.placeholders)),
		head: s,
		why: c,
		decides: a.answer === "defer" && a.control === "active" ? null : Xr(a.control, n),
		boiler: i,
		limits: u,
		vtLimits: d && t.present ? ei(t, n, r) : null,
		vtCallers: d && t.present ? ti(t, n) : null,
		zones: o === null ? null : {
			counted: o.counted.map((e) => e.points === null ? e.title : `${e.title} (${L(e.points, n, r, !0)})`),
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
function ri(e, t, n, r) {
	let i = e.way === null && e.role === "no_way", a = [];
	if ((e.way === "temperature" || i) && e.shortfall !== null) {
		let i = e.shortfall, o = Br(Math.abs(i), t.unit, r, 2);
		i > 0 ? a.push(n("dashboard.zone.lack", { lack: o })) : i < 0 ? a.push(n("dashboard.zone.above", { over: o })) : a.push(n("dashboard.zone.at"));
	}
	if ((e.way === "percent" || i) && e.demand !== null) {
		let t = zr(e.demand, r);
		a.push(e.power_w === null ? n("dashboard.zone.request", { demand: t }) : n("dashboard.zone.request_power", {
			demand: t,
			power: Rr(e.power_w, r)
		}));
	}
	return a;
}
function ii(e, t, n, r) {
	let i = [], a = t.house?.ran === !0, o = (n) => e.way === "percent" ? zr(n, r) : Br(n, t.unit, r, 2), s = e.way === "percent" ? "pct" : "k";
	return e.may_call ? e.way !== null && e.own_limit !== null ? i.push(n(`dashboard.zone.alone_${s}`, { limit: o(e.own_limit) })) : e.way === "percent" && e.power_w !== null && (t.house?.threshold_w ?? null) !== null && i.push(n("dashboard.zone.alone_never")) : i.push(n("dashboard.zone.not_alone")), a && e.holds && (e.may_call ? e.way !== null && e.to_end !== null && i.push(n(`dashboard.zone.until_${s}`, { left: o(e.to_end) })) : i.push(n("dashboard.zone.until_others"))), i;
}
function ai(e, t, n, r) {
	if (e.kind !== "view") return {
		head: Ur(e, n),
		why: [],
		part: null,
		limits: [],
		note: null
	};
	let i = e.view, a = i.control === "active" && i.answer !== "defer" ? null : n("dashboard.zone.note"), o = (e) => ({
		head: e,
		why: [],
		part: null,
		limits: [],
		note: a
	});
	if (i.reason === "evaluation_failed") return o(H("unknown", "unknown", n("dashboard.zone.failed")));
	let s = i.zones.find((e) => e.id === t);
	if (s === void 0) return i.others.includes(t) ? o(H("pause", "idle", n("dashboard.zone.others"))) : o(H("unknown", "unknown", n("dashboard.zone.neither")));
	let c = s.problem === null ? [] : [Vr(n, s.problem)];
	if (s.role === null || s.role === "unreadable") return {
		...o(H("unknown", "unknown", n("dashboard.zone.unknown"))),
		why: c
	};
	if (s.state === "skipped") {
		let e = s.blocked === "window_open" || s.blocked === "cooling";
		return {
			...o(H("pause", "idle", n(`dashboard.zone.${s.blocked === "zone_off" ? "off" : e ? s.blocked : "skipped"}`))),
			why: c
		};
	}
	let l = Object.hasOwn(Or, s.role) ? Or[s.role] : void 0, u = Ir(n, `${Pr}${s.role}`);
	if (l === void 0 || u === null) return {
		...o(H("unknown", "unknown", n("dashboard.zone.role_unknown"))),
		why: c
	};
	let [d, f] = s.role === "adds" && s.points === 0 && s.member === null ? ["pause", "idle"] : l, p = ri(s, i, n, r);
	if (Wr(s, i)) {
		let e = s.may_call && s.own_limit !== null;
		p.push(e ? n("dashboard.zone.held_under", { limit: zr(s.own_limit, r) }) : n("dashboard.zone.held"));
	}
	p.push(...c);
	let m = s.role !== "no_way" && s.points !== null && s.points > 0 ? n("dashboard.zone.part", {
		points: L(s.points, n, r),
		n: 100
	}) : null;
	return {
		head: H(d, f, u),
		why: p,
		part: m,
		limits: ii(s, i, n, r),
		note: a
	};
}
// src/gauge.ts
function oi(e, t) {
	let n = e.zones.map((e) => e.points ?? 0).filter((e) => e > 0), r = [], i = 0;
	for (let e of n.sort((e, t) => t - e).slice(0, -1)) i += e, i < Math.min(t, 150) && r.push(i);
	return r;
}
function si(e, t, n) {
	if (e.house === null || e.reason === "evaluation_failed") return null;
	let r = e.answer === "defer" || e.reason === "no_zone_data" && e.zones.length > 0 ? null : e.house.points, i = e.control === "active", a = e.house.ran, o = i && !a ? 100 : null, s;
	if (!i) s = Xr(e.control, t).text;
	else if (a) {
		let n = e.zones.filter((e) => e.holds).length;
		s = t("dashboard.overview.gauge.ran", { n });
	} else s = t("dashboard.overview.gauge.start", { n: 100 });
	let c = r === null ? t("dashboard.overview.gauge.aria_unknown") : t("dashboard.overview.gauge.aria", {
		value: L(r, t, n),
		why: s
	}), l = {
		max: 150,
		value: r,
		joints: r === null ? [] : oi(e, r),
		start: o,
		valueText: I(r, n),
		unitText: r === null ? "" : sn(r, t, n),
		caption: s,
		label: c
	};
	return i ? l : {
		...l,
		why: s
	};
}
function U(e, t, n, r) {
	let i = Math.PI * (1 - Math.min(1, Math.max(0, e / t)));
	return {
		x: n + r * Math.cos(i),
		y: n - r * Math.sin(i)
	};
}
function ci(e, t = !0) {
	let n = U(0, e.max, 100, 78), r = U(e.max, e.max, 100, 78), i = `M${n.x} ${n.y}A78 78 0 0 1 ${r.x} ${r.y}`, a = "";
	if (e.value !== null && e.value > 0) {
		let t = U(e.value, e.max, 100, 78);
		a = `M${n.x} ${n.y}A78 78 0 0 1 ${t.x} ${t.y}`;
	}
	let o = (t, n, r) => {
		let i = U(t, e.max, 100, 71 - r), a = U(t, e.max, 100, 85 + r);
		return w`<line class=${n} x1=${i.x} y1=${i.y} x2=${a.x} y2=${a.y}></line>`;
	}, s = E;
	if (e.start !== null) {
		let t = U(e.start, e.max, 100, 95);
		s = w`${o(e.start, "halo", 6)}${o(e.start, "start", 6)}
      <text class="mark" x=${t.x} y=${t.y + 3}>${e.start}</text>`;
	}
	return C`<svg class="gauge" viewBox="0 0 200 125" role="img" aria-label=${e.label}>
    <path class="track" d=${i}></path>
    ${a === "" ? E : w`<path class="filled" d=${a}></path>`}
    ${e.joints.map((e) => o(e, "joint", 0))} ${s}
    <text class="big" x=${100} y="78" text-anchor="middle">${e.valueText}</text>
    <text class="unit" x=${100} y="95" text-anchor="middle">${e.unitText}</text>
    ${e.why === void 0 ? w`<text class="small" x=${100} y="118" text-anchor="middle">${e.caption}</text>` : E}
  </svg>${e.why === void 0 || !t ? E : C`<p class="grey small why">${e.why}</p>`}`;
}
var li = g`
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
  .gauge .joint,
  .gauge .halo {
    stroke: var(--ha-card-background, var(--card-background-color, #ffffff));
    stroke-width: 2;
  }
  .gauge .halo {
    stroke-width: 7;
  }
  .gauge .start {
    stroke: var(--primary-text-color);
    stroke-width: 3;
  }
  .gauge .big {
    fill: var(--primary-text-color);
    font-size: 30px;
    font-weight: 600;
  }
  .gauge .unit {
    fill: var(--primary-text-color);
    font-size: 13px;
  }
  .gauge .mark {
    fill: var(--primary-text-color);
    font-size: 12px;
    font-weight: 600;
  }
  .gauge .small {
    fill: var(--secondary-text-color);
    font-size: 12px;
  }
`, ui = "/config/repairs", di = {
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
function fi(e) {
	return C`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${(di[e] ?? di.unknown ?? []).map((e) => w`<path d=${e}></path>`)}</svg>`;
}
function W(e, t = "") {
	return C`<div class="line ${e.tone} ${t}">${fi(e.icon)}<span class="text">${e.text}</span></div>`;
}
var pi = g`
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
function G(e, t) {
	return t.length === 0 ? E : C`<p class="grey small">${e}: ${t.join(", ")}</p>`;
}
function mi(e, t) {
	return C`<p class="counted">
    <strong>${t("dashboard.house.zones.counted", {
		n: e.counted.length,
		m: e.total
	})}</strong>${e.counted.length === 0 ? E : C`<span class="names">: ${e.counted.join(", ")}</span>`}
  </p>`;
}
function hi(e, t, n) {
	let r = e.zones;
	return r === null ? t.kind === "view" ? C`<p class="grey small">${n("dashboard.house.zones.not_checked")}</p>` : E : C`
    ${mi(r, n)}
    ${G(n("dashboard.house.zones.closed"), r.closed)}
    ${G(n("dashboard.house.zones.opening_unknown"), r.openingUnknown)}
    ${G(n("dashboard.house.zones.held_open"), r.heldOpen)}
    ${G(n("dashboard.house.zones.silent"), r.silent)}
    ${G(n("dashboard.house.zones.no_way"), r.noWay)}
    ${G(n("dashboard.house.zones.no_percent"), r.noPercent)}
    ${G(n("dashboard.house.zones.no_power"), r.noPower)}
    ${G(n("dashboard.house.zones.not_alone"), r.notAlone)}
    ${G(n("dashboard.house.zones.unreadable"), r.unreadable)}
  `;
}
// src/zone_list.ts
function gi(e, t, n, r = !1) {
	if (e.kind !== "view") return [];
	let i = e.view, a = new Intl.Collator(R(n));
	return i.zones.filter((e) => !(r && e.state === "skipped" && e.blocked === "zone_off")).sort((e, t) => a.compare(e.title, t.title) || (e.id < t.id ? -1 : +(e.id > t.id))).map((r) => {
		let a = ai(e, r.id, t, n);
		return {
			id: r.id,
			title: r.title,
			points: r.state === "asks" || r.state === "none" ? L(r.points, t, n, !0) : null,
			some: (r.points ?? 0) > 0,
			reason: a.head.text,
			detail: a.why.length === 0 ? null : a.why.join(" · "),
			temperature: Kr(r, i, t, n)
		};
	});
}
function _i(e, t, n, r = !1) {
	if (e.kind === "loading") return C`<p class="grey">${n("dashboard.loading")}</p>`;
	if (e.kind === "unreadable") return C`<p class="grey">${n("dashboard.unreadable")}</p>`;
	if (t.length === 0) {
		let t = e.kind === "view" && e.view.reason === "evaluation_failed", i = r && e.kind === "view" && e.view.zones.length > 0, a = "dashboard.overview.no_zones";
		return t ? a = "dashboard.house.zones.not_checked" : i && (a = "dashboard.cards.zones.none_on"), C`<p class="grey">${n(a)}</p>`;
	}
	return C`<ul class="zones">
    ${t.map((e) => C`<li>
        <div class="who">
          <span class="name">${e.title}</span>
          ${e.points === null ? E : C`<span class=${e.some ? "points" : "points zero"}>${e.points}</span>`}
        </div>
        <dl>
          <dt>${n("dashboard.overview.zone.asks")}</dt>
          <dd class="reason">${e.reason}${e.detail === null ? E : C`<span class="detail">${e.detail}</span>`}</dd>
          <dt>${n("dashboard.overview.zone.temperature")}</dt>
          <dd class="temperature">${e.temperature}</dd>
        </dl>
      </li>`)}
  </ul>`;
}
var vi = g`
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
  .zones .who {
    display: flex;
    flex-direction: column;
    gap: 0 12px;
    min-width: 0;
    font-weight: 600;
  }
  .zones .name {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .zones .points {
    white-space: nowrap;
  }
  .zones .points.zero {
    color: var(--secondary-text-color);
    font-weight: 400;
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
  /* Under each other: the name and its points share a line. */
  @container (max-width: 640px) {
    .zones li {
      grid-template-columns: minmax(0, 1fr);
    }
    .zones .who {
      flex-flow: row wrap;
      justify-content: space-between;
    }
  }
  /* A phone or a narrow card: the values get the whole width. */
  @container (max-width: 400px) {
    .zones dl {
      grid-template-columns: minmax(0, 1fr);
      gap: 0;
    }
    .zones dt {
      margin-top: 4px;
      font-size: 13px;
    }
  }
`, yi = "vtherm-zone-boiler-demand-overview", bi = [
	pi,
	li,
	vi,
	g`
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
    .page.narrow .zones li {
      grid-template-columns: minmax(0, 1fr);
    }
    .page.narrow .zones .who {
      flex-flow: row wrap;
      justify-content: space-between;
    }
    .grey {
      color: var(--secondary-text-color);
    }
  `
], xi = class extends k {
	static {
		this.properties = {
			narrow: { attribute: !1 },
			language: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.poll = new Ut(this, (e) => {
			(e || this.history.failing) && this.history.ask();
		}), this.history = new Sn(this), this.narrow = !1, this.language = void 0;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = P(this.language, this.current);
		this.current = e, P(this.language, e) !== t && this.requestUpdate(), this.poll.begin(), this.history.begin();
	}
	render() {
		let e = P(this.language, this.current), t = F(e), n = this.poll.shown, r = this.history.shown;
		if (n.kind === "not_running") return C`<div class="page">${W({
			icon: "warning",
			text: t("dashboard.not_running"),
			tone: "warning"
		})}</div>`;
		let i = ni(n, Ot(this.current, void 0), t, e), a = n.kind === "view" ? si(n.view, t, e) : null, o = gi(n, t, e);
		return C`
      <div class=${this.narrow ? "page narrow" : "page"}>
        ${i.repairs.length === 0 ? E : C`<section aria-label=${t("dashboard.overview.repairs")}>
              ${i.repairs.map((e) => C`<a class="repair" href=${ui}>${W({
			icon: "warning",
			text: e,
			tone: "warning"
		})}</a>`)}
            </section>`}
        <div class="top">
          <section class="card">
            <h3>${t("dashboard.overview.now")}</h3>
            <div class="stack">
              ${W(i.head, "head")} ${i.why === null ? E : C`<p class="why">${i.why}</p>`}
              ${i.decides === null ? E : W(i.decides, "small")}
            </div>
          </section>
          <section class="card">
            <h3>${t("dashboard.overview.votes")}</h3>
            ${a === null ? C`<p class="grey">${t("dashboard.overview.gauge.none")}</p>` : ci(a)}
            <div class="stack">
              ${i.zones === null || a === null || a.value === null ? E : mi(i.zones, t)}
              ${i.limits.map((e) => C`<p class="grey small">${e}</p>`)}
            </div>
          </section>
        </div>
        <section class="card">
          <h3>${t("dashboard.overview.day")}</h3>
          ${this.day(r, t, e)}
        </section>
        <section class="card">
          <h3>${t("dashboard.overview.zones")}</h3>
          ${_i(n, o, t)}
        </section>
      </div>
    `;
	}
	day(e, t, n) {
		return e.kind === "loading" ? C`<p class="grey">${t("dashboard.loading")}</p>` : e.kind === "unreadable" ? C`<p class="grey">${t("dashboard.chart.unreadable")}</p>` : e.kind === "not_running" ? C`<p class="grey">${t("dashboard.chart.no_record")}</p>` : e.kind === "view" ? C`<vtherm-zone-boiler-demand-chart
      .history=${e.view}
      .language=${n}
      .narrow=${this.narrow}
      .failed=${e.failed || this.history.old}
    ></vtherm-zone-boiler-demand-chart>` : C``;
	}
	static {
		this.styles = bi;
	}
};
function Si() {
	Dr(), customElements.get("vtherm-zone-boiler-demand-overview") || customElements.define(yi, xi);
}
// node_modules/lit-html/directive.js
var K = {
	ATTRIBUTE: 1,
	CHILD: 2,
	PROPERTY: 3,
	BOOLEAN_ATTRIBUTE: 4,
	EVENT: 5,
	ELEMENT: 6
}, Ci = (e) => (...t) => ({
	_$litDirective$: e,
	values: t
}), wi = class {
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
}, { I: Ti } = gt, Ei = (e) => e.strings === void 0, Di = {}, Oi = (e, t = Di) => e._$AH = t, ki = Ci(class extends wi {
	constructor(e) {
		if (super(e), e.type !== K.PROPERTY && e.type !== K.ATTRIBUTE && e.type !== K.BOOLEAN_ATTRIBUTE) throw Error("The `live` directive is not allowed on child or event bindings");
		if (!Ei(e)) throw Error("`live` bindings can only contain a single expression");
	}
	render(e) {
		return e;
	}
	update(e, [t]) {
		if (t === T || t === E) return t;
		let n = e.element, r = e.name;
		if (e.type === K.PROPERTY) {
			if (t === n[r]) return T;
		} else if (e.type === K.BOOLEAN_ATTRIBUTE) {
			if (!!t === n.hasAttribute(r)) return T;
		} else if (e.type === K.ATTRIBUTE && n.getAttribute(r) === t + "") return T;
		return Oi(e), t;
	}
}), Ai = "vtherm-zone-boiler-demand-house", ji = "vtherm-zone-boiler-demand-zone", Mi = "/vtherm/vtherm_zone_boiler_demand.tab/vtherm_zone_boiler_demand.tab.overview", Ni = [
	pi,
	li,
	g`
    .pictures {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
      gap: 8px 24px;
      align-items: center;
    }
    .pictures.narrow {
      grid-template-columns: minmax(0, 1fr);
    }
    .pictures .gauge {
      max-width: 260px;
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
], Pi = class extends k {
	static {
		this.properties = {
			narrow: { attribute: !1 },
			language: { attribute: !1 },
			central: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.vt = Ot(void 0, void 0), this.vtKey = "", this.poll = new Ut(this, (e) => {
			(e || this.history.failing) && this.history.ask();
		}), this.history = new Sn(this), this.narrow = !1, this.language = void 0, this.central = void 0;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = P(this.language, this.current);
		this.current = e, P(this.language, e) !== t && this.requestUpdate(), this.readBoiler(!0), this.poll.begin(), this.history.begin();
	}
	readBoiler(e) {
		let t = Ot(this.current, this.central), n = JSON.stringify(t);
		n !== this.vtKey && (this.vt = t, this.vtKey = n, e && this.requestUpdate());
	}
	willUpdate(e) {
		e.has("central") && this.readBoiler(!1);
	}
	render() {
		let e = P(this.language, this.current), t = F(e), n = this.poll.shown, r = ni(n, this.vt, t, e);
		return C`
      <h3>${t("dashboard.house.title")}</h3>
      <div class="stack">
        ${r.repairs.map((e) => C`<a class="repair" href=${ui}>${W({
			icon: "warning",
			text: e,
			tone: "warning"
		})}</a>`)}
        ${W(r.head, "head")}
        ${r.why === null ? E : C`<p class="why">${r.why}</p>`}
        ${r.decides === null || r.decides.icon === "check" ? E : W(r.decides, "small")}
        ${r.boiler.map((e) => W(e, "small"))} ${this.pictures(t, e)}
        ${r.limits.map((e) => C`<p class="grey small">${e}</p>`)}
        ${r.vtLimits === null ? E : W(r.vtLimits, "small")}
        ${r.vtCallers === null ? E : C`<p class="grey small">${r.vtCallers}</p>`}
        ${hi(r, n, t)}
        ${n.kind === "view" ? C`<a class="more" href=${Mi}>${t("dashboard.house.more")}</a>` : E}
      </div>
    `;
	}
	pictures(e, t) {
		let n = this.poll.shown;
		if (n.kind !== "view") return E;
		let r = si(n.view, e, t), i = r === null || r.value === null ? null : r, a = this.history.shown;
		return i === null && a.kind !== "view" ? E : C`<div class=${this.narrow ? "pictures narrow" : "pictures"}>
      ${i === null ? E : C`<div><h4>${e("dashboard.overview.votes")}</h4>${ci(i, !1)}</div>`}
      ${a.kind === "view" ? C`<vtherm-zone-boiler-demand-chart
            .compact=${!0}
            .history=${a.view}
            .language=${t}
            .narrow=${this.narrow}
            .failed=${a.failed || this.history.old}
          ></vtherm-zone-boiler-demand-chart>` : E}
    </div>`;
	}
	static {
		this.styles = Ni;
	}
}, Fi = class extends k {
	static {
		this.properties = {
			thermostatId: { attribute: !1 },
			narrow: { attribute: !1 },
			language: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.poll = new Ut(this), this.thermostatId = "", this.narrow = !1, this.language = void 0;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = P(this.language, this.current);
		this.current = e, P(this.language, e) !== t && this.requestUpdate(), this.poll.begin();
	}
	render() {
		let e = P(this.language, this.current), t = F(e), n = ai(this.poll.shown, this.thermostatId, t, e);
		return C`
      <h3>${t("dashboard.zone.title")}</h3>
      <div class="stack">
        ${W(n.head, "head")}
        ${n.why.map((e) => C`<p class="why">${e}</p>`)}
        ${n.part === null ? E : C`<p class="part">${n.part}</p>`}
        ${n.limits.map((e) => C`<p class="grey small">${e}</p>`)}
        ${n.note === null ? E : C`<p class="grey small">${n.note}</p>`}
      </div>
    `;
	}
	static {
		this.styles = pi;
	}
}, Ii = "vtherm-zone-boiler-demand-settings", Li = "vtherm_zone_boiler_demand/settings", Ri = "vtherm_zone_boiler_demand/settings/save", q = class extends Error {
	constructor(e) {
		super(`The settings answer has no usable "${e}"`), this.part = e, this.name = "IncompleteSettings";
	}
};
function J(e, t) {
	if (typeof e != "object" || !e || Array.isArray(e)) throw new q(t);
	return e;
}
function zi(e, t) {
	if (typeof e != "string") throw new q(t);
	return e;
}
function Bi(e, t) {
	if (!Array.isArray(e)) throw new q(t);
	return e;
}
function Vi(e) {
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
function Hi(e) {
	let t = J(e, "field");
	return {
		key: zi(t.key, "field.key"),
		name: zi(t.name, "field.name"),
		description: typeof t.description == "string" ? t.description : "",
		value: t.value ?? null,
		selector: J(t.selector, "field.selector"),
		when: Vi(t.when)
	};
}
function Ui(e) {
	let t = J(e, "section"), n = t.id;
	if (n !== null && typeof n != "string") throw new q("section.id");
	return {
		id: n,
		name: typeof t.name == "string" ? t.name : "",
		description: typeof t.description == "string" ? t.description : "",
		fields: Bi(t.fields, "section.fields").map(Hi)
	};
}
function Wi(e) {
	let t = J(e, "page");
	return {
		id: zi(t.id, "page.id"),
		title: zi(t.title, "page.title"),
		description: typeof t.description == "string" ? t.description : "",
		sections: Bi(t.sections, "page.sections").map(Ui)
	};
}
function Gi(e) {
	let t = J(e, "answer");
	return {
		revision: zi(t.revision, "revision"),
		unit: typeof t.unit == "string" ? t.unit : "",
		pages: Bi(t.pages, "pages").map(Wi)
	};
}
function Ki(e) {
	let t = J(e, "answer");
	if (t.saved === !0) return {
		saved: !0,
		view: t.view
	};
	if (t.saved === !1) return {
		saved: !1,
		errors: { ...J(t.errors, "errors") }
	};
	throw new q("saved");
}
function qi(e) {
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
		return !Array.isArray(t) || Ji(e).length !== t.length || i.multiple === !0 ? "unsupported" : "choice";
	}
	return "unsupported";
}
function Ji(e) {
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
function Yi(e) {
	let t = e.selector.number;
	if (typeof t != "object" || !t) return "";
	let n = t.unit_of_measurement;
	return typeof n == "string" ? n : "";
}
var Xi = /^([+-])?(\d+(?:[.,٫]\d+)?|[.,٫]\d+)$/, Zi = /^[+-]?\d*[1-9]\d*[.,٫]\d{3}$/;
function Qi(e) {
	return e.replace(/[\u200e\u200f\u061c]/g, "").replace(/−/g, "-");
}
function $i(e) {
	let t = Qi(e).trim();
	if (t === "") return { kind: "empty" };
	let n = Xi.exec(t);
	if (n === null) return { kind: "invalid" };
	if (Zi.test(t)) return { kind: "ambiguous" };
	let r = Number(`${n[1] ?? ""}${(n[2] ?? "").replace(/[,٫]/, ".")}`);
	return Number.isFinite(r) ? {
		kind: "value",
		value: r === 0 ? 0 : r
	} : { kind: "invalid" };
}
function ea(e, t) {
	switch (Y(e)) {
		case "boolean": return e.value === !0;
		case "number": return typeof e.value == "number" && Number.isFinite(e.value) ? Qi(z(e.value, t, 6)) : "";
		case "choice": return typeof e.value == "string" ? e.value : "";
		default: return;
	}
}
function ta(e, t) {
	let n = {};
	for (let r of e.pages) {
		let e = {};
		for (let n of qi(r)) {
			let r = ea(n, t);
			r !== void 0 && (e[n.key] = r);
		}
		n[r.id] = e;
	}
	return n;
}
function na(e, t) {
	switch (Y(e)) {
		case "boolean": return typeof t == "boolean";
		case "number":
		case "choice": return typeof t == "string";
		default: return !1;
	}
}
function ra(e, t, n) {
	if (t === void 0 || n === void 0) return t === n;
	if (typeof t == "string" && typeof n == "string") {
		if (Y(e) !== "number") return t === n;
		let r = $i(t), i = $i(n);
		if (r.kind === "value" && i.kind === "value") return r.value === i.value;
		let a = (e) => e.kind === "invalid" || e.kind === "ambiguous";
		return a(r) || a(i) ? t.trim() === n.trim() : r.kind === i.kind;
	}
	return t === n;
}
function ia(e, t) {
	let n = qi(e), r = (e) => {
		let r = n.find((t) => t.key === e);
		return t[e] ?? (r === void 0 ? void 0 : ea(r, "en"));
	};
	return n.filter((e) => e.when.every((e) => r(e.field) === e.value));
}
function aa(e, t) {
	let n = {}, r = {};
	for (let i of ia(e, t)) {
		let e = Y(i);
		if (e === "unsupported") continue;
		let a = t[i.key] ?? ea(i, "en");
		if (e === "boolean") n[i.key] = a === !0;
		else if (e === "choice") typeof a == "string" && a !== "" ? n[i.key] = a : i.value !== null && (r[i.key] = "empty");
		else {
			let e = $i(typeof a == "string" ? a : "");
			e.kind === "value" ? n[i.key] = e.value : r[i.key] = e.kind === "invalid" ? "not_a_number" : e.kind === "ambiguous" ? "ambiguous" : "empty";
		}
	}
	return {
		values: n,
		problems: r
	};
}
function oa(e, t, n) {
	let r = [];
	for (let i of e.pages) {
		let e = new Set(ia(i, t[i.id] ?? {}));
		for (let a of i.sections) for (let o of a.fields) {
			if (!e.has(o) || Y(o) === "unsupported") continue;
			let s = t[i.id]?.[o.key];
			s !== void 0 && !ra(o, s, n[i.id]?.[o.key]) && r.push({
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
function sa(e, t, n, r) {
	let i = ta(e, n), a = Object.fromEntries(Object.entries(i).map(([e, t]) => [e, { ...t }])), o = [], s = r !== void 0 && r !== e.unit;
	for (let n of t) {
		if (s && Y(n.field) === "number" && Yi(n.field) === r) {
			o.push(n);
			continue;
		}
		let t = e.pages.find((e) => e.id === n.page)?.sections.flatMap((e) => e.fields).find((e) => e.key === n.field.key), i = a[n.page];
		t !== void 0 && i !== void 0 && t.key in i && na(t, n.value) ? i[t.key] = n.value : o.push(n);
	}
	return {
		baseline: i,
		drafts: a,
		lost: o
	};
}
function ca(e, t, n) {
	return ia(e, t[e.id] ?? {}).some((r) => Y(r) !== "unsupported" && !ra(r, t[e.id]?.[r.key], n[e.id]?.[r.key]));
}
function la(e, t, n) {
	if (typeof t == "boolean") return n(t ? "dashboard.settings.on" : "dashboard.settings.off");
	let r = (Y(e) === "choice" ? ((t) => Ji(e).find((e) => e.value === t)?.label ?? t)(t) : t).trim();
	return r === "" ? n("dashboard.settings.empty_value") : r;
}
function ua(e, t) {
	return t("dashboard.settings.lost_item", {
		page: e.pageTitle,
		name: e.section === "" ? e.field.name : `${e.section}: ${e.field.name}`,
		value: la(e.field, e.value, t)
	});
}
var da = "/vtherm_zone_boiler_demand_frontend/", fa = /^!\[([^\[\]]*)\]\(([^()\s]+)\)$/;
function pa(e) {
	let [, t, n] = fa.exec(e) ?? [];
	return t === void 0 || n === void 0 ? null : n.startsWith(da) && n.endsWith(".svg") && !n.includes("..") ? {
		text: t,
		bold: !1,
		picture: n
	} : null;
}
function ma(e) {
	return e.split(/\n\s*\n/).filter((e) => e.trim() !== "").map((e) => {
		let t = [], n = e.trim(), r = pa(n);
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
function ha(e, t, n) {
	let r = ma(e);
	return r.length === 0 ? E : C`<div class=${t} id=${n ?? E}>
    ${r.map((e) => {
		let [t] = e;
		return t?.picture === void 0 ? C`<p>${e.map((e) => e.bold ? C`<strong>${e.text}</strong>` : e.text)}</p>` : C`<img src=${t.picture} alt=${t.text} loading="lazy" />`;
	})}
  </div>`;
}
var ga = [pi, g`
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
  `], _a = class extends k {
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
		return P(this.language, this.current);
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
		if (e === void 0) throw new q("hass");
		return Gi(await e.callWS({
			type: Li,
			language: this.langNow()
		}));
	}
	typed() {
		return this.view === void 0 ? [] : oa(this.view, this.drafts, this.baseline);
	}
	anyChanged() {
		let e = this.view;
		return e !== void 0 && e.pages.some((e) => this.changed(e));
	}
	changed(e) {
		return ca(e, this.drafts, this.baseline);
	}
	adopt(e, t) {
		let n = sa(e, t, this.langNow(), this.view?.unit);
		if (n.lost.length > 0) {
			let e = this.t();
			this.banner = {
				kind: "warning",
				text: e("dashboard.settings.lost"),
				list: n.lost.map((t) => ua(t, e))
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
		let t = Ht(e);
		typeof t == "string" && Vt.includes(t) ? this.load = "not_running" : t === "unauthorized" ? this.load = "unauthorized" : this.view === void 0 ? this.load = "unreadable" : this.banner = {
			kind: "error",
			text: this.t()("dashboard.settings.reread_failed")
		};
	}
	t() {
		return F(this.langNow());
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
		}, this.errors = X(this.errors, e.id), this.notes = X(this.notes, e.id));
	}
	async save(e) {
		let t = this.current, n = this.view;
		if (t === void 0 || n === void 0 || this.busy()) return;
		let r = this.t(), { values: i, problems: a } = aa(e, this.drafts[e.id] ?? {});
		if (Object.keys(a).length > 0) {
			let t = Object.fromEntries(Object.entries(a).map(([e, t]) => [e, r(t === "empty" ? "dashboard.settings.empty" : t === "ambiguous" ? "dashboard.settings.ambiguous" : "dashboard.settings.not_a_number")]));
			this.errors = {
				...this.errors,
				[e.id]: {
					top: [r("dashboard.settings.page_refused")],
					fields: t
				}
			}, this.notes = X(this.notes, e.id), this.focusError(e.id);
			return;
		}
		this.errors = X(this.errors, e.id), this.notes = X(this.notes, e.id), this.banner = void 0, this.saving = e.id;
		let o = this.generation, s;
		try {
			s = Ki(await t.callWS({
				type: Ri,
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
			i = Gi(t);
		} catch (e) {
			if (!(e instanceof q)) throw e;
		}
		i !== void 0 && this.adopt(i, n), this.errors = X(this.errors, e.id), this.notes = {
			...this.notes,
			[e.id]: r
		}, i === void 0 && (this.drafts = {
			...this.drafts,
			[e.id]: { ...this.baseline[e.id] ?? {} }
		}, await this.reread());
	}
	refused(e, t) {
		let n = this.t(), r = new Set(ia(e, this.drafts[e.id] ?? {}).map((e) => e.key)), i = {}, a = [n("dashboard.settings.page_refused")];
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
		let n = this.t(), r = Ht(t);
		if (r === "changed") {
			let e = this.typed();
			await this.reread(!1) ? this.banner = {
				kind: "warning",
				text: n("dashboard.settings.changed"),
				list: e.length === 0 ? [] : e.map((e) => ua(e, n))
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
		} else typeof r == "string" && Vt.includes(r) ? this.load = "not_running" : this.notes = r === "unauthorized" ? {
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
			s === "number" && Yi(n) !== "" ? `${a}-u` : "",
			o === void 0 ? "" : `${a}-e`
		].filter((e) => e !== "").join(" "), l = this.busy(), u = ha(n.description, "texts description", `${a}-d`), d = o === void 0 ? E : C`<p class="error" id="${a}-e" role="alert">${o}</p>`, f = this.drafts[e.id]?.[n.key];
		switch (s) {
			case "boolean": return C`<div class="field" data-field=${n.key}>
          <label class="tick"
            ><input
              type="checkbox"
              role="switch"
              id=${a}
              aria-describedby=${c || E}
              .checked=${ki(f === !0)}
              ?disabled=${l}
              @change=${(t) => this.edit(e, n.key, t.target.checked)}
            /><span class="name">${n.name}</span></label
          >
          ${u} ${d}
        </div>`;
			case "number": {
				let t = Yi(n);
				return C`<div class="field" data-field=${n.key}>
          <label class="name" for=${a}>${n.name}</label>
          <div class="row">
            <input
              type="text"
              id=${a}
              inputmode="decimal"
              autocomplete="off"
              spellcheck="false"
              aria-describedby=${c || E}
              aria-invalid=${o === void 0 ? "false" : "true"}
              .value=${ki(typeof f == "string" ? f : "")}
              ?disabled=${l}
              @input=${(t) => this.edit(e, n.key, t.target.value)}
            />
            ${t === "" ? E : C`<span class="unit" id="${a}-u">${t}</span>`}
          </div>
          ${u} ${d}
        </div>`;
			}
			case "choice": return C`<div class="field" data-field=${n.key}>
          <fieldset aria-describedby=${c || E}>
            <legend>${n.name}${f === "" ? C` <span class="hint">(${i("dashboard.settings.choose")})</span>` : E}</legend>
            ${Ji(n).map((t, r) => C`<label class="choice"
                ><input
                  type="radio"
                  name=${a}
                  id="${a}-${r}"
                  .checked=${ki(f === t.value)}
                  ?disabled=${l}
                  @change=${() => this.edit(e, n.key, t.value)}
                /><span>${t.label}</span></label
              >`)}
          </fieldset>
          ${u} ${d}
        </div>`;
			default: return C`<div class="field readonly" data-field=${n.key}>
          <span class="name">${n.name}</span>
          <span class="value">${typeof n.value == "string" || typeof n.value == "number" || typeof n.value == "boolean" ? String(n.value) : "—"}</span>
          <span class="description">${i("dashboard.settings.read_only")}</span>
          ${u}
        </div>`;
		}
	}
	noteView(e) {
		return C`<div class="note ${e.kind}" role=${e.kind === "error" ? "alert" : "status"}>
      <p>${e.text}</p>
      ${e.list === void 0 || e.list.length === 0 ? E : C`<ul>${e.list.map((e) => C`<li>${e}</li>`)}</ul>`}
    </div>`;
	}
	card(e, t, n) {
		let r = this.errors[e.id], i = this.notes[e.id], a = this.changed(e), o = this.saving === e.id, s = `h${t}`, c = 0, l = new Set(ia(e, this.drafts[e.id] ?? {}));
		return C`<section class="card" data-page=${e.id} aria-labelledby=${s}>
      <h3 id=${s}>${e.title}</h3>
      ${ha(e.description, "texts secondary")}
      ${r === void 0 ? E : r.top.map((e) => C`<p class="error" role="alert">${e}</p>`)}
      ${e.sections.map((r) => C`<div class="section" data-section=${r.id ?? E}>
          ${r.name === "" ? E : C`<h4>${r.name}</h4>`} ${ha(r.description, "texts secondary")}
          ${r.fields.map((r) => {
			let i = c++;
			return l.has(r) ? this.fieldView(e, t, r, i, n) : E;
		})}
        </div>`)}
      ${a ? C`<p class="unsaved">${n("dashboard.settings.unsaved")}</p>` : E}
      ${i === void 0 ? E : this.noteView(i)}
      ${qi(e).length === 0 ? E : C`<div class="actions">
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
		let e = this.t(), t = C`<div class="actions">
      <button type="button" data-action="retry" ?disabled=${this.reading} @click=${() => void this.retry()}>${e("dashboard.settings.retry")}</button>
    </div>`;
		switch (this.load) {
			case "loading": return C`<div class="page"><p class="grey">${e("dashboard.loading")}</p></div>`;
			case "not_running": return C`<div class="page">${W({
				icon: "warning",
				text: e("dashboard.not_running"),
				tone: "warning"
			})}${t}</div>`;
			case "unauthorized": return C`<div class="page">${W({
				icon: "warning",
				text: e("dashboard.settings.unauthorized"),
				tone: "warning"
			})}</div>`;
			case "unreadable": return C`<div class="page"><p class="grey" role="status">${e("dashboard.settings.unreadable")}</p>${t}</div>`;
		}
		let n = this.view;
		return n === void 0 ? C`<div class="page"></div>` : C`<div class=${this.narrow ? "page narrow" : "page"}>
      ${this.banner === void 0 ? E : this.noteView(this.banner)}
      ${n.pages.map((t, n) => this.card(t, n, e))}
    </div>`;
	}
	static {
		this.styles = ga;
	}
};
function X(e, t) {
	if (!(t in e)) return e;
	let n = { ...e };
	return delete n[t], n;
}
function va() {
	customElements.get("vtherm-zone-boiler-demand-settings") || customElements.define(Ii, _a);
}
var ya = "vtherm_zone_boiler_demand.tab", ba = "core_complements.top.complements", xa = [{
	name: "overview",
	icon: "mdi:chart-line",
	component: yi
}, {
	name: "settings",
	icon: "mdi:cog-outline",
	component: Ii
}], Sa = (e) => `${ya}.${e}`, Ca = xa.map((e, t) => ({
	id: Sa(e.name),
	tab: ya,
	title: `dashboard.tab.${e.name}`,
	icon: e.icon,
	component: e.component,
	placement: t === 0 ? { first: !0 } : { after: Sa(xa[t - 1]?.name ?? "") }
})), wa = {
	top_tab: [{
		id: ya,
		title: "dashboard.tab.title",
		icon: "mdi:home-thermometer-outline",
		placement: { before: ba }
	}],
	tab_page: Ca
}, Ta = ge(Zt, { pl: Qt.pl });
on(Ta);
var { t: Ea } = Ta, Da = [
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
function Oa(e) {
	return Da.find((t) => t.id === e)?.kind ?? "warning";
}
function Z(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function Q(e) {
	return Z(e) ? e : {};
}
function ka(e) {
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
	return Da.filter((e) => a[e.id]).map((e) => e.id);
}
function Aa(e, t) {
	let n = Z(e.entities) ? e.entities[t] : void 0;
	return Z(n) && typeof n.platform == "string" ? n.platform : void 0;
}
function ja(e, t, n) {
	if (!t.startsWith("climate.")) return !1;
	let r = Aa(e, t);
	if (r !== void 0) return r === _e;
	let i = Q(n.attributes);
	return Z(i.specific_states) && typeof Q(i.configuration).is_used_by_central_boiler == "boolean";
}
function Ma(e, t) {
	let n = Z(e.entities) ? e.entities[t] : void 0, r = Z(n) ? n.device_id : void 0;
	if (typeof r != "string" || !Z(e.devices)) return null;
	let i = e.devices[r], a = Z(i) ? i.identifiers : void 0;
	if (!Array.isArray(a)) return null;
	for (let e of a) if (Array.isArray(e) && e[0] === "versatile_thermostat" && typeof e[1] == "string") return e[1];
	return null;
}
function Na(e, t) {
	return e === "unavailable" || e === "unknown" ? "unavailable" : e === "off" ? "off" : t.hvac_action === "heating" ? "heating" : "idle";
}
var Pa = new Intl.Collator("en");
function Fa(e, t, n) {
	let r = Q(n.attributes), i = Na(typeof n.state == "string" ? n.state : "unavailable", r), a = r.friendly_name;
	return {
		entityId: t,
		entryId: Ma(e, t),
		title: typeof a == "string" && a.trim() !== "" ? a : t,
		condition: i,
		alerts: i === "unavailable" ? [] : ka(r)
	};
}
function Ia(e) {
	if (!Z(e) || !Z(e.states)) return [];
	let t = [];
	for (let [n, r] of Object.entries(e.states)) if (Z(r) && ja(e, n, r)) try {
		t.push(Fa(e, n, r));
	} catch {}
	return t.sort((e, t) => Pa.compare(e.title, t.title) || (e.entityId < t.entityId ? -1 : +(e.entityId > t.entityId)));
}
// src/zones_tile.ts
var La = "vtherm-zone-boiler-demand-zones", Ra = new Intl.Collator("en");
function za(e, t) {
	return new Intl.NumberFormat(R(t), {
		maximumFractionDigits: 2,
		useGrouping: !1
	}).format(e);
}
function Ba(e, t, n) {
	let r = e(t, n);
	return r === t ? null : r;
}
function Va(e, t, n) {
	let r = cn(e, n), i = { count: za(e, n) };
	return Ba(t, `dashboard.tile.thermostats.${r}`, i) ?? Ba(t, "dashboard.tile.thermostats.other", i) ?? i.count;
}
function Ha(e) {
	if (e.kind !== "view") return null;
	let t = e.view;
	return t.answer === "defer" || t.reason === "evaluation_failed" ? null : t;
}
function Ua(e, t, n) {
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
function Wa(e, t, n) {
	if (e.condition === "off" || e.condition === "unavailable") return e.condition;
	let r = e.entryId === null ? void 0 : t.get(e.entryId);
	if (r === void 0) return e.entryId !== null && n.has(e.entryId) ? "none" : "unknown";
	if ((r.points ?? 0) > 0 || r.member !== null) return "full";
	let i = r.role === "unreadable" || r.role === "unsure" || r.role === "opening_unknown";
	return r.state === null || i ? "unknown" : "none";
}
var Ga = [
	"full",
	"none",
	"unknown",
	"off",
	"unavailable"
], Ka = [
	"heating",
	"idle",
	"off",
	"unavailable"
];
function qa(e) {
	let t = /* @__PURE__ */ new Map();
	for (let n of e?.zones ?? []) t.set(n.id, n);
	return t;
}
function Ja(e, t, n, r) {
	let i = /* @__PURE__ */ new Map(), a = new Set(t?.others ?? []);
	for (let r of e) {
		let e = t === null ? r.condition : Wa(r, n, a);
		i.set(e, (i.get(e) ?? 0) + 1);
	}
	return (t === null ? Ka : Ga).filter((e) => (i.get(e) ?? 0) > 0).map((e) => ({
		kind: e,
		count: i.get(e) ?? 0,
		label: r(`dashboard.tile.state.${e}`)
	}));
}
function Ya(e, t, n) {
	let r = [];
	for (let i of e) {
		let e = (i.entryId === null ? void 0 : t.get(i.entryId))?.title ?? i.title;
		for (let t of i.alerts) {
			let a = Ba(n, `dashboard.tile.alert.${t}`);
			a !== null && r.push({
				entityId: i.entityId,
				kind: Oa(t),
				id: t,
				zone: e,
				alert: a
			});
		}
	}
	let i = (e) => e.kind === "error" ? 0 : 1;
	return r.sort((e, t) => i(e) - i(t) || Ra.compare(e.zone, t.zone));
}
function Xa(e, t, n, r) {
	let i = Ha(e), a = qa(i), o = Ja(t, i, a, n), s = t.filter((e) => e.condition === "heating").length, c = o.length === 0 ? null : n("dashboard.tile.bar", { parts: o.map((e) => n("dashboard.tile.count_item", {
		label: e.label,
		n: e.count
	})).join(", ") });
	return {
		title: n("dashboard.tile.title"),
		head: t.length === 0 ? n("dashboard.tile.none") : n("dashboard.tile.head", {
			total: Va(t.length, n, r),
			heating: s
		}),
		segments: o,
		barLabel: c,
		note: Ua(e, i, n),
		alerts: Ya(t, a, n)
	};
}
var Za = {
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
function Qa(e) {
	return C`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${Za[e].map((e) => w`<path d=${e}></path>`)}</svg>`;
}
var $a = g`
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
`, eo = class extends k {
	static {
		this.properties = {
			narrow: { attribute: !1 },
			language: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.thermostats = [], this.thermostatsKey = "[]", this.poll = new Ut(this), this.narrow = !1, this.language = void 0;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = P(this.language, this.current);
		this.current = e;
		let n = Ia(e), r = JSON.stringify(n), i = r !== this.thermostatsKey || P(this.language, e) !== t;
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
		let e = P(this.language, this.current), t = F(e), n = Xa(this.poll.shown, this.thermostats, t, e);
		return C`
      <h3>${n.title}</h3>
      <div class="stack">
        <p class="head">${n.head}</p>
        ${n.barLabel === null ? E : C`
              <div class="bar" role="img" aria-label=${n.barLabel}>
                ${n.segments.map((e) => C`<span class="part ${e.kind}" style=${`flex: ${e.count} 1 0`}></span>`)}
              </div>
              <ul class="legend" aria-hidden="true">
                ${n.segments.map((e) => C`<li><span class="swatch ${e.kind}"></span>${e.label} ${e.count}</li>`)}
              </ul>
            `}
        ${n.note === null ? E : C`<p class="small ${n.note.tone === "warning" ? "warning-note" : "grey"}">${n.note.text}</p>`}
        ${n.alerts.length === 0 ? E : C`<ul class="alerts" aria-label=${t("dashboard.tile.alerts")}>
              ${n.alerts.map((e) => C`<li>
                  <button
                    type="button"
                    class="alert ${e.kind}"
                    title=${t("dashboard.tile.alert_open")}
                    @click=${() => this.open(e.entityId)}
                  >
                    ${Qa(e.kind)}<span class="text">${e.zone}: ${e.alert}</span>
                  </button>
                </li>`)}
            </ul>`}
      </div>
    `;
	}
	static {
		this.styles = $a;
	}
}, $ = "vtherm_zone_boiler_demand", to = `${$}.widget.house`, no = `${$}.widget.zone`, ro = `${$}.remove.boiler_power`, io = `${$}.widget.zones`, ao = "core.widget.summary", oo = "core_central_boiler.widget.boiler", so = "core_central_boiler.widget.boiler_power", co = "core_central_boiler.widget.thermostat", lo = {
	id: $,
	translations: Ta,
	contributions: {
		global_widget: [
			{
				id: to,
				component: Ai,
				size: { columns: "full" },
				placement: { replace: oo }
			},
			{
				id: ro,
				placement: { remove: so }
			},
			{
				id: io,
				component: La,
				size: {
					columns: 1,
					rows: 2
				},
				placement: { replace: ao }
			}
		],
		thermostat_widget: [{
			id: no,
			component: ji,
			size: {
				columns: 1,
				rows: 2
			},
			placement: { replace: co }
		}],
		...wa
	}
};
function uo() {
	customElements.get("vtherm-zone-boiler-demand-house") || customElements.define(Ai, Pi), customElements.get("vtherm-zone-boiler-demand-zone") || customElements.define(ji, Fi), customElements.get("vtherm-zone-boiler-demand-zones") || customElements.define(La, eo), Si(), va();
}
uo(), ue(lo);
export { to as HOUSE_ID, $ as PLUGIN_ID, ro as REMOVE_BOILER_POWER_ID, oo as VT_BOILER_ID, so as VT_BOILER_POWER_ID, ao as VT_SUMMARY_ID, co as VT_THERMOSTAT_ID, io as ZONES_ID, no as ZONE_ID, uo as defineElements, lo as definition };
