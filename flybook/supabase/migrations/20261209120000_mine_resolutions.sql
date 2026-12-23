-- ERC-8547 version 3 messages (2026-12-09, after a LinkedIn review: "disputed" must not be terminal): a signed day may
-- carry resolutions of earlier days' unsigned wallets ({day, wallet, as: adopt|disown}; keccak256 of them is in the
-- message). Null = a version 1 or 2 message (no resolutions).
alter table mine.agent_days add column if not exists resolutions jsonb;
