-- Free gas for registering a Fly Validator key (2026-12-08): one grant per wallet, booked before it is sent, so two
-- requests can't both be paid. tx is null while sending; a send that never left is deleted so the wallet can ask again.
create table if not exists mine.validator_gas (
  wallet      text primary key check (wallet ~ '^0x[0-9a-f]{40}$'),
  miner       text not null,
  amount_wei  text not null,
  tx          text,
  at          timestamptz not null default now()
);
create index if not exists validator_gas_at on mine.validator_gas (at);

-- 100 XP once for registering a validator key (src/validators.ts registered): a new one-off XP source
alter table mine.xp_events drop constraint if exists xp_events_source_check;
alter table mine.xp_events add constraint xp_events_source_check
  check (source in ('market', 'buy', 'breed', 'feed', 'claimstake', 'passburn', 'share', 'checkin', 'quest', 'bug', 'refquest', 'expedition', 'validator'));
