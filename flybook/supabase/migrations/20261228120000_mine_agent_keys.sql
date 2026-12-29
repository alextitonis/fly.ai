-- ERC-8547 retired keys and conflicting messages (2026-12-28, nagavaimah-ops' review on ethereum/ERCs#2319).
-- previous_keys: the registration file's postQuantum.previousKeys as last read, [{"publicKey": "0x…", "until": "YYYY-MM-DD"}]:
-- the key in effect for a day is the entry with the earliest until after it, else outside_agents.public_key.
alter table mine.outside_agents add column if not exists previous_keys jsonb not null default '[]'::jsonb;

-- Other messages the same key signed for a day the agent already sent (POST .../evidence). The message and its signature
-- are kept whole, so anyone can check them; the day's report names their hashes (conflictingMessages).
create table if not exists mine.agent_conflicts (
  agent_id     int not null references mine.outside_agents (agent_id),
  day          int not null,
  message_hash text not null,
  message      text not null,
  signature    text not null,
  seen_at      timestamptz not null default now(),
  primary key (agent_id, day, message_hash)
);
