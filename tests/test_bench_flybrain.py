"""The bench table is pasted into PACKAGE.md, so a --deterministic run must say so in its row:
the deterministic path is much slower, and an unlabelled row reads as the default scatter."""
import importlib.util
import sys
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bench_flybrain.py"
spec = importlib.util.spec_from_file_location("bench_flybrain", SCRIPT)
bench_flybrain = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench_flybrain)


def _table_row(monkeypatch, capsys, *argv):
    def fake_bench(device, steps, warmup, batches, deterministic=False):
        return {"device": device, "deterministic": deterministic,
                "label": device + (" deterministic" if deterministic else ""),
                "load_s": 0.4, "first_step_s": 1.0, "low_ms": 34.0, "low_spikes": 100.0,
                "high_ms": 49.0, "high_spikes": 200.0,
                "batch_ms": {b: 10.0 * b for b in batches}, "peak_rss_mb": 900.0}

    monkeypatch.setattr(bench_flybrain, "bench", fake_bench)
    monkeypatch.setattr(bench_flybrain, "cpu_name", lambda: "Test CPU")
    monkeypatch.setattr(bench_flybrain, "versions",
                        lambda: {"python": "3.x", "flybrain": "0.2.0", "numpy": "2",
                                 "scipy": "1", "numba": "0.6"})
    monkeypatch.setattr(sys, "argv", ["bench_flybrain.py", "--device", "cpu", *argv])
    bench_flybrain.main()
    rows = [line for line in capsys.readouterr().out.splitlines() if line.startswith("| Test CPU")]
    assert len(rows) == 1
    return [cell.strip() for cell in rows[0].strip("|").split("|")]


def test_deterministic_run_is_labelled_in_the_table(monkeypatch, capsys):
    cells = _table_row(monkeypatch, capsys, "--deterministic", "--batches", "1,8")
    assert cells[1] == "cpu deterministic"


def test_default_run_keeps_the_plain_device_name(monkeypatch, capsys):
    cells = _table_row(monkeypatch, capsys, "--batches", "1,8")
    assert cells[1] == "cpu"
