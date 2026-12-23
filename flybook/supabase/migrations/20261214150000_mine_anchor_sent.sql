-- Which anchor transaction carried each validator signature (12-14). Null: not sent yet. A signature its own day's
-- anchor didn't carry (a key no longer in force, or one that arrived while the anchor was in flight) is carried by a
-- later day's anchor instead: the contract skips it there, but the block bounds when it was held.
alter table mine.anchor_signatures add column if not exists sent_tx text check (sent_tx is null or sent_tx ~ '^0x[0-9a-f]{64}$');
create index if not exists anchor_signatures_unsent on mine.anchor_signatures (day) where sent_tx is null;
