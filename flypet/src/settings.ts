// The settings window: the fly's name, the wallet link, which flies to follow, alerts.
import { drawCard } from "./card.ts";
import { LANGS, t, type Key, type Lang } from "./i18n.ts";
import { daysTogether, type Fly } from "./mood.ts";
import { applyLang, minerLinkUrl, minerWallet, prefs, setPrefs, walletFeed } from "./store.ts";
import { toggleFly } from "./logic.ts";
import { validatorKey } from "../../mine/web/mine-core.ts";

const native = window.flyNative;
const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;

const nameBox = $<HTMLInputElement>("name"), minUsd = $<HTMLInputElement>("minUsd");
const perch = $<HTMLInputElement>("perch");
const lessMotion = $<HTMLInputElement>("lessMotion");
const bubbles = $<HTMLInputElement>("bubbles"), notifications = $<HTMLInputElement>("notifications"), autostart = $<HTMLInputElement>("autostart");
const connect = $<HTMLButtonElement>("connect"), note = $("connectNote");
const langBox = $<HTMLSelectElement>("lang");
langBox.replaceChildren(...Object.entries(LANGS).map(([code, name]) => new Option(name, code)));

/** all the fixed words, again whenever the language changes */
function fillWords() {
  langBox.value = applyLang();
  document.querySelectorAll<HTMLElement>("[data-t]").forEach((el) => { el.textContent = t(el.dataset.t as Key); });
  note.textContent = t("set.connectNote");
  $("days").textContent = t("set.days", { day: daysTogether(prefs().born, Date.now()) + 1 });
  void fillCard();
  void fillMining();
}
langBox.addEventListener("change", () => {
  setPrefs({ lang: langBox.value as Lang });
  fillWords();
  void fillWallet();
});

function fillBasics() {
  const p = prefs();
  nameBox.value = p.name;
  minUsd.value = String(p.minUsd);
  bubbles.checked = p.bubbles;
  perch.checked = p.perch !== false;
  // the watcher runs on Windows and on Linux (X11); on macOS the row stays hidden, on Linux without X11 (Wayland,
  // or xprop missing) it shows disabled and the help says why
  const plat = window.flyNative?.platform;
  $("perchRow").hidden = !!window.flyNative && plat !== "win32" && plat !== "linux";
  void window.flyNative?.perchAvailable?.().then((ok) => { perch.disabled = ok === false; });   // async check, no blocked preload
  $("perchRow").title = t("set.perchHelp");
  lessMotion.checked = p.lessMotion;
  $("lessMotionRow").title = t("set.lessMotionHelp");
  notifications.checked = p.notifications;
}
nameBox.addEventListener("input", () => {
  setPrefs({ name: nameBox.value.trim() || "Fly" });
  void fillCard();
});
minUsd.addEventListener("input", () => setPrefs({ minUsd: Math.max(0, Number(minUsd.value) || 0) }));
bubbles.addEventListener("change", () => setPrefs({ bubbles: bubbles.checked }));
perch.addEventListener("change", () => setPrefs({ perch: perch.checked }));
lessMotion.addEventListener("change", () => setPrefs({ lessMotion: lessMotion.checked }));
notifications.addEventListener("change", () => setPrefs({ notifications: notifications.checked }));

