-- ERC-8547 resolutions (2026-12-09, after a LinkedIn review): when each wallet first showed up in an outside agent's
-- classical records (registry owner, agentWallet, the registration file's list). Append-only: one row per look, at
-- registration and at every submitted day. A "disown" of (day, wallet) is admitted only when the wallet appears in no
-- look up to that day's end and a look during or after the day, before it first appeared, didn't list it
-- (mine/src/validators.ts disownAdmissible).
create table if not exists mine.agent_wallet_obs (
  id        bigserial primary key,
  agent_id  int not null references mine.outside_agents (agent_id),
  at        timestamptz not null default now(),
  wallets   jsonb not null,           -- lowercase, the union of the sources below
  sources   jsonb not null            -- {"owner": "0x…", "agentWallet": "0x…" | null, "file": ["0x…"]}
);
create index if not exists agent_wallet_obs_agent_at on mine.agent_wallet_obs (agent_id, at);
