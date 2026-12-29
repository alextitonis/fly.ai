/**
 * The miner page: shows this machine and runs web/mine-core.ts's Miner on the GPU or CPU threads.
 * The miner token lives in localStorage; losing it just means registering again.
 */
import { t } from "./i18n.ts";
import { API, BUILD, CONNECTOME } from "./config.ts";
import { $, compact, num } from "./format.ts";
import { api, ApiError, Miner, probeGpu, setMinerText, validatorKey } from "./mine-core.ts";
import { errorText, isPhone, mined, mountAccount, onAccount, requireWallet, sessionHeaders, sessionLost, signedIn, transact } from "./account.ts";
import { shortAddress } from "./wallet.ts";


const TOKEN_KEY = "flymine.token";
const LABEL_KEY = "flymine.label";
const ENGINE_KEY = "flymine.engine";
const store = {
  get(k: string): string | null {
    try { return localStorage.getItem(k); } catch { return null; }
  },
  set(k: string, v: string | null): void {
    try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* private window */ }
  },
};

const cores = Math.max(1, navigator.hardwareConcurrency || 2);
const memoryGb: number | undefined = (navigator as Navigator & { deviceMemory?: number }).deviceMemory;

setMinerText(t);

// ---- mining ------------------------------------------------------------------------------------------
let lanes: { bar: HTMLElement; text: HTMLElement }[] = [];

const miner = new Miner({
  server: API,
  connectome: CONNECTOME,
  getToken: () => store.get(TOKEN_KEY),
  setToken: (t) => store.set(TOKEN_KEY, t),
  label: () => $<HTMLInputElement>("label").value.trim(),
  status: (text) => { $("status").textContent = text; },
  lanes: (names) => {
    const rows = names.map((name) => {
      const row = document.createElement("div");
      row.className = "lane";
      row.innerHTML = `<span class="name"></span><div class="bar"><div></div></div><span class="text">${t("compute.index.laneStarting")}</span>`;
      (row.querySelector(".name") as HTMLElement).textContent = name;
      return row;
    });
    $("slots").replaceChildren(...rows);
    lanes = rows.map((row) => ({ bar: row.querySelector(".bar > div") as HTMLElement, text: row.querySelector(".text") as HTMLElement }));
  },
  lane: (i, text, progress) => {
    const lane = lanes[i];
    if (!lane) return;
    if (text) lane.text.textContent = text;
    if (progress !== undefined) lane.bar.style.width = `${100 * progress}%`;
  },
  job: (text) => { $("job").textContent = text; },
  session: (s) => {
    $("session").textContent = t("compute.index.sessionLine", { count: s.jobs, units: s.units.toFixed(1), rate: s.unitsPerMinute.toFixed(1) });
  },
});

async function toggle(): Promise<void> {
  const button = $<HTMLButtonElement>("toggle");
  if (miner.running) {
    miner.stop();
    void keepAwake(false);
    button.textContent = t("compute.index.startMining");
    return;
  }
  const select = $<HTMLSelectElement>("engine");
  const engine = select.value as "gpu" | "cpu";
  store.set(LABEL_KEY, $<HTMLInputElement>("label").value.trim());
  // CPU as the only option isn't a choice: Chrome can drop WebGPU until it restarts, and GPU should come back after
  if (select.options.length > 1) store.set(ENGINE_KEY, engine);
  button.textContent = t("compute.index.stop");
  refresh();
  void keepAwake(true);
  await miner.start({
    engine, batch: Number($<HTMLSelectElement>("batch").value), threads: Number($<HTMLSelectElement>("threads").value),
    programs: $<HTMLInputElement>("programs").checked,
  });
  if (!miner.running) {
    button.textContent = t("compute.index.startMining");
    void keepAwake(false);
  }
}

