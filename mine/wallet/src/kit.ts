/**
 * wagmi for the compute pages, bundled by build.mjs into web/wallet/kit.js (the pages themselves are plain modules
 * with no bundler). Browser wallets are found through EIP-6963, and phones reach a wallet app through WalletConnect
 * when a project id is set. wagmi keeps its connection under the same localStorage key as Flybook, so a wallet
 * connected on one is still connected on the other.
 */
import {
  connect as wagmiConnect, createConfig, disconnect as wagmiDisconnect, getConnectors, http, reconnect,
  sendTransaction, signMessage, signTypedData, switchChain, switchConnection, waitForTransactionReceipt, watchConnection, type Connector,
} from "@wagmi/core";
import { injected, walletConnect } from "@wagmi/connectors";
import { defineChain, type Hex } from "viem";

export interface WalletOption { uid: string; name: string; icon: string | null; kind: "browser" | "walletconnect" }
export interface Connection { address: string; chainId: number | undefined; wallet: string }
/** The server's chain (Robinhood Chain in production, anvil in tests), from /api/orders/config. */
export interface ChainInfo { chain_id: number; chain_name: string; rpc: string; explorer: string;
  /** the chain's own coin when it isn't ETH (Berachain: BERA) */
  native?: { name: string; symbol: string } }

let config: ReturnType<typeof createConfig> | null = null;
/** the main chain ($FLYAI); others (USDC on Base) are passed by id */
let chain: ReturnType<typeof defineChain>;
let reconnected: Promise<unknown> = Promise.resolve();
const RECONNECT_WAIT_MS = 10_000;

const toChain = (c: ChainInfo) => defineChain({
  id: c.chain_id,
  name: c.chain_name,
  nativeCurrency: { name: c.native?.name ?? "Ether", symbol: c.native?.symbol ?? "ETH", decimals: 18 },
  rpcUrls: { default: { http: [c.rpc] } },
  blockExplorers: { default: { name: "Explorer", url: c.explorer } },
});

/** Once per page; resolves once a wallet connected earlier is back. Without a WalletConnect project id only wallets inside this browser are offered. */
export async function setup(opts: { chain: ChainInfo; others?: ChainInfo[]; walletConnectProjectId?: string; url: string; icon: string }): Promise<void> {
  if (config) return;
  chain = toChain(opts.chain);
  const others = (opts.others ?? []).filter((c) => c.chain_id !== opts.chain.chain_id).map(toChain);
  const connectors = [injected()];
  if (opts.walletConnectProjectId) {
    connectors.push(walletConnect({
      projectId: opts.walletConnectProjectId,
      showQrModal: true,
      metadata: { name: "fly.ai compute", description: "Run the fruit-fly connectome, buy compute, stake and claim $FLYAI.", url: opts.url, icons: [opts.icon] },
    }) as unknown as ReturnType<typeof injected>);
  }
  config = createConfig({
    chains: [chain, ...others],
    connectors,
    transports: Object.fromEntries([chain, ...others].map((c) => [c.id, http(undefined, { timeout: 15_000, retryCount: 1 })])),
  });
  // reconnect asks each wallet in turn and waits for its answer, and a broken extension never answers (two wallet
  // extensions wrapping each other's window.ethereum recurse forever). Don't let that hold up the page.
  reconnected = reconnect(config).catch(() => {});
  await Promise.race([reconnected, new Promise((r) => setTimeout(r, 2500))]);
}

const cfg = () => {
  if (!config) throw new Error("wallet kit used before setup()");
  return config;
};

/** Wallets to offer: each one the browser announced, else the generic injected one, then WalletConnect. */
export function wallets(): WalletOption[] {
  const all = getConnectors(cfg());
  const announced = all.filter((c) => c.type === "injected" && c.id !== "injected");
  const browser = announced.length ? announced : all.filter((c) => c.id === "injected" && hasInjected());
  return [
    ...browser.map((c) => ({ uid: c.uid, name: c.id === "injected" ? "Browser wallet" : c.name, icon: c.icon ?? null, kind: "browser" as const })),
    ...all.filter((c) => c.type === "walletConnect").map((c) => ({ uid: c.uid, name: "WalletConnect", icon: null, kind: "walletconnect" as const })),
  ];
}

