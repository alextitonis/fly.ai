// node --test scripts/i18n-check-entity.test.mjs
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const REPO = join(dirname(fileURLToPath(import.meta.url)), "..");
const LANGS = ["ko", "es", "vi", "tr", "zh-Hans", "zh-Hant"];

function run(en, ko) {
  const root = mkdtempSync(join(tmpdir(), "i18n-entity-"));
  for (const dir of ["scripts", "docs/assets/i18n/en", "world", "flybook/web", "mine/web", ...LANGS.map((l) => `docs/assets/i18n/${l}`)])
    mkdirSync(join(root, dir), { recursive: true });
  copyFileSync(join(REPO, "scripts/i18n-check.mjs"), join(root, "scripts/i18n-check.mjs"));
  copyFileSync(join(REPO, "docs/assets/i18n/i18n.js"), join(root, "docs/assets/i18n/i18n.js"));
  writeFileSync(join(root, "docs/assets/i18n/en/common.json"), JSON.stringify(en));
  writeFileSync(join(root, "docs/assets/i18n/ko/common.json"), JSON.stringify(ko));
  for (const l of LANGS.slice(1)) writeFileSync(join(root, `docs/assets/i18n/${l}/common.json`), "{}");
  try {
    return { code: 0, out: execFileSync(process.execPath, [join(root, "scripts/i18n-check.mjs")], { encoding: "utf8" }) };
  } catch (e) {
    return { code: e.status, out: `${e.stdout ?? ""}${e.stderr ?? ""}` };
  }
}

test("hex and digit-bearing named entities in a plain-text string are errors", () => {
  const { code, out } = run({ title: "Hello", frac: "Half" }, { title: "&#x48;ello", frac: "&frac12;" });
  assert.equal(code, 1);
  assert.match(out, /ko\/common\.json: title has an HTML entity/);
  assert.match(out, /ko\/common\.json: frac has an HTML entity/);
});

test("decimal entities stay errors, and entities English itself uses stay allowed", () => {
  const bad = run({ title: "Hello" }, { title: "&#72;ello" });
  assert.equal(bad.code, 1);
  const ok = run({ amp: "Fish &amp; chips", hex: "A &#x26; B" }, { amp: "Fish &amp; chips", hex: "A &#x26; B" });
  assert.equal(ok.code, 0, ok.out);
});

test("a bare ampersand is not an entity", () => {
  const { code, out } = run({ title: "Fish and chips" }, { title: "Fish & chips; tasty" });
  assert.equal(code, 0, out);
});

test("uppercase hex and semicolon-less numeric/digit-bearing entities are errors", () => {
  const { code, out } = run(
    { upper: "Hello", hex: "Hello", dec: "Hello", frac: "Half" },
    { upper: "&#X48;ello", hex: "&#x48ello", dec: "&#72ello", frac: "&frac12" },
  );
  assert.equal(code, 1);
  for (const k of ["upper", "hex", "dec", "frac"]) assert.match(out, new RegExp(`ko/common\\.json: ${k} has an HTML entity`));
});

test("a bare ampersand word without semicolon or digit is not an entity", () => {
  const { code, out } = run({ title: "Fish and chips" }, { title: "Fish &chips tasty, AT&T" });
  assert.equal(code, 0, out);
});
