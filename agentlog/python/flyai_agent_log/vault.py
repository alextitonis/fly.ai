"""flyai_agent_log.vault: fly.ai's Quantum Vault on Robinhood Chain from your own code (same as the JavaScript
package's flyai-agent-log/vault, byte for byte).

The vault holds tokens behind TWO keys: your wallet (it must send the call) AND a post-quantum one-time signature
(Winternitz over keccak256, the scheme inside XMSS/LMS) from your 24-word quantum phrase. Someone who breaks your
wallet's ECDSA key still can't take anything out. Same phrase, same keys as the vault page on fly.ai.

    phrase = new_phrase()                                  24 words: keep them secret, they ARE the post-quantum key
    tx     = setup_tx(phrase, owner)                       once, sent from the owner's wallet
    tx     = deposit_tx(token, amount)                     after approve_tx(token, amount); ETH: deposit_eth_tx(amount)
    p      = Vault().prepare_withdraw(phrase, owner, tokens, amounts)   signs with key #index
    send p["tx"] from the owner's wallet (msg.sender must be the owner)

ONE KEY SIGNS ONE MESSAGE. Each signature burns the current key and moves the vault to the next one. If a prepared
call isn't mined, RESEND THE SAME ONE: signing a different message with the same key leaks enough to forge.

Calls are {"to", "data", "value"}: send them with any wallet library (web3.py, eth-account, cast, a hardware wallet).
This module never sees your wallet's private key.
"""
from __future__ import annotations

import hashlib
import json
import struct
import urllib.request

from Crypto.Hash import keccak
from mnemonic import Mnemonic

__all__ = [
    "CHAIN_ID", "RPC", "VAULT", "TOKENS", "LEN", "DEFAULT_DEADLINE_SECONDS", "normalize", "new_phrase", "phrase_valid",
    "seed_of", "digits", "key_context", "key_hash", "sign", "verify_key_hash", "phrase_key", "withdraw_digest",
    "cancel_digest", "setup_tx", "approve_tx", "deposit_tx", "deposit_eth_tx", "withdraw_tx", "start_recovery_tx",
    "finish_recovery_tx", "cancel_recovery_tx", "Vault",
]

CHAIN_ID = 4663
RPC = "https://rpc.mainnet.chain.robinhood.com"
VAULT = "0xdCa497461a1878272ddFEB8FdB40213518DdA076"
TOKENS = {
    "FLYAI": "0x0088CE7905025c4B5ea1d49aB6179B6aaADB3B9C",
    "ETH": "0x0000000000000000000000000000000000000000",
    "USDG": "0x5fc5360D0400a0Fd4f2af552ADD042D716F1d168",
    "NVDA": "0xd0601CE157Db5bdC3162BbaC2a2C8aF5320D9EEC",
}
LEN = 67
_W1 = 15
DEFAULT_DEADLINE_SECONDS = 30 * 24 * 3600
_ZERO = "0x" + "00" * 32
_WORDS = Mnemonic("english")


def _k(b: bytes) -> bytes:
    return keccak.new(digest_bits=256, data=b).digest()


def _hex(b: bytes) -> str:
    return "0x" + b.hex()


def _unhex(h: str) -> bytes:
    s = str(h)
    return bytes.fromhex(s[2:] if s.startswith("0x") else s)


# ---- ABI words ----

def _uint(v, bits: int = 256) -> bytes:
    n = int(v)
    if n < 0 or n >= 1 << bits:
        raise ValueError(f"out of range for uint{bits}: {v}")
    return n.to_bytes(32, "big")


def _address(a: str) -> bytes:
    b = _unhex(a)
    if len(b) != 20 or not str(a).startswith("0x"):
        raise ValueError(f"not an address: {a}")
    return b"\x00" * 12 + b


def _b32(h: str) -> bytes:
    b = _unhex(h)
    if len(b) != 32:
        raise ValueError(f"not 32 bytes: {h}")
    return b


def _array(words: list[bytes]) -> bytes:
    return _uint(len(words)) + b"".join(words)