// ---- phones ------------------------------------------------------------------------------------------
// A phone pauses a tab that's in the background or behind a locked screen, and mining pauses with it. While
// mining, the screen is kept on (Screen Wake Lock); the browser drops the lock when the tab is hidden, so
// it's taken again on return. Jobs held while paused go back out on their own (JOB_TTL on the server).
let wakeLock: WakeLockSentinel | null = null;
async function keepAwake(on: boolean): Promise<void> {
  if (!on) {
    await wakeLock?.release().catch(() => {});
    wakeLock = null;
    return;
  }
  if (wakeLock && !wakeLock.released) return;
  try {
    wakeLock = await navigator.wakeLock?.request("screen") ?? null;
  } catch { /* refused (battery saver, or not on screen right now) */ }
}
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && miner.running) void keepAwake(true);
});

// ---- numbers -----------------------------------------------------------------------------------------
const STANDING: Record<string, string> = {
  ok: t("compute.index.standing.ok"),
  unchecked: t("compute.index.standing.unchecked"),
  zeroed: t("compute.index.standing.zeroed"),
  "no jobs yet": t("compute.index.standing.none"),
};

async function refresh(): Promise<void> {
  try {
    const s = await api(API, "/api/stats", null);
    $("fleet").textContent = t("compute.index.fleet", { online: s.miners_online, jobs: s.jobs_today, done: s.tasks_done, tasks: s.tasks });
  } catch { /* server away; keep the old numbers */ }
  const token = store.get(TOKEN_KEY);
  if (!token) return;
  try {
    const me = await api(API, "/api/me", token);
    meLoaded = true;
    const held = me.stake?.holding ?? (me.stake?.tier ? { tier: me.stake.tier, multiplier: me.stake.multiplier } : null);
    tierNote = held ? `${held.tier} ${held.multiplier}×` : me.stake ? "1×" : "";
    // FlightPass: x1.25 on a day the wallet held a pass from the day's first check to its last (the user 2026-09-28)
    const fp = me.flightpass as { boost: number; today: boolean; holding: boolean } | null;
    $("fp-row").hidden = !fp;
    if (fp) {
      $("flightpass").innerHTML = fp.today
        ? t("compute.index.fpToday", { x: fp.boost })
        : fp.holding
          ? t("compute.index.fpTomorrow", { x: fp.boost })
          : t("compute.index.fpNone", { x: fp.boost, href: "/traderflies/pass" });
      if (fp.today) tierNote = `${tierNote ? `${tierNote} · ` : ""}FlightPass ${fp.boost}×`;
    }
    // two browsers can both be called "qq": the id tells them apart, and only linked ones are paid
    $("miner-id").textContent = `${me.label || t("compute.index.unnamed")} · ${String(me.miner).slice(0, 8)}`;
    showWallet(me.wallet);
    // signed in on this site and the miner has no wallet yet: it takes the signed-in one, no questions
    if (!me.wallet && signedIn()) void linkMiner();
    $("stake").textContent = me.stake
      ? stakeLine(me.stake)
      : me.wallet ? t("compute.index.stakingNotLive") : t("compute.index.linkWalletFirst");
    const days = t("compute.index.endsIn", { count: me.month_days_left });
    $("month").textContent = me.wallet
      ? [
        t("compute.index.monthPoints", { points: me.month_points.toFixed(1), share: (me.month_share * 100).toFixed(2) }),
        me.month_rank ? t("compute.index.rankOf", { rank: me.month_rank, wallets: me.month_wallets }) : null,
        days,
      ].filter(Boolean).join(" · ")
      : t("compute.index.monthUnlinked", { points: me.month_points.toFixed(1), days });
    // what those points are worth at today's pool: an estimate that moves as everyone mines
    const pool = me.month_announced_pool;
    $("share-estimate").textContent = pool === null
      ? t("compute.index.poolNotAnnounced")
      : [
        t("compute.index.estimate", { amount: compact(Math.round(me.month_estimate)) }),
        t("compute.index.estimateShare", { share: (me.month_estimate_share * 100).toFixed(2), pool: compact(Number(pool)) }),
        Number(me.month_program_pay) > 0 ? t("compute.index.inclBuyers", { amount: compact(Math.round(Number(me.month_program_pay))) }) : null,
        me.wallet ? null : t("compute.index.ifYouLink"),
      ].filter(Boolean).join(" · ");
    $("today-jobs").textContent = String(me.jobs);
    $("today-checked").textContent = String(me.checked);
    $("today-units").textContent = me.credited.toFixed(1);
    $("today-share").textContent = `${(me.share * 100).toFixed(1)}%`;
    $("today-standing").textContent = STANDING[me.standing] ?? me.standing;
    $("today-standing").dataset.standing = me.standing;
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) store.set(TOKEN_KEY, null);
  }
}

