import test from "node:test";
import assert from "node:assert/strict";

delete process.env.DATA_DIR;
const { before, log, record } = await import("./track.ts");

test("track preserves case-sensitive Solana Base58 mints in log, before, DexScreener lookup, and tally", async () => {
  const SOL_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";
  const EVM_MIXED = "0xAbCdEf0123456789AbCdEf0123456789AbCdEf01";
  const OLD_TS = Date.now() - 10 * 86_400_000;

  await log({ symbol: "USDC", chain: "solana", ca: SOL_MINT, level: "clear", price: 1.0, liq: 500_000 }, OLD_TS);
  await log({ symbol: "EVM", chain: "base", ca: EVM_MIXED, level: "clear", price: 2.0, liq: 100_000 }, OLD_TS);

  const prevSol = await before(SOL_MINT, "solana");
  assert.equal(prevSol?.ca, SOL_MINT);
  const prevEvm = await before(EVM_MIXED.toLowerCase(), "base");
  assert.equal(prevEvm?.ca, EVM_MIXED.toLowerCase());

  const urls: string[] = [];
  const origFetch = globalThis.fetch;
  globalThis.fetch = (async (u: string | URL | Request) => {
    const s = String(u);
    urls.push(s);
    if (s.includes("/solana/")) {
      const addr = s.split("/").pop();
      const body = addr === SOL_MINT ? [{ baseToken: { address: SOL_MINT }, liquidity: { usd: 500_000 }, priceUsd: "1.05" }] : [];
      return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
    }
    return new Response(JSON.stringify([{ baseToken: { address: EVM_MIXED }, liquidity: { usd: 100_000 }, priceUsd: "2.2" }]), { status: 200 });
  }) as typeof fetch;

  try {
    const rec = await record();
    assert.ok(urls.some((u) => u.endsWith(`/solana/${SOL_MINT}`)), `expected exact-case Solana mint in URL, got ${urls}`);
    const clear = rec.week.find((t) => t.level === "clear")!;
    assert.equal(clear.n, 2);
    assert.equal(clear.dead, 0);
    assert.ok(clear.medianChange != null && Math.abs(clear.medianChange - 0.075) < 1e-9);
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("track keeps a priced pool's price when the deepest pool quotes none", async () => {
  const CA = "0x1111111111111111111111111111111111111111";
  await log({ symbol: "DEEP", chain: "base", ca: CA, level: "watch", price: 2.0, liq: 100_000 }, Date.now() - 10 * 86_400_000);
  const origFetch = globalThis.fetch;
  globalThis.fetch = (async (u: string | URL | Request) => {
    const s = String(u);
    const body = s.includes(CA) ? [
      { baseToken: { address: CA }, liquidity: { usd: 100_000 }, priceUsd: null },
      { baseToken: { address: CA }, liquidity: { usd: 50_000 }, priceUsd: "3" },
    ] : [];
    return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
  }) as typeof fetch;
  try {
    const rec = await record();
    const watch = rec.week.find((t) => t.level === "watch")!;
    assert.equal(watch.dead, 0);
    assert.equal(watch.medianChange, 0.5);
  } finally {
    globalThis.fetch = origFetch;
  }
});
