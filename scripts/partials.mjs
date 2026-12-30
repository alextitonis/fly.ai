#!/usr/bin/env node
/**
 * Stamps the shared footer and the compute tab bar into the pages, so each has one source but stays plain HTML
 * (crawlers, no JS). 2026-10-04. A page marks the spot and keeps the current markup between the markers, so it is
 * correct even unbuilt:
 *
 *   <!-- @footer --> ... <!-- /@footer -->          from docs/assets/partials/footer.html
 *   <!-- @tabs:jobs --> ... <!-- /@tabs -->         from mine/web/partials/tabs.html, class="on" on data-tab="jobs"
 *
 * The partial is indented like its opening marker. Idempotent: a second run changes nothing. Pages with a footer of
 * their own (docs/bounties.html, docs/research/flybook.html) carry no markers. scripts/vercel-build.sh runs this
 * before docs/ is copied and mine/scripts/build-web.mjs reads mine/web.
 *
 *   node scripts/partials.mjs
 */
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const REPO = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const PARTIALS = {
  footer: readFileSync(join(REPO, "docs/assets/partials/footer.html"), "utf8"),
  tabs: readFileSync(join(REPO, "mine/web/partials/tabs.html"), "utf8"),
};
const DIRS = ["docs", "docs/research", "mine/web"];
// <indent><!-- @name[:arg] -->\n ... <indent><!-- /@name -->
const MARKED = /^([ \t]*)<!-- @(footer|tabs)(?::([\w-]+))? -->\r?\n[\s\S]*?^[ \t]*<!-- \/@\2 -->/gm;

function render(name, arg) {
  let html = PARTIALS[name].replace(/\r\n/g, "\n").replace(/\n$/, "");
  if (name === "tabs") {
    if (!html.includes(`data-tab="${arg}"`)) throw new Error(`tabs: no tab "${arg}"`);
    html = html.replace(/<a data-tab="([\w-]+)" /g, (_, tab) => (tab === arg ? '<a class="on" ' : "<a "));
  }
  return html;
}

let changed = 0;
for (const dir of DIRS) {
  for (const f of readdirSync(join(REPO, dir)).filter((n) => n.endsWith(".html"))) {
    const path = join(REPO, dir, f);
    const before = readFileSync(path, "utf8");
    // A marker without its pair stamps nothing and says nothing: four pages
    // kept a closing <!-- /@footer --> with no opening marker, so their
    // footer silently stopped receiving partial updates. Refuse instead.
    const stack = [];
    let openings = 0;
    for (const m of before.matchAll(/<!-- (\/?)@(footer|tabs)(?::[\w-]+)? -->/g)) {
      if (!m[1]) { stack.push(m[2]); openings++; }
      else if (stack.pop() !== m[2]) throw new Error(`${path}: closing marker <!-- /@${m[2]} --> has no opening marker, so the ${m[2]} partial is never stamped into this page`);
    }
    if (stack.length) throw new Error(`${path}: opening marker <!-- @${stack[0]} --> has no closing marker, so the ${stack[0]} partial is never stamped into this page`);
    if (openings !== [...before.matchAll(new RegExp(MARKED.source, 'gm'))].length) throw new Error(`${path}: a footer/tabs marker is not on its own line, so it is never stamped`);
    const nl = before.includes("\r\n") ? "\r\n" : "\n";
    const after = before.replace(MARKED, (_, indent, name, arg) => {
      const body = render(name, arg).split("\n").map((l) => (l ? indent + l : l));
      return [`${indent}<!-- @${name}${arg ? `:${arg}` : ""} -->`, ...body, `${indent}<!-- /@${name} -->`].join(nl);
    });
    if (after !== before) { writeFileSync(path, after); changed++; }
  }
}
console.log(`partials: ${changed} page(s) updated`);
