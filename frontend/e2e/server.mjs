// The browser tests' server (plan H §8; adapted from Smart Boiler's, its own file, copied with the
// owner's consent): a small static server on 127.0.0.1, on a free port, started and stopped by the
// tests (run.mjs). It serves what Home Assistant would, at Home Assistant's addresses:
//
// - the plugin's built module from custom_components/vtherm_fine_grained_demand/frontend/ at the
//   address dashboard.py gives (`STATIC_URL`);
// - the VTherm Dashboard's released frontend, unpacked by scripts/bootstrap_dashboard.sh, at the
//   address the dashboard's own panel.py gives (`/vtherm_dashboard_static/…`);
// - the harness (e2e/harness/) under `/e2e/`, and under `/e2e/fixtures/` the shared answers of the
//   plugin's command (frontend/tests/fixtures/), which the Python tests compare the command with;
// - the harness page (e2e/harness/index.html) for `/` and every address under `/vtherm`, the
//   dashboard's own path, so its router finds its page;
// - the dashboard's plugin list as `vtherm_dashboard/get_ui_plugins` answers it, built here from the
//   dashboard's native plugins (its native_plugins.py, read as text) and the plugin's own declaration
//   (dashboard.py and const.py, read as text), so it follows both.
import { createHash } from "node:crypto";
import { existsSync, readFileSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { dirname, extname, join, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
export const ROOT = resolve(here, "../..");
export const PLUGIN = join(ROOT, "custom_components/vtherm_fine_grained_demand");
export const DASHBOARD_VERSION = "0.5.2";
export const DASHBOARD_DIR = join(ROOT, ".tools/vtherm_dashboard", DASHBOARD_VERSION);

const TYPES = {
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".html": "text/html; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".woff2": "font/woff2",
};

/** A Python constant's value from a source file, read as text: `NAME = "value"`, `NAME: Final = "value"`
 * or `NAME: Final = f"value"`; where the value is another name, that name's. */
export function constant(file, name, depth = 0) {
  const source = readFileSync(file, "utf8");
  const found = source.match(new RegExp(`^${name}\\s*(?::[^=\\n]*)?=\\s*(?:f?"([^"]*)"|([A-Za-z_]\\w*))`, "m"));
  if (!found) throw new Error(`${name} not found in ${file}`);
  if (found[1] !== undefined) return found[1];
  if (depth > 3) throw new Error(`${name} in ${file} names another name too deep`);
  return constant(file, found[2], depth + 1);
}

/** A list option of a Python call, read as text: `name=["a", "b"]`, `name=("a",)` or `name=NAME` with
 * `NAME = (...)` above; none where it is not given. */
export function listOption(file, name) {
  const source = readFileSync(file, "utf8");
  const found = source.match(new RegExp(`\\b${name}\\s*=\\s*([\\[(][^\\])]*[\\])]|[A-Za-z_]\\w*)`));
  if (!found) return [];
  let body = found[1];
  if (/^[A-Za-z_]/.test(body)) {
    const defined = source.match(new RegExp(`^${body}\\b[^=\\n]*=\\s*([\\[(][^\\])]*[\\])])`, "m"));
    if (!defined) return [];
    body = defined[1];
  }
  return [...body.matchAll(/"([^"]+)"/g)].map((one) => one[1]);
}

/** What dashboard.py gives: the plugin's id, its module and where it is served, the range of the
 * dashboard it works with, and what it says it loads after or requires. */
export function pluginDeclaration() {
  const domain = constant(join(PLUGIN, "const.py"), "DOMAIN");
  const dashboard = join(PLUGIN, "dashboard.py");
  const staticUrl = constant(dashboard, "STATIC_URL").replace("{DOMAIN}", domain);
  const module = constant(dashboard, "MODULE");
  const file = join(PLUGIN, "frontend", module);
  // dashboard.module_version: the first 12 hex digits of the module's SHA-256.
  const version = createHash("sha256").update(readFileSync(file)).digest("hex").slice(0, 12);
  // `PLUGIN_ID: Final = DOMAIN` (the plugin's domain) or a text.
  const named = readFileSync(dashboard, "utf8").match(/^PLUGIN_ID\s*(?::[^=\n]*)?=\s*(?:"([^"]*)"|\w+)/m);
  if (!named) throw new Error(`PLUGIN_ID not found in ${dashboard}`);
  return {
    id: named[1] ?? domain,
    module,
    staticUrl,
    moduleUrl: `${staticUrl}/${module}?v=${version}`,
    constraint: constant(dashboard, "DASHBOARD_VERSIONS"),
    requires: listOption(dashboard, "requires"),
    loadAfter: listOption(dashboard, "load_after"),
  };
}

/** The dashboard's answer to `vtherm_dashboard/get_ui_plugins`, as its websocket_api.py and
 * plugin_list.py build it: the native plugins in their order (each after the one before, all but
 * `core` requiring `core`), then the plugin, ranked after them. */
export function uiPlugins() {
  const source = readFileSync(join(DASHBOARD_DIR, "native_plugins.py"), "utf8");
  const tuple = source.match(/NATIVE_PLUGIN_ORDER[^=]*=\s*\(([\s\S]*?)\)/)?.[1] ?? "";
  const natives = [...tuple.matchAll(/"([a-z_]+)"/g)].map((found) => found[1]);
  if (!natives.length || natives[0] !== "core") throw new Error("the dashboard's native plugins were not found");
  const ours = pluginDeclaration();
  const entry = (id, rest) => ({
    id,
    requires: [],
    load_after: [],
    load_before: [],
    state: "ready",
    reason: null,
    details: {},
    ...rest,
  });
  return {
    dashboard_version: DASHBOARD_VERSION,
    plugins: [
      ...natives.map((id, order) =>
        entry(id, {
          js_url: `/vtherm_dashboard_static/plugins/${id}.js?v=${DASHBOARD_VERSION}`,
          dashboard_version: `==${DASHBOARD_VERSION}`,
          requires: id === "core" ? [] : ["core"],
          load_after: order === 0 ? [] : [natives[order - 1]],
          source: "native",
          order,
        }),
      ),
      entry(ours.id, {
        js_url: ours.moduleUrl,
        dashboard_version: ours.constraint,
        requires: ours.requires,
        load_after: ours.loadAfter,
        source: "installed",
        order: natives.length,
      }),
    ],
  };
}

/** A file under `base` for the rest of a path; `null` outside it or where there is none. */
function under(base, rest) {
  const file = resolve(base, `.${sep}${decodeURIComponent(rest)}`);
  if (file !== base && !file.startsWith(base + sep)) return null;
  return existsSync(file) && statSync(file).isFile() ? file : null;
}

/** Starts the server; resolves to its origin and a `close()`. */
export function serve() {
  const ours = pluginDeclaration();
  const routes = [
    ["/vtherm_dashboard_static/", join(DASHBOARD_DIR, "www")],
    [`${ours.staticUrl}/`, join(PLUGIN, "frontend")],
    ["/e2e/fixtures/", join(ROOT, "frontend/tests/fixtures")],
    ["/e2e/", join(here, "harness")],
  ];
  const server = createServer((request, response) => {
    const path = new URL(request.url ?? "/", "http://localhost").pathname;
    const send = (status, type, body) => {
      response.writeHead(status, { "content-type": type, "cache-control": "no-store" });
      response.end(body);
    };
    if (path === "/e2e/ui-plugins.json") return send(200, TYPES[".json"], JSON.stringify(uiPlugins()));
    if (path === "/" || path === "/index.html" || path === "/vtherm" || path.startsWith("/vtherm/")) {
      return send(200, TYPES[".html"], readFileSync(join(here, "harness/index.html")));
    }
    for (const [prefix, base] of routes) {
      if (!path.startsWith(prefix)) continue;
      const file = under(base, path.slice(prefix.length));
      if (!file) break;
      return send(200, TYPES[extname(file)] ?? "application/octet-stream", readFileSync(file));
    }
    return send(404, "text/plain; charset=utf-8", `not found: ${path}`);
  });
  return new Promise((done, failed) => {
    server.once("error", failed);
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      done({ origin: `http://127.0.0.1:${port}`, close: () => new Promise((closed) => server.close(closed)) });
    });
  });
}
