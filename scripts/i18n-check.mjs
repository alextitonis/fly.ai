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
// a plural object holds only CLDR forms; an object that merely has an "other" key (a language list, say) is ordinary nesting (from #939)
const PLURAL_FORMS = new Set(["zero", "one", "two", "few", "many", "other"]);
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
      // a plain-text string (data-i18n, t()) would show an entity literally
      if (/&(#\d+|[a-z]+);/i.test(v) && !/&(#\d+|[a-z]+);|<\w/i.test(enVal)) errors.push(`${code}/${ns}.json: ${k} has an HTML entity but English is plain text: write the character`);
    }
  }
}

// keys used by pages and code must exist in English
const enKeys = new Set();
for (const [ns, flat] of Object.entries(en)) for (const k of Object.keys(flat)) {
  const parts = `${ns}.${k.split("#")[0]}`.split(".");
  for (let i = 2; i <= parts.length; i++) enKeys.add(parts.slice(0, i).join("."));
}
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
// The wrapper is not always called t: earn.js has tr(key) -> flyI18n.t(NS + key)
// with const NS = "earn.", maker.js has L(key, en) -> t("maker." + key) plus
// h(...) delegating to L and CORE.setTr(L) installing it as tr, logcheck.js has
// tr = (k) => t(`quantum.check.${k}`), and home.js/site.js have tr(key) passing
// the full key through. None of those literal calls were checked, so a typo'd
// key showed the raw key (earn) or English forever (maker) with the checker
// green. Detect a wrapper from its definition -- it must delegate to
// flyI18n.t / t with its first parameter, optionally behind a fixed prefix --
// so same-named local dictionaries (boxdrop.js tr, nav.js L) stay unchecked.
function wrappersIn(src, base) {
  const consts = new Map();
  for (const m of src.matchAll(/\bconst\s+(\w+)\s*=\s*["'`]([\w.-]+\.)["'`]/g)) consts.set(m[1], m[2]);
  const defs = [];
  const DEF = /(?:function\s+(\w+)\s*\(|(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\()\s*(\w+)[^)]*\)\s*(=>)?/g;
  for (const m of src.matchAll(DEF)) {
    // The definition's own body only: a fixed window would run into the next
    // function, whose delegation (same parameter name) is not this one's.
    let i = m.index + m[0].length;
    while (i < src.length && /\s/.test(src[i])) i++;
    let end;
    if (src[i] === "{") {
      let depth = 0;
      for (end = i; end < src.length; end++) {
        if (src[end] === "{") depth++;
        else if (src[end] === "}" && --depth === 0) { end++; break; }
      }
    } else {
      end = src.indexOf(";", i);
      if (end === -1) end = Math.min(src.length, i + 600);
    }
    defs.push({ name: m[1] ?? m[2], param: m[3], arrow: !!m[4], start: m.index, body: src.slice(m.index, end) });
  }
  // A name can be redefined in another scope with another prefix (desk.js
  // defines say(k) -> t("stats." + k) and later say(k) -> t("perps." + k)),
  // so each wrapper covers calls from its definition to the next same-named
  // definition.
  const wrappers = []; // {name, prefix ("" for full keys), start}
  for (const { name, param, body, start } of defs) {
    if (name === "t") continue; // the t wrapper is resolved through WRAPPER above
    const p = param.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    let prefix;
    // flyI18n.t(...) carries the full key; a bare t(...) goes through the
    // file's own t wrapper, so its literal sits behind that wrapper's prefix
    // (desk.js: say(k) -> t("perps." + k) means desk.perps.<k>).
    let m = body.match(new RegExp(`flyI18n\\??\\.t\\??\\(\\s*["'\`]([\\w.-]+\\.)["'\`]\\s*\\+\\s*${p}\\b`));
    if (m) prefix = m[1];
    else if ((m = body.match(new RegExp(`(?<![\\w$.])t\\(\\s*["'\`]([\\w.-]+\\.)["'\`]\\s*\\+\\s*${p}\\b`))
      ?? body.match(new RegExp(`(?<![\\w$.])t\\(\\s*\`([\\w.-]+\\.)\\$\\{${p}\\}`)))) prefix = base + m[1];
    else if ((m = body.match(new RegExp(`\\bconst\\s+(\\w+)\\s*=\\s*["'\`]([\\w.-]+\\.)["'\`]\\s*\\+\\s*${p}\\b`)))
      && new RegExp(`(?:flyI18n\\??\\.t\\??|(?<![\\w$.])t\\()\\s*${m[1]}\\b`).test(body)) prefix = base + m[2];
    else if ((m = body.match(new RegExp(`flyI18n\\??\\.t\\??\\(\\s*(\\w+)\\s*\\+\\s*${p}\\b`))) && consts.has(m[1])) prefix = consts.get(m[1]);
    else if (new RegExp(`flyI18n\\??\\.t\\??\\(\\s*${p}\\s*[,)]`).test(body)) prefix = "";
    if (prefix !== undefined) wrappers.push({ name, prefix, start });
  }
  // Aliases: const h = (key, en, vars) => L(key, ...) inherits L's prefix, and
  // CORE.setTr(L) installs L as the file's tr.
  const byName = (n) => wrappers.find((w) => w.name === n)?.prefix;
  for (const { name, param, arrow, body, start } of defs) {
    if (!arrow || byName(name) !== undefined) continue;
    const m = body.match(new RegExp(`=>\\s*(\\w+)\\(\\s*${param}\\b`));
    if (m && byName(m[1]) !== undefined) wrappers.push({ name, prefix: byName(m[1]), start });
  }
  const setTr = src.match(/\.setTr\((\w+)\)/);
  if (setTr && byName(setTr[1]) !== undefined && /\blet\s+tr\b/.test(src)) {
    wrappers.push({ name: "tr", prefix: byName(setTr[1]), start: 0, end: src.length });
  }
  for (const w of wrappers) {
    if (w.end !== undefined) continue;
    const next = defs.filter((d) => d.name === w.name && d.start > w.start).map((d) => d.start);
    w.end = next.length ? Math.min(...next) : src.length;
  }
  return wrappers;
}
for (const root of ["docs", "world", "flybook/web", "mine/web"]) {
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
    for (const { name, prefix: wprefix, start, end } of wrappersIn(src, prefix)) {
      if (wprefix) { // same prefix check as the t wrapper above
        const pns = wprefix.split(".")[0], ppath = wprefix.slice(0, -1);
        if (!(pns in en) || (ppath !== pns && !enKeys.has(ppath))) errors.push(`${relative(REPO, file)}: key prefix "${wprefix}" is not in en/${pns}.json`);
      }
      const call = new RegExp(`(?<![\\w$.])${name}\\(\\s*["'\`]([a-zA-Z][\\w.-]*)(["'\`]|\\$\\{)\\s*(\\+)?`, "g");
      for (const m of src.matchAll(call)) {
        if (m.index < start || m.index >= end) continue; // another scope's same-named wrapper
        if (!wprefix && !m[1].includes(".")) continue; // full-key wrapper: a dotless literal is not a key
        add(wprefix + m[1], m[2] === "${" || !!m[3]);
      }
    }
    for (const m of src.matchAll(/data-i18n-attr="([^"]+)"/g)) for (const pair of m[1].split(";")) { const k = pair.split(":")[1]?.trim(); if (k) add(k, false); }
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
