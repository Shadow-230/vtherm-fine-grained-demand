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
var h = ["global_widget", "thermostat_widget"], g = ["columns", "rows"];
function ne(e, r, i, a) {
	if (!h.includes(e)) a.push({
		path: i,
		message: `'size' is only accepted by the contributions of ${h.join(" and ")}`
	});
	else if (!c(r)) a.push({
		path: i,
		message: `'size' must be an object with 'columns' and 'rows', got ${u(r)}`
	});
	else {
		for (let e of Object.keys(r).filter((e) => !g.includes(e))) a.push({
			path: `${i}.${e}`,
			message: `Unknown key '${e}' of 'size', expected ${g.join(" or ")}`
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
function re(e, t, n, r, o) {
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
	let g = !1;
	return "placement" in n && (d(n.placement, `${r}.placement`, o), g = c(n.placement) && "remove" in n.placement), "on_missing" in n && n.on_missing !== "last" && n.on_missing !== "skip" && o.push({
		path: `${r}.on_missing`,
		message: `'on_missing' must be "last" or "skip", got ${u(n.on_missing)}`
	}), "visible" in n && typeof n.visible != "function" && o.push({
		path: `${r}.visible`,
		message: "'visible' must be a function"
	}), g || (i.includes(t) && p(n, "title", r, o, "the key of the title in the translation catalog of the plugin"), a.includes(t) && p(n, "component", r, o, "the tag name of the custom element"), t === "tab_page" && p(n, "tab", r, o, "the identifier of the top tab where the entry is shown"), t === "top_tab" && "zone" in n && n.zone !== "start" && n.zone !== "end" && o.push({
		path: `${r}.zone`,
		message: `'zone' must be "start" or "end", got ${u(n.zone)}`
	}), "save_actions" in n && ee(t, n.save_actions, `${r}.save_actions`, o), "status" in n && te(t, "status", r, o, typeof n.status == "function" ? void 0 : "'status' must be a function"), "feature" in n && te(t, "feature", r, o, l(n.feature) ? void 0 : "'feature' must be a non-empty string: the key of the value that turns the feature on"), "size" in n && ne(t, n.size, `${r}.size`, o), f(n, "icon", r, o), f(n, "group", r, o)), l(h) ? h : void 0;
}
function ie(t) {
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
			let o = `contributions.${t}[${i}]`, s = re(l(r) ? r : "", t, e, o, n);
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
function ae(e) {
	let t = ie(e);
	if (t.length > 0) throw new r(t);
}
// node_modules/@vtherm/dashboard-sdk/dist/registry.js
var oe = class extends Error {
	constructor() {
		super("The Versatile Thermostat dashboard was not found in this page: window.VThermUiPluginRegistry is missing. A plugin module must be loaded by the dashboard."), this.name = "DashboardNotFoundError";
	}
}, se = "VThermUiPluginRegistry";
function ce() {
	let e = globalThis[se];
	if (e === void 0) throw new oe();
	return e;
}
function le(e) {
	ae(e), ce().register(e);
}
// node_modules/@vtherm/dashboard-sdk/dist/translations.js
function ue(e) {
	return e.trim().toLowerCase().replace(/_/g, "-");
}
function de(e) {
	let t = ue(e), n = t.split("-")[0] ?? t;
	return [...new Set([
		t,
		n,
		"en"
	].filter((e) => e !== ""))];
}
function fe(e) {
	return typeof e == "function";
}
function pe(e) {
	let t = Object.keys(e), n = e.default, r = Object.prototype.toString.call(e) === "[object Module]" && "default" in e, i = t.length === 1 && t[0] === "default" && typeof n == "object" && !!n && typeof n.other != "string";
	return r || i ? n : e;
}
function me(e, t, n) {
	return e[new Intl.PluralRules(t).select(n)] ?? e.other;
}
function he(e, t = {}) {
	let n = /* @__PURE__ */ new Map([["en", e]]), r = /* @__PURE__ */ new Map();
	for (let [e, i] of Object.entries(t)) fe(i) ? r.set(ue(e), i) : n.set(ue(e), i);
	let i = [], a = /* @__PURE__ */ new Set(), o = "en", s = (e) => {
		let t = `${e.code}|${e.language}|${e.key}|${e.detail ?? ""}`;
		a.has(t) || (a.add(t), i.push(e));
	}, c = (e, t, r = {}) => {
		let i = de(e);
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
				}), c = me(o, a, typeof n == "number" ? n : NaN);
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
			o = e, await Promise.all(de(e).filter((e) => r.has(e) && !n.has(e)).map(async (e) => {
				try {
					let t = await r.get(e)();
					n.set(e, pe(t));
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
var ge = Object.freeze({
	deviceId: void 0,
	entities: Object.freeze([]),
	climate: void 0,
	byKey: Object.freeze({})
});
function _e(e, t) {
	let n = e.devices, r = e.entities;
	if (n === void 0 || r === void 0 || typeof t != "string" || t === "") return ge;
	let i = Object.values(n).find((e) => (e.identifiers ?? []).some((e) => e[0] === "versatile_thermostat" && e[1] === t));
	if (i === void 0) return ge;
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
// ../custom_components/vtherm_fine_grained_demand/translations/en.json
var ve = {
	binary_sensor: { heat_call: {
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
					held: "Still asking (not yet below the stop level)",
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
			requests: { name: "Requests (sum)" },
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
	} },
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
						demand: "High demand",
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
						bad_params: "Settings that cannot be used",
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
				shortfall: { name: "Below its setpoint (K)" },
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
}, ye = {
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
		description: "Both thresholds of Versatile Thermostat's central boiler are off. While the plugin does not work there is no heat at all, also after you disable or remove the plugin. This repair can set the number of active devices to one for you, or you can set a threshold in Versatile Thermostat yourself.",
		fix_flow: {
			step: { confirm: {
				title: "Set the number of active devices",
				description: "Sets the number of active devices to one. While the plugin does not work, Versatile Thermostat may then start the boiler when a zone is heating."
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
		description: "The temperature of zone {zone} has not been reported for too long, or its mode is not known. Check its temperature sensor and the thermostat's state in Versatile Thermostat. Meanwhile the zone asks for nothing."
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
		title: "Zone {zone} asks, but is not open long enough",
		description: "Zone {zone} has asked for heat for a long time, but its valve or relay has not stayed open long enough for the boiler to heat it. With a relay: lengthen the zone's cycle in Versatile Thermostat (its guide suggests a much longer cycle for gas or oil central heating than the default), or check the plugin's opening delay against the relay's on time. With a valve: check its opening threshold in Versatile Thermostat."
	},
	zone_no_rule: {
		title: "Zone {zone} can never ask for heat",
		description: "Zone {zone} is running, but its temperature or setpoint is not known and its demand stays low, so no rule can make it ask. Check its sensor and setpoint in Versatile Thermostat."
	}
}, be = {
	binary_sensor: { heat_call: {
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
					held: "Strefy wciąż proszą o ciepło (zapotrzebowanie nie spadło jeszcze poniżej progu zakończenia)",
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
			requests: { name: "Prośby (suma)" },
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
	} },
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
						demand: "Wysokie zapotrzebowanie",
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
						bad_params: "Ustawień nie da się użyć",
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
				shortfall: { name: "Niedogrzanie (K)" },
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
}, xe = {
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
		description: "Oba progi kotła centralnego Versatile Thermostat są wyłączone. Gdy wtyczka nie działa, nie ma żadnego ogrzewania, także po jej wyłączeniu lub usunięciu. Ta naprawa może ustawić liczbę aktywnych urządzeń na jeden albo możesz sam ustawić próg w Versatile Thermostat.",
		fix_flow: {
			step: { confirm: {
				title: "Ustaw liczbę aktywnych urządzeń",
				description: "Ustawia liczbę aktywnych urządzeń na jeden. Gdy wtyczka nie działa, Versatile Thermostat może wtedy uruchomić kocioł, gdy jakaś strefa grzeje."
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
		description: "Temperatura strefy {zone} nie była zgłaszana zbyt długo albo jej tryb jest nieznany. Sprawdź jej czujnik temperatury i stan termostatu w Versatile Thermostat. Do tego czasu strefa o nic nie prosi."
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
		title: "Strefa {zone} prosi o ciepło, ale nie jest otwarta dość długo",
		description: "Strefa {zone} od dawna prosi o ciepło, ale jej zawór lub przekaźnik nie pozostaje otwarty na tyle długo, by kocioł ją ogrzał. Przy przekaźniku wydłuż cykl strefy w Versatile Thermostat (jego poradnik zaleca dla ogrzewania gazowego lub olejowego cykl dużo dłuższy od domyślnego) albo sprawdź opóźnienie otwarcia we wtyczce względem czasu włączenia przekaźnika. Przy zaworze sprawdź jego próg otwarcia w Versatile Thermostat."
	},
	zone_no_rule: {
		title: "Strefa {zone} nigdy nie może poprosić o ciepło",
		description: "Strefa {zone} pracuje, ale jej temperatura lub nastawa jest nieznana, a zapotrzebowanie pozostaje niskie, więc żadna reguła nie sprawi, że poprosi o ciepło. Sprawdź jej czujnik i nastawę w Versatile Thermostat."
	}
}, Se = {
	loading: "Loading…",
	not_running: "The plugin is not running",
	unreadable: "Cannot be read now; trying again",
	rule_unknown: "A rule this page does not know",
	problem_unknown: "A problem this page does not know",
	repair_unknown: "A problem is reported; see Repairs",
	house: {
		title: "Fine-Grained Demand: what the zones ask",
		head: {
			heat: "Heat needed",
			no_heat: "No heat needed",
			not_called: "The boiler is not called",
			defer: "No answer now"
		},
		why: {
			requests: "Zones ask for heat",
			held: "Zones still ask for some heat",
			power: "The open zones together take enough heat",
			no_requests: "No zone asks for heat",
			too_little: "What the zones ask for is too little to start the boiler",
			none_readable_asks: "No zone that can be read asks for heat",
			no_opening: "Zones ask, but none is open, or not long enough yet",
			too_weak: "Zones ask, but too weakly to call the boiler",
			only_joining: "Only zones that may not call the boiler alone now ask",
			opening_unknown: "Zones ask, but it is not known whether they are open",
			no_zone_data: "No zone can be read",
			no_zone: "No zone to ask. Tick the zones that heat from the boiler in Versatile Thermostat",
			last_failed: "The last answer; the newest check failed",
			last_blind: "The last answer; Versatile Thermostat cannot be read now",
			defer_failed: "The check failed",
			defer_blind: "Versatile Thermostat cannot be read",
			defer_bad_params: "The settings cannot be used",
			defer_no_clock: "The clock cannot be used",
			defer_other: "The plugin waits until it can judge again",
			unknown: "The reason is not known to this page"
		},
		control: {
			active: "Versatile Thermostat follows this plugin. Its own counts and thresholds are only the backup",
			waiting: "Versatile Thermostat is not asking this plugin now",
			unsupported: "This answer is not used: Versatile Thermostat's thresholds decide. Update Versatile Thermostat, or see Repairs",
			taken: "This answer is not used: another plugin decides",
			not_configured: "This answer is not used: the central boiler is not set up in Versatile Thermostat",
			unknown: "This page does not know how Versatile Thermostat treats this answer"
		},
		boiler: {
			on: "The boiler is on",
			off: "The boiler is off",
			unknown: "The boiler's state is not known",
			not_ready: "Versatile Thermostat says the boiler is not ready",
			starts_in: "Starts in up to {n} s"
		},
		limits: {
			requests: "Requests: {requests}. The boiler starts at {call_on} and stays on while they are above {call_off}",
			power: "Power asked: {power} W. The boiler starts at {on} W and stops below {off} W",
			weights: "A full request counts 1, a partial one ½"
		},
		vt_limits: {
			head: "Versatile Thermostat's own thresholds decide now",
			devices: "active devices {count}, threshold {n}",
			power: "power {p}, threshold {m}"
		},
		vt_callers: {
			heating: "Heating now: {names}",
			none: "No thermostat is heating now"
		},
		zones: {
			counted: "Zones that count: {n} of {m}",
			closed: "Not counted, because closed",
			opening: "Not counted yet, because their valve has just opened",
			opening_unknown: "Not counted, because it is not known whether they are open",
			joining: "Ask, but may not call the boiler alone now",
			unreadable: "Cannot be read",
			not_checked: "Zones not checked now",
			power_only: "The power of its heating counts",
			below: "{lack} below",
			at_setpoint: "at its setpoint"
		}
	},
	zone: {
		title: "Fine-Grained Demand: does this zone ask for heat?",
		failed: "Not known now: the last check failed",
		unknown: "Not known now",
		off: "No: the zone is off",
		window_open: "No: its window is open",
		skipped: "No: the zone is off or its window is open",
		closed_asks: "It asks, but does not count: it is closed",
		unknown_asks: "It asks, but does not count: it is not known whether it is open",
		opening_asks: "Asks, its valve has just opened: counts after a short delay",
		role_unknown: "This page does not know how this zone counts",
		joins: "Asks, but may not call the boiler alone now: counts once an open zone that may call asks too",
		joins_none: "Does not ask; may not call the boiler alone now",
		closed_power: "It would count by the power of its heating, but it is closed",
		unknown_power: "It would count by the power of its heating, but it is not known whether it is open",
		full: "Yes, it asks for heat",
		partial_heat: "Partly: it helps keep the heat on",
		partial_other: "Partly: its request alone is usually not enough",
		power_only: "It does not ask, but the power of its heating counts",
		waiting: "Not yet: cooler than its setpoint for {n} min",
		not_enough: "Not enough to ask",
		not_enough_both: "Not enough to ask: close to its setpoint, and its demand is not high",
		not_enough_close: "Not enough to ask: close to its setpoint",
		not_enough_demand: "Not enough to ask: its demand is not high",
		others: "No: Versatile Thermostat's central boiler does not count this thermostat. Tick it there if it heats from the boiler",
		neither: "Not known yet",
		cooler: "Cooler than its setpoint for {n} min",
		double: "This zone counts double",
		note: "The plugin does not decide about the boiler now; see the Overview",
		demand: "Demand: {demand} (asks from {demand_on}, until below {demand_off})",
		below: "{lack} below its setpoint (asks from {wait_on} after {wait_min} min, from {very_cold_on} without waiting; helps from {partial_on})",
		below_no_partial: "{lack} below its setpoint (asks from {wait_on} after {wait_min} min, from {very_cold_on} without waiting)",
		at_setpoint: "At its setpoint (asks from {wait_on} after {wait_min} min, from {very_cold_on} without waiting; helps from {partial_on})",
		at_setpoint_no_partial: "At its setpoint (asks from {wait_on} after {wait_min} min, from {very_cold_on} without waiting)"
	}
}, Ce = {
	loading: "Ładowanie…",
	not_running: "Wtyczka nie działa",
	unreadable: "Nie da się teraz odczytać; próbuję dalej",
	rule_unknown: "Reguła, której ta strona nie zna",
	problem_unknown: "Problem, którego ta strona nie zna",
	repair_unknown: "Zgłoszono problem; zajrzyj do Napraw",
	house: {
		title: "Fine-Grained Demand: o co proszą strefy",
		head: {
			heat: "Ciepło potrzebne",
			no_heat: "Ciepło niepotrzebne",
			not_called: "Kocioł nie jest wzywany",
			defer: "Teraz brak odpowiedzi"
		},
		why: {
			requests: "Strefy proszą o ciepło",
			held: "Strefy wciąż trochę proszą o ciepło",
			power: "Otwarte strefy razem odbiorą dość ciepła",
			no_requests: "Żadna strefa nie prosi o ciepło",
			too_little: "To, o co proszą strefy, to za mało, by uruchomić kocioł",
			none_readable_asks: "Żadna ze stref, które da się odczytać, nie prosi o ciepło",
			no_opening: "Strefy proszą o ciepło, ale żadna nie jest otwarta albo jest otwarta zbyt krótko",
			too_weak: "Strefy proszą o ciepło, ale za słabo, by wezwać kocioł",
			only_joining: "Proszą tylko strefy, które teraz nie mogą same wzywać kotła",
			opening_unknown: "Strefy proszą o ciepło, ale nie wiadomo, czy są otwarte",
			no_zone_data: "Żadnej strefy nie da się odczytać",
			no_zone: "Nie ma stref, które mogłyby prosić. Zaznacz w Versatile Thermostat strefy ogrzewane z kotła",
			last_failed: "To ostatnia odpowiedź; najnowsze sprawdzenie się nie udało",
			last_blind: "To ostatnia odpowiedź; nie da się teraz odczytać Versatile Thermostat",
			defer_failed: "Sprawdzenie się nie udało",
			defer_blind: "Nie da się odczytać Versatile Thermostat",
			defer_bad_params: "Ustawień nie da się użyć",
			defer_no_clock: "Zegara nie da się użyć",
			defer_other: "Wtyczka czeka, aż znowu będzie mogła ocenić",
			unknown: "Ta strona nie zna powodu"
		},
		control: {
			active: "Versatile Thermostat słucha tej wtyczki. Jego własne liczniki i progi to tylko zapas",
			waiting: "Versatile Thermostat nie pyta teraz tej wtyczki",
			unsupported: "Ta odpowiedź nie jest używana: decydują progi Versatile Thermostat. Zaktualizuj Versatile Thermostat albo zajrzyj do Napraw",
			taken: "Ta odpowiedź nie jest używana: decyduje inna wtyczka",
			not_configured: "Ta odpowiedź nie jest używana: w Versatile Thermostat nie ustawiono kotła centralnego",
			unknown: "Ta strona nie wie, jak Versatile Thermostat traktuje tę odpowiedź"
		},
		boiler: {
			on: "Kocioł jest włączony",
			off: "Kocioł jest wyłączony",
			unknown: "Stan kotła nieznany",
			not_ready: "Versatile Thermostat zgłasza, że kocioł nie jest gotowy",
			starts_in: "Ruszy najdalej za {n} s"
		},
		limits: {
			requests: "Prośby stref: {requests}. Kocioł rusza od {call_on} i grzeje, póki jest ich więcej niż {call_off}",
			power: "Żądana moc: {power} W. Kocioł rusza od {on} W, a staje poniżej {off} W",
			weights: "Pełna prośba liczy się za 1, częściowa za ½"
		},
		vt_limits: {
			head: "Teraz decydują progi Versatile Thermostat",
			devices: "aktywne urządzenia {count}, próg {n}",
			power: "moc {p}, próg {m}"
		},
		vt_callers: {
			heating: "Teraz grzeją: {names}",
			none: "Teraz nie grzeje żaden termostat"
		},
		zones: {
			counted: "Strefy, które się liczą: {n} z {m}",
			closed: "Nie liczą się, bo są zamknięte",
			opening: "Jeszcze nie liczą się, bo zawór dopiero się otworzył",
			opening_unknown: "Nie liczą się, bo nie wiadomo, czy są otwarte",
			joining: "Proszą, ale teraz nie mogą same wzywać kotła",
			unreadable: "Nie da się odczytać",
			not_checked: "Strefy teraz niesprawdzone",
			power_only: "Liczy się moc jej ogrzewania",
			below: "{lack} poniżej",
			at_setpoint: "ma tyle, ile ustawiono"
		}
	},
	zone: {
		title: "Fine-Grained Demand: czy ta strefa prosi o ciepło?",
		failed: "Teraz nie wiadomo: ostatnie sprawdzenie się nie udało",
		unknown: "Teraz nie wiadomo",
		off: "Nie: strefa jest wyłączona",
		window_open: "Nie: okno jest otwarte",
		skipped: "Nie: strefa jest wyłączona albo okno jest otwarte",
		closed_asks: "Prosi, ale się nie liczy: jest zamknięta",
		unknown_asks: "Prosi, ale się nie liczy: nie wiadomo, czy jest otwarta",
		opening_asks: "Prosi o ciepło, zawór dopiero się otworzył: policzy się po krótkiej chwili",
		role_unknown: "Ta strona nie wie, jak liczy się ta strefa",
		joins: "Prosi o ciepło, ale teraz nie może sama wzywać kotła: policzy się, gdy poprosi też otwarta strefa, która może",
		joins_none: "Nie prosi; teraz nie może sama wzywać kotła",
		closed_power: "Liczyłaby się moc jej ogrzewania, ale jest zamknięta",
		unknown_power: "Liczyłaby się moc jej ogrzewania, ale nie wiadomo, czy jest otwarta",
		full: "Tak, prosi o ciepło",
		partial_heat: "Częściowo: pomaga utrzymać grzanie",
		partial_other: "Częściowo: sama jej prośba zwykle nie wystarcza",
		power_only: "Nie prosi, ale liczy się moc jej ogrzewania",
		waiting: "Jeszcze nie: od {n} min chłodniejsza, niż ustawiono",
		not_enough: "Za mało, by prosić",
		not_enough_both: "Za mało, by prosić: blisko temperatury zadanej, a zapotrzebowanie nie jest duże",
		not_enough_close: "Za mało, by prosić: blisko temperatury zadanej",
		not_enough_demand: "Za mało, by prosić: zapotrzebowanie nie jest duże",
		others: "Nie: kocioł centralny w Versatile Thermostat nie liczy tego termostatu. Zaznacz go tam, jeśli grzeje z kotła",
		neither: "Jeszcze nie wiadomo",
		cooler: "Od {n} min chłodniejsza, niż ustawiono",
		double: "Ta strefa liczy się podwójnie",
		note: "Wtyczka nie decyduje teraz o kotle; zobacz stronę Przegląd",
		demand: "Zapotrzebowanie: {demand} (prosi od {demand_on}, przestaje poniżej {demand_off})",
		below: "{lack} poniżej temperatury zadanej (prosi od {wait_on} po {wait_min} min, od {very_cold_on} bez czekania; pomaga od {partial_on})",
		below_no_partial: "{lack} poniżej temperatury zadanej (prosi od {wait_on} po {wait_min} min, od {very_cold_on} bez czekania)",
		at_setpoint: "Ma tyle, ile ustawiono (prosi od {wait_on} po {wait_min} min, od {very_cold_on} bez czekania; pomaga od {partial_on})",
		at_setpoint_no_partial: "Ma tyle, ile ustawiono (prosi od {wait_on} po {wait_min} min, od {very_cold_on} bez czekania)"
	}
};
// src/texts.ts
function we(e, t = "") {
	let n = {};
	for (let [r, i] of Object.entries(e)) typeof i == "string" ? n[`${t}${r}`] = i : Object.assign(n, we(i, `${t}${r}.`));
	return n;
}
var _ = he(we({
	entity: ve,
	issues: ye,
	dashboard: Se
}), { pl: we({
	entity: be,
	issues: xe,
	dashboard: Ce
}) }), { t: Te } = _, v = globalThis, y = v.ShadowRoot && (v.ShadyCSS === void 0 || v.ShadyCSS.nativeShadow) && "adoptedStyleSheets" in Document.prototype && "replace" in CSSStyleSheet.prototype, Ee = Symbol(), De = /* @__PURE__ */ new WeakMap(), Oe = class {
	constructor(e, t, n) {
		if (this._$cssResult$ = !0, n !== Ee) throw Error("CSSResult is not constructable. Use `unsafeCSS` or `css` instead.");
		this.cssText = e, this.t = t;
	}
	get styleSheet() {
		let e = this.o, t = this.t;
		if (y && e === void 0) {
			let n = t !== void 0 && t.length === 1;
			n && (e = De.get(t)), e === void 0 && ((this.o = e = new CSSStyleSheet()).replaceSync(this.cssText), n && De.set(t, e));
		}
		return e;
	}
	toString() {
		return this.cssText;
	}
}, ke = (e) => new Oe(typeof e == "string" ? e : e + "", void 0, Ee), Ae = (e, ...t) => new Oe(e.length === 1 ? e[0] : t.reduce((t, n, r) => t + ((e) => {
	if (!0 === e._$cssResult$) return e.cssText;
	if (typeof e == "number") return e;
	throw Error("Value passed to 'css' function must be a 'css' function result: " + e + ". Use 'unsafeCSS' to pass non-literal values, but take care to ensure page security.");
})(n) + e[r + 1], e[0]), e, Ee), je = (e, t) => {
	if (y) e.adoptedStyleSheets = t.map((e) => e instanceof CSSStyleSheet ? e : e.styleSheet);
	else for (let n of t) {
		let t = document.createElement("style"), r = v.litNonce;
		r !== void 0 && t.setAttribute("nonce", r), t.textContent = n.cssText, e.appendChild(t);
	}
}, Me = y ? (e) => e : (e) => e instanceof CSSStyleSheet ? ((e) => {
	let t = "";
	for (let n of e.cssRules) t += n.cssText;
	return ke(t);
})(e) : e, { is: Ne, defineProperty: Pe, getOwnPropertyDescriptor: Fe, getOwnPropertyNames: Ie, getOwnPropertySymbols: Le, getPrototypeOf: Re } = Object, b = globalThis, ze = b.trustedTypes, Be = ze ? ze.emptyScript : "", Ve = b.reactiveElementPolyfillSupport, x = (e, t) => e, He = {
	toAttribute(e, t) {
		switch (t) {
			case Boolean:
				e = e ? Be : null;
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
}, Ue = (e, t) => !Ne(e, t), We = {
	attribute: !0,
	type: String,
	converter: He,
	reflect: !1,
	useDefault: !1,
	hasChanged: Ue
};
Symbol.metadata ??= Symbol("metadata"), b.litPropertyMetadata ??= /* @__PURE__ */ new WeakMap();
var S = class extends HTMLElement {
	static addInitializer(e) {
		this._$Ei(), (this.l ??= []).push(e);
	}
	static get observedAttributes() {
		return this.finalize(), this._$Eh && [...this._$Eh.keys()];
	}
	static createProperty(e, t = We) {
		if (t.state && (t.attribute = !1), this._$Ei(), this.prototype.hasOwnProperty(e) && ((t = Object.create(t)).wrapped = !0), this.elementProperties.set(e, t), !t.noAccessor) {
			let n = Symbol(), r = this.getPropertyDescriptor(e, n, t);
			r !== void 0 && Pe(this.prototype, e, r);
		}
	}
	static getPropertyDescriptor(e, t, n) {
		let { get: r, set: i } = Fe(this.prototype, e) ?? {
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
		return this.elementProperties.get(e) ?? We;
	}
	static _$Ei() {
		if (this.hasOwnProperty(x("elementProperties"))) return;
		let e = Re(this);
		e.finalize(), e.l !== void 0 && (this.l = [...e.l]), this.elementProperties = new Map(e.elementProperties);
	}
	static finalize() {
		if (this.hasOwnProperty(x("finalized"))) return;
		if (this.finalized = !0, this._$Ei(), this.hasOwnProperty(x("properties"))) {
			let e = this.properties, t = [...Ie(e), ...Le(e)];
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
			for (let e of n) t.unshift(Me(e));
		} else e !== void 0 && t.push(Me(e));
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
		return je(e, this.constructor.elementStyles), e;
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
			let i = (n.converter?.toAttribute === void 0 ? He : n.converter).toAttribute(t, n.type);
			this._$Em = e, i == null ? this.removeAttribute(r) : this.setAttribute(r, i), this._$Em = null;
		}
	}
	_$AK(e, t) {
		let n = this.constructor, r = n._$Eh.get(e);
		if (r !== void 0 && this._$Em !== r) {
			let e = n.getPropertyOptions(r), i = typeof e.converter == "function" ? { fromAttribute: e.converter } : e.converter?.fromAttribute === void 0 ? He : e.converter;
			this._$Em = r;
			let a = i.fromAttribute(t, e.type);
			this[r] = a ?? this._$Ej?.get(r) ?? a, this._$Em = null;
		}
	}
	requestUpdate(e, t, n, r = !1, i) {
		if (e !== void 0) {
			let a = this.constructor;
			if (!1 === r && (i = this[e]), n ??= a.getPropertyOptions(e), !((n.hasChanged ?? Ue)(i, t) || n.useDefault && n.reflect && i === this._$Ej?.get(e) && !this.hasAttribute(a._$Eu(e, n)))) return;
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
S.elementStyles = [], S.shadowRootOptions = { mode: "open" }, S[x("elementProperties")] = /* @__PURE__ */ new Map(), S[x("finalized")] = /* @__PURE__ */ new Map(), Ve?.({ ReactiveElement: S }), (b.reactiveElementVersions ??= []).push("2.1.2");
// node_modules/lit-html/lit-html.js
var Ge = globalThis, Ke = (e) => e, C = Ge.trustedTypes, qe = C ? C.createPolicy("lit-html", { createHTML: (e) => e }) : void 0, Je = "$lit$", w = `lit$${Math.random().toFixed(9).slice(2)}$`, Ye = "?" + w, Xe = `<${Ye}>`, T = document, E = () => T.createComment(""), D = (e) => e === null || typeof e != "object" && typeof e != "function", Ze = Array.isArray, Qe = (e) => Ze(e) || typeof e?.[Symbol.iterator] == "function", O = "[ 	\n\f\r]", k = /<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g, $e = /-->/g, et = />/g, A = RegExp(`>|${O}(?:([^\\s"'>=/]+)(${O}*=${O}*(?:[^ \t\n\f\r"'\`<>=]|("|')|))|$)`, "g"), tt = /'/g, nt = /"/g, rt = /^(?:script|style|textarea|title)$/i, it = (e) => (t, ...n) => ({
	_$litType$: e,
	strings: t,
	values: n
}), j = it(1), at = it(2), M = Symbol.for("lit-noChange"), N = Symbol.for("lit-nothing"), ot = /* @__PURE__ */ new WeakMap(), P = T.createTreeWalker(T, 129);
function st(e, t) {
	if (!Ze(e) || !e.hasOwnProperty("raw")) throw Error("invalid template strings array");
	return qe === void 0 ? t : qe.createHTML(t);
}
var ct = (e, t) => {
	let n = e.length - 1, r = [], i, a = t === 2 ? "<svg>" : t === 3 ? "<math>" : "", o = k;
	for (let t = 0; t < n; t++) {
		let n = e[t], s, c, l = -1, u = 0;
		for (; u < n.length && (o.lastIndex = u, c = o.exec(n), c !== null);) u = o.lastIndex, o === k ? c[1] === "!--" ? o = $e : c[1] === void 0 ? c[2] === void 0 ? c[3] !== void 0 && (o = A) : (rt.test(c[2]) && (i = RegExp("</" + c[2], "g")), o = A) : o = et : o === A ? c[0] === ">" ? (o = i ?? k, l = -1) : c[1] === void 0 ? l = -2 : (l = o.lastIndex - c[2].length, s = c[1], o = c[3] === void 0 ? A : c[3] === "\"" ? nt : tt) : o === nt || o === tt ? o = A : o === $e || o === et ? o = k : (o = A, i = void 0);
		let d = o === A && e[t + 1].startsWith("/>") ? " " : "";
		a += o === k ? n + Xe : l >= 0 ? (r.push(s), n.slice(0, l) + Je + n.slice(l) + w + d) : n + w + (l === -2 ? t : d);
	}
	return [st(e, a + (e[n] || "<?>") + (t === 2 ? "</svg>" : t === 3 ? "</math>" : "")), r];
}, lt = class e {
	constructor({ strings: t, _$litType$: n }, r) {
		let i;
		this.parts = [];
		let a = 0, o = 0, s = t.length - 1, c = this.parts, [l, u] = ct(t, n);
		if (this.el = e.createElement(l, r), P.currentNode = this.el.content, n === 2 || n === 3) {
			let e = this.el.content.firstChild;
			e.replaceWith(...e.childNodes);
		}
		for (; (i = P.nextNode()) !== null && c.length < s;) {
			if (i.nodeType === 1) {
				if (i.hasAttributes()) for (let e of i.getAttributeNames()) if (e.endsWith(Je)) {
					let t = u[o++], n = i.getAttribute(e).split(w), r = /([.?@])?(.*)/.exec(t);
					c.push({
						type: 1,
						index: a,
						name: r[2],
						strings: n,
						ctor: r[1] === "." ? ft : r[1] === "?" ? pt : r[1] === "@" ? mt : I
					}), i.removeAttribute(e);
				} else e.startsWith(w) && (c.push({
					type: 6,
					index: a
				}), i.removeAttribute(e));
				if (rt.test(i.tagName)) {
					let e = i.textContent.split(w), t = e.length - 1;
					if (t > 0) {
						i.textContent = C ? C.emptyScript : "";
						for (let n = 0; n < t; n++) i.append(e[n], E()), P.nextNode(), c.push({
							type: 2,
							index: ++a
						});
						i.append(e[t], E());
					}
				}
			} else if (i.nodeType === 8) {
				if (i.data === Ye) c.push({
					type: 2,
					index: a
				});
				else {
					let e = -1;
					for (; (e = i.data.indexOf(w, e + 1)) !== -1;) c.push({
						type: 7,
						index: a
					}), e += w.length - 1;
				}
			}
			a++;
		}
	}
	static createElement(e, t) {
		let n = T.createElement("template");
		return n.innerHTML = e, n;
	}
};
function F(e, t, n = e, r) {
	if (t === M) return t;
	let i = r === void 0 ? n._$Cl : n._$Co?.[r], a = D(t) ? void 0 : t._$litDirective$;
	return i?.constructor !== a && (i?._$AO?.(!1), a === void 0 ? i = void 0 : (i = new a(e), i._$AT(e, n, r)), r === void 0 ? n._$Cl = i : (n._$Co ??= [])[r] = i), i !== void 0 && (t = F(e, i._$AS(e, t.values), i, r)), t;
}
var ut = class {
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
		let { el: { content: t }, parts: n } = this._$AD, r = (e?.creationScope ?? T).importNode(t, !0);
		P.currentNode = r;
		let i = P.nextNode(), a = 0, o = 0, s = n[0];
		for (; s !== void 0;) {
			if (a === s.index) {
				let t;
				s.type === 2 ? t = new dt(i, i.nextSibling, this, e) : s.type === 1 ? t = new s.ctor(i, s.name, s.strings, this, e) : s.type === 6 && (t = new ht(i, this, e)), this._$AV.push(t), s = n[++o];
			}
			a !== s?.index && (i = P.nextNode(), a++);
		}
		return P.currentNode = T, r;
	}
	p(e) {
		let t = 0;
		for (let n of this._$AV) n !== void 0 && (n.strings === void 0 ? n._$AI(e[t]) : (n._$AI(e, n, t), t += n.strings.length - 2)), t++;
	}
}, dt = class e {
	get _$AU() {
		return this._$AM?._$AU ?? this._$Cv;
	}
	constructor(e, t, n, r) {
		this.type = 2, this._$AH = N, this._$AN = void 0, this._$AA = e, this._$AB = t, this._$AM = n, this.options = r, this._$Cv = r?.isConnected ?? !0;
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
		e = F(this, e, t), D(e) ? e === N || e == null || e === "" ? (this._$AH !== N && this._$AR(), this._$AH = N) : e !== this._$AH && e !== M && this._(e) : e._$litType$ === void 0 ? e.nodeType === void 0 ? Qe(e) ? this.k(e) : this._(e) : this.T(e) : this.$(e);
	}
	O(e) {
		return this._$AA.parentNode.insertBefore(e, this._$AB);
	}
	T(e) {
		this._$AH !== e && (this._$AR(), this._$AH = this.O(e));
	}
	_(e) {
		this._$AH !== N && D(this._$AH) ? this._$AA.nextSibling.data = e : this.T(T.createTextNode(e)), this._$AH = e;
	}
	$(e) {
		let { values: t, _$litType$: n } = e, r = typeof n == "number" ? this._$AC(e) : (n.el === void 0 && (n.el = lt.createElement(st(n.h, n.h[0]), this.options)), n);
		if (this._$AH?._$AD === r) this._$AH.p(t);
		else {
			let e = new ut(r, this), n = e.u(this.options);
			e.p(t), this.T(n), this._$AH = e;
		}
	}
	_$AC(e) {
		let t = ot.get(e.strings);
		return t === void 0 && ot.set(e.strings, t = new lt(e)), t;
	}
	k(t) {
		Ze(this._$AH) || (this._$AH = [], this._$AR());
		let n = this._$AH, r, i = 0;
		for (let a of t) i === n.length ? n.push(r = new e(this.O(E()), this.O(E()), this, this.options)) : r = n[i], r._$AI(a), i++;
		i < n.length && (this._$AR(r && r._$AB.nextSibling, i), n.length = i);
	}
	_$AR(e = this._$AA.nextSibling, t) {
		for (this._$AP?.(!1, !0, t); e !== this._$AB;) {
			let t = Ke(e).nextSibling;
			Ke(e).remove(), e = t;
		}
	}
	setConnected(e) {
		this._$AM === void 0 && (this._$Cv = e, this._$AP?.(e));
	}
}, I = class {
	get tagName() {
		return this.element.tagName;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	constructor(e, t, n, r, i) {
		this.type = 1, this._$AH = N, this._$AN = void 0, this.element = e, this.name = t, this._$AM = r, this.options = i, n.length > 2 || n[0] !== "" || n[1] !== "" ? (this._$AH = Array(n.length - 1).fill(/* @__PURE__ */ new String()), this.strings = n) : this._$AH = N;
	}
	_$AI(e, t = this, n, r) {
		let i = this.strings, a = !1;
		if (i === void 0) e = F(this, e, t, 0), a = !D(e) || e !== this._$AH && e !== M, a && (this._$AH = e);
		else {
			let r = e, o, s;
			for (e = i[0], o = 0; o < i.length - 1; o++) s = F(this, r[n + o], t, o), s === M && (s = this._$AH[o]), a ||= !D(s) || s !== this._$AH[o], s === N ? e = N : e !== N && (e += (s ?? "") + i[o + 1]), this._$AH[o] = s;
		}
		a && !r && this.j(e);
	}
	j(e) {
		e === N ? this.element.removeAttribute(this.name) : this.element.setAttribute(this.name, e ?? "");
	}
}, ft = class extends I {
	constructor() {
		super(...arguments), this.type = 3;
	}
	j(e) {
		this.element[this.name] = e === N ? void 0 : e;
	}
}, pt = class extends I {
	constructor() {
		super(...arguments), this.type = 4;
	}
	j(e) {
		this.element.toggleAttribute(this.name, !!e && e !== N);
	}
}, mt = class extends I {
	constructor(e, t, n, r, i) {
		super(e, t, n, r, i), this.type = 5;
	}
	_$AI(e, t = this) {
		if ((e = F(this, e, t, 0) ?? N) === M) return;
		let n = this._$AH, r = e === N && n !== N || e.capture !== n.capture || e.once !== n.once || e.passive !== n.passive, i = e !== N && (n === N || r);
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
		F(this, e);
	}
}, gt = Ge.litHtmlPolyfillSupport;
gt?.(lt, dt), (Ge.litHtmlVersions ??= []).push("3.3.3");
var _t = (e, t, n) => {
	let r = n?.renderBefore ?? t, i = r._$litPart$;
	if (i === void 0) {
		let e = n?.renderBefore ?? null;
		r._$litPart$ = i = new dt(t.insertBefore(E(), e), e, void 0, n ?? {});
	}
	return i._$AI(e), i;
}, L = globalThis, R = class extends S {
	constructor() {
		super(...arguments), this.renderOptions = { host: this }, this._$Do = void 0;
	}
	createRenderRoot() {
		let e = super.createRenderRoot();
		return this.renderOptions.renderBefore ??= e.firstChild, e;
	}
	update(e) {
		let t = this.render();
		this.hasUpdated || (this.renderOptions.isConnected = this.isConnected), super.update(e), this._$Do = _t(t, this.renderRoot, this.renderOptions);
	}
	connectedCallback() {
		super.connectedCallback(), this._$Do?.setConnected(!0);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._$Do?.setConnected(!1);
	}
	render() {
		return M;
	}
};
R._$litElement$ = !0, R.finalized = !0, L.litElementHydrateSupport?.({ LitElement: R });
var vt = L.litElementPolyfillSupport;
vt?.({ LitElement: R }), (L.litElementVersions ??= []).push("4.2.2");
// src/boiler.ts
function z() {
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
function B(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function yt(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function bt(e) {
	let t = e?.state;
	if (typeof t != "string" || t.trim() === "") return null;
	let n = Number(t);
	return Number.isFinite(n) ? n : null;
}
function xt(e, t) {
	if (t === void 0) return;
	let n = e[t];
	return B(n) && typeof n.state == "string" ? n : void 0;
}
function St(e, t) {
	let n = z(), r = B(e.states) ? e.states : {}, i = _e({
		devices: B(e.devices) ? e.devices : void 0,
		entities: B(e.entities) ? e.entities : void 0
	}, t), a = xt(r, i.byKey.central_boiler_state);
	if (a !== void 0) {
		n.present = !0, (a.state === "on" || a.state === "off") && (n.state = a.state);
		let e = B(a.attributes) ? a.attributes : {};
		n.notReady = e.is_central_boiler_ready === !1;
		let t = B(e.central_boiler_manager) ? e.central_boiler_manager : {};
		t.activation_scheduled === !0 && (n.startsIn = yt(t.delayed_activation_sec)), n.countThreshold = yt(t.nb_active_device_for_boiler_threshold), n.powerThreshold = yt(t.total_power_active_for_boiler_threshold);
	}
	n.count = bt(xt(r, i.byKey.nb_device_active_boiler));
	let o = xt(r, i.byKey.total_power_active_boiler);
	n.power = bt(o);
	let s = B(o?.attributes) ? o.attributes.unit_of_measurement : void 0;
	return n.powerUnit = typeof s == "string" ? s : "", n;
}
var Ct = new Intl.Collator("en");
function wt(e) {
	if (!B(e.states)) return null;
	let t = [], n = !1;
	for (let [r, i] of Object.entries(e.states)) {
		if (!r.startsWith("climate.") || !B(i) || !B(i.attributes)) continue;
		let e = i.attributes.configuration;
		if (!B(e) || typeof e.is_used_by_central_boiler != "boolean" || (n = !0, e.is_used_by_central_boiler !== !0)) continue;
		let a = i.attributes.specific_states;
		if (!B(a) || a.is_device_active !== !0 || a.is_sleeping === !0) continue;
		let o = i.attributes.friendly_name;
		t.push(typeof o == "string" && o.trim() !== "" ? o : r);
	}
	return n ? t.sort((e, t) => Ct.compare(e, t) || (e < t ? -1 : +(e > t))) : null;
}
function Tt(e, t) {
	if (!B(e) || !B(t) || typeof t.entryId != "string" || t.entryId === "") return z();
	let n;
	try {
		n = St(e, t.entryId);
	} catch {
		n = z();
	}
	try {
		n.callers = wt(e);
	} catch {
		n.callers = null;
	}
	return n;
}
// src/answer.ts
var Et = [
	"heat",
	"idle",
	"defer"
], Dt = [
	"none",
	"partial",
	"full",
	"skipped"
], V = class extends Error {
	constructor(e) {
		super(`The answer has no usable ${e}`), this.part = e, this.name = "IncompleteAnswer";
	}
};
function H(e) {
	return typeof e == "object" && !!e && !Array.isArray(e);
}
function U(e) {
	return typeof e == "number" && Number.isFinite(e) ? e : null;
}
function W(e) {
	return typeof e == "string" ? e : null;
}
function G(e, t) {
	if (!(t in e)) throw new V(t);
	return e[t];
}
function Ot(e) {
	if (!H(e)) throw new V("zones");
	let t = e.id, n = e.title;
	if (typeof t != "string" || typeof n != "string") throw new V("zones");
	let r = typeof e.state == "string" && Dt.includes(e.state) ? e.state : null;
	return {
		id: t,
		title: n.trim() === "" ? t : n,
		state: r,
		role: W(e.role),
		rule: W(e.rule),
		blocked: W(e.blocked),
		problem: W(e.problem),
		alone: e.alone === !0,
		demand: U(e.demand),
		shortfall: U(e.shortfall),
		waiting_min: U(e.waiting_min)
	};
}
function kt(e) {
	let t = H(e) ? e : {}, n = {};
	if (H(t.placeholders)) for (let [e, r] of Object.entries(t.placeholders)) (typeof r == "string" || typeof r == "number" && Number.isFinite(r)) && (n[e] = r);
	return {
		id: W(t.id) ?? "",
		key: W(t.key) ?? "",
		placeholders: n
	};
}
function At(e) {
	if (e === null) return null;
	if (!H(e)) throw new V("house");
	return {
		requests: U(e.requests),
		power_w: U(e.power_w)
	};
}
function jt(e) {
	if (!H(e)) throw new V("limits");
	return {
		call_on: U(e.call_on),
		call_off: U(e.call_off),
		power_on_w: U(e.power_on_w),
		power_off_w: U(e.power_off_w),
		demand_on: U(e.demand_on),
		demand_off: U(e.demand_off),
		wait_on: U(e.wait_on),
		wait_min: U(e.wait_min),
		very_cold_on: U(e.very_cold_on),
		partial_on: U(e.partial_on)
	};
}
function Mt(e, t) {
	let n = G(e, t);
	if (!Array.isArray(n)) throw new V(t);
	return n;
}
function Nt(e, t) {
	let n = G(e, t);
	if (typeof n != "string") throw new V(t);
	return n;
}
function Pt(e) {
	if (!H(e)) throw new V("answer");
	let t = G(e, "answer");
	if (typeof t != "string" || !Et.includes(t)) throw new V("answer");
	return {
		answer: t,
		reason: Nt(e, "reason"),
		control: Nt(e, "control"),
		unit: Nt(e, "unit"),
		zones: Mt(e, "zones").map(Ot),
		others: Mt(e, "others").filter((e) => typeof e == "string"),
		issues: Mt(e, "issues").map(kt),
		house: At(G(e, "house")),
		limits: jt(G(e, "limits"))
	};
}
// src/poll.ts
var Ft = "vtherm_fine_grained_demand/dashboard", It = 3e4, Lt = ["not_running", "unknown_command"];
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
	constructor(e) {
		this.host = e, this.shown = { kind: "loading" }, this.connected = !1, this.started = !1, this.latest = 0, this.applied = 0, this.onVisibility = () => {
			globalThis.document?.visibilityState === "visible" && this.expire();
		}, e.addController(this);
	}
	hostConnected() {
		this.connected = !0, this.timer === void 0 && (this.timer = setInterval(() => void this.tick(), It)), globalThis.document?.addEventListener("visibilitychange", this.onVisibility), this.host.hass !== void 0 && this.begin();
	}
	hostDisconnected() {
		this.connected = !1, this.started = !1, this.firstAskAt = void 0, globalThis.document?.removeEventListener("visibilitychange", this.onVisibility), this.timer !== void 0 && clearInterval(this.timer), this.timer = void 0, this.latest += 1, this.applied = this.latest;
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
		t === void 0 || Date.now() - t <= 9e4 || this.show({ kind: "unreadable" });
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
			this.applied = t;
			let n = Rt(e);
			if (typeof n == "string" && Lt.includes(n)) this.last = void 0, this.goodAt = void 0, this.show({ kind: "not_running" });
			else {
				let e = this.last !== void 0 && this.goodAt !== void 0 && Date.now() - this.goodAt <= 9e4;
				this.show(e && this.last !== void 0 ? this.last : { kind: "unreadable" });
			}
			return;
		}
		!this.connected || t < this.applied || (this.applied = t, this.last = n, this.goodAt = Date.now(), this.show(n));
	}
	show(e) {
		this.shown = e, this.host.requestUpdate();
	}
}, Bt = [
	"counted",
	"power_only",
	"closed",
	"opening",
	"opening_unknown",
	"joins",
	"quiet"
], K = "—", Vt = /\{\w+\}/, Ht = "entity.sensor.zone_request.state_attributes.rule.state.", Ut = "entity.sensor.zone_request.state_attributes.problem.state.";
function Wt(e, t, n) {
	let r = e(t, n);
	return r === t || Vt.test(r) ? null : r;
}
function Gt(e) {
	try {
		return Intl.getCanonicalLocales(e)[0] ?? "en";
	} catch (e) {
		if (e instanceof RangeError) return "en";
		throw e;
	}
}
function q(e, t, n, r = 0) {
	let i = new Intl.NumberFormat(Gt(t), {
		minimumFractionDigits: r,
		maximumFractionDigits: n,
		useGrouping: !1
	}).format(e);
	return /^-0([.,]0+)?$/.test(i) ? i.slice(1) : i;
}
function J(e, t, n, r = 0) {
	return e === null ? K : q(e, t, n, r);
}
function Kt(e, t) {
	return e === null ? K : `${q(e, t, 0)}%`;
}
function Y(e, t, n, r, i = 0) {
	return e === null ? K : `${q(e, n, r, i)} ${t}`.trim();
}
function qt(e, t) {
	return t === null || t === "none" ? null : Wt(e, `${Ht}${t}`) ?? e("dashboard.rule_unknown");
}
function Jt(e, t) {
	return Wt(e, `${Ut}${t}`) ?? e("dashboard.problem_unknown");
}
function Yt(e, t, n) {
	return Wt(e, `issues.${t}.title`, n) ?? e("dashboard.repair_unknown");
}
function X(e, t, n) {
	return {
		icon: e,
		text: n,
		tone: t
	};
}
function Xt(e, t) {
	let n = t(`dashboard.${e.kind}`);
	return e.kind === "not_running" ? X("warning", "warning", n) : X("unknown", "unknown", n);
}
function Zt(e) {
	return {
		counted: e.filter((e) => e.role === "counted" || e.role === "power_only"),
		closed: e.filter((e) => e.role === "closed"),
		opening: e.filter((e) => e.role === "opening"),
		openingUnknown: e.filter((e) => e.role === "opening_unknown"),
		joining: e.filter((e) => e.role === "joins" && (e.state === "full" || e.state === "partial")),
		unreadable: e.filter((e) => e.role === "unreadable")
	};
}
function Qt(e, t, n, r) {
	return e.shortfall === null ? K : e.shortfall <= 0 ? n("dashboard.house.zones.at_setpoint") : n("dashboard.house.zones.below", { lack: Y(e.shortfall, t.unit, r, 2, 1) });
}
function $t(e, t) {
	return e.role === "power_only" ? t("dashboard.house.zones.power_only") : qt(t, e.rule) ?? K;
}
function en(e, t, n) {
	let r = e.reason, i = r === "evaluation_failed", a = r === "vt_not_readable";
	if (e.answer === "heat") {
		let e = n(r === "requests" || r === "held" || r === "power" ? `dashboard.house.why.${r}` : i ? "dashboard.house.why.last_failed" : a ? "dashboard.house.why.last_blind" : "dashboard.house.why.unknown");
		return {
			head: X("flame", "heat", n("dashboard.house.head.heat")),
			why: e
		};
	}
	if (e.answer === "idle") {
		if (r === "no_requests" && t === "none") return {
			head: X("pause", "idle", n("dashboard.house.head.no_heat")),
			why: n("dashboard.house.why.no_requests")
		};
		let o = r === "no_requests", s;
		s = n(o ? `dashboard.house.why.${t === "unreadable" ? "none_readable_asks" : "too_little"}` : r === "no_opening" || r === "opening_unknown" || r === "too_weak" || r === "only_joining" ? `dashboard.house.why.${r}` : r === "no_zone_data" ? e.zones.length > 0 ? "dashboard.house.why.no_zone_data" : "dashboard.house.why.no_zone" : i ? "dashboard.house.why.last_failed" : a ? "dashboard.house.why.last_blind" : "dashboard.house.why.unknown");
		let c = o || r === "only_joining";
		return {
			head: X(c ? "pause" : "warning", c ? "idle" : "warning", n("dashboard.house.head.not_called")),
			why: s
		};
	}
	let o;
	return o = n(i ? "dashboard.house.why.defer_failed" : a ? "dashboard.house.why.defer_blind" : r === "bad_params" ? "dashboard.house.why.defer_bad_params" : r === "no_clock" ? "dashboard.house.why.defer_no_clock" : "dashboard.house.why.defer_other"), {
		head: X("unknown", "unknown", n("dashboard.house.head.defer")),
		why: o
	};
}
function tn(e, t) {
	switch (e) {
		case "active": return X("check", "idle", t("dashboard.house.control.active"));
		case "waiting": return X("unknown", "unknown", t("dashboard.house.control.waiting"));
		case "unsupported":
		case "taken":
		case "not_configured": return X("warning", "warning", t(`dashboard.house.control.${e}`));
		default: return X("unknown", "unknown", t("dashboard.house.control.unknown"));
	}
}
function nn(e, t, n) {
	let r = [];
	if (e.state === "on" ? r.push(X("flame", "heat", t("dashboard.house.boiler.on"))) : e.state === "off" ? r.push(X("pause", "idle", t("dashboard.house.boiler.off"))) : r.push(X("unknown", "unknown", t("dashboard.house.boiler.unknown"))), e.notReady && r.push(X("warning", "warning", t("dashboard.house.boiler.not_ready"))), e.startsIn !== null && e.startsIn > 0) {
		let i = q(Math.round(e.startsIn), n, 0);
		r.push(X("pause", "idle", t("dashboard.house.boiler.starts_in", { n: i })));
	}
	return r;
}
function rn(e, t, n, r) {
	let i = [n("dashboard.house.limits.requests", {
		requests: J(e.requests, r, 2),
		call_on: J(t.call_on, r, 2),
		call_off: J(t.call_off, r, 2)
	}), n("dashboard.house.limits.weights")];
	return t.power_on_w !== null && i.push(n("dashboard.house.limits.power", {
		power: J(e.power_w, r, 0),
		on: J(t.power_on_w, r, 0),
		off: J(t.power_off_w, r, 0)
	})), i;
}
function an(e, t, n) {
	let r = [];
	e.countThreshold !== null && e.countThreshold > 0 && r.push(t("dashboard.house.vt_limits.devices", {
		count: J(e.count, n, 0),
		n: q(e.countThreshold, n, 2)
	})), e.powerThreshold !== null && e.powerThreshold > 0 && r.push(t("dashboard.house.vt_limits.power", {
		p: e.power === null ? K : `${q(e.power, n, 2)} ${e.powerUnit}`.trim(),
		m: q(e.powerThreshold, n, 2)
	}));
	let i = t("dashboard.house.vt_limits.head");
	return X("warning", "warning", r.length === 0 ? i : `${i}: ${r.join("; ")}`);
}
function on(e, t) {
	return Array.isArray(e.callers) ? e.callers.length === 0 ? t("dashboard.house.vt_callers.none") : t("dashboard.house.vt_callers.heating", { names: e.callers.join(", ") }) : null;
}
function sn(e, t, n, r) {
	let i = nn(t, n, r);
	if (e.kind !== "view") return {
		repairs: [],
		head: Xt(e, n),
		why: null,
		decides: null,
		boiler: i,
		limits: [],
		vtLimits: e.kind === "not_running" && t.present ? an(t, n, r) : null,
		vtCallers: e.kind === "not_running" && t.present ? on(t, n) : null,
		zones: null
	};
	let a = e.view, o = a.reason === "evaluation_failed" ? null : Zt(a.zones), s = "none";
	o !== null && (o.counted.length + o.closed.length + o.opening.length + o.openingUnknown.length + o.joining.length > 0 ? s = "some" : o.unreadable.length > 0 && (s = "unreadable"));
	let { head: c, why: l } = en(a, s, n), u = a.control === "active" || a.control === "waiting", d = a.house !== null && a.control === "active" && a.answer !== "defer", f = a.control === "unsupported" || a.answer === "defer" && u;
	return {
		repairs: a.issues.map((e) => Yt(n, e.key, e.placeholders)),
		head: c,
		why: l,
		decides: a.answer === "defer" && a.control === "active" ? null : tn(a.control, n),
		boiler: i,
		limits: d && a.house !== null ? rn(a.house, a.limits, n, r) : [],
		vtLimits: f && t.present ? an(t, n, r) : null,
		vtCallers: f && t.present ? on(t, n) : null,
		zones: o === null ? null : {
			counted: o.counted.map((e) => ({
				title: e.title,
				rule: $t(e, n),
				lack: Qt(e, a, n, r)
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
function cn(e, t, n, r) {
	let i = t.limits, a = n("dashboard.zone.demand", {
		demand: Kt(e.demand, r),
		demand_on: Kt(i.demand_on, r),
		demand_off: Kt(i.demand_off, r)
	}), o = e.shortfall !== null && e.shortfall <= 0, s = {
		lack: Y(e.shortfall, t.unit, r, 2, 1),
		wait_on: Y(i.wait_on, t.unit, r, 2),
		wait_min: J(i.wait_min, r, 0),
		very_cold_on: Y(i.very_cold_on, t.unit, r, 2),
		partial_on: Y(i.partial_on, t.unit, r, 2)
	}, c = i.partial_on !== null;
	return [a, n(`dashboard.zone.${o ? "at_setpoint" : "below"}${c ? "" : "_no_partial"}`, s)];
}
function ln(e, t, n, r) {
	let i = e.state === "partial" || e.state === "full", a = {
		rule: !1,
		cooler: !1,
		counted: !1
	};
	if (e.role === "opening" && i) return {
		head: X("pause", "idle", n("dashboard.zone.opening_asks")),
		...a,
		rule: !0
	};
	if (e.role === "closed" || e.role === "opening_unknown") {
		let t = e.role === "closed";
		return i ? {
			head: X("warning", "warning", n(`dashboard.zone.${t ? "closed_asks" : "unknown_asks"}`)),
			...a,
			rule: !0
		} : {
			head: X("pause", "idle", n(`dashboard.zone.${t ? "closed_power" : "unknown_power"}`)),
			...a
		};
	}
	if (e.role === "joins") return i ? {
		head: X("pause", "idle", n("dashboard.zone.joins")),
		...a,
		rule: !0
	} : {
		head: X("pause", "idle", n("dashboard.zone.joins_none")),
		...a
	};
	if (e.role === "power_only") return {
		head: X("flame", "heat", n("dashboard.zone.power_only")),
		...a
	};
	if (e.state === "full") return {
		head: X("flame", "heat", n("dashboard.zone.full")),
		rule: !0,
		cooler: !1,
		counted: !0
	};
	if (e.state === "partial") return {
		head: X("flame", "heat", n(`dashboard.zone.${t.answer === "heat" ? "partial_heat" : "partial_other"}`)),
		rule: !0,
		cooler: !0,
		counted: !0
	};
	if (e.waiting_min !== null) return {
		head: X("pause", "idle", n("dashboard.zone.waiting", { n: q(e.waiting_min, r, 0) })),
		...a
	};
	let o = e.shortfall !== null, s = e.demand !== null, c = "not_enough";
	return o && s ? c = "not_enough_both" : o ? c = "not_enough_close" : s && (c = "not_enough_demand"), {
		head: X("pause", "idle", n(`dashboard.zone.${c}`)),
		...a
	};
}
function un(e, t, n, r) {
	if (e.kind !== "view") return {
		head: Xt(e, n),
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
	if (i.reason === "evaluation_failed") return o(X("unknown", "unknown", n("dashboard.zone.failed")));
	let s = i.zones.find((e) => e.id === t);
	if (s === void 0) return i.others.includes(t) ? o(X("pause", "idle", n("dashboard.zone.others"))) : o(X("unknown", "unknown", n("dashboard.zone.neither")));
	if (s.state === null || s.role === "unreadable") {
		let e = s.problem === null ? [] : [Jt(n, s.problem)];
		return {
			head: X("unknown", "unknown", n("dashboard.zone.unknown")),
			why: e,
			limits: [],
			note: a
		};
	}
	if (s.state === "skipped") return o(X("pause", "idle", n(`dashboard.zone.${s.blocked === "zone_off" ? "off" : s.blocked === "window_open" ? "window_open" : "skipped"}`)));
	if (s.role === null || !Bt.includes(s.role)) return {
		head: X("unknown", "unknown", n("dashboard.zone.role_unknown")),
		why: [],
		limits: [],
		note: a
	};
	let c = ln(s, i, n, r), l = [];
	if (c.rule) {
		let e = qt(n, s.rule);
		e !== null && l.push(e);
	}
	return c.cooler && s.waiting_min !== null && l.push(n("dashboard.zone.cooler", { n: q(s.waiting_min, r, 0) })), c.counted && s.alone && l.push(n("dashboard.zone.double")), {
		head: c.head,
		why: l,
		limits: cn(s, i, n, r),
		note: a
	};
}
// src/widgets.ts
var dn = "vtherm-fine-grained-demand-house", fn = "vtherm-fine-grained-demand-zone", pn = "/config/repairs", mn = {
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
function hn(e) {
	return j`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${(mn[e] ?? mn.unknown ?? []).map((e) => at`<path d=${e}></path>`)}</svg>`;
}
function Z(e, t = "") {
	return j`<div class="line ${e.tone} ${t}">${hn(e.icon)}<span class="text">${e.text}</span></div>`;
}
var gn = Ae`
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
`;
function Q(e, t) {
	return t?.language || e || _.language;
}
function _n(e) {
	return (t, n) => _.resolve(e, t, n);
}
var vn = class extends R {
	static {
		this.properties = {
			narrow: { attribute: !1 },
			language: { attribute: !1 },
			central: { attribute: !1 }
		};
	}
	constructor() {
		super(), this.vt = Tt(void 0, void 0), this.vtKey = "", this.poll = new zt(this), this.narrow = !1, this.language = void 0, this.central = void 0;
	}
	get hass() {
		return this.current;
	}
	set hass(e) {
		let t = Q(this.language, this.current);
		this.current = e, Q(this.language, e) !== t && this.requestUpdate(), this.readBoiler(!0), this.poll.begin();
	}
	readBoiler(e) {
		let t = Tt(this.current, this.central), n = JSON.stringify(t);
		n !== this.vtKey && (this.vt = t, this.vtKey = n, e && this.requestUpdate());
	}
	willUpdate(e) {
		e.has("central") && this.readBoiler(!1);
	}
	render() {
		let e = Q(this.language, this.current), t = _n(e), n = this.poll.shown, r = sn(n, this.vt, t, e), i = r.zones;
		return j`
      <h3>${t("dashboard.house.title")}</h3>
      <div class="stack">
        ${r.repairs.map((e) => j`<a class="repair" href=${pn}>${Z({
			icon: "warning",
			text: e,
			tone: "warning"
		})}</a>`)}
        ${Z(r.head, "head")}
        ${r.why === null ? N : j`<p class="why">${r.why}</p>`}
        ${r.decides === null ? N : Z(r.decides, "small")}
        ${r.boiler.map((e) => Z(e, "small"))}
        ${r.limits.map((e) => j`<p class="grey small">${e}</p>`)}
        ${r.vtLimits === null ? N : Z(r.vtLimits, "small")}
        ${r.vtCallers === null ? N : j`<p class="grey small">${r.vtCallers}</p>`}
        ${i === null ? n.kind === "view" ? j`<p class="grey small">${t("dashboard.house.zones.not_checked")}</p>` : N : j`
              <h4>${t("dashboard.house.zones.counted", {
			n: i.counted.length,
			m: i.total
		})}</h4>
              <ul class=${this.narrow ? "rows narrow" : "rows"}>
                ${i.counted.map((e) => j`<li>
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
		return t.length === 0 ? N : j`<p class="grey small">${e}: ${t.join(", ")}</p>`;
	}
	static {
		this.styles = gn;
	}
}, yn = class extends R {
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
		let t = Q(this.language, this.current);
		this.current = e, Q(this.language, e) !== t && this.requestUpdate(), this.poll.begin();
	}
	render() {
		let e = Q(this.language, this.current), t = _n(e), n = un(this.poll.shown, this.thermostatId, t, e);
		return j`
      <h3>${t("dashboard.zone.title")}</h3>
      <div class="stack">
        ${Z(n.head, "head")}
        ${n.why.map((e) => j`<p class="why">${e}</p>`)}
        ${n.limits.map((e) => j`<p class="grey small">${e}</p>`)}
        ${n.note === null ? N : j`<p class="grey small">${n.note}</p>`}
      </div>
    `;
	}
	static {
		this.styles = gn;
	}
}, $ = "vtherm_fine_grained_demand", bn = `${$}.widget.house`, xn = `${$}.widget.zone`, Sn = `${$}.remove.boiler_power`, Cn = "core_central_boiler.widget.boiler", wn = "core_central_boiler.widget.boiler_power", Tn = "core_central_boiler.widget.thermostat", En = {
	id: $,
	translations: _,
	contributions: {
		global_widget: [{
			id: bn,
			component: dn,
			size: { columns: "full" },
			placement: { replace: Cn }
		}, {
			id: Sn,
			placement: { remove: wn }
		}],
		thermostat_widget: [{
			id: xn,
			component: fn,
			size: {
				columns: 1,
				rows: 2
			},
			placement: { replace: Tn }
		}]
	}
};
function Dn() {
	customElements.get("vtherm-fine-grained-demand-house") || customElements.define(dn, vn), customElements.get("vtherm-fine-grained-demand-zone") || customElements.define(fn, yn);
}
Dn(), le(En);
export { bn as HOUSE_ID, $ as PLUGIN_ID, Sn as REMOVE_BOILER_POWER_ID, Cn as VT_BOILER_ID, wn as VT_BOILER_POWER_ID, Tn as VT_THERMOSTAT_ID, xn as ZONE_ID, Dn as defineElements, En as definition };
