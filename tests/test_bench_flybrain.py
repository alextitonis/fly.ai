"""bench_flybrain's paste-into-PACKAGE.md table must say which path was timed."""
from __future__ import annotations

import importlib.util
import platform
import sys
import types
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
        # Every column a distinct value: with only the label asserted, the
        # low/high (or load/first-step) columns could be swapped in the
        # printed row and this test still passed. The label itself is
        # bench()'s job and is checked against the real bench() below --
        # supplying it here cannot catch bench() building it wrong.
        return {"device": device, "deterministic": deterministic,
                "label": device + (" deterministic" if deterministic else ""),
                "load_s": 1.0, "first_step_s": 0.5, "low_ms": 2.0, "low_spikes": 10,
                "high_ms": 3.0, "high_spikes": 20,
                "batch_ms": {b: 4.0 for b in batches}, "peak_rss_mb": 100.0}

    monkeypatch.setattr(bench, "bench", fake_bench)
    monkeypatch.setattr(sys, "argv", ["bench_flybrain.py", "--device", "cpu",
                                      "--batches", "1", "--deterministic"])
    bench.main()
    row = [line for line in capsys.readouterr().out.splitlines()
           if line.startswith("| TestCPU")][0]
    assert row == (f"| TestCPU, {platform.system()} {platform.release()} "
                   "| cpu deterministic | 4 | 1.0 | 0.50 | 2.00 (10 spk) "
                   "| 3.00 (20 spk) | 4.00 | 100 MB RAM "
                   "| flybrain 1, numpy 2, numba 1 |")


def test_bench_builds_the_deterministic_label(monkeypatch):
    # The row test above fakes bench(), label included, so it cannot see
    # bench() itself dropping "deterministic" from the label it builds.
    # Run the real bench() on a stub brain: no data, no timing assertions.
    import numpy as np

    class FakeBrain:
        def __init__(self, device="cpu", seed=0, batch=1, deterministic=False):
            self.device, self.batch, self.n = device, batch, 100

        def step(self, inject=()):
            return np.empty(0, dtype=np.int64)

        def reset(self, seed):
            pass

    flybrain = types.ModuleType("flybrain")
    flybrain.FlyBrain = FakeBrain
    monkeypatch.setitem(sys.modules, "flybrain", flybrain)
    monkeypatch.setattr(bench, "peak_rss_mb", lambda: 100.0)

    det = bench.bench("cpu", steps=2, warmup=1, batches=[1, 8], deterministic=True)
    assert det["label"] == "cpu deterministic" and det["deterministic"] is True
    assert sorted(det["batch_ms"]) == [1, 8]
    plain = bench.bench("cpu", steps=2, warmup=1, batches=[1])
    assert plain["label"] == "cpu" and plain["deterministic"] is False