let walletGeneration = 0; const signed = (n: number) => `${n >= 0 ? "+" : "-"}$${Math.abs(n).toFixed(2)}`;
async function fillWallet() { const generation = ++walletGeneration;
  const { wallet, flies: chosen } = prefs();
  $("out").hidden = !!wallet;
  $("in").hidden = !wallet;
  if (!wallet) return;
  $("who").textContent = `${wallet.slice(0, 6)}…${wallet.slice(-4)}`;
  const box = $("flies");
  try {
    const { flies } = await walletFeed(wallet); if (generation !== walletGeneration) return;
    cardFlies = flies;
    void fillCard();
    const funded = flies.some((f) => f.funded);
    $("noFlies").hidden = funded;
    $("noFlies").textContent = t(flies.length ? "set.fundHint" : "set.none");
    box.replaceChildren(...flies.map((f) => {
      const row = document.createElement("label"), left = document.createElement("span"), pick = document.createElement("input"), pnl = document.createElement("span");
      pick.type = "checkbox";
      pick.checked = !chosen || chosen.includes(f.id);
      pick.disabled = !f.funded;
      pick.addEventListener("change", () => {
        setPrefs({ flies: toggleFly(prefs().flies, flies.map((x) => x.id), f.id, pick.checked) });
        void fillCard();
      });
      left.append(pick, ` #${f.id}`);
      pnl.textContent = f.funded ? t("set.pnl", { all: signed(f.profit), today: signed(f.profit_24h) }) : t("set.noMoney");
      pnl.className = !f.funded ? "hint" : f.profit >= 0 ? "up" : "down";
      row.append(left, pnl);
      return row;
    }));
  } catch (err) {
    if (generation === walletGeneration) box.textContent = t("set.readFailed");
  }
}

// connecting is the pet's window now (src/panel.ts, 2026-11-13): it signs in with the pet token and picks the fly
connect.addEventListener("click", () => { if (native) native.openPanel(); });
window.addEventListener("focus", () => { void fillWallet(); });
$("disconnect").addEventListener("click", () => { walletGeneration++;
  setPrefs({ wallet: null, flies: null, petToken: null, petTokenUntil: 0, fly: null });
  cardFlies = [];
  void fillCard();
  void fillWallet();
});

void (native?.autostart() ?? Promise.resolve(null)).then((on) => {
  if (on == null) { $("autostartRow").hidden = true; return; }
  autostart.checked = on;
  autostart.addEventListener("change", () => native?.setAutostart(autostart.checked));
});

$("quit").addEventListener("click", () => native?.quit());

// ---- the share card ---------------------------------------------------------------------------------------------
const card = $<HTMLCanvasElement>("card"), shareNote = $("shareNote");
let cardFlies: Fly[] = [];
async function fillCard() {
  const p = prefs();
  const flies = cardFlies.filter((f) => f.funded && (!p.flies || p.flies.includes(f.id)));
  const { moods } = await (await fetch("avatars/default/avatar.json")).json();
  await drawCard(card, {
    name: p.name, day: daysTogether(p.born, Date.now()) + 1, flies: flies.map((f) => f.id),
    today: flies.reduce((s, f) => s + f.profit_24h, 0), all: flies.reduce((s, f) => s + f.profit, 0), value: flies.reduce((s, f) => s + f.value, 0),
  }, moods, "avatars/default/");
}
async function copyCard() {
  const png = await new Promise<Blob>((resolve) => card.toBlob((b) => resolve(b!), "image/png"));
  await navigator.clipboard.write([new ClipboardItem({ "image/png": png })]);
  shareNote.textContent = t("set.copied");
  shareNote.hidden = false;
}
$("copy").addEventListener("click", () => { void copyCard(); });
$("saveCard").addEventListener("click", () => { void native?.saveImage(card.toDataURL("image/png")); });
// X can't take a picture through a link, so it goes to the clipboard to paste into the post
$("post").addEventListener("click", () => {
  void copyCard();
  const text = encodeURIComponent(t("card.post", { name: prefs().name }));
  const url = `https://x.com/intent/post?text=${text}&url=${encodeURIComponent("https://www.flyaiworld.com")}`;
  if (native) void native.openUrl(url); else window.open(url);
});
const showShare = () => $("shareSection").scrollIntoView();
native?.onShare(showShare);

