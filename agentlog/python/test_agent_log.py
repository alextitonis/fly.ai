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
    line10 = trade_line("2026-12-03T04:00:00.000Z", "NVDA", "buy", 1, 10, 10, "0x" + "cd" * 32, "x",
                        chain="eip155:4663", token="0x" + "ab" * 20)
    assert len(line10.split("|")) == 10
    assert verify_day(sign_day(7, "2026-12-03", [line10], k["secretKey"]), 7, k["publicKey"])
    try:
        trade_line("t", "NVDA", "buy", chain="eip155:4663")
        assert False
    except ValueError:
        pass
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
    from Crypto.Hash import keccak
    kh = lambda s: "0x" + keccak.new(digest_bits=256, data=s.encode()).hexdigest()
    sw = ["0x" + "11" * 20, "0x" + "22" * 20]
    rs = [{"day": "2026-12-01", "wallet": "0x" + "33" * 20, "as": "own"}]
    message = json.dumps({"v": 5, "kind": "fly.ai trade log", "fly": fx["fly"], "chain": 4663,
                          "registry": "0x8004a169fb4a3325136eb29fa0ceb6d2e539a432", "agent": 7, "day": fx["day"],
                          "wallets": kh(json.dumps(sw, separators=(",", ":"))),
                          "resolves": kh(json.dumps(rs, separators=(",", ":"))),
                          "trades": len(fx["trades"]), "root": fx["root"]}, separators=(",", ":"))
    v5 = {**fx, "message": message, "signed_wallets": sw, "resolutions": rs, "fly_agent": 7}
    msg_ok = lambda log: next(c for c in check_log(log, on_chain=False)["checks"] if c["id"] == "message")["ok"]
    assert msg_ok(v5) is True
    assert msg_ok({**v5, "signed_wallets": [sw[1], sw[0]]}) is False
    assert msg_ok({**v5, "resolutions": []}) is False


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


def test_keygen_bad_wallets_writes_no_key_file():
    # --wallets is validated for the printed entry; that used to happen after the seed was
    # written, so a typo'd address left a key file behind and the retry needed --force
    # (which would replace the seed the first run had just made).
    import tempfile
    from flyai_agent_log.__main__ import main
    with tempfile.TemporaryDirectory() as d:
        key = pathlib.Path(d) / "agent-key.json"
        try:
            main(["keygen", "--key", str(key), "--wallets", "not-an-address"])
            assert False
        except ValueError:
            pass
        assert not key.exists()
        key.write_text("old key\n")
        try:
            main(["keygen", "--key", str(key), "--force", "--wallets", "0x123"])
            assert False
        except ValueError:
            pass
        assert key.read_text() == "old key\n"   # --force must not clobber the old seed on a bad address either


def test_decimals_and_big_ints_written_as_javascript():
    from decimal import Decimal
    for v, want in [(Decimal("10.0"), "10"), (Decimal("0.0000100"), "0.00001"), (Decimal("1E-16"), "1e-16"), (Decimal("1E+2"), "100"),
                    (Decimal("-0.00001"), "-0.00001"), (Decimal("0.00"), "0"), (10**21, "1e+21"), (-(10**21), "-1e+21"),
                    (12345678901234567890, "12345678901234567000"), (2**53, str(2**53)), (42, "42")]:
        assert trade_line("t", "X", "buy", qty=v).split("|")[3] == want, v


def test_sign_day_uses_the_utc_day_of_an_aware_datetime():
    from datetime import date, datetime, timedelta, timezone
    k = generate_key()
    lines = []  # the day text alone is under test; a line timed 2026-12-02 would rightly be refused for 2026-12-03
    day = lambda d: sign_day(7, d, lines, k["secretKey"])["day"]
    assert day(datetime(2026, 12, 3, 1, 30, tzinfo=timezone(timedelta(hours=7)))) == "2026-12-02"
    assert day(datetime(2026, 12, 2, 20, 30, tzinfo=timezone(timedelta(hours=-5)))) == "2026-12-03"
    assert day(datetime(2026, 12, 3, 1, 30)) == "2026-12-03"
    assert day(date(2026, 12, 3)) == "2026-12-03"


def test_sign_day_refuses_a_line_time_outside_the_day():
    # bundlecheck refuses an entry whose time is unparseable or outside the log's UTC
    # day; sign_day must refuse it before signing, in both packages.
    k = generate_key()
    for bad in ["t", "not-a-time", "2026-12-03T01:00:00+07:00", "2026-12-04T00:00:00.000Z"]:
        try:
            sign_day(7, "2026-12-03", [f"{bad}|X|buy|||||"], k["secretKey"])
            assert False, bad
        except ValueError:
            pass
    assert verify_day(sign_day(7, "2026-12-03", ["2026-12-03T23:59:59.999Z|X|buy|||||"], k["secretKey"]), 7, k["publicKey"])


def test_vault_phrase_force_tightens_an_existing_phrase_files_permissions():
    if os.name != "posix":
        return
    import tempfile
    from flyai_agent_log.vault_cli import main as vault_main
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / "vault-phrase.txt"
        f.write_text("old\n")
        os.chmod(f, 0o644)
        assert vault_main(["phrase", "--phrase-file", str(f), "--force"]) == 0
        assert stat.S_IMODE(f.stat().st_mode) == 0o600 and len(f.read_text().split()) == 24


if __name__ == "__main__":
    test_vector()
    test_sign_and_tamper()
    test_small_numbers_written_as_javascript()
    test_check_log()
    test_keygen_force_tightens_an_existing_key_files_permissions()
    test_decimals_and_big_ints_written_as_javascript()
    test_sign_day_uses_the_utc_day_of_an_aware_datetime()
    test_vault_phrase_force_tightens_an_existing_phrase_files_permissions()
    print("all ok")


def test_check_log_reports_a_malformed_log_as_failed_not_throws():
    for bad in [None, {}, {"fly": 1, "day": "2026-12-04", "message": "{}", "signature": "0x",
                            "public_key": "0x", "root": "0x"},
                {"fly": 1, "day": "2026-12-04", "message": "{}", "signature": "0x", "public_key": "0x",
                 "root": "0x", "trades": [], "validation": "x", "completeness": "x", "bitcoin": "x"}]:
        out = check_log(bad, on_chain=False)
        assert out["ok"] is False and out["checks"]
