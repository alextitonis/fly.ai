"""python -m pytest agentlog/python  (or: python agentlog/python/test_agent_log.py)"""
import json
import os
import pathlib
import stat
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from flyai_agent_log import (agent_file_entry, attestation_leaf, leaf_of, check_log, tamper, day_message, generate_key, merkle_root, root_from_proof, sign_day,  # noqa: E402
                             trade_line, verify_day)

V = json.loads((pathlib.Path(__file__).parent.parent / "vectors.json").read_text())


def test_vector():
    k = generate_key(V["seed"])
    assert k["publicKey"] == V["public_key"]
    lines = [trade_line(**t) for t in V["trades"]]
    assert lines == V["lines"]
    assert merkle_root(lines) == V["root"]
    assert day_message(V["agent"], V["day"], len(lines), V["root"]) == V["message"]
    assert verify_day({"day": V["day"], "trades": lines, "root": V["root"], "message": V["message"], "signature": V["signature"]},
                      V["agent"], V["public_key"])
    assert merkle_root([]) == V["empty_root"]
    assert root_from_proof(V["proof_check"]["leaf"], V["proof_check"]["proof"]) == merkle_root(["a", "b", "c"])


def test_sign_and_tamper():
    k = generate_key()
    lines = [trade_line("2026-12-03T04:00:00.000Z", "NVDA", "buy", 1, 10.0, 10, "0x" + "cd" * 32, "x")]
    assert lines[0].split("|")[4] == "10"          # 10.0 is written as JavaScript writes it
    s = sign_day(7, "2026-12-03", lines, k["secretKey"])
    assert verify_day(s, 7, k["publicKey"])
    assert not verify_day(s, 8, k["publicKey"])
    assert not verify_day(dict(s, trades=[lines[0].replace("|NVDA|", "|TSLA|")]), 7, k["publicKey"])
    assert agent_file_entry(k["publicKey"])["postQuantum"]["alg"] == "ML-DSA-65"
    # times written as JavaScript writes them: Unix ms and naive datetimes as UTC
    from datetime import datetime
    assert trade_line(1764720000123, "X", "buy").split("|")[0] == "2025-12-03T00:00:00.123Z"
    assert trade_line(datetime(2025, 12, 3, 0, 0, 0, 123456), "X", "buy").split("|")[0] == "2025-12-03T00:00:00.123Z"
    try:
        trade_line("t", "A|B", "buy")
        assert False
    except ValueError:
        pass


def test_small_numbers_written_as_javascript():
    # String(v) in the JS package: decimal down to 1e-6, then an exponent with no leading zero.
    # Python's repr switches to an exponent below 1e-4 and pads it (1e-05), so the two packages
    # made different lines (and roots) for the same small qty/price.
    for v, want in [(0.0001, "0.0001"), (0.00001, "0.00001"), (1e-6, "0.000001"), (1e-7, "1e-7"),
                    (1.23e-10, "1.23e-10"), (-0.00001, "-0.00001"), (10.0, "10"), (1e21, "1e+21")]:
        assert trade_line("t", "X", "buy", qty=v).split("|")[3] == want, v


def test_check_log():
    """A real published fly day (fly #615, 2026-12-04), checked offline: genuine, and each wrong copy fails where it should."""
    fx = json.loads((pathlib.Path(__file__).parent.parent / "log-fixture.json").read_text())

    def fails(log):
        return ",".join(c["id"] for c in check_log(log, on_chain=False)["checks"] if c["ok"] is False)

    assert check_log(fx, on_chain=False)["ok"], "a real published day checks out"
    assert fails(tamper(fx, "trade")) == "lines"
    assert fails(tamper(fx, "signature")) == "signature"
    assert fails(tamper(fx, "root")) == "signature,lines,proof"

    # ERC-8547 pq-leaf-v2: the leaf commits to the signature, so a validated day's proof fails for a changed signature
    assert attestation_leaf(V["message"], V["signature"]) == V["attestation_leaf_v2"] == leaf_of("pq-leaf-v2", V["message"], V["signature"])
    proof = [{"hash": "0x" + "ab" * 32, "left": False}]
    leaf = attestation_leaf(fx["message"], fx["signature"])
    with_v = {**fx, "validated": {"leaf_format": "pq-leaf-v2", "leaf": leaf, "root": root_from_proof(leaf, proof), "proof": proof, "in_day": True}}
    assert next(c for c in check_log(with_v, on_chain=False)["checks"] if c["id"] == "proof:validated")["ok"] is True
    assert fails(tamper(with_v, "signature")) == "signature,proof:validated"


