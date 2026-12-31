#!/usr/bin/env node
/**
 * Checks the site's translations (docs/assets/i18n/): node scripts/i18n-check.mjs
 *   - every language in LANGUAGES has a folder, and every English file exists in it
 *   - no key is missing or extra against English, and each string keeps English's {placeholders} and HTML tags with their link/style attributes
 *   - every key the pages and apps use (data-i18n*, t("...")) exists in English
 * Missing strings still work on the site (they show in English), so they are listed as warnings; broken
 * placeholders, tags and unknown keys are errors (exit 1).
 */
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const REPO = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const DIR = join(REPO, "docs/assets/i18n");
const { LANGUAGES } = await import(new URL(`file:///${join(DIR, "i18n.js").replace(/\\/g, "/")}`).href);

const errors = [];
const warnings = [];
const read = (f) => JSON.parse(readFileSync(f, "utf8"));

/** key path -> value, for strings and plural objects */
// a plural object holds only CLDR forms; an object that merely has an "other" key (a language list, say) is ordinary nesting (from #939)
const PLURAL_FORMS = new Set(["zero", "one", "two", "few", "many", "other"]);
const isPlural = (v) => v && typeof v === "object" && !Array.isArray(v) && typeof v.other === "string" && Object.entries(v).every(([f, s]) => PLURAL_FORMS.has(f) && typeof s === "string");
function flatten(obj, prefix = "", out = {}) {
  for (const [k, v] of Object.entries(obj)) {
    const key = prefix ? `${prefix}.${k}` : k;
    if (typeof v === "string") out[key] = v;
    // word lists are arrays read by index (flinder's profile.jobs.3, swipe.rejected.0),
    // so each entry is a string like any other: missing, extra and {placeholder} checks apply
    else if (Array.isArray(v)) v.forEach((item, i) => flatten({ [i]: item }, key, out));
    else if (isPlural(v)) for (const [f, s] of Object.entries(v)) out[`${key}#${f}`] = s;
    else if (v && typeof v === "object") flatten(v, key, out);
  }
  return out;
}
const placeholders = (s) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort().join(",");
const tags = (s) => [...s.matchAll(/<\/?([a-z][a-z0-9]*)\b/gi)].map((m) => m[0].toLowerCase()).sort().join(",");
// a translation that drops or changes a link's href keeps the same tag names,
// so tags() alone passed it while the translated link went nowhere; compare
// the non-text attributes too (title/alt are words and may be translated)
const ATTRS = new Set(["href", "src", "target", "rel", "class", "id", "download", "type", "name"]);
const attrs = (s) => [...s.matchAll(/<([a-z][a-z0-9]*)\b([^>]*)>/gi)].flatMap((m) =>
  [...m[2].matchAll(/([a-zA-Z-]+)\s*=\s*"([^"]*)"|([a-zA-Z-]+)\s*=\s*'([^']*)'/g)]
    .map((a) => [(a[1] ?? a[3]).toLowerCase(), a[2] ?? a[4]])
    .filter(([name]) => ATTRS.has(name))
    .map(([name, v]) => `${m[1].toLowerCase()}[${name}="${v}"]`)).sort().join(",");

const enFiles = readdirSync(join(DIR, "en")).filter((f) => f.endsWith(".json"));
const en = Object.fromEntries(enFiles.map((f) => [f.replace(/\.json$/, ""), flatten(read(join(DIR, "en", f)))]));