def _call(sig: str, parts: list) -> str:
    """parts: 32-byte words, or ("dyn", bytes) tails."""
    heads, tails = [], []
    off = 32 * len(parts)
    for p in parts:
        if isinstance(p, tuple):
            heads.append(_uint(off))
            tails.append(p[1])
            off += len(p[1])
        else:
            heads.append(p)
    return _hex(_k(sig.encode())[:4] + b"".join(heads) + b"".join(tails))


# ---- the quantum phrase (BIP-39 English, 24 words) ----

def normalize(phrase: str) -> str:
    if not isinstance(phrase, str):
        raise ValueError(f"phrase must be a string, not {phrase!r}")
    return " ".join(phrase.strip().lower().split())


def new_phrase() -> str:
    """24 new words (256 bits)."""
    return _WORDS.generate(256)


def phrase_valid(phrase: str) -> bool:
    """True for 24 BIP-39 English words with a correct checksum (catches a mistyped word)."""
    if not isinstance(phrase, str):
        return False
    words = normalize(phrase).split(" ")
    if len(words) != 24:
        return False
    bits = ""
    for w in words:
        try:
            bits += format(_WORDS.wordlist.index(w), "011b")
        except ValueError:
            return False
    entropy = int(bits[:256], 2).to_bytes(32, "big")
    return bits[256:] == format(hashlib.sha256(entropy).digest()[0], "08b")


def seed_of(phrase: str) -> bytes:
    """The 32-byte secret every one-time key comes from."""
    if not phrase_valid(phrase):
        raise ValueError("not a valid 24-word quantum phrase")
    return _k(("fly.ai QuantumVault v1|" + normalize(phrase)).encode())


# ---- Winternitz one-time signatures (contracts/src/Wots.sol, byte for byte) ----

def digits(digest: str) -> list[int]:
    """The 67 base-16 digits a digest is signed as (64 nibbles, high first, then the 3-digit checksum)."""
    b = _b32(digest)
    d, csum = [], 0
    for x in b:
        d += [x >> 4, x & 0xF]
        csum += _W1 - (x >> 4) + _W1 - (x & 0xF)
    return d + [(csum >> 8) & 0xF, (csum >> 4) & 0xF, csum & 0xF]


def key_context(owner: str, index: int, chain_id: int = CHAIN_ID, vault: str = VAULT) -> str:
    """QuantumVault.keyContext(owner, index): the tweak that names one key."""
    return _hex(_k(_uint(chain_id) + _address(vault) + _address(owner) + _uint(index, 64)))


def _chain_start(seed: bytes, index: int, j: int) -> bytes:
    return _k(seed + struct.pack(">Q", int(index)) + bytes([j]))


def _walk(ctx: bytes, j: int, x: bytes, start: int, stop: int) -> bytes:
    for s in range(start, stop):
        x = _k(ctx + bytes([j, s]) + x)
    return x


def key_hash(seed: bytes, index: int, ctx: str) -> str:
    """Hash of one-time public key #index: what the vault stores."""
    c = _b32(ctx)
    return _hex(_k(b"".join(_walk(c, j, _chain_start(seed, index, j), 0, _W1) for j in range(LEN))))


def sign(seed: bytes, index: int, ctx: str, digest: str) -> list[str]:
    """Sign `digest` with key #index. A KEY SIGNS ONCE: the vault burns it on use."""
    c = _b32(ctx)
    return [_hex(_walk(c, j, _chain_start(seed, index, j), 0, d)) for j, d in enumerate(digits(digest))]


def verify_key_hash(ctx: str, digest: str, sig: list[str]) -> str:
    """What the contract computes: the public key hash a signature points to (equal to the stored key if genuine)."""
    if len(sig) != LEN:
        raise ValueError("a signature is 67 hashes")
    c = _b32(ctx)
    return _hex(_k(b"".join(_walk(c, j, _b32(sig[j]), d, _W1) for j, d in enumerate(digits(digest)))))


