import importlib.util
import sys
import types
from pathlib import Path
import pytest

try:
    import Crypto.Hash.keccak  # noqa: F401
except ModuleNotFoundError:
    import hashlib
    crypto_mod = types.ModuleType("Crypto")
    hash_mod = types.ModuleType("Crypto.Hash")
    keccak_mod = types.ModuleType("Crypto.Hash.keccak")
    class _StubKeccak:
        def __init__(self, digest_bits=256, data=b""):
            self._h = hashlib.sha3_256(data)
        def digest(self):
            return self._h.digest()
    keccak_mod.new = lambda digest_bits=256, data=b"": _StubKeccak(digest_bits, data)
    hash_mod.keccak = keccak_mod
    crypto_mod.Hash = hash_mod
    sys.modules["Crypto"] = crypto_mod
    sys.modules["Crypto.Hash"] = hash_mod
    sys.modules["Crypto.Hash.keccak"] = keccak_mod

try:
    import mnemonic  # noqa: F401
except ModuleNotFoundError:
    mn_mod = types.ModuleType("mnemonic")
    class _StubMnemonic:
        def __init__(self, lang):
            self.wordlist = [f"w{i}" for i in range(2048)]
    mn_mod.Mnemonic = _StubMnemonic
    sys.modules["mnemonic"] = mn_mod

_VAULT_PATH = Path(__file__).resolve().parents[1] / "agentlog" / "python" / "flyai_agent_log" / "vault.py"
_SPEC = importlib.util.spec_from_file_location("flyai_vault_mod", _VAULT_PATH)
vault = importlib.util.module_from_spec(_SPEC)
assert _SPEC and _SPEC.loader
_SPEC.loader.exec_module(vault)


def test_deposit_and_approve_reject_booleans_floats_and_out_of_range_eth_values():
    tok = vault.TOKENS["FLYAI"]
    assert vault.deposit_eth_tx(10**18)["value"] == 10**18
    for bad_amt in (True, False, 1.5, "100"):
        with pytest.raises(TypeError):
            vault.deposit_tx(tok, bad_amt)
        with pytest.raises(TypeError):
            vault.approve_tx(tok, bad_amt)
        with pytest.raises(TypeError):
            vault.deposit_eth_tx(bad_amt)
    for out_of_range in (-1, 1 << 256):
        with pytest.raises(ValueError):
            vault.deposit_eth_tx(out_of_range)


def test_address_and_bytes32_reject_whitespace_and_non_string_hex():
    spaced_addr = "0x" + " ".join(["11"] * 20)
    with pytest.raises(ValueError):
        vault.deposit_tx(spaced_addr, 100)
    spaced_b32 = "0x" + " ".join(["aa"] * 32)
    with pytest.raises(ValueError):
        vault.start_recovery_tx(spaced_b32)
    with pytest.raises(TypeError):
        vault.start_recovery_tx(12345)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        vault.deposit_eth_tx(100, vault="not-an-address")
