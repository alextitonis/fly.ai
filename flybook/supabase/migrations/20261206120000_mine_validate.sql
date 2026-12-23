-- Fly Validators (2026-12-05, mine/src/validators.ts, flytrade/VALIDATORS-PLAN.md): miners check every signed daily
-- trade log, the flies' (mine.quantum_days) and outside ERC-8004 agents' (mine.agent_days); 3 verdicts per log from
-- different wallets, re-checked by the server; validators then sign the day root of the VALID logs for FlyLogRootsV2
-- (k of n).
create table if not exists mine.validation_tasks (
  id          bigserial primary key,
  kind        text not null check (kind in ('fly', 'agent')),
  subject     int not null,                 -- the fly number, or the outside agent's ERC-8004 id
  day         int not null,                 -- unix days (UTC), as quantum_days
  status      text not null default 'open' check (status in ('open', 'valid', 'invalid')),
  reason      text,                         -- the server's own verdict reason once settled
  made_at     timestamptz not null default now(),
  settled_at  timestamptz,
  unique (kind, subject, day)
);
create index if not exists validation_tasks_open on mine.validation_tasks (status, day);
create index if not exists validation_tasks_day on mine.validation_tasks (day);

create table if not exists mine.validation_verdicts (
  task_id     bigint not null references mine.validation_tasks (id) on delete cascade,
  wallet      text not null check (wallet ~ '^0x[0-9a-f]{40}$'),
  miner       text not null,
  ok          boolean not null,
  reason      text,
  checked     int not null default 0,
  unverified  int not null default 0,
  ip          text,
  at          timestamptz not null default now(),
  correct     boolean,                      -- matches the server's own verdict (set when the task settles)
  primary key (task_id, wallet)
);
create index if not exists validation_verdicts_wallet on mine.validation_verdicts (wallet, at);

-- a day's tree over the messages of its VALID logs (flies by number, then outside agents by id), for FlyLogRootsV2
create table if not exists mine.validated_days (
  day         int primary key,
  root        text not null check (root ~ '^0x[0-9a-f]{64}$'),
  agents      int not null,                 -- leaves in the tree (flies + outside agents)
  leaves      jsonb not null,               -- [{kind, subject, leaf}] in tree order: proofs are made from this
  tx          text check (tx is null or tx ~ '^0x[0-9a-f]{64}$'),   -- FlyLogRootsV2.anchorDay, once sent
  note        text,                         -- the chain already had this day (anchored by someone else, or another root)
  made_at     timestamptz not null default now(),
  posted_at   timestamptz
);

create table if not exists mine.anchor_signatures (
  day         int not null,
  key         text not null check (key ~ '^0x[0-9a-f]{40}$'),   -- the validator key that signed
  wallet      text not null check (wallet ~ '^0x[0-9a-f]{40}$'),
  miner       text not null,
  root        text not null,
  signature   text not null,
  at          timestamptz not null default now(),
  primary key (day, wallet)
);

-- outside ERC-8004 agents (Identity Registry on Robinhood Chain) that log through the SDK; their ML-DSA key comes
-- from their own registration file, so only the agent's owner can set it
create table if not exists mine.outside_agents (
  agent_id      int primary key,
  owner         text not null,              -- checksummed, pays the fee after the free month
  public_key    text not null,              -- ML-DSA-65, from the "quantum" entry of the agent file
  uri           text not null,
  registered_at timestamptz not null default now(),
  free_until    timestamptz not null,
  refreshed_at  timestamptz not null default now()
);

create table if not exists mine.agent_days (
  agent_id    int not null references mine.outside_agents (agent_id),
  day         int not null,
  trades      jsonb not null,
  root        text not null check (root ~ '^0x[0-9a-f]{64}$'),
  message     text not null,
  signature   text not null,
  public_key  text not null,                -- the key it was signed with (an agent may change keys later)
  leaf        text not null check (leaf ~ '^0x[0-9a-f]{64}$'),
  fee_wei     text not null default '0',
  at          timestamptz not null default now(),
  primary key (agent_id, day)
);