def phrase_key(phrase: str, owner: str, index: int, chain_id: int = CHAIN_ID, vault: str = VAULT) -> str:
    """Key #index of `phrase` for `owner`: the hash the vault stores for it."""
    return key_hash(seed_of(phrase), index, key_context(owner, index, chain_id, vault))


# ---- what the key signs (QuantumVault.withdrawDigest / cancelDigest) ----

_WITHDRAW = _k(b"QuantumVault.withdraw")
_CANCEL = _k(b"QuantumVault.cancelRecovery")


def _check_tokens_amounts(tokens, amounts) -> None:
    if (not isinstance(tokens, (list, tuple)) or not isinstance(amounts, (list, tuple))
            or not tokens or len(tokens) != len(amounts)
            or any(isinstance(a, bool) or not isinstance(a, int) or a < 0 for a in amounts)):
        raise ValueError(f"tokens and amounts must be same non-zero length, amounts non-negative ints, not {tokens!r}, {amounts!r}")
    for t in tokens:
        _address(t)


def _check_int(v, name: str) -> None:
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise ValueError(f"{name} must be a non-negative integer, not {v!r}")


def withdraw_digest(owner, index, key, tokens, amounts, to, deadline, next_key, chain_id=CHAIN_ID, vault=VAULT) -> str:
    _check_tokens_amounts(tokens, amounts)
    _check_int(index, "index"); _check_int(deadline, "deadline"); _check_int(chain_id, "chain_id")
    return _hex(_k(_WITHDRAW + _uint(chain_id) + _address(vault) + _address(owner) + _uint(index, 64) + _b32(key)
                   + _k(b"".join(_address(t) for t in tokens)) + _k(b"".join(_uint(a) for a in amounts))
                   + _address(to) + _uint(deadline, 64) + _b32(next_key)))


def cancel_digest(owner, index, key, deadline, next_key, chain_id=CHAIN_ID, vault=VAULT) -> str:
    return _hex(_k(_CANCEL + _uint(chain_id) + _address(vault) + _address(owner) + _uint(index, 64) + _b32(key)
                   + _uint(deadline, 64) + _b32(next_key)))


# ---- calls to send from your wallet: {"to", "data", "value"} ----

def _tx(data: str, value: int = 0, to: str = VAULT) -> dict:
    return {"to": to, "data": data, "value": int(value)}


def setup_tx(phrase: str, owner: str, vault: str = VAULT, chain_id: int = CHAIN_ID) -> dict:
    """Register key #0 of `phrase` (once per wallet)."""
    return _tx(_call("setup(bytes32)", [_b32(phrase_key(phrase, owner, 0, chain_id, vault))]), 0, vault)


def approve_tx(token: str, amount: int, vault: str = VAULT) -> dict:
    """Let the vault take `amount` of `token` (send to the token, before deposit_tx)."""
    _address(token); _check_int(amount, "amount")
    return _tx(_call("approve(address,uint256)", [_address(vault), _uint(amount)]), 0, token)


def deposit_tx(token: str, amount: int, vault: str = VAULT) -> dict:
    _check_int(amount, "amount")
    return _tx(_call("deposit(address,uint256)", [_address(token), _uint(amount)]), 0, vault)


def deposit_eth_tx(amount: int, vault: str = VAULT) -> dict:
    _check_int(amount, "amount"); _address(vault)
    return _tx(_call("depositETH()", []), amount, vault)


def withdraw_tx(tokens, amounts, to, deadline, sig, next_key, vault: str = VAULT) -> dict:
    _check_tokens_amounts(tokens, amounts); _check_int(deadline, "deadline"); _address(vault)
    if not isinstance(sig, (list, tuple)) or len(sig) != LEN:
        raise ValueError(f"sig must be {LEN} one-time signature words, not {sig!r}")
    return _tx(_call("withdraw(address[],uint256[],address,uint64,bytes32[],bytes32)", [
        ("dyn", _array([_address(t) for t in tokens])), ("dyn", _array([_uint(a) for a in amounts])), _address(to),
        _uint(deadline, 64), ("dyn", _array([_b32(s) for s in sig])), _b32(next_key)]), 0, vault)


