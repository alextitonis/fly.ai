"""Replay cache behaviour with tiny recordings and a stand-in for the simulation."""
import gzip
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest


def record(folder, name, x=10):
    with gzip.open(folder / f"{name}.states.jsonl.gz", "wt", encoding="utf-8") as f:
        for attack in ("none", "punch"):
            state = {"phase": "fight", "you": {"x": 0, "actionable": True, "attack": attack},
                     "opp": {"x": x}}
            print(json.dumps({"state": state, "cmd": {"punch": attack == "none"}}), file=f)


@pytest.fixture
def replay_match(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "sshfighter"))
    import replay

    record(tmp_path, "match")
    calls = []

    def simulate(frames, brain, encoder, want, seed):
        calls.append(seed)
        x = frames[0]["state"]["opp"]["x"]
        trace = (encoder["cap"] + x + seed)[:, None]
        return {t: trace.copy() for t in want}

    monkeypatch.setattr(replay, "FlyBrain", SimpleNamespace)
    monkeypatch.setattr(replay, "replay", simulate)

    def run(cap=0.12345, average=False):
        encoder = replay.encoder_arrays([{"cap": cap}, {"cap": 0.4321}])
        matches = replay.replay_folder(str(tmp_path), encoder, "study", average=average)
        return matches[-1][3][0]

    return run, calls


@pytest.mark.parametrize("average", [False, True])
def test_cache_hit_keeps_fresh_trace_precision(replay_match, average):
    run, calls = replay_match
    fresh = run(average=average)
    cached = run(average=average)
    assert calls == [0]
    np.testing.assert_array_equal(cached, fresh, strict=True)


def test_changed_encoder_replays_even_with_same_cache_key(replay_match):
    run, calls = replay_match
    original = run()
    changed = run(cap=0.5)
    assert calls == [0, 0]
    assert original[0, 0] != changed[0, 0]
    np.testing.assert_array_equal(run(cap=0.5), changed)
    assert calls == [0, 0]


def test_replaced_recording_with_same_press_times_replays(tmp_path, replay_match):
    run, calls = replay_match
    run()
    record(tmp_path, "match", x=15)
    assert run()[0, 0] == pytest.approx(15.12345)
    assert calls == [0, 0]


def test_adding_an_earlier_match_changes_the_seed(tmp_path, replay_match):
    run, calls = replay_match
    run()
    record(tmp_path, "earlier")
    assert run()[0, 0] == pytest.approx(11.12345)
    assert calls == [0, 0, 1]


def test_unversioned_float16_cache_is_rebuilt(tmp_path, replay_match):
    run, calls = replay_match
    cache = tmp_path / "replay" / "study"
    cache.mkdir(parents=True)
    np.savez_compressed(cache / "match.npz", t=[0], X=np.zeros((1, 2, 1), np.float16))
    assert run()[0, 0] == pytest.approx(10.12345)
    assert calls == [0]


def test_changed_selection_rebuilds_even_an_empty_trace_set(replay_match, monkeypatch, tmp_path):
    run, calls = replay_match
    import replay

    with monkeypatch.context() as context:
        context.setattr(replay, "press_moments", lambda frames: [])
        encoder = replay.encoder_arrays([{"cap": 0.12345}, {"cap": 0.4321}])
        for _ in range(2):
            matches = replay.replay_folder(str(tmp_path), encoder, "study")
            assert matches[0][3] == {}
    assert calls == [0]
    assert run()[0, 0] == pytest.approx(10.12345)
    assert calls == [0, 0]
