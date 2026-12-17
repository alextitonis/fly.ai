import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

test("i18n-check rejects a namespace file that English does not have", () => {
  const root = mkdtempSync(join(tmpdir(), "fly-i18n-check-"));
  try {
    const scripts = join(root, "scripts");
    const i18n = join(root, "docs/assets/i18n");
    mkdirSync(scripts, { recursive: true });
    mkdirSync(join(i18n, "en"), { recursive: true });
    mkdirSync(join(i18n, "ko"), { recursive: true });
    for (const dir of ["world", "flybook/web", "mine/web"]) {
      mkdirSync(join(root, dir), { recursive: true });
    }
    copyFileSync(join(dirname(fileURLToPath(import.meta.url)), "i18n-check.mjs"), join(scripts, "i18n-check.mjs"));
    writeFileSync(join(i18n, "i18n.js"), 'export const LANGUAGES = [{ code: "en" }, { code: "ko" }];\n');
    writeFileSync(join(i18n, "en/common.json"), '{"hello":"Hello"}\n');
    writeFileSync(join(i18n, "ko/common.json"), '{"hello":"안녕"}\n');
    writeFileSync(join(i18n, "ko/extra.json"), '{"only":"한국어만"}\n');
    writeFileSync(join(i18n, "ko/constructor.json"), '{"only":"한국어만"}\n');

    const result = spawnSync(process.execPath, [join(scripts, "i18n-check.mjs")], {
      cwd: root,
      encoding: "utf8",
    });
    assert.equal(result.status, 1, result.stdout + result.stderr);
    assert.match(result.stdout, /ERROR ko\/extra\.json: extra namespace file \(no en\/extra\.json\)/);
    assert.match(result.stdout, /ERROR ko\/constructor\.json: extra namespace file \(no en\/constructor\.json\)/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
