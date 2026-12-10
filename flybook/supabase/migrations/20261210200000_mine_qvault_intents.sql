-- ERC-8553 phase 4 review (2026-12-10): the Quantum Vault / Account pages keep the UNSIGNED call (its "intent") on the
-- server before reserving its digest on chain (FreshnessRegistry) and signing it, so any of the owner's devices can
-- finish exactly that call. Signed calls and intents each have their own cap of 3 per key (mine/src/quantum.ts).
alter table mine.qvault_pending add column if not exists signed boolean not null default true;
