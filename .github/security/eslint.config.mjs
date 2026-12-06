// ESLint for the website's own scripts (web/js, web/editor.js, web/sw.js), used by .github/workflows/security.yml.
// Only security rules run here: the scripts share their names across files (they are plain <script> files, not modules), so style and
// "unknown name" checks are left to the tests. An "error" below fails the build; a "warn" is shown but does not.
import security from "eslint-plugin-security";

export default [
  {
    files: ["web/**/*.js"],
    languageOptions: { ecmaVersion: 2024, sourceType: "script" },
    plugins: { security },
    rules: {
      // Running text as code: never needed in this app, and the classic way an attacker's text becomes running code.
      "no-eval": "error",
      "no-implied-eval": "error",
      "no-new-func": "error",
      "no-script-url": "error",
      // The security plugin's checks. The noisy ones (any obj[key], any RegExp(variable)) are off: the app does both on purpose, safely.
      "security/detect-eval-with-expression": "error",
      "security/detect-non-literal-require": "error",
      "security/detect-pseudoRandomBytes": "error",
      "security/detect-bidi-characters": "error",
      "security/detect-unsafe-regex": "warn",
      "security/detect-possible-timing-attacks": "warn",
      "security/detect-object-injection": "off",
      "security/detect-non-literal-regexp": "off",
    },
  },
];