/**
 * The stake row. It used to lead with the tier that counts TODAY, so a wallet that had just staked read
 * "Holder · 1× points today" and looked like the stake had not registered (reported by a staker 2026-09-20).
 * Lead with the tier the stake they hold has earned, and say plainly when it starts counting.
 */
function stakeLine(s: {
  staked: string; tier: string | null; multiplier: number;
  tomorrow: { tier: string; multiplier: number } | null;
  holding?: { tier: string; multiplier: number } | null;
}): string {
  const amount = Number(s.staked);
  if (!amount) return t("compute.index.notStaking");
  const held = s.holding ? `${s.holding.tier} ${s.holding.multiplier}×` : s.tier ?? t("compute.index.noTier");
  return s.tomorrow
    ? t("compute.index.stakeTomorrow", { amount: compact(amount), held, multiplier: s.multiplier })
    : t("compute.index.stakeNow", { amount: compact(amount), held, multiplier: s.multiplier });
}

// ---- wallet ------------------------------------------------------------------------------------------
let linked: string | null = null;
let meLoaded = false;
/**
 * The tier this miner's points count at, shown next to the wallet: a staker whose miner sat unlinked read the
 * "+1%" programs chip as their stake multiplier, with the real tier far down the page (2026-09-21).
 */
let tierNote = "";
function showWallet(wallet: string | null): void {
  linked = wallet;
  const me = signedIn();
  $("wallet").textContent = wallet
    ? `${shortAddress(wallet)} ✓${tierNote ? ` · ${tierNote}` : ""}`
    : t("compute.index.walletUnlinked");
  $("wallet").title = wallet ?? "";
  // the button offers what would change: sign in, or move this miner to the signed-in wallet
  $("connect-wallet").hidden = !!wallet && wallet === me;
  $("connect-wallet").textContent = !me ? t("compute.index.signIn") : wallet ? t("compute.index.useWallet", { wallet: shortAddress(me) }) : t("compute.index.link");
}

/** Link this browser's miner to the signed-in wallet (signing in first if needed). */
async function linkMiner(): Promise<void> {
  const button = $<HTMLButtonElement>("connect-wallet");
  button.disabled = true;
  try {
    if (!(await requireWallet())) return;
    let token = store.get(TOKEN_KEY);
    if (!token) {
      token = (await api(API, "/api/register", null, { label: $<HTMLInputElement>("label").value.trim() })).token as string;
      store.set(TOKEN_KEY, token);
    }
    $("wallet").textContent = t("compute.index.linking");
    const { wallet } = await api(API, "/api/session/link", token, {}, sessionHeaders());
    showWallet(wallet);
    refresh();
  } catch (err) {
    if (sessionLost(err)) showWallet(linked);
    else $("wallet").textContent = err instanceof Error ? err.message : String(err);
  } finally {
    button.disabled = false;
  }
}

// ---- boot --------------------------------------------------------------------------------------------
function showEngine(): void {
  const gpu = $<HTMLSelectElement>("engine").value === "gpu";
  $("batch-field").hidden = !gpu;
  $("threads-field").hidden = gpu;
  // Chrome on Windows ignores WebGPU's powerPreference and runs on the GPU its graphics process started on
  $("gpu-hint").hidden = !(gpu && /Windows/.test(navigator.userAgent));
  $("runs-on").textContent = gpu
    ? t("compute.index.runsOnGpu")
    : t("compute.index.runsOnCpu");
}

