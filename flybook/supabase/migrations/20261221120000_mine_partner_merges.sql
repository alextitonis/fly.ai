-- Partner NFT merges (2026-12-21, the user: "the burning mechanism for flies ... do the same for Bullas and Enjoyoors, it'll
-- burn 1 randomly (sending to the 0 address as there is no actual burn function) and keep 1 ... same rates with flies").
-- A partner collection has no burn and no breeder contract of ours, so the merge is kept here: the holder names two of
-- their NFTs of one collection, mine/src/partners.ts picks one of them at random to burn (it stays the same for that pair),
-- the holder sends it to the burn address on its own chain, and once ownerOf shows it there the kept NFT is one generation
-- past the older of the two (FlyBreeder's rule). Its generation earns what a bred Trader Fly's does
-- (flytrade/desk/generations.py): the Partners pot share x2.2 / x3.3 / x4.4, the wallet's profit fee 2 points lower a gen.

create table if not exists mine.partner_merges (
  id          bigserial primary key,
  partner     text not null,
  keep_id     bigint not null,                                      -- our ids (a collection's offset + its token number)
  burn_id     bigint not null,
  holder      text not null check (holder ~ '^0x[0-9a-f]{40}$'),
  status      text not null default 'pending' check (status in ('pending', 'done', 'void', 'expired')),
  generation  integer,                                              -- the kept NFT's generation once done
  created_at  timestamptz not null default now(),
  done_at     timestamptz
);
create index if not exists partner_merges_open on mine.partner_merges (partner, status) where status = 'pending';
create index if not exists partner_merges_holder on mine.partner_merges (partner, holder);

-- every partner NFT that has a generation (none = Gen 0); flytrade/vaults reads it by desk id
create table if not exists mine.partner_gens (
  desk_id     bigint primary key,                                   -- partnerflies.leaf_id(partner, our id)
  partner     text not null,
  token       bigint not null,                                      -- our id
  generation  integer not null default 0,
  merges      integer not null default 0,
  updated_at  timestamptz not null default now()
);
create index if not exists partner_gens_partner on mine.partner_gens (partner);
