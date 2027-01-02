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
})(e) : e, { is: l, defineProperty: u, getOwnPropertyDescriptor: d, getOwnPropertyNames: f, getOwnPropertySymbols: p, getPrototypeOf: m } = Object, h = globalThis, g = h.trustedTypes, _ = g ? g.emptyScript : "", v = h.reactiveElementPolyfillSupport, y = (e, t) => e, b = {
	toAttribute(e, t) {
		switch (t) {
			case Boolean:
				e = e ? _ : null;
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
}, x = (e, t) => !l(e, t), S = {
	attribute: !0,
	type: String,
	converter: b,
	reflect: !1,
	useDefault: !1,
	hasChanged: x
};
Symbol.metadata ??= Symbol("metadata"), h.litPropertyMetadata ??= /* @__PURE__ */ new WeakMap();
var C = class extends HTMLElement {
	static addInitializer(e) {
		this._$Ei(), (this.l ??= []).push(e);
	}
	static get observedAttributes() {
		return this.finalize(), this._$Eh && [...this._$Eh.keys()];
	}
	static createProperty(e, t = S) {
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
		return this.elementProperties.get(e) ?? S;
	}
	static _$Ei() {
		if (this.hasOwnProperty(y("elementProperties"))) return;
		let e = m(this);
		e.finalize(), e.l !== void 0 && (this.l = [...e.l]), this.elementProperties = new Map(e.elementProperties);
	}
	static finalize() {
		if (this.hasOwnProperty(y("finalized"))) return;
		if (this.finalized = !0, this._$Ei(), this.hasOwnProperty(y("properties"))) {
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
			let i = (n.converter?.toAttribute === void 0 ? b : n.converter).toAttribute(t, n.type);
			this._$Em = e, i == null ? this.removeAttribute(r) : this.setAttribute(r, i), this._$Em = null;
		}
	}
	_$AK(e, t) {
		let n = this.constructor, r = n._$Eh.get(e);
		if (r !== void 0 && this._$Em !== r) {
			let e = n.getPropertyOptions(r), i = typeof e.converter == "function" ? { fromAttribute: e.converter } : e.converter?.fromAttribute === void 0 ? b : e.converter;
			this._$Em = r;
			let a = i.fromAttribute(t, e.type);
			this[r] = a ?? this._$Ej?.get(r) ?? a, this._$Em = null;
		}
	}
	requestUpdate(e, t, n, r = !1, i) {
		if (e !== void 0) {
			let a = this.constructor;
			if (!1 === r && (i = this[e]), n ??= a.getPropertyOptions(e), !((n.hasChanged ?? x)(i, t) || n.useDefault && n.reflect && i === this._$Ej?.get(e) && !this.hasAttribute(a._$Eu(e, n)))) return;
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
C.elementStyles = [], C.shadowRootOptions = { mode: "open" }, C[y("elementProperties")] = /* @__PURE__ */ new Map(), C[y("finalized")] = /* @__PURE__ */ new Map(), v?.({ ReactiveElement: C }), (h.reactiveElementVersions ??= []).push("2.1.2");
// node_modules/lit-html/lit-html.js
var w = globalThis, T = (e) => e, E = w.trustedTypes, ee = E ? E.createPolicy("lit-html", { createHTML: (e) => e }) : void 0, te = "$lit$", D = `lit$${Math.random().toFixed(9).slice(2)}$`, ne = "?" + D, re = `<${ne}>`, O = document, k = () => O.createComment(""), A = (e) => e === null || typeof e != "object" && typeof e != "function", ie = Array.isArray, ae = (e) => ie(e) || typeof e?.[Symbol.iterator] == "function", oe = "[ 	\n\f\r]", se = /<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g, ce = /-->/g, le = />/g, j = RegExp(`>|${oe}(?:([^\\s"'>=/]+)(${oe}*=${oe}*(?:[^ \t\n\f\r"'\`<>=]|("|')|))|$)`, "g"), ue = /'/g, de = /"/g, fe = /^(?:script|style|textarea|title)$/i, pe = (e) => (t, ...n) => ({
	_$litType$: e,
	strings: t,
	values: n
}), M = pe(1), N = pe(2), P = Symbol.for("lit-noChange"), F = Symbol.for("lit-nothing"), me = /* @__PURE__ */ new WeakMap(), I = O.createTreeWalker(O, 129);
function he(e, t) {
	if (!ie(e) || !e.hasOwnProperty("raw")) throw Error("invalid template strings array");
	return ee === void 0 ? t : ee.createHTML(t);
}
var ge = (e, t) => {
	let n = e.length - 1, r = [], i, a = t === 2 ? "<svg>" : t === 3 ? "<math>" : "", o = se;
	for (let t = 0; t < n; t++) {
		let n = e[t], s, c, l = -1, u = 0;
		for (; u < n.length && (o.lastIndex = u, c = o.exec(n), c !== null);) u = o.lastIndex, o === se ? c[1] === "!--" ? o = ce : c[1] === void 0 ? c[2] === void 0 ? c[3] !== void 0 && (o = j) : (fe.test(c[2]) && (i = RegExp("</" + c[2], "g")), o = j) : o = le : o === j ? c[0] === ">" ? (o = i ?? se, l = -1) : c[1] === void 0 ? l = -2 : (l = o.lastIndex - c[2].length, s = c[1], o = c[3] === void 0 ? j : c[3] === "\"" ? de : ue) : o === de || o === ue ? o = j : o === ce || o === le ? o = se : (o = j, i = void 0);
		let d = o === j && e[t + 1].startsWith("/>") ? " " : "";
		a += o === se ? n + re : l >= 0 ? (r.push(s), n.slice(0, l) + te + n.slice(l) + D + d) : n + D + (l === -2 ? t : d);
	}
	return [he(e, a + (e[n] || "<?>") + (t === 2 ? "</svg>" : t === 3 ? "</math>" : "")), r];
}, _e = class e {
	constructor({ strings: t, _$litType$: n }, r) {
		let i;
		this.parts = [];
		let a = 0, o = 0, s = t.length - 1, c = this.parts, [l, u] = ge(t, n);
		if (this.el = e.createElement(l, r), I.currentNode = this.el.content, n === 2 || n === 3) {
			let e = this.el.content.firstChild;
			e.replaceWith(...e.childNodes);
		}
		for (; (i = I.nextNode()) !== null && c.length < s;) {
			if (i.nodeType === 1) {
				if (i.hasAttributes()) for (let e of i.getAttributeNames()) if (e.endsWith(te)) {
					let t = u[o++], n = i.getAttribute(e).split(D), r = /([.?@])?(.*)/.exec(t);
					c.push({
						type: 1,
						index: a,
						name: r[2],
						strings: n,
						ctor: r[1] === "." ? xe : r[1] === "?" ? Se : r[1] === "@" ? Ce : be
					}), i.removeAttribute(e);
				} else e.startsWith(D) && (c.push({
					type: 6,
					index: a
				}), i.removeAttribute(e));
				if (fe.test(i.tagName)) {
					let e = i.textContent.split(D), t = e.length - 1;
					if (t > 0) {
						i.textContent = E ? E.emptyScript : "";
						for (let n = 0; n < t; n++) i.append(e[n], k()), I.nextNode(), c.push({
							type: 2,
							index: ++a
						});
						i.append(e[t], k());
					}
				}
			} else if (i.nodeType === 8) {
				if (i.data === ne) c.push({
					type: 2,
					index: a
				});
				else {
					let e = -1;
					for (; (e = i.data.indexOf(D, e + 1)) !== -1;) c.push({
						type: 7,
						index: a
					}), e += D.length - 1;
				}
			}
			a++;
		}
	}
	static createElement(e, t) {
		let n = O.createElement("template");
		return n.innerHTML = e, n;
	}
};
function L(e, t, n = e, r) {
	if (t === P) return t;
	let i = r === void 0 ? n._$Cl : n._$Co?.[r], a = A(t) ? void 0 : t._$litDirective$;
	return i?.constructor !== a && (i?._$AO?.(!1), a === void 0 ? i = void 0 : (i = new a(e), i._$AT(e, n, r)), r === void 0 ? n._$Cl = i : (n._$Co ??= [])[r] = i), i !== void 0 && (t = L(e, i._$AS(e, t.values), i, r)), t;
}
var ve = class {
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
		let { el: { content: t }, parts: n } = this._$AD, r = (e?.creationScope ?? O).importNode(t, !0);
		I.currentNode = r;
		let i = I.nextNode(), a = 0, o = 0, s = n[0];
		for (; s !== void 0;) {
			if (a === s.index) {
				let t;
				s.type === 2 ? t = new ye(i, i.nextSibling, this, e) : s.type === 1 ? t = new s.ctor(i, s.name, s.strings, this, e) : s.type === 6 && (t = new we(i, this, e)), this._$AV.push(t), s = n[++o];
			}
			a !== s?.index && (i = I.nextNode(), a++);
		}
		return I.currentNode = O, r;
	}
	p(e) {
		let t = 0;
		for (let n of this._$AV) n !== void 0 && (n.strings === void 0 ? n._$AI(e[t]) : (n._$AI(e, n, t), t += n.strings.length - 2)), t++;
	}
}, ye = class e {
	get _$AU() {
		return this._$AM?._$AU ?? this._$Cv;
	}
	constructor(e, t, n, r) {
		this.type = 2, this._$AH = F, this._$AN = void 0, this._$AA = e, this._$AB = t, this._$AM = n, this.options = r, this._$Cv = r?.isConnected ?? !0;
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
		e = L(this, e, t), A(e) ? e === F || e == null || e === "" ? (this._$AH !== F && this._$AR(), this._$AH = F) : e !== this._$AH && e !== P && this._(e) : e._$litType$ === void 0 ? e.nodeType === void 0 ? ae(e) ? this.k(e) : this._(e) : this.T(e) : this.$(e);
	}
	O(e) {
		return this._$AA.parentNode.insertBefore(e, this._$AB);
	}
	T(e) {
		this._$AH !== e && (this._$AR(), this._$AH = this.O(e));
	}
	_(e) {
		this._$AH !== F && A(this._$AH) ? this._$AA.nextSibling.data = e : this.T(O.createTextNode(e)), this._$AH = e;
	}
	$(e) {
		let { values: t, _$litType$: n } = e, r = typeof n == "number" ? this._$AC(e) : (n.el === void 0 && (n.el = _e.createElement(he(n.h, n.h[0]), this.options)), n);
		if (this._$AH?._$AD === r) this._$AH.p(t);
		else {
			let e = new ve(r, this), n = e.u(this.options);
			e.p(t), this.T(n), this._$AH = e;
		}
	}
	_$AC(e) {
		let t = me.get(e.strings);
		return t === void 0 && me.set(e.strings, t = new _e(e)), t;
	}
	k(t) {
		ie(this._$AH) || (this._$AH = [], this._$AR());
		let n = this._$AH, r, i = 0;
		for (let a of t) i === n.length ? n.push(r = new e(this.O(k()), this.O(k()), this, this.options)) : r = n[i], r._$AI(a), i++;
		i < n.length && (this._$AR(r && r._$AB.nextSibling, i), n.length = i);
	}
	_$AR(e = this._$AA.nextSibling, t) {
		for (this._$AP?.(!1, !0, t); e !== this._$AB;) {
			let t = T(e).nextSibling;
			T(e).remove(), e = t;
		}
	}
	setConnected(e) {
		this._$AM === void 0 && (this._$Cv = e, this._$AP?.(e));
	}
}, be = class {
	get tagName() {
		return this.element.tagName;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	constructor(e, t, n, r, i) {
		this.type = 1, this._$AH = F, this._$AN = void 0, this.element = e, this.name = t, this._$AM = r, this.options = i, n.length > 2 || n[0] !== "" || n[1] !== "" ? (this._$AH = Array(n.length - 1).fill(/* @__PURE__ */ new String()), this.strings = n) : this._$AH = F;
	}
	_$AI(e, t = this, n, r) {
		let i = this.strings, a = !1;
		if (i === void 0) e = L(this, e, t, 0), a = !A(e) || e !== this._$AH && e !== P, a && (this._$AH = e);
		else {
			let r = e, o, s;
			for (e = i[0], o = 0; o < i.length - 1; o++) s = L(this, r[n + o], t, o), s === P && (s = this._$AH[o]), a ||= !A(s) || s !== this._$AH[o], s === F ? e = F : e !== F && (e += (s ?? "") + i[o + 1]), this._$AH[o] = s;
		}
		a && !r && this.j(e);
	}
	j(e) {
		e === F ? this.element.removeAttribute(this.name) : this.element.setAttribute(this.name, e ?? "");
	}
}, xe = class extends be {
	constructor() {
		super(...arguments), this.type = 3;
	}
	j(e) {
		this.element[this.name] = e === F ? void 0 : e;
	}
}, Se = class extends be {
	constructor() {
		super(...arguments), this.type = 4;
	}
	j(e) {
		this.element.toggleAttribute(this.name, !!e && e !== F);
	}
}, Ce = class extends be {
	constructor(e, t, n, r, i) {
		super(e, t, n, r, i), this.type = 5;
	}
	_$AI(e, t = this) {
		if ((e = L(this, e, t, 0) ?? F) === P) return;
		let n = this._$AH, r = e === F && n !== F || e.capture !== n.capture || e.once !== n.once || e.passive !== n.passive, i = e !== F && (n === F || r);
		r && this.element.removeEventListener(this.name, this, n), i && this.element.addEventListener(this.name, this, e), this._$AH = e;
	}
	handleEvent(e) {
		typeof this._$AH == "function" ? this._$AH.call(this.options?.host ?? this.element, e) : this._$AH.handleEvent(e);
	}
}, we = class {
	constructor(e, t, n) {
		this.element = e, this.type = 6, this._$AN = void 0, this._$AM = t, this.options = n;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	_$AI(e) {
		L(this, e);
	}
}, Te = w.litHtmlPolyfillSupport;
Te?.(_e, ye), (w.litHtmlVersions ??= []).push("3.3.3");
var Ee = (e, t, n) => {
	let r = n?.renderBefore ?? t, i = r._$litPart$;
	if (i === void 0) {
		let e = n?.renderBefore ?? null;
		r._$litPart$ = i = new ye(t.insertBefore(k(), e), e, void 0, n ?? {});
	}
	return i._$AI(e), i;
}, De = globalThis, R = class extends C {
	constructor() {
		super(...arguments), this.renderOptions = { host: this }, this._$Do = void 0;
	}
	createRenderRoot() {
		let e = super.createRenderRoot();
		return this.renderOptions.renderBefore ??= e.firstChild, e;
	}
	update(e) {
		let t = this.render();
		this.hasUpdated || (this.renderOptions.isConnected = this.isConnected), super.update(e), this._$Do = Ee(t, this.renderRoot, this.renderOptions);
	}
	connectedCallback() {
		super.connectedCallback(), this._$Do?.setConnected(!0);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._$Do?.setConnected(!1);
	}
	render() {
		return P;
	}
};
R._$litElement$ = !0, R.finalized = !0, De.litElementHydrateSupport?.({ LitElement: R });
var Oe = De.litElementPolyfillSupport;
Oe?.({ LitElement: R }), (De.litElementVersions ??= []).push("4.2.2");
// src/answer.ts
var ke = [
	"heat",
	"idle",
	"defer"
], Ae = [
	"none",
	"asks",
	"skipped"
], z = class extends Error {
	constructor(e) {
		super(`The answer has no usable ${e}`), this.part = e, this.name = "IncompleteAnswer";
	}
};
function B(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function V(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function H(e) {
	return typeof e == "string" ? e : null;
}
function je(e, t) {
	if (!(t in e)) throw new z(t);
	return e[t];
}
function Me(e) {
	if (!B(e)) throw new z("zones");
	let t = e.id, n = e.title;
	if (typeof t != "string" || typeof n != "string") throw new z("zones");
	let r = typeof e.state == "string" && Ae.includes(e.state) ? e.state : null;
	return {
		id: t,
		title: n.trim() === "" ? t : n,
		state: r,
		role: H(e.role),
		way: e.way === "temperature" || e.way === "percent" ? e.way : null,
		blocked: H(e.blocked),
		problem: H(e.problem),
		may_call: e.may_call !== !1,
		member: e.member === "caller" || e.member === "joined" ? e.member : null,
		demand: V(e.demand),
		temperature: V(e.temperature),
		setpoint: V(e.setpoint),
		shortfall: V(e.shortfall),
		fill: V(e.fill),
		asked_w: V(e.asked_w),
		power_w: V(e.power_w),
		own_limit: V(e.own_limit),
		own_limit_w: V(e.own_limit_w),
		holds: e.holds === !0,
		to_end: V(e.to_end),
		end_w: V(e.end_w)
	};
}
function Ne(e) {
	let t = B(e) ? e : {}, n = {};
	if (B(t.placeholders)) for (let [e, r] of Object.entries(t.placeholders)) (typeof r == "string" || typeof r == "number" && Number.isFinite(r)) && (n[e] = r);
	return {
		id: H(t.id) ?? "",
		key: H(t.key) ?? "",
		placeholders: n
	};
}
function Pe(e) {
	if (e === null) return null;
	if (!B(e)) throw new z("house");
	let t = V(e.threshold_w);
	return {
		shortage_fill: V(e.shortage_fill),
		asked_w: V(e.asked_w),
		threshold_w: t !== null && t > 0 ? t : null,
		hysteresis_w: V(e.hysteresis_w),
		end_w: V(e.end_w),
		ran: e.ran === !0
	};
}
var Fe = [
	"closed",
	"head_off",
	"opening_unknown"
];
function Ie(e) {
	return Fe.includes(e.role) ? !1 : e.member !== null || e.role === "calls" || e.role === "adds" && ((e.way === "percent" ? e.asked_w : e.fill) ?? 0) > 0;
}
function Le(e, t) {
	let n = je(e, t);
	if (!Array.isArray(n)) throw new z(t);
	return n;
}
function Re(e, t) {
	let n = je(e, t);
	if (typeof n != "string") throw new z(t);
	return n;
}
function ze(e) {
	if (!B(e)) throw new z("answer");
	let t = je(e, "answer");
	if (typeof t != "string" || !ke.includes(t)) throw new z("answer");
	return {
		answer: t,
		reason: Re(e, "reason"),
		control: Re(e, "control"),
		unit: Re(e, "unit"),
		zones: Le(e, "zones").map(Me),
		others: Le(e, "others").filter((e) => typeof e == "string"),
		issues: Le(e, "issues").map(Ne),
		house: Pe(je(e, "house"))
	};
}
// src/poll.ts
var Be = "vtherm_zone_boiler_demand/dashboard", Ve = 3e4, He = ["not_running", "unknown_command"];
function Ue(e, t = 0) {
	if (typeof e == "string" || typeof e == "number") return e;
	if (typeof e != "object" || !e) return;
	let n = e.error;
	if (n != null && t < 3) {
		let e = Ue(n, t + 1);
		if (e !== void 0) return e;
	}
	let r = e.code;
	return typeof r == "string" || typeof r == "number" ? r : void 0;
}
var We = class {
	constructor(e, t) {
		this.host = e, this.onGood = t, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.onVisibility = () => {
			globalThis.document?.visibilityState === "visible" && this.expire();
		}, this.failing = !1, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.tick(), Ve)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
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
				view: ze(await e.callWS({ type: Be }))
			};
		} catch (e) {
			if (!this.connected || t < this.applied) return;
			this.applied = t, this.failing = !0;
			let n = Ue(e);
			if (typeof n == "string" && He.includes(n)) this.last = void 0, this.goodAt = void 0, this.show({ kind: "not_running" });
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
}, Ge = {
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
						head_off: "Needs heat, but its radiator head (or other heating device) is switched off",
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
}, Ke = /*#__PURE__*/ JSON.parse("{\"vt_missing\":{\"title\":\"Versatile Thermostat not found\",\"description\":\"The plugin works with Versatile Thermostat's zones and central boiler, and Versatile Thermostat is not loaded. Install or enable version {required} or newer; the plugin waits for it.\"},\"control_unsupported\":{\"title\":\"Versatile Thermostat does not follow the plugin\",\"description\":\"The plugin needs Versatile Thermostat {required} or newer; you have {version}. An older one cannot ask the plugin about the boiler, or does not let it read the zones, so Versatile Thermostat's own thresholds decide. Update Versatile Thermostat and restart Home Assistant: the plugin then decides about the boiler at once. If yours is already {required} or newer, it refused the plugin: see the log.\"},\"control_taken\":{\"title\":\"Another plugin already decides about the boiler\",\"description\":\"Versatile Thermostat lets one plugin decide, and {decider} is registered. Keep one of them, then restart this plugin.\"},\"boiler_left_on\":{\"title\":\"The boiler may be left on\",\"description\":\"Versatile Thermostat's central boiler was turned off while the boiler was on. Nothing switches the boiler off now: turn it off by hand. This message goes when the central boiler is turned on again in Versatile Thermostat, or when Home Assistant restarts.\"},\"boiler_not_configured\":{\"title\":\"Versatile Thermostat's central boiler does not work with the plugin\",\"description\":\"Versatile Thermostat does not ask the plugin, or cannot switch the boiler. Check in Versatile Thermostat that its central boiler has both commands, on and off, and that none of its central boiler's entities is disabled. Then reload Versatile Thermostat.\"},\"thresholds_zero\":{\"title\":\"Versatile Thermostat's thresholds are both off\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Set the number of active devices\",\"description\":\"Both thresholds of Versatile Thermostat's central boiler are off. While the plugin does not work there is no heat at all, also after you disable or remove the plugin.\\n\\nConfirm, and the number of active devices is set to one: while the plugin does not work, Versatile Thermostat may then start the boiler when a zone is heating. You can also set a threshold in Versatile Thermostat yourself.\"}},\"error\":{\"thresholds_not_known\":\"Versatile Thermostat's thresholds cannot be read now. Try again when it is running.\",\"thresholds_not_found\":\"The number of active devices of Versatile Thermostat's central boiler was not found, or it is disabled. Set a threshold in Versatile Thermostat yourself.\",\"thresholds_not_taken\":\"Versatile Thermostat did not take the new value. Try again, or set a threshold in Versatile Thermostat yourself.\"}}},\"no_zones\":{\"title\":\"Versatile Thermostat's central boiler counts no zone\",\"description\":\"No thermostat is ticked for Versatile Thermostat's central boiler, so the plugin never asks for heat. Tick the zones that heat from the boiler in each thermostat's settings in Versatile Thermostat.\"},\"safety_delay_missing\":{\"title\":\"Versatile Thermostat has no safety delay\",\"description\":\"The plugin does not know when to stop trusting the temperature of these zones: {zones}. Enter “Safety delay” in Versatile Thermostat's advanced settings (central, or the zone's own). Until then the plugin uses {minutes} minutes.\"},\"way_missing\":{\"title\":\"Choose how these zones call the boiler\",\"description\":\"No way of calling is chosen for: {zones}. Until you choose it, these zones do not call the boiler and may get cold. In the plugin's settings, on the page “Zones”, choose “Way of calling” for each of them, or set several in “Many zones at once”. By temperature fits every thermostat.\"},\"power_threshold_missing\":{\"title\":\"Versatile Thermostat's power threshold is off\",\"description\":\"These zones call by power: {zones}. Without a power threshold in Versatile Thermostat's central boiler they do not start the boiler. Set its entity “Power activation threshold”, or on the page “Zones” choose for a zone “also alone, from a given power” or calling by temperature. If the threshold is set, check that this entity is not disabled.\"},\"power_threshold_high\":{\"title\":\"Versatile Thermostat's power threshold is out of reach\",\"description\":\"The zones that call by power count for at most {power} W together: {zones}. A zone that never calls alone counts for at most as much as the others together. The power threshold in Versatile Thermostat is {threshold} W, so they never start the boiler. Lower it (its entity “Power activation threshold”; look at its unit too), or on the page “Zones” choose for a zone “also alone, from a given power” or calling by temperature.\"},\"power_needed\":{\"title\":\"Zones without a power do not start the boiler\",\"description\":\"These zones call by power and have no power in Versatile Thermostat, or only its default value: {zones}. Enter “Device power” in the settings of each of these thermostats (one kilowatt is 1000 W).\"},\"power_missing\":{\"title\":\"The power of some zones is not given\",\"description\":\"These zones call by temperature and have no power in Versatile Thermostat, or only its default value: {zones}. Each then counts as a middle one: a big one calls the boiler too late, a small one too soon. Enter “Device power” in the settings of each of these thermostats; one kilowatt has to be entered in watts.\"},\"no_valve_time\":{\"title\":\"The boiler may start before the valves are open\",\"description\":\"“Activation delay” of the central boiler in Versatile Thermostat is zero or not given. The pump may then push against closed valves. Set it to the time your slowest valve needs to open. The plugin has no delay of its own, it relies on this one. Give every thermostat with a relay a cycle of 30 minutes, radiators too: with a short one the boiler can switch on and off in every cycle. Ignore this repair only if you have no relays and your valves open at once.\"},\"opening_unknown\":{\"title\":\"No zone says whether its valve is open\",\"description\":\"The boiler starts only when at least one valve is known to be open, so that the pump does not push against closed valves. Now the boiler is not called and the home may get cold. Check the valves, relays and heads, then reload Versatile Thermostat.\"},\"all_silent\":{\"title\":\"No thermometer reports any more\",\"description\":\"No zone in use has a fresh temperature, so the boiler is not called and the home may get cold. Check the thermometers, their batteries and their connection.\"},\"held_off_unreadable\":{\"title\":\"The entity that holds the heating off cannot be read\",\"description\":\"For an hour the entity chosen on the page “Home” of the plugin's settings has been missing or without a state. Nothing holds the heating off now: the plugin decides as without it. Choose the entity again there, or empty the field.\"},\"settings_replaced\":{\"title\":\"Some settings could not be used\",\"description\":\"Some stored settings could not be used and are back at their defaults: {settings}. Open the plugin's options: the menu names the parts concerned; “Save and finish” stores the defaults and this repair goes.\"},\"zone_unlinked\":{\"title\":\"Zone {zone} cannot be reached\",\"description\":\"The plugin cannot read zone {zone} through Versatile Thermostat. Reload Versatile Thermostat; if the thermostat's own entry shows an error, fix it there. Meanwhile the zone asks for nothing.\"},\"zone_not_ready\":{\"title\":\"Zone {zone} is not ready\",\"description\":\"Versatile Thermostat has not reported zone {zone} ready for a long time — often a device of the zone that is unavailable. Check the thermostat's devices. Meanwhile the zone asks for nothing.\"},\"zone_stale\":{\"title\":\"Zone {zone}: its data are too old or unknown\",\"description\":\"The temperature of zone {zone} has not been reported for too long, or its mode is not known. Check its temperature sensor and the thermostat's state in Versatile Thermostat, and that Versatile Thermostat's safety delay is not shorter than the gaps between readings. While this lasts the zone does not count: it calls the boiler neither alone nor with others.\"},\"zone_safety\":{\"title\":\"Zone {zone} is in Versatile Thermostat's safety mode\",\"description\":\"Versatile Thermostat does not trust the data of zone {zone} and keeps it in its safety mode. The plugin does the same: the zone asks for nothing until Versatile Thermostat leaves its safety mode.\"},\"zone_no_percent\":{\"title\":\"Zone {zone} cannot call the boiler by power\",\"description\":\"Zone {zone} is set to call by power, but its thermostat does not say how much power it asks for. Until you change it, the zone does not call the boiler and may get cold. In the plugin's settings, on the page “Zones”, choose “Way of calling” by temperature for it.\"},\"zone_cold\":{\"title\":\"Zone {zone} is far below its setpoint and gets no heat\",\"description\":\"For an hour the boiler has not run while this zone's valve was open. Possible causes: the zone may not call it alone, its own limit or “Alone from” is too high, by power it does not reach Versatile Thermostat's power threshold by itself, or its valve does not open or shuts before “Activation delay” in Versatile Thermostat is over, or the entity chosen in the settings holds the heating off. Check the zone's valve and its settings in the plugin; by power you can choose “also alone, from a given power” for it. The plugin does not protect it from frost.\"},\"zone_cold_held_off\":{\"title\":\"Zone {zone} is far below its setpoint while the heating is held off\",\"description\":\"For an hour or longer the entity chosen in the plugin's settings has held the heating off, so the boiler is not called and zone {zone} gets no heat. Check what holds the boiler off. If the entity is on while the boiler heats, or only because nothing calls it, it is the wrong one: empty the field on the page “Home”. The plugin does not protect the zone from frost.\"},\"zone_rogue\":{\"title\":\"Zone {zone} keeps asking for heat\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Zone {zone} keeps asking for heat\",\"description\":\"Zone {zone} has been at full demand {share} % of its running time over {hours} hours: it keeps asking for more heat than it gets. Possible causes: a setpoint too high for the zone, an emitter too small, a valve that does not open (stuck shut, a failed actuator), a sensor in a cold or draughty spot. Nothing changes in the decision. Once you have fixed the cause, confirm: the plugin counts the zone's time again from zero.\"}},\"abort\":{\"entry_missing\":\"The plugin's configuration is not loaded; try again once it is.\",\"zone_gone\":\"This zone is no longer counted: nothing to reset.\"}}},\"zone_never_open\":{\"title\":\"Zone {zone} asks for heat, but its valve or relay does not work long enough\",\"description\":\"Zone {zone} has asked for heat for a long time, but its valve is open or its relay on too briefly for the boiler to heat it. With a relay, for a radiator as for a floor, set the zone's cycle in Versatile Thermostat to 30 minutes: the relay must stay on for longer than “Activation delay” there. With a valve, check its opening threshold in Versatile Thermostat. With a radiator head, check that it is switched on.\"},\"zone_no_rule\":{\"title\":\"Zone {zone} can never call the boiler\",\"description\":\"Zone {zone} is on, but Versatile Thermostat gives no request for heat from it, so the plugin cannot tell when its valve is needed. Check the thermostat and its devices in Versatile Thermostat.\"}}"), qe = {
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
						head_off: "Potrzebuje ciepła, ale jej głowica (lub inne urządzenie grzewcze) jest wyłączona",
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
}, Je = /*#__PURE__*/ JSON.parse("{\"vt_missing\":{\"title\":\"Nie znaleziono Versatile Thermostat\",\"description\":\"Wtyczka pracuje ze strefami i kotłem centralnym Versatile Thermostat, a Versatile Thermostat nie jest załadowany. Zainstaluj lub włącz wersję {required} lub nowszą; wtyczka na niego czeka.\"},\"control_unsupported\":{\"title\":\"Versatile Thermostat nie słucha wtyczki\",\"description\":\"Wtyczka potrzebuje Versatile Thermostat {required} lub nowszego; masz {version}. Starszy nie umie zapytać wtyczki o kocioł albo nie pozwala jej odczytać stref, więc decydują własne progi Versatile Thermostat. Zaktualizuj Versatile Thermostat i uruchom ponownie Home Assistant: wtyczka od razu zacznie decydować o kotle. Jeśli masz już {required} lub nowszy, odrzucił on wtyczkę: zobacz dziennik.\"},\"control_taken\":{\"title\":\"O kotle decyduje już inna wtyczka\",\"description\":\"Versatile Thermostat pozwala decydować jednej wtyczce, a zarejestrowana jest {decider}. Zostaw jedną z nich, potem uruchom tę wtyczkę ponownie.\"},\"boiler_left_on\":{\"title\":\"Kocioł mógł zostać włączony\",\"description\":\"Kocioł centralny w Versatile Thermostat został wyłączony, gdy kocioł pracował. Teraz nic go nie wyłączy: wyłącz go ręcznie. Ta wiadomość zniknie, gdy kocioł centralny w Versatile Thermostat znów zostanie włączony albo gdy Home Assistant się zrestartuje.\"},\"boiler_not_configured\":{\"title\":\"Kocioł centralny Versatile Thermostat nie współpracuje z wtyczką\",\"description\":\"Versatile Thermostat nie pyta wtyczki albo nie może przełączać kotła. Sprawdź w Versatile Thermostat, czy jego kocioł centralny ma obie komendy, włączenia i wyłączenia, i czy żadna z encji kotła centralnego nie jest wyłączona. Potem przeładuj Versatile Thermostat.\"},\"thresholds_zero\":{\"title\":\"Oba progi Versatile Thermostat są wyłączone\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Ustaw liczbę aktywnych urządzeń\",\"description\":\"Oba progi kotła centralnego Versatile Thermostat są wyłączone. Gdy wtyczka nie działa, nie ma żadnego ogrzewania, także po jej wyłączeniu lub usunięciu.\\n\\nPo potwierdzeniu liczba aktywnych urządzeń zostanie ustawiona na jeden: gdy wtyczka nie działa, Versatile Thermostat może wtedy uruchomić kocioł, gdy jakaś strefa grzeje. Możesz też samodzielnie ustawić próg w Versatile Thermostat.\"}},\"error\":{\"thresholds_not_known\":\"Progów Versatile Thermostat nie da się teraz odczytać. Spróbuj ponownie, gdy będzie działał.\",\"thresholds_not_found\":\"Nie znaleziono liczby aktywnych urządzeń kotła centralnego Versatile Thermostat albo jest wyłączona. Ustaw próg w Versatile Thermostat samodzielnie.\",\"thresholds_not_taken\":\"Versatile Thermostat nie przyjął nowej wartości. Spróbuj ponownie albo ustaw próg w Versatile Thermostat samodzielnie.\"}}},\"no_zones\":{\"title\":\"Kocioł centralny Versatile Thermostat nie liczy żadnej strefy\",\"description\":\"Żaden termostat nie jest zaznaczony dla kotła centralnego Versatile Thermostat, więc wtyczka nigdy nie prosi o ciepło. Zaznacz kocioł centralny w ustawieniach każdego termostatu strefy grzanej z kotła w Versatile Thermostat.\"},\"safety_delay_missing\":{\"title\":\"Versatile Thermostat nie ma zwłoki trybu bezpiecznego\",\"description\":\"Wtyczka nie wie, po jakim czasie nie ufać temperaturze tych stref: {zones}. Wpisz „Zwłoka trybu bezpiecznego” w ustawieniach zaawansowanych Versatile Thermostat (centralnych albo strefy). Do tego czasu wtyczka przyjmuje {minutes} minut.\"},\"way_missing\":{\"title\":\"Wybierz, jak te strefy mają wołać kocioł\",\"description\":\"Nie wybrano mechanizmu dla: {zones}. Dopóki go nie wybierzesz, te strefy nie wołają kotła i mogą wystygnąć. W ustawieniach wtyczki, na stronie „Strefy”, wybierz „Mechanizm” dla każdej z nich albo ustaw kilka w „Wiele stref naraz”. Mechanizm według temperatury pasuje do każdego termostatu.\"},\"power_threshold_missing\":{\"title\":\"Próg mocy w Versatile Thermostat jest wyłączony\",\"description\":\"Te strefy wołają według mocy: {zones}. Bez progu mocy w kotle centralnym Versatile Thermostat nie uruchomią kotła. Ustaw jego encję „Power activation threshold” albo na stronie „Strefy” wybierz dla strefy „także sama, od podanej mocy” lub mechanizm według temperatury. Jeśli próg jest ustawiony, sprawdź, czy ta encja nie jest wyłączona.\"},\"power_threshold_high\":{\"title\":\"Próg mocy w Versatile Thermostat jest nieosiągalny\",\"description\":\"Strefy, które wołają według mocy, liczą się razem najwyżej za {power} W: {zones}. Strefa, która nigdy nie woła sama, liczy się najwyżej za tyle, co pozostałe razem. Próg mocy w Versatile Thermostat wynosi {threshold} W, więc nigdy nie uruchomią kotła. Zmniejsz go (encja „Power activation threshold”; sprawdź też jej jednostkę) albo na stronie „Strefy” wybierz dla strefy „także sama, od podanej mocy” lub mechanizm według temperatury.\"},\"power_needed\":{\"title\":\"Strefy bez podanej mocy nie uruchomią kotła\",\"description\":\"Te strefy wołają według mocy, a w Versatile Thermostat nie mają podanej mocy albo mają tylko wartość domyślną: {zones}. Wpisz „Moc urządzenia” w ustawieniach każdego z tych termostatów (jeden kilowat to 1000 W).\"},\"power_missing\":{\"title\":\"Nie podano mocy niektórych stref\",\"description\":\"Te strefy wołają według temperatury, a w Versatile Thermostat nie mają podanej mocy albo mają tylko wartość domyślną: {zones}. Każda liczy się wtedy jak przeciętna: duża zawoła kocioł za późno, mała za wcześnie. Wpisz „Moc urządzenia” w ustawieniach każdego z tych termostatów; jeden kilowat wpisz w watach.\"},\"no_valve_time\":{\"title\":\"Kocioł może ruszyć, zanim zawory się otworzą\",\"description\":\"„Opóźnienie załączenia” kotła centralnego w Versatile Thermostat wynosi zero albo go nie podano. Pompa może wtedy tłoczyć wodę na zamknięte zawory. Ustaw tam czas, którego najwolniejszy zawór potrzebuje, żeby się otworzyć. Wtyczka nie ma własnego opóźnienia, polega na tym jednym. Każdemu termostatowi z przekaźnikiem, także przy grzejnikach, ustaw cykl 30 minut: przy krótkim kocioł może się włączać i wyłączać w każdym cyklu. Zignoruj tę naprawę tylko wtedy, gdy nie masz przekaźników, a zawory otwierają się od razu.\"},\"opening_unknown\":{\"title\":\"Żadna strefa nie mówi, czy jej zawór jest otwarty\",\"description\":\"Kocioł rusza tylko wtedy, gdy wiadomo, że choć jeden zawór jest otwarty, żeby pompa nie tłoczyła wody na zamknięte zawory. Teraz kocioł nie jest wołany i dom może wystygnąć. Sprawdź zawory, przekaźniki i głowice, a potem przeładuj Versatile Thermostat.\"},\"all_silent\":{\"title\":\"Żaden termometr się nie odzywa\",\"description\":\"Żadna działająca strefa nie ma świeżej temperatury, więc kocioł nie jest wołany i dom może wystygnąć. Sprawdź termometry, ich baterie i łączność.\"},\"held_off_unreadable\":{\"title\":\"Nie da się odczytać encji, która wstrzymuje ogrzewanie\",\"description\":\"Od godziny encji wybranej w ustawieniach wtyczki, na stronie „Dom”, nie ma albo nie ma ona stanu. Nic teraz nie wstrzymuje ogrzewania: wtyczka decyduje jak bez niej. Wybierz ją tam ponownie albo wyczyść pole.\"},\"settings_replaced\":{\"title\":\"Części ustawień nie dało się użyć\",\"description\":\"Części zapisanych ustawień nie dało się użyć i wróciły do domyślnych: {settings}. Otwórz opcje wtyczki: menu wskazuje, których części to dotyczy; „Zapisz i zakończ” zapisuje wartości domyślne i ta naprawa znika.\"},\"zone_unlinked\":{\"title\":\"Nie można dotrzeć do strefy {zone}\",\"description\":\"Wtyczka nie może odczytać strefy {zone} przez Versatile Thermostat. Przeładuj Versatile Thermostat; jeśli wpis samego termostatu pokazuje błąd, napraw go tam. Do tego czasu strefa o nic nie prosi.\"},\"zone_not_ready\":{\"title\":\"Strefa {zone} nie jest gotowa\",\"description\":\"Versatile Thermostat od dawna nie zgłosił gotowości strefy {zone} — często to niedostępne urządzenie strefy. Sprawdź urządzenia termostatu. Do tego czasu strefa o nic nie prosi.\"},\"zone_stale\":{\"title\":\"Strefa {zone}: jej dane są za stare albo nieznane\",\"description\":\"Temperatura strefy {zone} nie była zgłaszana zbyt długo albo jej tryb jest nieznany. Sprawdź jej czujnik temperatury i stan termostatu w Versatile Thermostat oraz czy zwłoka trybu bezpiecznego w Versatile Thermostat nie jest krótsza niż przerwy między odczytami. Dopóki to trwa, strefa się nie liczy: nie woła kotła ani sama, ani z innymi.\"},\"zone_safety\":{\"title\":\"Strefa {zone} jest w trybie bezpieczeństwa Versatile Thermostat\",\"description\":\"Versatile Thermostat nie ufa danym strefy {zone} i trzyma ją w trybie bezpieczeństwa. Wtyczka robi to samo: strefa o nic nie prosi, dopóki Versatile Thermostat nie wyjdzie z trybu bezpieczeństwa.\"},\"zone_no_percent\":{\"title\":\"Strefa {zone} nie może wołać kotła według mocy\",\"description\":\"Strefa {zone} ma wołać według mocy, ale jej termostat nie podaje, o ile mocy prosi. Dopóki tego nie zmienisz, strefa nie woła kotła i może wystygnąć. W ustawieniach wtyczki, na stronie „Strefy”, wybierz dla niej „Mechanizm” według temperatury.\"},\"zone_cold\":{\"title\":\"Strefa {zone} jest dużo poniżej nastawy i nie dostaje ciepła\",\"description\":\"Od godziny kocioł ani razu nie pracował przy otwartym zaworze tej strefy. Możliwe przyczyny: strefa nie może wołać go sama, jej własny próg albo moc „Sama od” jest za wysoka, według mocy sama nie osiąga progu mocy z Versatile Thermostat albo jej zawór się nie otwiera lub zamyka się, zanim minie „Opóźnienie załączenia” w Versatile Thermostat, albo ogrzewanie wstrzymuje encja wybrana w ustawieniach. Sprawdź zawór tej strefy i jej ustawienia we wtyczce; przy wołaniu według mocy możesz wybrać dla niej „także sama, od podanej mocy”. Wtyczka nie chroni jej przed mrozem.\"},\"zone_cold_held_off\":{\"title\":\"Strefa {zone} jest dużo poniżej nastawy, a ogrzewanie jest wstrzymane\",\"description\":\"Od godziny albo dłużej encja wybrana w ustawieniach wtyczki wstrzymuje ogrzewanie, więc kocioł nie jest wołany i strefa {zone} nie dostaje ciepła. Sprawdź, co wstrzymuje kocioł. Jeśli encja jest włączona, gdy kocioł grzeje, albo tylko dlatego, że nic go nie woła, to zły wybór: wyczyść pole na stronie „Dom”. Wtyczka nie chroni strefy przed mrozem.\"},\"zone_rogue\":{\"title\":\"Strefa {zone} ciągle prosi o ciepło\",\"fix_flow\":{\"step\":{\"confirm\":{\"title\":\"Strefa {zone} ciągle prosi o ciepło\",\"description\":\"Strefa {zone} miała pełne zapotrzebowanie przez {share} % swojego czasu pracy w ciągu {hours} godz.: ciągle prosi o więcej ciepła, niż dostaje. Możliwe przyczyny: nastawa za wysoka dla strefy, za mały grzejnik, zawór, który się nie otwiera (zablokowany w pozycji zamkniętej, uszkodzony siłownik), czujnik w zimnym lub przewiewnym miejscu. W decyzji nic się nie zmienia. Gdy usuniesz przyczynę, potwierdź: wtyczka zacznie liczyć czas strefy od zera.\"}},\"abort\":{\"entry_missing\":\"Konfiguracja wtyczki nie jest załadowana; spróbuj ponownie, gdy będzie.\",\"zone_gone\":\"Ta strefa nie jest już liczona: nie ma czego zerować.\"}}},\"zone_never_open\":{\"title\":\"Strefa {zone} prosi o ciepło, ale jej zawór lub przekaźnik działa za krótko\",\"description\":\"Strefa {zone} od dawna prosi o ciepło, ale jej zawór jest otwarty albo przekaźnik włączony za krótko, by kocioł ją ogrzał. Przy przekaźniku, do grzejnika tak samo jak do podłogówki, ustaw strefie w Versatile Thermostat cykl 30 minut: przekaźnik musi być włączony dłużej, niż wynosi tam „Opóźnienie załączenia”. Przy zaworze sprawdź jego próg otwarcia w Versatile Thermostat. Przy głowicy sprawdź, czy jest włączona.\"},\"zone_no_rule\":{\"title\":\"Strefa {zone} nigdy nie zawoła kotła\",\"description\":\"Strefa {zone} jest włączona, ale Versatile Thermostat nie podaje jej prośby o ciepło, więc wtyczka nie wie, kiedy jej zawór jest potrzebny. Sprawdź termostat i jego urządzenia w Versatile Thermostat.\"}}"), Ye = /*#__PURE__*/ JSON.parse("{\"loading\":\"Loading…\",\"not_running\":\"The plugin is not running\",\"unreadable\":\"Cannot be read now; trying again\",\"problem_unknown\":\"A problem this page does not know\",\"repair_unknown\":\"A problem is reported; see Repairs\",\"way\":{\"power\":\"By power\",\"temperature\":\"By temperature\"},\"house\":{\"title\":\"Zone Boiler Demand: what the zones ask\",\"head\":{\"heat\":\"Heat needed\",\"no_heat\":\"No heat needed\",\"not_called\":\"The boiler is not called\",\"defer\":\"No answer now\"},\"why\":{\"all_off\":\"All zones are off\",\"none_readable_asks\":\"No zone that can be read asks for heat\",\"no_zone\":\"No zone to ask. Tick the zones that heat from the boiler in Versatile Thermostat\",\"last_failed\":\"The last answer; the newest check failed\",\"last_blind\":\"The last answer; Versatile Thermostat cannot be read now\",\"defer_failed\":\"The check failed\",\"defer_blind\":\"Versatile Thermostat cannot be read\",\"defer_bad_params\":\"The settings cannot be used\",\"defer_no_clock\":\"The clock cannot be used\",\"defer_other\":\"The plugin waits until it can judge again\",\"unknown\":\"The reason is not known to this page\",\"only_not_alone\":\"Only one zone needs heat, and it may not call the boiler alone\",\"heads_off\":\"Zones need heat, but their radiator heads (or other heating devices) are switched off\"},\"control\":{\"active\":\"Versatile Thermostat follows this plugin\",\"waiting\":\"Versatile Thermostat is not asking this plugin now\",\"unsupported\":\"This answer is not used: Versatile Thermostat's thresholds decide. Update Versatile Thermostat, or see Repairs\",\"taken\":\"This answer is not used: another plugin decides\",\"not_configured\":\"This answer is not used: the central boiler is not set up in Versatile Thermostat\",\"unknown\":\"This page does not know how Versatile Thermostat treats this answer\"},\"boiler\":{\"on\":\"The boiler is on\",\"off\":\"The boiler is off\",\"unknown\":\"The boiler's state is not known\",\"not_ready\":\"Versatile Thermostat says the boiler is not ready\",\"starts_in\":\"Starts in up to {n} s\"},\"vt_limits\":{\"head\":\"Versatile Thermostat's own thresholds decide now\",\"devices\":\"active devices {count}, threshold {n}\",\"power\":\"power {p}, threshold {m}\"},\"vt_callers\":{\"heating\":\"Heating now: {names}\",\"none\":\"No thermostat is heating now\"},\"zones\":{\"counted\":\"Zones that count: {n} of {m}\",\"closed\":\"Need heat, but are closed\",\"head_off\":\"Need heat, but their radiator heads (or other heating devices) are switched off\",\"opening_unknown\":\"Need heat, but it is not known whether they are open\",\"unreadable\":\"Cannot be read\",\"not_checked\":\"Zones not checked now\",\"held_open\":\"Not counted: their valve is open, but the zone does not ask for it\",\"silent\":\"Their thermometer is silent: they do not count\",\"no_way\":\"Way of calling not chosen\",\"no_percent\":\"Do not say how much power they ask for: they do not call\",\"no_power\":\"Will not start the boiler: the power threshold or their power is missing in Versatile Thermostat\",\"not_alone\":\"May not call the boiler alone, and count towards a start for no more than the others together\"},\"more\":\"More on the page “Overview”\",\"limits\":{\"taken_back\":\"The boiler has not started yet: the call is taken back at once when the need goes.\"},\"end\":{\"temperature\":\"{zone}: until it is {left} warmer\",\"power\":\"{zone}: until it asks for less than {power}\",\"power_nothing\":\"{zone}: until it stops asking\",\"together\":\"Zones by power: until they ask for less than {power} together\",\"together_nothing\":\"Zones by power: until they stop asking\",\"unknown\":\"{zone}: not known now\",\"others\":\"{zone}: while other zones are heated, then by its setting\",\"along\":\"{zone}: only heated along, the call does not wait for it\"}},\"zone\":{\"title\":\"Zone Boiler Demand: does this zone ask for heat?\",\"failed\":\"Not known now: the last check failed\",\"unknown\":\"Not known now\",\"off\":\"No: the zone is off\",\"window_open\":\"No: its window is open\",\"skipped\":\"No: the zone is off or its window is open\",\"role_unknown\":\"This page does not know how this zone counts\",\"others\":\"No: Versatile Thermostat's central boiler does not count this thermostat. Tick it there if it heats from the boiler\",\"neither\":\"Not known yet\",\"note\":\"The plugin does not decide about the boiler now; see the Overview\",\"held_off\":\"The entity chosen in the settings holds the heating off\",\"cooling\":\"No: the zone is cooling\",\"lack\":\"{lack} below its setpoint\",\"above\":\"{over} above its setpoint\",\"at\":\"At its setpoint\",\"asked\":\"Asks for {asked} of {power}\",\"power_missing\":\"Its power is not given in Versatile Thermostat\",\"together\":\"The boiler starts when the zones together ask for {power}\",\"no_threshold\":\"Versatile Thermostat has no power threshold\",\"alone_temperature\":\"Starts the boiler by itself from {limit} below its setpoint\",\"alone_power\":\"Starts the boiler by itself when it asks for {limit}\",\"not_alone\":\"Never alone, only helps the others\",\"until_temperature\":\"The call goes on until it is {left} warmer\",\"until_power\":\"Holds the call by itself until it asks for less than {power}\",\"until_power_nothing\":\"Holds the call by itself until it stops asking\",\"until_together\":\"The zones by power hold the call together until they ask for less than {power}\",\"until_together_nothing\":\"The zones by power hold the call together until they stop asking\",\"until_others\":\"The call goes on while other zones are heated, then by its setting\"},\"tile\":{\"title\":\"Zones\",\"none\":\"No Versatile Thermostat thermostat found\",\"thermostats\":{\"one\":\"{count} thermostat\",\"few\":\"{count} thermostats\",\"many\":\"{count} thermostats\",\"other\":\"{count} thermostats\"},\"head\":\"{total}, heating: {heating}\",\"state\":{\"full\":\"Needs heat and counts\",\"none\":\"Does not count now\",\"unknown\":\"Not known\",\"heating\":\"Heating\",\"idle\":\"Not heating\",\"off\":\"Off\",\"unavailable\":\"Unavailable\"},\"count_item\":\"{label}: {n}\",\"bar\":\"Thermostats by state: {parts}\",\"not_running\":\"The plugin is not running, Versatile Thermostat decides. The counts are from Home Assistant\",\"unreadable\":\"The plugin's answer cannot be read now; the counts are from Home Assistant\",\"defer\":\"The plugin gives no answer now, Versatile Thermostat decides. The counts are from Home Assistant\",\"not_used\":\"The boiler does not follow the plugin now; the plugin's other tile says why\",\"alerts\":\"Alerts\",\"alert_open\":\"Open this thermostat\",\"alert\":{\"safety_detected\":\"safety mode\",\"heating_failure\":\"heating failure\",\"cooling_failure\":\"cooling failure\",\"underlying_unavailable\":\"equipment unavailable\",\"overpowering_detected\":\"too much power drawn\",\"not_ready\":\"thermostat not ready\",\"inhibition\":\"control withdrawn by a plugin\"}},\"zones\":{\"note\":{\"waiting\":\"Versatile Thermostat has not asked the plugin yet, so its answer does not count yet\"}},\"tab\":{\"title\":\"Zone Boiler Demand\",\"overview\":\"Overview\",\"settings\":\"Settings\"},\"overview\":{\"now\":\"Now\",\"near\":\"How near the boiler is to starting\",\"until\":\"How long the call goes on\",\"day\":\"The last hours\",\"zones\":\"Zones\",\"repairs\":\"Problems the plugin reports\",\"no_zones\":\"No zone to show\",\"gauge\":{\"none\":\"Nothing to show now.\",\"start_power\":\"starts at {power}\",\"start_together\":\"starts at {power} together\",\"ends_under\":\"stops under {power}\",\"ends_together\":\"held together down to {power}\",\"ends_at_start\":\"stops below it\",\"ends_at_nothing\":\"stops when nobody asks\",\"start_temperature\":\"starts at the mark\",\"no_threshold\":\"no power threshold in VT\",\"ran\":\"the call goes on\",\"unknown\":\"not known\",\"little\":\"too little\",\"little_said\":\"too little to start the boiler\",\"enough\":\"enough\",\"enough_said\":\"enough to start the boiler\",\"nobody\":\"nobody asks\",\"nobody_said\":\"nobody asks\",\"warming\":\"heating\",\"warming_said\":\"the zones are heating\"},\"zone\":{\"asked\":\"{asked} of {power}\",\"missing\":\"{lack} missing\",\"above\":\"{over} above setpoint\",\"at\":\"at its setpoint\",\"power_missing\":\"no power in VT\",\"setpoint\":\"set to {setpoint}\",\"unknown\":\"temperature not known\",\"calls\":\"calls the boiler\",\"no_threshold\":\"no power threshold in VT\",\"not_alone\":\"never alone\",\"alone\":\"alone from {limit}\",\"status\":{\"closed\":\"valve closed\",\"head_off\":\"head or device switched off\",\"opening_unknown\":\"not known if open\",\"held_open\":\"valve open, but not asking\",\"unsure\":\"thermometer silent\",\"no_way\":\"way of calling not chosen\",\"no_percent\":\"does not say how much it asks for\",\"unreadable\":\"cannot be read\",\"zone_off\":\"off\",\"window_open\":\"window open\",\"cooling\":\"cooling\",\"skipped\":\"off or window open\",\"none\":\"not asking\",\"unknown\":\"not known\"}}},\"chart\":{\"empty\":\"The chart fills with time: nothing has been recorded yet.\",\"unreadable\":\"The record of the last 24 hours cannot be read now; trying again.\",\"no_record\":\"No record to show.\",\"failed\":\"The record could not be refreshed; this is how it was at {time}.\",\"now\":\"now\",\"hint\":\"Tap the chart to read a moment in words, or focus it and use the arrow keys.\",\"range\":\"Hours to show\",\"since\":\"The record begins: {time}.\",\"slider\":\"Chart of the last hours\",\"levels_title\":\"How near the boiler was to starting\",\"levels_aria\":\"How near the open zones were to starting the boiler over the last hours. The rows below say what each zone and the boiler's call did.\",\"levels_aria_compact\":\"How near the open zones were to starting the boiler over the last hours.\",\"start_label\":\"the boiler starts\",\"end_label\":\"the boiler stops\",\"end_label_power\":\"stops by power\",\"end_label_together\":\"held together to here\",\"zones_title\":\"Zones\",\"call_row\":\"Boiler call (the plugin's call, not the flame)\",\"legend\":{\"title\":\"Legend\",\"full\":\"Needs heat and counts\",\"uncounted\":\"Needs heat, does not count\",\"none\":\"Needs none\",\"nodata\":\"No data\",\"vt\":\"Versatile Thermostat or another plugin decided\"},\"state\":{\"none\":\"needs none\",\"full\":\"needs heat and counts\",\"full_uncounted\":\"needs heat, does not count\",\"unknown\":\"no data\",\"nodata\":\"no data\"},\"call\":{\"heat\":\"the plugin calls the boiler\",\"idle\":\"the plugin does not call the boiler\",\"vt\":\"Versatile Thermostat or another plugin decided\",\"nodata\":\"no data\"},\"duration\":{\"less\":\"under a minute\",\"minutes\":\"{m} min\",\"hours\":\"{h} h\",\"both\":\"{h} h {m} min\"},\"level\":{\"power\":\"{asked} of {start}\",\"no_threshold\":\"{asked}, no power threshold in VT\",\"enough\":\"enough\",\"little\":\"too little\",\"none\":\"no zone counts\"},\"readout\":{\"title\":\"The chosen moment: {time}\",\"note\":\"In brackets: from when to when it was so.\",\"zone\":\"{state} ({range})\",\"call_label\":\"Boiler call\",\"call\":\"{state} ({range})\",\"unknown\":\"no data ({range})\"}},\"cards\":{\"boiler\":{\"title\":\"Zone Boiler Demand: boiler\",\"description\":\"Whether the plugin calls the boiler and why, how near it is, and which zones count.\"},\"chart\":{\"title\":\"Zone Boiler Demand: chart\",\"description\":\"How near a start was, each zone and the call to the boiler over the last hour, 6 hours or day.\"},\"zones\":{\"title\":\"Zone Boiler Demand: zones\",\"description\":\"Each zone with the reason it gives, its temperature and its setpoint.\",\"none_on\":\"No zone is on\"},\"form\":{\"title\":\"Title\",\"title_help\":\"Leave it empty to use the card's own title.\",\"hours\":\"Hours shown when the card opens\",\"hide_off\":\"Hide zones that are off\"},\"error\":{\"config\":\"The card's settings cannot be used.\",\"title\":\"The title must be text.\",\"hours\":\"Hours must be 1, 6 or 24.\",\"hide_off\":\"“Hide zones that are off” must be on or off.\"}},\"settings\":{\"unauthorized\":\"Only administrators can change these settings.\",\"unreadable\":\"The settings cannot be read now.\",\"retry\":\"Try again\",\"save\":\"Save\",\"saving\":\"Saving…\",\"undo\":\"Undo\",\"unsaved\":\"Unsaved changes are lost when you leave this page.\",\"saved\":\"Saved.\",\"page_refused\":\"Nothing was saved. Fix the marked settings and save again.\",\"page_error\":\"Nothing was saved: this page could not be saved. Try again.\",\"save_failed\":\"The settings could not be saved. Nothing was marked as saved; try again.\",\"reread_failed\":\"The settings could not be read again. What you see is as it was.\",\"not_a_number\":\"This is not a number. Write digits, with a comma or a point for the decimals.\",\"ambiguous\":\"Write this without a thousands mark: 1500, or 1.5\",\"empty\":\"Enter a value.\",\"choose\":\"choose\",\"read_only\":\"This setting cannot be changed here. Change it in the plugin's options in Home Assistant.\",\"empty_value\":\"empty\",\"on\":\"on\",\"off\":\"off\",\"changed\":\"The settings were changed elsewhere in the meantime. Nothing was saved. They have been read again, so enter your changes again.\",\"bad_page\":\"This page of settings is no longer offered. The settings have been read again.\",\"lost\":\"What you had typed and not saved:\",\"lost_item\":\"{page}: {name}: {value}\"}}"), Xe = /*#__PURE__*/ JSON.parse("{\"loading\":\"Ładowanie…\",\"not_running\":\"Wtyczka nie działa\",\"unreadable\":\"Nie da się teraz odczytać; próbuję dalej\",\"problem_unknown\":\"Problem, którego ta strona nie zna\",\"repair_unknown\":\"Zgłoszono problem; zajrzyj do Napraw\",\"way\":{\"power\":\"Według mocy\",\"temperature\":\"Według temperatury\"},\"house\":{\"title\":\"Zone Boiler Demand: o co proszą strefy\",\"head\":{\"heat\":\"Ciepło potrzebne\",\"no_heat\":\"Ciepło niepotrzebne\",\"not_called\":\"Kocioł nie jest wzywany\",\"defer\":\"Teraz brak odpowiedzi\"},\"why\":{\"all_off\":\"Wszystkie strefy są wyłączone\",\"none_readable_asks\":\"Żadna ze stref, które da się odczytać, nie prosi o ciepło\",\"no_zone\":\"Nie ma stref, które mogłyby prosić. Zaznacz w Versatile Thermostat strefy ogrzewane z kotła\",\"last_failed\":\"To ostatnia odpowiedź; najnowsze sprawdzenie się nie udało\",\"last_blind\":\"To ostatnia odpowiedź; nie da się teraz odczytać Versatile Thermostat\",\"defer_failed\":\"Sprawdzenie się nie udało\",\"defer_blind\":\"Nie da się odczytać Versatile Thermostat\",\"defer_bad_params\":\"Ustawień nie da się użyć\",\"defer_no_clock\":\"Zegara nie da się użyć\",\"defer_other\":\"Wtyczka czeka, aż znowu będzie mogła ocenić\",\"unknown\":\"Ta strona nie zna powodu\",\"only_not_alone\":\"Ciepła potrzebuje tylko jedna strefa, a ona nie może sama wołać kotła\",\"heads_off\":\"Strefy potrzebują ciepła, ale ich głowice (lub inne urządzenia grzewcze) są wyłączone\"},\"control\":{\"active\":\"Versatile Thermostat słucha tej wtyczki\",\"waiting\":\"Versatile Thermostat nie pyta teraz tej wtyczki\",\"unsupported\":\"Ta odpowiedź nie jest używana: decydują progi Versatile Thermostat. Zaktualizuj Versatile Thermostat albo zajrzyj do Napraw\",\"taken\":\"Ta odpowiedź nie jest używana: decyduje inna wtyczka\",\"not_configured\":\"Ta odpowiedź nie jest używana: w Versatile Thermostat nie ustawiono kotła centralnego\",\"unknown\":\"Ta strona nie wie, jak Versatile Thermostat traktuje tę odpowiedź\"},\"boiler\":{\"on\":\"Kocioł jest włączony\",\"off\":\"Kocioł jest wyłączony\",\"unknown\":\"Stan kotła nieznany\",\"not_ready\":\"Versatile Thermostat zgłasza, że kocioł nie jest gotowy\",\"starts_in\":\"Ruszy najdalej za {n} s\"},\"vt_limits\":{\"head\":\"Teraz decydują progi Versatile Thermostat\",\"devices\":\"aktywne urządzenia {count}, próg {n}\",\"power\":\"moc {p}, próg {m}\"},\"vt_callers\":{\"heating\":\"Teraz grzeją: {names}\",\"none\":\"Teraz nie grzeje żaden termostat\"},\"zones\":{\"counted\":\"Strefy, które się liczą: {n} z {m}\",\"closed\":\"Potrzebują ciepła, ale są zamknięte\",\"head_off\":\"Potrzebują ciepła, ale ich głowice (lub inne urządzenia grzewcze) są wyłączone\",\"opening_unknown\":\"Potrzebują ciepła, ale nie wiadomo, czy są otwarte\",\"unreadable\":\"Nie da się odczytać\",\"not_checked\":\"Strefy teraz niesprawdzone\",\"held_open\":\"Nie liczą się: zawór jest otwarty, ale strefa o to nie prosi\",\"silent\":\"Ich termometr milczy: nie liczą się\",\"no_way\":\"Nie wybrano mechanizmu\",\"no_percent\":\"Nie podają, o ile mocy proszą: nie wołają\",\"no_power\":\"Nie uruchomią kotła: w Versatile Thermostat brakuje progu mocy lub ich mocy\",\"not_alone\":\"Nie mogą same wołać kotła, a do startu liczą się najwyżej za tyle, co pozostałe razem\"},\"more\":\"Więcej na stronie „Podgląd”\",\"limits\":{\"taken_back\":\"Kocioł jeszcze nie ruszył: gdy potrzeba minie, wezwanie od razu się cofnie.\"},\"end\":{\"temperature\":\"{zone}: aż będzie cieplej o {left}\",\"power\":\"{zone}: aż poprosi o mniej niż {power}\",\"power_nothing\":\"{zone}: aż przestanie prosić\",\"together\":\"Strefy według mocy: aż poproszą razem o mniej niż {power}\",\"together_nothing\":\"Strefy według mocy: aż przestaną prosić\",\"unknown\":\"{zone}: teraz nie wiadomo\",\"others\":\"{zone}: dopóki grzeją się inne strefy, potem według jej ustawienia\",\"along\":\"{zone}: tylko grzeje się przy okazji, wezwanie na nią nie czeka\"}},\"zone\":{\"title\":\"Zone Boiler Demand: czy ta strefa prosi o ciepło?\",\"failed\":\"Teraz nie wiadomo: ostatnie sprawdzenie się nie udało\",\"unknown\":\"Teraz nie wiadomo\",\"off\":\"Nie: strefa jest wyłączona\",\"window_open\":\"Nie: okno jest otwarte\",\"skipped\":\"Nie: strefa jest wyłączona albo okno jest otwarte\",\"role_unknown\":\"Ta strona nie wie, jak liczy się ta strefa\",\"others\":\"Nie: kocioł centralny w Versatile Thermostat nie liczy tego termostatu. Zaznacz go tam, jeśli grzeje z kotła\",\"neither\":\"Jeszcze nie wiadomo\",\"note\":\"Wtyczka nie decyduje teraz o kotle; zobacz stronę Podgląd\",\"held_off\":\"Encja wybrana w ustawieniach wstrzymuje ogrzewanie\",\"cooling\":\"Nie: strefa chłodzi\",\"lack\":\"Brakuje {lack} do nastawy\",\"above\":\"{over} powyżej nastawy\",\"at\":\"Ma tyle, ile ustawiono\",\"asked\":\"Prosi o {asked} z {power}\",\"power_missing\":\"W Versatile Thermostat nie ma podanej jej mocy\",\"together\":\"Kocioł rusza, gdy strefy proszą razem o {power}\",\"no_threshold\":\"W Versatile Thermostat nie ma progu mocy\",\"alone_temperature\":\"Sama uruchamia kocioł, gdy brakuje jej {limit}\",\"alone_power\":\"Sama uruchamia kocioł, gdy prosi o {limit}\",\"not_alone\":\"Nigdy sama, tylko pomaga innym\",\"until_temperature\":\"Wezwanie trwa, aż będzie cieplej o {left}\",\"until_power\":\"Sama trzyma wezwanie, aż poprosi o mniej niż {power}\",\"until_power_nothing\":\"Sama trzyma wezwanie, aż przestanie prosić\",\"until_together\":\"Strefy według mocy razem trzymają wezwanie, aż poproszą o mniej niż {power}\",\"until_together_nothing\":\"Strefy według mocy razem trzymają wezwanie, aż przestaną prosić\",\"until_others\":\"Wezwanie trwa, dopóki grzeją się inne strefy, potem według jej ustawienia\"},\"tile\":{\"title\":\"Strefy\",\"none\":\"Nie znaleziono termostatów Versatile Thermostat\",\"thermostats\":{\"one\":\"{count} termostat\",\"few\":\"{count} termostaty\",\"many\":\"{count} termostatów\",\"other\":\"{count} termostatu\"},\"head\":\"{total}, grzeją: {heating}\",\"state\":{\"full\":\"Potrzebuje ciepła i się liczy\",\"none\":\"Nie liczy się teraz\",\"unknown\":\"Nie wiadomo\",\"heating\":\"Grzeją\",\"idle\":\"Nie grzeją\",\"off\":\"Wyłączone\",\"unavailable\":\"Niedostępne\"},\"count_item\":\"{label}: {n}\",\"bar\":\"Termostaty według stanu: {parts}\",\"not_running\":\"Wtyczka nie działa, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta\",\"unreadable\":\"Nie da się teraz odczytać odpowiedzi wtyczki; liczby pochodzą z Home Assistanta\",\"defer\":\"Wtyczka nie daje teraz odpowiedzi, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta\",\"not_used\":\"Kocioł nie słucha teraz wtyczki; powód podaje jej drugi kafelek\",\"alerts\":\"Alerty\",\"alert_open\":\"Otwórz ten termostat\",\"alert\":{\"safety_detected\":\"tryb bezpieczny\",\"heating_failure\":\"awaria grzania\",\"cooling_failure\":\"awaria chłodzenia\",\"underlying_unavailable\":\"niedostępne urządzenie\",\"overpowering_detected\":\"za duży pobór mocy\",\"not_ready\":\"termostat niegotowy\",\"inhibition\":\"wtyczka wstrzymała sterowanie\"}},\"zones\":{\"note\":{\"waiting\":\"Versatile Thermostat jeszcze nie zapytał wtyczki, więc jej odpowiedź jeszcze nie działa\"}},\"tab\":{\"title\":\"Zone Boiler Demand\",\"overview\":\"Podgląd\",\"settings\":\"Ustawienia\"},\"overview\":{\"now\":\"Teraz\",\"near\":\"Jak blisko do startu kotła\",\"until\":\"Do kiedy trwa wezwanie\",\"day\":\"Ostatnie godziny\",\"zones\":\"Strefy\",\"repairs\":\"Problemy zgłoszone przez wtyczkę\",\"no_zones\":\"Brak stref do pokazania\",\"gauge\":{\"none\":\"Teraz nie ma czego pokazać.\",\"start_power\":\"rusza od {power}\",\"start_together\":\"razem rusza od {power}\",\"ends_under\":\"staje poniżej {power}\",\"ends_together\":\"razem trzymają do {power}\",\"ends_at_start\":\"poniżej staje\",\"ends_at_nothing\":\"staje, gdy nikt nie prosi\",\"start_temperature\":\"start od kreski\",\"no_threshold\":\"brak progu mocy w VT\",\"ran\":\"wezwanie trwa\",\"unknown\":\"nie wiadomo\",\"little\":\"za mało\",\"little_said\":\"za mało, żeby uruchomić kocioł\",\"enough\":\"dość\",\"enough_said\":\"dość, żeby uruchomić kocioł\",\"nobody\":\"nikt nie prosi\",\"nobody_said\":\"nikt nie prosi\",\"warming\":\"grzeją się\",\"warming_said\":\"strefy się grzeją\"},\"zone\":{\"asked\":\"{asked} z {power}\",\"missing\":\"brakuje {lack}\",\"above\":\"{over} powyżej nastawy\",\"at\":\"tyle, ile ustawiono\",\"power_missing\":\"brak mocy w VT\",\"setpoint\":\"nastawa {setpoint}\",\"unknown\":\"temperatura nieznana\",\"calls\":\"woła kocioł\",\"no_threshold\":\"brak progu mocy w VT\",\"not_alone\":\"nigdy sama\",\"alone\":\"sama od {limit}\",\"status\":{\"closed\":\"zawór zamknięty\",\"head_off\":\"głowica lub urządzenie wyłączone\",\"opening_unknown\":\"nie wiadomo, czy otwarta\",\"held_open\":\"zawór otwarty, ale nie prosi\",\"unsure\":\"termometr milczy\",\"no_way\":\"nie wybrano mechanizmu\",\"no_percent\":\"nie podaje, o ile mocy prosi\",\"unreadable\":\"nie da się odczytać\",\"zone_off\":\"wyłączona\",\"window_open\":\"otwarte okno\",\"cooling\":\"chłodzi\",\"skipped\":\"wyłączona lub otwarte okno\",\"none\":\"nie prosi\",\"unknown\":\"nie wiadomo\"}}},\"chart\":{\"empty\":\"Wykres wypełni się z czasem: nic jeszcze nie zapisano.\",\"unreadable\":\"Nie da się teraz odczytać zapisu z ostatnich 24 godzin; próbuję dalej.\",\"no_record\":\"Brak zapisu do pokazania.\",\"failed\":\"Nie udało się odświeżyć zapisu; to stan z {time}.\",\"now\":\"teraz\",\"hint\":\"Dotknij wykresu, żeby przeczytać wybraną chwilę, albo wejdź w niego i użyj strzałek.\",\"range\":\"Ile godzin pokazać\",\"since\":\"Początek zapisu: {time}.\",\"slider\":\"Wykres ostatnich godzin\",\"levels_title\":\"Jak blisko startu kotła\",\"levels_aria\":\"Jak blisko startu kotła były otwarte strefy w ostatnich godzinach. Wiersze niżej mówią, co robiła każda strefa i wezwanie kotła.\",\"levels_aria_compact\":\"Jak blisko startu kotła były otwarte strefy w ostatnich godzinach.\",\"start_label\":\"kocioł rusza\",\"end_label\":\"kocioł staje\",\"end_label_power\":\"staje według mocy\",\"end_label_together\":\"razem trzymają dotąd\",\"zones_title\":\"Strefy\",\"call_row\":\"Wezwanie kotła (wezwanie wtyczki, nie płomień)\",\"legend\":{\"title\":\"Legenda\",\"full\":\"Potrzebuje ciepła i się liczy\",\"uncounted\":\"Potrzebuje ciepła, ale się nie liczy\",\"none\":\"Nie potrzebuje\",\"nodata\":\"Brak danych\",\"vt\":\"Decydował Versatile Thermostat lub inna wtyczka\"},\"state\":{\"none\":\"nie potrzebuje\",\"full\":\"potrzebuje ciepła i się liczy\",\"full_uncounted\":\"potrzebuje ciepła, ale się nie liczy\",\"unknown\":\"brak danych\",\"nodata\":\"brak danych\"},\"call\":{\"heat\":\"wtyczka wzywa kocioł\",\"idle\":\"wtyczka nie wzywa kotła\",\"vt\":\"decydował Versatile Thermostat lub inna wtyczka\",\"nodata\":\"brak danych\"},\"duration\":{\"less\":\"mniej niż minutę\",\"minutes\":\"{m} min\",\"hours\":\"{h} godz.\",\"both\":\"{h} godz. {m} min\"},\"level\":{\"power\":\"{asked} z {start}\",\"no_threshold\":\"{asked}, brak progu mocy w VT\",\"enough\":\"dość\",\"little\":\"za mało\",\"none\":\"żadna strefa się nie liczy\"},\"readout\":{\"title\":\"Wybrana chwila: {time}\",\"note\":\"W nawiasie: od kiedy do kiedy tak było.\",\"zone\":\"{state} ({range})\",\"call_label\":\"Wezwanie kotła\",\"call\":\"{state} ({range})\",\"unknown\":\"brak danych ({range})\"}},\"cards\":{\"boiler\":{\"title\":\"Zone Boiler Demand: kocioł\",\"description\":\"Czy wtyczka wzywa kocioł i dlaczego, jak blisko do startu i które strefy się liczą.\"},\"chart\":{\"title\":\"Zone Boiler Demand: wykres\",\"description\":\"Jak blisko było do startu, każda strefa i wezwanie kotła z ostatniej godziny, 6 godzin lub doby.\"},\"zones\":{\"title\":\"Zone Boiler Demand: strefy\",\"description\":\"Każda strefa: czy i dlaczego prosi o ciepło, jej temperatura i temperatura zadana.\",\"none_on\":\"Żadna strefa nie jest włączona\"},\"form\":{\"title\":\"Tytuł\",\"title_help\":\"Zostaw puste, a karta będzie miała swój zwykły tytuł.\",\"hours\":\"Ile ostatnich godzin pokazać po otwarciu\",\"hide_off\":\"Ukryj wyłączone strefy\"},\"error\":{\"config\":\"Nie da się użyć ustawień karty.\",\"title\":\"Tytuł musi być tekstem.\",\"hours\":\"Liczba godzin musi wynosić 1, 6 albo 24.\",\"hide_off\":\"„Ukryj wyłączone strefy” musi być włączone albo wyłączone.\"}},\"settings\":{\"unauthorized\":\"Ustawienia mogą zmieniać tylko administratorzy.\",\"unreadable\":\"Nie da się teraz odczytać ustawień.\",\"retry\":\"Spróbuj jeszcze raz\",\"save\":\"Zapisz\",\"saving\":\"Zapisuję…\",\"undo\":\"Cofnij\",\"unsaved\":\"Niezapisane zmiany przepadną po wyjściu ze strony.\",\"saved\":\"Zapisano.\",\"page_refused\":\"Nic nie zapisano. Popraw zaznaczone ustawienia i zapisz jeszcze raz.\",\"page_error\":\"Nic nie zapisano: tej strony nie dało się zapisać. Spróbuj jeszcze raz.\",\"save_failed\":\"Nie udało się zapisać ustawień. Nic nie jest oznaczone jako zapisane; spróbuj jeszcze raz.\",\"reread_failed\":\"Nie udało się odczytać ustawień jeszcze raz. Widzisz je tak, jak były.\",\"not_a_number\":\"To nie jest liczba. Wpisz cyfry, ułamek po przecinku lub kropce.\",\"ambiguous\":\"Wpisz bez znaku tysięcy: 1500 albo 1,5\",\"empty\":\"Wpisz wartość.\",\"choose\":\"wybierz\",\"read_only\":\"Tego ustawienia nie można tu zmienić. Zmienisz je w opcjach wtyczki w Home Assistant.\",\"empty_value\":\"puste\",\"on\":\"włączone\",\"off\":\"wyłączone\",\"changed\":\"Ustawienia zmieniono w międzyczasie w innym miejscu. Nic nie zapisano. Odczytano je jeszcze raz, więc wpisz swoje zmiany od nowa.\",\"bad_page\":\"Ta strona ustawień nie jest już dostępna. Ustawienia odczytano jeszcze raz.\",\"lost\":\"Wpisane, a niezapisane wartości:\",\"lost_item\":\"{page}: {name}: {value}\"}}");
// src/catalogs.ts
function Ze(e, t = "") {
	let n = {};
	for (let [r, i] of Object.entries(e)) typeof i == "string" ? n[`${t}${r}`] = i : Object.assign(n, Ze(i, `${t}${r}.`));
	return n;
}
var Qe = Ze({
	entity: Ge,
	issues: Ke,
	dashboard: Ye
}), $e = { pl: Ze({
	entity: qe,
	issues: Je,
	dashboard: Xe
}) };
function et(e) {
	return e.trim().toLowerCase().replace(/_/g, "-");
}
function tt(e) {
	let t = et(e), n = t.split("-")[0] ?? t;
	return [...new Set([
		t,
		n,
		"en"
	].filter((e) => e !== ""))];
}
var nt = new Map([["en", Qe], ...Object.entries($e)]);
function rt(e, t, n = {}) {
	for (let r of tt(e)) {
		let e = nt.get(r)?.[t];
		if (e !== void 0) return e.replace(/\{(\w+)\}/g, (e, t) => {
			let r = n[t];
			return r === void 0 ? e : String(r);
		});
	}
	return t;
}
// src/shared.ts
var it = () => "en", at = rt;
function ot(e, t) {
	return t?.language || e || it();
}
function U(e) {
	return (t, n) => at(e, t, n);
}
var st = 1.5;
function W(e, t) {
	return e === null || !Number.isFinite(e) ? "—" : `${G(e, t, 0)}\u00a0W`;
}
function ct(e) {
	try {
		return Intl.getCanonicalLocales(e)[0] ?? "en";
	} catch (e) {
		if (e instanceof RangeError) return "en";
		throw e;
	}
}
function G(e, t, n, r = 0) {
	let i = new Intl.NumberFormat(ct(t), {
		numberingSystem: "latn",
		minimumFractionDigits: r,
		maximumFractionDigits: n,
		useGrouping: !1
	}).format(e);
	return /^-0([.,]0+)?$/.test(i) ? i.slice(1) : i;
}
// src/history.ts
var lt = "vtherm_zone_boiler_demand/history", ut = 3e5, dt = 6e4, ft = [
	"none",
	"full",
	"full_uncounted",
	"unknown"
];
function pt(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function mt(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function ht(e) {
	let t = mt(e);
	return t === null || t < 0 ? null : t;
}
function K(e, t) {
	let n = mt(e);
	if (n === null) throw new z(t);
	return n;
}
function gt(e, t) {
	let n = e[t];
	if (!Array.isArray(n)) throw new z(t);
	return n;
}
function _t(e) {
	if (!pt(e) || typeof e.id != "string" || typeof e.title != "string") throw new z("zones");
	return {
		id: e.id,
		title: e.title.trim() === "" ? e.id : e.title
	};
}
function vt(e) {
	return e === "plugin" || e === "vt" ? e : "unknown";
}
function yt(e, t) {
	if (!Array.isArray(e) || e.length < 7 || !Array.isArray(e[6])) throw new z("points");
	let n = [];
	for (let r of e[6]) {
		if (!Array.isArray(r) || r.length !== 2) throw new z("points");
		let [e, i] = r;
		if (typeof e != "number" || !Number.isInteger(e) || e < 0 || e >= t) throw new z("points");
		n.push({
			zone: e,
			mark: typeof i == "string" && ft.includes(i) ? i : "unknown"
		});
	}
	let r = ht(e[3]) || null, i = ht(e[7]);
	return {
		at: K(e[0], "points"),
		shortage: ht(e[1]),
		askedW: ht(e[2]),
		thresholdW: r,
		call: typeof e[4] == "boolean" ? e[4] : null,
		decidedBy: vt(e[5]),
		changes: n,
		endW: r === null || i === null || i > r ? null : i
	};
}
function bt(e) {
	if (!pt(e)) throw new z("answer");
	let t = K(e.from, "from"), n = K(e.to, "to");
	if (!(t < n)) throw new z("from");
	let r = gt(e, "zones").map(_t), i = gt(e, "points").map((e) => yt(e, r.length));
	for (let e = 1; e < i.length; e += 1) {
		let t = i[e - 1], n = i[e];
		if (t !== void 0 && n !== void 0 && n.at < t.at) throw new z("points");
	}
	let a = [];
	for (let t of gt(e, "gaps")) {
		if (!Array.isArray(t) || t.length < 2) throw new z("gaps");
		let e = K(t[0], "gaps"), n = K(t[1], "gaps");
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
var xt = class {
	constructor(e, t) {
		this.host = e, this.retryMs = t, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.giveUps = /* @__PURE__ */ new Set(), this.onVisibility = () => {
			this.connected && globalThis.document?.visibilityState === "visible" && (this.goodAt !== void 0 && Date.now() - this.goodAt < 3e5 || (this.ask(), this.host.requestUpdate()));
		}, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.ask(), ut)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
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
				r = setTimeout(() => t({ code: "timeout" }), dt), this.giveUps.add(r);
			});
			n = bt(await Promise.race([e.callWS({ type: lt }), t]));
		} catch (e) {
			if (!this.connected || t < this.applied) return;
			this.applied = t;
			let n = Ue(e);
			typeof n == "string" && He.includes(n) ? (this.goodAt = void 0, this.show({ kind: "not_running" })) : this.shown.kind === "view" ? this.show({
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
function St(e, t, n) {
	let r = e.map(([e, r]) => [Math.max(e, t), Math.min(r, n)]).filter(([e, t]) => e < t).sort((e, t) => e[0] - t[0] || e[1] - t[1]), i = [];
	for (let e of r) {
		let t = i[i.length - 1];
		t !== void 0 && e[0] <= t[1] ? t[1] = Math.max(t[1], e[1]) : i.push([e[0], e[1]]);
	}
	return i;
}
function Ct(e) {
	let { from: t, to: n } = e, r = St(e.gaps, t, n), i = /* @__PURE__ */ new Set([t, n]);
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
function wt(e, t) {
	let n = [];
	for (let r of e) {
		let e = n[n.length - 1];
		e !== void 0 && t(e, r) ? e.to = r.to : n.push({ ...r });
	}
	return n;
}
function Tt(e) {
	return e.decidedBy === "vt" ? "vt" : e.decidedBy === "unknown" || e.call === null ? "nodata" : e.call ? "heat" : "idle";
}
function Et(e) {
	let t = [];
	return e.some((e) => e.askedW !== null) && t.push("percent"), e.some((e) => e.shortage !== null) && t.push("temperature"), t;
}
function Dt(e, t) {
	return e.gap ? null : t === "temperature" ? e.shortage : e.askedW === null || e.thresholdW === null ? null : e.askedW / e.thresholdW;
}
function Ot(e) {
	return e.gap || e.decidedBy !== "plugin" || e.endW === null || e.thresholdW === null ? null : e.endW / e.thresholdW;
}
function kt(e) {
	return Ot(e) !== null && e.call === !0 && e.askedW !== null && e.askedW < (e.endW ?? 0);
}
function At(e) {
	let t = Ct(e), n = [], r = e.zones.map(() => "unknown");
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
			kind: t === void 0 ? "nodata" : Tt(t)
		}), o.forEach((e, t) => {
			e.push({
				from: r.from,
				to: r.to,
				kind: s?.[t] ?? "nodata"
			});
		});
	}
	let s = wt(i, (e, t) => e.gap === t.gap && e.shortage === t.shortage && e.askedW === t.askedW && e.thresholdW === t.thresholdW && e.endW === t.endW && e.call === t.call && e.decidedBy === t.decidedBy);
	return {
		from: e.from,
		to: e.to,
		empty: e.points.length === 0,
		levels: s,
		ways: Et(s),
		zones: e.zones.map((e, t) => ({
			id: e.id,
			title: e.title,
			spans: wt(o[t] ?? [], (e, t) => e.kind === t.kind)
		})),
		call: wt(a, (e, t) => e.kind === t.kind)
	};
}
var q = [
	1,
	6,
	24
], jt = 900;
function Mt(e) {
	let t = [
		e.levels.find((e) => e.askedW !== null || e.shortage !== null || e.decidedBy === "vt"),
		e.call.find((e) => e.kind !== "nodata"),
		...e.zones.map((e) => e.spans.find((e) => e.kind !== "nodata" && e.kind !== "unknown"))
	].flatMap((e) => e === void 0 ? [] : [e.from]);
	return t.length === 0 ? e.from : Math.min(...t);
}
function Nt(e, t) {
	return e.filter((e) => e.to > t).map((e) => e.from < t ? {
		...e,
		from: t
	} : e);
}
function Pt(e, t) {
	let n = Math.min(Math.max(e.to - t * 3600, Mt(e)), e.to - jt), r = Math.max(e.from, n);
	if (r === e.from) return e;
	let i = Nt(e.levels, r);
	return {
		...e,
		from: r,
		levels: i,
		ways: Et(i),
		zones: e.zones.map((e) => ({
			...e,
			spans: Nt(e.spans, r)
		})),
		call: Nt(e.call, r)
	};
}
function Ft(e, t) {
	let n = 0, r = e.length - 1;
	for (; n < r;) {
		let i = n + r + 1 >> 1;
		(e[i]?.from ?? Infinity) <= t ? n = i : r = i - 1;
	}
	return Math.min(n, e.length - 1);
}
function It(e, t) {
	return e[Ft(e, t)];
}
var Lt = {
	full: 5,
	full_uncounted: 4,
	unknown: 3,
	nodata: 2,
	none: 1
}, Rt = {
	heat: 4,
	vt: 3,
	nodata: 2,
	idle: 1
};
function zt(e, t, n, r, i) {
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
var Bt = (e, t, n, r) => zt(e, t, n, r, Lt), Vt = (e, t, n, r) => zt(e, t, n, r, Rt), Ht = /* @__PURE__ */ new Map();
function Ut(e, t, n) {
	let r = `${n}|${e}`, i = Ht.get(r);
	return i === void 0 && (i = new Intl.DateTimeFormat(ct(e), t), Ht.set(r, i)), i;
}
function J(e, t) {
	return Ut(t, {
		hour: "2-digit",
		minute: "2-digit"
	}, "clock").format(/* @__PURE__ */ new Date(e * 1e3));
}
function Y(e, t, n) {
	return Wt(e, t, n) ? J(e, n) : Gt(e, n);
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
	return `${Ut(t, { weekday: "short" }, "week").format(/* @__PURE__ */ new Date(e * 1e3))} ${J(e, t)}`;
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
				label: J(n, r)
			});
		}
		return i;
	}
	for (let o = 0; o < 27 && a.getTime() / 1e3 <= t; o += 1) {
		let t = a.getTime() / 1e3;
		t >= e && a.getHours() % n === 0 && i.push({
			at: t,
			label: J(t, r)
		}), a.setHours(a.getHours() + 1);
	}
	return i;
}
function Yt(e, t, n) {
	let r = Math.round(e / 60);
	if (!(r >= 1)) return t("dashboard.chart.duration.less");
	let i = Math.floor(r / 60), a = r % 60, o = {
		h: G(i, n, 0),
		m: G(a, n, 0)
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
	return Wt(e, t, r) ? `${Y(e, n, r)}–${J(t, r)}` : `${Gt(e, r)}–${Gt(t, r)}`;
}
function tn(e, t, n, r) {
	if (e.gap) return null;
	if (t === "temperature") return e.shortage === null ? null : n(`dashboard.chart.level.${e.shortage >= 1 ? "enough" : e.shortage > 0 ? "little" : "none"}`);
	if (e.askedW === null) return null;
	let i = W(e.askedW, r);
	if (e.thresholdW === null) return n("dashboard.chart.level.no_threshold", { asked: i });
	let a = n("dashboard.chart.level.power", {
		asked: i,
		start: W(e.thresholdW, r)
	}), o = Ot(e);
	return o === null || kt(e) ? a : `${a}, ${n(`dashboard.overview.gauge.${o <= 0 ? "ends_at_nothing" : o < 1 ? "ends_under" : "ends_at_start"}`, { power: W(e.endW, r) })}`;
}
function nn(e, t) {
	return t(`dashboard.way.${e === "percent" ? "power" : "temperature"}`);
}
function rn(e, t, n, r, i = e.ways) {
	let a = Number.isFinite(t) ? Math.min(Math.max(t, e.from), e.to) : e.to, o = e.to, s = [], c = Ft(e.levels, a), l = e.levels[c];
	if (l !== void 0) {
		for (let t of i) {
			let i = tn(l, t, n, r), a = (a) => {
				let o = e.levels[a];
				return o !== void 0 && tn(o, t, n, r) === i;
			}, [u, d] = [c, c];
			for (; a(u - 1);) --u;
			for (; a(d + 1);) d += 1;
			let f = en(e.levels[u]?.from ?? l.from, e.levels[d]?.to ?? l.to, o, r);
			s.push({
				label: nn(t, n),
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
		let e = It(t.spans, a);
		e !== void 0 && s.push({
			label: t.title,
			text: n("dashboard.chart.readout.zone", {
				state: Qt(e.kind, n),
				range: en(e.from, e.to, o, r)
			})
		});
	}
	let u = It(e.call, a);
	return u !== void 0 && s.push({
		label: n("dashboard.chart.readout.call_label"),
		text: n("dashboard.chart.readout.call", {
			state: $t(u.kind, n),
			range: en(u.from, u.to, o, r)
		})
	}), {
		time: Y(a, o, r),
		lines: s
	};
}
function an(e) {
	return [e.time, ...e.lines.map((e) => e.label === null ? e.text : `${e.label}: ${e.text}`)].join(". ");
}
// src/chart.ts
var on = "vtherm-zone-boiler-demand-chart", sn = 12, cn = 12, ln = 240, un = 640, dn = 170, fn = 140, pn = 110, mn = 36, hn = 3, gn = 1.5, _n = 90, vn = 480, yn = 7.5, bn = 21, xn = 2, Sn = 6, Cn = 5, wn = 1.5, Tn = 190, En = 22, Dn = 7, On = 8, kn = 8, An = [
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
], jn = 0, X = (e) => Math.round(e * 10) / 10;
function Mn(e) {
	return N`<defs>
    <pattern id="${e}-dots" width="4" height="4" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="0.9" class="fill-heat"></circle>
    </pattern>
    <pattern id="${e}-vt" width="6" height="6" patternUnits="userSpaceOnUse">
      <path d="M0 3 H6" class="line-grey"></path>
    </pattern>
  </defs>`;
}
function Nn(e, t, n, r) {
	let i = "", a = !1;
	for (let o of e) {
		let e = t(o);
		e === null ? a = !1 : (i += a ? `V${X(r(e))}H${X(n(o.to))}` : `M${X(n(o.from))} ${X(r(e))}H${X(n(o.to))}`, a = !0);
	}
	return i;
}
function Pn(e, t, n, r, i) {
	let a = "", o = !1;
	for (let s of e) {
		let e = t(s);
		e === null ? (o && (a += `V${X(i)}Z`), o = !1) : (a += o ? `V${X(r(e))}H${X(n(s.to))}` : `M${X(n(s.from))} ${X(i)}V${X(r(e))}H${X(n(s.to))}`, o = !0);
	}
	return o && (a += `V${X(i)}Z`), a;
}
function Fn(e, t) {
	return e === "temperature" && t.length > 1;
}
function In(e, t) {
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
function Ln(e) {
	return e.reduce((e, t) => e === null || t.to - t.from >= e.to - e.from ? t : e, null);
}
var Rn = o`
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
`, zn = class extends R {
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
		super(), this.whole = null, this.model = null, this.modelFor = null, this.drawings = /* @__PURE__ */ new Map(), this.cacheKey = [], this.uid = ++jn, this.history = null, this.language = "en", this.narrow = !1, this.failed = !1, this.compact = !1, this.width = un, this.cursor = null, this.hours = 6;
	}
	get range() {
		return q.includes(this.hours) ? this.hours : 6;
	}
	connectedCallback() {
		super.connectedCallback(), typeof ResizeObserver < "u" && (this.observer = new ResizeObserver(() => this.measure()), this.observer.observe(this));
	}
	disconnectedCallback() {
		this.observer?.disconnect(), this.observer = void 0, super.disconnectedCallback();
	}
	measure() {
		let e = Math.floor(this.clientWidth);
		e > 0 && (this.width = Math.max(ln, e));
	}
	willUpdate(e) {
		this.hours = this.range;
		let t = e.has("history") && this.history !== this.modelFor;
		t && (this.modelFor = this.history, this.whole = this.history === null ? null : At(this.history)), (t || e.has("hours")) && (this.model = this.whole === null ? null : Pt(this.whole, this.range)), this.cursor !== null && this.model !== null && this.cursor < this.model.from && (this.cursor = null);
	}
	get slim() {
		return this.narrow || this.width < vn;
	}
	get plotWidth() {
		return this.width - sn - cn;
	}
	x(e) {
		let t = this.model;
		return t === null ? sn : sn + (e - t.from) / (t.to - t.from) * this.plotWidth;
	}
	timeAt(e) {
		let t = this.model, n = this.renderRoot.querySelector(".plot");
		if (t === null || n === null) return null;
		let r = e - n.getBoundingClientRect().left, i = Math.min(1, Math.max(0, (r - sn) / this.plotWidth));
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
		let n = this.cursor ?? t.to, r = t.to - t.from, { step: i, big: a } = An.find((e) => r <= e.upTo) ?? {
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
		return this.ticks(e).map((e) => N`<line class="grid" x1=${X(this.x(e.at))} x2=${X(this.x(e.at))} y1=${t} y2=${n}></line>`);
	}
	ticks(e) {
		return Jt(e.from, e.to, qt(e.from, e.to, this.slim ? 4 : 6), this.language);
	}
	noData(e, t, n) {
		let r = this.x(e.from), i = Math.max(gn, this.x(e.to) - r), a = U(this.language)("dashboard.chart.legend.nodata");
		return N`<rect class="nodata" x=${X(r)} y=${t} width=${X(i)} height=${n}></rect>
      ${i < _n ? F : N`<text class="axis-text" x=${X(r + i / 2)} y=${X(t + n / 2 + 4)} text-anchor="middle">${a}</text>`}`;
	}
	cursorLine(e, t) {
		if (this.cursor === null) return F;
		let n = X(this.x(this.cursor));
		return N`<line class="cursor" x1=${n} x2=${n} y1=${e} y2=${t}></line>`;
	}
	levelsChart(e, t, n) {
		let r = this.compact ? pn : this.slim ? fn : dn, i = On, a = r - kn, o = this.cached("levels", () => {
			let r = (e) => a - e / st * (a - i), o = (e) => this.x(e), s = `zbd${this.uid}-levels`, c = (a - i) / st, l = (e) => (t.includes("percent") ? Ot(e) : null) || null, u = (e) => {
				let t = l(e);
				return t === null || t >= 1 ? null : Math.max(Math.min(t, 1 - Sn / c), Cn / c);
			}, d = (e) => (t) => {
				let n = Dt(t, e), r = e === "percent" ? u(t) : null;
				return n === null ? null : r === null ? Math.min(n, st) : n < (l(t) ?? 0) ? Math.min(n, r - wn / c) : Math.min(Math.max(n, r), st);
			}, f = In(e.levels, (e) => e.gap || e.askedW === null && e.shortage === null && e.decidedBy !== "vt"), p = (e) => !e.gap && e.decidedBy === "plugin" && (e.shortage !== null || e.thresholdW !== null), m = Nn(e.levels, (e) => p(e) ? 1 : null, o, r), h = Nn(e.levels, u, o, r), g = this.width - cn, _ = bn / c, v = n("dashboard.chart.start_label"), y = (n, r) => {
				let i = n === null ? -1 : e.levels.findIndex((e) => e.from >= n.from), a = e.levels[i];
				if (n === null || a === void 0) return null;
				let s = v.length * yn, l = t.map(d), u = (t, r, i, a) => {
					let [u, d] = [o(r.from) + 6, o(r.from) + 6 + s];
					if (d > g) return Infinity;
					let f = i === "over" ? 1 : 1 - _, p = Math.max(0, d - o(n.to));
					for (let n of l) {
						let r = null;
						for (let i = t; p < a && i < e.levels.length; i += 1) {
							let t = e.levels[i];
							if (t === void 0 || o(t.from) >= d) break;
							let a = n(t);
							a !== null && a > f + 1e-6 && a < f + _ - 1e-6 && (p += Math.max(0, Math.min(o(t.to), d) - Math.max(o(t.from), u))), a !== null && r !== null && (p += Math.max(0, Math.min(Math.max(a, r), f + _) - Math.max(Math.min(a, r), f) - 1e-6) * c), r = a;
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
						if (o(i.from) - r < xn) continue;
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
			}, b = (e, t, n, i) => {
				if (n === null) return F;
				let a = X(o(n.one.from)) + 6, s = a + t.length * yn <= g;
				return N`<text class=${e} x=${s ? a : g} text-anchor=${s ? "start" : "end"} y=${X(r(i) + (n.side === "over" ? -7 : 16))}>${t}</text>`;
			}, x = In(e.levels, (e) => l(e) !== null), S = y(Ln(In(e.levels, p)), x.length === 0 ? ["over", "under"] : ["over"]), C = n(`dashboard.chart.${t.length > 1 ? "end_label_power" : e.levels.some(kt) ? "end_label_together" : "end_label"}`), w = x.find((e) => S !== null && e.from <= S.one.from && o(e.to) >= o(S.one.from) + 6 + C.length * yn), T = Ln(x), E = w === void 0 ? e.levels.find((e) => T !== null && e.from >= T.from) : S?.one, ee = E === void 0 ? 1 : u(E) ?? 1, te = b("start-text", v, S, 1), D = b("end-text", C, E === void 0 ? null : {
				one: E,
				side: ee < _ ? "over" : "under"
			}, ee), ne = In(e.levels, (e) => !e.gap && e.askedW !== null && e.thresholdW === null && e.shortage === null), re = (e) => o(e.to) - o(e.from) < Tn ? F : N`<text class="axis-text" x=${X((o(e.from) + o(e.to)) / 2)} y=${X((i + a) / 2 + 4)} text-anchor="middle">${n("dashboard.overview.gauge.no_threshold")}</text>`, O = e.levels.filter((e) => !e.gap && e.decidedBy === "vt");
			return N`${Mn(s)}
      <line class="grid" x1=${sn} x2=${this.width - cn} y1=${X(r(0))} y2=${X(r(0))}></line>
      ${this.verticals(e, i, a)}
      ${f.map((e) => this.noData(e, i, a - i))}
      ${O.map((e) => N`<rect class="band-vt" x=${X(o(e.from))} y=${i} width=${X(Math.max(.6, o(e.to) - o(e.from)))} height=${a - i} fill="url(#${s}-vt)"></rect>`)}
      ${ne.map(re)}
      ${t.map((n) => Fn(n, t) ? N`<path class="level-line dotted" d=${Nn(e.levels, d(n), o, r)}></path>` : N`<path class="level-area" d=${Pn(e.levels, d(n), o, r, r(0))}></path>
              <path class="level-line" d=${Nn(e.levels, d(n), o, r)}></path>`)}
      ${h === "" ? F : N`<path class="halo fine" d=${h}></path><path class="end" d=${h}></path>`}
      <path class="halo" d=${m}></path>
      <path class="start" d=${m}></path>
      ${D} ${te}`;
		});
		return M`<svg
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
			let n = X(this.x(t.from)), r = X(Math.max(gn, this.x(t.to) - this.x(t.from)));
			switch (t.kind) {
				case "full":
				case "heat": return N`<rect class="heat" x=${n} y=${hn} width=${r} height=${30}></rect>`;
				case "full_uncounted": return N`<rect class="outline" x=${n} y=${hn} width=${r} height=${30} fill="url(#${e}-dots)"></rect>`;
				case "vt": return N`<rect x=${n} y=${hn} width=${r} height=${30} fill="url(#${e}-vt)"></rect>`;
				case "none":
				case "idle": return N`<rect class="baseline" x=${n} y=${31} width=${r} height="2"></rect>`;
				default: return this.noData(t, hn, 30);
			}
		}, a = this.cached(e, () => ({
			label: r(),
			body: N`${Mn(e)} ${this.verticals(n, 0, mn)} ${t().map(i)}`
		}));
		return M`<svg
      width=${this.width}
      height=${mn}
      viewBox="0 0 ${this.width} ${mn}"
      role="img"
      aria-label=${a.label}
    >
      ${a.body} ${this.cursorLine(0, mn)}
    </svg>`;
	}
	axis(e, t) {
		let n = this.width - cn;
		return this.cached(`axis|${t}`, () => {
			let r = (e) => Math.max(44, (e.length / 2 + t.length) * Dn + 8), i = this.ticks(e).filter((e) => this.x(e.at) < n - r(e.label));
			return M`<svg width=${this.width} height=${En} viewBox="0 0 ${this.width} ${En}" aria-hidden="true">
        ${i.map((e) => {
				let t = this.x(e.at) < e.label.length * Dn / 2;
				return N`<text class="axis-text" x=${t ? 0 : X(this.x(e.at))} y="14" text-anchor=${t ? "start" : "middle"}>${e.label}</text>`;
			})}
        <text class="axis-text" x=${n} y="14" text-anchor="end">${t}</text>
      </svg>`;
		});
	}
	lineMarks(e, t) {
		return e.map((n) => M`<li><span class="sw ${Fn(n, e) ? "dotted" : "line"}"></span>${nn(n, t)}</li>`);
	}
	legend(e, t, n) {
		let r = (e, t) => t ? M`<li><span class="sw ${e}"></span>${n(`dashboard.chart.legend.${e}`)}</li>` : F, i = (t) => e.zones.some((e) => e.spans.some((e) => e.kind === t)), a = i("unknown") || i("nodata") || e.call.some((e) => e.kind === "nodata") || e.levels.some((e) => e.gap);
		return M`<h4 class="title">${n("dashboard.chart.legend.title")}</h4>
    <ul class="legend" aria-label=${n("dashboard.chart.legend.title")}>
      ${this.lineMarks(t, n)}
      ${r("full", i("full"))} ${r("uncounted", i("full_uncounted"))} ${r("none", i("none"))}
      ${r("nodata", a)} ${r("vt", e.levels.some((e) => !e.gap && e.decidedBy === "vt"))}
    </ul>`;
	}
	readout(e, t, n) {
		if (this.cursor === null) return M`<p class="hint">${n("dashboard.chart.hint")}</p>`;
		let r = rn(e, this.cursor, n, this.language, t);
		return M`<div class="readout">
      <h4 class="title time">${n("dashboard.chart.readout.title", { time: r.time })}</h4>
      <p class="about">${n("dashboard.chart.readout.note")}</p>
      <ul>
      ${r.lines.map((e) => M`<li>${e.label === null ? "" : M`<strong>${e.label}:</strong> `}${e.text}</li>`)}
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
		return M`<div class="ranges" role="group" aria-label=${e("dashboard.chart.range")}>
      ${q.map((t) => M`<button type="button" aria-pressed=${this.range === t ? "true" : "false"} @click=${() => this.hours = t}>
            ${e("dashboard.chart.duration.hours", { h: G(t, this.language, 0) })}
          </button>`)}
    </div>`;
	}
	render() {
		let e = U(this.language), t = this.model, n = this.whole;
		if (t === null || n === null) return M``;
		if (t.empty) return M`<p class="empty">${e("dashboard.chart.empty")}</p>`;
		this.sync(t);
		let r = Math.max(1, Math.floor(this.plotWidth)), i = Date.now() / 1e3, a = this.failed ? Y(t.to, i, this.language) : e("dashboard.chart.now"), o = this.cursor ?? t.to, s = this.cursor === null ? Y(t.to, i, this.language) : Y(o, t.to, this.language), c = (e, n, r, i, a) => M`<div class="row-label"><span>${r}</span><span class="row-state">${s}: ${i}</span></div>
        ${this.bar(e, n, t, () => `${r}: ${a()}`)}`, l = () => c(`zbd${this.uid}-call`, () => Vt(t.call, t.from, t.to, r), e("dashboard.chart.call_row"), $t(It(t.call, o)?.kind ?? "nodata", e), () => Xt(t.call, (t) => $t(t, e), e, this.language));
		if (this.compact) return M`<h4 class="title">${e("dashboard.chart.levels_title")}</h4>
        ${t.ways.length < 2 ? F : M`<ul class="legend lines">${this.lineMarks(t.ways, e)}</ul>`}
        ${this.levelsChart(t, t.ways, e)} ${l()} ${this.axis(t, a)}`;
		let u = t.from > t.to - this.range * 3600 + 60;
		return M`
      ${this.ranges(e)}
      ${u ? M`<p class="about">${e("dashboard.chart.since", { time: Y(Mt(n), t.to, this.language) })}</p>` : F}
      ${this.failed ? M`<p class="note">${e("dashboard.chart.failed", { time: a })}</p>` : F}
      <div
        class="plot"
        tabindex="0"
        role="slider"
        aria-label=${e("dashboard.chart.slider")}
        aria-valuemin=${t.from}
        aria-valuemax=${t.to}
        aria-valuenow=${o}
        aria-valuetext=${an(rn(n, o, e, this.language, t.ways))}
        @click=${this.pick}
        @pointermove=${this.hover}
        @keydown=${this.move}
      >
        <h4 class="title">${e("dashboard.chart.levels_title")}</h4>
        ${this.levelsChart(t, t.ways, e)}
        ${t.zones.length === 0 ? F : M`<h4 class="title">${e("dashboard.chart.zones_title")}</h4>`}
        ${t.zones.map((n, i) => c(`zbd${this.uid}-z${i}`, () => Bt(n.spans, t.from, t.to, r), n.title, Qt(It(n.spans, o)?.kind ?? "unknown", e), () => Xt(n.spans, (t) => Qt(t, e), e, this.language)))}
        ${l()}
        ${this.axis(t, a)}
      </div>
      ${this.readout(n, t.ways, e)} ${this.legend(t, t.ways, e)}
    `;
	}
	static {
		this.styles = Rn;
	}
};
function Bn() {
	customElements.get("vtherm-zone-boiler-demand-chart") || customElements.define(on, zn);
}
// src/wording.ts
var Vn = [
	"alone",
	"together",
	"lasting"
], Hn = {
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
}, Un = "—", Wn = /\{\w+\}/, Gn = "entity.binary_sensor.heat_call.state_attributes.reason.state.", Kn = "entity.sensor.zone_request.state_attributes.problem.state.";
function qn(e, t, n) {
	let r = e(t, n);
	return r === t || Wn.test(r) ? null : r;
}
function Jn(e, t, n, r = 0) {
	return e === null ? Un : G(e, t, n, r);
}
function Yn(e, t, n, r, i = 0) {
	return e === null ? Un : `${G(e, n, r, i)}\u00a0${t}`.trim();
}
function Xn(e, t) {
	return qn(e, `${Kn}${t}`) ?? e("dashboard.problem_unknown");
}
function Zn(e, t, n) {
	return qn(e, `issues.${t}.title`, n) ?? e("dashboard.repair_unknown");
}
function Z(e, t, n) {
	return {
		icon: e,
		text: n,
		tone: t
	};
}
function Qn(e, t) {
	let n = t(`dashboard.${e.kind}`);
	return e.kind === "not_running" ? Z("warning", "warning", n) : Z("unknown", "unknown", n);
}
function $n(e, t, n, r) {
	if (e.way === "percent") return e.power_w === null ? n("dashboard.overview.zone.power_missing") : e.asked_w === null ? null : n("dashboard.overview.zone.asked", {
		asked: W(e.asked_w, r),
		power: W(e.power_w, r)
	});
	if (e.shortfall === null) return null;
	let i = Yn(Math.abs(e.shortfall), t.unit, r, 2);
	return e.shortfall > 0 ? n("dashboard.overview.zone.missing", { lack: i }) : e.shortfall < 0 ? n("dashboard.overview.zone.above", { over: i }) : n("dashboard.overview.zone.at");
}
function er(e, t, n) {
	if (!e.may_call) return null;
	if (e.way === "temperature") return e.own_limit === null ? null : Yn(e.own_limit, t.unit, n, 2);
	if (e.way !== "percent" || e.own_limit_w === null) return null;
	let r = t.house?.threshold_w ?? null;
	return r !== null && e.own_limit_w >= r ? null : W(e.own_limit_w, n);
}
function tr(e, t, n, r) {
	return e.way !== "percent" || e.power_w === null ? $n(e, t, n, r) : e.asked_w === null ? null : W(e.asked_w, r);
}
function nr(e) {
	let t = (e) => (e.way === "percent" ? e.asked_w : e.fill) ?? 0, n = (e) => e.way === "percent" ? 0 : 1;
	return e.filter(Ie).sort((e, r) => n(e) - n(r) || t(r) - t(e));
}
function rr(e) {
	let t = e.filter((e) => !Ie(e)), n = (e) => t.filter((t) => t.role === e);
	return {
		counted: nr(e),
		closed: n("closed"),
		headOff: n("head_off"),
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
function ir(e, t, n, r) {
	let i = [];
	if (e.role !== null && e.role !== "unreadable" && t.reason !== "evaluation_failed") {
		let a = (e) => Yn(e, t.unit, r, 2);
		e.temperature !== null && i.push(a(e.temperature)), e.setpoint !== null && e.blocked !== "zone_off" && i.push(n("dashboard.overview.zone.setpoint", { setpoint: a(e.setpoint) }).replaceAll(" ", "\xA0"));
	}
	return i.length === 0 ? n("dashboard.overview.zone.unknown") : i.join(", ");
}
function ar(e) {
	return e.length > 0 && e.every((e) => e.blocked === "zone_off");
}
function or(e) {
	let t = e.filter((e) => e.state === "asks");
	return t.length === 1 && t[0]?.may_call === !1;
}
function sr(e) {
	if (e.some((e) => e.member !== null)) return !1;
	let t = e.filter((e) => e.state === "asks" && e.role !== "adds");
	return t.length > 0 && t.every((e) => e.role === "head_off");
}
function cr(e, t, n) {
	let r = e.reason, i = r === "evaluation_failed", a = r === "vt_not_readable", o = qn(n, `${Gn}${r}`);
	if (e.answer === "heat") {
		let e;
		return e = Vn.includes(r) && o !== null ? o : n(i ? "dashboard.house.why.last_failed" : a ? "dashboard.house.why.last_blind" : "dashboard.house.why.unknown"), {
			head: Z("flame", "heat", n("dashboard.house.head.heat")),
			why: e
		};
	}
	if (e.answer === "idle") {
		let s = Object.hasOwn(Hn, r) ? Hn[r] : void 0, [c, l] = s ?? ["warning", "warning"], u;
		if (u = i ? n("dashboard.house.why.last_failed") : a ? n("dashboard.house.why.last_blind") : s === void 0 || o === null ? n("dashboard.house.why.unknown") : o, r === "nothing") {
			if (ar(e.zones)) u = n("dashboard.house.why.all_off");
			else if (t) return {
				head: Z(c, l, n("dashboard.house.head.not_called")),
				why: n("dashboard.house.why.none_readable_asks")
			};
			return {
				head: Z(c, l, n("dashboard.house.head.no_heat")),
				why: u
			};
		}
		return r === "no_zone_data" && e.zones.length === 0 && (u = n("dashboard.house.why.no_zone")), (r === "below_limit" || r === "not_alone" || r === "too_short" || r === "not_open") && or(e.zones) ? ([c, l] = ["warning", "warning"], u = n("dashboard.house.why.only_not_alone")) : r === "not_open" && sr(e.zones) && ([c, l] = ["warning", "warning"], u = n("dashboard.house.why.heads_off")), {
			head: Z(c, l, n("dashboard.house.head.not_called")),
			why: u
		};
	}
	let s;
	return s = n(i ? "dashboard.house.why.defer_failed" : a ? "dashboard.house.why.defer_blind" : r === "bad_params" ? "dashboard.house.why.defer_bad_params" : r === "no_clock" ? "dashboard.house.why.defer_no_clock" : "dashboard.house.why.defer_other"), {
		head: Z("unknown", "unknown", n("dashboard.house.head.defer")),
		why: s
	};
}
function lr(e, t) {
	switch (e) {
		case "active": return Z("check", "idle", t("dashboard.house.control.active"));
		case "waiting": return Z("unknown", "unknown", t("dashboard.house.control.waiting"));
		case "unsupported":
		case "taken":
		case "not_configured": return Z("warning", "warning", t(`dashboard.house.control.${e}`));
		default: return Z("unknown", "unknown", t("dashboard.house.control.unknown"));
	}
}
function ur(e, t, n) {
	let r = [];
	if (e.state === "on" ? r.push(Z("flame", "heat", t("dashboard.house.boiler.on"))) : e.state === "off" ? r.push(Z("pause", "idle", t("dashboard.house.boiler.off"))) : r.push(Z("unknown", "unknown", t("dashboard.house.boiler.unknown"))), e.notReady && r.push(Z("warning", "warning", t("dashboard.house.boiler.not_ready"))), e.startsIn !== null && e.startsIn > 0) {
		let i = G(Math.round(e.startsIn), n, 0), a = t("dashboard.house.boiler.starts_in", { n: i }).replace(`${i} `, `${i}\u00a0`);
		r.push(Z("pause", "idle", a));
	}
	return r;
}
function dr(e, t, n) {
	return e.way !== "temperature" || e.to_end === null ? null : Yn(e.to_end, t.unit, n, 2);
}
function fr(e, t, n, r, i = {}) {
	return t === null ? [] : [t > 0 ? n(e, {
		...i,
		power: W(t, r)
	}) : n(`${e}_nothing`, i)];
}
function pr(e, t, n, r) {
	let i = { zone: e.title };
	if (e.way === "percent") return fr("dashboard.house.end.power", e.end_w, n, r, i);
	if (!e.holds) return [n("dashboard.house.end.along", i)];
	if (!e.may_call) return [n("dashboard.house.end.others", i)];
	let a = dr(e, t, r);
	return [a === null ? n("dashboard.house.end.unknown", i) : n("dashboard.house.end.temperature", {
		...i,
		left: a
	})];
}
function mr(e) {
	return e.house?.ran === !0 && e.reason !== "held_off";
}
function hr(e, t, n) {
	let r = e.zones.filter((e) => e.member !== null);
	return e.house?.ran === !0 ? mr(e) ? [...fr("dashboard.house.end.together", e.house.end_w, t, n), ...r.flatMap((r) => pr(r, e, t, n))] : [] : r.length > 0 ? [t("dashboard.house.limits.taken_back")] : [];
}
function gr(e, t, n) {
	let r = [];
	e.countThreshold !== null && e.countThreshold > 0 && r.push(t("dashboard.house.vt_limits.devices", {
		count: Jn(e.count, n, 0),
		n: G(e.countThreshold, n, 2)
	})), e.powerThreshold !== null && e.powerThreshold > 0 && r.push(t("dashboard.house.vt_limits.power", {
		p: e.power === null ? Un : `${G(e.power, n, 2)}\u00a0${e.powerUnit}`.trim(),
		m: G(e.powerThreshold, n, 2)
	}));
	let i = t("dashboard.house.vt_limits.head");
	return Z("warning", "warning", r.length === 0 ? i : `${i}: ${r.join("; ")}`);
}
function _r(e, t) {
	return Array.isArray(e.callers) ? e.callers.length === 0 ? t("dashboard.house.vt_callers.none") : t("dashboard.house.vt_callers.heating", { names: e.callers.join(", ") }) : null;
}
function vr(e, t, n, r) {
	let i = ur(t, n, r);
	if (e.kind !== "view") return {
		repairs: [],
		head: Qn(e, n),
		why: null,
		decides: null,
		boiler: i,
		limits: [],
		vtLimits: e.kind === "not_running" && t.present ? gr(t, n, r) : null,
		vtCallers: e.kind === "not_running" && t.present ? _r(t, n) : null,
		zones: null
	};
	let a = e.view, o = a.reason === "evaluation_failed" ? null : rr(a.zones), { head: s, why: c } = cr(a, o !== null && [
		o.unreadable,
		o.silent,
		o.noWay,
		o.noPercent,
		o.noPower
	].some((e) => e.length > 0), n), l = a.control === "active" || a.control === "waiting", u = a.house !== null && a.control === "active" && a.answer !== "defer" && o !== null ? hr(a, n, r) : [], d = a.control === "unsupported" || a.answer === "defer" && l;
	return {
		repairs: a.issues.map((e) => Zn(n, e.key, e.placeholders)),
		head: s,
		why: c,
		decides: a.answer === "defer" && a.control === "active" ? null : lr(a.control, n),
		boiler: i,
		limits: u,
		vtLimits: d && t.present ? gr(t, n, r) : null,
		vtCallers: d && t.present ? _r(t, n) : null,
		zones: o === null ? null : {
			counted: o.counted.map((e) => {
				let t = tr(e, a, n, r);
				return t === null ? e.title : `${e.title} (${t})`;
			}),
			total: a.zones.length,
			closed: o.closed.map((e) => e.title),
			headOff: o.headOff.map((e) => e.title),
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
// src/gauge.ts
var yr = 2;
function br(e, t, n) {
	let r = e.house;
	if (r === null || e.answer === "defer" || e.reason === "no_zone_data" || e.reason === "vt_not_readable") return null;
	let i = t.filter((e) => e.state !== "skipped");
	if (i.length === 0) return 0;
	let a = n === "percent" ? r.asked_w : r.shortage_fill;
	return a === null || i.every((e) => e.state === null) || a <= 0 && n === "percent" && i.some((e) => e.role === "no_power" && e.asked_w === null) ? null : Math.max(0, a);
}
function xr(e, t, n, r) {
	let i = e.zones.filter((e) => e.way === t), a = br(e, i, t), o = e.control === "active", s = mr(e), c = (e, t) => n(`dashboard.overview.gauge.${e}`, t), l = n(`dashboard.way.${t === "percent" ? "power" : "temperature"}`), u = e.house?.threshold_w ?? null, d = t === "percent" ? u : 1, f = i.reduce((e, t) => e + (t.power_w ?? 0), 0), p = d === null ? 1 / Math.max(f, a ?? 0, 1) : 1 / (yr * d), m = e.answer === "defer" ? null : e.house?.hysteresis_w ?? null, h = s && (e.house?.end_w ?? null) === null, g = t === "temperature" || u === null || m === null || h ? null : Math.max(u - m, 0), _ = s && i.some((e) => e.holds), v, y;
	if (a === null) v = c("unknown"), y = v;
	else if (t === "percent") v = W(a, r), y = v;
	else {
		let e = a >= 1 ? "enough" : "little";
		_ ? e = "warming" : a === 0 && !i.some((e) => e.state === "asks") && (e = "nobody"), v = c(e), y = c(`${e}_said`);
	}
	let b = o && d !== null ? d * p : null, x = b !== null && g !== null && g > 0 && g < (u ?? 0) ? Math.max(Math.min(g * p, b - Dr), 0) : null, S = a === null ? null : Math.min(1, a * p);
	S !== null && a !== null && x !== null && g !== null && (S = a < g ? Math.min(S, x) : Math.max(S, x));
	let C = [];
	if (o) {
		if (t === "temperature") C.push({
			line: "start",
			text: c("start_temperature")
		}), _ && C.push({
			line: null,
			text: c("ran")
		});
		else if (u !== null) {
			let t = i.some((t) => er(t, e, r) !== null);
			C.push({
				line: "start",
				text: c(t ? "start_together" : "start_power", { power: W(u, r) })
			});
			let n = s && e.zones.some((e) => e.holds && (e.way === "temperature" || e.end_w !== null)), a = null;
			g !== null && n ? a = g > 0 ? "ends_together" : null : g !== null && (a = g <= 0 ? "ends_at_nothing" : g < u ? "ends_under" : "ends_at_start"), a !== null && C.push({
				line: x === null ? null : "end",
				text: c(a, { power: W(g, r) })
			});
		} else e.answer !== "defer" && C.push({
			line: null,
			text: c("no_threshold")
		});
	}
	let w = C.length === 0 ? null : C.map((e) => e.text).join(", "), T = t === "temperature" ? o && _ ? c("ran") : null : w;
	return {
		way: t,
		title: l,
		filled: S,
		start: b,
		end: x,
		value: v,
		captions: C,
		caption: w,
		label: `${l}: ${[y, ...T === null ? [] : [T]].join("; ")}`
	};
}
function Sr(e, t, n) {
	if (e.house === null || e.reason === "evaluation_failed") return null;
	let r = ["percent", "temperature"].filter((t) => e.zones.some((e) => e.way === t));
	return r.length === 0 ? null : {
		heading: t(`dashboard.overview.${mr(e) && e.control === "active" ? "until" : "near"}`),
		list: r.map((r) => xr(e, r, t, n)),
		why: e.control === "active" ? null : lr(e.control, t).text
	};
}
function Cr(e) {
	return e !== null && e.list.some((e) => e.filled !== null) ? e : null;
}
function wr(e, t, n) {
	let r = Math.PI * (1 - Math.min(1, Math.max(0, e)));
	return {
		x: t + n * Math.cos(r),
		y: t - n * Math.sin(r)
	};
}
var Tr = 100, Er = 78, Dr = 8 / (Math.PI * Er), Or = [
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
function kr(e) {
	let t = (e, t) => {
		let [n, r] = [wr(e, Tr, Er), wr(t, Tr, Er)];
		return `M${n.x} ${n.y}A${Er} ${Er} 0 0 1 ${r.x} ${r.y}`;
	}, n = e.filled ?? 0, r = (e, t, n) => {
		let r = wr(e, Tr, 71 - n), i = wr(e, Tr, 85 + n);
		return N`<line class=${t} x1=${r.x} y1=${r.y} x2=${i.x} y2=${i.y}></line>`;
	}, i = Or.find((t) => e.value.length <= t.upTo)?.size ?? "big";
	return M`<div class="gauge-one">
    <p class="gauge-title" aria-hidden="true">${e.title}</p>
    <svg class="gauge" viewBox="0 6 200 100" role="img" aria-label=${e.label}>
      <path class="track" d=${t(0, 1)}></path>
      ${n <= 0 ? F : N`<path class="filled" d=${t(0, n)}></path>`}
      ${e.end === null ? F : N`${r(e.end, "end-halo", 2)}${r(e.end, "end", 2)}`}
      ${e.start === null ? F : N`${r(e.start, "halo", 6)}${r(e.start, "start", 6)}`}
      <text class=${i} x=${Tr} y="90" text-anchor="middle">${e.value}</text>
    </svg>
    ${e.captions.length === 0 ? F : M`<p class="grey small gauge-caption" aria-hidden="true">
          ${e.captions.map((e) => M`<span>${e.line === null ? F : M`<i class=${e.line}></i>`}${e.text}</span> `)}
        </p>`}
  </div>`;
}
function Ar(e, t = !0) {
	return M`<div class="gauges">${e.list.map(kr)}</div>
    ${e.why === null || !t ? F : M`<p class="grey small why">${e.why}</p>`}`;
}
var jr = o`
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
`, Mr = "/config/repairs", Nr = {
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
function Pr(e) {
	return M`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${(Nr[e] ?? Nr.unknown ?? []).map((e) => N`<path d=${e}></path>`)}</svg>`;
}
function Fr(e, t = "") {
	return M`<div class="line ${e.tone} ${t}">${Pr(e.icon)}<span class="text">${e.text}</span></div>`;
}
var Ir = o`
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
	return t.length === 0 ? F : M`<p class="grey small">${e}: ${t.join(", ")}</p>`;
}
function Lr(e, t) {
	return M`<p class="counted">
    <strong>${t("dashboard.house.zones.counted", {
		n: e.counted.length,
		m: e.total
	})}</strong>${e.counted.length === 0 ? F : M`<span class="names">: ${e.counted.join(", ")}</span>`}
  </p>`;
}
function Rr(e, t, n) {
	let r = e.zones;
	return r === null ? t.kind === "view" ? M`<p class="grey small">${n("dashboard.house.zones.not_checked")}</p>` : F : M`
    ${Lr(r, n)}
    ${Q(n("dashboard.house.zones.closed"), r.closed)}
    ${Q(n("dashboard.house.zones.head_off"), r.headOff)}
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
var zr = [
	"closed",
	"head_off",
	"opening_unknown",
	"held_open",
	"unsure",
	"no_way",
	"no_percent",
	"unreadable"
];
function Br(e, t, n, r) {
	let i = (e) => n(`dashboard.overview.zone.${e}`);
	if (e.state === "skipped") return {
		asks: i(e.blocked === "zone_off" || e.blocked === "window_open" || e.blocked === "cooling" ? `status.${e.blocked}` : "status.skipped"),
		under: []
	};
	let a = e.role ?? "unreadable", o = $n(e, t, n, r);
	if (zr.includes(a)) {
		let t = e.problem === null ? e.state === "asks" ? o : null : Xn(n, e.problem);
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
	let s = [], c = er(e, t, r);
	return a === "calls" && s.push(i("calls")), e.way === "percent" && e.power_w !== null && c === null && t.answer !== "defer" && t.house?.threshold_w === null && s.push(i("no_threshold")), e.may_call ? c !== null && s.push(n("dashboard.overview.zone.alone", { limit: c })) : s.push(i("not_alone")), {
		asks: o ?? i("status.unknown"),
		under: s
	};
}
function Vr(e, t, n, r = !1) {
	if (e.kind !== "view") return [];
	let i = e.view, a = new Intl.Collator(ct(n));
	return i.zones.filter((e) => !(r && e.state === "skipped" && e.blocked === "zone_off")).sort((e, t) => a.compare(e.title, t.title) || (e.id < t.id ? -1 : +(e.id > t.id))).map((e) => ({
		id: e.id,
		title: e.title,
		...Br(e, i, t, n),
		counts: Ie(e),
		temperature: ir(e, i, t, n)
	}));
}
function Hr(e, t, n, r = !1) {
	if (e.kind === "loading") return M`<p class="grey">${n("dashboard.loading")}</p>`;
	if (e.kind === "unreadable") return M`<p class="grey">${n("dashboard.unreadable")}</p>`;
	if (t.length === 0) {
		let t = e.kind === "view" && e.view.reason === "evaluation_failed", i = r && e.kind === "view" && e.view.zones.length > 0, a = "dashboard.overview.no_zones";
		return t ? a = "dashboard.house.zones.not_checked" : i && (a = "dashboard.cards.zones.none_on"), M`<p class="grey">${n(a)}</p>`;
	}
	return M`<ul class="zones">
    ${t.map((e) => M`<li>
        <div>
          <span class="name">${e.title}</span>
          <span class=${e.counts ? "asks counts" : "asks"}>${e.asks}</span>
        </div>
        <div class="more">
          <span class="temperature">${e.temperature}</span>
          ${e.under.length === 0 ? F : M`<span class="under">${e.under.map((e) => M`<span>${e}</span>`)}</span>`}
        </div>
      </li>`)}
  </ul>`;
}
var Ur = o`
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
`, Wr = "vtherm-zone-boiler-demand-boiler-card", Gr = "vtherm-zone-boiler-demand-chart-card", Kr = "vtherm-zone-boiler-demand-zones-card", qr = "https://github.com/Shadow-230/vtherm-zone-boiler-demand", Jr = {
	title: null,
	hours: 6,
	hideOff: !1
};
function $() {
	return globalThis.document?.documentElement?.lang || globalThis.navigator?.language || "en";
}
function Yr(e) {
	return typeof e == "number" ? q.find((t) => t === e) ?? null : typeof e == "string" ? q.find((t) => String(t) === e) ?? null : null;
}
function Xr(e, t, n) {
	if (typeof t != "object" || !t || Array.isArray(t)) throw Error(n("dashboard.cards.error.config"));
	let r = t, i = { ...Jr }, a = r.title;
	if (a != null) {
		if (typeof a != "string") throw Error(n("dashboard.cards.error.title"));
		a.trim() !== "" && (i.title = a);
	}
	if (e === "chart" && r.hours !== void 0 && r.hours !== null) {
		let e = Yr(r.hours);
		if (e === null) throw Error(n("dashboard.cards.error.hours"));
		i.hours = e;
	}
	if (e === "zones" && r.hide_off !== void 0 && r.hide_off !== null) {
		if (typeof r.hide_off != "boolean") throw Error(n("dashboard.cards.error.hide_off"));
		i.hideOff = r.hide_off;
	}
	return i;
}
var Zr = {
	title: "dashboard.cards.form.title",
	hours: "dashboard.cards.form.hours",
	hide_off: "dashboard.cards.form.hide_off"
}, Qr = { title: "dashboard.cards.form.title_help" };
function $r(e) {
	let t = () => U($()), n = [{
		name: "title",
		selector: { text: {} }
	}];
	if (e === "chart") {
		let e = $(), t = U(e);
		n.push({
			name: "hours",
			default: "6",
			selector: { select: {
				mode: "dropdown",
				options: q.map((n) => ({
					value: String(n),
					label: t("dashboard.chart.duration.hours", { h: G(n, e, 0) })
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
		computeLabel: (e) => r(Zr, e),
		computeHelper: (e) => r(Qr, e),
		assertConfig: (n) => void Xr(e, n, t())
	};
}
var ei = {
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
}, ti = [
	Ir,
	jr,
	Ur,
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
  `
], ni = class extends R {
	constructor(...e) {
		super(...e), this.settings = Jr;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = ot($(), this.current), n = this.admin;
		this.current = e, (ot($(), e) !== t || this.admin !== n) && this.requestUpdate(), this.begin();
	}
	get admin() {
		return this.current?.user?.is_admin !== !1;
	}
	setConfig(e) {
		this.settings = Xr(this.name, e, U(ot($(), this.current))), this.requestUpdate();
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
		let e = ot($(), this.current), t = U(e);
		return M`<div class="box"><h3>${this.settings.title ?? t(`dashboard.cards.${this.name}.title`)}</h3>${this.body(t, e)}</div>`;
	}
	static {
		this.styles = ti;
	}
}, ri = class extends ni {
	constructor(...e) {
		super(...e), this.name = "boiler", this.poll = new We(this);
	}
	static getStubConfig() {
		return {};
	}
	static getConfigForm() {
		return $r("boiler");
	}
	begin() {
		this.poll.begin();
	}
	body(e, t) {
		let n = this.poll.shown, r = vr(n, ei, e, t), i = n.kind === "view" ? Cr(Sr(n.view, e, t)) : null;
		return M`<div class="stack">
      ${r.repairs.map((e) => {
			let t = Fr({
				icon: "warning",
				text: e,
				tone: "warning"
			});
			return this.admin ? M`<a class="repair" href=${Mr}>${t}</a>` : t;
		})}
      ${Fr(r.head, "head")} ${r.why === null ? F : M`<p class="why">${r.why}</p>`}
      ${r.decides === null || r.decides.icon === "check" ? F : Fr(r.decides, "small")}
      ${i === null ? F : M`<div class="gauge-block"><h4>${i.heading}</h4>${Ar(i, !1)}</div>`}
      ${r.limits.map((e) => M`<p class="grey small">${e}</p>`)}
      ${Rr(r, n, e)}
    </div>`;
	}
}, ii = class extends ni {
	constructor(...e) {
		super(...e), this.name = "chart", this.history = new xt(this, Ve);
	}
	static getStubConfig() {
		return {};
	}
	static getConfigForm() {
		return $r("chart");
	}
	begin() {
		this.history.begin();
	}
	body(e, t) {
		let n = this.history.shown;
		return n.kind === "loading" ? M`<p class="grey">${e("dashboard.loading")}</p>` : n.kind === "not_running" ? M`${Fr({
			icon: "warning",
			text: e("dashboard.not_running"),
			tone: "warning"
		})}` : n.kind === "unreadable" ? M`<p class="grey">${e("dashboard.chart.unreadable")}</p>` : M`<vtherm-zone-boiler-demand-chart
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
}, ai = class extends ni {
	constructor(...e) {
		super(...e), this.name = "zones", this.poll = new We(this);
	}
	static getStubConfig() {
		return {};
	}
	static getConfigForm() {
		return $r("zones");
	}
	begin() {
		this.poll.begin();
	}
	body(e, t) {
		let n = this.poll.shown;
		if (n.kind === "not_running") return M`${Fr({
			icon: "warning",
			text: e("dashboard.not_running"),
			tone: "warning"
		})}`;
		let r = this.settings.hideOff;
		return Hr(n, Vr(n, e, t, r), e, r);
	}
	getCardSize() {
		let e = this.poll.shown, t = Vr(e, U("en"), "en", this.settings.hideOff).length;
		return 2 + 2 * Math.max(1, t);
	}
}, oi = [
	{
		name: "boiler",
		tag: Wr,
		element: ri
	},
	{
		name: "chart",
		tag: Gr,
		element: ii
	},
	{
		name: "zones",
		tag: Kr,
		element: ai
	}
];
function si() {
	Bn();
	for (let e of oi) customElements.get(e.tag) || customElements.define(e.tag, e.element);
}
function ci(e = $) {
	let t = window;
	Array.isArray(t.customCards) || (t.customCards = []);
	for (let n of oi) {
		if (t.customCards.some((e) => e?.type === n.tag)) continue;
		let r = {
			type: n.tag,
			preview: !0,
			documentationURL: qr
		};
		Object.defineProperties(r, {
			name: {
				enumerable: !0,
				get: () => U(e())(`dashboard.cards.${n.name}.title`)
			},
			description: {
				enumerable: !0,
				get: () => U(e())(`dashboard.cards.${n.name}.description`)
			}
		}), t.customCards.push(r);
	}
}
si(), ci();
export { Wr as BOILER_CARD_TAG, ri as BoilerCard, oi as CARDS, Gr as CHART_CARD_TAG, ii as ChartCard, Jr as DEFAULT_SETTINGS, qr as DOCUMENTATION_URL, Kr as ZONES_CARD_TAG, ai as ZonesCard, si as defineElements, $r as formOf, Yr as hoursOf, ci as listCards, $ as pageLanguage, Xr as settingsOf };
