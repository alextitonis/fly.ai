"""flyai-agent-log: sign your ERC-8004 agent's daily trade log with a post-quantum key (ML-DSA-65, FIPS 204) and have
it checked by fly.ai's validators, then anchored on Robinhood Chain.

    1. generate_key()            once; keep the seed secret (it is the whole key)
    2. agent_file_entry(pk)      add it to your agent's ERC-8004 registration file (the agentURI)
    3. Client().register(id)     fly.ai reads your owner and key from the Identity Registry and that file
    4. every UTC day: sign_day() over that day's trade lines, then Client().submit_day() (until the next day ends)
    5. Client().day(id, day)     its validation, and once anchored a Merkle proof into the day's root on chain

Same format as the JavaScript package (npm flyai-agent-log) and the check fly.ai's validators run.
"""
from __future__ import annotations

import json
import math
import os
import re
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from Crypto.Hash import keccak
from dilithium_py.ml_dsa import ML_DSA_65

__all__ = [
    "ALG", "SERVER", "CHAIN_ID", "IDENTITY_REGISTRY", "generate_key", "agent_file_entry", "trade_line", "merkle_root",
    "day_message", "sign_day", "verify_day", "root_from_proof", "Client", "ApiError",
    "ANCHORS", "RPC", "fly_message", "fetch_log", "check_log", "tamper", "attestation_leaf", "leaf_of"]
__version__ = "0.3.0"

ALG = "ML-DSA-65"
SERVER = "https://flyai-mine.fly.dev"
CHAIN_ID = 4663
IDENTITY_REGISTRY = "0x8004a169fb4a3325136eb29fa0ceb6d2e539a432"


def _k(b: bytes) -> bytes:
    return keccak.new(digest_bits=256, data=b).digest()


def _hex(b: bytes) -> str:
    return "0x" + b.hex()


def _unhex(h: str) -> bytes:
    return bytes.fromhex(str(h)[2:] if str(h).startswith("0x") else str(h))


def _leaf(d: bytes) -> bytes:
    return _k(b"\x00" + d)


def _node(l: bytes, r: bytes) -> bytes:
    return _k(b"\x01" + l + r)


def generate_key(seed: str | None = None) -> dict:
    """A new key. `seed` (32 bytes, hex) IS the secret: store it like a private key. The same seed gives the same key
    here and in the JavaScript package."""
    s = _unhex(seed) if seed else os.urandom(32)
    if len(s) != 32:
        raise ValueError("the seed is 32 bytes")
    pk, sk = ML_DSA_65.key_derive(s)
    return {"seed": _hex(s), "publicKey": _hex(pk), "secretKey": _hex(sk)}


def agent_file_entry(public_key: str, wallets: list[str] | None = None) -> dict:
    """The entry for your agent's registration file (merge it into the JSON your agentURI serves). `wallets`: other
    addresses your trades come from (a smart account, a trading wallet): every transaction your log cites must involve
    your owner, your ERC-8004 agentWallet or one of these, or validators treat the log as citing someone else's trades."""
    q = {"alg": ALG, "publicKey": public_key.lower()}
    if wallets:
        for w in wallets:
            if not re.fullmatch(r"0x[0-9a-fA-F]{40}", str(w)):
                raise ValueError(f"not an address: {w}")
        q["wallets"] = [str(w).lower() for w in wallets]
    return {"postQuantum": q}


