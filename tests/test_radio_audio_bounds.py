import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from radio.audio import Voice, silence_bytes


def test_nan_or_inf_envelope_does_not_poison_voice_level():
    rng = np.random.default_rng(42)
    voice = Voice(pitch=1.0, tone=1.0)
    bad = np.array([1.0, float("nan"), float("inf"), float("-inf"), -2.0], dtype=np.float32)
    pcm_bad = voice.synthesize(bad, dt=0.02, sample_rate=22050, noise=0.02, rng=rng)
    assert pcm_bad.dtype == np.int16
    assert len(pcm_bad) == round(5 * 0.02 * 22050)
    assert np.isfinite(voice.level)
    assert np.isfinite(voice.phase)

    clean = np.full(5, 2.0, dtype=np.float32)
    pcm_after = voice.synthesize(clean, dt=0.02, sample_rate=22050, noise=0.02, rng=rng)
    assert np.abs(pcm_after).max() > 0


def test_negative_noise_and_non_positive_timing_do_not_raise():
    rng = np.random.default_rng(7)
    voice = Voice()
    pcm = voice.synthesize(np.ones(4, np.float32), dt=0.02, sample_rate=8000, noise=-0.5, rng=rng)
    assert len(pcm) == round(4 * 0.02 * 8000)
    assert len(voice.synthesize(np.ones(4, np.float32), dt=0.0, sample_rate=8000, noise=0.01, rng=rng)) == 0
    assert len(voice.synthesize(np.ones(4, np.float32), dt=-0.02, sample_rate=8000, noise=0.01, rng=rng)) == 0
    assert silence_bytes(-0.02, 5, 22050) == b""
    assert silence_bytes(0.02, -5, 22050) == b""
    assert silence_bytes(0.02, float("inf"), 22050) == b""
    assert silence_bytes(0.02, 5, float("inf")) == b""
    assert silence_bytes(float("nan"), 5, 22050) == b""
    assert silence_bytes(0.02, float("nan"), 22050) == b""
    assert silence_bytes(1e308, 10, 22050) == b""
    assert len(voice.synthesize(np.ones(4, np.float32), dt=1e308, sample_rate=8000, noise=0.01, rng=rng)) == 0
