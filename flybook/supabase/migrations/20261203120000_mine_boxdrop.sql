-- Fly Box drop (2026-12-03, mine/src/boxdrop.ts): a website buy of 500k+ $FLYAI rolls once for 0 / 1 / 2 free Fly
-- Boxes. One row per buy tx (the roll, or 'not held' / 'budget' notes); sent_tx once the team's task has minted them.
create table if not exists mine.boxdrop_rolls (
  tx          text primary key check (tx ~ '^0x[0-9a-f]{64}$'),
  wallet      text not null check (wallet ~ '^0x[0-9a-f]{40}$'),
  flyai       numeric not null,
  boxes       int not null check (boxes between 0 and 2),
  at          timestamptz not null,
  note        text,
  sent_tx     text check (sent_tx is null or sent_tx ~ '^0x[0-9a-f]{64}$'),
  rolled_at   timestamptz not null default now()
);
create index if not exists boxdrop_rolls_wallet on mine.boxdrop_rolls (wallet);
