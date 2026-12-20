"""flyai-agent-log command line (python -m flyai_agent_log, or the flyai-agent-log script): the same commands as the
JavaScript package's cli.js.

  keygen   [--key agent-key.json] [--force]                make a key file (the seed: keep it secret), print the agent file entry
  entry    [--key agent-key.json] [--wallets 0x..,0x..]   print the "quantum" entry for your ERC-8004 agent file
  register --agent ID                                     register (or refresh) the agent with fly.ai
  sign     --agent ID --day YYYY-MM-DD --trades FILE [--key ...] [--out signed.json]
           trades: a JSON array of {time, symbol, side, qty, usd, price, tx, tag} (or of ready lines), or JSON lines
  submit   --agent ID --file signed.json                  send a signed day
  send     --agent ID --day ... --trades ...              sign and submit in one go
  status   --agent ID [--day YYYY-MM-DD]                  the agent, or one day with its proof
  verify   --agent ID --file signed.json --public-key 0x...   check a signed day offline
  check    (--fly N | --agent ID) --day YYYY-MM-DD [--tamper trade|signature|root]   pull a published day and check every step
Common: --server URL (default https://flyai-mine.fly.dev)
Quantum Vault: `flyai-agent-log vault <command>` (see vault_cli.py)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile

from . import SERVER, ApiError, Client, agent_file_entry, check_log, fetch_log, generate_key, sign_day, tamper, trade_line, verify_day


def read_trades(text: str) -> list[str]:
    """A JSON array (trade objects or lines) or JSON lines."""
    t = text.strip()
    if not t:
        items = []
    elif t.startswith("["):
        items = json.loads(t)
    else:
        items = [json.loads(l) for l in t.splitlines() if l.strip()]
    return [x if isinstance(x, str) else trade_line(**x) for x in items]


def _out(v) -> None:
    print(v if isinstance(v, str) else json.dumps(v, indent=2, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["vault"]:
        from .vault_cli import main as vault_main
        return vault_main(argv[1:])
    p = argparse.ArgumentParser(prog="flyai-agent-log", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["keygen", "entry", "register", "sign", "submit", "send", "status", "verify", "check", "vault"])
    p.add_argument("--key", default="agent-key.json")
    p.add_argument("--agent", type=int)
    p.add_argument("--fly", type=int)
    p.add_argument("--tamper", nargs="?", const="trade", choices=["trade", "signature", "root"])
    p.add_argument("--day")
    p.add_argument("--trades")
    p.add_argument("--file")
    p.add_argument("--out")
    p.add_argument("--public-key")
    p.add_argument("--server", default=SERVER)
    p.add_argument("--force", action="store_true")
    p.add_argument("--wallets", help="other addresses your trades come from, comma-separated (entry, keygen)")
    a = p.parse_args(argv)

    def need(name: str):
        v = getattr(a, name.replace("-", "_"))
        if v is None:
            p.error(f"--{name} is needed")
        return v

    def load_key():
        if not os.path.exists(a.key):
            p.error(f"no key file {a.key}: run keygen first")
        with open(a.key) as f:
            return generate_key(json.load(f)["seed"])

    def sign_from():
        with open(need("trades"), encoding="utf-8") as f:
            lines = read_trades(f.read())
        return sign_day(need("agent"), need("day"), lines, load_key()["secretKey"])

    def wallets():
        return [w.strip() for w in (a.wallets or "").split(",") if w.strip()] or None

    client = Client(a.server)
    try:
        if a.command == "keygen":
            if os.path.exists(a.key) and not a.force:
                p.error(f"{a.key} exists (use --force to replace it: the old key stops working)")
            k = generate_key()
            # Write the seed to a temp file in the same directory and rename it over the
            # key file: truncating the key file in place first would destroy the old
            # seed if the write then fails, and the seed is the whole key. mkstemp
            # creates the temp 0600, so the rename also lands the key file at 0600.
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(a.key)), prefix=".agent-key-")
            try:
                with os.fdopen(fd, "w") as f:
                    f.write(json.dumps({"seed": k["seed"]}) + "\n")
                    # fsync before the rename (and the directory after it) so
                    # a crash cannot land the rename with empty contents.
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, a.key)
                try:
                    dfd = os.open(os.path.dirname(os.path.abspath(a.key)), os.O_RDONLY)
                    try:
                        os.fsync(dfd)
                    finally:
                        os.close(dfd)
                except OSError:
                    pass  # some platforms refuse directory fsync; the rename has landed
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
            print(f"key saved to {a.key} (keep it secret). Add this to your agent's registration file:", file=sys.stderr)
            _out(agent_file_entry(k["publicKey"], wallets()))
        elif a.command == "entry":
            _out(agent_file_entry(load_key()["publicKey"], wallets()))
        elif a.command == "register":
            _out(client.register(need("agent")))
        elif a.command == "sign":
            s = sign_from()
            if a.out:
                with open(a.out, "w", encoding="utf-8") as f:
                    f.write(json.dumps(s) + "\n")
                print(f"signed {len(s['trades'])} trades for {s['day']}: {a.out}", file=sys.stderr)
            else:
                _out(s)
        elif a.command == "submit":
            with open(need("file"), encoding="utf-8") as f:
                _out(client.submit_day(need("agent"), json.load(f)))
        elif a.command == "send":
            _out(client.submit_day(need("agent"), sign_from()))
        elif a.command == "status":
            _out(client.day(need("agent"), a.day) if a.day else client.agent(need("agent")))
        elif a.command == "check":
            log = fetch_log(need("day"), fly=a.fly, agent=None if a.fly is not None else need("agent"), server=a.server)
            if a.tamper:
                log = tamper(log, a.tamper)
                print(f"checking a tampered copy ({a.tamper})", file=sys.stderr)
            r = check_log(log)
            for c in r["checks"]:
                print(f"{'ok  ' if c['ok'] is True else 'FAIL' if c['ok'] is False else '... '} {c['id']:<16} {c['detail']}")
            print("valid" if r["ok"] else "INVALID")
            return 0 if r["ok"] else 1
        elif a.command == "verify":
            with open(need("file"), encoding="utf-8") as f:
                ok = verify_day(json.load(f), need("agent"), need("public-key"))
            _out("valid" if ok else "INVALID")
            return 0 if ok else 1
    except ApiError as e:
        print(f"error {e.status}: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
