// Shared ESLint flat config for the three Next apps. `eslint-config-next`
// ships native flat-config arrays: core-web-vitals is next + the Core Web
// Vitals rules (it only wires the TS parser), and ./typescript adds
// typescript-eslint's recommended rules, matching the library preset.
import next from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

// cloudflare-env.d.ts is gitignored output of `cf-typegen`; ESLint does not
// read .gitignore, so it is listed here.
const config = [
  { ignores: [".next/**", ".open-next/**", ".wrangler/**", "cloudflare-env.d.ts"] },
  ...next,
  ...nextTs,
];

export default config;
