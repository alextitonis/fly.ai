-- Connect Discord (2026-12-07, mine/src/dclink.ts): a wallet links its Discord account through Discord's OAuth 2.0;
-- the server keeps only the account (never the token) and, while the wallet holds $FLYAI or a Trader Fly, the fly.ai
-- bot gives that account the Holder role in the fly.ai server. One Discord account per wallet and one wallet per
-- account. A linked account in the server earns 50 XP (mine/src/xp.ts "discord"). Written and read by the mine server only.
create table if not exists mine.discord_links (
  wallet        text primary key check (wallet ~ '^0x[0-9a-f]{40}$'),
  discord_id    text not null unique,
  username      text not null,
  name          text,
  avatar        text,
  linked_at_ms  bigint not null,
  in_server     boolean not null default false,  -- in the fly.ai server at the last check (XP, like Telegram's group)
  holder        boolean not null default false,  -- the wallet's last holder answer
  role_given    boolean not null default false,  -- the bot gave the role (it only ever takes back a role it gave)
  checked_at_ms bigint not null default 0
);
create index if not exists discord_links_checked on mine.discord_links (checked_at_ms);

-- a sign-in on its way to Discord and back: the state goes to Discord; used once, 10 minutes
create table if not exists mine.discord_oauth (
  state         text primary key,
  wallet        text not null,
  return_to     text not null,
  created_at_ms bigint not null
);
