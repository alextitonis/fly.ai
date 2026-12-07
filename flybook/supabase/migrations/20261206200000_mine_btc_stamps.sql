-- Bitcoin timestamps for the daily roots (2026-12-06, mine/src/btcstamps.ts): each day's flies' log root (logs) and
-- validated root (validated) is written into a short text file, and that file is timestamped on Bitcoin through
-- OpenTimestamps. ots holds the .ots proof (base64): pending until the calendar's Bitcoin transaction is mined, then
-- upgraded and checked against the block header (status bitcoin, with its height, block and time).
-- No semicolons inside comments: the test loader splits this file on them.

create table if not exists mine.btc_stamps (
  kind        text not null check (kind in ('logs', 'validated')),
  day         int not null,
  root        text not null check (root ~ '^0x[0-9a-f]{64}$'),
  file        text not null,                -- the stamped text (its sha256 is the digest)
  digest      text not null check (digest ~ '^[0-9a-f]{64}$'),
  ots         text not null,                -- the OpenTimestamps proof, base64
  status      text not null default 'pending' check (status in ('pending', 'bitcoin')),
  height      int,
  block       text,
  block_time  timestamptz,
  tried_at    timestamptz,
  made_at     timestamptz not null default now(),
  primary key (kind, day)
);
create index if not exists btc_stamps_pending on mine.btc_stamps (tried_at) where status = 'pending';
