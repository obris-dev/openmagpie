import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// The `@/` import alias from tsconfig.json ("@/*" -> "./src/*"), so code under
// test imports shared helpers the same way the app does.
export default defineConfig({
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
});
