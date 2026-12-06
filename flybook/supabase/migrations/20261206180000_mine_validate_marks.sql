-- Fly Validators: consequences for agents (2026-12-06, flytrade/VALIDATORS-PLAN.md "Agent marks and bonds").
--   wallets       the addresses an agent's logged transactions must involve: its ERC-8004 owner and agentWallet, plus
--                 any its agent file lists ("quantum": {"wallets": [...]}, which only the owner can set)
--   bond          $FLYAI posted from the owner's mine balance with the agent's first logged day (a 'fee' ledger row,
--                 ref agentbond:<id>:<n>), returned on request (a 'payout' row), slashed on proven fraud
--   banned_until  proven fraud bans the agent for 90 days (no days taken)
--   incomplete    an agent-day whose wallets sent token transfers on Robinhood Chain that its log leaves out
--   client        the validator page's checker version (2 = checks who a transaction involves): a verdict from an
--                 older page isn't counted wrong on a sender mismatch it couldn't see
--   agent_marks   the public record: invalid days and proven fraud, each also written to the ERC-8004 Reputation
--                 Registry by the validators' keeper (tx), with what was slashed and who was paid
-- No semicolons inside comments: the test loader splits this file on them.

alter table mine.outside_agents add column if not exists wallets jsonb not null default '[]'::jsonb;
alter table mine.outside_agents add column if not exists bond_wei text not null default '0';
alter table mine.outside_agents add column if not exists bonds_posted int not null default 0;
alter table mine.outside_agents add column if not exists banned_until timestamptz;
alter table mine.validation_tasks add column if not exists incomplete jsonb;
alter table mine.validation_verdicts add column if not exists client int;

create table if not exists mine.agent_marks (
  id          bigserial primary key,
  agent_id    int not null,
  day         int,                          -- the agent-day it is about (null: evidence about no stored day)
  kind        text not null check (kind in ('invalid', 'fraud')),
  reason      text not null,
  slashed_wei text not null default '0',
  paid        jsonb not null default '[]'::jsonb,   -- [{wallet, wei}] who got the slashed bond
  tx          text,                         -- the Reputation Registry feedback, once sent
  made_at     timestamptz not null default now(),
  unique (agent_id, day, kind)
);
create index if not exists agent_marks_agent on mine.agent_marks (agent_id, made_at);
create index if not exists agent_marks_unsent on mine.agent_marks (made_at) where tx is null;
