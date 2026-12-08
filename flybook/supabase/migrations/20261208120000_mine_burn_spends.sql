-- One $FLYAI burn pays for one thing (2026-12-08, PR #306): every feature that takes a burn tx as payment claims it here,
-- in the same transaction as its own record. Before this, chat packs, quest rerolls, pet speed-ups and follow passes each
-- checked only their own table, so one burn could pay in all four. Written and read by the mine server only.
create table if not exists mine.burn_spends (
  tx    text primary key check (tx ~ '^0x[0-9a-f]{64}$'),
  what  text not null,                       -- pack | reroll | speedup | follow
  at    timestamptz not null default now()
);
alter table mine.burn_spends enable row level security;
insert into mine.burn_spends (tx, what) select tx, 'pack' from mine.chat_packs on conflict do nothing;
insert into mine.burn_spends (tx, what) select tx, 'reroll' from mine.xp_quest_buys on conflict do nothing;
insert into mine.burn_spends (tx, what) select tx, 'speedup' from mine.pet_speedups on conflict do nothing;
insert into mine.burn_spends (tx, what) select burn_tx, 'follow' from mine.follow_passes on conflict do nothing;
