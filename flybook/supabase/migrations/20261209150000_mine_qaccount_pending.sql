-- Quantum Accounts (2026-12-09, flytrade/QUANTUM-ACCOUNT-PLAN.md): the owner's other devices also see an account's
-- signed execute / cancelRecovery waiting to be sent (mine/src/quantum.ts checkAccountRecord), like the vault's.
alter table mine.qvault_pending drop constraint if exists qvault_pending_fn_check;
alter table mine.qvault_pending add constraint qvault_pending_fn_check
  check (fn in ('withdraw', 'cancelRecovery', 'execute', 'accountCancel'));
