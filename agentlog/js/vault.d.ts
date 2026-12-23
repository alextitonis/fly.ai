export declare const CHAIN_ID: 4663;
export declare const RPC: string;
export declare const VAULT: string;
export declare const TOKENS: { FLYAI: string; ETH: string; USDG: string; NVDA: string };
export declare const LEN: 67;
export declare const DEFAULT_DEADLINE_SECONDS: number;

export type Hex = string;
export interface Tx { to: string; data: Hex; value: bigint }
export interface VaultOpts { chainId?: number; vault?: string }
export interface Account { key: Hex; index: bigint; recoveryAt: number; recoveryKey: Hex }
export interface Prepared { kind: "withdraw" | "cancelRecovery"; owner: string; index: bigint; key: Hex; digest: Hex; deadline: bigint; nextKey: Hex; tx: Tx }

export declare function normalize(phrase: string): string;
export declare function newPhrase(): string;
export declare function phraseValid(phrase: string): boolean;
export declare function seedOf(phrase: string): Uint8Array;
export declare function digits(digest: Hex): number[];
export declare function keyContext(owner: string, index: bigint | number, opts?: VaultOpts): Hex;
export declare function keyHash(seed: Uint8Array, index: bigint | number, ctx: Hex): Hex;
export declare function sign(seed: Uint8Array, index: bigint | number, ctx: Hex, digest: Hex): Hex[];
export declare function verifyKeyHash(ctx: Hex, digest: Hex, sig: Hex[]): Hex;
export declare function phraseKey(phrase: string, owner: string, index: bigint | number, opts?: VaultOpts): Hex;
export declare function withdrawDigest(a: { owner: string; index: bigint | number; key: Hex; tokens: string[]; amounts: (bigint | string | number)[]; to: string; deadline: bigint | number | string; nextKey: Hex } & VaultOpts): Hex;
export declare function cancelDigest(a: { owner: string; index: bigint | number; key: Hex; deadline: bigint | number | string; nextKey: Hex } & VaultOpts): Hex;

export declare function setupTx(phrase: string, owner: string, opts?: VaultOpts): Tx;
export declare function approveTx(token: string, amount: bigint, opts?: { vault?: string }): Tx;
export declare function depositTx(token: string, amount: bigint, opts?: { vault?: string }): Tx;
export declare function depositEthTx(amount: bigint, opts?: { vault?: string }): Tx;
export declare function withdrawTx(a: { tokens: string[]; amounts: bigint[]; to: string; deadline: bigint; sig: Hex[]; nextKey: Hex }, opts?: { vault?: string }): Tx;
export declare function startRecoveryTx(key: Hex, opts?: { vault?: string }): Tx;
export declare function finishRecoveryTx(opts?: { vault?: string }): Tx;
export declare function cancelRecoveryTx(a: { owner: string; deadline: bigint; sig: Hex[]; nextKey: Hex }, opts?: { vault?: string }): Tx;

export declare class Vault {
  constructor(opts?: { rpc?: string; vault?: string; chainId?: number });
  account(owner: string): Promise<Account>;
  balances(owner: string, tokens?: string[]): Promise<Record<string, bigint>>;
  minFlyaiForOthers(): Promise<bigint>;
  remoteWithdrawDigest(a: { owner: string; tokens: string[]; amounts: bigint[]; to: string; deadline: bigint; nextKey: Hex }): Promise<Hex>;
  remoteCancelDigest(a: { owner: string; deadline: bigint; nextKey: Hex }): Promise<Hex>;
  /** Signs with the vault's current ONE-TIME key: keep the result and resend it; never prepare another for the same index. */
  prepareWithdraw(a: { phrase: string; owner: string; tokens: string[]; amounts: (bigint | number | string)[]; to?: string; deadline?: bigint | number }): Promise<Prepared>;
  prepareCancelRecovery(a: { phrase: string; owner: string; deadline?: bigint | number }): Promise<Prepared>;
  prepareRecovery(a: { newPhrase: string; owner: string }): Promise<{ kind: "startRecovery"; owner: string; index: bigint; key: Hex; tx: Tx }>;
  phraseMatches(phrase: string, owner: string): Promise<boolean>;
  /** The chain's latest block time (seconds). */
  now(): Promise<bigint>;
}
