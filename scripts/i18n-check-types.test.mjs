// Fixture test for i18n-check.mjs: a leaf value that is not a string is a
// malformed translation, not a merely missing one, so it must be an error.
// Run: node --test scripts/i18n-check-types.test.mjs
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
  for (const dir of [
    "scripts",
    "docs/assets/i18n/en",
    "docs/assets/i18n/ko",
    "world",
    "flybook/web",
    "mine/web",
  ]) {
    mkdirSync(join(root, dir), { recursive: true });
  }
  cpSync(SCRIPT, join(root, "scripts/i18n-check.mjs"));
  writeFileSync(
    join(root, "docs/assets/i18n/i18n.js"),
    'export const LANGUAGES = [{ code: "en", name: "English" }, { code: "ko", name: "Korean" }];\n',
  );
  writeFileSync(join(root, "docs/assets/i18n/en/common.json"), JSON.stringify(enCommon));
  writeFileSync(join(root, "docs/assets/i18n/ko/common.json"), JSON.stringify(koCommon));
  return root;
}

function run(root) {
  return spawnSync(process.execPath, [join(root, "scripts/i18n-check.mjs")], { encoding: "utf8" });
}

const EN = { title: "Hi", flies: { one: "{count} fly", other: "{count} flies" } };
const KO = { title: "안녕", flies: { one: "{count} fly-ko", other: "{count} flies-ko" } };

test("a number where a translation string belongs is an error, not a missing-string warning", () => {
  const root = fixture(EN, { ...KO, title: 42 });
  try {
    const result = run(root);
    assert.equal(result.status, 1);
    assert.match(result.stdout, /ERROR ko\/common\.json: title is not a string \(got number\)/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("a non-string leaf in English is an error too", () => {
  const root = fixture({ ...EN, title: true }, KO);
  try {
    const result = run(root);
    assert.equal(result.status, 1);
    assert.match(result.stdout, /ERROR en\/common\.json: title is not a string \(got boolean\)/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("plain strings and plural objects still pass", () => {
  const root = fixture(EN, KO);
  try {
    const result = run(root);
    assert.equal(result.status, 0, result.stdout + result.stderr);
    assert.match(result.stdout, /0 errors, 0 warnings/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
