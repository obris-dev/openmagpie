// Shared ESLint flat config for the @magpie/* packages (ui, auth, api-utils,
// schema) and the non-Next email-render app. Built on typescript-eslint's
// recommended rules plus the React Hooks rules; the hooks rules simply do not
// fire in the non-React packages, so one baseline covers all of them. The
// three Next apps extend the separate ./next preset (it needs the next
// plugin); this is the baseline with no framework assumptions.
import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist/**"] },
  // ESLint's own recommended rules (unreachable code, duplicate keys, ...);
  // typescript-eslint's set below turns off the ones TypeScript covers.
  js.configs.recommended,
  ...tseslint.configs.recommended,
  reactHooks.configs.flat.recommended,
  // Plain-JS build and codegen scripts run under Node.
  { files: ["**/*.{js,mjs,cjs}"], languageOptions: { globals: globals.node } },
);
