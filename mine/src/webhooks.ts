/**
 * Feeding a paid order's results to the buyer as miners settle them. Three ways, all over the same rows:
 *
 *  - pull:    GET /api/orders/:id/results?after=<seq>, a page of rows settled after `seq`, and `next` to ask with
 *  - stream:  GET /api/orders/:id/stream?after=<seq>, server-sent events: `result` per row, `status` as it changes
 *  - webhook: the order's https URL gets POSTs of up to WEBHOOK_BATCH rows, signed with the order's secret,
 *             retried with backoff until the URL answers 2xx; a last POST carries the final status
 *
 * Every settled row has a `seq` that only grows, so a buyer who keeps the last one seen never misses or repeats a row.
 *
 * Webhook signature: header `X-Flyai-Signature: t=<unix ms>,v1=<hex>` where hex = HMAC-SHA256(secret, `${t}.${body}`).
 * Check it against the raw body and reject old timestamps.
 */
import { createHmac, timingSafeEqual } from "node:crypto";
import { lookup } from "node:dns/promises";
import { isIP } from "node:net";

export const WEBHOOK_BATCH = 500;

function internalIPv4(a: number, b: number): boolean {
  return a === 0 || a === 10 || a === 127 || (a === 100 && b >= 64 && b < 128) || (a === 169 && b === 254)
    || (a === 172 && b >= 16 && b < 32) || (a === 192 && b === 168) || (a === 198 && (b === 18 || b === 19)) || a >= 224;
}

function parseIPv6(raw: string): number[] | null {
  const ip = raw.split("%", 1)[0].toLowerCase();
  if (isIP(ip) !== 6) return null;
  let head = ip;
  let v4Groups: number[] = [];
  const lastColon = ip.lastIndexOf(":");
  if (lastColon !== -1 && ip.includes(".")) {
    const v4 = ip.slice(lastColon + 1);
    if (isIP(v4) !== 4) return null;
    const [a, b, c, d] = v4.split(".").map(Number);
    v4Groups = [(a << 8) | b, (c << 8) | d];
    head = ip.slice(0, lastColon);
    if (head.endsWith(":")) head += ":";
  }
  const halves = head.split("::");
  if (halves.length > 2) return null;
  const parseSide = (s: string) => (s === "" ? [] : s.split(":").map((g) => parseInt(g, 16)));
  const left = parseSide(halves[0]);
  const right = halves.length === 2 ? [...parseSide(halves[1]), ...v4Groups] : [...v4Groups];
  const need = 8 - left.length - right.length;
  if (halves.length === 1 ? need !== 0 : need < 0) return null;
  return [...left, ...Array<number>(need).fill(0), ...right];
}

/** A private, loopback, link-local or otherwise internal address, which a webhook must not reach. */
export function internalAddress(ip: string): boolean {
  if (isIP(ip) === 4) {
    const [a, b] = ip.split(".").map(Number);
    return internalIPv4(a, b);
  }
  const g = parseIPv6(ip);
  if (!g) return true;
  const zeroBefore = (end: number) => g.slice(0, end).every((x) => x === 0);
  const embedded = (hi: number) => internalIPv4(hi >> 8, hi & 255);
  // unspecified (::) and loopback (::1), in any compressed or expanded form
  if (zeroBefore(7) && g[7] <= 1) return true;
  // IPv4-mapped (::ffff:0:0/96), IPv4-translated (::ffff:0:0:0/96),
  // deprecated IPv4-compatible (::/96), and NAT64 well-known (64:ff9b::/96)
  if ((zeroBefore(5) && g[5] === 0xffff)
    || (zeroBefore(4) && g[4] === 0xffff && g[5] === 0)
    || zeroBefore(6)
    || (g[0] === 0x0064 && g[1] === 0xff9b && g[2] === 0 && g[3] === 0 && g[4] === 0 && g[5] === 0)) return embedded(g[6]);
  // NAT64 local-use (64:ff9b:1::/48)
  if (g[0] === 0x0064 && g[1] === 0xff9b && g[2] === 1) return true;
  // 6to4 (2002::/16) carries an embedded IPv4 address in groups 1 and 2
  if (g[0] === 0x2002) return embedded(g[1]);
  // discard-only (100::/64), Teredo (2001::/32), benchmarking (2001:2::/48), documentation (2001:db8::/32)
  if ((g[0] === 0x0100 && g[1] === 0 && g[2] === 0 && g[3] === 0)
    || (g[0] === 0x2001 && (g[1] === 0 || (g[1] === 2 && g[2] === 0) || g[1] === 0x0db8))) return true;
  // ULA (fc00::/7), link-local (fe80::/10), deprecated site-local (fec0::/10), multicast (ff00::/8)
  return (g[0] & 0xfe00) === 0xfc00 || (g[0] & 0xffc0) === 0xfe80 || (g[0] & 0xffc0) === 0xfec0 || (g[0] & 0xff00) === 0xff00;
}

/**
 * The URL a webhook may be sent to: https, no credentials, and a host that resolves only to public addresses.
 * `allowInternal` (tests) also lets http and internal hosts through.
 */
export async function checkWebhook(raw: string, allowInternal = false): Promise<URL> {
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    throw new Error("webhook must be a URL");
  }
  if (raw.length > 500) throw new Error("webhook URL is too long");
  if (url.protocol !== "https:" && !(allowInternal && url.protocol === "http:")) throw new Error("webhook must be https");
  if (url.username || url.password) throw new Error("webhook URL can't carry credentials");
  if (allowInternal) return url;
  const host = url.hostname.replace(/^\[|\]$/g, "");
  let addresses: string[];
  try {
    addresses = isIP(host) ? [host] : (await lookup(host, { all: true })).map((a) => a.address);
  } catch {
    throw new Error(`webhook host ${host} doesn't resolve`);
  }
  if (!addresses.length || addresses.some(internalAddress)) throw new Error("webhook must point at a public address");
  return url;
}

export function sign(secret: string, body: string, at = Date.now()): string {
  return `t=${at},v1=${createHmac("sha256", secret).update(`${at}.${body}`).digest("hex")}`;
}

/** What a receiver does: true if `header` signs `body` with `secret` and is younger than `maxAgeMs`. */
export function verify(secret: string, body: string, header: string, maxAgeMs = 5 * 60_000): boolean {
  const m = /^t=(\d+),v1=([0-9a-f]{64})$/.exec(header);
  if (!m || Math.abs(Date.now() - Number(m[1])) > maxAgeMs) return false;
  const want = createHmac("sha256", secret).update(`${m[1]}.${body}`).digest();
  return timingSafeEqual(want, Buffer.from(m[2], "hex"));
}

/** Delay before retry n (1-based): 10 s doubling, at most an hour. */
export const backoffMs = (fails: number): number => Math.min(3_600_000, 10_000 * 2 ** Math.max(0, fails - 1));

/** Retries before a webhook is given up on (about two days at the cap); the results stay pullable. */
export const WEBHOOK_MAX_FAILS = 60;