def _field(v) -> str:
    """Numbers written the way JavaScript writes them (10, not 10.0), so both packages make the same line."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    # JavaScript only has floats: a Decimal (web3's from_wei) and a whole number past 2^53 are written as the float JS
    # would hold, so both packages still make the same line (#436)
    if isinstance(v, Decimal) or (isinstance(v, int) and abs(v) > 2 ** 53):
        v = float(v)
    if isinstance(v, float):
        if not math.isfinite(v):
            raise ValueError("numbers must be finite")
        if v == 0:
            return "0"
        # JavaScript's String(v), not repr(v): repr switches to an exponent below 1e-4 and pads it
        # (1e-05, 1e-07), String stays decimal down to 1e-6 and then writes 1e-7. repr's digits are
        # the same shortest round-trip digits; only the layout differs (ECMA Number::toString).
        d = Decimal(repr(abs(v))).normalize()
        digits = "".join(str(x) for x in d.as_tuple().digits)
        k, n = len(digits), d.as_tuple().exponent + len(digits)   # value = digits x 10^(n-k)
        if k <= n <= 21:
            s = digits + "0" * (n - k)
        elif 0 < n <= 21:
            s = digits[:n] + "." + digits[n:]
        elif -6 < n <= 0:
            s = "0." + "0" * -n + digits
        else:
            s = (digits if k == 1 else digits[0] + "." + digits[1:]) + f"e{'+' if n > 1 else '-'}{abs(n - 1)}"
        return ("-" if v < 0 else "") + s
    return str(v)


def _time_text(time) -> str:
    """As JavaScript's toISOString: a number is Unix milliseconds, a datetime without a zone is taken as UTC."""
    if isinstance(time, bool):
        raise ValueError("time is an ISO string, a datetime or Unix milliseconds")
    if isinstance(time, (int, float)):
        time = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=int(time))
    if isinstance(time, datetime):
        u = (time if time.tzinfo else time.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
        return u.strftime("%Y-%m-%dT%H:%M:%S.") + f"{u.microsecond // 1000:03d}Z"
    return str(time)


def trade_line(time, symbol: str, side: str, qty="", usd="", price="", tx: str = "", tag: str = "",
               chain: str | None = None, token: str | None = None) -> str:
    """One trade as a line: time | symbol | side | qty | usd | price | tx | tag. `tx` is the transaction hash
    (0x + 64 hex, checked on chain by validators) or any venue id. With `chain` (CAIP-2, e.g. "eip155:4663") and
    `token` (the contract the trade moved) the line names them too, | chain | token, and validators then require
    that token's own Transfer instead of any event naming the wallet. No field may contain | or a line break."""
    t = _time_text(time)
    # chain and token name the trade together or not at all: a 10-field line with an empty half names no token
    # to bundlecheck's involves (its token test fails), yet still takes the stricter 10-field path, so a wallet
    # that only appears in the token's Transfer topics would read as not involved. Refuse the half-named line.
    # Both halves empty (or None) count as neither: the 8-field line, never a 10-field line naming no token.
    if (chain is None or chain == "") != (token is None or token == ""):
        raise ValueError("chain and token name a trade together: pass both or neither")
    tok = token.lower() if isinstance(token, str) and re.fullmatch(r"0x[0-9a-fA-F]{40}", token) else token
    fields = [t, symbol, side, _field(qty), _field(usd), _field(price), _field(tx), _field(tag)]
    if chain is not None and chain != "":
        fields += [str(chain), str(tok)]
    for f in fields:
        if re.search(r"[|\r\n]", str(f)):
            raise ValueError(f"a field can't contain | or a line break: {f!r}")
    return "|".join(str(f) for f in fields)


def merkle_root(lines: list[str]) -> str:
    """keccak256 Merkle root: leaf = keccak(0x00 || line), node = keccak(0x01 || left || right), a lone last node moves up."""
    level = [_leaf(l.encode()) for l in lines] if lines else [_leaf(b"fly.ai empty day")]
    while len(level) > 1:
        level = [level[i] if i + 1 == len(level) else _node(level[i], level[i + 1]) for i in range(0, len(level), 2)]
    return _hex(level[0])


def _wallet_set(ws) -> list:
    return sorted({str(w).lower() for w in ws})


_ADDR = re.compile(r"0x[0-9a-f]{40}")


def _is_wallet_set(ws) -> bool:
    return (isinstance(ws, list) and 0 < len(ws) <= 64
            and all(isinstance(w, str) and _ADDR.fullmatch(w) for w in ws) and ws == _wallet_set(ws))


def _resolution_list(rs) -> list:
    return sorted(({"day": str(r["day"]), "wallet": str(r["wallet"]).lower(), "as": r["as"]} for r in rs),
                  key=lambda r: (r["day"], r["wallet"]))


def _is_resolution_list(rs, day: str) -> bool:
    if not isinstance(rs, list) or not 0 < len(rs) <= 64:
        return False
    if not all(isinstance(r, dict) and sorted(r) == ["as", "day", "wallet"]
               and isinstance(r["day"], str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", r["day"]) and r["day"] < day
               and isinstance(r["wallet"], str) and _ADDR.fullmatch(r["wallet"])
               and r["as"] in ("adopt", "disown") for r in rs):
        return False
    return ([(r["day"], r["wallet"]) for r in rs] == [(r["day"], r["wallet"]) for r in _resolution_list(rs)]
            and len({(r["day"], r["wallet"]) for r in rs}) == len(rs))


def _kh(s: str) -> str:
    return _hex(_k(s.encode()))


def _agent_message(agent_id: int, day: str, trades: int, root: str, wallets=None, resolutions=None) -> str:
    """The exact text signed, versions 1-3 (bundlecheck canonicalMessage, the agent branch): version 2 also signs
    the day's wallet set, version 3 its resolutions of earlier days' wallets."""
    v = 3 if wallets and resolutions else 2 if wallets else 1
    msg = {"v": v, "kind": "erc8004 trade log", "chain": CHAIN_ID, "registry": IDENTITY_REGISTRY,
           "agent": int(agent_id), "day": day}
    if wallets:
        msg["wallets"] = _kh(json.dumps(_wallet_set(wallets), separators=(",", ":"), ensure_ascii=False))
        if resolutions:
            msg["resolves"] = _kh(json.dumps(_resolution_list(resolutions), separators=(",", ":"), ensure_ascii=False))
    msg["trades"] = trades
    msg["root"] = root
    return json.dumps(msg, separators=(",", ":"), ensure_ascii=False)


def _line_ok(line) -> bool:
    """A trade line as validators read it (bundlecheck lineOk): 8 or 10 fields, at most 400 chars, no line break."""
    return isinstance(line, str) and len(line) <= 400 and not re.search(r"[\r\n]", line) and len(line.split("|")) in (8, 10)


def day_message(agent_id: int, day: str, trades: int, root: str) -> str:
    """The exact text that is signed (byte-for-byte JavaScript's JSON.stringify of the same object)."""
    return _agent_message(agent_id, day, trades, root)


def _day_text(day) -> str:
    if isinstance(day, datetime):   # an aware datetime is an instant: its UTC day, as JS toISOString; naive = UTC (as _time_text)
        d = (day.astimezone(timezone.utc) if day.utcoffset() is not None else day).date().isoformat()
    elif isinstance(day, date):
        d = day.isoformat()
    else:
        d = str(day)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
        raise ValueError("day is YYYY-MM-DD (UTC)")
    return d


def sign_day(agent_id: int, day, lines: list[str], secret_key: str, wallets=None, resolutions=None) -> dict:
    """Signs one UTC day's lines (strings from trade_line). With `wallets`, signs version 2 (the day's wallet
    set); with `resolutions` too, version 3. Returns what submit_day sends."""
    d = _day_text(day)
    for l in lines:
        if not _line_ok(l):
            raise ValueError(f"not a trade line: {l!r}")
    signed_set = _wallet_set(wallets) if isinstance(wallets, list) else [] if wallets is not None else None
    if signed_set is not None and not _is_wallet_set(signed_set):
        raise ValueError("wallets: 1-64 addresses (the day's signed wallet set)")
    res = _resolution_list(resolutions) if isinstance(resolutions, list) else [] if resolutions is not None else None
    if res is not None and signed_set is None:
        raise ValueError("resolutions sign with the wallet set: pass wallets too")
    if res is not None and not _is_resolution_list(res, d):
        raise ValueError("resolutions: 1-64 entries {day, wallet, as: adopt|disown}, each an earlier day, one per (day, wallet)")
    root = merkle_root(lines)
    message = _agent_message(agent_id, d, len(lines), root, signed_set, res)
    sig = ML_DSA_65.sign(_unhex(secret_key), message.encode(), deterministic=True)
    out = {"day": d, "trades": list(lines), "root": root, "message": message, "signature": _hex(sig)}
    if signed_set is not None:
        out["wallets"] = signed_set
    if res is not None:
        out["resolutions"] = res
    return out


def verify_day(signed: dict, agent_id: int, public_key: str) -> bool:
    """Checks a signed day offline (what validators do first; they also look up each tx on chain). Versions 1-3:
    a version 2 day carries its signed wallet set (`wallets` as sent, `signed_wallets` as published), a version 3
    day its resolutions too. Versions 4 and 5 are a fly's, never an outside agent's."""
    try:
        mv = json.loads(signed["message"]).get("v")
        # the set as sent (`wallets`) and as published (`signed_wallets`) are one set under two names: a day
        # carrying both with different sets is ambiguous about who was signed for, so it does not verify.
        if signed.get("signed_wallets") is not None and signed.get("wallets") is not None \
                and signed["signed_wallets"] != signed["wallets"]:
            return False
        signed_set = signed.get("signed_wallets") if signed.get("signed_wallets") is not None else signed.get("wallets")
        res = signed.get("resolutions")
        canonical = None
        if mv == 1 and signed_set is None and res is None:
            canonical = day_message(agent_id, signed["day"], len(signed["trades"]), signed["root"])
        elif mv == 2 and _is_wallet_set(signed_set) and res is None:
            canonical = _agent_message(agent_id, signed["day"], len(signed["trades"]), signed["root"], signed_set)
        elif mv == 3 and _is_wallet_set(signed_set) and _is_resolution_list(res, signed["day"]):
            canonical = _agent_message(agent_id, signed["day"], len(signed["trades"]), signed["root"], signed_set, res)
        return (canonical is not None and signed["message"] == canonical
                and all(_line_ok(l) for l in signed["trades"]) and merkle_root(signed["trades"]) == signed["root"]
                and ML_DSA_65.verify(_unhex(public_key), signed["message"].encode(), _unhex(signed["signature"])))
    except Exception:
        return False


def attestation_leaf(message: str, signature: str) -> str:
    """ERC-8547 pq-leaf-v2: keccak256(0x03 || keccak256(utf8(message)) || keccak256(signature)). fly.ai's validated days
    (FlyLogRootsV2) use it from 2026-12-06, so the anchored root commits to the signature too."""
    return _hex(_k(b"" + _k(message.encode()) + _k(_unhex(signature))))


def leaf_of(fmt: str | None, message: str, signature: str) -> str:
    """The leaf in an ERC-8547 leaf format: "pq-leaf-v2" (message + signature), else "pq-leaf-v1" (the message)."""
    return attestation_leaf(message, signature) if fmt == "pq-leaf-v2" else _hex(_leaf(message.encode()))


def root_from_proof(leaf: str, proof: list[dict]) -> str:
    """Walks a proof from the day endpoint up to the anchored root."""
    h = _unhex(leaf)
    for p in proof:
        h = _node(_unhex(p["hash"]), h) if p["left"] else _node(h, _unhex(p["hash"]))
    return _hex(h)


# ---- checking any log yourself (2026-12-06): pull a signed day from fly.ai and verify every step locally ----

ANCHORS = {
    "flies": "0xD73082220034a009f51408d902bb0De7416644E1",      # FlyLogRoots: the Trader Flies' daily root
    "validated": "0x934410886BAd7F8060813b42153EAE6914539c30",  # FlyLogRootsV2: the validators' root (flies + agents)
}
RPC = "https://rpc.mainnet.chain.robinhood.com"


def fly_message(fly: int, day: str, trades: int, root: str) -> str:
    """The exact text a Trader Fly's key signs for a day."""
    return json.dumps({"v": 1, "kind": "fly.ai trade log", "fly": int(fly), "day": day, "trades": trades, "root": root},
                      separators=(",", ":"), ensure_ascii=False)


def _get_json(url: str, body=None, timeout: float = 30):
    req = urllib.request.Request(url, method="GET" if body is None else "POST", headers={"content-type": "application/json", "user-agent": "flyai-agent-log/" + __version__},
                                 data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error", str(e))
        except Exception:
            msg = str(e)
        raise ApiError(e.code, msg) from None


def fetch_log(day, fly: int | None = None, agent: int | None = None, server: str = SERVER) -> dict:
    """A signed day as fly.ai publishes it: lines, message, signature, key, validation, proof and Bitcoin stamp."""
    path = f"fly/{int(fly)}" if fly is not None else f"agents/{int(agent)}"
    return _get_json(f"{server.rstrip('/')}/api/validate/{path}/days/{_day_text(day)}")


def _root_on_chain(contract: str, day: str, rpc: str) -> str:
    unix = round(datetime.fromisoformat(day + "T00:00:00+00:00").timestamp() / 86400)
    data = "0x" + _k(b"rootOf(uint32)")[:4].hex() + format(unix, "064x")
    r = _get_json(rpc, {"jsonrpc": "2.0", "id": 1, "method": "eth_call", "params": [{"to": contract, "data": data}, "latest"]})
    if r.get("error") or not isinstance(r.get("result"), str):
        raise RuntimeError("rootOf read failed")
    return "0x" + r["result"][2:66]


def check_log(log: dict, rpc: str = RPC, on_chain: bool = True) -> dict:
    """Checks a log step by step on this machine. Each check: {id, ok: True | False | None (not decided yet), detail};
    ok overall = no check failed. Same checks as the JavaScript package's checkLog."""
    checks = []

    def add(i, ok, detail):
        checks.append({"id": i, "ok": ok, "detail": detail})

    is_fly = log.get("fly") is not None
    try:
        sig_ok = bool(ML_DSA_65.verify(_unhex(log["public_key"]), log["message"].encode(), _unhex(log["signature"])))
    except Exception:
        sig_ok = False
    add("signature", sig_ok, "ML-DSA-65 signature verifies with the published key" if sig_ok else "the signature does not match this message and key")
    n = len(log["trades"])
    try:
        mv = json.loads(log["message"]).get("v", 1)
    except Exception:
        mv = 1
    v2, v3 = mv in (2, 3, 4, 5), mv in (3, 5)
    ident = is_fly and mv in (4, 5)
    fa = log.get("fly_agent") if ident and isinstance(log.get("fly_agent"), int) and not isinstance(log.get("fly_agent"), bool) else None
    sw = log.get("signed_wallets") if isinstance(log.get("signed_wallets"), list) else None
    set_ok = bool(sw) and all(isinstance(x, str) and re.fullmatch(r"0x[0-9a-f]{40}", x) for x in sw) and sw == sorted(set(sw))
    try:
        rs = sorted(({"day": str(r["day"]), "wallet": str(r["wallet"]).lower(), "as": r["as"]} for r in log["resolutions"]),
                    key=lambda r: (r["day"], r["wallet"])) if isinstance(log.get("resolutions"), list) else None
    except Exception:
        rs = None
    res_ok = not v3 or bool(rs)
    w = {}
    if v2 and set_ok:
        w["wallets"] = _hex(_k(json.dumps(sw, separators=(",", ":"), ensure_ascii=False).encode()))
        if v3 and rs:
            w["resolves"] = _hex(_k(json.dumps(rs, separators=(",", ":"), ensure_ascii=False).encode()))
    ver = (3 if v3 else 2 if v2 else 1) + (2 if ident else 0)
    if (v2 and not set_ok) or not res_ok or (ident and fa is None):
        canonical = None
    elif is_fly:
        msg = {"v": ver, "kind": "fly.ai trade log", "fly": int(log["fly"])}
        if fa is not None:
            msg.update({"chain": CHAIN_ID, "registry": IDENTITY_REGISTRY, "agent": fa})
        msg.update({"day": log["day"], **w, "trades": n, "root": log["root"]})
        canonical = json.dumps(msg, separators=(",", ":"), ensure_ascii=False)
    else:
        msg = {"v": ver, "kind": "erc8004 trade log", "chain": CHAIN_ID, "registry": IDENTITY_REGISTRY,
               "agent": int(log["agent"]), "day": log["day"], **w, "trades": n, "root": log["root"]}
        canonical = json.dumps(msg, separators=(",", ":"), ensure_ascii=False)
    who = f"fly #{log['fly']}" if is_fly else f"agent {log['agent']}"
    add("message", log["message"] == canonical, f"signed text names {who}, {log['day']}, {n} trades and the root"
        if log["message"] == canonical else "the signed text doesn't match this log's id, day, count or root")
    computed = merkle_root(log["trades"])
    add("lines", computed == log["root"], "the trade lines hash to the signed root" if computed == log["root"] else f"the trade lines hash to {computed}, not the signed root")
    day_root = log.get("day_root")
    proof_root = root_from_proof(leaf_of(log.get("leaf_format"), log["message"], log["signature"]), log["proof"]) if day_root and isinstance(log.get("proof"), list) else None
    add("proof", (proof_root == day_root) if day_root else None, "the day's root isn't made yet" if not day_root else
        "the Merkle proof leads from this log to the day's root" if proof_root == day_root else "the proof doesn't lead to the day's root")
    v = log.get("validation") or {}
    st = v.get("status")
    add("validators", True if st == "valid" else False if st == "invalid" else None,
        f"{v.get('said_valid', 0)} of {v.get('verdicts', 0)} validators and the server found it valid" if st == "valid"
        else f"invalid: {v.get('reason')}" if st == "invalid" else "still being checked")
    # the validated tree (FlyLogRootsV2) has its own leaf format, root and proof; a fly's top-level ones are FlyLogRoots'
    vd = log.get("validated")
    v_root = vd.get("root") if vd else day_root
    if vd:
        v_proof = (root_from_proof(leaf_of(vd.get("leaf_format"), log["message"], log["signature"]), vd["proof"]) == vd["root"]
                   if vd.get("root") and isinstance(vd.get("proof"), list) else None)
    else:
        v_proof = proof_root == day_root
    if vd and is_fly:
        add("proof:validated", v_proof if vd.get("root") else None, "the validated day's root isn't made yet" if not vd.get("root")
            else f"the {vd.get('leaf_format')} proof leads from this log to the validated day's root" if v_proof else "the proof doesn't lead to the validated day's root")
    if on_chain and (day_root or v_root):
        for name, contract in ([("flies", ANCHORS["flies"]), ("validated", ANCHORS["validated"])] if is_fly else [("validated", ANCHORS["validated"])]):
            label = "FlyLogRoots" if name == "flies" else "FlyLogRootsV2"
            want = day_root if name == "flies" else v_root
            if not want:
                add(f"chain:{name}", None, f"{label}: this day's root isn't made yet")
                continue
            try:
                r = _root_on_chain(contract, log["day"], rpc)
                zero = int(r, 16) == 0
                add(f"chain:{name}", None if zero else r == want, f"{label} has no root for {log['day']} yet" if zero
                    else f"{label} on Robinhood Chain holds this day root" if r == want else f"the chain holds another root ({r})")
            except Exception:
                add(f"chain:{name}", None, "couldn't read Robinhood Chain")
    # reported apart (ERC-8547 "Verification results"): they don't make a log fake, so they don't count toward ok
    c = log.get("completeness")
    checks.append({"id": "completeness", "separate": True, "ok": (c["missing"] == 0) if c else None,
                   "detail": (f"all {c['checked_transfers']} of the agent's token transfers that day are in the log" if c["missing"] == 0
                              else f"{c['missing']} of the agent's token transfers that day are missing from the log") if c else "not checked for this log"})
    kn = log.get("key_now")
    same = bool(kn) and kn.lower() == str(log["public_key"]).lower()
    checks.append({"id": "current-key", "separate": True, "ok": same if kn else None,
                   "detail": "current key unknown" if not kn else "the signing key is still the agent's key" if same
                   else "the agent uses another key now (this log was signed by an earlier one)"})
    b = log.get("bitcoin")
    add("bitcoin", True if b and b.get("status") == "bitcoin" else None,
        f"timestamped in Bitcoin block {b['height']}" if b and b.get("status") == "bitcoin" else "Bitcoin timestamp pending" if b else "no Bitcoin timestamp yet")
    return {"ok": not any(c["ok"] is False and not c.get("separate") for c in checks), "checks": checks}


def tamper(log: dict, how: str = "trade") -> dict:
    """A wrong copy, to see the checks fail: "trade" changes one trade line, "signature" flips one byte of the
    signature, "root" swaps the root in the signed text."""
    c = json.loads(json.dumps(log))
    if how == "trade" and c["trades"]:
        f = c["trades"][0].split("|")
        try:
            usd = float(f[4] or 0)
        except ValueError:
            usd = 0
        f[4] = _field(usd * 10 + 1)
        c["trades"][0] = "|".join(f)
    elif how == "signature":
        s = c["signature"][2:]
        c["signature"] = "0x" + s[:40] + format(int(s[40], 16) ^ 1, "x") + s[41:]
    elif how == "root":
        fake = "0x" + "11" * 32
        c["message"] = c["message"].replace(c["root"], fake)
        c["root"] = fake
    else:
        c["trades"] = []
    return c


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class Client:
    def __init__(self, server: str = SERVER, timeout: float = 30):
        self.server = server.rstrip("/")
        self.timeout = timeout

    def _call(self, path: str, body=None, session: str | None = None):
        headers = {"content-type": "application/json", "user-agent": "flyai-agent-log/" + __version__}
        if session:
            headers["x-flyai-session"] = session
        req = urllib.request.Request(self.server + path, method="GET" if body is None else "POST",
                                     data=None if body is None else json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read()).get("error", str(e))
            except Exception:
                msg = str(e)
            raise ApiError(e.code, msg) from None

    def register(self, agent_id: int):
        """Register (or, after changing the key in your agent file, refresh) your agent."""
        return self._call("/api/validate/agents", {"agent_id": int(agent_id)})

    def submit_day(self, agent_id: int, signed: dict):
        """Send a signed day (from sign_day), once, until the next UTC day ends. Free for 30 days, then a $FLYAI fee per day."""
        return self._call(f"/api/validate/agents/{int(agent_id)}/days", signed)

    def evidence(self, agent_id: int, signed: dict, session: str):
        """Proof that an agent signed two different logs for one day: proven fraud, its bond goes to the wallet of
        `session` (a fly.ai sign-in session token)."""
        return self._call(f"/api/validate/agents/{int(agent_id)}/evidence", signed, session)

    def log(self, day, fly: int | None = None, agent: int | None = None) -> dict:
        """Pull a signed day (fly or agent) to check it yourself: Client().log("2026-12-04", fly=615)."""
        return fetch_log(day, fly=fly, agent=agent, server=self.server)

    def agent(self, agent_id: int):
        """Your agent: key, wallets, bond, marks, fee, recent days and their status."""
        return self._call(f"/api/validate/agents/{int(agent_id)}")

    def day(self, agent_id: int, day):
        """One day: validation status and, once anchored, the proof and the anchor transaction."""
        return self._call(f"/api/validate/agents/{int(agent_id)}/days/{_day_text(day)}")