// ---- mining: off until turned on; the pet's window tells the native side, which runs it ---------------------------------
const mineOn = $<HTMLInputElement>("mineOn"), mineAnyTime = $<HTMLInputElement>("mineAnyTime");
function fillMineState(s: ComputeState) {
  const rate = s.perMinute >= 10 ? s.perMinute.toFixed(0) : s.perMinute.toFixed(1);
  $("mineStatus").textContent = s.phase === "running" ? t("set.mineRunning", { jobs: s.jobs, rate })
    : s.phase === "loading" ? t("set.mineLoading") : s.phase === "waiting" ? t("set.mineWaiting") : s.phase === "error" ? t("set.mineError") : t("set.mineOff");
}
async function fillMining() {
  const p = prefs();
  mineOn.checked = p.mineOn;
  mineAnyTime.checked = p.mineAnyTime;
  $("mineAnyRow").hidden = !p.mineOn;
  $("mineBox").hidden = !p.mineOn;
  if (!p.mineOn) return;
  void native?.computeState().then(fillMineState);
  try {
    const wallet = await minerWallet();
    $("mineWallet").textContent = wallet ? t("set.mineLinked", { wallet: `${wallet.slice(0, 6)}…${wallet.slice(-4)}` }) : t("set.mineUnlinked");
  } catch { $("mineWallet").textContent = ""; }
  void fillSigner();
}

// ---- the validator signing key: the pet's miner signs day roots with it once a wallet registers it (2026-12-08) ----
// Registering is a transaction from the owner's wallet, which the pet can't send: the button opens /compute with this
// key in the link, and the site registers it from the browser wallet (free gas included).
const SITE = "https://www.flyaiworld.com";
const RH_RPC = "https://rpc.mainnet.chain.robinhood.com";
const short = (a: string) => `${a.slice(0, 6)}…${a.slice(-4)}`;
async function rhCall(to: string, data: string): Promise<string> {
  const r = await fetch(RH_RPC, { method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_call", params: [{ to, data }, "latest"] }) }).then((x) => x.json());
  if (typeof r?.result !== "string") throw new Error("RPC error");
  return r.result;
}
let signerKey: string | null = null;
async function fillSigner() {
  try {
    const key = await validatorKey();
    if (!key) return;
    signerKey = key.address;
    const st = await fetch("https://flyai-mine.fly.dev/api/validate/stats").then((r) => r.json()).catch(() => null);
    const contract: string | undefined = st?.anchor?.contract;
    let owner: string | null = null;
    if (contract) {
      const word = key.address.slice(2).toLowerCase().padStart(64, "0");
      if (BigInt(await rhCall(contract, "0xfacd743b" + word).catch(() => "0x0")) === 1n)   // isValidator(address)
        owner = `0x${(await rhCall(contract, "0x1982640c" + word)).slice(-40)}`;          // walletOf(address)
    }
    $("mineSigner").textContent = t("set.signer", { key: short(key.address),
      state: owner ? t("set.signerYes", { wallet: short(owner) }) : t("set.signerNo") });
    $("mineRegister").hidden = !!owner;
  } catch { $("mineSigner").textContent = ""; }
}
$("mineRegister").addEventListener("click", async () => {
  if (!signerKey) return;
  const url = `${SITE}/compute?key=${signerKey}`;
  if (native) await native.openUrl(url); else window.open(url);
});
const saveMining = () => {
  setPrefs({ mineOn: mineOn.checked, mineAnyTime: mineOn.checked && mineAnyTime.checked });
  void fillMining();
};
mineOn.addEventListener("change", saveMining);
mineAnyTime.addEventListener("change", saveMining);
native?.onComputeState(fillMineState);
$("mineLink").addEventListener("click", async () => {
  try {
    const url = await minerLinkUrl();
    if (native) await native.openUrl(url); else window.open(url);
  } catch { $("mineWallet").textContent = t("set.failed"); }
});
window.addEventListener("focus", () => { void fillMining(); });   // back from linking in the browser

fillWords();
fillBasics();
if (location.hash === "#share") setTimeout(showShare, 100);
void fillWallet();
