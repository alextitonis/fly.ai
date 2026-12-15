#!/usr/bin/env node
/**
 * Checks the site's translations (docs/assets/i18n/): node scripts/i18n-check.mjs
 *   - every language in LANGUAGES has a folder, and every English file exists in it
 *   - no key is missing or extra against English, and each string keeps English's {placeholders} and HTML tags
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
const PLURAL_FORMS = new Set(["zero", "one", "two", "few", "many", "other"]);
// Only an object whose keys are all CLDR plural forms is a plural. An object
// that merely has an "other" string among ordinary subkeys (ambassadors
// apply.langs {en, zh, ..., other}, maker ui.log {bought, ..., other},
// traderflies buzz.cat) is a namespace the runtime walks into
// (t("maker.ui.log.bought")), so flatten it as dotted subkeys: as #forms its
// strings would skip placeholder checks and its keys would be invisible to
// the page scan below.
const isPlural = (v) => v && typeof v === "object" && !Array.isArray(v) && typeof v.other === "string" && Object.entries(v).every(([f, s]) => PLURAL_FORMS.has(f) && typeof s === "string");
function flatten(obj, prefix = "", out = {}) {
  for (const [k, v] of Object.entries(obj)) {
    const key = prefix ? `${prefix}.${k}` : k;
    if (typeof v === "string") out[key] = v;
    else if (isPlural(v)) for (const [f, s] of Object.entries(v)) out[`${key}#${f}`] = s;
    else if (v && typeof v === "object") flatten(v, key, out);
  }
  return out;
}
const placeholders = (s) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort().join(",");
const tags = (s) => [...s.matchAll(/<\/?([a-z][a-z0-9]*)\b/gi)].map((m) => m[0].toLowerCase()).sort().join(",");

const enFiles = readdirSync(join(DIR, "en")).filter((f) => f.endsWith(".json"));
const en = Object.fromEntries(enFiles.map((f) => [f.replace(/\.json$/, ""), flatten(read(join(DIR, "en", f)))]));

for (const { code } of LANGUAGES) {
  if (code === "en") continue;
  if (!existsSync(join(DIR, code))) { errors.push(`${code}: no folder docs/assets/i18n/${code}/`); continue; }
  for (const ns of Object.keys(en)) {
    const file = join(DIR, code, `${ns}.json`);
    if (!existsSync(file)) { warnings.push(`${code}/${ns}.json: missing (all ${Object.keys(en[ns]).length} strings show in English)`); continue; }
    let cur;
    try { cur = flatten(read(file)); } catch (e) { errors.push(`${code}/${ns}.json: ${e.message}`); continue; }
    const missing = Object.keys(en[ns]).filter((k) => !(k in cur) && !k.includes("#"));
    // a plural object whose forms are ALL missing is a missing key, not an
    // optional form. A single missing form stays silent on purpose (ko/zh omit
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
      // a plain-text string (data-i18n, t()) would show an entity literally
      if (/&(#\d+|[a-z]+);/i.test(v) && !/&(#\d+|[a-z]+);|<\w/i.test(enVal)) errors.push(`${code}/${ns}.json: ${k} has an HTML entity but English is plain text: write the character`);
    }
  }
}

// keys used by pages and code must exist in English
const enKeys = new Set();
const leafKeys = new Set(); // keys that resolve to a string (or a plural), not just a namespace
for (const [ns, flat] of Object.entries(en)) for (const k of Object.keys(flat)) {
  leafKeys.add(`${ns}.${k.split("#")[0]}`);
  const parts = `${ns}.${k.split("#")[0]}`.split(".");
  for (let i = 2; i <= parts.length; i++) enKeys.add(parts.slice(0, i).join("."));
}
const leafList = [...leafKeys];
const SKIP = new Set(["node_modules", "dist", "dist-radio", "dist-roulette", "dist-flinder", ".vercel-out", ".git", "__pycache__"]);
function* walk(dir) {
  for (const name of readdirSync(dir)) {
    if (SKIP.has(name)) continue;
    const p = join(dir, name);
    if (statSync(p).isDirectory()) yield* walk(p);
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
// Keys are also built dynamically: template literals (t(`badges.list.${key}.name`)),
// local alias helpers (const say = (k) => t("stats." + k), maker L("ui.log.bought")),
// and el.setAttribute("data-i18n", "common.words.buyHere"). Resolve those the same
// way, or a typo in their static text passes silently and the page shows the raw key.
const escRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
function templateParts(tpl) { // static parts around ${...}, brace-aware; null when unbalanced
  const parts = [];
  let cur = "", i = 0;
  while (i < tpl.length) {
    if (tpl[i] === "$" && tpl[i + 1] === "{") {
      parts.push(cur); cur = "";
      let depth = 1; i += 2;
      while (i < tpl.length && depth) { if (tpl[i] === "{") depth++; else if (tpl[i] === "}") depth--; i++; }
      if (depth) return null;
    } else { cur += tpl[i]; i++; }
  }
  parts.push(cur);
  return parts;
}
function checkTemplate(file, tpl, head) {
  const parts = templateParts(tpl);
  if (!parts || parts.length < 2) return;
  const full = [head + parts[0], ...parts.slice(1)];
  const ns = full[0].split(".")[0];
  if (!full[0] || !(ns in en)) return; // dynamic namespace, or not a translation key
  const pat = new RegExp("^" + full.map(escRe).join(".*") + "$");
  if (!leafList.some((k) => pat.test(k))) errors.push(`${relative(REPO, file)}: key template "${head}${tpl}" matches no key in en/${ns}.json`);
}
// A local alias helper prepends a fixed prefix to its first argument and hands
// the result to t(): const tr = (k, v) => t(`quantum.check.${k}`, v), or
// function L(key, en, vars) { const full = "maker." + key; ... t(full, vars) }.
// Record each alias's prefix (and any static text after the argument), then
// resolve its literal calls through it, composing the file's wrapper prefix
// when the alias goes through the bare wrapper t().
function findAliases(src, wrapperPrefix) {
  const defs = [];
  const grab = (name, param, index, hoisted) => {
    if (name === "t") return;
    const win = src.slice(index, index + 500);
    const p = escRe(param);
    let m = win.match(new RegExp(`(?<![\\w$.])t\\(\\s*\`([\\w.-]*)\\$\\{${p}\\}([^\`]*)\``)) || win.match(new RegExp(`(?<![\\w$.])t\\(\\s*["'\`]([\\w.-]+)["'\`]\\s*\\+\\s*${p}\\b`));
    if (m) { defs.push({ name, index, hoisted, head: wrapperPrefix + m[1], rest: m[2] ?? "" }); return; }
    m = win.match(new RegExp(`\\.t\\(\\s*\`([\\w.-]*)\\$\\{${p}\\}([^\`]*)\``)) || win.match(new RegExp(`\\.t\\(\\s*["'\`]([\\w.-]+)["'\`]\\s*\\+\\s*${p}\\b`));
    if (m) { defs.push({ name, index, hoisted, head: m[1], rest: m[2] ?? "" }); return; }
    m = win.match(new RegExp(`["'\`]([\\w.-]+\\.)["'\`]\\s*\\+\\s*${p}\\b`));
    if (m && /(?:(?<![\w$.])t\(|\.t\()/.test(win)) defs.push({ name, index, hoisted, head: wrapperPrefix + m[1], rest: "" });
  };
  for (const m of src.matchAll(/(?:const|let|var)\s+(\w+)\s*=\s*\(\s*(\w+)[^)]*\)\s*(?::\s*[A-Za-z0-9_<>\[\]|&,. ?]+?)?\s*=>/g)) grab(m[1], m[2], m.index, false);
  for (const m of src.matchAll(/function\s+(\w+)\s*\(\s*(\w+)[^)]*\)\s*(?::\s*[A-Za-z0-9_<>\[\]|&,. ?]+?)?\s*\{/g)) grab(m[1], m[2], m.index, true);
  // one forwarding level: const h = (key, en, vars) => L(key, ...)
  for (const m of src.matchAll(/(?:const|let|var)\s+(\w+)\s*=\s*\(\s*(\w+)[^)]*\)\s*(?::\s*[A-Za-z0-9_<>\[\]|&,. ?]+?)?\s*=>/g)) {
    if (defs.some((d) => d.name === m[1] && d.index === m.index)) continue;
    const win = src.slice(m.index, m.index + 200);
    const fwd = win.match(new RegExp(`(?<![\\w$.])(\\w+)\\(\\s*${escRe(m[2])}\\b`));
    const target = fwd && defs.filter((d) => d.name === fwd[1] && (d.index < m.index || d.hoisted)).at(-1);
    if (target) defs.push({ name: m[1], index: m.index, hoisted: false, head: target.head, rest: target.rest });
  }
  return defs;
}
// Alias helpers may live in another module (flinder listOf/anyOfT in
// world/src/flinder/i18n.ts, called from profiles.ts): collect every file's
// aliases first, then resolve each file's imports against the exporting file.
const pages = [];
for (const root of ["docs", "world", "flybook/web", "mine/web"]) {
  for (const file of walk(join(REPO, root))) {
    const src = readFileSync(file, "utf8");
    const prefix = src.match(WRAPPER)?.[1] ?? "";
    pages.push({ file, src, prefix, aliases: findAliases(src, prefix) });
  }
}
const exportedAliases = new Map(); // file -> Map(exported name -> defs)
for (const { file, src, aliases } of pages) {
  const byName = new Map();
  for (const d of aliases) {
    if (new RegExp(`export\\s+(?:const|let|var|function)\\s+${escRe(d.name)}\\b`).test(src) || new RegExp(`export\\s*\\{[^}]*\\b${escRe(d.name)}\\b[^}]*\\}`).test(src)) byName.set(d.name, [...(byName.get(d.name) ?? []), d]);
  }
  if (byName.size) exportedAliases.set(file, byName);
}
function importedAliases({ file, src }) {
  const out = [];
  for (const m of src.matchAll(/import\s*\{([^}]*)\}\s*from\s*["']([^"']+)["']/g)) {
    if (!m[2].startsWith(".")) continue;
    const base = resolve(dirname(file), m[2]);
    const target = [base, `${base}.ts`, `${base}.js`, `${base}.tsx`, join(base, "index.ts"), join(base, "index.js")].find((c) => exportedAliases.has(c));
    if (!target) continue;
    for (const part of m[1].split(",")) {
      const [exported, local] = part.trim().replace(/^type\s+/, "").split(/\s+as\s+/).map((s) => s?.trim());
      if (!exported || exported === "t") continue;
      for (const d of exportedAliases.get(target).get(exported) ?? []) out.push({ ...d, name: local ?? exported, index: -1, hoisted: true });
    }
  }
  return out;
}
for (const { file, src, prefix, aliases: localAliases } of pages) {
  {
    const aliases = [...localAliases, ...importedAliases({ file, src })];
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
    for (const m of src.matchAll(/setAttribute\(\s*["']data-i18n(?:-html)?["']\s*,\s*["'`]([a-zA-Z][\w.-]*)["'`]\s*(\+)?/g)) add(m[1], !!m[2]);
    for (const m of src.matchAll(/(?<![\w$.])t\(\s*`([^`]*)`/g)) if (m[1].includes("${")) checkTemplate(file, m[1], prefix);
    for (const m of src.matchAll(/\.t\(\s*`([^`]*)`/g)) if (m[1].includes("${")) checkTemplate(file, m[1], "");
    for (const name of new Set(aliases.map((d) => d.name))) {
      const call = new RegExp(`(?<![\\w$.])${escRe(name)}\\(\\s*(?:["'\`]([a-zA-Z][\\w.-]*)["'\`]\\s*(\\+)?|\`([^\`]*)\`)`, "g");
      for (const m of src.matchAll(call)) {
        // a name may be defined twice in different scopes (desk.js say): the nearest preceding definition wins
        const def = aliases.filter((d) => d.name === name && (d.index < m.index || d.hoisted)).at(-1);
        if (!def) continue;
        if (m[3] !== undefined) { if (m[3].includes("${")) checkTemplate(file, m[3] + def.rest, def.head); else if (/^[a-zA-Z][\w.-]*$/.test(m[3])) add(def.head + m[3], false); }
        else if (def.rest.includes("${") && !m[2]) checkTemplate(file, m[1] + def.rest, def.head); // listOf("profile.jobs") reads flinder.profile.jobs.<i>
        else add(def.head + m[1], !!m[2]);
      }
    }
    for (const [k, isPrefix] of keys) {
      const ns = k.split(".")[0];
      if (!(ns in en)) continue; // not a translation key (e.g. an object path)
      if (isPrefix || k.endsWith(".")) { // t("common.xp.b_" + id): some English key must start with it
        const path = k.endsWith(".") ? k.slice(0, -1) : k;
        if (path !== ns && !enKeys.has(path) && ![...enKeys].some((e) => e.startsWith(k))) errors.push(`${relative(REPO, file)}: key prefix "${k}" is not in en/${ns}.json`);
        continue;
      }
      if (!enKeys.has(k)) errors.push(`${relative(REPO, file)}: key "${k}" is not in en/${ns}.json`);
    }
  }
}

for (const w of warnings) console.log(`warn  ${w}`);
for (const e of errors) console.log(`ERROR ${e}`);
const langs = LANGUAGES.map((l) => l.code).join(", ");
console.log(`${Object.keys(en).length} namespaces, ${Object.values(en).reduce((n, f) => n + Object.keys(f).length, 0)} English strings, languages: ${langs} · ${errors.length} errors, ${warnings.length} warnings`);
process.exit(errors.length ? 1 : 0);
