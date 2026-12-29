// node_modules/@lit/reactive-element/css-tag.js
var e = globalThis, t = e.ShadowRoot && (e.ShadyCSS === void 0 || e.ShadyCSS.nativeShadow) && "adoptedStyleSheets" in Document.prototype && "replace" in CSSStyleSheet.prototype, n = Symbol(), r = /* @__PURE__ */ new WeakMap(), i = class {
	constructor(e, t, r) {
		if (this._$cssResult$ = !0, r !== n) throw Error("CSSResult is not constructable. Use `unsafeCSS` or `css` instead.");
		this.cssText = e, this.t = t;
	}
	get styleSheet() {
		let e = this.o, n = this.t;
		if (t && e === void 0) {
			let t = n !== void 0 && n.length === 1;
			t && (e = r.get(n)), e === void 0 && ((this.o = e = new CSSStyleSheet()).replaceSync(this.cssText), t && r.set(n, e));
		}
		return e;
	}
	toString() {
		return this.cssText;
	}
}, a = (e) => new i(typeof e == "string" ? e : e + "", void 0, n), o = (e, ...t) => new i(e.length === 1 ? e[0] : t.reduce((t, n, r) => t + ((e) => {
	if (!0 === e._$cssResult$) return e.cssText;
	if (typeof e == "number") return e;
	throw Error("Value passed to 'css' function must be a 'css' function result: " + e + ". Use 'unsafeCSS' to pass non-literal values, but take care to ensure page security.");
})(n) + e[r + 1], e[0]), e, n), s = (n, r) => {
	if (t) n.adoptedStyleSheets = r.map((e) => e instanceof CSSStyleSheet ? e : e.styleSheet);
	else for (let t of r) {
		let r = document.createElement("style"), i = e.litNonce;
		i !== void 0 && r.setAttribute("nonce", i), r.textContent = t.cssText, n.appendChild(r);
	}
}, c = t ? (e) => e : (e) => e instanceof CSSStyleSheet ? ((e) => {
	let t = "";
	for (let n of e.cssRules) t += n.cssText;
	return a(t);
})(e) : e, { is: l, defineProperty: u, getOwnPropertyDescriptor: d, getOwnPropertyNames: f, getOwnPropertySymbols: p, getPrototypeOf: m } = Object, h = globalThis, ee = h.trustedTypes, te = ee ? ee.emptyScript : "", ne = h.reactiveElementPolyfillSupport, g = (e, t) => e, re = {
	toAttribute(e, t) {
		switch (t) {
			case Boolean:
				e = e ? te : null;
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
}, ie = (e, t) => !l(e, t), ae = {
	attribute: !0,
	type: String,
	converter: re,
	reflect: !1,
	useDefault: !1,
	hasChanged: ie
};
Symbol.metadata ??= Symbol("metadata"), h.litPropertyMetadata ??= /* @__PURE__ */ new WeakMap();
var _ = class extends HTMLElement {
	static addInitializer(e) {
		this._$Ei(), (this.l ??= []).push(e);
	}
	static get observedAttributes() {
		return this.finalize(), this._$Eh && [...this._$Eh.keys()];
	}
	static createProperty(e, t = ae) {
		if (t.state && (t.attribute = !1), this._$Ei(), this.prototype.hasOwnProperty(e) && ((t = Object.create(t)).wrapped = !0), this.elementProperties.set(e, t), !t.noAccessor) {
			let n = Symbol(), r = this.getPropertyDescriptor(e, n, t);
			r !== void 0 && u(this.prototype, e, r);
		}
	}
	static getPropertyDescriptor(e, t, n) {
		let { get: r, set: i } = d(this.prototype, e) ?? {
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
		return this.elementProperties.get(e) ?? ae;
	}
	static _$Ei() {
		if (this.hasOwnProperty(g("elementProperties"))) return;
		let e = m(this);
		e.finalize(), e.l !== void 0 && (this.l = [...e.l]), this.elementProperties = new Map(e.elementProperties);
	}
	static finalize() {
		if (this.hasOwnProperty(g("finalized"))) return;
		if (this.finalized = !0, this._$Ei(), this.hasOwnProperty(g("properties"))) {
			let e = this.properties, t = [...f(e), ...p(e)];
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
			for (let e of n) t.unshift(c(e));
		} else e !== void 0 && t.push(c(e));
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
		return s(e, this.constructor.elementStyles), e;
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
			let i = (n.converter?.toAttribute === void 0 ? re : n.converter).toAttribute(t, n.type);
			this._$Em = e, i == null ? this.removeAttribute(r) : this.setAttribute(r, i), this._$Em = null;
		}
	}
	_$AK(e, t) {
		let n = this.constructor, r = n._$Eh.get(e);
		if (r !== void 0 && this._$Em !== r) {
			let e = n.getPropertyOptions(r), i = typeof e.converter == "function" ? { fromAttribute: e.converter } : e.converter?.fromAttribute === void 0 ? re : e.converter;
			this._$Em = r;
			let a = i.fromAttribute(t, e.type);
			this[r] = a ?? this._$Ej?.get(r) ?? a, this._$Em = null;
		}
	}
	requestUpdate(e, t, n, r = !1, i) {
		if (e !== void 0) {
			let a = this.constructor;
			if (!1 === r && (i = this[e]), n ??= a.getPropertyOptions(e), !((n.hasChanged ?? ie)(i, t) || n.useDefault && n.reflect && i === this._$Ej?.get(e) && !this.hasAttribute(a._$Eu(e, n)))) return;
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
_.elementStyles = [], _.shadowRootOptions = { mode: "open" }, _[g("elementProperties")] = /* @__PURE__ */ new Map(), _[g("finalized")] = /* @__PURE__ */ new Map(), ne?.({ ReactiveElement: _ }), (h.reactiveElementVersions ??= []).push("2.1.2");
// node_modules/lit-html/lit-html.js
var oe = globalThis, se = (e) => e, ce = oe.trustedTypes, le = ce ? ce.createPolicy("lit-html", { createHTML: (e) => e }) : void 0, ue = "$lit$", v = `lit$${Math.random().toFixed(9).slice(2)}$`, de = "?" + v, fe = `<${de}>`, y = document, b = () => y.createComment(""), x = (e) => e === null || typeof e != "object" && typeof e != "function", pe = Array.isArray, me = (e) => pe(e) || typeof e?.[Symbol.iterator] == "function", he = "[ 	\n\f\r]", S = /<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g, ge = /-->/g, _e = />/g, C = RegExp(`>|${he}(?:([^\\s"'>=/]+)(${he}*=${he}*(?:[^ \t\n\f\r"'\`<>=]|("|')|))|$)`, "g"), ve = /'/g, ye = /"/g, be = /^(?:script|style|textarea|title)$/i, xe = (e) => (t, ...n) => ({
	_$litType$: e,
	strings: t,
	values: n
}), w = xe(1), T = xe(2), E = Symbol.for("lit-noChange"), D = Symbol.for("lit-nothing"), Se = /* @__PURE__ */ new WeakMap(), O = y.createTreeWalker(y, 129);
function Ce(e, t) {
	if (!pe(e) || !e.hasOwnProperty("raw")) throw Error("invalid template strings array");
	return le === void 0 ? t : le.createHTML(t);
}
var we = (e, t) => {
	let n = e.length - 1, r = [], i, a = t === 2 ? "<svg>" : t === 3 ? "<math>" : "", o = S;
	for (let t = 0; t < n; t++) {
		let n = e[t], s, c, l = -1, u = 0;
		for (; u < n.length && (o.lastIndex = u, c = o.exec(n), c !== null);) u = o.lastIndex, o === S ? c[1] === "!--" ? o = ge : c[1] === void 0 ? c[2] === void 0 ? c[3] !== void 0 && (o = C) : (be.test(c[2]) && (i = RegExp("</" + c[2], "g")), o = C) : o = _e : o === C ? c[0] === ">" ? (o = i ?? S, l = -1) : c[1] === void 0 ? l = -2 : (l = o.lastIndex - c[2].length, s = c[1], o = c[3] === void 0 ? C : c[3] === "\"" ? ye : ve) : o === ye || o === ve ? o = C : o === ge || o === _e ? o = S : (o = C, i = void 0);
		let d = o === C && e[t + 1].startsWith("/>") ? " " : "";
		a += o === S ? n + fe : l >= 0 ? (r.push(s), n.slice(0, l) + ue + n.slice(l) + v + d) : n + v + (l === -2 ? t : d);
	}
	return [Ce(e, a + (e[n] || "<?>") + (t === 2 ? "</svg>" : t === 3 ? "</math>" : "")), r];
}, Te = class e {
	constructor({ strings: t, _$litType$: n }, r) {
		let i;
		this.parts = [];
		let a = 0, o = 0, s = t.length - 1, c = this.parts, [l, u] = we(t, n);
		if (this.el = e.createElement(l, r), O.currentNode = this.el.content, n === 2 || n === 3) {
			let e = this.el.content.firstChild;
			e.replaceWith(...e.childNodes);
		}
		for (; (i = O.nextNode()) !== null && c.length < s;) {
			if (i.nodeType === 1) {
				if (i.hasAttributes()) for (let e of i.getAttributeNames()) if (e.endsWith(ue)) {
					let t = u[o++], n = i.getAttribute(e).split(v), r = /([.?@])?(.*)/.exec(t);
					c.push({
						type: 1,
						index: a,
						name: r[2],
						strings: n,
						ctor: r[1] === "." ? Oe : r[1] === "?" ? ke : r[1] === "@" ? Ae : A
					}), i.removeAttribute(e);
				} else e.startsWith(v) && (c.push({
					type: 6,
					index: a
				}), i.removeAttribute(e));
				if (be.test(i.tagName)) {
					let e = i.textContent.split(v), t = e.length - 1;
					if (t > 0) {
						i.textContent = ce ? ce.emptyScript : "";
						for (let n = 0; n < t; n++) i.append(e[n], b()), O.nextNode(), c.push({
							type: 2,
							index: ++a
						});
						i.append(e[t], b());
					}
				}
			} else if (i.nodeType === 8) {
				if (i.data === de) c.push({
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
function k(e, t, n = e, r) {
	if (t === E) return t;
	let i = r === void 0 ? n._$Cl : n._$Co?.[r], a = x(t) ? void 0 : t._$litDirective$;
	return i?.constructor !== a && (i?._$AO?.(!1), a === void 0 ? i = void 0 : (i = new a(e), i._$AT(e, n, r)), r === void 0 ? n._$Cl = i : (n._$Co ??= [])[r] = i), i !== void 0 && (t = k(e, i._$AS(e, t.values), i, r)), t;
}
var Ee = class {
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
		O.currentNode = r;
		let i = O.nextNode(), a = 0, o = 0, s = n[0];
		for (; s !== void 0;) {
			if (a === s.index) {
				let t;
				s.type === 2 ? t = new De(i, i.nextSibling, this, e) : s.type === 1 ? t = new s.ctor(i, s.name, s.strings, this, e) : s.type === 6 && (t = new je(i, this, e)), this._$AV.push(t), s = n[++o];
			}
			a !== s?.index && (i = O.nextNode(), a++);
		}
		return O.currentNode = y, r;
	}
	p(e) {
		let t = 0;
		for (let n of this._$AV) n !== void 0 && (n.strings === void 0 ? n._$AI(e[t]) : (n._$AI(e, n, t), t += n.strings.length - 2)), t++;
	}
}, De = class e {
	get _$AU() {
		return this._$AM?._$AU ?? this._$Cv;
	}
	constructor(e, t, n, r) {
		this.type = 2, this._$AH = D, this._$AN = void 0, this._$AA = e, this._$AB = t, this._$AM = n, this.options = r, this._$Cv = r?.isConnected ?? !0;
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
		e = k(this, e, t), x(e) ? e === D || e == null || e === "" ? (this._$AH !== D && this._$AR(), this._$AH = D) : e !== this._$AH && e !== E && this._(e) : e._$litType$ === void 0 ? e.nodeType === void 0 ? me(e) ? this.k(e) : this._(e) : this.T(e) : this.$(e);
	}
	O(e) {
		return this._$AA.parentNode.insertBefore(e, this._$AB);
	}
	T(e) {
		this._$AH !== e && (this._$AR(), this._$AH = this.O(e));
	}
	_(e) {
		this._$AH !== D && x(this._$AH) ? this._$AA.nextSibling.data = e : this.T(y.createTextNode(e)), this._$AH = e;
	}
	$(e) {
		let { values: t, _$litType$: n } = e, r = typeof n == "number" ? this._$AC(e) : (n.el === void 0 && (n.el = Te.createElement(Ce(n.h, n.h[0]), this.options)), n);
		if (this._$AH?._$AD === r) this._$AH.p(t);
		else {
			let e = new Ee(r, this), n = e.u(this.options);
			e.p(t), this.T(n), this._$AH = e;
		}
	}
	_$AC(e) {
		let t = Se.get(e.strings);
		return t === void 0 && Se.set(e.strings, t = new Te(e)), t;
	}
	k(t) {
		pe(this._$AH) || (this._$AH = [], this._$AR());
		let n = this._$AH, r, i = 0;
		for (let a of t) i === n.length ? n.push(r = new e(this.O(b()), this.O(b()), this, this.options)) : r = n[i], r._$AI(a), i++;
		i < n.length && (this._$AR(r && r._$AB.nextSibling, i), n.length = i);
	}
	_$AR(e = this._$AA.nextSibling, t) {
		for (this._$AP?.(!1, !0, t); e !== this._$AB;) {
			let t = se(e).nextSibling;
			se(e).remove(), e = t;
		}
	}
	setConnected(e) {
		this._$AM === void 0 && (this._$Cv = e, this._$AP?.(e));
	}
}, A = class {
	get tagName() {
		return this.element.tagName;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	constructor(e, t, n, r, i) {
		this.type = 1, this._$AH = D, this._$AN = void 0, this.element = e, this.name = t, this._$AM = r, this.options = i, n.length > 2 || n[0] !== "" || n[1] !== "" ? (this._$AH = Array(n.length - 1).fill(/* @__PURE__ */ new String()), this.strings = n) : this._$AH = D;
	}
	_$AI(e, t = this, n, r) {
		let i = this.strings, a = !1;
		if (i === void 0) e = k(this, e, t, 0), a = !x(e) || e !== this._$AH && e !== E, a && (this._$AH = e);
		else {
			let r = e, o, s;
			for (e = i[0], o = 0; o < i.length - 1; o++) s = k(this, r[n + o], t, o), s === E && (s = this._$AH[o]), a ||= !x(s) || s !== this._$AH[o], s === D ? e = D : e !== D && (e += (s ?? "") + i[o + 1]), this._$AH[o] = s;
		}
		a && !r && this.j(e);
	}
	j(e) {
		e === D ? this.element.removeAttribute(this.name) : this.element.setAttribute(this.name, e ?? "");
	}
}, Oe = class extends A {
	constructor() {
		super(...arguments), this.type = 3;
	}
	j(e) {
		this.element[this.name] = e === D ? void 0 : e;
	}
}, ke = class extends A {
	constructor() {
		super(...arguments), this.type = 4;
	}
	j(e) {
		this.element.toggleAttribute(this.name, !!e && e !== D);
	}
}, Ae = class extends A {
	constructor(e, t, n, r, i) {
		super(e, t, n, r, i), this.type = 5;
	}
	_$AI(e, t = this) {
		if ((e = k(this, e, t, 0) ?? D) === E) return;
		let n = this._$AH, r = e === D && n !== D || e.capture !== n.capture || e.once !== n.once || e.passive !== n.passive, i = e !== D && (n === D || r);
		r && this.element.removeEventListener(this.name, this, n), i && this.element.addEventListener(this.name, this, e), this._$AH = e;
	}
	handleEvent(e) {
		typeof this._$AH == "function" ? this._$AH.call(this.options?.host ?? this.element, e) : this._$AH.handleEvent(e);
	}
}, je = class {
	constructor(e, t, n) {
		this.element = e, this.type = 6, this._$AN = void 0, this._$AM = t, this.options = n;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	_$AI(e) {
		k(this, e);
	}
}, Me = oe.litHtmlPolyfillSupport;
Me?.(Te, De), (oe.litHtmlVersions ??= []).push("3.3.3");
var Ne = (e, t, n) => {
	let r = n?.renderBefore ?? t, i = r._$litPart$;
	if (i === void 0) {
		let e = n?.renderBefore ?? null;
		r._$litPart$ = i = new De(t.insertBefore(b(), e), e, void 0, n ?? {});
	}
	return i._$AI(e), i;
}, Pe = globalThis, j = class extends _ {
	constructor() {
		super(...arguments), this.renderOptions = { host: this }, this._$Do = void 0;
	}
	createRenderRoot() {
		let e = super.createRenderRoot();
		return this.renderOptions.renderBefore ??= e.firstChild, e;
	}
	update(e) {
		let t = this.render();
		this.hasUpdated || (this.renderOptions.isConnected = this.isConnected), super.update(e), this._$Do = Ne(t, this.renderRoot, this.renderOptions);
	}
	connectedCallback() {
		super.connectedCallback(), this._$Do?.setConnected(!0);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._$Do?.setConnected(!1);
	}
	render() {
		return E;
	}
};
j._$litElement$ = !0, j.finalized = !0, Pe.litElementHydrateSupport?.({ LitElement: j });
var Fe = Pe.litElementPolyfillSupport;
Fe?.({ LitElement: j }), (Pe.litElementVersions ??= []).push("4.2.2");
// src/answer.ts
var Ie = [
	"heat",
	"idle",
	"defer"
], Le = [
	"none",
	"asks",
	"skipped"
], M = class extends Error {
	constructor(e) {
		super(`The answer has no usable ${e}`), this.part = e, this.name = "IncompleteAnswer";
	}
};
function N(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function P(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function F(e) {
	return typeof e == "string" ? e : null;
}
function Re(e, t) {
	if (!(t in e)) throw new M(t);
	return e[t];
}
function ze(e) {
	if (!N(e)) throw new M("zones");
	let t = e.id, n = e.title;
	if (typeof t != "string" || typeof n != "string") throw new M("zones");
	let r = typeof e.state == "string" && Le.includes(e.state) ? e.state : null;
	return {
		id: t,
		title: n.trim() === "" ? t : n,
		state: r,
		role: F(e.role),
		way: e.way === "temperature" || e.way === "percent" ? e.way : null,
		blocked: F(e.blocked),
		problem: F(e.problem),
		may_call: e.may_call !== !1,
		member: e.member === "caller" || e.member === "joined" ? e.member : null,
		demand: P(e.demand),
		temperature: P(e.temperature),
		setpoint: P(e.setpoint),
		shortfall: P(e.shortfall),
		points: P(e.points),
		power_w: P(e.power_w),
		own_limit: P(e.own_limit),
		holds: e.holds === !0,
		to_end: P(e.to_end)
	};
}
function Be(e) {
	let t = N(e) ? e : {}, n = {};
	if (N(t.placeholders)) for (let [e, r] of Object.entries(t.placeholders)) (typeof r == "string" || typeof r == "number" && Number.isFinite(r)) && (n[e] = r);
	return {
		id: F(t.id) ?? "",
		key: F(t.key) ?? "",
		placeholders: n
	};
}
function Ve(e) {
	if (e === null) return null;
	if (!N(e)) throw new M("house");
	return {
		points: P(e.points),
		threshold_w: P(e.threshold_w),
		ran: e.ran === !0
	};
}
function He(e, t) {
	let n = Re(e, t);
	if (!Array.isArray(n)) throw new M(t);
	return n;
}
function Ue(e, t) {
	let n = Re(e, t);
	if (typeof n != "string") throw new M(t);
	return n;
}
function We(e) {
	if (!N(e)) throw new M("answer");
	let t = Re(e, "answer");
	if (typeof t != "string" || !Ie.includes(t)) throw new M("answer");
	return {
		answer: t,
		reason: Ue(e, "reason"),
		control: Ue(e, "control"),
		unit: Ue(e, "unit"),
		zones: He(e, "zones").map(ze),
		others: He(e, "others").filter((e) => typeof e == "string"),
		issues: He(e, "issues").map(Be),
		house: Ve(Re(e, "house"))
	};
}
// src/poll.ts
var Ge = "vtherm_zone_boiler_demand/dashboard", Ke = 3e4, qe = ["not_running", "unknown_command"];
function Je(e, t = 0) {
	if (typeof e == "string" || typeof e == "number") return e;
	if (typeof e != "object" || !e) return;
	let n = e.error;
	if (n != null && t < 3) {
		let e = Je(n, t + 1);
		if (e !== void 0) return e;
	}
	let r = e.code;
	return typeof r == "string" || typeof r == "number" ? r : void 0;
}
var Ye = class {
	constructor(e, t) {
		this.host = e, this.onGood = t, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.onVisibility = () => {
			globalThis.document?.visibilityState === "visible" && this.expire();
		}, this.failing = !1, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.tick(), Ke)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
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
				view: We(await e.callWS({ type: Ge }))
			};
		} catch (e) {
			if (!this.connected || t < this.applied) return;
			this.applied = t, this.failing = !0;
			let n = Je(e);
			if (typeof n == "string" && qe.includes(n)) this.last = void 0, this.goodAt = void 0, this.show({ kind: "not_running" });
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
}, Xe = {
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
}, Ze = /*#__PURE__*/ JSON.parse("{\"vt_missing\":{\"title\":\"Versatile Thermostat not found\",\"description\":\"The plugin works with Versatile Thermostat's zones and central boiler, and Versatile Thermostat is not loaded. Install or enable version {required} or newer; the plugin waits for it.\"},\"control_unsupported\":{\"title\":\"Versatile Thermostat does not follow the plugin\",\"description\":\"The plugin needs Versatile Thermostat {required} or newer; you have {version}. An older one cannot ask the plugin about the boiler, or does not let it read the zones, so Versatile Thermostat's own thresholds decide. Update Versatile Thermostat and restart Home Assistant: the plugin then decides about the boiler at once. If yours is already {required} or newer, it refused the plugin: see the log.\"},\"control_taken\":{\"title\":\"Another plugin already decides about the boiler\",\"description\":\"Versatile Thermostat lets one plugin decide, and {decider} is registered. Keep one of them, then restart this plugin.\"},\"boiler_left_on\":{\"title\":\"The boiler may be left on\",\"description\":\"Versatile Thermostat's central boiler was turned off while the boiler was on. Nothing switches the boiler off now: turn it off by hand. This message goes when the central boiler is turned on again in Versatile Thermostat, or when Home Assistant restarts.\"},\"boiler_not_configured\":{\"title\":\"Versatile Thermostat's central boiler does not work with the plugin\",\"description\":\"Versatile Thermostat does not ask the plugin, or cannot switch the boiler. Check in Versatile Thermostat that its central boiler has both commands, on and off, and that none of its central boiler's entities is disabled. Then reload Versatile Thermostat.\"},\"thresholds_zero\":{\"title\":\"Versatile Thermostat's thresholds are both off\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Set the number of active devices\",\"description\":\"Both thresholds of Versatile Thermostat's central boiler are off. While the plugin does not work there is no heat at all, also after you disable or remove the plugin.\\n\\nConfirm, and the number of active devices is set to one: while the plugin does not work, Versatile Thermostat may then start the boiler when a zone is heating. You can also set a threshold in Versatile Thermostat yourself.\"}},\"error\":{\"thresholds_not_known\":\"Versatile Thermostat's thresholds cannot be read now. Try again when it is running.\",\"thresholds_not_found\":\"The number of active devices of Versatile Thermostat's central boiler was not found, or it is disabled. Set a threshold in Versatile Thermostat yourself.\",\"thresholds_not_taken\":\"Versatile Thermostat did not take the new value. Try again, or set a threshold in Versatile Thermostat yourself.\"}}},\"no_zones\":{\"title\":\"Versatile Thermostat's central boiler counts no zone\",\"description\":\"No thermostat is ticked for Versatile Thermostat's central boiler, so the plugin never asks for heat. Tick the zones that heat from the boiler in each thermostat's settings in Versatile Thermostat.\"},\"safety_delay_missing\":{\"title\":\"Versatile Thermostat has no safety delay\",\"description\":\"The plugin does not know when to stop trusting the temperature of these zones: {zones}. Enter “Safety delay” in Versatile Thermostat's advanced settings (central, or the zone's own). Until then the plugin uses {minutes} minutes.\"},\"way_missing\":{\"title\":\"Choose how these zones call the boiler\",\"description\":\"No way of calling is chosen for: {zones}. Until you choose it, these zones do not call the boiler and may get cold. In the plugin's settings, on the page “Zones”, choose “Way of calling” for each of them. By temperature fits every thermostat.\"},\"power_threshold_missing\":{\"title\":\"Versatile Thermostat's power threshold is off\",\"description\":\"These zones call by per cent: {zones}. Without a power threshold in Versatile Thermostat's central boiler they do not start the boiler. Set its entity “Power activation threshold”, give a zone that may call alone a per cent of its own, or let it call by temperature. If the threshold is set, check that this entity is not disabled.\"},\"power_threshold_high\":{\"title\":\"Versatile Thermostat's power threshold is out of reach\",\"description\":\"The zones that call by per cent have {power} W together: {zones}. The power threshold in Versatile Thermostat is {threshold} W, so they never start the boiler. Lower it (its entity “Power activation threshold”; look at its unit too), give a zone that may call alone a per cent of its own, or let it call by temperature.\"},\"power_needed\":{\"title\":\"Zones without a power do not start the boiler\",\"description\":\"These zones call by per cent and have no power in Versatile Thermostat, or only its default value: {zones}. They get no points, so they do not start the boiler. Enter “Device power” in the settings of each of these thermostats in Versatile Thermostat (one kilowatt in watts), or give a zone that may call alone a per cent of its own.\"},\"power_missing\":{\"title\":\"The power of some zones is not given\",\"description\":\"These zones have no power in Versatile Thermostat, or only its default value: {zones}. A zone that calls by temperature then counts as a middle one: a big one calls the boiler too late, a small one too soon. By per cent such a zone adds no points to those of the others. Enter “Device power” in the settings of each of these thermostats in Versatile Thermostat; one kilowatt has to be entered in watts.\"},\"no_valve_time\":{\"title\":\"The boiler may start before the valves are open\",\"description\":\"“Activation delay” of the central boiler in Versatile Thermostat is zero or not given. The pump may then push against closed valves. Set it to the time your slowest valve needs to open. The plugin has no delay of its own, it relies on this one. Give every thermostat with a relay a cycle of 30 minutes, radiators too: with a short one the boiler can switch on and off in every cycle. Ignore this repair only if you have no relays and your valves open at once.\"},\"opening_unknown\":{\"title\":\"No zone says whether its valve is open\",\"description\":\"The boiler starts only when at least one valve is known to be open, so that the pump does not push against closed valves. Now the boiler is not called and the home may get cold. Check the valves, relays and heads, then reload Versatile Thermostat.\"},\"all_silent\":{\"title\":\"No thermometer reports any more\",\"description\":\"No zone in use has a fresh temperature, so the boiler is not called and the home may get cold. Check the thermometers, their batteries and their connection.\"},\"settings_replaced\":{\"title\":\"Some settings could not be used\",\"description\":\"Some stored settings could not be used and are back at their defaults: {settings}. Open the plugin's options: the menu names the parts concerned; “Save and finish” stores the defaults and this repair goes.\"},\"zone_unlinked\":{\"title\":\"Zone {zone} cannot be reached\",\"description\":\"The plugin cannot read zone {zone} through Versatile Thermostat. Reload Versatile Thermostat; if the thermostat's own entry shows an error, fix it there. Meanwhile the zone asks for nothing.\"},\"zone_not_ready\":{\"title\":\"Zone {zone} is not ready\",\"description\":\"Versatile Thermostat has not reported zone {zone} ready for a long time — often a device of the zone that is unavailable. Check the thermostat's devices. Meanwhile the zone asks for nothing.\"},\"zone_stale\":{\"title\":\"Zone {zone}: its data are too old or unknown\",\"description\":\"The temperature of zone {zone} has not been reported for too long, or its mode is not known. Check its temperature sensor and the thermostat's state in Versatile Thermostat, and that Versatile Thermostat's safety delay is not shorter than the gaps between readings. While this lasts the zone does not count: it calls the boiler neither alone nor with others.\"},\"zone_safety\":{\"title\":\"Zone {zone} is in Versatile Thermostat's safety mode\",\"description\":\"Versatile Thermostat does not trust the data of zone {zone} and keeps it in its safety mode. The plugin does the same: the zone asks for nothing until Versatile Thermostat leaves its safety mode.\"},\"zone_no_percent\":{\"title\":\"Zone {zone} cannot call the boiler by per cent\",\"description\":\"Zone {zone} is set to call by Versatile Thermostat's per cent, but its thermostat gives none. Until you change it, the zone does not call the boiler and may get cold. In the plugin's settings, on the page “Zones”, choose “Way of calling” by temperature for it.\"},\"zone_cold\":{\"title\":\"Zone {zone} is far below its setpoint and gets no heat\",\"description\":\"For an hour the boiler has not run while this zone's valve was open. Possible causes: the zone may not call it alone, its own limit or per cent is too high, by per cent it does not reach Versatile Thermostat's power threshold by itself, or its valve does not open or shuts before “Activation delay” in Versatile Thermostat is over. Check the zone's settings in the plugin and its valve. The plugin does not protect it from frost.\"},\"zone_rogue\":{\"title\":\"Zone {zone} keeps asking for heat\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Zone {zone} keeps asking for heat\",\"description\":\"Zone {zone} has been at full demand {share} % of its running time over {hours} hours: it keeps asking for more heat than it gets. Possible causes: a setpoint too high for the zone, an emitter too small, a valve that does not open (stuck shut, a failed actuator), a sensor in a cold or draughty spot. Nothing changes in the decision. Once you have fixed the cause, confirm: the plugin counts the zone's time again from zero.\"}},\"abort\":{\"entry_missing\":\"The plugin's configuration is not loaded; try again once it is.\",\"zone_gone\":\"This zone is no longer counted: nothing to reset.\"}}},\"zone_never_open\":{\"title\":\"Zone {zone} asks for heat, but its valve or relay does not work long enough\",\"description\":\"Zone {zone} has asked for heat for a long time, but its valve is open or its relay on too briefly for the boiler to heat it. With a relay, for a radiator as for a floor, set the zone's cycle in Versatile Thermostat to 30 minutes: the relay must stay on for longer than “Activation delay” there. With a valve, check its opening threshold in Versatile Thermostat.\"},\"zone_no_rule\":{\"title\":\"Zone {zone} can never call the boiler\",\"description\":\"Zone {zone} is on, but Versatile Thermostat gives no request for heat from it, so the plugin cannot tell when its valve is needed. Check the thermostat and its devices in Versatile Thermostat.\"}}"), Qe = {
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
}, $e = /*#__PURE__*/ JSON.parse("{\"vt_missing\":{\"title\":\"Nie znaleziono Versatile Thermostat\",\"description\":\"Wtyczka pracuje ze strefami i kotłem centralnym Versatile Thermostat, a Versatile Thermostat nie jest załadowany. Zainstaluj lub włącz wersję {required} lub nowszą; wtyczka na niego czeka.\"},\"control_unsupported\":{\"title\":\"Versatile Thermostat nie słucha wtyczki\",\"description\":\"Wtyczka potrzebuje Versatile Thermostat {required} lub nowszego; masz {version}. Starszy nie umie zapytać wtyczki o kocioł albo nie pozwala jej odczytać stref, więc decydują własne progi Versatile Thermostat. Zaktualizuj Versatile Thermostat i uruchom ponownie Home Assistant: wtyczka od razu zacznie decydować o kotle. Jeśli masz już {required} lub nowszy, odrzucił on wtyczkę: zobacz dziennik.\"},\"control_taken\":{\"title\":\"O kotle decyduje już inna wtyczka\",\"description\":\"Versatile Thermostat pozwala decydować jednej wtyczce, a zarejestrowana jest {decider}. Zostaw jedną z nich, potem uruchom tę wtyczkę ponownie.\"},\"boiler_left_on\":{\"title\":\"Kocioł mógł zostać włączony\",\"description\":\"Kocioł centralny w Versatile Thermostat został wyłączony, gdy kocioł pracował. Teraz nic go nie wyłączy: wyłącz go ręcznie. Ta wiadomość zniknie, gdy kocioł centralny w Versatile Thermostat znów zostanie włączony albo gdy Home Assistant się zrestartuje.\"},\"boiler_not_configured\":{\"title\":\"Kocioł centralny Versatile Thermostat nie współpracuje z wtyczką\",\"description\":\"Versatile Thermostat nie pyta wtyczki albo nie może przełączać kotła. Sprawdź w Versatile Thermostat, czy jego kocioł centralny ma obie komendy, włączenia i wyłączenia, i czy żadna z encji kotła centralnego nie jest wyłączona. Potem przeładuj Versatile Thermostat.\"},\"thresholds_zero\":{\"title\":\"Oba progi Versatile Thermostat są wyłączone\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Ustaw liczbę aktywnych urządzeń\",\"description\":\"Oba progi kotła centralnego Versatile Thermostat są wyłączone. Gdy wtyczka nie działa, nie ma żadnego ogrzewania, także po jej wyłączeniu lub usunięciu.\\n\\nPo potwierdzeniu liczba aktywnych urządzeń zostanie ustawiona na jeden: gdy wtyczka nie działa, Versatile Thermostat może wtedy uruchomić kocioł, gdy jakaś strefa grzeje. Możesz też samodzielnie ustawić próg w Versatile Thermostat.\"}},\"error\":{\"thresholds_not_known\":\"Progów Versatile Thermostat nie da się teraz odczytać. Spróbuj ponownie, gdy będzie działał.\",\"thresholds_not_found\":\"Nie znaleziono liczby aktywnych urządzeń kotła centralnego Versatile Thermostat albo jest wyłączona. Ustaw próg w Versatile Thermostat samodzielnie.\",\"thresholds_not_taken\":\"Versatile Thermostat nie przyjął nowej wartości. Spróbuj ponownie albo ustaw próg w Versatile Thermostat samodzielnie.\"}}},\"no_zones\":{\"title\":\"Kocioł centralny Versatile Thermostat nie liczy żadnej strefy\",\"description\":\"Żaden termostat nie jest zaznaczony dla kotła centralnego Versatile Thermostat, więc wtyczka nigdy nie prosi o ciepło. Zaznacz kocioł centralny w ustawieniach każdego termostatu strefy grzanej z kotła w Versatile Thermostat.\"},\"safety_delay_missing\":{\"title\":\"Versatile Thermostat nie ma zwłoki trybu bezpiecznego\",\"description\":\"Wtyczka nie wie, po jakim czasie nie ufać temperaturze tych stref: {zones}. Wpisz „Zwłoka trybu bezpiecznego” w ustawieniach zaawansowanych Versatile Thermostat (centralnych albo strefy). Do tego czasu wtyczka przyjmuje {minutes} minut.\"},\"way_missing\":{\"title\":\"Wybierz, jak te strefy mają wołać kocioł\",\"description\":\"Nie wybrano mechanizmu dla: {zones}. Dopóki go nie wybierzesz, te strefy nie wołają kotła i mogą wystygnąć. W ustawieniach wtyczki, na stronie „Strefy”, wybierz „Mechanizm” dla każdej z nich. Mechanizm według temperatury pasuje do każdego termostatu.\"},\"power_threshold_missing\":{\"title\":\"Próg mocy w Versatile Thermostat jest wyłączony\",\"description\":\"Te strefy wołają według procentów: {zones}. Bez progu mocy w kotle centralnym Versatile Thermostat nie uruchomią kotła. Ustaw jego encję „Power activation threshold”, podaj własny procent strefie, która może wołać sama, albo wybierz dla niej wołanie według temperatury. Jeśli próg jest ustawiony, sprawdź, czy ta encja nie jest wyłączona.\"},\"power_threshold_high\":{\"title\":\"Próg mocy w Versatile Thermostat jest nieosiągalny\",\"description\":\"Strefy, które wołają według procentów, mają razem {power} W: {zones}. Próg mocy w Versatile Thermostat wynosi {threshold} W, więc nigdy nie uruchomią kotła. Zmniejsz go (jego encja „Power activation threshold”; sprawdź też jej jednostkę), podaj własny procent strefie, która może wołać sama, albo wybierz dla niej wołanie według temperatury.\"},\"power_needed\":{\"title\":\"Strefy bez podanej mocy nie uruchomią kotła\",\"description\":\"Te strefy wołają według procentów, a w Versatile Thermostat nie mają podanej mocy albo mają tylko wartość domyślną: {zones}. Nie dostają punktów, więc nie uruchomią kotła. Wpisz „Moc urządzenia” w ustawieniach każdego z tych termostatów w Versatile Thermostat (jeden kilowat w watach) albo podaj własny procent strefie, która może wołać sama.\"},\"power_missing\":{\"title\":\"Nie podano mocy niektórych stref\",\"description\":\"Te strefy nie mają w Versatile Thermostat podanej mocy albo mają tylko wartość domyślną: {zones}. Strefa, która woła według temperatury, liczy się wtedy jak średnia: duża zawoła kocioł za późno, mała za wcześnie. Według procentów taka strefa nie dokłada innym punktów. Wpisz „Moc urządzenia” w ustawieniach każdego z tych termostatów w Versatile Thermostat; jeden kilowat wpisz w watach.\"},\"no_valve_time\":{\"title\":\"Kocioł może ruszyć, zanim zawory się otworzą\",\"description\":\"„Opóźnienie załączenia” kotła centralnego w Versatile Thermostat wynosi zero albo go nie podano. Pompa może wtedy tłoczyć wodę na zamknięte zawory. Ustaw tam czas, którego najwolniejszy zawór potrzebuje, żeby się otworzyć. Wtyczka nie ma własnego opóźnienia, polega na tym jednym. Każdemu termostatowi z przekaźnikiem, także przy grzejnikach, ustaw cykl 30 minut: przy krótkim kocioł może się włączać i wyłączać w każdym cyklu. Zignoruj tę naprawę tylko wtedy, gdy nie masz przekaźników, a zawory otwierają się od razu.\"},\"opening_unknown\":{\"title\":\"Żadna strefa nie mówi, czy jej zawór jest otwarty\",\"description\":\"Kocioł rusza tylko wtedy, gdy wiadomo, że choć jeden zawór jest otwarty, żeby pompa nie tłoczyła wody na zamknięte zawory. Teraz kocioł nie jest wołany i dom może wystygnąć. Sprawdź zawory, przekaźniki i głowice, a potem przeładuj Versatile Thermostat.\"},\"all_silent\":{\"title\":\"Żaden termometr się nie odzywa\",\"description\":\"Żadna działająca strefa nie ma świeżej temperatury, więc kocioł nie jest wołany i dom może wystygnąć. Sprawdź termometry, ich baterie i łączność.\"},\"settings_replaced\":{\"title\":\"Części ustawień nie dało się użyć\",\"description\":\"Części zapisanych ustawień nie dało się użyć i wróciły do domyślnych: {settings}. Otwórz opcje wtyczki: menu wskazuje, których części to dotyczy; „Zapisz i zakończ” zapisuje wartości domyślne i ta naprawa znika.\"},\"zone_unlinked\":{\"title\":\"Nie można dotrzeć do strefy {zone}\",\"description\":\"Wtyczka nie może odczytać strefy {zone} przez Versatile Thermostat. Przeładuj Versatile Thermostat; jeśli wpis samego termostatu pokazuje błąd, napraw go tam. Do tego czasu strefa o nic nie prosi.\"},\"zone_not_ready\":{\"title\":\"Strefa {zone} nie jest gotowa\",\"description\":\"Versatile Thermostat od dawna nie zgłosił gotowości strefy {zone} — często to niedostępne urządzenie strefy. Sprawdź urządzenia termostatu. Do tego czasu strefa o nic nie prosi.\"},\"zone_stale\":{\"title\":\"Strefa {zone}: jej dane są za stare albo nieznane\",\"description\":\"Temperatura strefy {zone} nie była zgłaszana zbyt długo albo jej tryb jest nieznany. Sprawdź jej czujnik temperatury i stan termostatu w Versatile Thermostat oraz czy zwłoka trybu bezpiecznego w Versatile Thermostat nie jest krótsza niż przerwy między odczytami. Dopóki to trwa, strefa się nie liczy: nie woła kotła ani sama, ani z innymi.\"},\"zone_safety\":{\"title\":\"Strefa {zone} jest w trybie bezpieczeństwa Versatile Thermostat\",\"description\":\"Versatile Thermostat nie ufa danym strefy {zone} i trzyma ją w trybie bezpieczeństwa. Wtyczka robi to samo: strefa o nic nie prosi, dopóki Versatile Thermostat nie wyjdzie z trybu bezpieczeństwa.\"},\"zone_no_percent\":{\"title\":\"Strefa {zone} nie może wołać kotła według procentów\",\"description\":\"Strefa {zone} ma wołać według procentów z Versatile Thermostat, ale jej termostat ich nie podaje. Dopóki tego nie zmienisz, strefa nie woła kotła i może wystygnąć. W ustawieniach wtyczki, na stronie „Strefy”, wybierz dla niej „Mechanizm” według temperatury.\"},\"zone_cold\":{\"title\":\"Strefa {zone} jest dużo poniżej nastawy i nie dostaje ciepła\",\"description\":\"Od godziny kocioł ani razu nie pracował przy otwartym zaworze tej strefy. Możliwe przyczyny: strefa nie może wołać go sama, jej własny próg lub procent jest za wysoki, według procentów sama nie osiąga progu mocy z Versatile Thermostat albo jej zawór się nie otwiera lub zamyka się, zanim minie „Opóźnienie załączenia” w Versatile Thermostat. Sprawdź ustawienia tej strefy we wtyczce i jej zawór. Wtyczka nie chroni jej przed mrozem.\"},\"zone_rogue\":{\"title\":\"Strefa {zone} ciągle prosi o ciepło\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Strefa {zone} ciągle prosi o ciepło\",\"description\":\"Strefa {zone} miała pełne zapotrzebowanie przez {share} % swojego czasu pracy w ciągu {hours} godz.: ciągle prosi o więcej ciepła, niż dostaje. Możliwe przyczyny: nastawa za wysoka dla strefy, za mały grzejnik, zawór, który się nie otwiera (zablokowany w pozycji zamkniętej, uszkodzony siłownik), czujnik w zimnym lub przewiewnym miejscu. W decyzji nic się nie zmienia. Gdy usuniesz przyczynę, potwierdź: wtyczka zacznie liczyć czas strefy od zera.\"}},\"abort\":{\"entry_missing\":\"Konfiguracja wtyczki nie jest załadowana; spróbuj ponownie, gdy będzie.\",\"zone_gone\":\"Ta strefa nie jest już liczona: nie ma czego zerować.\"}}},\"zone_never_open\":{\"title\":\"Strefa {zone} prosi o ciepło, ale jej zawór lub przekaźnik działa za krótko\",\"description\":\"Strefa {zone} od dawna prosi o ciepło, ale jej zawór jest otwarty albo przekaźnik włączony za krótko, by kocioł ją ogrzał. Przy przekaźniku, do grzejnika tak samo jak do podłogówki, ustaw strefie w Versatile Thermostat cykl 30 minut: przekaźnik musi być włączony dłużej, niż wynosi tam „Opóźnienie załączenia”. Przy zaworze sprawdź jego próg otwarcia w Versatile Thermostat.\"},\"zone_no_rule\":{\"title\":\"Strefa {zone} nigdy nie zawoła kotła\",\"description\":\"Strefa {zone} jest włączona, ale Versatile Thermostat nie podaje jej prośby o ciepło, więc wtyczka nie wie, kiedy jej zawór jest potrzebny. Sprawdź termostat i jego urządzenia w Versatile Thermostat.\"}}"), et = /*#__PURE__*/ JSON.parse("{\"loading\":\"Loading…\",\"not_running\":\"The plugin is not running\",\"unreadable\":\"Cannot be read now; trying again\",\"problem_unknown\":\"A problem this page does not know\",\"repair_unknown\":\"A problem is reported; see Repairs\",\"points\":{\"one\":\"point\",\"few\":\"points\",\"many\":\"points\",\"other\":\"points\"},\"points_short\":{\"one\":\"pt\",\"few\":\"pts\",\"many\":\"pts\",\"other\":\"pts\"},\"house\":{\"title\":\"Zone Boiler Demand: what the zones ask\",\"head\":{\"heat\":\"Heat needed\",\"no_heat\":\"No heat needed\",\"not_called\":\"The boiler is not called\",\"defer\":\"No answer now\"},\"why\":{\"all_off\":\"All zones are off\",\"none_readable_asks\":\"No zone that can be read asks for heat\",\"no_zone\":\"No zone to ask. Tick the zones that heat from the boiler in Versatile Thermostat\",\"last_failed\":\"The last answer; the newest check failed\",\"last_blind\":\"The last answer; Versatile Thermostat cannot be read now\",\"defer_failed\":\"The check failed\",\"defer_blind\":\"Versatile Thermostat cannot be read\",\"defer_bad_params\":\"The settings cannot be used\",\"defer_no_clock\":\"The clock cannot be used\",\"defer_other\":\"The plugin waits until it can judge again\",\"unknown\":\"The reason is not known to this page\",\"not_alone\":\"Only one zone needs heat, and it may not call the boiler alone\"},\"control\":{\"active\":\"Versatile Thermostat follows this plugin. It decides by its own thresholds only while the plugin does not answer\",\"waiting\":\"Versatile Thermostat is not asking this plugin now\",\"unsupported\":\"This answer is not used: Versatile Thermostat's thresholds decide. Update Versatile Thermostat, or see Repairs\",\"taken\":\"This answer is not used: another plugin decides\",\"not_configured\":\"This answer is not used: the central boiler is not set up in Versatile Thermostat\",\"unknown\":\"This page does not know how Versatile Thermostat treats this answer\"},\"boiler\":{\"on\":\"The boiler is on\",\"off\":\"The boiler is off\",\"unknown\":\"The boiler's state is not known\",\"not_ready\":\"Versatile Thermostat says the boiler is not ready\",\"starts_in\":\"Starts in up to {n} s\"},\"vt_limits\":{\"head\":\"Versatile Thermostat's own thresholds decide now\",\"devices\":\"active devices {count}, threshold {n}\",\"power\":\"power {p}, threshold {m}\"},\"vt_callers\":{\"heating\":\"Heating now: {names}\",\"none\":\"No thermostat is heating now\"},\"zones\":{\"counted\":\"Zones that count: {n} of {m}\",\"closed\":\"Need heat, but are closed\",\"opening_unknown\":\"Need heat, but it is not known whether they are open\",\"unreadable\":\"Cannot be read\",\"not_checked\":\"Zones not checked now\",\"held_open\":\"Not counted: their valve is open, but the zone does not ask for it\",\"silent\":\"Their thermometer is silent: they do not count\",\"no_way\":\"Way of calling not chosen\",\"no_percent\":\"Set to per cent, but their thermostat gives none: they do not call\",\"no_power\":\"They have no points: the power threshold or their power is missing in Versatile Thermostat\",\"not_alone\":\"May not call the boiler alone\"},\"more\":\"More on the page “Overview”\",\"limits\":{\"sum\":\"The points of the open zones add up.\",\"power\":\"For the zones by per cent, {n} points are {power}: Versatile Thermostat's power threshold.\",\"capped\":\"A zone that may not call alone now has at most as many points as the others together.\",\"taken_back\":\"The boiler has not started yet: the call is taken back at once when the need goes.\"},\"end\":{\"temperature\":\"{zone}: until it is {left} warmer\",\"percent\":\"{zone}: until its request falls by {left}\",\"unknown\":\"{zone}: not known now\",\"others\":\"{zone}: while other zones are heated, then by its setting\",\"along\":\"{zone}: only heated along, the call does not wait for it\"}},\"zone\":{\"title\":\"Zone Boiler Demand: does this zone ask for heat?\",\"failed\":\"Not known now: the last check failed\",\"unknown\":\"Not known now\",\"off\":\"No: the zone is off\",\"window_open\":\"No: its window is open\",\"skipped\":\"No: the zone is off or its window is open\",\"role_unknown\":\"This page does not know how this zone counts\",\"others\":\"No: Versatile Thermostat's central boiler does not count this thermostat. Tick it there if it heats from the boiler\",\"neither\":\"Not known yet\",\"note\":\"The plugin does not decide about the boiler now; see the Overview\",\"cooling\":\"No: the zone is cooling\",\"lack\":\"By temperature: {lack} below its setpoint\",\"above\":\"By temperature: {over} above its setpoint\",\"at\":\"By temperature: at its setpoint\",\"request\":\"By per cent: asks for {demand}\",\"request_power\":\"By per cent: asks for {demand} of {power}\",\"part\":\"Gives {points}; the boiler starts from\xA0{n}\",\"held\":\"Has at most as many points as the other zones together\",\"held_under\":\"Under {limit} it has at most as many points as the other zones together\",\"alone_k\":\"Starts the boiler by itself from {limit} below its setpoint\",\"alone_pct\":\"Starts the boiler by itself from a request of {limit}\",\"alone_never\":\"Never reaches Versatile Thermostat's power threshold alone, only helps the others\",\"not_alone\":\"May not call the boiler alone (set in the plugin)\",\"until_k\":\"The call goes on until it is {left} warmer\",\"until_pct\":\"The call goes on until its request falls by {left}\",\"until_others\":\"The call goes on while other zones are heated, then by its setting\"},\"tile\":{\"title\":\"Zones\",\"none\":\"No Versatile Thermostat thermostat found\",\"thermostats\":{\"one\":\"{count} thermostat\",\"few\":\"{count} thermostats\",\"many\":\"{count} thermostats\",\"other\":\"{count} thermostats\"},\"head\":\"{total}, heating: {heating}\",\"state\":{\"full\":\"Needs heat and counts\",\"none\":\"Does not count now\",\"unknown\":\"Not known\",\"heating\":\"Heating\",\"idle\":\"Not heating\",\"off\":\"Off\",\"unavailable\":\"Unavailable\"},\"count_item\":\"{label}: {n}\",\"bar\":\"Thermostats by state: {parts}\",\"not_running\":\"The plugin is not running, Versatile Thermostat decides. The counts are from Home Assistant\",\"unreadable\":\"The plugin's answer cannot be read now; the counts are from Home Assistant\",\"defer\":\"The plugin gives no answer now, Versatile Thermostat decides. The counts are from Home Assistant\",\"not_used\":\"The boiler does not follow the plugin now; the plugin's other tile says why\",\"alerts\":\"Alerts\",\"alert_open\":\"Open this thermostat\",\"alert\":{\"safety_detected\":\"safety mode\",\"heating_failure\":\"heating failure\",\"cooling_failure\":\"cooling failure\",\"underlying_unavailable\":\"equipment unavailable\",\"overpowering_detected\":\"too much power drawn\",\"not_ready\":\"thermostat not ready\",\"inhibition\":\"control withdrawn by a plugin\"}},\"zones\":{\"note\":{\"waiting\":\"Versatile Thermostat has not asked the plugin yet, so its answer does not count yet\"}},\"tab\":{\"title\":\"Zone Boiler Demand\",\"overview\":\"Overview\",\"settings\":\"Settings\"},\"overview\":{\"now\":\"Now\",\"votes\":\"How near the boiler is to starting\",\"day\":\"The last hours\",\"zones\":\"Zones\",\"repairs\":\"Problems the plugin reports\",\"no_zones\":\"No zone to show\",\"gauge\":{\"start\":\"the boiler starts from {n}\",\"aria\":\"Now {value}: {why}\",\"aria_unknown\":\"How many points the zones have is not known now.\",\"none\":\"Nothing to show now.\",\"ran\":\"the call goes on, zones: {n}\"},\"zone\":{\"asks\":\"Needs heat?\",\"temperature\":\"Temperature\",\"setpoint\":\"set to {setpoint}\",\"missing\":\"{lack} missing\",\"reached\":\"nothing missing\",\"unknown\":\"not known\"}},\"chart\":{\"empty\":\"The chart fills with time: nothing has been recorded yet.\",\"unreadable\":\"The record of the last 24 hours cannot be read now; trying again.\",\"no_record\":\"No record to show.\",\"failed\":\"The record could not be refreshed; this is how it was at {time}.\",\"now\":\"now\",\"hint\":\"Tap the chart to read a moment in words, or focus it and use the arrow keys.\",\"range\":\"Hours to show\",\"since\":\"The record begins: {time}.\",\"slider\":\"Chart of the last hours\",\"votes_title\":\"Points of the open zones together\",\"votes_aria\":\"The points of the open zones together over the last hours. The boiler starts from {n}. The rows below say what each zone and the boiler's call did.\",\"votes_aria_compact\":\"The points of the open zones together over the last hours. The boiler starts from {n}.\",\"limit_label\":\"the boiler starts from {n}\",\"zones_title\":\"Zones\",\"call_row\":\"Boiler call (the plugin's call, not the flame)\",\"legend\":{\"title\":\"Legend\",\"votes\":\"Points together\",\"limit_on\":\"From here the boiler starts\",\"full\":\"Needs heat and counts\",\"uncounted\":\"Needs heat, does not count\",\"none\":\"Needs none\",\"nodata\":\"No data\",\"vt\":\"Versatile Thermostat or another plugin decided\"},\"state\":{\"none\":\"needs none\",\"full\":\"needs heat and counts\",\"full_uncounted\":\"needs heat, does not count\",\"unknown\":\"no data\",\"nodata\":\"no data\"},\"call\":{\"heat\":\"the plugin calls the boiler\",\"idle\":\"the plugin does not call the boiler\",\"vt\":\"Versatile Thermostat or another plugin decided\",\"nodata\":\"no data\"},\"duration\":{\"less\":\"under a minute\",\"minutes\":\"{m} min\",\"hours\":\"{h} h\",\"both\":\"{h} h {m} min\"},\"readout\":{\"title\":\"The chosen moment: {time}\",\"note\":\"In brackets: from when to when it was so.\",\"votes_label\":\"Points together\",\"votes\":\"{votes}; the boiler starts from {on} ({range})\",\"zone\":\"{state} ({range})\",\"call_label\":\"Boiler call\",\"call\":\"{state} ({range})\",\"unknown\":\"no data ({range})\"}},\"cards\":{\"boiler\":{\"title\":\"Zone Boiler Demand: boiler\",\"description\":\"Whether the plugin calls the boiler and why, how near it is, and which zones count.\"},\"chart\":{\"title\":\"Zone Boiler Demand: chart\",\"description\":\"How near a start was, each zone and the call to the boiler over the last hour, 6 hours or day.\"},\"zones\":{\"title\":\"Zone Boiler Demand: zones\",\"description\":\"Each zone with the reason it gives, its temperature and its setpoint.\",\"none_on\":\"No zone is on\"},\"form\":{\"title\":\"Title\",\"title_help\":\"Leave it empty to use the card's own title.\",\"hours\":\"Hours shown when the card opens\",\"hide_off\":\"Hide zones that are off\"},\"error\":{\"config\":\"The card's settings cannot be used.\",\"title\":\"The title must be text.\",\"hours\":\"Hours must be 1, 6 or 24.\",\"hide_off\":\"“Hide zones that are off” must be on or off.\"}},\"settings\":{\"unauthorized\":\"Only administrators can change these settings.\",\"unreadable\":\"The settings cannot be read now.\",\"retry\":\"Try again\",\"save\":\"Save\",\"saving\":\"Saving…\",\"undo\":\"Undo\",\"unsaved\":\"Unsaved changes are lost when you leave this page.\",\"saved\":\"Saved.\",\"page_refused\":\"Nothing was saved. Fix the marked settings and save again.\",\"page_error\":\"Nothing was saved: this page could not be saved. Try again.\",\"save_failed\":\"The settings could not be saved. Nothing was marked as saved; try again.\",\"reread_failed\":\"The settings could not be read again. What you see is as it was.\",\"not_a_number\":\"This is not a number. Write digits, with a comma or a point for the decimals.\",\"ambiguous\":\"Write this without a thousands mark: 1500, or 1.5\",\"empty\":\"Enter a value.\",\"choose\":\"choose\",\"read_only\":\"This setting cannot be changed here. Change it in the plugin's options in Home Assistant.\",\"empty_value\":\"empty\",\"on\":\"on\",\"off\":\"off\",\"changed\":\"The settings were changed elsewhere in the meantime. Nothing was saved. They have been read again, so enter your changes again.\",\"bad_page\":\"This page of settings is no longer offered. The settings have been read again.\",\"lost\":\"What you had typed and not saved:\",\"lost_item\":\"{page}: {name}: {value}\"}}"), tt = /*#__PURE__*/ JSON.parse("{\"loading\":\"Ładowanie…\",\"not_running\":\"Wtyczka nie działa\",\"unreadable\":\"Nie da się teraz odczytać; próbuję dalej\",\"problem_unknown\":\"Problem, którego ta strona nie zna\",\"repair_unknown\":\"Zgłoszono problem; zajrzyj do Napraw\",\"points\":{\"one\":\"punkt\",\"few\":\"punkty\",\"many\":\"punktów\",\"other\":\"punktu\"},\"points_short\":{\"one\":\"pkt\",\"few\":\"pkt\",\"many\":\"pkt\",\"other\":\"pkt\"},\"house\":{\"title\":\"Zone Boiler Demand: o co proszą strefy\",\"head\":{\"heat\":\"Ciepło potrzebne\",\"no_heat\":\"Ciepło niepotrzebne\",\"not_called\":\"Kocioł nie jest wzywany\",\"defer\":\"Teraz brak odpowiedzi\"},\"why\":{\"all_off\":\"Wszystkie strefy są wyłączone\",\"none_readable_asks\":\"Żadna ze stref, które da się odczytać, nie prosi o ciepło\",\"no_zone\":\"Nie ma stref, które mogłyby prosić. Zaznacz w Versatile Thermostat strefy ogrzewane z kotła\",\"last_failed\":\"To ostatnia odpowiedź; najnowsze sprawdzenie się nie udało\",\"last_blind\":\"To ostatnia odpowiedź; nie da się teraz odczytać Versatile Thermostat\",\"defer_failed\":\"Sprawdzenie się nie udało\",\"defer_blind\":\"Nie da się odczytać Versatile Thermostat\",\"defer_bad_params\":\"Ustawień nie da się użyć\",\"defer_no_clock\":\"Zegara nie da się użyć\",\"defer_other\":\"Wtyczka czeka, aż znowu będzie mogła ocenić\",\"unknown\":\"Ta strona nie zna powodu\",\"not_alone\":\"Ciepła potrzebuje tylko jedna strefa, a ona nie może sama wołać kotła\"},\"control\":{\"active\":\"Versatile Thermostat słucha tej wtyczki. Sam decyduje według swoich progów tylko wtedy, gdy ona nie odpowiada\",\"waiting\":\"Versatile Thermostat nie pyta teraz tej wtyczki\",\"unsupported\":\"Ta odpowiedź nie jest używana: decydują progi Versatile Thermostat. Zaktualizuj Versatile Thermostat albo zajrzyj do Napraw\",\"taken\":\"Ta odpowiedź nie jest używana: decyduje inna wtyczka\",\"not_configured\":\"Ta odpowiedź nie jest używana: w Versatile Thermostat nie ustawiono kotła centralnego\",\"unknown\":\"Ta strona nie wie, jak Versatile Thermostat traktuje tę odpowiedź\"},\"boiler\":{\"on\":\"Kocioł jest włączony\",\"off\":\"Kocioł jest wyłączony\",\"unknown\":\"Stan kotła nieznany\",\"not_ready\":\"Versatile Thermostat zgłasza, że kocioł nie jest gotowy\",\"starts_in\":\"Ruszy najdalej za {n} s\"},\"vt_limits\":{\"head\":\"Teraz decydują progi Versatile Thermostat\",\"devices\":\"aktywne urządzenia {count}, próg {n}\",\"power\":\"moc {p}, próg {m}\"},\"vt_callers\":{\"heating\":\"Teraz grzeją: {names}\",\"none\":\"Teraz nie grzeje żaden termostat\"},\"zones\":{\"counted\":\"Strefy, które się liczą: {n} z {m}\",\"closed\":\"Potrzebują ciepła, ale są zamknięte\",\"opening_unknown\":\"Potrzebują ciepła, ale nie wiadomo, czy są otwarte\",\"unreadable\":\"Nie da się odczytać\",\"not_checked\":\"Strefy teraz niesprawdzone\",\"held_open\":\"Nie liczą się: zawór jest otwarty, ale strefa o to nie prosi\",\"silent\":\"Ich termometr milczy: nie liczą się\",\"no_way\":\"Nie wybrano mechanizmu\",\"no_percent\":\"Ustawione na procenty, ale termostat ich nie podaje: nie wołają\",\"no_power\":\"Nie mają punktów: w Versatile Thermostat brakuje progu mocy lub ich mocy\",\"not_alone\":\"Nie mogą same wołać kotła\"},\"more\":\"Więcej na stronie „Podgląd”\",\"limits\":{\"sum\":\"Punkty otwartych stref się dodają.\",\"power\":\"Dla stref według procentów {n} punktów to {power}: próg mocy z Versatile Thermostat.\",\"capped\":\"Strefa, która nie może teraz wołać sama, ma najwyżej tyle punktów, ile pozostałe razem.\",\"taken_back\":\"Kocioł jeszcze nie ruszył: gdy potrzeba minie, wezwanie od razu się cofnie.\"},\"end\":{\"temperature\":\"{zone}: aż ogrzeje się jeszcze o {left}\",\"percent\":\"{zone}: aż jej prośba spadnie jeszcze o {left}\",\"unknown\":\"{zone}: teraz nie wiadomo\",\"others\":\"{zone}: dopóki grzeją się inne strefy, potem według jej ustawienia\",\"along\":\"{zone}: tylko grzeje się przy okazji, wezwanie na nią nie czeka\"}},\"zone\":{\"title\":\"Zone Boiler Demand: czy ta strefa prosi o ciepło?\",\"failed\":\"Teraz nie wiadomo: ostatnie sprawdzenie się nie udało\",\"unknown\":\"Teraz nie wiadomo\",\"off\":\"Nie: strefa jest wyłączona\",\"window_open\":\"Nie: okno jest otwarte\",\"skipped\":\"Nie: strefa jest wyłączona albo okno jest otwarte\",\"role_unknown\":\"Ta strona nie wie, jak liczy się ta strefa\",\"others\":\"Nie: kocioł centralny w Versatile Thermostat nie liczy tego termostatu. Zaznacz go tam, jeśli grzeje z kotła\",\"neither\":\"Jeszcze nie wiadomo\",\"note\":\"Wtyczka nie decyduje teraz o kotle; zobacz stronę Podgląd\",\"cooling\":\"Nie: strefa chłodzi\",\"lack\":\"Według temperatury: brakuje {lack} do nastawy\",\"above\":\"Według temperatury: {over} powyżej nastawy\",\"at\":\"Według temperatury: ma tyle, ile ustawiono\",\"request\":\"Według procentów: prosi o {demand}\",\"request_power\":\"Według procentów: prosi o {demand} z\xA0{power}\",\"part\":\"Daje {points}; kocioł rusza od\xA0{n}\",\"held\":\"Ma najwyżej tyle punktów, ile inne strefy razem\",\"held_under\":\"Poniżej {limit} ma najwyżej tyle punktów, ile inne strefy razem\",\"alone_k\":\"Sama uruchamia kocioł, gdy brakuje jej {limit}\",\"alone_pct\":\"Sama uruchamia kocioł od prośby {limit}\",\"alone_never\":\"Sama nie osiągnie progu mocy z Versatile Thermostat, tylko pomaga innym\",\"not_alone\":\"Nie może sama wołać kotła (tak ustawiono we wtyczce)\",\"until_k\":\"Wezwanie trwa, aż ogrzeje się jeszcze o {left}\",\"until_pct\":\"Wezwanie trwa, aż jej prośba spadnie jeszcze o {left}\",\"until_others\":\"Wezwanie trwa, dopóki grzeją się inne strefy, potem według jej ustawienia\"},\"tile\":{\"title\":\"Strefy\",\"none\":\"Nie znaleziono termostatów Versatile Thermostat\",\"thermostats\":{\"one\":\"{count} termostat\",\"few\":\"{count} termostaty\",\"many\":\"{count} termostatów\",\"other\":\"{count} termostatu\"},\"head\":\"{total}, grzeją: {heating}\",\"state\":{\"full\":\"Potrzebuje ciepła i się liczy\",\"none\":\"Nie liczy się teraz\",\"unknown\":\"Nie wiadomo\",\"heating\":\"Grzeją\",\"idle\":\"Nie grzeją\",\"off\":\"Wyłączone\",\"unavailable\":\"Niedostępne\"},\"count_item\":\"{label}: {n}\",\"bar\":\"Termostaty według stanu: {parts}\",\"not_running\":\"Wtyczka nie działa, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta\",\"unreadable\":\"Nie da się teraz odczytać odpowiedzi wtyczki; liczby pochodzą z Home Assistanta\",\"defer\":\"Wtyczka nie daje teraz odpowiedzi, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta\",\"not_used\":\"Kocioł nie słucha teraz wtyczki; powód podaje jej drugi kafelek\",\"alerts\":\"Alerty\",\"alert_open\":\"Otwórz ten termostat\",\"alert\":{\"safety_detected\":\"tryb bezpieczny\",\"heating_failure\":\"awaria grzania\",\"cooling_failure\":\"awaria chłodzenia\",\"underlying_unavailable\":\"niedostępne urządzenie\",\"overpowering_detected\":\"za duży pobór mocy\",\"not_ready\":\"termostat niegotowy\",\"inhibition\":\"wtyczka wstrzymała sterowanie\"}},\"zones\":{\"note\":{\"waiting\":\"Versatile Thermostat jeszcze nie zapytał wtyczki, więc jej odpowiedź jeszcze nie działa\"}},\"tab\":{\"title\":\"Zone Boiler Demand\",\"overview\":\"Podgląd\",\"settings\":\"Ustawienia\"},\"overview\":{\"now\":\"Teraz\",\"votes\":\"Jak blisko do startu kotła\",\"day\":\"Ostatnie godziny\",\"zones\":\"Strefy\",\"repairs\":\"Problemy zgłoszone przez wtyczkę\",\"no_zones\":\"Brak stref do pokazania\",\"gauge\":{\"start\":\"kocioł rusza od {n}\",\"aria\":\"Teraz {value}: {why}\",\"aria_unknown\":\"Nie wiadomo teraz, ile punktów mają strefy.\",\"none\":\"Teraz nie ma czego pokazać.\",\"ran\":\"wezwanie trwa, stref: {n}\"},\"zone\":{\"asks\":\"Potrzebuje ciepła?\",\"temperature\":\"Temperatura\",\"setpoint\":\"nastawa {setpoint}\",\"missing\":\"brakuje {lack}\",\"reached\":\"niczego nie brakuje\",\"unknown\":\"nie wiadomo\"}},\"chart\":{\"empty\":\"Wykres wypełni się z czasem: nic jeszcze nie zapisano.\",\"unreadable\":\"Nie da się teraz odczytać zapisu z ostatnich 24 godzin; próbuję dalej.\",\"no_record\":\"Brak zapisu do pokazania.\",\"failed\":\"Nie udało się odświeżyć zapisu; to stan z {time}.\",\"now\":\"teraz\",\"hint\":\"Dotknij wykresu, żeby przeczytać wybraną chwilę, albo wejdź w niego i użyj strzałek.\",\"range\":\"Ile godzin pokazać\",\"since\":\"Początek zapisu: {time}.\",\"slider\":\"Wykres ostatnich godzin\",\"votes_title\":\"Punkty otwartych stref razem\",\"votes_aria\":\"Punkty otwartych stref razem w ostatnich godzinach. Kocioł rusza od {n}. Wiersze niżej mówią, co robiła każda strefa i wezwanie kotła.\",\"votes_aria_compact\":\"Punkty otwartych stref razem w ostatnich godzinach. Kocioł rusza od {n}.\",\"limit_label\":\"kocioł rusza od {n}\",\"zones_title\":\"Strefy\",\"call_row\":\"Wezwanie kotła (wezwanie wtyczki, nie płomień)\",\"legend\":{\"title\":\"Legenda\",\"votes\":\"Punkty razem\",\"limit_on\":\"Odtąd rusza kocioł\",\"full\":\"Potrzebuje ciepła i się liczy\",\"uncounted\":\"Potrzebuje ciepła, ale się nie liczy\",\"none\":\"Nie potrzebuje\",\"nodata\":\"Brak danych\",\"vt\":\"Decydował Versatile Thermostat lub inna wtyczka\"},\"state\":{\"none\":\"nie potrzebuje\",\"full\":\"potrzebuje ciepła i się liczy\",\"full_uncounted\":\"potrzebuje ciepła, ale się nie liczy\",\"unknown\":\"brak danych\",\"nodata\":\"brak danych\"},\"call\":{\"heat\":\"wtyczka wzywa kocioł\",\"idle\":\"wtyczka nie wzywa kotła\",\"vt\":\"decydował Versatile Thermostat lub inna wtyczka\",\"nodata\":\"brak danych\"},\"duration\":{\"less\":\"mniej niż minutę\",\"minutes\":\"{m} min\",\"hours\":\"{h} godz.\",\"both\":\"{h} godz. {m} min\"},\"readout\":{\"title\":\"Wybrana chwila: {time}\",\"note\":\"W nawiasie: od kiedy do kiedy tak było.\",\"votes_label\":\"Punkty razem\",\"votes\":\"{votes}; kocioł rusza od {on} ({range})\",\"zone\":\"{state} ({range})\",\"call_label\":\"Wezwanie kotła\",\"call\":\"{state} ({range})\",\"unknown\":\"brak danych ({range})\"}},\"cards\":{\"boiler\":{\"title\":\"Zone Boiler Demand: kocioł\",\"description\":\"Czy wtyczka wzywa kocioł i dlaczego, jak blisko do startu i które strefy się liczą.\"},\"chart\":{\"title\":\"Zone Boiler Demand: wykres\",\"description\":\"Jak blisko było do startu, każda strefa i wezwanie kotła z ostatniej godziny, 6 godzin lub doby.\"},\"zones\":{\"title\":\"Zone Boiler Demand: strefy\",\"description\":\"Każda strefa: czy i dlaczego prosi o ciepło, jej temperatura i temperatura zadana.\",\"none_on\":\"Żadna strefa nie jest włączona\"},\"form\":{\"title\":\"Tytuł\",\"title_help\":\"Zostaw puste, a karta będzie miała swój zwykły tytuł.\",\"hours\":\"Ile ostatnich godzin pokazać po otwarciu\",\"hide_off\":\"Ukryj wyłączone strefy\"},\"error\":{\"config\":\"Nie da się użyć ustawień karty.\",\"title\":\"Tytuł musi być tekstem.\",\"hours\":\"Liczba godzin musi wynosić 1, 6 albo 24.\",\"hide_off\":\"„Ukryj wyłączone strefy” musi być włączone albo wyłączone.\"}},\"settings\":{\"unauthorized\":\"Ustawienia mogą zmieniać tylko administratorzy.\",\"unreadable\":\"Nie da się teraz odczytać ustawień.\",\"retry\":\"Spróbuj jeszcze raz\",\"save\":\"Zapisz\",\"saving\":\"Zapisuję…\",\"undo\":\"Cofnij\",\"unsaved\":\"Niezapisane zmiany przepadną po wyjściu ze strony.\",\"saved\":\"Zapisano.\",\"page_refused\":\"Nic nie zapisano. Popraw zaznaczone ustawienia i zapisz jeszcze raz.\",\"page_error\":\"Nic nie zapisano: tej strony nie dało się zapisać. Spróbuj jeszcze raz.\",\"save_failed\":\"Nie udało się zapisać ustawień. Nic nie jest oznaczone jako zapisane; spróbuj jeszcze raz.\",\"reread_failed\":\"Nie udało się odczytać ustawień jeszcze raz. Widzisz je tak, jak były.\",\"not_a_number\":\"To nie jest liczba. Wpisz cyfry, ułamek po przecinku lub kropce.\",\"ambiguous\":\"Wpisz bez znaku tysięcy: 1500 albo 1,5\",\"empty\":\"Wpisz wartość.\",\"choose\":\"wybierz\",\"read_only\":\"Tego ustawienia nie można tu zmienić. Zmienisz je w opcjach wtyczki w Home Assistant.\",\"empty_value\":\"puste\",\"on\":\"włączone\",\"off\":\"wyłączone\",\"changed\":\"Ustawienia zmieniono w międzyczasie w innym miejscu. Nic nie zapisano. Odczytano je jeszcze raz, więc wpisz swoje zmiany od nowa.\",\"bad_page\":\"Ta strona ustawień nie jest już dostępna. Ustawienia odczytano jeszcze raz.\",\"lost\":\"Wpisane, a niezapisane wartości:\",\"lost_item\":\"{page}: {name}: {value}\"}}");
// src/catalogs.ts
function nt(e, t = "") {
	let n = {};
	for (let [r, i] of Object.entries(e)) typeof i == "string" ? n[`${t}${r}`] = i : Object.assign(n, nt(i, `${t}${r}.`));
	return n;
}
var rt = nt({
	entity: Xe,
	issues: Ze,
	dashboard: et
}), it = { pl: nt({
	entity: Qe,
	issues: $e,
	dashboard: tt
}) };
function at(e) {
	return e.trim().toLowerCase().replace(/_/g, "-");
}
function ot(e) {
	let t = at(e), n = t.split("-")[0] ?? t;
	return [...new Set([
		t,
		n,
		"en"
	].filter((e) => e !== ""))];
}
var st = new Map([["en", rt], ...Object.entries(it)]);
function ct(e, t, n = {}) {
	for (let r of ot(e)) {
		let e = st.get(r)?.[t];
		if (e !== void 0) return e.replace(/\{(\w+)\}/g, (e, t) => {
			let r = n[t];
			return r === void 0 ? e : String(r);
		});
	}
	return t;
}
// src/shared.ts
var lt = () => "en", ut = ct;
function dt(e, t) {
	return t?.language || e || lt();
}
function I(e) {
	return (t, n) => ut(e, t, n);
}
function L(e, t) {
	return e === null || !Number.isFinite(e) ? "—" : B(Math.floor(e), t, 0);
}
function ft(e, t, n, r = !1) {
	let i = `dashboard.${r ? "points_short" : "points"}.`, a = `${i}${pt(Math.floor(e), n)}`, o = t(a);
	return o === a ? t(`${i}other`) : o;
}
function R(e, t, n, r = !1) {
	let i = L(e, n);
	return e === null || !Number.isFinite(e) ? i : `${i}\u00a0${ft(e, t, n, r)}`;
}
function pt(e, t) {
	return new Intl.PluralRules(z(t)).select(e);
}
function z(e) {
	try {
		return Intl.getCanonicalLocales(e)[0] ?? "en";
	} catch (e) {
		if (e instanceof RangeError) return "en";
		throw e;
	}
}
function B(e, t, n, r = 0) {
	let i = new Intl.NumberFormat(z(t), {
		numberingSystem: "latn",
		minimumFractionDigits: r,
		maximumFractionDigits: n,
		useGrouping: !1
	}).format(e);
	return /^-0([.,]0+)?$/.test(i) ? i.slice(1) : i;
}
// src/history.ts
var mt = "vtherm_zone_boiler_demand/history", ht = 3e5, gt = 6e4, _t = [
	"none",
	"full",
	"full_uncounted",
	"unknown"
];
function vt(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function yt(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function bt(e) {
	let t = yt(e);
	return t === null || t < 0 ? null : t;
}
function V(e, t) {
	let n = yt(e);
	if (n === null) throw new M(t);
	return n;
}
function xt(e, t) {
	let n = e[t];
	if (!Array.isArray(n)) throw new M(t);
	return n;
}
function St(e) {
	if (!vt(e) || typeof e.id != "string" || typeof e.title != "string") throw new M("zones");
	return {
		id: e.id,
		title: e.title.trim() === "" ? e.id : e.title
	};
}
function Ct(e) {
	return e === "plugin" || e === "vt" ? e : "unknown";
}
function wt(e, t) {
	if (!Array.isArray(e) || e.length < 7 || !Array.isArray(e[6])) throw new M("points");
	let n = [];
	for (let r of e[6]) {
		if (!Array.isArray(r) || r.length !== 2) throw new M("points");
		let [e, i] = r;
		if (typeof e != "number" || !Number.isInteger(e) || e < 0 || e >= t) throw new M("points");
		n.push({
			zone: e,
			mark: typeof i == "string" && _t.includes(i) ? i : "unknown"
		});
	}
	return {
		at: V(e[0], "points"),
		votes: bt(e[1]),
		call: typeof e[2] == "boolean" ? e[2] : null,
		callOn: bt(e[3]),
		decidedBy: Ct(e[5]),
		changes: n
	};
}
function Tt(e) {
	if (!vt(e)) throw new M("answer");
	let t = V(e.from, "from"), n = V(e.to, "to");
	if (!(t < n)) throw new M("from");
	let r = xt(e, "zones").map(St), i = xt(e, "points").map((e) => wt(e, r.length));
	for (let e = 1; e < i.length; e += 1) {
		let t = i[e - 1], n = i[e];
		if (t !== void 0 && n !== void 0 && n.at < t.at) throw new M("points");
	}
	let a = [];
	for (let t of xt(e, "gaps")) {
		if (!Array.isArray(t) || t.length < 2) throw new M("gaps");
		let e = V(t[0], "gaps"), n = V(t[1], "gaps");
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
var Et = class {
	constructor(e, t) {
		this.host = e, this.retryMs = t, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.giveUps = /* @__PURE__ */ new Set(), this.onVisibility = () => {
			this.connected && globalThis.document?.visibilityState === "visible" && (this.goodAt !== void 0 && Date.now() - this.goodAt < 3e5 || (this.ask(), this.host.requestUpdate()));
		}, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.ask(), ht)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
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
				r = setTimeout(() => t({ code: "timeout" }), gt), this.giveUps.add(r);
			});
			n = Tt(await Promise.race([e.callWS({ type: mt }), t]));
		} catch (e) {
			if (!this.connected || t < this.applied) return;
			this.applied = t;
			let n = Je(e);
			typeof n == "string" && qe.includes(n) ? (this.goodAt = void 0, this.show({ kind: "not_running" })) : this.shown.kind === "view" ? this.show({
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
function Dt(e, t, n) {
	let r = e.map(([e, r]) => [Math.max(e, t), Math.min(r, n)]).filter(([e, t]) => e < t).sort((e, t) => e[0] - t[0] || e[1] - t[1]), i = [];
	for (let e of r) {
		let t = i[i.length - 1];
		t !== void 0 && e[0] <= t[1] ? t[1] = Math.max(t[1], e[1]) : i.push([e[0], e[1]]);
	}
	return i;
}
function Ot(e) {
	let { from: t, to: n } = e, r = Dt(e.gaps, t, n), i = /* @__PURE__ */ new Set([t, n]);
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
function kt(e, t) {
	let n = [];
	for (let r of e) {
		let e = n[n.length - 1];
		e !== void 0 && t(e, r) ? e.to = r.to : n.push({ ...r });
	}
	return n;
}
function At(e) {
	return e.decidedBy === "vt" ? "vt" : e.decidedBy === "unknown" || e.call === null ? "nodata" : e.call ? "heat" : "idle";
}
function jt(e) {
	let t = Ot(e), n = [], r = e.zones.map(() => "unknown");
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
			kind: t === void 0 ? "nodata" : At(t)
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
		votes: kt(i, (e, t) => e.gap === t.gap && e.votes === t.votes && e.callOn === t.callOn && e.decidedBy === t.decidedBy),
		zones: e.zones.map((e, t) => ({
			id: e.id,
			title: e.title,
			spans: kt(o[t] ?? [], (e, t) => e.kind === t.kind)
		})),
		call: kt(a, (e, t) => e.kind === t.kind)
	};
}
var H = [
	1,
	6,
	24
], Mt = 900;
function Nt(e) {
	let t = [
		e.votes.find((e) => !e.gap && (e.votes !== null || e.decidedBy === "vt")),
		e.call.find((e) => e.kind !== "nodata"),
		...e.zones.map((e) => e.spans.find((e) => e.kind !== "nodata" && e.kind !== "unknown"))
	].flatMap((e) => e === void 0 ? [] : [e.from]);
	return t.length === 0 ? e.from : Math.min(...t);
}
function Pt(e, t) {
	return e.filter((e) => e.to > t).map((e) => e.from < t ? {
		...e,
		from: t
	} : e);
}
function Ft(e, t) {
	let n = Math.min(Math.max(e.to - t * 3600, Nt(e)), e.to - Mt), r = Math.max(e.from, n);
	return r === e.from ? e : {
		...e,
		from: r,
		votes: Pt(e.votes, r),
		zones: e.zones.map((e) => ({
			...e,
			spans: Pt(e.spans, r)
		})),
		call: Pt(e.call, r)
	};
}
function U(e, t) {
	if (e.length === 0) return;
	let n = 0, r = e.length - 1;
	for (; n < r;) {
		let i = n + r + 1 >> 1;
		(e[i]?.from ?? Infinity) <= t ? n = i : r = i - 1;
	}
	return e[n];
}
var It = {
	full: 5,
	full_uncounted: 4,
	unknown: 3,
	nodata: 2,
	none: 1
}, Lt = {
	heat: 4,
	vt: 3,
	nodata: 2,
	idle: 1
};
function Rt(e, t, n, r, i) {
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
var zt = (e, t, n, r) => Rt(e, t, n, r, It), Bt = (e, t, n, r) => Rt(e, t, n, r, Lt);
function Vt(e) {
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
var Ht = /* @__PURE__ */ new Map();
function Ut(e, t, n) {
	let r = `${n}|${e}`, i = Ht.get(r);
	return i === void 0 && (i = new Intl.DateTimeFormat(z(e), t), Ht.set(r, i)), i;
}
function W(e, t) {
	return Ut(t, {
		hour: "2-digit",
		minute: "2-digit"
	}, "clock").format(/* @__PURE__ */ new Date(e * 1e3));
}
function G(e, t, n) {
	return Wt(e, t, n) ? W(e, n) : Gt(e, n);
}
function Wt(e, t, n) {
	let r = Ut(n, {
		year: "numeric",
		month: "numeric",
		day: "numeric"
	}, "day");
	return r.format(/* @__PURE__ */ new Date(e * 1e3)) === r.format(/* @__PURE__ */ new Date(t * 1e3));
}
function Gt(e, t) {
	return `${Ut(t, { weekday: "short" }, "week").format(/* @__PURE__ */ new Date(e * 1e3))} ${W(e, t)}`;
}
var Kt = [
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
function qt(e, t, n) {
	return Kt.find((r) => (t - e) / (r * 3600) <= n) ?? 6;
}
function Jt(e, t, n, r) {
	let i = [], a = /* @__PURE__ */ new Date(e * 1e3);
	if (a.setMinutes(0, 0, 0), n < 1) {
		let o = Math.round(n * 60) * 60, s = Math.floor((t - a.getTime() / 1e3) / o);
		for (let t = 0; t <= Math.min(s, 60); t += 1) {
			let n = a.getTime() / 1e3 + t * o;
			n >= e && i.push({
				at: n,
				label: W(n, r)
			});
		}
		return i;
	}
	for (let o = 0; o < 27 && a.getTime() / 1e3 <= t; o += 1) {
		let t = a.getTime() / 1e3;
		t >= e && a.getHours() % n === 0 && i.push({
			at: t,
			label: W(t, r)
		}), a.setHours(a.getHours() + 1);
	}
	return i;
}
function Yt(e, t, n) {
	let r = Math.round(e / 60);
	if (!(r >= 1)) return t("dashboard.chart.duration.less");
	let i = Math.floor(r / 60), a = r % 60, o = {
		h: B(i, n, 0),
		m: B(a, n, 0)
	};
	return t(i === 0 ? "dashboard.chart.duration.minutes" : a === 0 ? "dashboard.chart.duration.hours" : "dashboard.chart.duration.both", o);
}
function Xt(e, t, n, r) {
	let i = /* @__PURE__ */ new Map();
	for (let t of e) i.set(t.kind, (i.get(t.kind) ?? 0) + (t.to - t.from));
	return [...i.entries()].sort((e, t) => t[1] - e[1]).map(([e, i]) => `${t(e)}: ${Yt(i, n, r)}`).join("; ");
}
var Zt = [
	"none",
	"full",
	"full_uncounted",
	"unknown",
	"nodata"
];
function Qt(e, t) {
	return t(`dashboard.chart.state.${Zt.includes(e) ? e : "unknown"}`);
}
function $t(e, t) {
	return t(`dashboard.chart.call.${e}`);
}
function en(e, t, n, r) {
	return Wt(e, t, r) ? `${G(e, n, r)}–${W(t, r)}` : `${Gt(e, r)}–${Gt(t, r)}`;
}
function tn(e, t, n, r) {
	let i = Number.isFinite(t) ? Math.min(Math.max(t, e.from), e.to) : e.to, a = e.to, o = [], s = U(e.votes, i), c = n("dashboard.chart.readout.votes_label");
	if (s !== void 0) {
		let e = en(s.from, s.to, a, r);
		s.gap || s.votes === null ? o.push({
			label: c,
			text: n("dashboard.chart.readout.unknown", { range: e })
		}) : o.push({
			label: c,
			text: n("dashboard.chart.readout.votes", {
				votes: R(s.votes, n, r),
				on: L(s.callOn, r),
				range: e
			})
		}), !s.gap && s.decidedBy === "vt" && o.push({
			label: null,
			text: n("dashboard.chart.legend.vt")
		});
	}
	for (let t of e.zones) {
		let e = U(t.spans, i);
		e !== void 0 && o.push({
			label: t.title,
			text: n("dashboard.chart.readout.zone", {
				state: Qt(e.kind, n),
				range: en(e.from, e.to, a, r)
			})
		});
	}
	let l = U(e.call, i);
	return l !== void 0 && o.push({
		label: n("dashboard.chart.readout.call_label"),
		text: n("dashboard.chart.readout.call", {
			state: $t(l.kind, n),
			range: en(l.from, l.to, a, r)
		})
	}), {
		time: G(i, a, r),
		lines: o
	};
}
function nn(e) {
	return [e.time, ...e.lines.map((e) => e.label === null ? e.text : `${e.label}: ${e.text}`)].join(". ");
}
// src/chart.ts
var rn = "vtherm-zone-boiler-demand-chart", K = 36, an = 12, on = 240, sn = 640, cn = 170, ln = 140, un = 110, dn = 36, fn = 3, pn = 1.5, mn = 90, hn = 480, gn = 170, _n = 22, vn = 7, yn = 8, bn = 8, xn = [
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
], Sn = 0, q = (e) => Math.round(e * 10) / 10;
function Cn(e) {
	return T`<defs>
    <pattern id="${e}-dots" width="4" height="4" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="0.9" class="fill-heat"></circle>
    </pattern>
    <pattern id="${e}-vt" width="6" height="6" patternUnits="userSpaceOnUse">
      <path d="M0 3 H6" class="line-grey"></path>
    </pattern>
  </defs>`;
}
function wn(e, t, n, r) {
	let i = "", a = !1;
	for (let o of e) {
		let e = t(o);
		e === null ? a = !1 : (i += a ? `V${q(r(e))}H${q(n(o.to))}` : `M${q(n(o.from))} ${q(r(e))}H${q(n(o.to))}`, a = !0);
	}
	return i;
}
function Tn(e, t, n, r, i) {
	let a = "", o = !1;
	for (let s of e) {
		let e = t(s);
		e === null ? (o && (a += `V${q(i)}Z`), o = !1) : (a += o ? `V${q(r(e))}H${q(n(s.to))}` : `M${q(n(s.from))} ${q(i)}V${q(r(e))}H${q(n(s.to))}`, o = !0);
	}
	return o && (a += `V${q(i)}Z`), a;
}
var En = o`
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
`, Dn = class extends j {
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
		super(), this.whole = null, this.model = null, this.modelFor = null, this.drawings = /* @__PURE__ */ new Map(), this.cacheKey = [], this.uid = ++Sn, this.history = null, this.language = "en", this.narrow = !1, this.failed = !1, this.compact = !1, this.width = sn, this.cursor = null, this.hours = 6;
	}
	get range() {
		return H.includes(this.hours) ? this.hours : 6;
	}
	connectedCallback() {
		super.connectedCallback(), typeof ResizeObserver < "u" && (this.observer = new ResizeObserver(() => this.measure()), this.observer.observe(this));
	}
	disconnectedCallback() {
		this.observer?.disconnect(), this.observer = void 0, super.disconnectedCallback();
	}
	measure() {
		let e = Math.floor(this.clientWidth);
		e > 0 && (this.width = Math.max(on, e));
	}
	willUpdate(e) {
		this.hours = this.range;
		let t = e.has("history") && this.history !== this.modelFor;
		t && (this.modelFor = this.history, this.whole = this.history === null ? null : jt(this.history)), (t || e.has("hours")) && (this.model = this.whole === null ? null : Ft(this.whole, this.range)), this.cursor !== null && this.model !== null && this.cursor < this.model.from && (this.cursor = null);
	}
	get slim() {
		return this.narrow || this.width < hn;
	}
	get plotWidth() {
		return this.width - K - an;
	}
	x(e) {
		let t = this.model;
		return t === null ? K : K + (e - t.from) / (t.to - t.from) * this.plotWidth;
	}
	timeAt(e) {
		let t = this.model, n = this.renderRoot.querySelector(".plot");
		if (t === null || n === null) return null;
		let r = e - n.getBoundingClientRect().left, i = Math.min(1, Math.max(0, (r - K) / this.plotWidth));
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
		let n = this.cursor ?? t.to, r = t.to - t.from, { step: i, big: a } = xn.find((e) => r <= e.upTo) ?? {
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
		return this.ticks(e).map((e) => T`<line class="grid" x1=${q(this.x(e.at))} x2=${q(this.x(e.at))} y1=${t} y2=${n}></line>`);
	}
	ticks(e) {
		return Jt(e.from, e.to, qt(e.from, e.to, this.slim ? 4 : 6), this.language);
	}
	noData(e, t, n) {
		let r = this.x(e.from), i = Math.max(pn, this.x(e.to) - r), a = I(this.language)("dashboard.chart.legend.nodata");
		return T`<rect class="nodata" x=${q(r)} y=${t} width=${q(i)} height=${n}></rect>
      ${i < mn ? D : T`<text class="axis-text" x=${q(r + i / 2)} y=${q(t + n / 2 + 4)} text-anchor="middle">${a}</text>`}`;
	}
	cursorLine(e, t) {
		if (this.cursor === null) return D;
		let n = q(this.x(this.cursor));
		return T`<line class="cursor" x1=${n} x2=${n} y1=${e} y2=${t}></line>`;
	}
	votesChart(e, t) {
		let n = this.compact ? un : this.slim ? ln : cn, r = yn, i = n - bn, a = this.cached("votes", () => {
			let n = Vt(e.votes), a = (e) => i - e / n.max * (i - r), o = (e) => this.x(e), s = `zbd${this.uid}-votes`, c = (e) => e === null ? null : Math.min(e, n.max), l = (e) => e.gap ? null : c(e.votes), u = (e) => (t) => t.gap || t.decidedBy !== "plugin" ? null : c(e(t)), d = [];
			for (let t of e.votes) {
				if (!t.gap && (t.votes !== null || t.decidedBy === "vt")) continue;
				let e = d[d.length - 1];
				e !== void 0 && e.to === t.from ? e.to = t.to : d.push({
					from: t.from,
					to: t.to
				});
			}
			let f = u((e) => e.callOn), p = wn(e.votes, f, o, a), m = null, h = null;
			for (let t of e.votes) {
				let e = f(t);
				e !== null && (e !== h && (m = {
					from: t.from,
					on: e
				}), h = e);
			}
			let ee = ({ from: e, on: n }) => {
				let r = a(n) - 7, i = q(o(e)) + 6, s = this.width - an, c = i + gn <= s;
				return T`<text class="limit-text" x=${c ? i : s} text-anchor=${c ? "start" : "end"} y=${q(r < 20 ? a(n) + 17 : r)}>${t("dashboard.chart.limit_label", { n: L(n, this.language) })}</text>`;
			}, te = e.votes.filter((e) => !e.gap && e.decidedBy === "vt"), ne = (e, t, n) => T`<rect class=${n} x=${q(o(e.from))} y=${r} width=${q(Math.max(.6, o(e.to) - o(e.from)))} height=${i - r} fill=${t}></rect>`;
			return T`${Cn(s)}
      ${n.ticks.map((e) => T`<line class="grid" x1=${K} x2=${this.width - an} y1=${q(a(e))} y2=${q(a(e))}></line>
          <text class="axis-text" x=${30} y=${q(a(e)) + 4} text-anchor="end">${L(e, this.language)}${n.over && e === n.max ? "+" : ""}</text>`)}
      ${this.verticals(e, r, i)}
      ${d.map((e) => this.noData(e, r, i - r))}
      ${te.map((e) => ne(e, `url(#${s}-vt)`, "band-vt"))}
      <path class="votes-area" d=${Tn(e.votes, l, o, a, a(0))}></path>
      <path class="votes-line" d=${wn(e.votes, l, o, a)}></path>
      <path class="halo" d=${p}></path>
      <path class="limit-on" d=${p}></path>
      ${m === null ? D : ee(m)}`;
		});
		return w`<svg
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
			let n = q(this.x(t.from)), r = q(Math.max(pn, this.x(t.to) - this.x(t.from)));
			switch (t.kind) {
				case "full":
				case "heat": return T`<rect class="heat" x=${n} y=${fn} width=${r} height=${30}></rect>`;
				case "full_uncounted": return T`<rect class="outline" x=${n} y=${fn} width=${r} height=${30} fill="url(#${e}-dots)"></rect>`;
				case "vt": return T`<rect x=${n} y=${fn} width=${r} height=${30} fill="url(#${e}-vt)"></rect>`;
				case "none":
				case "idle": return T`<rect class="baseline" x=${n} y=${31} width=${r} height="2"></rect>`;
				default: return this.noData(t, fn, 30);
			}
		}, a = this.cached(e, () => ({
			label: r(),
			body: T`${Cn(e)} ${this.verticals(n, 0, dn)} ${t().map(i)}`
		}));
		return w`<svg
      width=${this.width}
      height=${dn}
      viewBox="0 0 ${this.width} ${dn}"
      role="img"
      aria-label=${a.label}
    >
      ${a.body} ${this.cursorLine(0, dn)}
    </svg>`;
	}
	axis(e, t) {
		let n = this.width - an;
		return this.cached(`axis|${t}`, () => {
			let r = (e) => Math.max(44, (e.length / 2 + t.length) * vn + 8), i = this.ticks(e).filter((e) => this.x(e.at) < n - r(e.label));
			return w`<svg width=${this.width} height=${_n} viewBox="0 0 ${this.width} ${_n}" aria-hidden="true">
        ${i.map((e) => T`<text class="axis-text" x=${q(this.x(e.at))} y="14" text-anchor="middle">${e.label}</text>`)}
        <text class="axis-text" x=${n} y="14" text-anchor="end">${t}</text>
      </svg>`;
		});
	}
	legend(e) {
		let t = (t, n) => w`<li><span class="sw ${t}"></span>${e(n)}</li>`;
		return w`<h4 class="title">${e("dashboard.chart.legend.title")}</h4>
    <ul class="legend" aria-label=${e("dashboard.chart.legend.title")}>
      ${t("line", "dashboard.chart.legend.votes")} ${t("dashed", "dashboard.chart.legend.limit_on")}
      ${t("full", "dashboard.chart.legend.full")} ${t("uncounted", "dashboard.chart.legend.uncounted")}
      ${t("none", "dashboard.chart.legend.none")} ${t("nodata", "dashboard.chart.legend.nodata")}
      ${t("vt", "dashboard.chart.legend.vt")}
    </ul>`;
	}
	readout(e, t) {
		if (this.cursor === null) return w`<p class="hint">${t("dashboard.chart.hint")}</p>`;
		let n = tn(e, this.cursor, t, this.language);
		return w`<div class="readout">
      <h4 class="title time">${t("dashboard.chart.readout.title", { time: n.time })}</h4>
      <p class="about">${t("dashboard.chart.readout.note")}</p>
      <ul>
      ${n.lines.map((e) => w`<li>${e.label === null ? "" : w`<strong>${e.label}:</strong> `}${e.text}</li>`)}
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
		return w`<div class="ranges" role="group" aria-label=${e("dashboard.chart.range")}>
      ${H.map((t) => w`<button type="button" aria-pressed=${this.range === t ? "true" : "false"} @click=${() => this.hours = t}>
            ${e("dashboard.chart.duration.hours", { h: B(t, this.language, 0) })}
          </button>`)}
    </div>`;
	}
	render() {
		let e = I(this.language), t = this.model, n = this.whole;
		if (t === null || n === null) return w``;
		if (t.empty) return w`<p class="empty">${e("dashboard.chart.empty")}</p>`;
		this.sync(t);
		let r = Math.max(1, Math.floor(this.plotWidth)), i = Date.now() / 1e3, a = this.failed ? G(t.to, i, this.language) : e("dashboard.chart.now"), o = this.cursor ?? t.to, s = this.cursor === null ? G(t.to, i, this.language) : G(o, t.to, this.language), c = (e, n, r, i, a) => w`<div class="row-label"><span>${r}</span><span class="row-state">${s}: ${i}</span></div>
        ${this.bar(e, n, t, () => `${r}: ${a()}`)}`, l = () => c(`zbd${this.uid}-call`, () => Bt(t.call, t.from, t.to, r), e("dashboard.chart.call_row"), $t(U(t.call, o)?.kind ?? "nodata", e), () => Xt(t.call, (t) => $t(t, e), e, this.language));
		if (this.compact) return w`<h4 class="title">${e("dashboard.chart.votes_title")}</h4>
        ${this.votesChart(t, e)} ${l()} ${this.axis(t, a)}`;
		let u = t.from > t.to - this.range * 3600 + 60;
		return w`
      ${this.ranges(e)}
      ${u ? w`<p class="about">${e("dashboard.chart.since", { time: G(Nt(n), t.to, this.language) })}</p>` : D}
      ${this.failed ? w`<p class="note">${e("dashboard.chart.failed", { time: a })}</p>` : D}
      <div
        class="plot"
        tabindex="0"
        role="slider"
        aria-label=${e("dashboard.chart.slider")}
        aria-valuemin=${t.from}
        aria-valuemax=${t.to}
        aria-valuenow=${o}
        aria-valuetext=${nn(tn(n, o, e, this.language))}
        @click=${this.pick}
        @pointermove=${this.hover}
        @keydown=${this.move}
      >
        <h4 class="title">${e("dashboard.chart.votes_title")}</h4>
        ${this.votesChart(t, e)}
        ${t.zones.length === 0 ? D : w`<h4 class="title">${e("dashboard.chart.zones_title")}</h4>`}
        ${t.zones.map((n, i) => c(`zbd${this.uid}-z${i}`, () => zt(n.spans, t.from, t.to, r), n.title, Qt(U(n.spans, o)?.kind ?? "unknown", e), () => Xt(n.spans, (t) => Qt(t, e), e, this.language)))}
        ${l()}
        ${this.axis(t, a)}
      </div>
      ${this.readout(n, e)} ${this.legend(e)}
    `;
	}
	static {
		this.styles = En;
	}
};
function On() {
	customElements.get("vtherm-zone-boiler-demand-chart") || customElements.define(rn, Dn);
}
// src/wording.ts
var kn = {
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
}, An = [
	"alone",
	"together",
	"lasting"
], jn = {
	nothing: ["pause", "idle"],
	below_limit: ["pause", "idle"],
	too_short: ["pause", "idle"],
	not_open: ["pause", "idle"],
	resting: ["pause", "idle"],
	all_silent: ["warning", "warning"],
	opening_unknown: ["warning", "warning"],
	no_zone_data: ["warning", "warning"]
}, Mn = "—", Nn = /\{\w+\}/, Pn = "entity.binary_sensor.heat_call.state_attributes.reason.state.", Fn = "entity.sensor.zone_request.state_attributes.role.state.", In = "entity.sensor.zone_request.state_attributes.problem.state.";
function Ln(e, t, n) {
	let r = e(t, n);
	return r === t || Nn.test(r) ? null : r;
}
function Rn(e, t, n, r = 0) {
	return e === null ? Mn : B(e, t, n, r);
}
function zn(e, t) {
	return `${B(e, t, 0)}\u00a0W`;
}
function Bn(e, t) {
	return e === null ? Mn : `${B(e, t, 1)}%`;
}
function J(e, t, n, r, i = 0) {
	return e === null ? Mn : `${B(e, n, r, i)}\u00a0${t}`.trim();
}
function Vn(e, t) {
	return Ln(e, `${In}${t}`) ?? e("dashboard.problem_unknown");
}
function Hn(e, t, n) {
	return Ln(e, `issues.${t}.title`, n) ?? e("dashboard.repair_unknown");
}
function Y(e, t, n) {
	return {
		icon: e,
		text: n,
		tone: t
	};
}
function Un(e, t) {
	let n = t(`dashboard.${e.kind}`);
	return e.kind === "not_running" ? Y("warning", "warning", n) : Y("unknown", "unknown", n);
}
function Wn(e, t) {
	if (e.role !== "adds" || e.member !== null || e.points === null) return !1;
	if (!e.may_call && e.points === 0) return !0;
	let n = t.house?.threshold_w ?? null;
	return e.way !== "percent" || e.demand === null || e.power_w === null || n === null || n <= 0 ? !1 : e.demand * e.power_w / n > (e.points + 1) * 1.02;
}
function Gn(e) {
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
function Kn(e, t, n, r) {
	let i = [];
	if (e.role !== null && e.role !== "unreadable" && t.reason !== "evaluation_failed") {
		let a = (e, n) => J(e, t.unit, r, 2, n);
		e.temperature !== null && i.push(a(e.temperature, 0)), e.setpoint !== null && e.blocked !== "zone_off" && i.push(n("dashboard.overview.zone.setpoint", { setpoint: a(e.setpoint, 0) })), e.shortfall !== null && e.state !== "skipped" && i.push(e.shortfall > 0 ? n("dashboard.overview.zone.missing", { lack: a(e.shortfall, 1) }) : n("dashboard.overview.zone.reached"));
	}
	return i.length === 0 ? n("dashboard.overview.zone.unknown") : i.join(", ");
}
function qn(e) {
	return e.length > 0 && e.every((e) => e.blocked === "zone_off");
}
function Jn(e) {
	let t = e.filter((e) => e.state === "asks");
	return t.length === 1 && t[0]?.may_call === !1;
}
function Yn(e, t, n) {
	let r = e.reason, i = r === "evaluation_failed", a = r === "vt_not_readable", o = Ln(n, `${Pn}${r}`);
	if (e.answer === "heat") {
		let e;
		return e = An.includes(r) && o !== null ? o : n(i ? "dashboard.house.why.last_failed" : a ? "dashboard.house.why.last_blind" : "dashboard.house.why.unknown"), {
			head: Y("flame", "heat", n("dashboard.house.head.heat")),
			why: e
		};
	}
	if (e.answer === "idle") {
		let s = Object.hasOwn(jn, r) ? jn[r] : void 0, [c, l] = s ?? ["warning", "warning"], u;
		if (u = i ? n("dashboard.house.why.last_failed") : a ? n("dashboard.house.why.last_blind") : s === void 0 || o === null ? n("dashboard.house.why.unknown") : o, r === "nothing") {
			if (qn(e.zones)) u = n("dashboard.house.why.all_off");
			else if (t) return {
				head: Y(c, l, n("dashboard.house.head.not_called")),
				why: n("dashboard.house.why.none_readable_asks")
			};
			return {
				head: Y(c, l, n("dashboard.house.head.no_heat")),
				why: u
			};
		}
		return r === "no_zone_data" && e.zones.length === 0 && (u = n("dashboard.house.why.no_zone")), (r === "below_limit" || r === "too_short" || r === "not_open") && Jn(e.zones) && ([c, l] = ["warning", "warning"], u = n("dashboard.house.why.not_alone")), {
			head: Y(c, l, n("dashboard.house.head.not_called")),
			why: u
		};
	}
	let s;
	return s = n(i ? "dashboard.house.why.defer_failed" : a ? "dashboard.house.why.defer_blind" : r === "bad_params" ? "dashboard.house.why.defer_bad_params" : r === "no_clock" ? "dashboard.house.why.defer_no_clock" : "dashboard.house.why.defer_other"), {
		head: Y("unknown", "unknown", n("dashboard.house.head.defer")),
		why: s
	};
}
function Xn(e, t) {
	switch (e) {
		case "active": return Y("check", "idle", t("dashboard.house.control.active"));
		case "waiting": return Y("unknown", "unknown", t("dashboard.house.control.waiting"));
		case "unsupported":
		case "taken":
		case "not_configured": return Y("warning", "warning", t(`dashboard.house.control.${e}`));
		default: return Y("unknown", "unknown", t("dashboard.house.control.unknown"));
	}
}
function Zn(e, t, n) {
	let r = [];
	if (e.state === "on" ? r.push(Y("flame", "heat", t("dashboard.house.boiler.on"))) : e.state === "off" ? r.push(Y("pause", "idle", t("dashboard.house.boiler.off"))) : r.push(Y("unknown", "unknown", t("dashboard.house.boiler.unknown"))), e.notReady && r.push(Y("warning", "warning", t("dashboard.house.boiler.not_ready"))), e.startsIn !== null && e.startsIn > 0) {
		let i = B(Math.round(e.startsIn), n, 0), a = t("dashboard.house.boiler.starts_in", { n: i }).replace(`${i} `, `${i}\u00a0`);
		r.push(Y("pause", "idle", a));
	}
	return r;
}
function Qn(e, t, n, r) {
	let i = { zone: e.title };
	return e.holds ? e.may_call ? e.way === null || e.to_end === null ? n("dashboard.house.end.unknown", i) : e.way === "percent" ? n("dashboard.house.end.percent", {
		...i,
		left: Bn(e.to_end, r)
	}) : n("dashboard.house.end.temperature", {
		...i,
		left: J(e.to_end, t.unit, r, 2)
	}) : n("dashboard.house.end.others", i) : n("dashboard.house.end.along", i);
}
function $n(e, t, n, r) {
	let i = e.zones.filter((e) => e.member !== null);
	if (e.house?.ran === !0) return i.map((t) => Qn(t, e, n, r));
	if (i.length > 0) return [n("dashboard.house.limits.taken_back")];
	let a = [n("dashboard.house.limits.sum")], o = e.house?.threshold_w ?? null;
	return o !== null && o > 0 && e.zones.some((e) => e.way === "percent" && e.state === "asks") && a.push(n("dashboard.house.limits.power", {
		n: 100,
		power: zn(o, r)
	})), (t.some((e) => !e.may_call) || e.zones.some((t) => t.may_call && Wn(t, e))) && a.push(n("dashboard.house.limits.capped")), a;
}
function er(e, t, n) {
	let r = [];
	e.countThreshold !== null && e.countThreshold > 0 && r.push(t("dashboard.house.vt_limits.devices", {
		count: Rn(e.count, n, 0),
		n: B(e.countThreshold, n, 2)
	})), e.powerThreshold !== null && e.powerThreshold > 0 && r.push(t("dashboard.house.vt_limits.power", {
		p: e.power === null ? Mn : `${B(e.power, n, 2)}\u00a0${e.powerUnit}`.trim(),
		m: B(e.powerThreshold, n, 2)
	}));
	let i = t("dashboard.house.vt_limits.head");
	return Y("warning", "warning", r.length === 0 ? i : `${i}: ${r.join("; ")}`);
}
function tr(e, t) {
	return Array.isArray(e.callers) ? e.callers.length === 0 ? t("dashboard.house.vt_callers.none") : t("dashboard.house.vt_callers.heating", { names: e.callers.join(", ") }) : null;
}
function nr(e, t, n, r) {
	let i = Zn(t, n, r);
	if (e.kind !== "view") return {
		repairs: [],
		head: Un(e, n),
		why: null,
		decides: null,
		boiler: i,
		limits: [],
		vtLimits: e.kind === "not_running" && t.present ? er(t, n, r) : null,
		vtCallers: e.kind === "not_running" && t.present ? tr(t, n) : null,
		zones: null
	};
	let a = e.view, o = a.reason === "evaluation_failed" ? null : Gn(a.zones), { head: s, why: c } = Yn(a, o !== null && [
		o.unreadable,
		o.silent,
		o.noWay,
		o.noPercent,
		o.noPower
	].some((e) => e.length > 0), n), l = a.control === "active" || a.control === "waiting", u = a.house !== null && a.control === "active" && a.answer !== "defer" && o !== null ? $n(a, o.counted, n, r) : [], d = a.control === "unsupported" || a.answer === "defer" && l;
	return {
		repairs: a.issues.map((e) => Hn(n, e.key, e.placeholders)),
		head: s,
		why: c,
		decides: a.answer === "defer" && a.control === "active" ? null : Xn(a.control, n),
		boiler: i,
		limits: u,
		vtLimits: d && t.present ? er(t, n, r) : null,
		vtCallers: d && t.present ? tr(t, n) : null,
		zones: o === null ? null : {
			counted: o.counted.map((e) => e.points === null ? e.title : `${e.title} (${R(e.points, n, r, !0)})`),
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
function rr(e, t, n, r) {
	let i = e.way === null && e.role === "no_way", a = [];
	if ((e.way === "temperature" || i) && e.shortfall !== null) {
		let i = e.shortfall, o = J(Math.abs(i), t.unit, r, 2);
		i > 0 ? a.push(n("dashboard.zone.lack", { lack: o })) : i < 0 ? a.push(n("dashboard.zone.above", { over: o })) : a.push(n("dashboard.zone.at"));
	}
	if ((e.way === "percent" || i) && e.demand !== null) {
		let t = Bn(e.demand, r);
		a.push(e.power_w === null ? n("dashboard.zone.request", { demand: t }) : n("dashboard.zone.request_power", {
			demand: t,
			power: zn(e.power_w, r)
		}));
	}
	return a;
}
function ir(e, t, n, r) {
	let i = [], a = t.house?.ran === !0, o = (n) => e.way === "percent" ? Bn(n, r) : J(n, t.unit, r, 2), s = e.way === "percent" ? "pct" : "k";
	return e.may_call ? e.way !== null && e.own_limit !== null ? i.push(n(`dashboard.zone.alone_${s}`, { limit: o(e.own_limit) })) : e.way === "percent" && e.power_w !== null && (t.house?.threshold_w ?? null) !== null && i.push(n("dashboard.zone.alone_never")) : i.push(n("dashboard.zone.not_alone")), a && e.holds && (e.may_call ? e.way !== null && e.to_end !== null && i.push(n(`dashboard.zone.until_${s}`, { left: o(e.to_end) })) : i.push(n("dashboard.zone.until_others"))), i;
}
function ar(e, t, n, r) {
	if (e.kind !== "view") return {
		head: Un(e, n),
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
	if (i.reason === "evaluation_failed") return o(Y("unknown", "unknown", n("dashboard.zone.failed")));
	let s = i.zones.find((e) => e.id === t);
	if (s === void 0) return i.others.includes(t) ? o(Y("pause", "idle", n("dashboard.zone.others"))) : o(Y("unknown", "unknown", n("dashboard.zone.neither")));
	let c = s.problem === null ? [] : [Vn(n, s.problem)];
	if (s.role === null || s.role === "unreadable") return {
		...o(Y("unknown", "unknown", n("dashboard.zone.unknown"))),
		why: c
	};
	if (s.state === "skipped") {
		let e = s.blocked === "window_open" || s.blocked === "cooling";
		return {
			...o(Y("pause", "idle", n(`dashboard.zone.${s.blocked === "zone_off" ? "off" : e ? s.blocked : "skipped"}`))),
			why: c
		};
	}
	let l = Object.hasOwn(kn, s.role) ? kn[s.role] : void 0, u = Ln(n, `${Fn}${s.role}`);
	if (l === void 0 || u === null) return {
		...o(Y("unknown", "unknown", n("dashboard.zone.role_unknown"))),
		why: c
	};
	let [d, f] = s.role === "adds" && s.points === 0 && s.member === null ? ["pause", "idle"] : l, p = rr(s, i, n, r);
	if (Wn(s, i)) {
		let e = s.may_call && s.own_limit !== null;
		p.push(e ? n("dashboard.zone.held_under", { limit: Bn(s.own_limit, r) }) : n("dashboard.zone.held"));
	}
	p.push(...c);
	let m = s.role !== "no_way" && s.points !== null && s.points > 0 ? n("dashboard.zone.part", {
		points: R(s.points, n, r),
		n: 100
	}) : null;
	return {
		head: Y(d, f, u),
		why: p,
		part: m,
		limits: ir(s, i, n, r),
		note: a
	};
}
// src/gauge.ts
function or(e, t) {
	let n = e.zones.map((e) => e.points ?? 0).filter((e) => e > 0), r = [], i = 0;
	for (let e of n.sort((e, t) => t - e).slice(0, -1)) i += e, i < Math.min(t, 150) && r.push(i);
	return r;
}
function sr(e, t, n) {
	if (e.house === null || e.reason === "evaluation_failed") return null;
	let r = e.answer === "defer" || e.reason === "no_zone_data" && e.zones.length > 0 ? null : e.house.points, i = e.control === "active", a = e.house.ran, o = i && !a ? 100 : null, s;
	if (!i) s = Xn(e.control, t).text;
	else if (a) {
		let n = e.zones.filter((e) => e.holds).length;
		s = t("dashboard.overview.gauge.ran", { n });
	} else s = t("dashboard.overview.gauge.start", { n: 100 });
	let c = r === null ? t("dashboard.overview.gauge.aria_unknown") : t("dashboard.overview.gauge.aria", {
		value: R(r, t, n),
		why: s
	}), l = {
		max: 150,
		value: r,
		joints: r === null ? [] : or(e, r),
		start: o,
		valueText: L(r, n),
		unitText: r === null ? "" : ft(r, t, n),
		caption: s,
		label: c
	};
	return i ? l : {
		...l,
		why: s
	};
}
function X(e, t, n, r) {
	let i = Math.PI * (1 - Math.min(1, Math.max(0, e / t)));
	return {
		x: n + r * Math.cos(i),
		y: n - r * Math.sin(i)
	};
}
function cr(e, t = !0) {
	let n = X(0, e.max, 100, 78), r = X(e.max, e.max, 100, 78), i = `M${n.x} ${n.y}A78 78 0 0 1 ${r.x} ${r.y}`, a = "";
	if (e.value !== null && e.value > 0) {
		let t = X(e.value, e.max, 100, 78);
		a = `M${n.x} ${n.y}A78 78 0 0 1 ${t.x} ${t.y}`;
	}
	let o = (t, n, r) => {
		let i = X(t, e.max, 100, 71 - r), a = X(t, e.max, 100, 85 + r);
		return T`<line class=${n} x1=${i.x} y1=${i.y} x2=${a.x} y2=${a.y}></line>`;
	}, s = D;
	if (e.start !== null) {
		let t = X(e.start, e.max, 100, 95);
		s = T`${o(e.start, "halo", 6)}${o(e.start, "start", 6)}
      <text class="mark" x=${t.x} y=${t.y + 3}>${e.start}</text>`;
	}
	return w`<svg class="gauge" viewBox="0 0 200 125" role="img" aria-label=${e.label}>
    <path class="track" d=${i}></path>
    ${a === "" ? D : T`<path class="filled" d=${a}></path>`}
    ${e.joints.map((e) => o(e, "joint", 0))} ${s}
    <text class="big" x=${100} y="78" text-anchor="middle">${e.valueText}</text>
    <text class="unit" x=${100} y="95" text-anchor="middle">${e.unitText}</text>
    ${e.why === void 0 ? T`<text class="small" x=${100} y="118" text-anchor="middle">${e.caption}</text>` : D}
  </svg>${e.why === void 0 || !t ? D : w`<p class="grey small why">${e.why}</p>`}`;
}
var lr = o`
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
`, ur = "/config/repairs", dr = {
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
function fr(e) {
	return w`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${(dr[e] ?? dr.unknown ?? []).map((e) => T`<path d=${e}></path>`)}</svg>`;
}
function Z(e, t = "") {
	return w`<div class="line ${e.tone} ${t}">${fr(e.icon)}<span class="text">${e.text}</span></div>`;
}
var pr = o`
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
function Q(e, t) {
	return t.length === 0 ? D : w`<p class="grey small">${e}: ${t.join(", ")}</p>`;
}
function mr(e, t) {
	return w`<p class="counted">
    <strong>${t("dashboard.house.zones.counted", {
		n: e.counted.length,
		m: e.total
	})}</strong>${e.counted.length === 0 ? D : w`<span class="names">: ${e.counted.join(", ")}</span>`}
  </p>`;
}
function hr(e, t, n) {
	let r = e.zones;
	return r === null ? t.kind === "view" ? w`<p class="grey small">${n("dashboard.house.zones.not_checked")}</p>` : D : w`
    ${mr(r, n)}
    ${Q(n("dashboard.house.zones.closed"), r.closed)}
    ${Q(n("dashboard.house.zones.opening_unknown"), r.openingUnknown)}
    ${Q(n("dashboard.house.zones.held_open"), r.heldOpen)}
    ${Q(n("dashboard.house.zones.silent"), r.silent)}
    ${Q(n("dashboard.house.zones.no_way"), r.noWay)}
    ${Q(n("dashboard.house.zones.no_percent"), r.noPercent)}
    ${Q(n("dashboard.house.zones.no_power"), r.noPower)}
    ${Q(n("dashboard.house.zones.not_alone"), r.notAlone)}
    ${Q(n("dashboard.house.zones.unreadable"), r.unreadable)}
  `;
}
// src/zone_list.ts
function gr(e, t, n, r = !1) {
	if (e.kind !== "view") return [];
	let i = e.view, a = new Intl.Collator(z(n));
	return i.zones.filter((e) => !(r && e.state === "skipped" && e.blocked === "zone_off")).sort((e, t) => a.compare(e.title, t.title) || (e.id < t.id ? -1 : +(e.id > t.id))).map((r) => {
		let a = ar(e, r.id, t, n);
		return {
			id: r.id,
			title: r.title,
			points: r.state === "asks" || r.state === "none" ? R(r.points, t, n, !0) : null,
			some: (r.points ?? 0) > 0,
			reason: a.head.text,
			detail: a.why.length === 0 ? null : a.why.join(" · "),
			temperature: Kn(r, i, t, n)
		};
	});
}
function _r(e, t, n, r = !1) {
	if (e.kind === "loading") return w`<p class="grey">${n("dashboard.loading")}</p>`;
	if (e.kind === "unreadable") return w`<p class="grey">${n("dashboard.unreadable")}</p>`;
	if (t.length === 0) {
		let t = e.kind === "view" && e.view.reason === "evaluation_failed", i = r && e.kind === "view" && e.view.zones.length > 0, a = "dashboard.overview.no_zones";
		return t ? a = "dashboard.house.zones.not_checked" : i && (a = "dashboard.cards.zones.none_on"), w`<p class="grey">${n(a)}</p>`;
	}
	return w`<ul class="zones">
    ${t.map((e) => w`<li>
        <div class="who">
          <span class="name">${e.title}</span>
          ${e.points === null ? D : w`<span class=${e.some ? "points" : "points zero"}>${e.points}</span>`}
        </div>
        <dl>
          <dt>${n("dashboard.overview.zone.asks")}</dt>
          <dd class="reason">${e.reason}${e.detail === null ? D : w`<span class="detail">${e.detail}</span>`}</dd>
          <dt>${n("dashboard.overview.zone.temperature")}</dt>
          <dd class="temperature">${e.temperature}</dd>
        </dl>
      </li>`)}
  </ul>`;
}
var vr = o`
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
`, yr = "vtherm-zone-boiler-demand-boiler-card", br = "vtherm-zone-boiler-demand-chart-card", xr = "vtherm-zone-boiler-demand-zones-card", Sr = "https://github.com/Shadow-230/vtherm-zone-boiler-demand", Cr = {
	title: null,
	hours: 6,
	hideOff: !1
};
function $() {
	return globalThis.document?.documentElement?.lang || globalThis.navigator?.language || "en";
}
function wr(e) {
	return typeof e == "number" ? H.find((t) => t === e) ?? null : typeof e == "string" ? H.find((t) => String(t) === e) ?? null : null;
}
function Tr(e, t, n) {
	if (typeof t != "object" || !t || Array.isArray(t)) throw Error(n("dashboard.cards.error.config"));
	let r = t, i = { ...Cr }, a = r.title;
	if (a != null) {
		if (typeof a != "string") throw Error(n("dashboard.cards.error.title"));
		a.trim() !== "" && (i.title = a);
	}
	if (e === "chart" && r.hours !== void 0 && r.hours !== null) {
		let e = wr(r.hours);
		if (e === null) throw Error(n("dashboard.cards.error.hours"));
		i.hours = e;
	}
	if (e === "zones" && r.hide_off !== void 0 && r.hide_off !== null) {
		if (typeof r.hide_off != "boolean") throw Error(n("dashboard.cards.error.hide_off"));
		i.hideOff = r.hide_off;
	}
	return i;
}
var Er = {
	title: "dashboard.cards.form.title",
	hours: "dashboard.cards.form.hours",
	hide_off: "dashboard.cards.form.hide_off"
}, Dr = { title: "dashboard.cards.form.title_help" };
function Or(e) {
	let t = () => I($()), n = [{
		name: "title",
		selector: { text: {} }
	}];
	if (e === "chart") {
		let e = $(), t = I(e);
		n.push({
			name: "hours",
			default: "6",
			selector: { select: {
				mode: "dropdown",
				options: H.map((n) => ({
					value: String(n),
					label: t("dashboard.chart.duration.hours", { h: B(n, e, 0) })
				}))
			} }
		});
	}
	e === "zones" && n.push({
		name: "hide_off",
		default: !1,
		selector: { boolean: {} }
	});
	let r = (e, n) => {
		let r = n?.name ?? "", i = Object.hasOwn(e, r) ? e[r] : void 0;
		return i === void 0 ? void 0 : t()(i);
	};
	return {
		schema: n,
		computeLabel: (e) => r(Er, e),
		computeHelper: (e) => r(Dr, e),
		assertConfig: (n) => void Tr(e, n, t())
	};
}
var kr = {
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
}, Ar = [
	pr,
	lr,
	vr,
	o`
    :host {
      padding: 0;
    }
    .box {
      box-sizing: border-box;
      height: 100%;
      min-width: 0;
      padding: 16px;
      color: var(--primary-text-color);
      background: var(--ha-card-background, var(--card-background-color, #ffffff));
      border-radius: var(--ha-card-border-radius, 12px);
      border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color, #cccccc));
      box-shadow: var(--ha-card-box-shadow, none);
    }
    .gauge-block .gauge {
      max-width: 260px;
    }
  `
], jr = class extends j {
	constructor(...e) {
		super(...e), this.settings = Cr;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = dt($(), this.current), n = this.admin;
		this.current = e, (dt($(), e) !== t || this.admin !== n) && this.requestUpdate(), this.begin();
	}
	get admin() {
		return this.current?.user?.is_admin !== !1;
	}
	setConfig(e) {
		this.settings = Tr(this.name, e, I(dt($(), this.current))), this.requestUpdate();
	}
	getCardSize() {
		return 6;
	}
	getGridOptions() {
		return {
			columns: 12,
			rows: "auto",
			min_columns: 6
		};
	}
	render() {
		let e = dt($(), this.current), t = I(e);
		return w`<div class="box"><h3>${this.settings.title ?? t(`dashboard.cards.${this.name}.title`)}</h3>${this.body(t, e)}</div>`;
	}
	static {
		this.styles = Ar;
	}
}, Mr = class extends jr {
	constructor(...e) {
		super(...e), this.name = "boiler", this.poll = new Ye(this);
	}
	static getStubConfig() {
		return {};
	}
	static getConfigForm() {
		return Or("boiler");
	}
	begin() {
		this.poll.begin();
	}
	body(e, t) {
		let n = this.poll.shown, r = nr(n, kr, e, t), i = n.kind === "view" ? sr(n.view, e, t) : null, a = i === null || i.value === null ? null : i;
		return w`<div class="stack">
      ${r.repairs.map((e) => {
			let t = Z({
				icon: "warning",
				text: e,
				tone: "warning"
			});
			return this.admin ? w`<a class="repair" href=${ur}>${t}</a>` : t;
		})}
      ${Z(r.head, "head")} ${r.why === null ? D : w`<p class="why">${r.why}</p>`}
      ${r.decides === null || r.decides.icon === "check" ? D : Z(r.decides, "small")}
      ${a === null ? D : w`<div class="gauge-block"><h4>${e("dashboard.overview.votes")}</h4>${cr(a, !1)}</div>`}
      ${r.limits.map((e) => w`<p class="grey small">${e}</p>`)}
      ${hr(r, n, e)}
    </div>`;
	}
}, Nr = class extends jr {
	constructor(...e) {
		super(...e), this.name = "chart", this.history = new Et(this, Ke);
	}
	static getStubConfig() {
		return {};
	}
	static getConfigForm() {
		return Or("chart");
	}
	begin() {
		this.history.begin();
	}
	body(e, t) {
		let n = this.history.shown;
		return n.kind === "loading" ? w`<p class="grey">${e("dashboard.loading")}</p>` : n.kind === "not_running" ? w`${Z({
			icon: "warning",
			text: e("dashboard.not_running"),
			tone: "warning"
		})}` : n.kind === "unreadable" ? w`<p class="grey">${e("dashboard.chart.unreadable")}</p>` : w`<vtherm-zone-boiler-demand-chart
      .history=${n.view}
      .hours=${this.settings.hours}
      .language=${t}
      .narrow=${!1}
      .failed=${n.failed || this.history.old}
    ></vtherm-zone-boiler-demand-chart>`;
	}
	getCardSize() {
		return 8;
	}
}, Pr = class extends jr {
	constructor(...e) {
		super(...e), this.name = "zones", this.poll = new Ye(this);
	}
	static getStubConfig() {
		return {};
	}
	static getConfigForm() {
		return Or("zones");
	}
	begin() {
		this.poll.begin();
	}
	body(e, t) {
		let n = this.poll.shown;
		if (n.kind === "not_running") return w`${Z({
			icon: "warning",
			text: e("dashboard.not_running"),
			tone: "warning"
		})}`;
		let r = this.settings.hideOff;
		return _r(n, gr(n, e, t, r), e, r);
	}
	getCardSize() {
		let e = this.poll.shown, t = gr(e, I("en"), "en", this.settings.hideOff).length;
		return 2 + 2 * Math.max(1, t);
	}
}, Fr = [
	{
		name: "boiler",
		tag: yr,
		element: Mr
	},
	{
		name: "chart",
		tag: br,
		element: Nr
	},
	{
		name: "zones",
		tag: xr,
		element: Pr
	}
];
function Ir() {
	On();
	for (let e of Fr) customElements.get(e.tag) || customElements.define(e.tag, e.element);
}
function Lr(e = $) {
	let t = window;
	Array.isArray(t.customCards) || (t.customCards = []);
	for (let n of Fr) {
		if (t.customCards.some((e) => e?.type === n.tag)) continue;
		let r = {
			type: n.tag,
			preview: !0,
			documentationURL: Sr
		};
		Object.defineProperties(r, {
			name: {
				enumerable: !0,
				get: () => I(e())(`dashboard.cards.${n.name}.title`)
			},
			description: {
				enumerable: !0,
				get: () => I(e())(`dashboard.cards.${n.name}.description`)
			}
		}), t.customCards.push(r);
	}
}
Ir(), Lr();
export { yr as BOILER_CARD_TAG, Mr as BoilerCard, Fr as CARDS, br as CHART_CARD_TAG, Nr as ChartCard, Cr as DEFAULT_SETTINGS, Sr as DOCUMENTATION_URL, xr as ZONES_CARD_TAG, Pr as ZonesCard, Ir as defineElements, Or as formOf, wr as hoursOf, Lr as listCards, $ as pageLanguage, Tr as settingsOf };