const threads = $<HTMLSelectElement>("threads");
const phone = isPhone();
// each thread holds its own ~350 MB copy: a phone's browser tab is killed well before its RAM is full
const maxThreads = Math.min(phone ? 2 : 4, Math.max(1, cores - 1), memoryGb ? Math.max(1, Math.floor(memoryGb / (phone ? 3 : 1))) : 4);
for (let i = 1; i <= maxThreads; i++) threads.add(new Option(String(i), String(i), i === 1, i === 1));
$<HTMLInputElement>("label").value = store.get(LABEL_KEY) ?? "";
$("phone-hint").hidden = !phone;
// a phone GPU runs a batch far slower than a desktop one; a smaller batch reports back sooner
if (phone) $<HTMLSelectElement>("batch").value = "8";
$("cpu").textContent = t("compute.index.cpuThreads", { count: cores }) + (memoryGb ? t("compute.index.cpuMemory", { gb: memoryGb }) : "");
const gpuProbed = probeGpu().then((probe) => {
  $("gpu").textContent = probe.usable ? `${probe.name} (WebGPU)` : t("compute.index.gpuCant", { reason: probe.reason ?? "" });
  const engine = $<HTMLSelectElement>("engine");
  if (probe.usable) engine.add(new Option("GPU", "gpu"), 0);
  // Start pressed before this answered: the select keeps saying what's actually running
  if (!miner.running) engine.value = probe.usable && store.get(ENGINE_KEY) !== "cpu" ? "gpu" : "cpu";
  showEngine();
});
$("engine").addEventListener("change", showEngine);
$("toggle").addEventListener("click", () => { void toggle(); });
$("connect-wallet").addEventListener("click", () => { void linkMiner(); });
mountAccount();
onAccount((wallet) => {
  showWallet(linked);
  // signing in with a miner here whose wallet isn't linked yet links it (refresh does the same once /api/me is in)
  if (wallet && meLoaded && !linked && store.get(TOKEN_KEY)) void linkMiner();
});
const COIN_NAMES: Record<string, string> = { KAS: "Kaspa", BTC: "Bitcoin" };
const LANES: Record<string, string> = { kaspa: "GPU", yespower: "CPU" };

/** Each pool's public page for our payout address, so anyone can check the numbers. */
function poolPage(c: { pool: string; address: string }): string | null {
  if (c.pool.endsWith("zpool.ca")) return `https://zpool.ca/wallet/${c.address}`;
  if (c.pool.endsWith("herominers.com")) return `https://${c.pool}/#/dashboard?addr=${c.address}`;
  return null;
}

/** The project's own mining: jobs done by the fleet and what the pools say they owe us. */
async function refreshMining(): Promise<void> {
  let m: any;
  try {
    m = await api(API, "/api/mining", null);
  } catch {
    return; // server away; keep what's shown
  }
  if (!m.coins?.length) return;
  $("mining-card").hidden = false;
  $("mining-rows").replaceChildren(...m.coins.map((c: any) => {
    const row = document.createElement("div");
    row.className = "row";
    const k = document.createElement("span");
    k.className = "k";
    k.textContent = `${COIN_NAMES[c.coin] ?? c.coin} · ${c.algo} (${LANES[c.name] ?? c.name})`;
    const v = document.createElement("span");
    v.className = "v";
    const digits = c.coin === "BTC" ? 8 : 2;
    v.textContent = [
      c.earned === null ? t("compute.index.poolUnavailable") : `${c.earned.toFixed(digits)} ${c.coin}`,
      c.usd === null || c.usd === undefined ? null : `≈ $${c.usd.toFixed(2)}`,
      t("compute.index.coinJobs", { count: num(Number(c.jobs_settled)) }),
      c.live ? null : t("compute.index.paused"),
    ].filter(Boolean).join(" · ");
    if (c.pending) v.title = t("compute.index.pendingPaid", { pending: c.pending.toFixed(digits), coin: c.coin, paid: Number(c.paid ?? 0).toFixed(digits) });
    row.append(k, v);
    return row;
  }));
  $("mining-links").replaceChildren(...m.coins.flatMap((c: any, i: number) => {
    const url = poolPage(c);
    const a = document.createElement("a");
    a.target = "_blank";
    a.rel = "noopener";
    a.textContent = c.pool.split(".").slice(-2).join(".");
    if (url) a.href = url;
    return i ? [document.createTextNode(" · "), a] : [a];
  }));
}