const hasInjected = () => typeof window !== "undefined" && !!(window as unknown as { ethereum?: unknown }).ethereum;

/**
 * The wallet in use. Read from the connections themselves, not wagmi's status: a wallet extension that never answers
 * leaves the status at "connecting" forever, even while another wallet is connected and working.
 */
export function connection(): Connection | null {
  const { current, connections } = cfg().state;
  const c = current ? connections.get(current) : undefined;
  return c?.accounts[0] ? { address: c.accounts[0], chainId: c.chainId, wallet: c.connector.name } : null;
}

export function onConnection(fn: (c: Connection | null) => void): () => void {
  return watchConnection(cfg(), { onChange: () => fn(connection()) });
}

/** WalletConnect's relay can't be reached from this browser (a blocked network, an extension): no QR code can come. */
export class RelayUnreachable extends Error {
  override name = "RelayUnreachable";
  constructor() { super("can't reach the WalletConnect network"); }
}

const RELAY_WAIT_MS = 10_000;

/**
 * A WalletConnect attempt, given up when its relay never connects: left alone it shows a blank QR code for over a
 * minute, then "Failed to publish custom payload" (issue #38). Once the relay has connected it may drop again (a phone
 * switching to its wallet app), so only the first connection is watched. A provider without a relayer we can read isn't cut.
 */
async function watchRelay(connector: Connector, attempt: Promise<unknown>): Promise<void> {
  const provider = await connector.getProvider().catch(() => null) as {
    signer?: { client?: { core?: { relayer?: { connected?: boolean } } } };
    modal?: { close?: () => void };
  } | null;
  const started = Date.now();
  let timer: ReturnType<typeof setInterval> | undefined;
  const cut = new Promise<never>((_, reject) => {
    timer = setInterval(() => {
      const relayer = provider?.signer?.client?.core?.relayer;
      if (relayer?.connected) return clearInterval(timer);
      if (Date.now() - started < RELAY_WAIT_MS) return;
      clearInterval(timer);
      if (!relayer) return;
      provider?.modal?.close?.();
      reject(new RelayUnreachable());
    }, 250);
  });
  try {
    await Promise.race([attempt, cut]);
  } finally {
    clearInterval(timer);
  }
}

/** Connects the chosen wallet (a no-op when it's already the one connected) and returns the account. */
export async function connect(uid: string): Promise<Connection> {
  const connector = getConnectors(cfg()).find((c: Connector) => c.uid === uid);
  if (!connector) throw new Error("that wallet isn't available any more; reload the page");
  const { current, connections } = cfg().state;
  // already connected (maybe by reconnect): use it; wagmi refuses to connect a connector twice
  if (connections.has(uid)) {
    if (current !== uid) await switchConnection(cfg(), { connector });
  } else {
    const attempt = wagmiConnect(cfg(), { connector, chainId: chain.id });
    await (connector.type === "walletConnect" ? watchRelay(connector, attempt) : attempt);
  }
  const c = connection();
  if (!c) throw new Error("the wallet shared no account");
  return c;
}

export async function disconnect(): Promise<void> {
  if (connection()) await wagmiDisconnect(cfg());
}

export async function sign(message: string): Promise<string> {
  // the server's sign-in message names the main chain (Chain ID), and Phantom refuses one that isn't the wallet's own
  // chain ("Missing or invalid parameters", 2026-10-01). connect() asks for the chain, but wagmi drops a failed switch
  // silently, so switch here, as Flybook does before it signs, and say so when the wallet won't
  await liveWallet();          // first, so "your wallet isn't answering" isn't reworded as a chain switch below
  try {
    await onChain(chain.id);
  } catch (err) {
    if ((err as { code?: number }).code === 4001) throw err;
    throw new Error(`Switch your wallet to ${chain.name} to sign in.`);
  }
  return signMessage(cfg(), { message });
}

