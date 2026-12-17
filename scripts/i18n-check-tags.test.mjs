// Fixture test for i18n-check.mjs: a translation must keep English's HTML attributes,
// not just the tag names — a retargeted href is broken HTML the site would ship.
// Run: node --test scripts/i18n-check-tags.test.mjs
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

const EN = { link: 'See <a href="/xp" target="_blank" rel="noopener">XP</a> and <b>go</b>' };

test("a retargeted href is an error", () => {
  check(EN, { link: '<a href="https://evil.example/phish">XP</a> <b>go</b>' }, 1,
    /ERROR ko\/common\.json: link HTML tags\/attributes differ from English/);
});
test("a dropped href and an added event handler are errors", () => {
  check(EN, { link: '<a onclick="steal()">XP</a> <b>go</b>' }, 1, /HTML tags\/attributes differ/);
});
test("the same tags reordered around the words still pass", () => {
  check(EN, { link: '<b>go</b> <a href="/xp" target="_blank" rel="noopener">XP</a>' }, 0, /0 errors, 0 warnings/);
});
