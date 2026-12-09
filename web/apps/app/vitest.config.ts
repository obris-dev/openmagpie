import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// The `@/` import alias from tsconfig.json ("@/*" -> "./src/*"), so code under
// test imports shared helpers the same way the app does.
export default defineConfig({
  // The app's components use the automatic JSX runtime (Next's default), so a
  // test that renders one doesn't need React in scope.
  esbuild: { jsx: "automatic" },
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
});
