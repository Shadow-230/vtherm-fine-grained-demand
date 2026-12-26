// The build of the one module the plugin serves to the VTherm Dashboard, written beside its code.
// `npm run build` builds it and writes the licenses of the packages bundled into it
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
