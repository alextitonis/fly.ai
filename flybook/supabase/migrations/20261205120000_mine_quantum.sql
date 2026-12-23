-- Quantum-signed flies (2026-12-05, mine/src/quantum.ts, flytrade/QUANTUM-PLAN.md part 2): each fly's trades of one
-- UTC day, as signed with that fly's ML-DSA-65 key (FIPS 204), and one row per day for the tree of all flies' signed
-- logs that the keeper anchors on chain (FlyLogRoots). The trade lines are kept as signed, so a day can always be
-- shown and checked exactly as it was signed. The signature itself is deterministic and re-made on request.
create table if not exists mine.quantum_days (
  fly         int not null,
  day         int not null,                 -- unix days (UTC)
  trades      jsonb not null,               -- the signed trade lines, in order
  root        text not null check (root ~ '^0x[0-9a-f]{64}$'),   -- Merkle root over the lines
  message     text not null,                -- what the fly's key signed (canonical JSON)
  leaf        text not null check (leaf ~ '^0x[0-9a-f]{64}$'),   -- keccak256(message): this fly's leaf in the day's tree
  made_at     timestamptz not null default now(),
  primary key (fly, day)
);
create index if not exists quantum_days_day on mine.quantum_days (day);

create table if not exists mine.quantum_anchors (
  day         int primary key,
  root        text not null check (root ~ '^0x[0-9a-f]{64}$'),   -- the tree of every fly's leaf that day
  flies       int not null,
  tx          text check (tx is null or tx ~ '^0x[0-9a-f]{64}$'),  -- FlyLogRoots.post, once sent
  posted_at   timestamptz,
  made_at     timestamptz not null default now()
);
-- a day whose on-chain root differs from ours, or a day with no trades: why it isn't (re)posted
alter table mine.quantum_anchors add column if not exists note text;

-- The Quantum Vault's waiting signatures (reviews 2026-12-05): a one-time key may sign ONE message, so a signed withdrawal
-- or cancel is kept here (after its dry run, before it is sent) for the owner's other devices to resend instead of
-- signing something else. ADD-ONLY: nothing is ever deleted or replaced (a stolen wallet key, which is all a sign-in
-- needs, must not be able to erase a real record). The page checks each record's signature against the vault's
-- current key before trusting it, so a planted one is ignored. Stale once the key is used on chain.
create table if not exists mine.qvault_pending (
  owner       text not null check (owner ~ '^0x[0-9a-f]{40}$'),
  idx         numeric not null,
  key         text not null check (key ~ '^0x[0-9a-f]{64}$'),
  h           text not null,                -- sha256 of the args JSON: one row per distinct call
  fn          text not null check (fn in ('withdraw', 'cancelRecovery')),
  args        jsonb not null,
  at          timestamptz not null default now(),
  primary key (owner, idx, key, h)
);
