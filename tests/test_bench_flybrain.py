"""scripts/bench_flybrain.py refuses counts that cannot measure anything, before
loading the brain: --steps 0, a negative --warmup, and empty/non-positive
--batches entries used to crash after the load (or silently skip the warmup)."""
import importlib.util
import sys
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "bench_flybrain", Path(__file__).resolve().parent.parent / "scripts" / "bench_flybrain.py")
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)


@pytest.mark.parametrize("argv", [
    ["--steps", "0"],
    ["--steps", "-1"],
    ["--warmup", "-1"],
    ["--batches", ""],
    ["--batches", "1,,8"],
    ["--batches", "0"],
    ["--batches", "1,-8"],
    ["--batches", "one,8"],
])
def test_bench_refuses_unmeasurable_counts(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["bench_flybrain.py", *argv])
    with pytest.raises(SystemExit) as exc:
        bench.main()
    assert exc.value.code == 2
