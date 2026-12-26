// The VTherm Dashboard's own frontend on a fake Home Assistant, for the browser tests only (plan H §8;
// adapted from another project of the owner's, with their consent). It builds what
// the dashboard reads and the plugin's widgets read: Versatile Thermostat's central configuration and
// four thermostats with their states and its central boiler's entities, Home Assistant's registries,
// the dashboard's own commands, and the plugin's one command, answered as the case says (cases.js).
// Home Assistant's own elements are stood in for first (ha-stand-ins.js), so the dashboard takes the
// paths it takes in Home Assistant. It then loads the dashboard's module from the unpacked release and
// mounts its panel as Home Assistant's `panel_custom` does: an element given `hass`, `narrow`, `route`
// and `panel`.
//
// Generic sample values only — no real installation. A command nobody answers here is refused as
// Home Assistant refuses it, and listed in `window.harness.unknown` for the tests to report.

import { STATE_TWEAKS, THERMOSTATS, allOffAnswer, caseOf, historyOfCase, manyAnswer } from "./cases.js";
import { SETTINGS_COMMAND, SETTINGS_SAVE_COMMAND, newSettingsState, settingsCommand } from "./settings-cases.js";
import { defineStandIns } from "./ha-stand-ins.js";

const DASHBOARD_MODULE = "/vtherm_dashboard_static/vtherm-dashboard.js";
const VT = "versatile_thermostat";
const PLUGIN = "vtherm_fine_grained_demand";
/** The plugin's one websocket command (`websocket_api.py`, `COMMAND`). */
const COMMAND = `${PLUGIN}/dashboard`;
/** Its second one, the record of the last 24 hours (`history.py`, `COMMAND`), asked by the tab's page. */
const HISTORY = `${PLUGIN}/history`;

const CENTRAL = { id: "vt_central", device: "device_vt_central", name: "Central configuration" };

const state = (entity_id, value, attributes = {}) => ({
  entity_id,
  state: value,
  attributes,
  last_changed: new Date(Date.now() - 3600_000).toISOString(),
  last_updated: new Date(Date.now() - 60_000).toISOString(),
  context: { id: "", parent_id: null, user_id: null },
});

/** Versatile Thermostat's states: the central mode, its central boiler with the attributes its own
 * tile reads, the count of active devices and their power, each thermostat's climate and switch. */
function vtStates(boiler) {
  const states = [
    state("select.central_mode", "Auto", { options: ["Auto", "Stopped", "Heat only", "Cool only", "Frost protection"], friendly_name: "Central mode" }),
    state("binary_sensor.central_boiler", boiler.state, {
      friendly_name: "Central boiler",
      device_class: "running",
      is_central_boiler_configured: true,
      is_central_boiler_ready: boiler.ready,
      central_boiler_manager: {
        activation_scheduled: false,
        delayed_activation_sec: 0,
        nb_active_device_for_boiler_threshold: boiler.countThreshold,
        total_power_active_for_boiler_threshold: boiler.powerThreshold,
      },
    }),
    state("sensor.nb_device_active_for_boiler", String(boiler.count), { friendly_name: "Active devices for boiler" }),
    state("sensor.total_power_active_for_boiler", String(boiler.power), { unit_of_measurement: "kW", friendly_name: "Total power active for boiler" }),
  ];
  for (const t of THERMOSTATS) {
    const tweak = STATE_TWEAKS[t.id] ?? {};
    states.push(
      state(t.climate, tweak.state ?? "heat", {
        friendly_name: t.name,
        hvac_modes: ["heat", "off"],
        hvac_action: t.action,
        current_temperature: t.temperature,
        temperature: t.target,
        min_temp: 7,
        max_temp: 35,
        target_temp_step: 0.1,
        preset_modes: ["none", "frost", "eco", "comfort", "boost"],
        preset_mode: "comfort",
        supported_features: 401,
        power_percent: t.power,
        is_device_active: t.action === "heating",
        is_used_by_central_boiler: t.id !== "entry-garage",
        // As Versatile Thermostat 13.0.2 publishes it, where the plugin's widget reads who is heating.
        configuration: { is_used_by_central_boiler: t.id !== "entry-garage" },
        specific_states: {
          is_on: true,
          is_device_active: t.action === "heating",
          is_sleeping: false,
          messages: tweak.messages ?? [],
          device_actives: t.action === "heating" ? [t.switch] : [],
        },
      }),
      state(t.switch, t.action === "heating" ? "on" : "off", { friendly_name: `${t.name} heater` }),
    );
  }
  return Object.fromEntries(states.map((s) => [s.entity_id, s]));
}

