-- ERC-8547 (2026-12-10, after a LinkedIn review): the transactions outside agents' wallets execute on Robinhood Chain,
-- for the tx-from completeness source and the direct-transaction links a disown is refused on. No public index serves
-- per-wallet transaction lists, so the server watches the wallets itself (mine/src/txwatch.ts): about once a minute it
-- reads each watched wallet's nonce at the head and finds every new transaction in recent blocks. A wallet's coverage
-- runs from since_at to last_at without a gap; a gap (server down past the RPC's recent-state window) restarts it.
create table if not exists mine.tx_watch (
  wallet      text primary key,      -- lowercase
  since_block bigint not null,       -- coverage starts after this block
  since_at    timestamptz not null,
  last_block  bigint not null,       -- and runs to this one
  last_at     timestamptz not null,
  nonce       bigint not null,       -- at last_block
  has_code    boolean not null default false,   -- a contract account acts in others' transactions: not covered
  resets      int not null default 0
);
create table if not exists mine.wallet_txs (
  hash     text primary key,
  wallet   text not null,            -- the sender (lowercase)
  nonce    bigint not null,
  block    bigint not null,
  at       timestamptz not null,
  to_addr  text                      -- null: a contract creation
);
create index if not exists wallet_txs_wallet_at on mine.wallet_txs (wallet, at);
create index if not exists wallet_txs_to_at on mine.wallet_txs (to_addr, at);