// 2026-10-03 (the user: "don't overdo 5 or 15 second polls, especially on pages like mining that stay open"): once a
// 2 minutes (user: "2 minutes when active is fine"), never while the tab is in the background, and once on coming back to it
refresh();
void refreshMining();
setInterval(() => { if (!document.hidden) refresh(); }, 120_000);
setInterval(() => { if (!document.hidden) void refreshMining(); }, 120_000);

// ---- new builds --------------------------------------------------------------------------------------------
// 2026-10-17: a mining page left open runs the code it loaded, so new job kinds (the luck checks, "replayb") only
// reached miners who happened to reload. While mining, the page looks at /compute/version.json every 15 minutes; when
// the site has a newer build it stops, reloads and starts again with the same engine, batch, threads and programs.
const RESUME_KEY = "flymine.resume";
async function checkBuild(): Promise<void> {
  if (!BUILD || !miner.running) return;
  try {
    const v = await (await fetch(new URL("../../version.json", import.meta.url), { cache: "no-store" })).json();
    if (!v?.build || v.build === BUILD) return;
    sessionStorage.setItem(RESUME_KEY, JSON.stringify({
      engine: $<HTMLSelectElement>("engine").value, batch: $<HTMLSelectElement>("batch").value,
      threads: $<HTMLSelectElement>("threads").value, programs: $<HTMLInputElement>("programs").checked,
    }));
    miner.stop();
    location.reload();
  } catch { /* offline, or no version file: try again later */ }
}
setInterval(() => { void checkBuild(); }, 15 * 60_000);
// after the GPU check: until then the engine list holds only CPU, so a GPU miner would come back on CPU and stay there
void gpuProbed.then(() => {
  let raw: string | null = null;
  try {
    raw = sessionStorage.getItem(RESUME_KEY);
    sessionStorage.removeItem(RESUME_KEY);
  } catch { /* storage blocked */ }
  if (!raw) return;
  try {
    const r = JSON.parse(raw);
    for (const id of ["engine", "batch", "threads"] as const) {
      const el = $<HTMLSelectElement>(id);
      if ([...el.options].some((o) => o.value === String(r[id]))) el.value = String(r[id]);
    }
    $<HTMLInputElement>("programs").checked = !!r.programs;
    showEngine();
    void toggle();                                       // the page reloaded itself while mining: carry on
  } catch { /* a bad saved value: leave it stopped */ }
});
document.addEventListener("visibilitychange", () => { if (!document.hidden) { refresh(); void refreshMining(); } });

