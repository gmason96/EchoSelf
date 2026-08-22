// packages/core is BROWSER-GLOBAL-FREE by contract (DoD line). It must run
// identically in node tests, workers, and the browser bundle. This config is
// the enforcement, not a style preference.
import tseslint from "typescript-eslint";

const BROWSER_GLOBALS = [
  "window", "document", "navigator", "localStorage", "sessionStorage",
  "location", "history", "alert", "fetch", "XMLHttpRequest", "WebSocket",
];

export default tseslint.config(
  ...tseslint.configs.recommended,
  {
    files: ["src/**/*.ts"],
    languageOptions: { globals: {} },
    rules: {
      "no-restricted-globals": ["error", ...BROWSER_GLOBALS],
    },
  },
);
