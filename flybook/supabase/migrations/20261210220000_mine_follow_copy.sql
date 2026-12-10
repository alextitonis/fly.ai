-- Copy a fly for free (2026-12-10, the user: "replace it"): the weekly $FLYAI follow pass (20261105150000) sold zero
-- passes, so following is now a free switch with no end date. The copier pays the followed fly's owner a share of the
-- profit the copied trades make instead (10%, 20% once the leader has 10 funded copiers), taken at withdrawal by the
-- wallets desk (flytrade/vaults/walletdesk.py copy_share_due). A copy row has no payment transactions; stopping sets
-- ends_at to now. Old pass rows keep their payment columns.
alter table mine.follow_passes alter column owner_tx drop not null;
alter table mine.follow_passes alter column burn_tx drop not null;
alter table mine.follow_passes alter column paid_flyai set default 0;
alter table mine.follow_passes alter column burned_flyai set default 0;
alter table mine.follow_passes add column if not exists kind text not null default 'pass' check (kind in ('pass', 'copy'));