for (const { code } of LANGUAGES) {
  if (code === "en") continue;
  if (!existsSync(join(DIR, code))) { errors.push(`${code}: no folder docs/assets/i18n/${code}/`); continue; }
  // a namespace file English does not have is never compared below, so its
  // strings would ship unchecked (and English would show the key itself)
  for (const f of readdirSync(join(DIR, code)).filter((f) => f.endsWith(".json"))) {
    if (!(f.replace(/\.json$/, "") in en)) errors.push(`${code}/${f}: no English file en/${f} to check it against`);
  }
  for (const ns of Object.keys(en)) {
    const file = join(DIR, code, `${ns}.json`);
    if (!existsSync(file)) { warnings.push(`${code}/${ns}.json: missing (all ${Object.keys(en[ns]).length} strings show in English)`); continue; }
    let cur;
    try { cur = flatten(read(file)); } catch (e) { errors.push(`${code}/${ns}.json: ${e.message}`); continue; }
    const missing = Object.keys(en[ns]).filter((k) => !(k in cur) && !k.includes("#"));
    // a plural/variant object whose forms are ALL missing is a missing key, not an
    // optional form: e.g. tr lacks traderflies buzz.cat entirely, so no buzz.cat#*
    // form exists there. A single missing form stays silent on purpose (ko/zh omit
    // #one, which their plural rules never select; the runtime falls back to #other).
    for (const k of Object.keys(en[ns])) {
      if (!k.includes("#") || k in cur) continue;
      const base = k.split("#")[0];
      if (!Object.keys(cur).some((c) => c.split("#")[0] === base) && !missing.includes(base)) missing.push(base);
    }
    if (missing.length) warnings.push(`${code}/${ns}.json: ${missing.length} missing: ${missing.slice(0, 8).join(", ")}${missing.length > 8 ? ", ..." : ""}`);
    for (const [k, v] of Object.entries(cur)) {
      const base = k.split("#")[0];
      const enVal = en[ns][k] ?? en[ns][`${base}#other`] ?? en[ns][base];
      if (enVal === undefined) { errors.push(`${code}/${ns}.json: extra key ${k}`); continue; }
      // plural forms may drop {count} (e.g. "one" written out), so only check the "other" form
      if ((!k.includes("#") || k.endsWith("#other")) && placeholders(v) !== placeholders(enVal)) errors.push(`${code}/${ns}.json: ${k} placeholders {${placeholders(v)}} vs English {${placeholders(enVal)}}`);
      if (tags(v) !== tags(enVal)) errors.push(`${code}/${ns}.json: ${k} HTML tags differ from English`);
      if (attrs(v) !== attrs(enVal)) errors.push(`${code}/${ns}.json: ${k} HTML attributes differ from English`);
      // a plain-text string (data-i18n, t()) would show an entity literally
      if (/&(#\d+|[a-z]+);/i.test(v) && !/&(#\d+|[a-z]+);|<\w/i.test(enVal)) errors.push(`${code}/${ns}.json: ${k} has an HTML entity but English is plain text: write the character`);
    }
  }
}

// keys used by pages and code must exist in English
const enKeys = new Set();
const leafKeys = new Set();
for (const [ns, flat] of Object.entries(en)) for (const k of Object.keys(flat)) {
  const leaf = `${ns}.${k.split("#")[0]}`;
  leafKeys.add(leaf);
  const parts = leaf.split(".");
  for (let i = 2; i <= parts.length; i++) enKeys.add(parts.slice(0, i).join("."));
}
const SKIP = new Set(["node_modules", ".vercel-out", ".git", "__pycache__"]);
// Build output is not source: every app builds into dist or dist-<app> (world/vite.*.config.ts),
// and a stale bundle still naming a renamed key must not fail the check on clean sources.
const isBuildOutput = (name) => name === "dist" || name.startsWith("dist-");
function* walk(dir) {
  for (const name of readdirSync(dir)) {
    if (SKIP.has(name)) continue;
    const p = join(dir, name);
    if (statSync(p).isDirectory()) { if (!isBuildOutput(name)) yield* walk(p); }
    else if (/\.(html|ts|tsx|js)$/.test(name) && !p.startsWith(DIR)) yield p;
  }
}
// Some pages wrap the runtime in a local t(key) that prepends a fixed prefix
// (window.flyI18n.t("desk." + key, vars)), so their t("launch.next") means
// desk.launch.next and t("title") means desk.title. Resolve those calls
// through the file's own prefix instead of reading them as full keys; the
// prefix literal itself ("token.buy.") is a concatenation, not a key, and
// is checked as a prefix. Member calls (flyI18n.t("..."), i18n.t("..."))
// always carry full keys.
const WRAPPER = /flyI18n\.t\(\s*["'`]([\w.-]+\.)["'`]\s*\+/;
const BARE_T = /(?<![\w$.])t\(\s*["'`]([a-zA-Z][\w.-]*)["'`]\s*(\+)?/g;
const MEMBER_T = /\.t\(\s*["'`]([a-zA-Z][\w.-]*)["'`]\s*(\+)?/g;
for (const root of ["docs", "world", "flybook/web", "mine/web"]) {
  // The app trees are not all in this repo (no world/, flybook/web or mine/web in a
  // public clone): a missing root has no keys to check, it must not crash the check
  // translators are told to run (docs/assets/i18n/README.md).
  if (!existsSync(join(REPO, root))) continue;
  for (const file of walk(join(REPO, root))) {
    const src = readFileSync(file, "utf8");
    const prefix = src.match(WRAPPER)?.[1] ?? "";
    if (prefix) { // the wrapper's own prefix must name a real English path, or every call through it shows its key
      const pns = prefix.split(".")[0], ppath = prefix.slice(0, -1);
      if (!(pns in en) || (ppath !== pns && !enKeys.has(ppath))) errors.push(`${relative(REPO, file)}: key prefix "${prefix}" is not in en/${pns}.json`);
    }
    const keys = new Map(); // key -> true when the literal is a concatenation prefix, not a whole key
    const add = (k, isPrefix) => keys.set(k, keys.get(k) || isPrefix);
    for (const m of src.matchAll(/data-i18n(?:-html)?="([^"]+)"/g)) add(m[1], false);
    for (const m of src.matchAll(MEMBER_T)) if (m[1].includes(".")) add(m[1], !!m[2]);
    for (const m of src.matchAll(BARE_T)) if (prefix || m[1].includes(".")) add(prefix + m[1], !!m[2]);
    for (const m of src.matchAll(/data-i18n-attr="([^"]+)"/g)) for (const pair of m[1].split(";")) { const k = pair.split(":")[1]?.trim(); if (k) add(k, false); }
    for (const [k, isPrefix] of keys) {
      const ns = k.split(".")[0];
      if (!(ns in en)) continue; // not a translation key (e.g. an object path)
      if (isPrefix || k.endsWith(".")) { // t("common.xp.b_" + id): some English key must start with it
        const path = k.endsWith(".") ? k.slice(0, -1) : k;
        if (path !== ns && !enKeys.has(path) && ![...enKeys].some((e) => e.startsWith(k))) errors.push(`${relative(REPO, file)}: key prefix "${k}" is not in en/${ns}.json`);
        continue;
      }
      // A whole key must name a string (or plural), not an intermediate object:
      // enKeys also holds every prefix, so t("common.nav") passed here while the
      // runtime lookup returns undefined and the page shows the key itself.
      if (!leafKeys.has(k)) errors.push(`${relative(REPO, file)}: key "${k}" is not in en/${ns}.json`);
    }
  }
}

for (const w of warnings) console.log(`warn  ${w}`);
for (const e of errors) console.log(`ERROR ${e}`);
const langs = LANGUAGES.map((l) => l.code).join(", ");
console.log(`${Object.keys(en).length} namespaces, ${Object.values(en).reduce((n, f) => n + Object.keys(f).length, 0)} English strings, languages: ${langs} · ${errors.length} errors, ${warnings.length} warnings`);
process.exit(errors.length ? 1 : 0);