// ---- Fly Validators (src/validators.ts): the fleet's numbers and this browser's signing key -------------------------
const RH_RPC = "https://rpc.mainnet.chain.robinhood.com";
const SEL = { register: "0x4420e486", isValidator: "0xfacd743b", walletOf: "0x1982640c", approved: "0xd8b964e6" };   // FlyLogRootsV2
const addrWord = (a: string) => a.replace(/^0x/, "").toLowerCase().padStart(64, "0");
async function rhCall(to: string, data: string): Promise<string> {
  const r = await fetch(RH_RPC, { method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_call", params: [{ to, data }, "latest"] }) }).then((x) => x.json());
  if (typeof r?.result !== "string")
    throw Object.assign(new Error("RPC error"), { revert: r?.error?.code === 3 || /revert/i.test(r?.error?.message ?? "") });
  return r.result;
}
let vContract: string | null = null;
/** From the anchor contract's third version a new validator's key counts only once its wallet is approved. False only when
 *  the contract says so: before that version the call reverts (null), and nobody is told to wait for an approval. A read
 *  that merely fails is not a revert -- it throws, like the walletOf/isValidator reads beside it, instead of reading as
 *  "approved" (the server's approvedCount draws the same line). */
async function approvedWallet(wallet: string): Promise<boolean | null> {
  try { return BigInt(await rhCall(vContract!, SEL.approved + addrWord(wallet))) === 1n; }
  catch (err) { if ((err as { revert?: boolean })?.revert) return null; throw err; }
}
// ?key=0x... (from Fly Pet's settings, 2026-12-08): register THAT key, the pet's miner's signing key, from this browser's
// wallet. The pet can't send a wallet transaction itself; its key never leaves the pet, only its address comes here.
const linkedKey = (() => {
  const k = new URLSearchParams(location.search).get("key")?.toLowerCase() ?? "";
  return /^0x[0-9a-f]{40}$/.test(k) ? k : null;
})();
async function signingKey(): Promise<{ address: string } | null> {
  return linkedKey ? { address: linkedKey } : validatorKey();
}
async function refreshValidator(): Promise<void> {
  const st = await api(API, "/api/validate/stats", null).catch(() => null);
  if (!st) return;
  $("validator-card").hidden = false;
  $("v-tasks").textContent = t("compute.index.logsCheckedValue", { valid: num(st.tasks.valid), invalid: num(st.tasks.invalid), open: num(st.tasks.open) });
  $("v-count").textContent = num(st.last_24h.validators_24h);
  // only registered keys sign the day's root ("1 of 3 needed" until the quorum is there), and of them only the approved ones
  // once the contract asks for approval (approved_signers is null before)
  const signers = st.anchor?.approved_signers ?? st.anchor?.registered_signers;
  if (signers != null) $("v-signers").textContent = t("compute.index.registeredSignersValue",
    { n: num(signers), q: num(st.anchor.quorum ?? 3) });
  $("v-day").textContent = st.last_validated_day ?? "—";
  vContract = st.anchor?.contract ?? null;
  vRewards = st.rewards ?? null;
  // what a validator earns (2026-12-08): shown so registering isn't an invisible extra
  if (vRewards) $("v-rewards").textContent = t("compute.index.validatorRewards", { check: num(vRewards.check_points), sign: num(vRewards.sign_points), xp: num(vRewards.register_xp) });
  const key = await signingKey();
  if (!key) return;
  $("v-row").hidden = false;   // next to Start mining (the user, 12-08: registering was too far down the page)
  if (linkedKey && !$("v-note").dataset.linked) {
    $("v-note").dataset.linked = "1";
    $("v-note").textContent = t("compute.index.petKey");
    $("v-row").scrollIntoView({ block: "center" });
  }
  $("v-key").textContent = shortAddress(key.address);
  if (!vContract) return;
  // registered (walletOf) and counting (isValidator) are two things: an unapproved key is registered but doesn't sign yet
  const word = `0x${(await rhCall(vContract, SEL.walletOf + addrWord(key.address))).slice(-40)}`;
  const owner = BigInt(word) === 0n ? null : word;
  const counts = !!owner && BigInt(await rhCall(vContract, SEL.isValidator + addrWord(key.address))) === 1n;
  const waiting = !!owner && !counts && (await approvedWallet(owner)) === false;
  const me = signedIn();
  $("v-key").textContent = owner
    ? t(waiting ? "compute.index.keyWaiting" : "compute.index.keyRegistered", { key: shortAddress(key.address), wallet: shortAddress(owner) })
    : t("compute.index.keyNotRegistered", { key: shortAddress(key.address) });
  $("v-register").hidden = !!owner && !!me && owner.toLowerCase() === me.toLowerCase();
  // said before the wallet pays for registering too, signed in or not (the zero address is never approved): also when
  // this browser's key is registered to another wallet, since registering it to mine is still a paid transaction
  const mine = !!owner && !!me && owner.toLowerCase() === me.toLowerCase();
  const needs = !waiting && !mine && (!owner || !!me) && (await approvedWallet(me ?? "0x0")) === false;
  $("v-approval").textContent = waiting ? t("compute.index.keyWaitingNote")
    : needs ? t("compute.index.approvalNeeded", { xp: num(vRewards?.register_xp ?? 0) }) : "";
  $("v-approval").hidden = !waiting && !needs;
  // registered to this wallet and counting: claim the one-time XP (the server checks the chain; asking again gives nothing)
  if (owner && counts && me && owner.toLowerCase() === me.toLowerCase() && store.get(TOKEN_KEY) && !xpClaimed) {
    xpClaimed = true;
    const r = await api(API, "/api/validate/registered", store.get(TOKEN_KEY), { key: key.address }).catch(() => null);
    if (r?.xp > 0) $("v-note").textContent = t("compute.index.registerXpDone", { xp: num(r.xp) });
  }
}
let vRewards: { check_points: number; sign_points: number; register_xp: number; free_gas_wei: string | null; free_gas_min_correct: number | null } | null = null;
let xpClaimed = false;
// Registering needs a little gas on Robinhood Chain (~60k gas). A wallet with less than this asks the server for the
// free gas first, in the same click (the user, 12-08: "why is the free gas a button?"); the server decides who gets it.
const LOW_GAS_WEI = 5_000_000_000_000n;   // 0.000005 ETH, a few times what registering costs today
async function ethBalance(wallet: string): Promise<bigint> {
  const r = await fetch(RH_RPC, { method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_getBalance", params: [wallet, "latest"] }) }).then((x) => x.json());
  return BigInt(typeof r?.result === "string" ? r.result : "0x0");
}
/** Free gas when the wallet is short: true when it has enough to register (now or after the gas arrived). */
async function gasToRegister(wallet: string): Promise<boolean> {
  const before = await ethBalance(wallet).catch(() => 0n);
  if (before >= LOW_GAS_WEI || !vRewards?.free_gas_wei || !store.get(TOKEN_KEY)) return before > 0n;
  $("v-note").textContent = t("compute.index.gettingGas");
  try {
    await api(API, "/api/validate/gas", store.get(TOKEN_KEY), {});
  } catch (err) {
    // not given (too few right checks yet, the day's grants used up...): go on if the wallet has some gas of its own
    $("v-note").textContent = t("compute.index.noFreeGas", { why: errorText(err) });
    return before > 0n;
  }
  for (let i = 0; i < 30; i++) {     // the server waits for its own transaction; the RPC may lag a few seconds behind
    if ((await ethBalance(wallet).catch(() => 0n)) >= LOW_GAS_WEI) return true;
    await new Promise((r) => setTimeout(r, 2000));
  }
  return (await ethBalance(wallet).catch(() => 0n)) > 0n;
}
$("v-register").addEventListener("click", async () => {
  const btn = $<HTMLButtonElement>("v-register");
  try {
    const key = await signingKey();
    const wallet = vContract && key ? await requireWallet() : null;
    if (!vContract || !key || !wallet) return;
    btn.disabled = true;
    if (!(await gasToRegister(wallet))) return;   // the note says why
    const hash = await transact(vContract, SEL.register + addrWord(key.address), (text) => { $("v-note").textContent = text; });
    await mined(hash);
    // "this browser now signs" is only true for an approved wallet; for the others (and when the approval read
    // fails, so it isn't known) v-approval says what happens next -- the registration itself already landed
    const approved = await approvedWallet(wallet).catch(() => undefined);
    $("v-note").textContent = approved === false || approved === undefined ? "" : t("compute.index.keyRegisteredDone");
    await refreshValidator().catch(() => {});
  } catch (err) {
    $("v-note").textContent = errorText(err);
  } finally {
    btn.disabled = false;
  }
});
onAccount(() => { void refreshValidator().catch(() => {}); });
void refreshValidator().catch(() => {});
setInterval(() => { void refreshValidator().catch(() => {}); }, 5 * 60_000);

