"""The reservoir bench summary is the result a reader quotes: an exact tie for the best
mean must not name the first network as winner, and a one-seed run (--seeds 1) has no
sd or paired t to report, so those cells say "-" instead of nan."""
import importlib.util
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bench_reservoir.py"
spec = importlib.util.spec_from_file_location("bench_reservoir", SCRIPT)
bench_reservoir = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench_reservoir)


def test_a_tied_best_mean_names_every_tied_network():
    means = {"connectome": 0.5, "weight-shuffle": 0.5, "rewired": 0.4, "erdos-renyi": 0.3}
    assert bench_reservoir.winner_label(means) == "tie (connectome, weight-shuffle)"


def test_a_clear_best_mean_still_names_that_network():
    means = {"connectome": 0.5, "weight-shuffle": 0.4, "rewired": 0.4, "erdos-renyi": 0.3}
    assert bench_reservoir.winner_label(means) == "connectome"


def test_one_seed_reports_no_sd_instead_of_nan():
    assert bench_reservoir.mean_sd([0.5]) == "0.500 ± -"
    assert bench_reservoir.mean_sd([0.4, 0.6]) == "0.500 ± 0.141"


def test_one_seed_reports_no_paired_t_instead_of_nan(capsys):
    bench_reservoir.report_paired("digits", "connectome", "rewired", [0.5], [0.4])
    out = capsys.readouterr().out
    assert "paired t=-, two-sided p=-" in out
    assert "nan" not in out
