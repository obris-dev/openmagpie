// Lint config for this workspace package: the shared baseline
// (typescript-eslint recommended + React Hooks rules) from
// @magpie/eslint-config. Run with `eslint .`.
import config from "@magpie/eslint-config";

// generated.ts is codegen output (freshness, typecheck and the runtime smoke
// guard it); a lint finding there could not be fixed by hand.
export default [{ ignores: ["src/generated.ts"] }, ...config];
