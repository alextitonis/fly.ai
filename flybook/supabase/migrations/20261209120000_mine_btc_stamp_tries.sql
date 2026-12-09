-- Retry backoff for Bitcoin stamps that fail to be made (2026-12-09, mine/src/btcstamps.ts stampNew): a root the
-- calendars keep refusing has no btc_stamps row yet, so without this it was re-picked as one of the four oldest
-- unstamped roots every tick and a healthy newer root behind four such failures was never reached. stampNew
-- records the failed attempt here and skips the root for an hour, the same cadence as btc_stamps.tried_at.
-- No semicolons inside comments: the test loader splits this file on them.

create table if not exists mine.btc_stamp_tries (
  kind     text not null check (kind in ('logs', 'validated')),
  day      int not null,
  tried_at timestamptz not null,
  primary key (kind, day)
);
