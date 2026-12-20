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

from . import SERVER, ApiError, Client, agent_file_entry, check_log, fetch_log, generate_key, sign_day, tamper, trade_line, verify_day


class _Once(argparse.Action):
    """An option given twice is an error, not last-wins (the JS CLIs refuse it too)."""

    def __call__(self, parser, namespace, values, option_string=None):
        seen = getattr(namespace, "_seen_options", None)
        if seen is None:
            seen = namespace._seen_options = set()
        if self.dest in seen:
            parser.error(f"{option_string} given twice")
        seen.add(self.dest)
        setattr(namespace, self.dest, True if self.nargs == 0 else values)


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
    p.add_argument("--key", default="agent-key.json", action=_Once)
    p.add_argument("--agent", type=int, action=_Once)
    p.add_argument("--fly", type=int, action=_Once)
    p.add_argument("--tamper", nargs="?", const="trade", choices=["trade", "signature", "root"], action=_Once)
    p.add_argument("--day", action=_Once)
    p.add_argument("--trades", action=_Once)
    p.add_argument("--file", action=_Once)
    p.add_argument("--out", action=_Once)
    p.add_argument("--public-key", action=_Once)
    p.add_argument("--server", default=SERVER, action=_Once)
    p.add_argument("--force", action=_Once, nargs=0, default=False)
    p.add_argument("--wallets", action=_Once, help="other addresses your trades come from, comma-separated (entry, keygen)")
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
            fd = os.open(a.key, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            if hasattr(os, "fchmod"):   # the mode above only applies to a new file; --force reuses the old one (from #401)
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(json.dumps({"seed": k["seed"]}) + "\n")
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
