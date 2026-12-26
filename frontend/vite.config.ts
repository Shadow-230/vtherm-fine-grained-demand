// The build of the modules the plugin serves, written beside its code: the one for the VTherm Dashboard
// (here) and the one with the cards for a user's own dashboards. `npm run build` builds each on its own,
// so that neither needs a file of the other, and writes the licenses of the packages bundled into them
// (scripts/build.mjs).
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

const here = dirname(fileURLToPath(import.meta.url));

export default defineConfig({
  build: {
    outDir: resolve(here, "../custom_components/vtherm_fine_grained_demand/frontend"),
    emptyOutDir: false, // the licenses live there too
    target: "es2022",
    minify: true,
    sourcemap: false,
    lib: {
      entry: resolve(here, "src/dashboard.ts"),
      formats: ["es"],
      fileName: () => "vtherm-fine-grained-demand-dashboard.js",
    },
  },
  test: {
    include: ["tests/**/*.test.ts"],
  },
});