def start_recovery_tx(key: str, vault: str = VAULT) -> dict:
    """Lost the phrase: from the owner's wallet, install key #index of a NEW phrase after 30 days (any signed action cancels)."""
    return _tx(_call("startRecovery(bytes32)", [_b32(key)]), 0, vault)


def finish_recovery_tx(vault: str = VAULT) -> dict:
    return _tx(_call("finishRecovery()", []), 0, vault)


def cancel_recovery_tx(owner, deadline, sig, next_key, vault: str = VAULT) -> dict:
    """Anyone may send this one (only the signature counts)."""
    return _tx(_call("cancelRecovery(address,uint64,bytes32[],bytes32)", [
        _address(owner), _uint(deadline, 64), ("dyn", _array([_b32(s) for s in sig])), _b32(next_key)]), 0, vault)


# ---- reading the vault, and preparing signed calls ----

def _words(data: str) -> list[bytes]:
    b = _unhex(data)
    return [b[i:i + 32] for i in range(0, len(b), 32)]


class Vault:
    def __init__(self, rpc: str = RPC, vault: str = VAULT, chain_id: int = CHAIN_ID, timeout: float = 30):
        self.rpc, self.vault, self.chain_id, self.timeout = rpc, vault, chain_id, timeout

    def _rpc(self, method: str, params: list):
        req = urllib.request.Request(self.rpc, method="POST", headers={"content-type": "application/json", "user-agent": "flyai-agent-log"},
                                     data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode())
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            j = json.loads(r.read())
        if j.get("error"):
            raise RuntimeError(f"{method}: {j['error'].get('message', j['error'])}")
        return j["result"]

    def _call(self, data: str) -> str:
        return self._rpc("eth_call", [{"to": self.vault, "data": data}, "latest"])

    def now(self) -> int:
        """The chain's time (deadlines are checked against it, not this computer's clock)."""
        return int(self._rpc("eth_getBlockByNumber", ["latest", False])["timestamp"], 16)

    def account(self, owner: str) -> dict:
        """{key, index, recovery_at, recovery_key} (key 0x00… = not set up; recovery_at 0 = no recovery pending)."""
        w = _words(self._call(_call("accounts(address)", [_address(owner)])))
        return {"key": _hex(w[0]), "index": int.from_bytes(w[1], "big"), "recovery_at": int.from_bytes(w[2], "big"), "recovery_key": _hex(w[3])}

    def balances(self, owner: str, tokens: list[str] | None = None) -> dict:
        """Amounts held for `owner`, one per token (ETH = address 0)."""
        tokens = list(TOKENS.values()) if tokens is None else tokens
        w = _words(self._call(_call("balancesOf(address,address[])", [_address(owner), ("dyn", _array([_address(t) for t in tokens]))])))
        n = int.from_bytes(w[1], "big")
        return {t: (int.from_bytes(w[2 + i], "big") if i < n else 0) for i, t in enumerate(tokens)}

    def min_flyai_for_others(self) -> int:
        return int.from_bytes(_words(self._call(_call("minFlyaiForOthers()", [])))[0], "big")

    def remote_withdraw_digest(self, owner, tokens, amounts, to, deadline, next_key) -> str:
        return self._call(_call("withdrawDigest(address,address[],uint256[],address,uint64,bytes32)", [
            _address(owner), ("dyn", _array([_address(t) for t in tokens])), ("dyn", _array([_uint(a) for a in amounts])),
            _address(to), _uint(deadline, 64), _b32(next_key)]))

    def remote_cancel_digest(self, owner, deadline, next_key) -> str:
        return self._call(_call("cancelDigest(address,uint64,bytes32)", [_address(owner), _uint(deadline, 64), _b32(next_key)]))

    def _ctx(self, owner, index):
        return key_context(owner, index, self.chain_id, self.vault)

    def _unlock(self, phrase: str, owner: str):
        a = self.account(owner)
        if a["key"] == _ZERO:
            raise ValueError("this wallet has no vault yet: send setup_tx first")
        seed = seed_of(phrase)
        if key_hash(seed, a["index"], self._ctx(owner, a["index"])) != a["key"]:
            raise ValueError(f"this phrase isn't the vault's current key (key #{a['index'] + 1})")
        return a, seed

    def _signed(self, a, seed, owner, local: str, remote: str) -> list[str]:
        if local.lower() != str(remote).lower():
            raise RuntimeError("the vault computes a different digest: refusing to sign")
        ctx = self._ctx(owner, a["index"])
        sig = sign(seed, a["index"], ctx, local)
        if verify_key_hash(ctx, local, sig) != a["key"]:
            raise RuntimeError("signature check failed")
        return sig

    def _deadline(self, deadline):
        return int(deadline) if deadline is not None else self.now() + DEFAULT_DEADLINE_SECONDS

    def prepare_withdraw(self, phrase: str, owner: str, tokens: list[str], amounts: list[int], to: str | None = None,
                         deadline: int | None = None) -> dict:
        """Sign a withdrawal with the current key; send result["tx"] from `owner`'s wallet. SIGNS ONCE PER KEY: keep the
        result and resend it if needed; never prepare a different call for the same index."""
        if not tokens or len(tokens) != len(amounts):
            raise ValueError("tokens and amounts: same non-zero length")
        to = to or owner
        a, seed = self._unlock(phrase, owner)
        dl = self._deadline(deadline)
        nxt = key_hash(seed, a["index"] + 1, self._ctx(owner, a["index"] + 1))
        amounts = [int(x) for x in amounts]
        digest = withdraw_digest(owner, a["index"], a["key"], tokens, amounts, to, dl, nxt, self.chain_id, self.vault)
        sig = self._signed(a, seed, owner, digest, self.remote_withdraw_digest(owner, tokens, amounts, to, dl, nxt))
        return {"kind": "withdraw", "owner": owner, "index": a["index"], "key": a["key"], "digest": digest, "deadline": dl,
                "next_key": nxt, "tx": withdraw_tx(tokens, amounts, to, dl, sig, nxt, self.vault)}

    def prepare_cancel_recovery(self, phrase: str, owner: str, deadline: int | None = None) -> dict:
        """Cancel a pending recovery with the current key (anyone may send the tx). Same once-per-key rule."""
        a, seed = self._unlock(phrase, owner)
        if not a["recovery_at"]:
            raise ValueError("no recovery is pending")
        dl = self._deadline(deadline)
        nxt = key_hash(seed, a["index"] + 1, self._ctx(owner, a["index"] + 1))
        digest = cancel_digest(owner, a["index"], a["key"], dl, nxt, self.chain_id, self.vault)
        sig = self._signed(a, seed, owner, digest, self.remote_cancel_digest(owner, dl, nxt))
        return {"kind": "cancelRecovery", "owner": owner, "index": a["index"], "key": a["key"], "digest": digest,
                "deadline": dl, "next_key": nxt, "tx": cancel_recovery_tx(owner, dl, sig, nxt, self.vault)}

    def prepare_recovery(self, new_phrase_words: str, owner: str) -> dict:
        """Lost the phrase: the key of a NEW phrase at the vault's current index, and the tx to send from the owner's wallet."""
        a = self.account(owner)
        if a["key"] == _ZERO:
            raise ValueError("this wallet has no vault yet")
        key = phrase_key(new_phrase_words, owner, a["index"], self.chain_id, self.vault)
        return {"kind": "startRecovery", "owner": owner, "index": a["index"], "key": key, "tx": start_recovery_tx(key, self.vault)}

    def phrase_matches(self, phrase: str, owner: str) -> bool:
        """Is this phrase the one behind `owner`'s vault right now?"""
        a = self.account(owner)
        return a["key"] != _ZERO and phrase_valid(phrase) and phrase_key(phrase, owner, a["index"], self.chain_id, self.vault) == a["key"]
