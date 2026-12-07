-- Connect Discord's second holder role (2026-12-07, mine/src/dclink.ts): the Fly Holder role for wallets holding a
-- Trader Fly, beside the token role for 10,000+ $FLYAI (whose answer stays in holder / role_given).
alter table mine.discord_links add column if not exists fly_holder boolean not null default false;      -- holds a Trader Fly
alter table mine.discord_links add column if not exists fly_role_given boolean not null default false;  -- the bot gave the Fly Holder role
