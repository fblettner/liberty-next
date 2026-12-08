// ESLint baseline (A5, 2026-10-26; ESLint 10 on 2026-12-08) — the code passes it with zero errors and zero warnings.
// The keyboard rules (clickable rows / chips / cards without a keyboard path) are off until the keyboard pass
// (liberty-apps docs/work/PLAN.md, C10); autofocus in dialogs is deliberate. react-hooks/exhaustive-deps stays a
// warning: each site is judged — a wrong "fix" there causes real re-render loops — and a dependency left out on
// purpose says why in an eslint-disable-next-line comment.
// `npm run lint` is the command; CI runs it with --max-warnings unlimited but zero errors.
import js from "@eslint/js";
import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";
import jsxA11y from "eslint-plugin-jsx-a11y";
import globals from "globals";

export default tseslint.config(
  { ignores: ["dist/**", "node_modules/**", "eslint.config.js", "vite.config.ts"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["src/**/*.{ts,tsx}"],
    plugins: { "react-hooks": reactHooks, "jsx-a11y": jsxA11y },
    languageOptions: { globals: { ...globals.browser } },
    linterOptions: { reportUnusedDisableDirectives: "error" },
    rules: {
      // the two classic hook rules, as before react-hooks 7 — its `recommended` set now also carries the React
      // Compiler's rules (purity, refs, setState in effects…), a review of their own, not a version bump
      "react-hooks/rules-of-hooks": "error",
      ...jsxA11y.configs.recommended.rules,
      // `cond ? set.delete(x) : set.add(x)` / `ok && fn()` statements are idiomatic here.
      "@typescript-eslint/no-unused-expressions": ["error", { allowShortCircuit: true, allowTernary: true }],
      // `_name` marks an intentionally unused binding (destructuring away a prop, a loop slot).
      "@typescript-eslint/no-unused-vars": ["error", { argsIgnorePattern: "^_", varsIgnorePattern: "^_", caughtErrorsIgnorePattern: "^_" }],
      // Keyboard access is not a priority today (decided 2026-12-08): clickable rows / chips / cards without a
      // keyboard path are not reported — turn these two back on for the keyboard pass (PLAN C10).
      "jsx-a11y/click-events-have-key-events": "off",
      "jsx-a11y/no-static-element-interactions": "off",
      // A dialog puts the cursor in its first field on purpose (type at once): deliberate, not reported.
      "jsx-a11y/no-autofocus": "off",
      "react-hooks/exhaustive-deps": "warn",
      // Every UI string lives in locales/en.ts + fr.ts (C10): a t('key', 'Default') call hides a
      // key the French file never gets. Template-literal defaults (a handful of computed
      // messages) are not matched on purpose.
      "no-restricted-syntax": ["error", {
        selector: "CallExpression[callee.name='t'][arguments.length>=2] > Literal.arguments:nth-child(2)[raw=/^['\"]/]",
        message: "No inline default in t(): add the key to locales/en.ts and fr.ts.",
      }],
    },
  },
);
