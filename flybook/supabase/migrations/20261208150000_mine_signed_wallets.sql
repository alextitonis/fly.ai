-- ERC-8547 version 2 messages (2026-12-08): a signed day carries the wallet set its message signs (keccak256 of it is in
-- the message), so validators can check it and completeness can use it. Null = a version 1 message (no signed set).
alter table mine.quantum_days add column if not exists wallets jsonb;
alter table mine.agent_days add column if not exists wallets jsonb;
