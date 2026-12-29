"""bench_flybrain's paste-into-PACKAGE.md table must say which path was timed."""
from __future__ import annotations

import importlib.util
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

def test_cuda_row_is_not_labelled_deterministic(monkeypatch):
    # deterministic=True changes only the CPU path (PACKAGE.md: CUDA already sums
    # row by row), so bench("cuda", deterministic=True) must not build a
    # "cuda deterministic" label for the paste-into-PACKAGE.md row.
    import numpy as np

    class Pool:
        def total_bytes(self):
            return 2**20

        def free_all_blocks(self):
            pass

    class XP:
        class cuda:
            @staticmethod
            def Device():
                return types.SimpleNamespace(synchronize=lambda: None)

        @staticmethod
        def get_default_memory_pool():
            return Pool()

    class FakeBrain:
        def __init__(self, device="cpu", seed=0, batch=1, deterministic=False):
            self.device, self.batch, self.n, self.xp = device, batch, 100, XP

        def step(self, inject=()):
            return np.array([], dtype=int)

        def reset(self, seed):
            pass

    flybrain = types.ModuleType("flybrain")
    flybrain.FlyBrain = FakeBrain
    monkeypatch.setitem(sys.modules, "flybrain", flybrain)
    cupy = types.ModuleType("cupy")
    cupy.get_default_memory_pool = lambda: Pool()
    monkeypatch.setitem(sys.modules, "cupy", cupy)

    assert bench.bench("cpu", 2, 1, [1], deterministic=True)["label"] == "cpu deterministic"
    assert bench.bench("cuda", 2, 1, [1], deterministic=True)["label"] == "cuda"
    assert bench.bench("cuda", 2, 1, [1])["label"] == "cuda"
