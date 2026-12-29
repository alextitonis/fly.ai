/**
 * Tests' Postgres: a real one (embedded-postgres, the Postgres binaries from npm) in a temp directory on a local port,
 * with the Supabase migrations that make the `mine` schema, so a spawned server connects to it as it would to
 * Supabase. Not PGlite: its socket server shares one session between connections and crossed their queries (a
 * server and a test querying at once got each other's parameters, 2026-09-29).
 */
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import EmbeddedPostgres from "embedded-postgres";
import { connectPg, type Pg } from "./pg.ts";

const MIGRATIONS = ["20260929180000_mine_money.sql", "20260930200000_mine_arena.sql", "20260930210000_mine_arena_chain.sql", "20260930220000_mine_arena_fee.sql", "20260930230000_mine_arena_shop.sql", "20261002120000_mine_arena_pass.sql", "20261002180000_mine_vaults.sql", "20261003120000_mine_profiles.sql", "20261003140000_mine_bounties.sql", "20261003200000_mine_ruyui_links.sql", "20261004120000_mine_vault_promos.sql", "20261005180000_mine_vault_promo_rounds.sql", "20261012120000_mine_vault_promo_partners.sql", "20261017120000_mine_vault_promo_manual.sql", "20261007120000_mine_partners.sql", "20261015200000_mine_referrals.sql", "20261023120000_mine_gta.sql", "20261024120000_mine_launchpad.sql", "20261030120000_mine_launch_swaps.sql", "20261027120000_mine_scan.sql", "20261022120000_mine_notices.sql", "20261031120000_mine_badges.sql", "20261103120000_mine_x_links.sql", "20261104120000_mine_xp.sql", "20261104130000_mine_tg_links.sql", "20261104140000_mine_xp_rounds.sql", "20261101120000_mine_vault_requests_solana.sql", "20261105120000_mine_vault_requests_perps.sql", "20261105140000_mine_chat_packs.sql", "20261105150000_mine_follow_passes.sql", "20261113120000_follow_partner_nfts.sql", "20261106120000_mine_feedrop.sql", "20261106140000_mine_xp_quests.sql", "20261106160000_mine_vault_requests_transfer.sql", "20261027140000_mine_buyweek_swaplog.sql", "20261107120000_mine_xp_quest_buys.sql", "20261108120000_mine_xp_bug.sql", "20261109120000_mine_xp_refquest.sql", "20261110120000_mine_vault_requests_elysium.sql", "20261114120000_mine_coach_passes.sql", "20261114130000_mine_partner_feed.sql", "20261114140000_mine_xp_partner_days.sql", "20261117120000_mine_activations.sql", "20261118120000_mine_vault_requests_sell_zero.sql", "20261118130000_mine_pet_expeditions.sql", "20261118140000_mine_pet_expeditions2.sql", "20261124120000_mine_box_prizes.sql", "20261205120000_mine_quantum.sql", "20261206120000_mine_validate.sql", "20261206180000_mine_validate_marks.sql", "20261206200000_mine_btc_stamps.sql", "20261206220000_mine_validate_bond_owner.sql", "20261207120000_mine_discord_links.sql", "20261207130000_mine_discord_fly_role.sql", "20261208120000_mine_burn_spends.sql", "20261208150000_mine_signed_wallets.sql", "20261208170000_mine_validator_gas.sql", "20261209120000_mine_resolutions.sql", "20261209150000_mine_qaccount_pending.sql", "20261209180000_mine_agent_wallet_obs.sql", "20261210150000_mine_tx_watch.sql", "20261210180000_mine_obs_flies.sql", "20261210200000_mine_qvault_intents.sql", "20261210220000_mine_follow_copy.sql", "20261214150000_mine_anchor_sent.sql", "20261214180000_mine_research.sql", "20261214120000_mine_vault_requests_nft_sell.sql", "20261218120000_mine_vault_requests_nft_buy_bid.sql", "20261221120000_mine_partner_merges.sql", "20261228120000_mine_agent_keys.sql"]
  .map((name) => new URL(`../../flybook/supabase/migrations/${name}`, import.meta.url));

export async function startPg(port: number): Promise<{ url: string; pg: Pg; stop: () => Promise<void> }> {
  const dir = mkdtempSync(join(tmpdir(), "mine-pg-"));
  const server = new EmbeddedPostgres({ databaseDir: dir, user: "postgres", password: "test", port, persistent: false, onLog: () => {}, onError: (e) => { if (process.env.PG_DEBUG) console.error("pg:", e); } });
  await server.initialise();
  await server.start();
  const url = `postgres://postgres:test@127.0.0.1:${port}/postgres`;
  const pg = connectPg(url, { max: 2 });
  // Supabase has these roles; a plain Postgres doesn't
  await pg.run("create role anon");
  await pg.run("create role authenticated");
  for (const file of MIGRATIONS) for (const statement of splitSql(readFileSync(file, "utf8"))) await pg.run(statement);
  return {
    url, pg,
    stop: async () => {
      await pg.end();
      await server.stop();
      rmSync(dir, { recursive: true, force: true });
    },
  };
}

/** The migration's statements, one at a time: the wrapper sends each as a parameterized query, which takes one only. */
function splitSql(sql: string): string[] {
  return sql.split("\n").filter((l) => !l.trim().startsWith("--")).join("\n").split(";").map((s) => s.trim()).filter(Boolean);
}
