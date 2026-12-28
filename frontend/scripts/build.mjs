// `npm run build`: the modules the plugin serves (vite.config.ts), each whole in one file, then
// THIRD_PARTY_LICENSES.txt beside them: each npm package bundled into them, with its license and,
// where it has one, its NOTICE (Apache-2.0, 4(d)).
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "vite";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const outDir = resolve(root, "../custom_components/vtherm_zone_boiler_demand/frontend");
const LICENSE_FILES = ["LICENSE", "LICENSE.md", "LICENSE.txt", "license"];
const NOTICE_FILES = ["NOTICE", "NOTICE.md", "NOTICE.txt"];

/** The entry of each module and the file it becomes: the VTherm Dashboard's, and the cards'. */
const MODULES = [
  ["src/dashboard.ts", "vtherm-zone-boiler-demand-dashboard.js"],
  ["src/cards.ts", "vtherm-zone-boiler-demand-cards.js"],
];
const outputs = [];
for (const [entry, file] of MODULES) {
  const lib = { entry: join(root, entry), formats: ["es"], fileName: () => file };
  const result = await build({ root, configFile: join(root, "vite.config.ts"), build: { lib } });
  outputs.push(...(Array.isArray(result) ? result : [result]).flatMap((one) => one.output));
}

// A linked node_modules makes the bundler name its real place, a path of one machine, in the modules.
const local = new RegExp(`\\.\\./.*node_modules|${resolve(root, "..").replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`);
for (const chunk of outputs) {
  if (chunk.type === "chunk" && local.test(chunk.code)) {
    throw new Error(`${chunk.fileName} holds a local path: build with frontend/node_modules as a real folder, not a link`);
  }
}

/** Each npm package bundled into the modules, by name, with its folder. */
const marker = `${sep}node_modules${sep}`;
const packages = new Map();
for (const chunk of outputs) {
  if (chunk.type !== "chunk") continue;
  for (const id of Object.keys(chunk.modules)) {
    const at = id.lastIndexOf(marker);
    if (at < 0) continue;
    const parts = id.slice(at + marker.length).split(sep);
    const name = parts[0].startsWith("@") ? `${parts[0]}/${parts[1]}` : parts[0];
    packages.set(name, id.slice(0, at + marker.length) + name.split("/").join(sep));
  }
}

const read = (dir, names) => {
  const file = names.map((name) => join(dir, name)).find((path) => existsSync(path));
  return file ? readFileSync(file, "utf8").trim() : null;
};
const sections = [...packages.keys()].sort().map((name) => {
  const dir = packages.get(name);
  const meta = JSON.parse(readFileSync(join(dir, "package.json"), "utf8"));
  const license = read(dir, LICENSE_FILES) ?? `License: ${meta.license}`;
  const notice = read(dir, NOTICE_FILES);
  const text = notice ? `${license}\n\nNOTICE\n\n${notice}` : license;
  return `${name} ${meta.version} (${meta.license})\n\n${text}\n`;
});
writeFileSync(
  join(outDir, "THIRD_PARTY_LICENSES.txt"),
  `The VTherm Dashboard module and the cards module bundle these packages.\n\n${sections.join(`\n${"-".repeat(72)}\n\n`)}`,
);
