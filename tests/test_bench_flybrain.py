"""bench_flybrain's paste-into-PACKAGE.md table must say which path was timed."""
from __future__ import annotations

import importlib.util
import sys
import types

import pytest
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "bench_flybrain.py"
_spec = importlib.util.spec_from_file_location("bench_flybrain", _SCRIPT)
bench = importlib.util.module_from_spec(_spec)
sys.modules["bench_flybrain"] = bench
_spec.loader.exec_module(bench)


def test_deterministic_row_is_labelled_deterministic(monkeypatch, capsys):
    # --deterministic times a different (slower, thread-independent) path, but
    # the Markdown row used r["device"] instead of the r["label"] bench()
    # builds, so a pasted deterministic row read as the default scatter path.
    monkeypatch.setitem(sys.modules, "numba",
                        types.SimpleNamespace(get_num_threads=lambda: 4))
    flybrain = types.ModuleType("flybrain")
    flybrain.cuda_available = lambda: False
    monkeypatch.setitem(sys.modules, "flybrain", flybrain)
    monkeypatch.setattr(bench, "cpu_name", lambda: "TestCPU")
    monkeypatch.setattr(bench, "versions", lambda: {
        "python": "3", "flybrain": "1", "numpy": "2", "scipy": "1", "numba": "1"})

    def fake_bench(device, steps, warmup, batches, deterministic=False):
        return {"device": device, "deterministic": deterministic,
                "label": device + (" deterministic" if deterministic else ""),
                "load_s": 1.0, "first_step_s": 0.5, "low_ms": 2.0, "low_spikes": 10,
                "high_ms": 3.0, "high_spikes": 20,
                "batch_ms": {b: 2.0 for b in batches}, "peak_rss_mb": 100.0}

    monkeypatch.setattr(bench, "bench", fake_bench)
    monkeypatch.setattr(sys, "argv", ["bench_flybrain.py", "--device", "cpu",
                                      "--batches", "1", "--deterministic"])
    bench.main()
    row = [line for line in capsys.readouterr().out.splitlines()
           if line.startswith("| TestCPU")][0]
    assert "| cpu deterministic |" in row


@pytest.mark.parametrize("argv", [
    ["--steps", "0"], ["--steps", "-1"], ["--warmup", "-1"],
    ["--batches", "0"], ["--batches", "1,-8"], ["--batches", ""],
    ["--batches", "1,,8"],
])
def test_bad_timing_arguments_are_refused_before_benching(monkeypatch, argv):
    # A bad --steps/--warmup/--batches used to be found only after the brain
    # was loaded: ZeroDivisionError, a nan table row, a silently skipped
    # warmup, or a crash dividing by batch 0.
    monkeypatch.setattr(bench, "bench",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("benched")))
    monkeypatch.setattr(sys, "argv", ["bench_flybrain.py", *argv])
    with pytest.raises(SystemExit):
        bench.main()
