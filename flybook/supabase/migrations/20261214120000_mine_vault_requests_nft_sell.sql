-- Sell one of a fly's minted NFTs into its best offer, from the fly page or the fly's chat (2026-12-14, MINT-PLAN.md;
-- the user: "option to sell via ui/chat nfts"): kind 'nft_sell' (mine/src/vaults.ts, flytrade/vaults/vmint.py).
-- The same list as 20261118200000 plus the one.
alter table mine.vault_requests drop constraint vault_requests_kind_check;
alter table mine.vault_requests add constraint vault_requests_kind_check
  check (kind in ('register', 'withdraw', 'move', 'pot_create', 'pot_join', 'pot_leave', 'pass_burn', 'promo_grant',
                  'sol_on', 'sol_off', 'sol_in', 'sol_out',
                  'perp_on', 'perp_set', 'perp_in', 'perp_out', 'perp_off', 'perp_close', 'transfer',
                  'ely_in', 'ely_out', 'sell', 'zero_in', 'zero_out', 'nft_sell'));
