import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// The `@/` import alias from tsconfig.json ("@/*" -> "./src/*"), so code under
// test imports shared helpers the same way the app does.
// A zone with daylight saving, so the local date math (day starts, a day
// range's end, "Yesterday") is tested where a day isn't always 24 hours.
process.env.TZ = "America/New_York";

export default defineConfig({
  // The app's components use the automatic JSX runtime (Next's default), so a
  // test that renders one doesn't need React in scope.
  esbuild: { jsx: "automatic" },
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
});
