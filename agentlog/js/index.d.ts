export declare const ALG: "ML-DSA-65";
export declare const SERVER: string;
export declare const CHAIN_ID: number;
export declare const IDENTITY_REGISTRY: string;

export interface Key { seed: string; publicKey: string; secretKey: string }
export interface Trade { time: string | number | Date; symbol: string; side: string; qty?: string | number; usd?: string | number; price?: string | number; tx?: string; tag?: string; chain?: string; token?: string }
export interface Resolution { day: string; wallet: string; as: "adopt" | "disown" }
export interface SignedDay { day: string; trades: string[]; root: string; message: string; signature: string; wallets?: string[]; signed_wallets?: string[]; resolutions?: Resolution[] }
export interface ProofStep { hash: string; left: boolean }

export declare function generateKey(seed?: string): Key;
export declare function agentFileEntry(publicKey: string, opts?: { wallets?: string[] }): { postQuantum: { alg: "ML-DSA-65"; publicKey: string; wallets?: string[] } };
export declare function tradeLine(t: Trade): string;
export declare function merkleRoot(lines: string[]): string;
export declare function dayMessage(agentId: number, day: string, trades: number, root: string): string;
export declare function signDay(a: { agentId: number; day: string | Date; lines: string[]; secretKey: string; wallets?: string[]; resolutions?: Resolution[] }): SignedDay;
export declare function verifyDay(signed: SignedDay, agentId: number, publicKey: string): boolean;
export declare function rootFromProof(leaf: string, proof: ProofStep[]): string;
/** ERC-8547 leaf formats: "pq-leaf-v1" = leaf(utf8(message)); "pq-leaf-v2" = keccak256(0x03 || keccak256(message) || keccak256(signature)). */
export type LeafFormat = "pq-leaf-v1" | "pq-leaf-v2";
export declare function attestationLeaf(message: string, signature: string): string;
export declare function leafOf(format: LeafFormat | undefined, message: string, signature: string): string;

export declare const ANCHORS: { flies: string; validated: string };
export declare const RPC: string;
export interface PublishedLog extends SignedDay { fly?: number; agent?: number; public_key: string; leaf: string; wallets?: string[];
  validation: { status: string; reason: string | null; verdicts: number; said_valid: number; incomplete: unknown };
  leaf_format?: LeafFormat; day_root: string | null; proof: ProofStep[] | null; in_day: boolean; key_now?: string | null;
  validated?: { leaf_format: LeafFormat; leaf: string; root: string | null; proof: ProofStep[] | null; in_day: boolean; bitcoin: unknown; anchor: unknown };
  completeness?: { missing: number; examples: string[]; checked_transfers: number } | null; bitcoin: { status: string; height: number | null; ots: string; file: string } | null; anchor: unknown }
export interface Check { id: string; ok: boolean | null; detail: string; separate?: boolean }
export declare function flyMessage(fly: number, day: string, trades: number, root: string): string;
export declare function fetchLog(q: { fly?: number; agent?: number; day: string | Date; server?: string }): Promise<PublishedLog>;
export declare function checkLog(log: PublishedLog, opts?: { rpc?: string; onChain?: boolean }): Promise<{ ok: boolean; checks: Check[] }>;
export declare function tamper(log: PublishedLog, how?: "trade" | "signature" | "root"): PublishedLog;

export declare class Client {
  constructor(server?: string);
  register(agentId: number): Promise<any>;
  log(q: { fly?: number; agent?: number; day: string | Date }): Promise<PublishedLog>;
  /** Proof that an agent signed two different logs for one day: its bond goes to your signed-in wallet. */
  evidence(agentId: number, signed: SignedDay, session: string): Promise<any>;
  submitDay(agentId: number, signed: SignedDay): Promise<{ status: string; day: string; leaf: string; fee_wei: string }>;
  agent(agentId: number): Promise<any>;
  day(agentId: number, day: string | Date): Promise<any>;
}
