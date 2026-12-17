// Fixture test for i18n-check.mjs: a non-'other' plural form may drop a placeholder
// but must not invent one English does not have.
// Run: node --test scripts/i18n-check-plural.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const SCRIPT = join(dirname(fileURLToPath(import.meta.url)), "i18n-check.mjs");

function fixture(enCommon, koCommon) {
  const root = mkdtempSync(join(tmpdir(), "i18n-check-test-"));
  for (const dir of ["scripts", "docs/assets/i18n/en", "docs/assets/i18n/ko", "world", "flybook/web", "mine/web"]) {
    mkdirSync(join(root, dir), { recursive: true });
  }
  cpSync(SCRIPT, join(root, "scripts/i18n-check.mjs"));
  writeFileSync(join(root, "docs/assets/i18n/i18n.js"),
    'export const LANGUAGES = [{ code: "en", name: "English" }, { code: "ko", name: "Korean" }];\n');
  writeFileSync(join(root, "docs/assets/i18n/en/common.json"), JSON.stringify(enCommon));
  writeFileSync(join(root, "docs/assets/i18n/ko/common.json"), JSON.stringify(koCommon));
  return root;
}
function run(root) {
  return spawnSync(process.execPath, [join(root, "scripts/i18n-check.mjs")], { encoding: "utf8" });
}
function check(en, ko, status, pattern) {
  const root = fixture(en, ko);
  try {
    const result = run(root);
    assert.equal(result.status, status, result.stdout + result.stderr);
    assert.match(result.stdout, pattern);
  } finally { rmSync(root, { recursive: true, force: true }); }
}

const EN = { flies: { one: "{count} fly", other: "{count} flies" } };

test("an invented placeholder in the 'one' form is an error", () => {
  check(EN, { flies: { one: "{name} fly-ko", other: "{count} flies-ko" } }, 1,
    /ERROR ko\/common\.json: flies#one placeholders \{name\} not in English \{count\}/);
});
test("dropping {count} in the 'one' form still passes", () => {
  check(EN, { flies: { one: "one fly-ko", other: "{count} flies-ko" } }, 0, /0 errors, 0 warnings/);
});
test("keeping {count} in every form still passes", () => {
  check(EN, { flies: { one: "{count} fly-ko", other: "{count} flies-ko" } }, 0, /0 errors, 0 warnings/);
});