def test_vault_pending_tightens_an_existing_pending_files_permissions():
    if os.name != "posix":
        return
    import tempfile
    from flyai_agent_log import vault_cli

    class FakeVault:
        def __init__(self, **kw):
            pass

        def account(self, owner):
            return {"key": "0x" + "11" * 32, "index": 0}

        def prepare_cancel_recovery(self, phrase, owner):
            return {"kind": "cancelRecovery", "owner": owner, "index": 0, "key": "0x" + "11" * 32,
                    "deadline": 9999999999, "next_key": "0x" + "22" * 32,
                    "tx": {"to": vault_cli.VAULT, "data": "0xdeadbeef", "value": 0}}

    real_vault = vault_cli.Vault
    vault_cli.Vault = FakeVault
    try:
        with tempfile.TemporaryDirectory() as d:
            pending = pathlib.Path(d) / "vault-pending.json"
            phrase = pathlib.Path(d) / "vault-phrase.txt"
            pending.write_text("{}\n")
            os.chmod(pending, 0o644)
            phrase.write_text("abandon " * 23 + "art\n")
            assert vault_cli.main(["cancel", "--owner", "0x" + "aa" * 20, "--phrase-file", str(phrase),
                                   "--pending", str(pending)]) == 0
            assert stat.S_IMODE(pending.stat().st_mode) == 0o600
            assert "deadbeef" in pending.read_text()
    finally:
        vault_cli.Vault = real_vault


def test_vault_pending_fchmod_failure_keeps_existing_calls():
    # tightening must happen before truncation: if fchmod fails, the kept signed calls
    # already in the pending file are the only copy and must not be destroyed
    if os.name != "posix" or not hasattr(os, "fchmod"):
        return
    import tempfile
    from flyai_agent_log import vault_cli

    class FakeVault:
        def __init__(self, **kw):
            pass

        def account(self, owner):
            return {"key": "0x" + "11" * 32, "index": 0}

        def prepare_cancel_recovery(self, phrase, owner):
            return {"kind": "cancelRecovery", "owner": owner, "index": 0, "key": "0x" + "11" * 32,
                    "deadline": 9999999999, "next_key": "0x" + "22" * 32,
                    "tx": {"to": vault_cli.VAULT, "data": "0xdeadbeef", "value": 0}}

    def failing_fchmod(fd, mode):
        raise OSError("cannot chmod")

    real_vault, real_fchmod = vault_cli.Vault, os.fchmod
    vault_cli.Vault, os.fchmod = FakeVault, failing_fchmod
    try:
        with tempfile.TemporaryDirectory() as d:
            pending = pathlib.Path(d) / "vault-pending.json"
            phrase = pathlib.Path(d) / "vault-phrase.txt"
            kept = '{"other:0x' + "bb" * 20 + ':0": {"kind": "withdraw", "tx": {"data": "0xkept"}}}\n'
            pending.write_text(kept)
            os.chmod(pending, 0o644)
            phrase.write_text("abandon " * 23 + "art\n")
            assert vault_cli.main(["cancel", "--owner", "0x" + "aa" * 20, "--phrase-file", str(phrase),
                                   "--pending", str(pending)]) == 2
            assert pending.read_text() == kept
    finally:
        vault_cli.Vault, os.fchmod = real_vault, real_fchmod


def test_keygen_force_tightens_an_existing_key_files_permissions():
    if os.name != "posix":
        return
    import tempfile
    from flyai_agent_log.__main__ import main
    with tempfile.TemporaryDirectory() as d:
        key = pathlib.Path(d) / "agent-key.json"
        key.write_text("old key\n")
        os.chmod(key, 0o644)
        assert main(["keygen", "--key", str(key), "--force"]) == 0
        assert stat.S_IMODE(key.stat().st_mode) == 0o600


if __name__ == "__main__":
    test_vector()
    test_sign_and_tamper()
    test_small_numbers_written_as_javascript()
    test_check_log()
    test_vault_pending_tightens_an_existing_pending_files_permissions()
    test_vault_pending_fchmod_failure_keeps_existing_calls()
    test_keygen_force_tightens_an_existing_key_files_permissions()
    print("all ok")
