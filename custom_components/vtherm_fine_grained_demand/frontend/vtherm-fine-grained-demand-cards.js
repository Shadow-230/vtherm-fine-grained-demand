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
})(e) : e, { is: l, defineProperty: u, getOwnPropertyDescriptor: d, getOwnPropertyNames: f, getOwnPropertySymbols: ee, getPrototypeOf: te } = Object, p = globalThis, ne = p.trustedTypes, re = ne ? ne.emptyScript : "", ie = p.reactiveElementPolyfillSupport, m = (e, t) => e, ae = {
	toAttribute(e, t) {
		switch (t) {
			case Boolean:
				e = e ? re : null;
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
}, oe = (e, t) => !l(e, t), se = {
	attribute: !0,
	type: String,
	converter: ae,
	reflect: !1,
	useDefault: !1,
	hasChanged: oe
};
Symbol.metadata ??= Symbol("metadata"), p.litPropertyMetadata ??= /* @__PURE__ */ new WeakMap();
var h = class extends HTMLElement {
	static addInitializer(e) {
		this._$Ei(), (this.l ??= []).push(e);
	}
	static get observedAttributes() {
		return this.finalize(), this._$Eh && [...this._$Eh.keys()];
	}
	static createProperty(e, t = se) {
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
		return this.elementProperties.get(e) ?? se;
	}
	static _$Ei() {
		if (this.hasOwnProperty(m("elementProperties"))) return;
		let e = te(this);
		e.finalize(), e.l !== void 0 && (this.l = [...e.l]), this.elementProperties = new Map(e.elementProperties);
	}
	static finalize() {
		if (this.hasOwnProperty(m("finalized"))) return;
		if (this.finalized = !0, this._$Ei(), this.hasOwnProperty(m("properties"))) {
			let e = this.properties, t = [...f(e), ...ee(e)];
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
			let i = (n.converter?.toAttribute === void 0 ? ae : n.converter).toAttribute(t, n.type);
			this._$Em = e, i == null ? this.removeAttribute(r) : this.setAttribute(r, i), this._$Em = null;
		}
	}
	_$AK(e, t) {
		let n = this.constructor, r = n._$Eh.get(e);
		if (r !== void 0 && this._$Em !== r) {
			let e = n.getPropertyOptions(r), i = typeof e.converter == "function" ? { fromAttribute: e.converter } : e.converter?.fromAttribute === void 0 ? ae : e.converter;
			this._$Em = r;
			let a = i.fromAttribute(t, e.type);
			this[r] = a ?? this._$Ej?.get(r) ?? a, this._$Em = null;
		}
	}
	requestUpdate(e, t, n, r = !1, i) {
		if (e !== void 0) {
			let a = this.constructor;
			if (!1 === r && (i = this[e]), n ??= a.getPropertyOptions(e), !((n.hasChanged ?? oe)(i, t) || n.useDefault && n.reflect && i === this._$Ej?.get(e) && !this.hasAttribute(a._$Eu(e, n)))) return;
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
h.elementStyles = [], h.shadowRootOptions = { mode: "open" }, h[m("elementProperties")] = /* @__PURE__ */ new Map(), h[m("finalized")] = /* @__PURE__ */ new Map(), ie?.({ ReactiveElement: h }), (p.reactiveElementVersions ??= []).push("2.1.2");
// node_modules/lit-html/lit-html.js
var ce = globalThis, le = (e) => e, ue = ce.trustedTypes, de = ue ? ue.createPolicy("lit-html", { createHTML: (e) => e }) : void 0, fe = "$lit$", g = `lit$${Math.random().toFixed(9).slice(2)}$`, pe = "?" + g, me = `<${pe}>`, _ = document, v = () => _.createComment(""), y = (e) => e === null || typeof e != "object" && typeof e != "function", he = Array.isArray, ge = (e) => he(e) || typeof e?.[Symbol.iterator] == "function", _e = "[ 	\n\f\r]", b = /<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g, ve = /-->/g, ye = />/g, x = RegExp(`>|${_e}(?:([^\\s"'>=/]+)(${_e}*=${_e}*(?:[^ \t\n\f\r"'\`<>=]|("|')|))|$)`, "g"), be = /'/g, xe = /"/g, Se = /^(?:script|style|textarea|title)$/i, Ce = (e) => (t, ...n) => ({
	_$litType$: e,
	strings: t,
	values: n
}), S = Ce(1), C = Ce(2), w = Symbol.for("lit-noChange"), T = Symbol.for("lit-nothing"), we = /* @__PURE__ */ new WeakMap(), E = _.createTreeWalker(_, 129);
function Te(e, t) {
	if (!he(e) || !e.hasOwnProperty("raw")) throw Error("invalid template strings array");
	return de === void 0 ? t : de.createHTML(t);
}
var Ee = (e, t) => {
	let n = e.length - 1, r = [], i, a = t === 2 ? "<svg>" : t === 3 ? "<math>" : "", o = b;
	for (let t = 0; t < n; t++) {
		let n = e[t], s, c, l = -1, u = 0;
		for (; u < n.length && (o.lastIndex = u, c = o.exec(n), c !== null);) u = o.lastIndex, o === b ? c[1] === "!--" ? o = ve : c[1] === void 0 ? c[2] === void 0 ? c[3] !== void 0 && (o = x) : (Se.test(c[2]) && (i = RegExp("</" + c[2], "g")), o = x) : o = ye : o === x ? c[0] === ">" ? (o = i ?? b, l = -1) : c[1] === void 0 ? l = -2 : (l = o.lastIndex - c[2].length, s = c[1], o = c[3] === void 0 ? x : c[3] === "\"" ? xe : be) : o === xe || o === be ? o = x : o === ve || o === ye ? o = b : (o = x, i = void 0);
		let d = o === x && e[t + 1].startsWith("/>") ? " " : "";
		a += o === b ? n + me : l >= 0 ? (r.push(s), n.slice(0, l) + fe + n.slice(l) + g + d) : n + g + (l === -2 ? t : d);
	}
	return [Te(e, a + (e[n] || "<?>") + (t === 2 ? "</svg>" : t === 3 ? "</math>" : "")), r];
}, De = class e {
	constructor({ strings: t, _$litType$: n }, r) {
		let i;
		this.parts = [];
		let a = 0, o = 0, s = t.length - 1, c = this.parts, [l, u] = Ee(t, n);
		if (this.el = e.createElement(l, r), E.currentNode = this.el.content, n === 2 || n === 3) {
			let e = this.el.content.firstChild;
			e.replaceWith(...e.childNodes);
		}
		for (; (i = E.nextNode()) !== null && c.length < s;) {
			if (i.nodeType === 1) {
				if (i.hasAttributes()) for (let e of i.getAttributeNames()) if (e.endsWith(fe)) {
					let t = u[o++], n = i.getAttribute(e).split(g), r = /([.?@])?(.*)/.exec(t);
					c.push({
						type: 1,
						index: a,
						name: r[2],
						strings: n,
						ctor: r[1] === "." ? je : r[1] === "?" ? Me : r[1] === "@" ? Ne : Ae
					}), i.removeAttribute(e);
				} else e.startsWith(g) && (c.push({
					type: 6,
					index: a
				}), i.removeAttribute(e));
				if (Se.test(i.tagName)) {
					let e = i.textContent.split(g), t = e.length - 1;
					if (t > 0) {
						i.textContent = ue ? ue.emptyScript : "";
						for (let n = 0; n < t; n++) i.append(e[n], v()), E.nextNode(), c.push({
							type: 2,
							index: ++a
						});
						i.append(e[t], v());
					}
				}
			} else if (i.nodeType === 8) {
				if (i.data === pe) c.push({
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
function D(e, t, n = e, r) {
	if (t === w) return t;
	let i = r === void 0 ? n._$Cl : n._$Co?.[r], a = y(t) ? void 0 : t._$litDirective$;
	return i?.constructor !== a && (i?._$AO?.(!1), a === void 0 ? i = void 0 : (i = new a(e), i._$AT(e, n, r)), r === void 0 ? n._$Cl = i : (n._$Co ??= [])[r] = i), i !== void 0 && (t = D(e, i._$AS(e, t.values), i, r)), t;
}
var Oe = class {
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
		E.currentNode = r;
		let i = E.nextNode(), a = 0, o = 0, s = n[0];
		for (; s !== void 0;) {
			if (a === s.index) {
				let t;
				s.type === 2 ? t = new ke(i, i.nextSibling, this, e) : s.type === 1 ? t = new s.ctor(i, s.name, s.strings, this, e) : s.type === 6 && (t = new Pe(i, this, e)), this._$AV.push(t), s = n[++o];
			}
			a !== s?.index && (i = E.nextNode(), a++);
		}
		return E.currentNode = _, r;
	}
	p(e) {
		let t = 0;
		for (let n of this._$AV) n !== void 0 && (n.strings === void 0 ? n._$AI(e[t]) : (n._$AI(e, n, t), t += n.strings.length - 2)), t++;
	}
}, ke = class e {
	get _$AU() {
		return this._$AM?._$AU ?? this._$Cv;
	}
	constructor(e, t, n, r) {
		this.type = 2, this._$AH = T, this._$AN = void 0, this._$AA = e, this._$AB = t, this._$AM = n, this.options = r, this._$Cv = r?.isConnected ?? !0;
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
		e = D(this, e, t), y(e) ? e === T || e == null || e === "" ? (this._$AH !== T && this._$AR(), this._$AH = T) : e !== this._$AH && e !== w && this._(e) : e._$litType$ === void 0 ? e.nodeType === void 0 ? ge(e) ? this.k(e) : this._(e) : this.T(e) : this.$(e);
	}
	O(e) {
		return this._$AA.parentNode.insertBefore(e, this._$AB);
	}
	T(e) {
		this._$AH !== e && (this._$AR(), this._$AH = this.O(e));
	}
	_(e) {
		this._$AH !== T && y(this._$AH) ? this._$AA.nextSibling.data = e : this.T(_.createTextNode(e)), this._$AH = e;
	}
	$(e) {
		let { values: t, _$litType$: n } = e, r = typeof n == "number" ? this._$AC(e) : (n.el === void 0 && (n.el = De.createElement(Te(n.h, n.h[0]), this.options)), n);
		if (this._$AH?._$AD === r) this._$AH.p(t);
		else {
			let e = new Oe(r, this), n = e.u(this.options);
			e.p(t), this.T(n), this._$AH = e;
		}
	}
	_$AC(e) {
		let t = we.get(e.strings);
		return t === void 0 && we.set(e.strings, t = new De(e)), t;
	}
	k(t) {
		he(this._$AH) || (this._$AH = [], this._$AR());
		let n = this._$AH, r, i = 0;
		for (let a of t) i === n.length ? n.push(r = new e(this.O(v()), this.O(v()), this, this.options)) : r = n[i], r._$AI(a), i++;
		i < n.length && (this._$AR(r && r._$AB.nextSibling, i), n.length = i);
	}
	_$AR(e = this._$AA.nextSibling, t) {
		for (this._$AP?.(!1, !0, t); e !== this._$AB;) {
			let t = le(e).nextSibling;
			le(e).remove(), e = t;
		}
	}
	setConnected(e) {
		this._$AM === void 0 && (this._$Cv = e, this._$AP?.(e));
	}
}, Ae = class {
	get tagName() {
		return this.element.tagName;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	constructor(e, t, n, r, i) {
		this.type = 1, this._$AH = T, this._$AN = void 0, this.element = e, this.name = t, this._$AM = r, this.options = i, n.length > 2 || n[0] !== "" || n[1] !== "" ? (this._$AH = Array(n.length - 1).fill(/* @__PURE__ */ new String()), this.strings = n) : this._$AH = T;
	}
	_$AI(e, t = this, n, r) {
		let i = this.strings, a = !1;
		if (i === void 0) e = D(this, e, t, 0), a = !y(e) || e !== this._$AH && e !== w, a && (this._$AH = e);
		else {
			let r = e, o, s;
			for (e = i[0], o = 0; o < i.length - 1; o++) s = D(this, r[n + o], t, o), s === w && (s = this._$AH[o]), a ||= !y(s) || s !== this._$AH[o], s === T ? e = T : e !== T && (e += (s ?? "") + i[o + 1]), this._$AH[o] = s;
		}
		a && !r && this.j(e);
	}
	j(e) {
		e === T ? this.element.removeAttribute(this.name) : this.element.setAttribute(this.name, e ?? "");
	}
}, je = class extends Ae {
	constructor() {
		super(...arguments), this.type = 3;
	}
	j(e) {
		this.element[this.name] = e === T ? void 0 : e;
	}
}, Me = class extends Ae {
	constructor() {
		super(...arguments), this.type = 4;
	}
	j(e) {
		this.element.toggleAttribute(this.name, !!e && e !== T);
	}
}, Ne = class extends Ae {
	constructor(e, t, n, r, i) {
		super(e, t, n, r, i), this.type = 5;
	}
	_$AI(e, t = this) {
		if ((e = D(this, e, t, 0) ?? T) === w) return;
		let n = this._$AH, r = e === T && n !== T || e.capture !== n.capture || e.once !== n.once || e.passive !== n.passive, i = e !== T && (n === T || r);
		r && this.element.removeEventListener(this.name, this, n), i && this.element.addEventListener(this.name, this, e), this._$AH = e;
	}
	handleEvent(e) {
		typeof this._$AH == "function" ? this._$AH.call(this.options?.host ?? this.element, e) : this._$AH.handleEvent(e);
	}
}, Pe = class {
	constructor(e, t, n) {
		this.element = e, this.type = 6, this._$AN = void 0, this._$AM = t, this.options = n;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	_$AI(e) {
		D(this, e);
	}
}, Fe = ce.litHtmlPolyfillSupport;
Fe?.(De, ke), (ce.litHtmlVersions ??= []).push("3.3.3");
var Ie = (e, t, n) => {
	let r = n?.renderBefore ?? t, i = r._$litPart$;
	if (i === void 0) {
		let e = n?.renderBefore ?? null;
		r._$litPart$ = i = new ke(t.insertBefore(v(), e), e, void 0, n ?? {});
	}
	return i._$AI(e), i;
}, Le = globalThis, O = class extends h {
	constructor() {
		super(...arguments), this.renderOptions = { host: this }, this._$Do = void 0;
	}
	createRenderRoot() {
		let e = super.createRenderRoot();
		return this.renderOptions.renderBefore ??= e.firstChild, e;
	}
	update(e) {
		let t = this.render();
		this.hasUpdated || (this.renderOptions.isConnected = this.isConnected), super.update(e), this._$Do = Ie(t, this.renderRoot, this.renderOptions);
	}
	connectedCallback() {
		super.connectedCallback(), this._$Do?.setConnected(!0);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._$Do?.setConnected(!1);
	}
	render() {
		return w;
	}
};
O._$litElement$ = !0, O.finalized = !0, Le.litElementHydrateSupport?.({ LitElement: O });
var Re = Le.litElementPolyfillSupport;
Re?.({ LitElement: O }), (Le.litElementVersions ??= []).push("4.2.2");
// src/answer.ts
var ze = [
	"heat",
	"idle",
	"defer"
], Be = [
	"none",
	"partial",
	"full",
	"skipped"
], k = class extends Error {
	constructor(e) {
		super(`The answer has no usable ${e}`), this.part = e, this.name = "IncompleteAnswer";
	}
};
function A(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function j(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function M(e) {
	return typeof e == "string" ? e : null;
}
function N(e, t) {
	if (!(t in e)) throw new k(t);
	return e[t];
}
function Ve(e) {
	if (!A(e)) throw new k("zones");
	let t = e.id, n = e.title;
	if (typeof t != "string" || typeof n != "string") throw new k("zones");
	let r = typeof e.state == "string" && Be.includes(e.state) ? e.state : null;
	return {
		id: t,
		title: n.trim() === "" ? t : n,
		state: r,
		role: M(e.role),
		rule: M(e.rule),
		blocked: M(e.blocked),
		problem: M(e.problem),
		alone: e.alone === !0,
		demand: j(e.demand),
		temperature: j(e.temperature),
		setpoint: j(e.setpoint),
		shortfall: j(e.shortfall),
		waiting_min: j(e.waiting_min)
	};
}
function He(e) {
	let t = A(e) ? e : {}, n = {};
	if (A(t.placeholders)) for (let [e, r] of Object.entries(t.placeholders)) (typeof r == "string" || typeof r == "number" && Number.isFinite(r)) && (n[e] = r);
	return {
		id: M(t.id) ?? "",
		key: M(t.key) ?? "",
		placeholders: n
	};
}
function Ue(e) {
	if (e === null) return null;
	if (!A(e)) throw new k("house");
	return {
		requests: j(e.requests),
		power_w: j(e.power_w)
	};
}
function We(e) {
	if (!A(e)) throw new k("limits");
	return {
		call_on: j(e.call_on),
		call_off: j(e.call_off),
		power_on_w: j(e.power_on_w),
		power_off_w: j(e.power_off_w),
		demand_on: j(e.demand_on),
		demand_off: j(e.demand_off),
		demand_rule: e.demand_rule !== !1,
		wait_on: j(e.wait_on),
		wait_min: j(e.wait_min),
		very_cold_on: j(e.very_cold_on),
		partial_on: j(e.partial_on)
	};
}
function Ge(e, t) {
	let n = N(e, t);
	if (!Array.isArray(n)) throw new k(t);
	return n;
}
function Ke(e, t) {
	let n = N(e, t);
	if (typeof n != "string") throw new k(t);
	return n;
}
function qe(e) {
	if (!A(e)) throw new k("answer");
	let t = N(e, "answer");
	if (typeof t != "string" || !ze.includes(t)) throw new k("answer");
	return {
		answer: t,
		reason: Ke(e, "reason"),
		control: Ke(e, "control"),
		unit: Ke(e, "unit"),
		zones: Ge(e, "zones").map(Ve),
		others: Ge(e, "others").filter((e) => typeof e == "string"),
		issues: Ge(e, "issues").map(He),
		house: Ue(N(e, "house")),
		limits: We(N(e, "limits"))
	};
}
// src/poll.ts
var Je = "vtherm_fine_grained_demand/dashboard", Ye = 3e4, Xe = ["not_running", "unknown_command"];
function Ze(e, t = 0) {
	if (typeof e == "string" || typeof e == "number") return e;
	if (typeof e != "object" || !e) return;
	let n = e.error;
	if (n != null && t < 3) {
		let e = Ze(n, t + 1);
		if (e !== void 0) return e;
	}
	let r = e.code;
	return typeof r == "string" || typeof r == "number" ? r : void 0;
}
var Qe = class {
	constructor(e, t) {
		this.host = e, this.onGood = t, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.onVisibility = () => {
			globalThis.document?.visibilityState === "visible" && this.expire();
		}, this.failing = !1, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.tick(), Ye)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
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
				view: qe(await e.callWS({ type: Je }))
			};
		} catch (e) {
			if (!this.connected || t < this.applied) return;
			this.applied = t, this.failing = !0;
			let n = Ze(e);
			if (typeof n == "string" && Xe.includes(n)) this.last = void 0, this.goodAt = void 0, this.show({ kind: "not_running" });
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
}, $e = {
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
}, et = {
	vt_missing: {
		title: "Versatile Thermostat not found",
		description: "The plugin works with Versatile Thermostat's zones and central boiler, and Versatile Thermostat is not loaded. Install or enable version {required} or newer; the plugin waits for it."
	},
	vt_unsupported: {
		title: "Versatile Thermostat does not let the plugin read its zones",
		description: "The plugin needs Versatile Thermostat {required} or newer; you have {version}. This one does not accept the plugin's link to its thermostats, so no zone can be read and Versatile Thermostat's own thresholds decide. Update Versatile Thermostat and restart Home Assistant. If yours is already {required} or newer, it refused the plugin: see the log."
	},
	control_unsupported: {
		title: "Versatile Thermostat does not follow the plugin",
		description: "The plugin needs Versatile Thermostat {required} or newer; you have {version}. An older one cannot ask the plugin about the boiler, so Versatile Thermostat's own thresholds decide. Update Versatile Thermostat and restart Home Assistant: the plugin then decides about the boiler at once. If yours is already {required} or newer, it refused the plugin: see the log."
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
}, tt = {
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
}, nt = {
	vt_missing: {
		title: "Nie znaleziono Versatile Thermostat",
		description: "Wtyczka pracuje ze strefami i kotłem centralnym Versatile Thermostat, a Versatile Thermostat nie jest załadowany. Zainstaluj lub włącz wersję {required} lub nowszą; wtyczka na niego czeka."
	},
	vt_unsupported: {
		title: "Versatile Thermostat nie pozwala wtyczce odczytać swoich stref",
		description: "Wtyczka potrzebuje Versatile Thermostat {required} lub nowszego; masz {version}. Ta wersja nie przyjmuje połączenia wtyczki z jego termostatami, więc żadnej strefy nie da się odczytać i decydują własne progi Versatile Thermostat. Zaktualizuj Versatile Thermostat i uruchom ponownie Home Assistant. Jeśli masz już {required} lub nowszy, odrzucił on wtyczkę: zobacz dziennik."
	},
	control_unsupported: {
		title: "Versatile Thermostat nie słucha wtyczki",
		description: "Wtyczka potrzebuje Versatile Thermostat {required} lub nowszego; masz {version}. Starszy nie umie zapytać wtyczki o kocioł, więc decydują własne progi Versatile Thermostat. Zaktualizuj Versatile Thermostat i uruchom ponownie Home Assistant: wtyczka od razu zacznie decydować o kotle. Jeśli masz już {required} lub nowszy, odrzucił on wtyczkę: zobacz dziennik."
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
}, rt = /*#__PURE__*/ JSON.parse("{\"loading\":\"Loading…\",\"not_running\":\"The plugin is not running\",\"unreadable\":\"Cannot be read now; trying again\",\"rule_unknown\":\"A rule this page does not know\",\"problem_unknown\":\"A problem this page does not know\",\"repair_unknown\":\"A problem is reported; see Repairs\",\"house\":{\"title\":\"Fine-Grained Demand: what the zones ask\",\"head\":{\"heat\":\"Heat needed\",\"no_heat\":\"No heat needed\",\"not_called\":\"The boiler is not called\",\"defer\":\"No answer now\"},\"why\":{\"requests\":\"Zones ask for heat\",\"held\":\"Zones still ask for some heat\",\"power\":\"The open zones together take enough heat\",\"no_requests\":\"No zone asks for heat\",\"all_off\":\"All zones are off\",\"too_little\":\"What the zones ask for is too little to start the boiler\",\"none_readable_asks\":\"No zone that can be read asks for heat\",\"no_opening\":\"Zones ask, but none that may call the boiler is open, or not long enough yet\",\"too_weak\":\"Zones ask, but too weakly to call the boiler\",\"only_joining\":\"Only zones that may not call the boiler alone now ask\",\"opening_unknown\":\"Zones ask, but it is not known whether they are open\",\"no_zone_data\":\"No zone can be read\",\"no_zone\":\"No zone to ask. Tick the zones that heat from the boiler in Versatile Thermostat\",\"last_failed\":\"The last answer; the newest check failed\",\"last_blind\":\"The last answer; Versatile Thermostat cannot be read now\",\"defer_failed\":\"The check failed\",\"defer_blind\":\"Versatile Thermostat cannot be read\",\"defer_bad_params\":\"The settings cannot be used\",\"defer_no_clock\":\"The clock cannot be used\",\"defer_other\":\"The plugin waits until it can judge again\",\"unknown\":\"The reason is not known to this page\"},\"control\":{\"active\":\"Versatile Thermostat follows this plugin. Its own counts and thresholds are only the backup\",\"waiting\":\"Versatile Thermostat is not asking this plugin now\",\"unsupported\":\"This answer is not used: Versatile Thermostat's thresholds decide. Update Versatile Thermostat, or see Repairs\",\"taken\":\"This answer is not used: another plugin decides\",\"not_configured\":\"This answer is not used: the central boiler is not set up in Versatile Thermostat\",\"unknown\":\"This page does not know how Versatile Thermostat treats this answer\"},\"boiler\":{\"on\":\"The boiler is on\",\"off\":\"The boiler is off\",\"unknown\":\"The boiler's state is not known\",\"not_ready\":\"Versatile Thermostat says the boiler is not ready\",\"starts_in\":\"Starts in up to {n} s\"},\"limits\":{\"requests\":\"Zones' votes: {requests}. The boiler starts from {call_on} and heats while there are more than {call_off}\",\"power\":\"Power asked: {power} W. The boiler starts at {on} W and stops below {off} W\",\"weights\":\"A cold zone has one vote, a slightly cold one half\"},\"vt_limits\":{\"head\":\"Versatile Thermostat's own thresholds decide now\",\"devices\":\"active devices {count}, threshold {n}\",\"power\":\"power {p}, threshold {m}\"},\"vt_callers\":{\"heating\":\"Heating now: {names}\",\"none\":\"No thermostat is heating now\"},\"zones\":{\"counted\":\"Zones that count: {n} of {m}\",\"closed\":\"Not counted, because closed\",\"opening\":\"Not counted yet, because their valve has just opened\",\"opening_unknown\":\"Not counted, because it is not known whether they are open\",\"joining\":\"Ask, but may not call the boiler alone now\",\"unreadable\":\"Cannot be read\",\"not_checked\":\"Zones not checked now\"},\"more\":\"More on the page “Overview”\"},\"zone\":{\"title\":\"Fine-Grained Demand: does this zone ask for heat?\",\"failed\":\"Not known now: the last check failed\",\"unknown\":\"Not known now\",\"off\":\"No: the zone is off\",\"window_open\":\"No: its window is open\",\"skipped\":\"No: the zone is off or its window is open\",\"closed_asks\":\"It asks, but does not count: it is closed\",\"unknown_asks\":\"It asks, but does not count: it is not known whether it is open\",\"opening_asks\":\"Asks, its valve has just opened: counts after a short delay\",\"role_unknown\":\"This page does not know how this zone counts\",\"joins\":\"Asks, but may not call the boiler alone now: counts once an open zone that may call asks too\",\"joins_none\":\"Does not ask; may not call the boiler alone now\",\"closed_power\":\"It would count by the power of its heating, but it is closed\",\"unknown_power\":\"It would count by the power of its heating, but it is not known whether it is open\",\"full\":\"Yes, it asks for heat\",\"partial_heat\":\"Partly: it helps keep the heat on\",\"partial_other\":\"Partly: its request alone is usually not enough\",\"power_only\":\"It does not ask, but the power of its heating counts\",\"waiting\":\"Not yet: cooler than its setpoint for {n} min\",\"not_enough\":\"Not enough to ask\",\"not_enough_both\":\"Not enough to ask: close to its setpoint, and its demand is not high\",\"not_enough_close\":\"Not enough to ask: close to its setpoint\",\"not_enough_demand\":\"Not enough to ask: its demand is not high\",\"others\":\"No: Versatile Thermostat's central boiler does not count this thermostat. Tick it there if it heats from the boiler\",\"neither\":\"Not known yet\",\"cooler\":\"Cooler than its setpoint for {n} min\",\"double\":\"This zone counts double\",\"note\":\"The plugin does not decide about the boiler now; see the Overview\",\"demand\":\"Demand: {demand} (asks from {demand_on}, until below {demand_off})\",\"demand_no_rule\":\"Demand: {demand} (the plugin does not react to it now: switched off in the settings)\",\"below\":\"{lack} below its setpoint (asks from {wait_on} after {wait_min} min, from {very_cold_on} without waiting; helps from {partial_on})\",\"below_no_partial\":\"{lack} below its setpoint (asks from {wait_on} after {wait_min} min, from {very_cold_on} without waiting)\",\"at_setpoint\":\"At its setpoint (asks from {wait_on} after {wait_min} min, from {very_cold_on} without waiting; helps from {partial_on})\",\"at_setpoint_no_partial\":\"At its setpoint (asks from {wait_on} after {wait_min} min, from {very_cold_on} without waiting)\"},\"tile\":{\"title\":\"Zones\",\"none\":\"No Versatile Thermostat thermostat found\",\"thermostats\":{\"one\":\"{count} thermostat\",\"few\":\"{count} thermostats\",\"many\":\"{count} thermostats\",\"other\":\"{count} thermostats\"},\"head\":\"{total}, heating: {heating}\",\"state\":{\"full\":\"Full vote\",\"half\":\"Half vote\",\"none\":\"No vote\",\"unknown\":\"Not known\",\"heating\":\"Heating\",\"idle\":\"Not heating\",\"off\":\"Off\",\"unavailable\":\"Unavailable\"},\"count_item\":\"{label}: {n}\",\"bar\":\"Thermostats by state: {parts}\",\"total\":\"Together {requests} votes, the boiler starts from {call_on}\",\"not_running\":\"The plugin is not running, Versatile Thermostat decides. The counts are from Home Assistant\",\"unreadable\":\"The plugin's answer cannot be read now; the counts are from Home Assistant\",\"defer\":\"The plugin gives no answer now, Versatile Thermostat decides. The counts are from Home Assistant\",\"not_used\":\"The boiler does not use these votes now; the plugin's other tile says why\",\"alerts\":\"Alerts\",\"alert_open\":\"Open this thermostat\",\"alert\":{\"safety_detected\":\"safety mode\",\"heating_failure\":\"heating failure\",\"cooling_failure\":\"cooling failure\",\"underlying_unavailable\":\"equipment unavailable\",\"overpowering_detected\":\"too much power drawn\",\"not_ready\":\"thermostat not ready\",\"inhibition\":\"control withdrawn by a plugin\"}},\"zones\":{\"note\":{\"waiting\":\"Versatile Thermostat has not asked the plugin yet, so these votes do not decide\"}},\"tab\":{\"title\":\"Fine-Grained Demand\",\"overview\":\"Overview\",\"settings\":\"Settings\"},\"overview\":{\"now\":\"Now\",\"votes\":\"Votes of the zones\",\"day\":\"The last hours\",\"zones\":\"Zones\",\"repairs\":\"Problems the plugin reports\",\"no_zones\":\"No zone to show\",\"gauge\":{\"start\":\"the boiler starts from {n}\",\"start_unknown\":\"the start limit is not known\",\"aria\":\"Votes: {votes}. The boiler starts from {start}.\",\"aria_unknown\":\"The votes are not known now.\",\"aria_unused\":\"Votes: {votes}. {why}\",\"none\":\"No votes to show now.\"},\"zone\":{\"asks\":\"Asks for heat?\",\"temperature\":\"Temperature\",\"setpoint\":\"set to {setpoint}\",\"missing\":\"{lack} missing\",\"reached\":\"nothing missing\",\"unknown\":\"not known\"}},\"chart\":{\"empty\":\"The chart fills with time: nothing has been recorded yet.\",\"unreadable\":\"The record of the last 24 hours cannot be read now; trying again.\",\"no_record\":\"No record to show.\",\"failed\":\"The record could not be refreshed; this is how it was at {time}.\",\"now\":\"now\",\"hint\":\"Tap the chart to read a moment in words, or focus it and use the arrow keys.\",\"range\":\"Hours to show\",\"since\":\"The record begins: {time}.\",\"slider\":\"Chart of the last hours\",\"votes_title\":\"Votes and the boiler's start limit\",\"votes_aria\":\"Votes over the last hours, with the start limit as it was then. The rows below say what each zone and the boiler's call did.\",\"votes_aria_compact\":\"Votes over the last hours, with the start limit as it was then.\",\"limit_label\":\"the boiler starts from {n}\",\"zones_title\":\"Requests of the zones\",\"call_row\":\"Boiler call (the plugin's call, not the flame)\",\"power_title\":\"Power the zones ask for\",\"power_aria\":\"Power over the last hours. The boiler starts at {on} W and stops below {off} W.\",\"power_on\":\"Starts at {n} W\",\"power_off\":\"Stops below {n} W\",\"legend\":{\"title\":\"Legend\",\"votes\":\"Votes\",\"limit_on\":\"The boiler starts from (the limit as it was then)\",\"limit_off\":\"The boiler heats while there are more (the limit as it was then)\",\"full\":\"Has a vote\",\"half\":\"Half a vote\",\"uncounted\":\"Asks, but does not count\",\"none\":\"Does not ask\",\"nodata\":\"No data\",\"vt\":\"Versatile Thermostat or another plugin decided\"},\"state\":{\"none\":\"does not ask\",\"half\":\"half a vote\",\"half_uncounted\":\"asks for half a vote, does not count\",\"full\":\"has a vote\",\"full_uncounted\":\"asks, does not count\",\"unknown\":\"no data\",\"nodata\":\"no data\"},\"call\":{\"heat\":\"the plugin calls the boiler\",\"idle\":\"the plugin does not call the boiler\",\"vt\":\"Versatile Thermostat or another plugin decided\",\"nodata\":\"no data\"},\"duration\":{\"less\":\"under a minute\",\"minutes\":\"{m} min\",\"hours\":\"{h} h\",\"both\":\"{h} h {m} min\"},\"readout\":{\"title\":\"The chosen moment: {time}\",\"note\":\"In brackets: from when to when it was so.\",\"votes_label\":\"Votes\",\"votes\":\"{votes}; the boiler starts from {on} and heats while there are more than {off} ({range})\",\"zone\":\"{state} ({range})\",\"call_label\":\"Boiler call\",\"call\":\"{state} ({range})\",\"power_label\":\"Power\",\"power\":\"{power} W ({range})\",\"unknown\":\"no data ({range})\"}},\"cards\":{\"boiler\":{\"title\":\"Fine-Grained Demand: boiler\",\"description\":\"Whether the plugin asks for heat and why, the votes of the zones and which zones count.\"},\"chart\":{\"title\":\"Fine-Grained Demand: chart\",\"description\":\"The votes, each zone and the call to the boiler over the last hour, 6 hours or day.\"},\"zones\":{\"title\":\"Fine-Grained Demand: zones\",\"description\":\"Each zone with the reason it gives, its temperature and its setpoint.\",\"none_on\":\"No zone is on\"},\"form\":{\"title\":\"Title\",\"title_help\":\"Leave it empty to use the card's own title.\",\"hours\":\"Hours shown when the card opens\",\"hide_off\":\"Hide zones that are off\"},\"error\":{\"config\":\"The card's settings cannot be used.\",\"title\":\"The title must be text.\",\"hours\":\"Hours must be 1, 6 or 24.\",\"hide_off\":\"“Hide zones that are off” must be on or off.\"}},\"settings\":{\"advanced\":\"Show advanced settings\",\"unauthorized\":\"Only administrators can change these settings.\",\"unreadable\":\"The settings cannot be read now.\",\"retry\":\"Try again\",\"save\":\"Save\",\"saving\":\"Saving…\",\"undo\":\"Undo\",\"unsaved\":\"Unsaved changes are lost when you leave this page.\",\"saved\":\"Saved.\",\"page_refused\":\"Nothing was saved. Fix the marked settings and save again.\",\"page_error\":\"Nothing was saved: this page could not be saved. Try again.\",\"save_failed\":\"The settings could not be saved. Nothing was marked as saved; try again.\",\"reread_failed\":\"The settings could not be read again. What you see is as it was.\",\"not_a_number\":\"This is not a number. Write digits, with a comma or a point for the decimals.\",\"ambiguous\":\"Write this without a thousands mark: 1500, or 1.5\",\"empty\":\"Enter a value.\",\"optional\":\"optional\",\"read_only\":\"This setting cannot be changed here. Change it in the plugin's options in Home Assistant.\",\"empty_value\":\"empty\",\"on\":\"on\",\"off\":\"off\",\"changed\":\"The settings were changed elsewhere in the meantime. Nothing was saved. They have been read again, so enter your changes again.\",\"bad_page\":\"This page of settings is no longer offered. The settings have been read again.\",\"lost\":\"What you had typed and not saved:\",\"lost_item\":\"{page}: {name}: {value}\",\"hidden\":\"Values you typed in settings that are hidden now are kept until you leave this page. They are saved only if you show the advanced settings again and save:\",\"restore_title\":\"Undo your changes in the advanced settings?\",\"restore_text\":\"Saving this page now sets the advanced settings back to their defaults. It cannot be undone.\",\"restore_confirm\":\"Restore defaults\",\"restore_cancel\":\"Do not restore\"}}"), it = /*#__PURE__*/ JSON.parse("{\"loading\":\"Ładowanie…\",\"not_running\":\"Wtyczka nie działa\",\"unreadable\":\"Nie da się teraz odczytać; próbuję dalej\",\"rule_unknown\":\"Reguła, której ta strona nie zna\",\"problem_unknown\":\"Problem, którego ta strona nie zna\",\"repair_unknown\":\"Zgłoszono problem; zajrzyj do Napraw\",\"house\":{\"title\":\"Fine-Grained Demand: o co proszą strefy\",\"head\":{\"heat\":\"Ciepło potrzebne\",\"no_heat\":\"Ciepło niepotrzebne\",\"not_called\":\"Kocioł nie jest wzywany\",\"defer\":\"Teraz brak odpowiedzi\"},\"why\":{\"requests\":\"Strefy proszą o ciepło\",\"held\":\"Strefy wciąż trochę proszą o ciepło\",\"power\":\"Otwarte strefy razem odbiorą dość ciepła\",\"no_requests\":\"Żadna strefa nie prosi o ciepło\",\"all_off\":\"Wszystkie strefy są wyłączone\",\"too_little\":\"To, o co proszą strefy, to za mało, by uruchomić kocioł\",\"none_readable_asks\":\"Żadna ze stref, które da się odczytać, nie prosi o ciepło\",\"no_opening\":\"Strefy proszą o ciepło, ale żadna, która może wzywać kocioł, nie jest otwarta albo jest otwarta zbyt krótko\",\"too_weak\":\"Strefy proszą o ciepło, ale za słabo, by wezwać kocioł\",\"only_joining\":\"Proszą tylko strefy, które teraz nie mogą same wzywać kotła\",\"opening_unknown\":\"Strefy proszą o ciepło, ale nie wiadomo, czy są otwarte\",\"no_zone_data\":\"Żadnej strefy nie da się odczytać\",\"no_zone\":\"Nie ma stref, które mogłyby prosić. Zaznacz w Versatile Thermostat strefy ogrzewane z kotła\",\"last_failed\":\"To ostatnia odpowiedź; najnowsze sprawdzenie się nie udało\",\"last_blind\":\"To ostatnia odpowiedź; nie da się teraz odczytać Versatile Thermostat\",\"defer_failed\":\"Sprawdzenie się nie udało\",\"defer_blind\":\"Nie da się odczytać Versatile Thermostat\",\"defer_bad_params\":\"Ustawień nie da się użyć\",\"defer_no_clock\":\"Zegara nie da się użyć\",\"defer_other\":\"Wtyczka czeka, aż znowu będzie mogła ocenić\",\"unknown\":\"Ta strona nie zna powodu\"},\"control\":{\"active\":\"Versatile Thermostat słucha tej wtyczki. Jego własne liczniki i progi to tylko zapas\",\"waiting\":\"Versatile Thermostat nie pyta teraz tej wtyczki\",\"unsupported\":\"Ta odpowiedź nie jest używana: decydują progi Versatile Thermostat. Zaktualizuj Versatile Thermostat albo zajrzyj do Napraw\",\"taken\":\"Ta odpowiedź nie jest używana: decyduje inna wtyczka\",\"not_configured\":\"Ta odpowiedź nie jest używana: w Versatile Thermostat nie ustawiono kotła centralnego\",\"unknown\":\"Ta strona nie wie, jak Versatile Thermostat traktuje tę odpowiedź\"},\"boiler\":{\"on\":\"Kocioł jest włączony\",\"off\":\"Kocioł jest wyłączony\",\"unknown\":\"Stan kotła nieznany\",\"not_ready\":\"Versatile Thermostat zgłasza, że kocioł nie jest gotowy\",\"starts_in\":\"Ruszy najdalej za {n} s\"},\"limits\":{\"requests\":\"Głosy stref: {requests}. Kocioł rusza od {call_on} i grzeje, póki jest ich więcej niż {call_off}\",\"power\":\"Żądana moc: {power} W. Kocioł rusza od {on} W, a staje poniżej {off} W\",\"weights\":\"Zimna strefa ma jeden głos, trochę zimna pół\"},\"vt_limits\":{\"head\":\"Teraz decydują progi Versatile Thermostat\",\"devices\":\"aktywne urządzenia {count}, próg {n}\",\"power\":\"moc {p}, próg {m}\"},\"vt_callers\":{\"heating\":\"Teraz grzeją: {names}\",\"none\":\"Teraz nie grzeje żaden termostat\"},\"zones\":{\"counted\":\"Strefy, które się liczą: {n} z {m}\",\"closed\":\"Nie liczą się, bo są zamknięte\",\"opening\":\"Jeszcze nie liczą się, bo zawór dopiero się otworzył\",\"opening_unknown\":\"Nie liczą się, bo nie wiadomo, czy są otwarte\",\"joining\":\"Proszą, ale teraz nie mogą same wzywać kotła\",\"unreadable\":\"Nie da się odczytać\",\"not_checked\":\"Strefy teraz niesprawdzone\"},\"more\":\"Więcej na stronie „Podgląd”\"},\"zone\":{\"title\":\"Fine-Grained Demand: czy ta strefa prosi o ciepło?\",\"failed\":\"Teraz nie wiadomo: ostatnie sprawdzenie się nie udało\",\"unknown\":\"Teraz nie wiadomo\",\"off\":\"Nie: strefa jest wyłączona\",\"window_open\":\"Nie: okno jest otwarte\",\"skipped\":\"Nie: strefa jest wyłączona albo okno jest otwarte\",\"closed_asks\":\"Prosi, ale się nie liczy: jest zamknięta\",\"unknown_asks\":\"Prosi, ale się nie liczy: nie wiadomo, czy jest otwarta\",\"opening_asks\":\"Prosi o ciepło, zawór dopiero się otworzył: policzy się po krótkiej chwili\",\"role_unknown\":\"Ta strona nie wie, jak liczy się ta strefa\",\"joins\":\"Prosi o ciepło, ale teraz nie może sama wzywać kotła: policzy się, gdy poprosi też otwarta strefa, która może\",\"joins_none\":\"Nie prosi; teraz nie może sama wzywać kotła\",\"closed_power\":\"Liczyłaby się moc jej ogrzewania, ale jest zamknięta\",\"unknown_power\":\"Liczyłaby się moc jej ogrzewania, ale nie wiadomo, czy jest otwarta\",\"full\":\"Tak, prosi o ciepło\",\"partial_heat\":\"Częściowo: pomaga utrzymać grzanie\",\"partial_other\":\"Częściowo: sama jej prośba zwykle nie wystarcza\",\"power_only\":\"Nie prosi, ale liczy się moc jej ogrzewania\",\"waiting\":\"Jeszcze nie: od {n} min chłodniejsza, niż ustawiono\",\"not_enough\":\"Za mało, by prosić\",\"not_enough_both\":\"Za mało, by prosić: blisko temperatury zadanej, a zapotrzebowanie nie jest duże\",\"not_enough_close\":\"Za mało, by prosić: blisko temperatury zadanej\",\"not_enough_demand\":\"Za mało, by prosić: zapotrzebowanie nie jest duże\",\"others\":\"Nie: kocioł centralny w Versatile Thermostat nie liczy tego termostatu. Zaznacz go tam, jeśli grzeje z kotła\",\"neither\":\"Jeszcze nie wiadomo\",\"cooler\":\"Od {n} min chłodniejsza, niż ustawiono\",\"double\":\"Ta strefa liczy się podwójnie\",\"note\":\"Wtyczka nie decyduje teraz o kotle; zobacz stronę Przegląd\",\"demand\":\"Zapotrzebowanie: {demand} (prosi od {demand_on}, przestaje poniżej {demand_off})\",\"demand_no_rule\":\"Zapotrzebowanie: {demand} (wtyczka na nie teraz nie reaguje: wyłączone w ustawieniach)\",\"below\":\"{lack} poniżej temperatury zadanej (prosi od {wait_on} po {wait_min} min, od {very_cold_on} bez czekania; pomaga od {partial_on})\",\"below_no_partial\":\"{lack} poniżej temperatury zadanej (prosi od {wait_on} po {wait_min} min, od {very_cold_on} bez czekania)\",\"at_setpoint\":\"Ma tyle, ile ustawiono (prosi od {wait_on} po {wait_min} min, od {very_cold_on} bez czekania; pomaga od {partial_on})\",\"at_setpoint_no_partial\":\"Ma tyle, ile ustawiono (prosi od {wait_on} po {wait_min} min, od {very_cold_on} bez czekania)\"},\"tile\":{\"title\":\"Strefy\",\"none\":\"Nie znaleziono termostatów Versatile Thermostat\",\"thermostats\":{\"one\":\"{count} termostat\",\"few\":\"{count} termostaty\",\"many\":\"{count} termostatów\",\"other\":\"{count} termostatu\"},\"head\":\"{total}, grzeją: {heating}\",\"state\":{\"full\":\"Cały głos\",\"half\":\"Pół głosu\",\"none\":\"Bez głosu\",\"unknown\":\"Nie wiadomo\",\"heating\":\"Grzeją\",\"idle\":\"Nie grzeją\",\"off\":\"Wyłączone\",\"unavailable\":\"Niedostępne\"},\"count_item\":\"{label}: {n}\",\"bar\":\"Termostaty według stanu: {parts}\",\"total\":\"Razem głosów: {requests}, kocioł rusza od {call_on}\",\"not_running\":\"Wtyczka nie działa, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta\",\"unreadable\":\"Nie da się teraz odczytać odpowiedzi wtyczki; liczby pochodzą z Home Assistanta\",\"defer\":\"Wtyczka nie daje teraz odpowiedzi, decyduje Versatile Thermostat. Liczby pochodzą z Home Assistanta\",\"not_used\":\"Kocioł nie używa teraz tych głosów; powód podaje drugi kafelek wtyczki\",\"alerts\":\"Alerty\",\"alert_open\":\"Otwórz ten termostat\",\"alert\":{\"safety_detected\":\"tryb bezpieczny\",\"heating_failure\":\"awaria grzania\",\"cooling_failure\":\"awaria chłodzenia\",\"underlying_unavailable\":\"niedostępne urządzenie\",\"overpowering_detected\":\"za duży pobór mocy\",\"not_ready\":\"termostat niegotowy\",\"inhibition\":\"wtyczka wstrzymała sterowanie\"}},\"zones\":{\"note\":{\"waiting\":\"Versatile Thermostat jeszcze nie zapytał wtyczki, więc te głosy nie decydują\"}},\"tab\":{\"title\":\"Fine-Grained Demand\",\"overview\":\"Podgląd\",\"settings\":\"Ustawienia\"},\"overview\":{\"now\":\"Teraz\",\"votes\":\"Głosy stref\",\"day\":\"Ostatnie godziny\",\"zones\":\"Strefy\",\"repairs\":\"Problemy zgłoszone przez wtyczkę\",\"no_zones\":\"Brak stref do pokazania\",\"gauge\":{\"start\":\"kocioł rusza od {n}\",\"start_unknown\":\"nie znamy progu startu\",\"aria\":\"Głosy: {votes}. Kocioł rusza od {start}.\",\"aria_unknown\":\"Głosów teraz nie znamy.\",\"aria_unused\":\"Głosy: {votes}. {why}\",\"none\":\"Teraz nie ma głosów do pokazania.\"},\"zone\":{\"asks\":\"Prosi o ciepło?\",\"temperature\":\"Temperatura\",\"setpoint\":\"nastawa {setpoint}\",\"missing\":\"brakuje {lack}\",\"reached\":\"niczego nie brakuje\",\"unknown\":\"nie wiadomo\"}},\"chart\":{\"empty\":\"Wykres wypełni się z czasem: nic jeszcze nie zapisano.\",\"unreadable\":\"Nie da się teraz odczytać zapisu z ostatnich 24 godzin; próbuję dalej.\",\"no_record\":\"Brak zapisu do pokazania.\",\"failed\":\"Nie udało się odświeżyć zapisu; to stan z {time}.\",\"now\":\"teraz\",\"hint\":\"Dotknij wykresu, żeby przeczytać wybraną chwilę, albo wejdź w niego i użyj strzałek.\",\"range\":\"Ile godzin pokazać\",\"since\":\"Początek zapisu: {time}.\",\"slider\":\"Wykres ostatnich godzin\",\"votes_title\":\"Głosy i próg startu kotła\",\"votes_aria\":\"Głosy w ostatnich godzinach z progiem startu takim, jaki był wtedy. Wiersze niżej mówią, co robiła każda strefa i wezwanie kotła.\",\"votes_aria_compact\":\"Głosy w ostatnich godzinach z progiem startu takim, jaki był wtedy.\",\"limit_label\":\"kocioł rusza od {n}\",\"zones_title\":\"Prośby stref\",\"call_row\":\"Wezwanie kotła (wezwanie wtyczki, nie płomień)\",\"power_title\":\"Moc, o którą proszą strefy\",\"power_aria\":\"Moc w ostatnich godzinach. Kocioł rusza od {on} W i staje poniżej {off} W.\",\"power_on\":\"Rusza od {n} W\",\"power_off\":\"Staje poniżej {n} W\",\"legend\":{\"title\":\"Legenda\",\"votes\":\"Głosy\",\"limit_on\":\"Kocioł rusza od (taki próg był wtedy)\",\"limit_off\":\"Kocioł grzeje, dopóki jest więcej (taki próg był wtedy)\",\"full\":\"Ma głos\",\"half\":\"Pół głosu\",\"uncounted\":\"Prosi, ale się nie liczy\",\"none\":\"Nie prosi\",\"nodata\":\"Brak danych\",\"vt\":\"Decydował Versatile Thermostat lub inna wtyczka\"},\"state\":{\"none\":\"nie prosi\",\"half\":\"pół głosu\",\"half_uncounted\":\"prosi o pół głosu, ale się nie liczy\",\"full\":\"ma głos\",\"full_uncounted\":\"prosi, ale się nie liczy\",\"unknown\":\"brak danych\",\"nodata\":\"brak danych\"},\"call\":{\"heat\":\"wtyczka wzywa kocioł\",\"idle\":\"wtyczka nie wzywa kotła\",\"vt\":\"decydował Versatile Thermostat lub inna wtyczka\",\"nodata\":\"brak danych\"},\"duration\":{\"less\":\"mniej niż minutę\",\"minutes\":\"{m} min\",\"hours\":\"{h} godz.\",\"both\":\"{h} godz. {m} min\"},\"readout\":{\"title\":\"Wybrana chwila: {time}\",\"note\":\"W nawiasie: od kiedy do kiedy tak było.\",\"votes_label\":\"Głosy\",\"votes\":\"{votes}; kocioł rusza od {on} i grzeje, dopóki jest więcej niż {off} ({range})\",\"zone\":\"{state} ({range})\",\"call_label\":\"Wezwanie kotła\",\"call\":\"{state} ({range})\",\"power_label\":\"Moc\",\"power\":\"{power} W ({range})\",\"unknown\":\"brak danych ({range})\"}},\"cards\":{\"boiler\":{\"title\":\"Fine-Grained Demand: kocioł\",\"description\":\"Czy wtyczka prosi o ciepło i dlaczego, głosy stref i to, które strefy się liczą.\"},\"chart\":{\"title\":\"Fine-Grained Demand: wykres\",\"description\":\"Głosy, każda strefa i wezwanie kotła z ostatniej godziny, 6 godzin lub doby.\"},\"zones\":{\"title\":\"Fine-Grained Demand: strefy\",\"description\":\"Każda strefa: czy i dlaczego prosi o ciepło, jej temperatura i temperatura zadana.\",\"none_on\":\"Żadna strefa nie jest włączona\"},\"form\":{\"title\":\"Tytuł\",\"title_help\":\"Zostaw puste, a karta będzie miała swój zwykły tytuł.\",\"hours\":\"Ile ostatnich godzin pokazać po otwarciu\",\"hide_off\":\"Ukryj wyłączone strefy\"},\"error\":{\"config\":\"Nie da się użyć ustawień karty.\",\"title\":\"Tytuł musi być tekstem.\",\"hours\":\"Liczba godzin musi wynosić 1, 6 albo 24.\",\"hide_off\":\"„Ukryj wyłączone strefy” musi być włączone albo wyłączone.\"}},\"settings\":{\"advanced\":\"Pokaż ustawienia zaawansowane\",\"unauthorized\":\"Ustawienia mogą zmieniać tylko administratorzy.\",\"unreadable\":\"Nie da się teraz odczytać ustawień.\",\"retry\":\"Spróbuj jeszcze raz\",\"save\":\"Zapisz\",\"saving\":\"Zapisuję…\",\"undo\":\"Cofnij\",\"unsaved\":\"Niezapisane zmiany przepadną po wyjściu ze strony.\",\"saved\":\"Zapisano.\",\"page_refused\":\"Nic nie zapisano. Popraw zaznaczone ustawienia i zapisz jeszcze raz.\",\"page_error\":\"Nic nie zapisano: tej strony nie dało się zapisać. Spróbuj jeszcze raz.\",\"save_failed\":\"Nie udało się zapisać ustawień. Nic nie jest oznaczone jako zapisane; spróbuj jeszcze raz.\",\"reread_failed\":\"Nie udało się odczytać ustawień jeszcze raz. Widzisz je tak, jak były.\",\"not_a_number\":\"To nie jest liczba. Wpisz cyfry, ułamek po przecinku lub kropce.\",\"ambiguous\":\"Wpisz bez znaku tysięcy: 1500 albo 1,5\",\"empty\":\"Wpisz wartość.\",\"optional\":\"opcjonalne\",\"read_only\":\"Tego ustawienia nie można tu zmienić. Zmienisz je w opcjach wtyczki w Home Assistant.\",\"empty_value\":\"puste\",\"on\":\"włączone\",\"off\":\"wyłączone\",\"changed\":\"Ustawienia zmieniono w międzyczasie w innym miejscu. Nic nie zapisano. Odczytano je jeszcze raz, więc wpisz swoje zmiany od nowa.\",\"bad_page\":\"Ta strona ustawień nie jest już dostępna. Ustawienia odczytano jeszcze raz.\",\"lost\":\"Wpisane, a niezapisane wartości:\",\"lost_item\":\"{page}: {name}: {value}\",\"hidden\":\"Wartości wpisane w ukrytych teraz ustawieniach zostają do wyjścia ze strony. Zapiszą się tylko, gdy znów pokażesz ustawienia zaawansowane i zapiszesz:\",\"restore_title\":\"Cofnąć zmiany w ustawieniach zaawansowanych?\",\"restore_text\":\"Zapis tej strony teraz przywróci ustawienia zaawansowane do domyślnych. Tego nie da się cofnąć.\",\"restore_confirm\":\"Przywróć domyślne\",\"restore_cancel\":\"Nie przywracaj\"}}");
// src/catalogs.ts
function at(e, t = "") {
	let n = {};
	for (let [r, i] of Object.entries(e)) typeof i == "string" ? n[`${t}${r}`] = i : Object.assign(n, at(i, `${t}${r}.`));
	return n;
}
var ot = at({
	entity: $e,
	issues: et,
	dashboard: rt
}), st = { pl: at({
	entity: tt,
	issues: nt,
	dashboard: it
}) };
function ct(e) {
	return e.trim().toLowerCase().replace(/_/g, "-");
}
function lt(e) {
	let t = ct(e), n = t.split("-")[0] ?? t;
	return [...new Set([
		t,
		n,
		"en"
	].filter((e) => e !== ""))];
}
var ut = new Map([["en", ot], ...Object.entries(st)]);
function dt(e, t, n = {}) {
	for (let r of lt(e)) {
		let e = ut.get(r)?.[t];
		if (e !== void 0) return e.replace(/\{(\w+)\}/g, (e, t) => {
			let r = n[t];
			return r === void 0 ? e : String(r);
		});
	}
	return t;
}
// src/shared.ts
var ft = () => "en", pt = dt;
function mt(e, t) {
	return t?.language || e || ft();
}
function P(e) {
	return (t, n) => pt(e, t, n);
}
function ht(e) {
	try {
		return Intl.getCanonicalLocales(e)[0] ?? "en";
	} catch (e) {
		if (e instanceof RangeError) return "en";
		throw e;
	}
}
function F(e, t, n, r = 0) {
	let i = new Intl.NumberFormat(ht(t), {
		numberingSystem: "latn",
		minimumFractionDigits: r,
		maximumFractionDigits: n,
		useGrouping: !1
	}).format(e);
	return /^-0([.,]0+)?$/.test(i) ? i.slice(1) : i;
}
// src/history.ts
var gt = "vtherm_fine_grained_demand/history", _t = 3e5, vt = 6e4, yt = [
	"none",
	"half",
	"half_uncounted",
	"full",
	"full_uncounted",
	"unknown"
];
function bt(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function xt(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function I(e) {
	let t = xt(e);
	return t === null || t < 0 ? null : t;
}
function L(e, t) {
	let n = xt(e);
	if (n === null) throw new k(t);
	return n;
}
function St(e, t) {
	let n = e[t];
	if (!Array.isArray(n)) throw new k(t);
	return n;
}
function Ct(e) {
	if (!bt(e) || typeof e.id != "string" || typeof e.title != "string") throw new k("zones");
	return {
		id: e.id,
		title: e.title.trim() === "" ? e.id : e.title
	};
}
function wt(e) {
	return e === "plugin" || e === "vt" ? e : "unknown";
}
function Tt(e, t) {
	if (!Array.isArray(e) || e.length < 7 || !Array.isArray(e[6])) throw new k("points");
	let n = [];
	for (let r of e[6]) {
		if (!Array.isArray(r) || r.length !== 2) throw new k("points");
		let [e, i] = r;
		if (typeof e != "number" || !Number.isInteger(e) || e < 0 || e >= t) throw new k("points");
		n.push({
			zone: e,
			mark: typeof i == "string" && yt.includes(i) ? i : "unknown"
		});
	}
	return {
		at: L(e[0], "points"),
		votes: I(e[1]),
		call: typeof e[2] == "boolean" ? e[2] : null,
		callOn: I(e[3]),
		callOff: I(e[4]),
		decidedBy: wt(e[5]),
		changes: n
	};
}
function Et(e) {
	if (e === null) return null;
	if (!bt(e) || !Array.isArray(e.points)) throw new k("power");
	return {
		onW: I(e.on_w),
		offW: I(e.off_w),
		points: e.points.map((e) => {
			if (!Array.isArray(e) || e.length < 2) throw new k("power");
			return {
				at: L(e[0], "power"),
				watts: I(e[1])
			};
		})
	};
}
function Dt(e) {
	if (!bt(e)) throw new k("answer");
	let t = L(e.from, "from"), n = L(e.to, "to");
	if (!(t < n)) throw new k("from");
	let r = St(e, "zones").map(Ct), i = St(e, "points").map((e) => Tt(e, r.length));
	for (let e = 1; e < i.length; e += 1) {
		let t = i[e - 1], n = i[e];
		if (t !== void 0 && n !== void 0 && n.at < t.at) throw new k("points");
	}
	let a = [];
	for (let t of St(e, "gaps")) {
		if (!Array.isArray(t) || t.length < 2) throw new k("gaps");
		let e = L(t[0], "gaps"), n = L(t[1], "gaps");
		e < n && a.push([e, n]);
	}
	if (!("power" in e)) throw new k("power");
	return {
		from: t,
		to: n,
		zones: r,
		points: i,
		power: Et(e.power),
		gaps: a
	};
}
var Ot = class {
	constructor(e, t) {
		this.host = e, this.retryMs = t, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.giveUps = /* @__PURE__ */ new Set(), this.onVisibility = () => {
			this.connected && globalThis.document?.visibilityState === "visible" && (this.goodAt !== void 0 && Date.now() - this.goodAt < 3e5 || (this.ask(), this.host.requestUpdate()));
		}, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.ask(), _t)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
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
				r = setTimeout(() => t({ code: "timeout" }), vt), this.giveUps.add(r);
			});
			n = Dt(await Promise.race([e.callWS({ type: gt }), t]));
		} catch (e) {
			if (!this.connected || t < this.applied) return;
			this.applied = t;
			let n = Ze(e);
			typeof n == "string" && Xe.includes(n) ? (this.goodAt = void 0, this.show({ kind: "not_running" })) : this.shown.kind === "view" ? this.show({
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
function kt(e, t, n) {
	let r = e.map(([e, r]) => [Math.max(e, t), Math.min(r, n)]).filter(([e, t]) => e < t).sort((e, t) => e[0] - t[0] || e[1] - t[1]), i = [];
	for (let e of r) {
		let t = i[i.length - 1];
		t !== void 0 && e[0] <= t[1] ? t[1] = Math.max(t[1], e[1]) : i.push([e[0], e[1]]);
	}
	return i;
}
function At(e) {
	let { from: t, to: n } = e, r = kt(e.gaps, t, n), i = /* @__PURE__ */ new Set([t, n]);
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
function R(e, t) {
	let n = [];
	for (let r of e) {
		let e = n[n.length - 1];
		e !== void 0 && t(e, r) ? e.to = r.to : n.push({ ...r });
	}
	return n;
}
function jt(e) {
	return e.decidedBy === "vt" ? "vt" : e.decidedBy === "unknown" || e.call === null ? "nodata" : e.call ? "heat" : "idle";
}
function Mt(e) {
	let t = At(e), n = [], r = e.zones.map(() => "unknown");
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
			kind: t === void 0 ? "nodata" : jt(t)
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
			spans: R(i, (e, t) => e.watts === t.watts)
		};
	}
	return {
		from: e.from,
		to: e.to,
		empty: e.points.length === 0,
		votes: R(i, (e, t) => e.gap === t.gap && e.votes === t.votes && e.callOn === t.callOn && e.callOff === t.callOff && e.decidedBy === t.decidedBy),
		zones: e.zones.map((e, t) => ({
			id: e.id,
			title: e.title,
			spans: R(o[t] ?? [], (e, t) => e.kind === t.kind)
		})),
		call: R(a, (e, t) => e.kind === t.kind),
		power: s
	};
}
var z = [
	1,
	6,
	24
], Nt = 900;
function Pt(e) {
	let t = [
		e.votes.find((e) => !e.gap && (e.votes !== null || e.decidedBy === "vt")),
		e.call.find((e) => e.kind !== "nodata"),
		...e.zones.map((e) => e.spans.find((e) => e.kind !== "nodata" && e.kind !== "unknown"))
	].flatMap((e) => e === void 0 ? [] : [e.from]);
	return t.length === 0 ? e.from : Math.min(...t);
}
function B(e, t) {
	return e.filter((e) => e.to > t).map((e) => e.from < t ? {
		...e,
		from: t
	} : e);
}
function Ft(e, t) {
	let n = Math.min(Math.max(e.to - t * 3600, Pt(e)), e.to - Nt), r = Math.max(e.from, n);
	return r === e.from ? e : {
		...e,
		from: r,
		votes: B(e.votes, r),
		zones: e.zones.map((e) => ({
			...e,
			spans: B(e.spans, r)
		})),
		call: B(e.call, r),
		power: e.power === null ? null : {
			...e.power,
			spans: B(e.power.spans, r)
		}
	};
}
function V(e, t) {
	if (e.length === 0) return;
	let n = 0, r = e.length - 1;
	for (; n < r;) {
		let i = n + r + 1 >> 1;
		(e[i]?.from ?? Infinity) <= t ? n = i : r = i - 1;
	}
	return e[n];
}
var It = {
	full: 7,
	full_uncounted: 6,
	half: 5,
	half_uncounted: 4,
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
function Ht(e, t, n) {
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
var Ut = /* @__PURE__ */ new Map();
function Wt(e, t, n) {
	let r = `${n}|${e}`, i = Ut.get(r);
	return i === void 0 && (i = new Intl.DateTimeFormat(ht(e), t), Ut.set(r, i)), i;
}
function H(e, t) {
	return Wt(t, {
		hour: "2-digit",
		minute: "2-digit"
	}, "clock").format(/* @__PURE__ */ new Date(e * 1e3));
}
function U(e, t, n) {
	return Gt(e, t, n) ? H(e, n) : Kt(e, n);
}
function Gt(e, t, n) {
	let r = Wt(n, {
		year: "numeric",
		month: "numeric",
		day: "numeric"
	}, "day");
	return r.format(/* @__PURE__ */ new Date(e * 1e3)) === r.format(/* @__PURE__ */ new Date(t * 1e3));
}
function Kt(e, t) {
	return `${Wt(t, { weekday: "short" }, "week").format(/* @__PURE__ */ new Date(e * 1e3))} ${H(e, t)}`;
}
var qt = [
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
function Jt(e, t, n) {
	return qt.find((r) => (t - e) / (r * 3600) <= n) ?? 6;
}
function Yt(e, t, n, r) {
	let i = [], a = /* @__PURE__ */ new Date(e * 1e3);
	if (a.setMinutes(0, 0, 0), n < 1) {
		let o = Math.round(n * 60) * 60, s = Math.floor((t - a.getTime() / 1e3) / o);
		for (let t = 0; t <= Math.min(s, 60); t += 1) {
			let n = a.getTime() / 1e3 + t * o;
			n >= e && i.push({
				at: n,
				label: H(n, r)
			});
		}
		return i;
	}
	for (let o = 0; o < 27 && a.getTime() / 1e3 <= t; o += 1) {
		let t = a.getTime() / 1e3;
		t >= e && a.getHours() % n === 0 && i.push({
			at: t,
			label: H(t, r)
		}), a.setHours(a.getHours() + 1);
	}
	return i;
}
function Xt(e, t, n) {
	let r = Math.round(e / 60);
	if (!(r >= 1)) return t("dashboard.chart.duration.less");
	let i = Math.floor(r / 60), a = r % 60, o = {
		h: F(i, n, 0),
		m: F(a, n, 0)
	};
	return t(i === 0 ? "dashboard.chart.duration.minutes" : a === 0 ? "dashboard.chart.duration.hours" : "dashboard.chart.duration.both", o);
}
function Zt(e, t, n, r) {
	let i = /* @__PURE__ */ new Map();
	for (let t of e) i.set(t.kind, (i.get(t.kind) ?? 0) + (t.to - t.from));
	return [...i.entries()].sort((e, t) => t[1] - e[1]).map(([e, i]) => `${t(e)}: ${Xt(i, n, r)}`).join("; ");
}
var Qt = [
	"none",
	"half",
	"half_uncounted",
	"full",
	"full_uncounted",
	"unknown",
	"nodata"
];
function $t(e, t) {
	return t(`dashboard.chart.state.${Qt.includes(e) ? e : "unknown"}`);
}
function en(e, t) {
	return t(`dashboard.chart.call.${e}`);
}
function tn(e, t, n, r) {
	return Gt(e, t, r) ? `${U(e, n, r)}–${H(t, r)}` : `${Kt(e, r)}–${Kt(t, r)}`;
}
function nn(e, t, n, r) {
	let i = Number.isFinite(t) ? Math.min(Math.max(t, e.from), e.to) : e.to, a = e.to, o = [], s = V(e.votes, i), c = n("dashboard.chart.readout.votes_label");
	if (s !== void 0) {
		let e = tn(s.from, s.to, a, r);
		s.gap || s.votes === null ? o.push({
			label: c,
			text: n("dashboard.chart.readout.unknown", { range: e })
		}) : o.push({
			label: c,
			text: n("dashboard.chart.readout.votes", {
				votes: F(s.votes, r, 2),
				on: s.callOn === null ? "—" : F(s.callOn, r, 2),
				off: s.callOff === null ? "—" : F(s.callOff, r, 2),
				range: e
			})
		}), !s.gap && s.decidedBy === "vt" && o.push({
			label: null,
			text: n("dashboard.chart.legend.vt")
		});
	}
	for (let t of e.zones) {
		let e = V(t.spans, i);
		e !== void 0 && o.push({
			label: t.title,
			text: n("dashboard.chart.readout.zone", {
				state: $t(e.kind, n),
				range: tn(e.from, e.to, a, r)
			})
		});
	}
	let l = V(e.call, i);
	if (l !== void 0 && o.push({
		label: n("dashboard.chart.readout.call_label"),
		text: n("dashboard.chart.readout.call", {
			state: en(l.kind, n),
			range: tn(l.from, l.to, a, r)
		})
	}), e.power !== null) {
		let t = V(e.power.spans, i);
		if (t !== void 0) {
			let e = tn(t.from, t.to, a, r);
			o.push({
				label: n("dashboard.chart.readout.power_label"),
				text: t.watts === null ? n("dashboard.chart.readout.unknown", { range: e }) : n("dashboard.chart.readout.power", {
					power: F(t.watts, r, 0),
					range: e
				})
			});
		}
	}
	return {
		time: U(i, a, r),
		lines: o
	};
}
function rn(e) {
	return [e.time, ...e.lines.map((e) => e.label === null ? e.text : `${e.label}: ${e.text}`)].join(". ");
}
// src/chart.ts
var an = "vtherm-fine-grained-demand-chart", W = 36, G = 12, on = 240, sn = 640, cn = 170, ln = 140, un = 110, dn = 84, fn = 36, pn = 3, mn = 18, hn = 1.5, gn = 90, _n = 480, vn = 170, yn = 22, bn = 7, xn = 8, Sn = 8, Cn = [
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
], wn = 0, K = (e) => Math.round(e * 10) / 10;
function Tn(e) {
	return C`<defs>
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
function En(e, t, n, r) {
	let i = "", a = !1;
	for (let o of e) {
		let e = t(o);
		e === null ? a = !1 : (i += a ? `V${K(r(e))}H${K(n(o.to))}` : `M${K(n(o.from))} ${K(r(e))}H${K(n(o.to))}`, a = !0);
	}
	return i;
}
function Dn(e, t, n, r, i) {
	let a = "", o = !1;
	for (let s of e) {
		let e = t(s);
		e === null ? (o && (a += `V${K(i)}Z`), o = !1) : (a += o ? `V${K(r(e))}H${K(n(s.to))}` : `M${K(n(s.from))} ${K(i)}V${K(r(e))}H${K(n(s.to))}`, o = !0);
	}
	return o && (a += `V${K(i)}Z`), a;
}
var On = o`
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
    stroke-width: 4;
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
`, kn = class extends O {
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
		super(), this.whole = null, this.model = null, this.modelFor = null, this.drawings = /* @__PURE__ */ new Map(), this.cacheKey = [], this.uid = ++wn, this.history = null, this.language = "en", this.narrow = !1, this.failed = !1, this.compact = !1, this.width = sn, this.cursor = null, this.hours = 6;
	}
	get range() {
		return z.includes(this.hours) ? this.hours : 6;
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
		t && (this.modelFor = this.history, this.whole = this.history === null ? null : Mt(this.history)), (t || e.has("hours")) && (this.model = this.whole === null ? null : Ft(this.whole, this.range)), this.cursor !== null && this.model !== null && this.cursor < this.model.from && (this.cursor = null);
	}
	get slim() {
		return this.narrow || this.width < _n;
	}
	get plotWidth() {
		return this.width - W - G;
	}
	x(e) {
		let t = this.model;
		return t === null ? W : W + (e - t.from) / (t.to - t.from) * this.plotWidth;
	}
	timeAt(e) {
		let t = this.model, n = this.renderRoot.querySelector(".plot");
		if (t === null || n === null) return null;
		let r = e - n.getBoundingClientRect().left, i = Math.min(1, Math.max(0, (r - W) / this.plotWidth));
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
		let n = this.cursor ?? t.to, r = t.to - t.from, { step: i, big: a } = Cn.find((e) => r <= e.upTo) ?? {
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
		return this.ticks(e).map((e) => C`<line class="grid" x1=${K(this.x(e.at))} x2=${K(this.x(e.at))} y1=${t} y2=${n}></line>`);
	}
	ticks(e) {
		return Yt(e.from, e.to, Jt(e.from, e.to, this.slim ? 4 : 6), this.language);
	}
	noData(e, t, n) {
		let r = this.x(e.from), i = Math.max(hn, this.x(e.to) - r), a = P(this.language)("dashboard.chart.legend.nodata");
		return C`<rect class="nodata" x=${K(r)} y=${t} width=${K(i)} height=${n}></rect>
      ${i < gn ? T : C`<text class="axis-text" x=${K(r + i / 2)} y=${K(t + n / 2 + 4)} text-anchor="middle">${a}</text>`}`;
	}
	cursorLine(e, t) {
		if (this.cursor === null) return T;
		let n = K(this.x(this.cursor));
		return C`<line class="cursor" x1=${n} x2=${n} y1=${e} y2=${t}></line>`;
	}
	votesChart(e, t) {
		let n = this.compact ? un : this.slim ? ln : cn, r = xn, i = n - Sn, a = this.cached("votes", () => {
			let n = Vt(e.votes), a = (e) => i - e / n.max * (i - r), o = (e) => this.x(e), s = `fgd${this.uid}-votes`, c = (e) => e.gap ? null : e.votes, l = (e) => (t) => t.gap || t.decidedBy !== "plugin" ? null : e(t), u = [];
			for (let t of e.votes) {
				if (!t.gap && (t.votes !== null || t.decidedBy === "vt")) continue;
				let e = u[u.length - 1];
				e !== void 0 && e.to === t.from ? e.to = t.to : u.push({
					from: t.from,
					to: t.to
				});
			}
			let d = l((e) => e.callOn), f = En(e.votes, d, o, a), ee = null, te = null;
			for (let t of e.votes) {
				let e = d(t);
				e !== null && (e !== te && (ee = {
					from: t.from,
					on: e
				}), te = e);
			}
			let p = ({ from: e, on: n }) => {
				let r = a(n) - 7, i = K(o(e)) + 6, s = this.width - G, c = i + vn <= s;
				return C`<text class="limit-text" x=${c ? i : s} text-anchor=${c ? "start" : "end"} y=${K(r < 20 ? a(n) + 17 : r)}>${t("dashboard.chart.limit_label", { n: F(n, this.language, 2) })}</text>`;
			}, ne = e.votes.filter((e) => !e.gap && e.decidedBy === "vt"), re = (e, t, n) => C`<rect class=${n} x=${K(o(e.from))} y=${r} width=${K(Math.max(.6, o(e.to) - o(e.from)))} height=${i - r} fill=${t}></rect>`;
			return C`${Tn(s)}
      ${n.ticks.map((e) => C`<line class="grid" x1=${W} x2=${this.width - G} y1=${K(a(e))} y2=${K(a(e))}></line>
          <text class="axis-text" x=${30} y=${K(a(e)) + 4} text-anchor="end">${F(e, this.language, 0)}</text>`)}
      ${this.verticals(e, r, i)}
      ${u.map((e) => this.noData(e, r, i - r))}
      ${ne.map((e) => re(e, `url(#${s}-vt)`, "band-vt"))}
      <path class="votes-area" d=${Dn(e.votes, c, o, a, a(0))}></path>
      <path class="votes-line" d=${En(e.votes, c, o, a)}></path>
      <path class="limit-off" d=${En(e.votes, l((e) => e.callOff), o, a)}></path>
      <path class="halo" d=${f}></path>
      <path class="limit-on" d=${f}></path>
      ${ee === null ? T : p(ee)}`;
		});
		return S`<svg
      width=${this.width}
      height=${n}
      viewBox="0 0 ${this.width} ${n}"
      role="img"
      aria-label=${t(this.compact ? "dashboard.chart.votes_aria_compact" : "dashboard.chart.votes_aria")}
    >
      ${a} ${this.cursorLine(r, i)}
    </svg>`;
	}
	bar(e, t, n, r) {
		let i = (t) => {
			let n = K(this.x(t.from)), r = K(Math.max(hn, this.x(t.to) - this.x(t.from)));
			switch (t.kind) {
				case "full":
				case "heat": return C`<rect class="heat" x=${n} y=${pn} width=${r} height=${30}></rect>`;
				case "half": return C`<rect class="outline" x=${n} y=${mn} width=${r} height=${15} fill="url(#${e}-half)"></rect>`;
				case "full_uncounted": return C`<rect class="outline" x=${n} y=${pn} width=${r} height=${30} fill="url(#${e}-dots)"></rect>`;
				case "half_uncounted": return C`<rect class="outline" x=${n} y=${mn} width=${r} height=${15} fill="url(#${e}-dots)"></rect>`;
				case "vt": return C`<rect x=${n} y=${pn} width=${r} height=${30} fill="url(#${e}-vt)"></rect>`;
				case "none":
				case "idle": return C`<rect class="baseline" x=${n} y=${31} width=${r} height="2"></rect>`;
				default: return this.noData(t, pn, 30);
			}
		}, a = this.cached(e, () => ({
			label: r(),
			body: C`${Tn(e)} ${this.verticals(n, 0, fn)} ${t().map(i)}`
		}));
		return S`<svg
      width=${this.width}
      height=${fn}
      viewBox="0 0 ${this.width} ${fn}"
      role="img"
      aria-label=${a.label}
    >
      ${a.body} ${this.cursorLine(0, fn)}
    </svg>`;
	}
	powerChart(e, t) {
		let n = e.power;
		if (n === null) return T;
		let r = xn, i = this.cached("power", () => {
			let t = Ht(n.spans, n.onW, n.offW), i = (e) => 76 - e / t.max * 68, a = `fgd${this.uid}-power`, o = n.spans.filter((e) => e.watts === null), s = (e) => e === null ? T : C`<line class=${e === n.onW ? "limit-on" : "limit-off"} x1=${W} x2=${this.width - G} y1=${K(i(e))} y2=${K(i(e))}></line>`, c = n.spans.map((e) => ({
				from: e.from,
				to: e.to,
				gap: e.watts === null,
				votes: e.watts,
				callOn: null,
				callOff: null,
				decidedBy: "unknown"
			})), l = (e) => this.x(e), u = (e) => e.votes;
			return C`${Tn(a)}
        ${t.ticks.map((e) => C`<line class="grid" x1=${W} x2=${this.width - G} y1=${K(i(e))} y2=${K(i(e))}></line>
            <text class="axis-text" x=${30} y=${K(i(e)) + 4} text-anchor="end">${F(e, this.language, 0)}</text>`)}
        ${this.verticals(e, r, 76)}
        ${o.map((e) => this.noData(e, r, 68))}
        <path class="votes-area" d=${Dn(c, u, l, i, i(0))}></path>
        <path class="votes-line" d=${En(c, u, l, i)}></path>
        ${s(n.offW)} ${s(n.onW)}`;
		});
		return S`
      <h4 class="title">${t("dashboard.chart.power_title")}</h4>
      <svg
        width=${this.width}
        height=${dn}
        viewBox="0 0 ${this.width} ${dn}"
        role="img"
        aria-label=${t("dashboard.chart.power_aria", {
			on: n.onW === null ? "—" : F(n.onW, this.language, 0),
			off: n.offW === null ? "—" : F(n.offW, this.language, 0)
		})}
      >
        ${i} ${this.cursorLine(r, 76)}
      </svg>
      <ul class="legend">
        <li><span class="sw dashed"></span>${t("dashboard.chart.power_on", { n: n.onW === null ? "—" : F(n.onW, this.language, 0) })}</li>
        <li><span class="sw dotted"></span>${t("dashboard.chart.power_off", { n: n.offW === null ? "—" : F(n.offW, this.language, 0) })}</li>
      </ul>
    `;
	}
	axis(e, t) {
		let n = this.width - G;
		return this.cached(`axis|${t}`, () => {
			let r = (e) => Math.max(44, (e.length / 2 + t.length) * bn + 8), i = this.ticks(e).filter((e) => this.x(e.at) < n - r(e.label));
			return S`<svg width=${this.width} height=${yn} viewBox="0 0 ${this.width} ${yn}" aria-hidden="true">
        ${i.map((e) => C`<text class="axis-text" x=${K(this.x(e.at))} y="14" text-anchor="middle">${e.label}</text>`)}
        <text class="axis-text" x=${n} y="14" text-anchor="end">${t}</text>
      </svg>`;
		});
	}
	legend(e) {
		let t = (t, n) => S`<li><span class="sw ${t}"></span>${e(n)}</li>`;
		return S`<h4 class="title">${e("dashboard.chart.legend.title")}</h4>
    <ul class="legend" aria-label=${e("dashboard.chart.legend.title")}>
      ${t("line", "dashboard.chart.legend.votes")} ${t("dashed", "dashboard.chart.legend.limit_on")}
      ${t("dotted", "dashboard.chart.legend.limit_off")} ${t("full", "dashboard.chart.legend.full")}
      ${t("half", "dashboard.chart.legend.half")} ${t("uncounted", "dashboard.chart.legend.uncounted")}
      ${t("none", "dashboard.chart.legend.none")} ${t("nodata", "dashboard.chart.legend.nodata")}
      ${t("vt", "dashboard.chart.legend.vt")}
    </ul>`;
	}
	readout(e, t) {
		if (this.cursor === null) return S`<p class="hint">${t("dashboard.chart.hint")}</p>`;
		let n = nn(e, this.cursor, t, this.language);
		return S`<div class="readout">
      <h4 class="title time">${t("dashboard.chart.readout.title", { time: n.time })}</h4>
      <p class="about">${t("dashboard.chart.readout.note")}</p>
      <ul>
      ${n.lines.map((e) => S`<li>${e.label === null ? "" : S`<strong>${e.label}:</strong> `}${e.text}</li>`)}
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
		return S`<div class="ranges" role="group" aria-label=${e("dashboard.chart.range")}>
      ${z.map((t) => S`<button type="button" aria-pressed=${this.range === t ? "true" : "false"} @click=${() => this.hours = t}>
            ${e("dashboard.chart.duration.hours", { h: F(t, this.language, 0) })}
          </button>`)}
    </div>`;
	}
	render() {
		let e = P(this.language), t = this.model, n = this.whole;
		if (t === null || n === null) return S``;
		if (t.empty) return S`<p class="empty">${e("dashboard.chart.empty")}</p>`;
		this.sync(t);
		let r = Math.max(1, Math.floor(this.plotWidth)), i = Date.now() / 1e3, a = this.failed ? U(t.to, i, this.language) : e("dashboard.chart.now"), o = this.cursor ?? t.to, s = this.cursor === null ? U(t.to, i, this.language) : U(o, t.to, this.language), c = (e, n, r, i, a) => S`<div class="row-label"><span>${r}</span><span class="row-state">${s}: ${i}</span></div>
        ${this.bar(e, n, t, () => `${r}: ${a()}`)}`, l = () => c(`fgd${this.uid}-call`, () => Bt(t.call, t.from, t.to, r), e("dashboard.chart.call_row"), en(V(t.call, o)?.kind ?? "nodata", e), () => Zt(t.call, (t) => en(t, e), e, this.language));
		if (this.compact) return S`<h4 class="title">${e("dashboard.chart.votes_title")}</h4>
        ${this.votesChart(t, e)} ${l()} ${this.axis(t, a)}`;
		let u = t.from > t.to - this.range * 3600 + 60;
		return S`
      ${this.ranges(e)}
      ${u ? S`<p class="about">${e("dashboard.chart.since", { time: U(Pt(n), t.to, this.language) })}</p>` : T}
      ${this.failed ? S`<p class="note">${e("dashboard.chart.failed", { time: a })}</p>` : T}
      <div
        class="plot"
        tabindex="0"
        role="slider"
        aria-label=${e("dashboard.chart.slider")}
        aria-valuemin=${t.from}
        aria-valuemax=${t.to}
        aria-valuenow=${o}
        aria-valuetext=${rn(nn(n, o, e, this.language))}
        @click=${this.pick}
        @pointermove=${this.hover}
        @keydown=${this.move}
      >
        <h4 class="title">${e("dashboard.chart.votes_title")}</h4>
        ${this.votesChart(t, e)}
        ${t.zones.length === 0 ? T : S`<h4 class="title">${e("dashboard.chart.zones_title")}</h4>`}
        ${t.zones.map((n, i) => c(`fgd${this.uid}-z${i}`, () => zt(n.spans, t.from, t.to, r), n.title, $t(V(n.spans, o)?.kind ?? "unknown", e), () => Zt(n.spans, (t) => $t(t, e), e, this.language)))}
        ${l()}
        ${this.axis(t, a)} ${this.powerChart(t, e)}
      </div>
      ${this.readout(n, e)} ${this.legend(e)}
    `;
	}
	static {
		this.styles = On;
	}
};
function An() {
	customElements.get("vtherm-fine-grained-demand-chart") || customElements.define(an, kn);
}
// src/wording.ts
var jn = [
	"counted",
	"power_only",
	"closed",
	"opening",
	"opening_unknown",
	"joins",
	"quiet"
], Mn = "—", Nn = /\{\w+\}/, Pn = "entity.sensor.zone_request.state_attributes.rule.state.", Fn = "entity.sensor.zone_request.state_attributes.problem.state.";
function In(e, t, n) {
	let r = e(t, n);
	return r === t || Nn.test(r) ? null : r;
}
function q(e, t, n, r = 0) {
	return e === null ? Mn : F(e, t, n, r);
}
function Ln(e, t) {
	return e === null ? Mn : `${F(e, t, 0)}%`;
}
function J(e, t, n, r, i = 0) {
	return e === null ? Mn : `${F(e, n, r, i)} ${t}`.trim();
}
function Rn(e, t) {
	return t === null || t === "none" ? null : In(e, `${Pn}${t}`) ?? e("dashboard.rule_unknown");
}
function zn(e, t) {
	return In(e, `${Fn}${t}`) ?? e("dashboard.problem_unknown");
}
function Bn(e, t, n) {
	return In(e, `issues.${t}.title`, n) ?? e("dashboard.repair_unknown");
}
function Y(e, t, n) {
	return {
		icon: e,
		text: n,
		tone: t
	};
}
function Vn(e, t) {
	let n = t(`dashboard.${e.kind}`);
	return e.kind === "not_running" ? Y("warning", "warning", n) : Y("unknown", "unknown", n);
}
function Hn(e) {
	return {
		counted: e.filter((e) => e.role === "counted" || e.role === "power_only"),
		closed: e.filter((e) => e.role === "closed"),
		opening: e.filter((e) => e.role === "opening"),
		openingUnknown: e.filter((e) => e.role === "opening_unknown"),
		joining: e.filter((e) => e.role === "joins" && (e.state === "full" || e.state === "partial")),
		unreadable: e.filter((e) => e.role === "unreadable")
	};
}
function Un(e, t, n, r) {
	let i = [];
	if (e.state !== null && e.role !== "unreadable" && t.reason !== "evaluation_failed") {
		let a = (e, n) => J(e, t.unit, r, 2, n);
		e.temperature !== null && i.push(a(e.temperature, 0)), e.setpoint !== null && e.blocked !== "zone_off" && i.push(n("dashboard.overview.zone.setpoint", { setpoint: a(e.setpoint, 0) })), e.shortfall !== null && e.state !== "skipped" && i.push(e.shortfall > 0 ? n("dashboard.overview.zone.missing", { lack: a(e.shortfall, 1) }) : n("dashboard.overview.zone.reached"));
	}
	return i.length === 0 ? n("dashboard.overview.zone.unknown") : i.join(", ");
}
function Wn(e) {
	return e.length > 0 && e.every((e) => e.blocked === "zone_off");
}
function Gn(e, t, n) {
	let r = e.reason, i = r === "evaluation_failed", a = r === "vt_not_readable";
	if (e.answer === "heat") {
		let e = n(r === "requests" || r === "held" || r === "power" ? `dashboard.house.why.${r}` : i ? "dashboard.house.why.last_failed" : a ? "dashboard.house.why.last_blind" : "dashboard.house.why.unknown");
		return {
			head: Y("flame", "heat", n("dashboard.house.head.heat")),
			why: e
		};
	}
	if (e.answer === "idle") {
		if (r === "no_requests" && t === "none") return {
			head: Y("pause", "idle", n("dashboard.house.head.no_heat")),
			why: n(`dashboard.house.why.${Wn(e.zones) ? "all_off" : "no_requests"}`)
		};
		let o = r === "no_requests", s;
		s = n(o ? `dashboard.house.why.${t === "unreadable" ? "none_readable_asks" : "too_little"}` : r === "no_opening" || r === "opening_unknown" || r === "too_weak" || r === "only_joining" ? `dashboard.house.why.${r}` : r === "no_zone_data" ? e.zones.length > 0 ? "dashboard.house.why.no_zone_data" : "dashboard.house.why.no_zone" : i ? "dashboard.house.why.last_failed" : a ? "dashboard.house.why.last_blind" : "dashboard.house.why.unknown");
		let c = o || r === "only_joining";
		return {
			head: Y(c ? "pause" : "warning", c ? "idle" : "warning", n("dashboard.house.head.not_called")),
			why: s
		};
	}
	let o;
	return o = n(i ? "dashboard.house.why.defer_failed" : a ? "dashboard.house.why.defer_blind" : r === "bad_params" ? "dashboard.house.why.defer_bad_params" : r === "no_clock" ? "dashboard.house.why.defer_no_clock" : "dashboard.house.why.defer_other"), {
		head: Y("unknown", "unknown", n("dashboard.house.head.defer")),
		why: o
	};
}
function Kn(e, t) {
	switch (e) {
		case "active": return Y("check", "idle", t("dashboard.house.control.active"));
		case "waiting": return Y("unknown", "unknown", t("dashboard.house.control.waiting"));
		case "unsupported":
		case "taken":
		case "not_configured": return Y("warning", "warning", t(`dashboard.house.control.${e}`));
		default: return Y("unknown", "unknown", t("dashboard.house.control.unknown"));
	}
}
function qn(e, t, n) {
	let r = [];
	if (e.state === "on" ? r.push(Y("flame", "heat", t("dashboard.house.boiler.on"))) : e.state === "off" ? r.push(Y("pause", "idle", t("dashboard.house.boiler.off"))) : r.push(Y("unknown", "unknown", t("dashboard.house.boiler.unknown"))), e.notReady && r.push(Y("warning", "warning", t("dashboard.house.boiler.not_ready"))), e.startsIn !== null && e.startsIn > 0) {
		let i = F(Math.round(e.startsIn), n, 0);
		r.push(Y("pause", "idle", t("dashboard.house.boiler.starts_in", { n: i })));
	}
	return r;
}
function Jn(e, t, n, r) {
	let i = [n("dashboard.house.limits.requests", {
		requests: q(e.requests, r, 2),
		call_on: q(t.call_on, r, 2),
		call_off: q(t.call_off, r, 2)
	}), n("dashboard.house.limits.weights")];
	return t.power_on_w !== null && i.push(n("dashboard.house.limits.power", {
		power: q(e.power_w, r, 0),
		on: q(t.power_on_w, r, 0),
		off: q(t.power_off_w, r, 0)
	})), i;
}
function Yn(e, t, n) {
	let r = [];
	e.countThreshold !== null && e.countThreshold > 0 && r.push(t("dashboard.house.vt_limits.devices", {
		count: q(e.count, n, 0),
		n: F(e.countThreshold, n, 2)
	})), e.powerThreshold !== null && e.powerThreshold > 0 && r.push(t("dashboard.house.vt_limits.power", {
		p: e.power === null ? Mn : `${F(e.power, n, 2)} ${e.powerUnit}`.trim(),
		m: F(e.powerThreshold, n, 2)
	}));
	let i = t("dashboard.house.vt_limits.head");
	return Y("warning", "warning", r.length === 0 ? i : `${i}: ${r.join("; ")}`);
}
function Xn(e, t) {
	return Array.isArray(e.callers) ? e.callers.length === 0 ? t("dashboard.house.vt_callers.none") : t("dashboard.house.vt_callers.heating", { names: e.callers.join(", ") }) : null;
}
function Zn(e, t, n, r) {
	let i = qn(t, n, r);
	if (e.kind !== "view") return {
		repairs: [],
		head: Vn(e, n),
		why: null,
		decides: null,
		boiler: i,
		limits: [],
		power: null,
		vtLimits: e.kind === "not_running" && t.present ? Yn(t, n, r) : null,
		vtCallers: e.kind === "not_running" && t.present ? Xn(t, n) : null,
		zones: null
	};
	let a = e.view, o = a.reason === "evaluation_failed" ? null : Hn(a.zones), s = "none";
	o !== null && (o.counted.length + o.closed.length + o.opening.length + o.openingUnknown.length + o.joining.length > 0 ? s = "some" : o.unreadable.length > 0 && (s = "unreadable"));
	let { head: c, why: l } = Gn(a, s, n), u = a.control === "active" || a.control === "waiting", d = a.house !== null && a.control === "active" && a.answer !== "defer" && a.house !== null ? Jn(a.house, a.limits, n, r) : [], f = a.control === "unsupported" || a.answer === "defer" && u;
	return {
		repairs: a.issues.map((e) => Bn(n, e.key, e.placeholders)),
		head: c,
		why: l,
		decides: a.answer === "defer" && a.control === "active" ? null : Kn(a.control, n),
		boiler: i,
		limits: d,
		power: a.limits.power_on_w === null ? null : d.at(-1) ?? null,
		vtLimits: f && t.present ? Yn(t, n, r) : null,
		vtCallers: f && t.present ? Xn(t, n) : null,
		zones: o === null ? null : {
			counted: o.counted.map((e) => e.title),
			total: a.zones.length,
			closed: o.closed.map((e) => e.title),
			opening: o.opening.map((e) => e.title),
			openingUnknown: o.openingUnknown.map((e) => e.title),
			joining: o.joining.map((e) => e.title),
			unreadable: o.unreadable.map((e) => e.title)
		}
	};
}
function Qn(e, t, n, r) {
	let i = t.limits, a = i.demand_rule ? n("dashboard.zone.demand", {
		demand: Ln(e.demand, r),
		demand_on: Ln(i.demand_on, r),
		demand_off: Ln(i.demand_off, r)
	}) : n("dashboard.zone.demand_no_rule", { demand: Ln(e.demand, r) }), o = e.shortfall !== null && e.shortfall <= 0, s = {
		lack: J(e.shortfall, t.unit, r, 2, 1),
		wait_on: J(i.wait_on, t.unit, r, 2),
		wait_min: q(i.wait_min, r, 0),
		very_cold_on: J(i.very_cold_on, t.unit, r, 2),
		partial_on: J(i.partial_on, t.unit, r, 2)
	}, c = i.partial_on !== null;
	return [a, n(`dashboard.zone.${o ? "at_setpoint" : "below"}${c ? "" : "_no_partial"}`, s)];
}
function $n(e, t, n, r) {
	let i = e.state === "partial" || e.state === "full", a = {
		rule: !1,
		cooler: !1,
		counted: !1
	};
	if (e.role === "opening" && i) return {
		head: Y("pause", "idle", n("dashboard.zone.opening_asks")),
		...a,
		rule: !0
	};
	if (e.role === "closed" || e.role === "opening_unknown") {
		let t = e.role === "closed";
		return i ? {
			head: Y("warning", "warning", n(`dashboard.zone.${t ? "closed_asks" : "unknown_asks"}`)),
			...a,
			rule: !0
		} : {
			head: Y("pause", "idle", n(`dashboard.zone.${t ? "closed_power" : "unknown_power"}`)),
			...a
		};
	}
	if (e.role === "joins") return i ? {
		head: Y("pause", "idle", n("dashboard.zone.joins")),
		...a,
		rule: !0
	} : {
		head: Y("pause", "idle", n("dashboard.zone.joins_none")),
		...a
	};
	if (e.role === "power_only") return {
		head: Y("flame", "heat", n("dashboard.zone.power_only")),
		...a
	};
	if (e.state === "full") return {
		head: Y("flame", "heat", n("dashboard.zone.full")),
		rule: !0,
		cooler: !1,
		counted: !0
	};
	if (e.state === "partial") return {
		head: Y("flame", "heat", n(`dashboard.zone.${t.answer === "heat" ? "partial_heat" : "partial_other"}`)),
		rule: !0,
		cooler: !0,
		counted: !0
	};
	if (e.waiting_min !== null) return {
		head: Y("pause", "idle", n("dashboard.zone.waiting", { n: F(e.waiting_min, r, 0) })),
		...a
	};
	let o = e.shortfall !== null, s = e.demand !== null, c = "not_enough";
	return o && s ? c = "not_enough_both" : o ? c = "not_enough_close" : s && (c = "not_enough_demand"), {
		head: Y("pause", "idle", n(`dashboard.zone.${c}`)),
		...a
	};
}
function er(e, t, n, r) {
	if (e.kind !== "view") return {
		head: Vn(e, n),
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
	if (i.reason === "evaluation_failed") return o(Y("unknown", "unknown", n("dashboard.zone.failed")));
	let s = i.zones.find((e) => e.id === t);
	if (s === void 0) return i.others.includes(t) ? o(Y("pause", "idle", n("dashboard.zone.others"))) : o(Y("unknown", "unknown", n("dashboard.zone.neither")));
	if (s.state === null || s.role === "unreadable") {
		let e = s.problem === null ? [] : [zn(n, s.problem)];
		return {
			head: Y("unknown", "unknown", n("dashboard.zone.unknown")),
			why: e,
			limits: [],
			note: a
		};
	}
	if (s.state === "skipped") return o(Y("pause", "idle", n(`dashboard.zone.${s.blocked === "zone_off" ? "off" : s.blocked === "window_open" ? "window_open" : "skipped"}`)));
	if (s.role === null || !jn.includes(s.role)) return {
		head: Y("unknown", "unknown", n("dashboard.zone.role_unknown")),
		why: [],
		limits: [],
		note: a
	};
	let c = $n(s, i, n, r), l = [];
	if (c.rule) {
		let e = Rn(n, s.rule);
		e !== null && l.push(e);
	}
	return c.cooler && s.waiting_min !== null && l.push(n("dashboard.zone.cooler", { n: F(s.waiting_min, r, 0) })), c.counted && s.alone && l.push(n("dashboard.zone.double")), {
		head: c.head,
		why: l,
		limits: Qn(s, i, n, r),
		note: a
	};
}
// src/gauge.ts
var tr = "—";
function nr(e, t, n) {
	if (e.house === null || e.reason === "evaluation_failed") return null;
	let r = e.answer === "defer" || e.reason === "no_zone_data" && e.zones.length > 0 ? null : e.house.requests, i = e.control === "active", a = i ? e.limits.call_on : null, o = Math.max(2, Math.ceil(r ?? 0), Math.ceil((a ?? 0) + 1)), s = r === null ? tr : F(r, n, 2), c = a === null ? null : F(a, n, 2), l;
	l = i ? c === null ? t("dashboard.overview.gauge.start_unknown") : t("dashboard.overview.gauge.start", { n: c }) : Kn(e.control, t).text;
	let u;
	return u = r === null ? t("dashboard.overview.gauge.aria_unknown") : i ? t("dashboard.overview.gauge.aria", {
		votes: s,
		start: c ?? tr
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
function X(e, t, n, r) {
	let i = Math.PI * (1 - Math.min(1, Math.max(0, e / t)));
	return {
		x: n + r * Math.cos(i),
		y: n - r * Math.sin(i)
	};
}
function rr(e, t = !0) {
	let n = X(0, e.max, 100, 78), r = X(e.max, e.max, 100, 78), i = `M${n.x} ${n.y}A78 78 0 0 1 ${r.x} ${r.y}`, a = "";
	if (e.value !== null && e.value > 0) {
		let t = X(e.value, e.max, 100, 78);
		a = `M${n.x} ${n.y}A78 78 0 0 1 ${t.x} ${t.y}`;
	}
	let o = T;
	if (e.start !== null) {
		let t = X(e.start, e.max, 100, 65), n = X(e.start, e.max, 100, 91);
		o = C`<line class="start" x1=${t.x} y1=${t.y} x2=${n.x} y2=${n.y}></line>`;
	}
	return S`<svg class="gauge" viewBox="0 0 200 125" role="img" aria-label=${e.label}>
    <path class="track" d=${i}></path>
    ${a === "" ? T : C`<path class="filled" d=${a}></path>`} ${o}
    <text class="big" x=${100} y="88" text-anchor="middle">${e.valueText}</text>
    ${e.why === void 0 ? C`<text class="small" x=${100} y="108" text-anchor="middle">${e.caption}</text>` : T}
  </svg>${e.why === void 0 || !t ? T : S`<p class="grey small why">${e.why}</p>`}`;
}
var ir = o`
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
`, ar = "/config/repairs", or = {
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
function sr(e) {
	return S`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${(or[e] ?? or.unknown ?? []).map((e) => C`<path d=${e}></path>`)}</svg>`;
}
function Z(e, t = "") {
	return S`<div class="line ${e.tone} ${t}">${sr(e.icon)}<span class="text">${e.text}</span></div>`;
}
var cr = o`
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
	return t.length === 0 ? T : S`<p class="grey small">${e}: ${t.join(", ")}</p>`;
}
function lr(e, t, n) {
	let r = e.zones;
	return r === null ? t.kind === "view" ? S`<p class="grey small">${n("dashboard.house.zones.not_checked")}</p>` : T : S`
    <p class="counted">
      <strong>${n("dashboard.house.zones.counted", {
		n: r.counted.length,
		m: r.total
	})}</strong>${r.counted.length === 0 ? T : S`<span class="names">: ${r.counted.join(", ")}</span>`}
    </p>
    ${Q(n("dashboard.house.zones.closed"), r.closed)}
    ${Q(n("dashboard.house.zones.opening"), r.opening)}
    ${Q(n("dashboard.house.zones.opening_unknown"), r.openingUnknown)}
    ${Q(n("dashboard.house.zones.joining"), r.joining)}
    ${Q(n("dashboard.house.zones.unreadable"), r.unreadable)}
  `;
}
// src/zone_list.ts
function ur(e, t, n, r = !1) {
	if (e.kind !== "view") return [];
	let i = e.view, a = new Intl.Collator(ht(n));
	return i.zones.filter((e) => !(r && e.state === "skipped" && e.blocked === "zone_off")).sort((e, t) => a.compare(e.title, t.title) || (e.id < t.id ? -1 : +(e.id > t.id))).map((r) => {
		let a = er(e, r.id, t, n);
		return {
			id: r.id,
			title: r.title,
			reason: a.head.text,
			detail: a.why.length === 0 ? null : a.why.join(" · "),
			temperature: Un(r, i, t, n)
		};
	});
}
function dr(e, t, n, r = !1) {
	if (e.kind === "loading") return S`<p class="grey">${n("dashboard.loading")}</p>`;
	if (e.kind === "unreadable") return S`<p class="grey">${n("dashboard.unreadable")}</p>`;
	if (t.length === 0) {
		let t = e.kind === "view" && e.view.reason === "evaluation_failed", i = r && e.kind === "view" && e.view.zones.length > 0, a = "dashboard.overview.no_zones";
		return t ? a = "dashboard.house.zones.not_checked" : i && (a = "dashboard.cards.zones.none_on"), S`<p class="grey">${n(a)}</p>`;
	}
	return S`<ul class="zones">
    ${t.map((e) => S`<li>
        <span class="name">${e.title}</span>
        <dl>
          <dt>${n("dashboard.overview.zone.asks")}</dt>
          <dd class="reason">${e.reason}${e.detail === null ? T : S`<span class="detail">${e.detail}</span>`}</dd>
          <dt>${n("dashboard.overview.zone.temperature")}</dt>
          <dd class="temperature">${e.temperature}</dd>
        </dl>
      </li>`)}
  </ul>`;
}
var fr = o`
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
  @container (max-width: 640px) {
    .zones li {
      grid-template-columns: minmax(0, 1fr);
    }
  }
`, pr = "vtherm-fine-grained-demand-boiler-card", mr = "vtherm-fine-grained-demand-chart-card", hr = "vtherm-fine-grained-demand-zones-card", gr = "https://github.com/Shadow-230/vtherm-fine-grained-demand", _r = {
	title: null,
	hours: 6,
	hideOff: !1
};
function $() {
	return globalThis.document?.documentElement?.lang || globalThis.navigator?.language || "en";
}
function vr(e) {
	return typeof e == "number" ? z.find((t) => t === e) ?? null : typeof e == "string" ? z.find((t) => String(t) === e) ?? null : null;
}
function yr(e, t, n) {
	if (typeof t != "object" || !t || Array.isArray(t)) throw Error(n("dashboard.cards.error.config"));
	let r = t, i = { ..._r }, a = r.title;
	if (a != null) {
		if (typeof a != "string") throw Error(n("dashboard.cards.error.title"));
		a.trim() !== "" && (i.title = a);
	}
	if (e === "chart" && r.hours !== void 0 && r.hours !== null) {
		let e = vr(r.hours);
		if (e === null) throw Error(n("dashboard.cards.error.hours"));
		i.hours = e;
	}
	if (e === "zones" && r.hide_off !== void 0 && r.hide_off !== null) {
		if (typeof r.hide_off != "boolean") throw Error(n("dashboard.cards.error.hide_off"));
		i.hideOff = r.hide_off;
	}
	return i;
}
var br = {
	title: "dashboard.cards.form.title",
	hours: "dashboard.cards.form.hours",
	hide_off: "dashboard.cards.form.hide_off"
}, xr = { title: "dashboard.cards.form.title_help" };
function Sr(e) {
	let t = () => P($()), n = [{
		name: "title",
		selector: { text: {} }
	}];
	if (e === "chart") {
		let e = $(), t = P(e);
		n.push({
			name: "hours",
			default: "6",
			selector: { select: {
				mode: "dropdown",
				options: z.map((n) => ({
					value: String(n),
					label: t("dashboard.chart.duration.hours", { h: F(n, e, 0) })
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
		computeLabel: (e) => r(br, e),
		computeHelper: (e) => r(xr, e),
		assertConfig: (n) => void yr(e, n, t())
	};
}
var Cr = {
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
}, wr = [
	cr,
	ir,
	fr,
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
], Tr = class extends O {
	constructor(...e) {
		super(...e), this.settings = _r;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = mt($(), this.current), n = this.admin;
		this.current = e, (mt($(), e) !== t || this.admin !== n) && this.requestUpdate(), this.begin();
	}
	get admin() {
		return this.current?.user?.is_admin !== !1;
	}
	setConfig(e) {
		this.settings = yr(this.name, e, P(mt($(), this.current))), this.requestUpdate();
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
		let e = mt($(), this.current), t = P(e);
		return S`<div class="box"><h3>${this.settings.title ?? t(`dashboard.cards.${this.name}.title`)}</h3>${this.body(t, e)}</div>`;
	}
	static {
		this.styles = wr;
	}
}, Er = class extends Tr {
	constructor(...e) {
		super(...e), this.name = "boiler", this.poll = new Qe(this);
	}
	static getStubConfig() {
		return {};
	}
	static getConfigForm() {
		return Sr("boiler");
	}
	begin() {
		this.poll.begin();
	}
	body(e, t) {
		let n = this.poll.shown, r = Zn(n, Cr, e, t), i = n.kind === "view" ? nr(n.view, e, t) : null, a = i === null || i.value === null ? null : i;
		return S`<div class="stack">
      ${r.repairs.map((e) => {
			let t = Z({
				icon: "warning",
				text: e,
				tone: "warning"
			});
			return this.admin ? S`<a class="repair" href=${ar}>${t}</a>` : t;
		})}
      ${Z(r.head, "head")} ${r.why === null ? T : S`<p class="why">${r.why}</p>`}
      ${r.decides === null || r.decides.icon === "check" ? T : Z(r.decides, "small")}
      ${a === null ? T : S`<div class="gauge-block"><h4>${e("dashboard.overview.votes")}</h4>${rr(a, !1)}</div>`}
      ${lr(r, n, e)}
    </div>`;
	}
}, Dr = class extends Tr {
	constructor(...e) {
		super(...e), this.name = "chart", this.history = new Ot(this, Ye);
	}
	static getStubConfig() {
		return {};
	}
	static getConfigForm() {
		return Sr("chart");
	}
	begin() {
		this.history.begin();
	}
	body(e, t) {
		let n = this.history.shown;
		return n.kind === "loading" ? S`<p class="grey">${e("dashboard.loading")}</p>` : n.kind === "not_running" ? S`${Z({
			icon: "warning",
			text: e("dashboard.not_running"),
			tone: "warning"
		})}` : n.kind === "unreadable" ? S`<p class="grey">${e("dashboard.chart.unreadable")}</p>` : S`<vtherm-fine-grained-demand-chart
      .history=${n.view}
      .hours=${this.settings.hours}
      .language=${t}
      .narrow=${!1}
      .failed=${n.failed || this.history.old}
    ></vtherm-fine-grained-demand-chart>`;
	}
	getCardSize() {
		return 8;
	}
}, Or = class extends Tr {
	constructor(...e) {
		super(...e), this.name = "zones", this.poll = new Qe(this);
	}
	static getStubConfig() {
		return {};
	}
	static getConfigForm() {
		return Sr("zones");
	}
	begin() {
		this.poll.begin();
	}
	body(e, t) {
		let n = this.poll.shown;
		if (n.kind === "not_running") return S`${Z({
			icon: "warning",
			text: e("dashboard.not_running"),
			tone: "warning"
		})}`;
		let r = this.settings.hideOff;
		return dr(n, ur(n, e, t, r), e, r);
	}
	getCardSize() {
		let e = this.poll.shown, t = ur(e, P("en"), "en", this.settings.hideOff).length;
		return 2 + 2 * Math.max(1, t);
	}
}, kr = [
	{
		name: "boiler",
		tag: pr,
		element: Er
	},
	{
		name: "chart",
		tag: mr,
		element: Dr
	},
	{
		name: "zones",
		tag: hr,
		element: Or
	}
];
function Ar() {
	An();
	for (let e of kr) customElements.get(e.tag) || customElements.define(e.tag, e.element);
}
function jr(e = $) {
	let t = window;
	Array.isArray(t.customCards) || (t.customCards = []);
	for (let n of kr) {
		if (t.customCards.some((e) => e?.type === n.tag)) continue;
		let r = {
			type: n.tag,
			preview: !0,
			documentationURL: gr
		};
		Object.defineProperties(r, {
			name: {
				enumerable: !0,
				get: () => P(e())(`dashboard.cards.${n.name}.title`)
			},
			description: {
				enumerable: !0,
				get: () => P(e())(`dashboard.cards.${n.name}.description`)
			}
		}), t.customCards.push(r);
	}
}
Ar(), jr();
export { pr as BOILER_CARD_TAG, Er as BoilerCard, kr as CARDS, mr as CHART_CARD_TAG, Dr as ChartCard, _r as DEFAULT_SETTINGS, gr as DOCUMENTATION_URL, hr as ZONES_CARD_TAG, Or as ZonesCard, Ar as defineElements, Sr as formOf, vr as hoursOf, jr as listCards, $ as pageLanguage, yr as settingsOf };