/** Home Assistant's registries as the frontend holds them (`hass.entities`, `hass.devices`,
 * `hass.areas`, `hass.floors`): Versatile Thermostat's devices named by their config entry, with the
 * translation keys its own entities carry (the widget finds the central boiler's by them). */
function registries() {
  const devices = {
    [CENTRAL.device]: { id: CENTRAL.device, name: CENTRAL.name, identifiers: [[VT, CENTRAL.id]], area_id: null, manufacturer: "JMCOLLIN", model: "Versatile Thermostat", config_entries: [CENTRAL.id] },
  };
  const entities = {};
  const add = (entity_id, device_id, platform, extra = {}) => {
    entities[entity_id] = { entity_id, device_id, platform, labels: [], area_id: null, ...extra };
  };
  add("select.central_mode", CENTRAL.device, VT);
  add("binary_sensor.central_boiler", CENTRAL.device, VT, { translation_key: "central_boiler_state" });
  add("sensor.nb_device_active_for_boiler", CENTRAL.device, VT, { translation_key: "nb_device_active_boiler" });
  add("sensor.total_power_active_for_boiler", CENTRAL.device, VT, { translation_key: "total_power_active_boiler" });
  for (const t of THERMOSTATS) {
    devices[`device_${t.id}`] = { id: `device_${t.id}`, name: t.name, identifiers: [[VT, t.id]], area_id: t.area, manufacturer: "JMCOLLIN", model: "Versatile Thermostat", config_entries: [t.id] };
    add(t.climate, `device_${t.id}`, VT);
    add(t.switch, null, "demo", { area_id: t.area });
  }
  const areas = Object.fromEntries(
    THERMOSTATS.map((t) => [t.area, { area_id: t.area, name: t.name, floor_id: "ground_floor", icon: null, picture: null, aliases: [], labels: [] }]),
  );
  const floors = { ground_floor: { floor_id: "ground_floor", name: "Ground floor", level: 0, icon: null, aliases: [] } };
  return { entities, devices, areas, floors };
}

function refuse(code, message) {
  return Promise.reject({ code, message });
}

/** The dashboard's own commands (its websocket_api.py), answered as they are for the entries above:
 * the plugin list from the tests' server, the thermostats, their configuration and presets. */
function dashboardCommands(plugins) {
  const location = (t) => ({ device_id: `device_${t.id}`, climate_entity_id: t.climate, area_id: t.area, area_name: t.name, floor_name: "Ground floor", floor_level: 0 });
  const config = (id) => {
    if (id === CENTRAL.id) {
      return {
        id, name: CENTRAL.name, type: "central", version: 2, minor_version: 6, read_only: false, read_only_reason: null,
        values: {
          name: CENTRAL.name, thermostat_type: "thermostat_central_config", outdoor_temperature_sensor_entity_id: "sensor.outdoor",
          use_central_boiler_feature: true, central_boiler_activation_service: "input_boolean/turn_on/input_boolean.vt_boiler",
          central_boiler_deactivation_service: "input_boolean/turn_off/input_boolean.vt_boiler", central_boiler_activation_delay_sec: 0,
          tpi_coef_int: 0.6, tpi_coef_ext: 0.01, minimal_activation_delay: 10, minimal_deactivation_delay: 0,
        },
      };
    }
    const t = THERMOSTATS.find((found) => found.id === id);
    if (!t) return undefined;
    return {
      id, name: t.name, type: "over_switch", version: 2, minor_version: 6, read_only: false, read_only_reason: null,
      values: {
        name: t.name, thermostat_type: "thermostat_over_switch", temperature_sensor_entity_id: `sensor.${t.area}_temperature`,
        cycle_min: 5, underlying_entity_ids: [t.switch], proportional_function: "tpi", use_main_central_config: true,
        use_tpi_central_config: true, use_presets_central_config: true, is_used_by_central_boiler: t.id !== "entry-garage",
      },
    };
  };
  return {
    "vtherm_dashboard/get_ui_plugins": () => plugins,
    "vtherm_dashboard/get_thermostats": () => ({
      thermostats: THERMOSTATS.map((t) => ({ id: t.id, name: t.name, type: "over_switch", read_only: false, ...location(t) })),
      has_central_config: true,
      central_config_id: CENTRAL.id,
      supported_config_version: [2, 6],
      supported_vtherm_versions: ">=13.0,<14.0",
    }),
    "vtherm_dashboard/get_config": (message) => config(message.entry_id) ?? refuse("not_found", "No Versatile Thermostat configuration has this identifier"),
    "vtherm_dashboard/get_central_config": () => config(CENTRAL.id),
    "vtherm_dashboard/get_presets": () => ({ presets: [] }),
    // Home Assistant's own, for the curves of the dashboard's thermostat page: no history here.
    "history/history_during_period": () => ({}),
  };
}

