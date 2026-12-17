// Fixture test for partials.mjs: a page whose partial markers form no pair must
// fail the build instead of silently shipping its stale markup.
// Run: node --test scripts/partials.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const SCRIPT = join(dirname(fileURLToPath(import.meta.url)), "partials.mjs");

function fixture(pageHtml) {
  const root = mkdtempSync(join(tmpdir(), "partials-test-"));
  for (const dir of ["scripts", "docs/assets/partials", "docs/research", "mine/web/partials"]) {
    mkdirSync(join(root, dir), { recursive: true });
  }
  cpSync(SCRIPT, join(root, "scripts/partials.mjs"));
  writeFileSync(join(root, "docs/assets/partials/footer.html"), "<footer>NEW</footer>\n");
  writeFileSync(
    join(root, "mine/web/partials/tabs.html"),
    '<div class="tabs">\n  <a data-tab="jobs" href="/jobs">Jobs</a>\n</div>\n',
  );
  writeFileSync(join(root, "docs/page.html"), pageHtml);
  return root;
}

function run(root) {
  return spawnSync(process.execPath, [join(root, "scripts/partials.mjs")], { encoding: "utf8" });
}

test("an opening marker with no closing marker fails instead of shipping stale markup", () => {
  const root = fixture("<html>\n<!-- @footer -->\n<footer>STALE</footer>\n</html>\n");
  try {
    const result = run(root);
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /docs\/page\.html: 1 opening and 0 closing/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("a closing marker with no opening marker fails", () => {
  const root = fixture("<html>\n<footer>STALE</footer>\n<!-- /@footer -->\n</html>\n");
  try {
    const result = run(root);
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /docs\/page\.html: 0 opening and 1 closing/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("a matched pair is still stamped, and a second run changes nothing", () => {
  const root = fixture(
    "<html>\n<!-- @footer -->\n<footer>STALE</footer>\n<!-- /@footer -->\n</html>\n",
  );
  try {
    assert.equal(run(root).status, 0);
    const stamped = readFileSync(join(root, "docs/page.html"), "utf8");
    assert.match(stamped, /<footer>NEW<\/footer>/);
    assert.equal(run(root).status, 0);
    assert.equal(readFileSync(join(root, "docs/page.html"), "utf8"), stamped);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});
