/**
 * Fly Boxes keeper (2026-12-11, the user: "the mine server can do the sends not my pc"): the opening's timed steps run
 * here, signed by the box contract's KEEPER wallet (BOX_KEEPER_KEY; FlyBoxes.setKeeper), not the owner. The keeper may
 * only close minting once the sale is over and commit the draw's seeds; the reveals are anyone's. The lock, the prizes
 * and the money stay with the owner (the team, by hand).
 *
 * Every minute it asks the contract, by simulating each step from the keeper wallet, which one would go through now -
 * reveal, revealRound2, closeMinting, commitReveal, commitRound2, in that order - and sends the first that would. The
 * contract's own checks decide what's due (sale over, locked, opening time, a block ready or expired, new boxes), so
 * nothing runs early or twice. At most one transaction a tick.
 */
import { keccak_256 } from "@noble/hashes/sha3.js";

type Rpc = (method: string, params: unknown[]) => Promise<any>;
export type KeeperSender = { address: string; send(to: string, data: string): Promise<string> };

const sel = (sig: string) => `0x${Buffer.from(keccak_256(new TextEncoder().encode(sig))).toString("hex").slice(0, 8)}`;
/** the steps, in the order they're tried */
export const STEPS = ["reveal()", "revealRound2()", "closeMinting()", "commitReveal()", "commitRound2()"] as const;
/** A commit's pending block (the contract lets a commit be redone until its block's hash exists, so a commit sent every
 * tick kept pushing the reveal away: 12-12 opening). A commit is sent only with none pending or the pending one expired. */
const PENDING: Record<string, string> = { "commitReveal()": "revealBlock()", "commitRound2()": "batchRevealBlock()" };
const HASH_WINDOW = 250n;   // blockhash() reaches back 256 blocks

export function createBoxKeeper(d: { rh: Rpc; boxes: string; sender: KeeperSender; log?: (s: string) => void }) {
  const log = d.log ?? ((s: string) => console.log(`boxkeeper: ${s}`));
  let running = false;

  /** Would this step go through now, sent by the keeper? */
  async function would(step: string): Promise<boolean> {
    try {
      await d.rh("eth_call", [{ from: d.sender.address, to: d.boxes, data: sel(step) }, "latest"]);
      return true;
    } catch {
      return false;
    }
  }

  /** Is a commit still pending (not reached yet, or still revealable)? On an Arbitrum chain block.number is the L1
   * block: the block header's l1BlockNumber. When unsure, it counts as pending (no commit). */
  async function waiting(getter: string): Promise<boolean> {
    try {
      const pending = BigInt(await d.rh("eth_call", [{ to: d.boxes, data: sel(getter) }, "latest"]));
      if (pending === 0n) return false;
      const head = await d.rh("eth_getBlockByNumber", ["latest", false]);
      const now = BigInt(head.l1BlockNumber ?? head.number);
      return now <= pending + HASH_WINDOW;
    } catch {
      return true;
    }
  }

  /** One step if one is due; returns what was sent. */
  async function tick(): Promise<string | null> {
    if (running) return null;
    running = true;
    try {
      for (const step of STEPS) {
        if (!(await would(step))) continue;
        if (PENDING[step] && (await waiting(PENDING[step]))) continue;
        const tx = await d.sender.send(d.boxes, sel(step));
        log(`${step} sent: ${tx}`);
        return step;
      }
      return null;
    } catch (err) {
      log(`failed: ${err instanceof Error ? err.message : String(err)}`);
      return null;
    } finally {
      running = false;
    }
  }

  function start(everyMs = 60_000) {
    const go = () => void tick();
    setTimeout(go, 15_000);
    return setInterval(go, everyMs);
  }

  return { tick, start, would };
}