/**
 * Until reconnect has reached a saved wallet, its connection holds only what localStorage kept (no getChainId), and
 * sending throws "connector.getChainId is not a function" (11-01, buyers clicking soon after a page load). Wait for it.
 */
async function liveWallet(): Promise<void> {
  const isLive = () => {
    const { current, connections } = cfg().state;
    const c = current ? connections.get(current) : undefined;
    return !c || typeof c.connector.getChainId === "function";
  };
  if (!isLive()) {
    await Promise.race([reconnected, new Promise((r) => setTimeout(r, RECONNECT_WAIT_MS))]);
    if (!isLive()) throw new Error("Your wallet hasn't reconnected yet. Unlock it, reload the page and try again.");
  }
  await answering();
}

/**
 * Is the wallet itself still answering? (2026-12-15, the user: the wallet window "just didn't pop up ... as always i have
 * to disconnect my wallet and reconnect it, and then it works" - a browser extension, on sign-in too.) wagmi can keep a
 * connection whose provider no longer reaches the extension (its background worker went to sleep, or it swapped its
 * provider object), so a request goes nowhere. Before each signature or transaction: ask for the accounts (no window)
 * with a short limit; no answer or another account: drop the connection and connect the same, already-approved wallet
 * again (what the holder did by hand), then ask once more. Still nothing: a plain message instead of a silent wait.
 */
async function answering(): Promise<void> {
  const ask = async (ms: number): Promise<boolean> => {
    const { current, connections } = cfg().state;
    const c = current ? connections.get(current) : undefined;
    if (!c) return true;                                        // not connected: the caller's own check says so
    try {
      const provider = (await c.connector.getProvider()) as { request?: (a: { method: string }) => Promise<unknown> } | undefined;
      if (!provider?.request) return true;
      const got = await Promise.race([provider.request({ method: "eth_accounts" }),
        new Promise<never>((_, no) => setTimeout(() => no(new Error("no answer")), ms))]);
      const me = c.accounts[0]?.toLowerCase();
      return Array.isArray(got) && got.some((x) => String(x).toLowerCase() === me);
    } catch {
      return false;
    }
  };
  if (await ask(2500)) return;
  const { current, connections } = cfg().state;
  const connector = current ? connections.get(current)?.connector : undefined;
  if (connector) {
    await wagmiDisconnect(cfg(), { connector }).catch(() => {});
    await wagmiConnect(cfg(), { connector, chainId: chain.id as never }).catch(() => {});
    if (await ask(5000)) return;                                // a sleeping extension can take a moment to wake
  }
  throw new Error("Your wallet isn't answering. Click the wallet extension's icon (unlock it if it asks), then try again.");
}

/** The wallet on `chainId` (switching it there, adding the chain if it must). */
async function onChain(chainId: number): Promise<void> {
  await liveWallet();
  if (connection()?.chainId !== chainId) await switchChain(cfg(), { chainId: chainId as never });
}

/** One transaction, on the main chain unless `chainId` says otherwise. */
export async function send(to: string, data: string, chainId = chain.id, value?: string): Promise<string> {
  await onChain(chainId);
  // value: coin sent with the call, in wei as a decimal or 0x string (the token page's swap box paying in ETH)
  return sendTransaction(cfg(), { to: to as Hex, data: data as Hex, chainId: chainId as never, ...(value && BigInt(value) > 0n ? { value: BigInt(value) } : {}) });
}

/** EIP-712 typed data, signed on the chain its domain names (wallets refuse a domain for another chain). */
export async function signTyped(typed: { domain: { name: string; version: string; chainId: number; verifyingContract: string }; types: Record<string, { name: string; type: string }[]>; primaryType: string; message: Record<string, unknown> }): Promise<string> {
  await onChain(typed.domain.chainId);
  return signTypedData(cfg(), typed as never);
}

/** Resolves when the transaction is mined; throws if it reverted. */
export async function receipt(hash: string, chainId = chain.id): Promise<void> {
  const r = await waitForTransactionReceipt(cfg(), { hash: hash as Hex, chainId: chainId as never, timeout: 240_000 });
  if (r.status !== "success") throw new Error("the transaction failed on-chain");
}