/** The plugin's command, as the case says: a shared answer (the files the Python tests compare the
 * command with), the generated one, or a refusal. */
function pluginCommand(harness, caseName) {
  const found = caseOf(caseName);
  if (found === undefined) throw new Error(`No such case: ${caseName}`);
  return async () => {
    if (found.error) return refuse(found.error.code, found.error.message);
    if (found.generate === "many") return manyAnswer();
    if (found.generate === "all_off") return allOffAnswer();
    const response = await fetch(`/e2e/fixtures/${found.fixture}.json`);
    if (!response.ok) {
      harness.unknown.push(`${COMMAND} (no shared answer ${found.fixture}.json)`);
      return refuse("unknown_command", `No shared answer: ${found.fixture}`);
    }
    return response.json();
  };
}

/** Mounts the dashboard's panel on the fake Home Assistant. */
export async function mount({ lang, dark, caseName, settingsCase = "plain", withoutPlugin = false }) {
  const found = caseOf(caseName);
  // What the tests read: the commands asked, those nobody answers, those the plugin's command refused,
  // the settings commands' whole messages, how many await an answer, and the Home Assistant elements stood in for.
  const harness = (window.harness = { unknown: [], asked: [], refused: [], messages: [], pending: 0, standIns: [] });
  const settings = newSettingsState();
  // Before anything draws: the dashboard reads once which are defined.
  harness.standIns = defineStandIns();
  const listed = await (await fetch("/e2e/ui-plugins.json")).json();
  // `withoutPlugin`: the plugin is not declared to the dashboard (removed or not loaded), as on a page
  // loaded anew without it: the dashboard's own tiles are there as they were.
  const plugins = withoutPlugin ? { ...listed, plugins: listed.plugins.filter((one) => one.id !== PLUGIN) } : listed;
  const own = dashboardCommands(plugins);
  const ours = pluginCommand(harness, caseName);
  const answer = async (message) => {
    const type = String(message.type);
    harness.asked.push(type);
    if (type in own) return own[type](message);
    if (type === COMMAND) {
      try {
        return await ours(message);
      } catch (error) {
        harness.refused.push(String(error?.code ?? error));
        throw error;
      }
    }
    // The settings page's two commands, on made-up settings kept for as long as the page is open.
    if (type === SETTINGS_COMMAND || type === SETTINGS_SAVE_COMMAND) {
      harness.messages.push(message);
      return settingsCommand(message, settings, settingsCase, lang);
    }
    // The tab's record: only the cases that have one answer it; for the others the command is unknown, as
    // in a Home Assistant where the plugin's second command is not registered.
    if (type === HISTORY && found.history !== undefined) {
      try {
        const record = historyOfCase(caseName, Math.floor(Date.now() / 1000));
        if (record.error) return await refuse(record.error.code, record.error.message);
        return record;
      } catch (error) {
        harness.refused.push(String(error?.code ?? error));
        throw error;
      }
    }
    harness.unknown.push(type);
    return refuse("unknown_command", `Unknown command: ${type}`);
  };
  const callWS = async (message) => {
    harness.pending += 1;
    try {
      return await answer(message);
    } finally {
      harness.pending -= 1;
    }
  };
  const hass = {
    ...registries(),
    states: vtStates(found.boiler),
    language: lang,
    locale: { language: lang, number_format: "language", time_format: "language", first_weekday: "language" },
    selectedLanguage: lang,
    themes: { darkMode: dark },
    config: { state: "RUNNING", version: "2026.11.3", unit_system: { temperature: "°C" }, components: ["frontend", VT, "vtherm_dashboard", PLUGIN] },
    user: { id: "harness", name: "Harness", is_admin: true, is_owner: true },
    connection: { addEventListener() {}, removeEventListener() {} },
    callWS,
    callService: async () => undefined,
  };
  await import(`${DASHBOARD_MODULE}?v=${plugins.dashboard_version}`);
  const panel = document.createElement("vtherm-dashboard-panel");
  // As Home Assistant's frontend sizes its panels: narrow below 870 px.
  panel.narrow = window.innerWidth < 870;
  panel.route = { prefix: "/vtherm", path: location.pathname.slice("/vtherm".length) };
  panel.panel = { url_path: "vtherm", component_name: "custom", config: {} };
  document.body.append(panel);
  panel.hass = hass;
}
