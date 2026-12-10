-- ERC-8547 (2026-12-10): looks at a few flies' ERC-8004 records too (mine FLY_CHECKS), so agent_wallet_obs.agent_id is
-- any ERC-8004 agent id, not only a registered outside agent's
alter table mine.agent_wallet_obs drop constraint if exists agent_wallet_obs_agent_id_fkey;
