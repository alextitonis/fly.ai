-- Fly Validators (2026-12-06): who posted an outside agent's bond. An agent's ERC-8004 identity is a token and can change
-- hands, so the bond goes back to the wallet that posted it (on request, or by itself when the agent changes owner),
-- never to the next owner. Null for a bond posted before this column (its poster is the owner on record).
-- No semicolons inside comments: the test loader splits this file on them.

alter table mine.outside_agents add column if not exists bond_owner text;
