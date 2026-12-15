# fly.ai x402 API: rug checks

Pay per call, no account. Base URL: `https://flyai-x402.fly.dev`

| Endpoint | Price | What you get |
|---|---|---|
| `GET /honeypots` | free | The NFT drops fly.ai caught that a new holder can't sell, newest first, each with its reason |
| `GET /nft/{opensea-slug}` | $0.05 | The NFT rug check for one collection |
| `GET /nft?link=<OpenSea link>` | $0.05 | The same, from a collection or item link |
| `GET /token/{chain}/{address}` | $0.03 | The token rug check for one contract |

`GET /` lists the products and prices. `/openapi.json` and `/.well-known/x402` are there for x402 directories.

## Honeypot list (free)

```
GET /honeypots
```

```json
{
  "count": 8,
  "page": "https://www.flyaiworld.com/scan#nft",
  "honeypots": [
    {"slug": "brilhanteart", "name": "Brilhante", "chain": "robinhood",
     "url": "https://opensea.io/collection/brilhanteart", "contract": "0x8472…",
     "why": "Insider-only selling. The contract approves OpenSea by itself for a hidden list…",
     "minted": 673, "at": 1797330000, "source": "team"}
  ]
}
```

Each entry's `source` says who added it: `radar` (the flies' radar caught it) or `team` (written up by fly.ai). The same list is on Fly Scan, at https://www.flyaiworld.com/scan#nft, and as plain JSON at https://flyai-mine.fly.dev/api/scan/nft-flags.

## NFT rug check ($0.05)

Can a **new holder** sell this collection on OpenSea? Some drops let a hidden list of wallets sell while everyone who mints after them is stuck, with bids as bait. The check reads, and sends nothing:

- **The sale, simulated from a fresh wallet.** It runs OpenSea's approval for the conduit the collection's own bids use.
- **The inner circle.** Of the recent sellers and the wallets bidding, it counts how many the contract already lets OpenSea move.
- **The market.** It compares the best bid with the mint price, and checks how many different wallets did the selling.

```json
{"kind": "nft", "slug": "brilhanteart", "name": "Brilhante", "chain": "robinhood", "contract": "0x8472…",
 "verdict": "danger", "sellable": false, "revert": "custom error 0x3b7e9193",
 "insiders": {"sellers_checked": 10, "sellers_who_can_sell": 10, "bidders_checked": 10, "bidders_who_can_sell": 9},
 "top_bid": 0.008, "mint_price": 0.0016, "coin": "ETH", "distinct_sellers": 6, "top_seller_share": 0.18,
 "findings": [{"severity": "high", "title": "A new holder can't sell it on OpenSea", "explain": "…"}],
 "paid": {"usd": "0.05", "payer": "0x…", "network": "base", "transaction": "0x…"}}
```

It covers Robinhood Chain, Ethereum, Base, Arbitrum and BNB Chain.

## Token rug check ($0.03)

```
GET /token/{chain}/{address}        chain: robinhood, ethereum, base, bsc, arbitrum
```

It combines four checks:

- **A simulated buy and sell** (honeypot.is, on Base and BNB Chain): can it be sold, and at what tax.
- **The contract's switches against holders** (GoPlus): a honeypot flag, blacklists, pausable transfers, a hidden or reclaimable owner, taxes, closed source.
- **Its deepest pool** (DexScreener): real liquidity and age.
- **Fly Scan's latest report** on the same contract, if someone scanned it recently.

```json
{"kind": "token", "chain": "base", "address": "0x…", "verdict": "danger",
 "sources": ["honeypot.is", "GoPlus", "DexScreener"],
 "honeypot": "sell tax 99%", "goplus": {"ok": false, "why": "is_blacklisted", "tax_bps": [0, 9900]},
 "pool": {"liquidity_usd": 3120, "age_hours": 5.0, "dex": "uniswap", "url": "https://dexscreener.com/…"},
 "fly_scan": null,
 "findings": [{"severity": "high", "title": "Its sale fails or is taxed away", "explain": "…"}]}
```

## Verdicts

| Verdict | Meaning |
|---|---|
| `danger` | A high-severity finding, such as a new holder can't sell, or a honeypot. |
| `caution` | Warning signs: bids under mint, thin or very new liquidity, one wallet behind most sales. |
| `clear` | No red flags in these checks. Not a guarantee. |
| `unknown` | Nothing could be read. |

## Paying

1. Call a paid endpoint. HTTP 402 returns the x402 terms (one `accepts` entry per network).
2. Sign one entry and repeat the request with the `PAYMENT-SIGNATURE` header.

You can pay in **USDG on Robinhood Chain** or **USDC on Base** (x402 "exact", gas paid by the facilitator).

A request the check can't answer gets a 400 or 404 before the payment settles, so nothing is charged.

The same checks also run in three other places:
- in a Fly Scan of an OpenSea link (https://www.flyaiworld.com/scan);
- in the Discord `!research` command;
- inside the Trader Flies, before they mint any NFT.
