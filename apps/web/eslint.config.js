import tseslint from "typescript-eslint";

export default tseslint.config(
  ...tseslint.configs.recommended,
  {
    files: ["src/**/*.{ts,tsx}"],
    rules: {
      // DESIGN_SYSTEM enforcement: tokens.css is the only color source.
      "no-restricted-syntax": ["error", {
        selector: "Literal[value=/#[0-9a-fA-F]{3,8}\\b/]",
        message: "No hex colors in components — use tokens.css variables.",
      }],
    },
  },
);
