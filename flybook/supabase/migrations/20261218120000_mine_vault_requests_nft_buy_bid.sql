-- Buy or bid on NFTs that exist already, from the fly page or the fly's chat (2026-12-18, the user: "add option to
-- Buy/Bid NFTs that exist already, via our scout that finds and also if user says in chat"): kinds 'nft_buy' and
-- 'nft_bid' (mine/src/vaults.ts, flytrade/vaults/vmint.py ask). The same list as 20261214120000 plus the two.
alter table mine.vault_requests drop constraint vault_requests_kind_check;
alter table mine.vault_requests add constraint vault_requests_kind_check
  check (kind in ('register', 'withdraw', 'move', 'pot_create', 'pot_join', 'pot_leave', 'pass_burn', 'promo_grant',
                  'sol_on', 'sol_off', 'sol_in', 'sol_out',
                  'perp_on', 'perp_set', 'perp_in', 'perp_out', 'perp_off', 'perp_close', 'transfer',
                  'ely_in', 'ely_out', 'sell', 'zero_in', 'zero_out', 'nft_sell', 'nft_buy', 'nft_bid'));
