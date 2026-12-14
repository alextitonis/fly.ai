-- Research jobs (2026-12-14): a partner app (Wintr) asks about a token; the Discord bot claims the job, runs !research's
-- facts, rules and X / news / web read (without the fly.ai parts) and writes the report back. mine/src/research.ts.
-- status: queued -> running -> done | failed. level: red | careful | clear | unknown (as the bot's card).
create table if not exists mine.research_jobs (
  id          text primary key,
  target      text not null,                  -- lowercased 0x token address
  chain       text not null,
  partner     text not null,                  -- whose daily allowance it used (no user of theirs is known or kept)
  status      text not null default 'queued' check (status in ('queued', 'running', 'done', 'failed')),
  attempts    int not null default 0,
  created_at  timestamptz not null default now(),
  started_at  timestamptz,
  done_at     timestamptz,
  level       text check (level in ('red', 'careful', 'clear', 'unknown')),
  title       text,
  report      jsonb,
  error       text
);
create index if not exists research_jobs_target on mine.research_jobs (target, chain, created_at desc);
create index if not exists research_jobs_queue on mine.research_jobs (status, created_at);
create index if not exists research_jobs_partner on mine.research_jobs (partner, created_at);

alter table mine.research_jobs enable row level security;
