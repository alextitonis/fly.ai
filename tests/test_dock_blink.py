"""The dock blink reader on synthetic frames: the code, the angles, and what it refuses.

Real daylight numbers are not here. Those come from `python -m autonomy.blink_eval`.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "drone"))

from autonomy.beacon import fix_from  # noqa: E402
from autonomy.blink import (  # noqa: E402
    BIT_S,
    CODE,
    PERIOD,
    BlinkBeacon,
    BlinkReader,
    ForwardCamera,
    angles_to_pixel,
    blink_on,
    m_sequence,
    paint_lamp,
    pixel_to_angles,
)


def test_m_sequence_is_the_documented_code():
    bits = np.asarray(m_sequence(), np.int8)
    assert tuple(bits.tolist()) == CODE
    assert len(bits) == 31
    assert int(bits.sum()) == 16
    pm = np.where(bits == 1, 1.0, -1.0)
    auto = [int(round(np.dot(pm, np.roll(pm, k)))) for k in range(31)]
    assert auto[0] == 31
    assert auto[1:] == [-1] * 30
    # longest dark run is 4 bits, which is what the coast time is built around
    s = "".join(map(str, bits.tolist()))
    assert max(len(run) for run in (s + s).split("1") if run) == 4


def test_angles_match_beacon_geometry():
    cam = ForwardCamera()
    # The centre ray is the optical axis: no bearing, depression = the 30 degree tilt.
    b, d = pixel_to_angles(cam.cx, cam.cy, cam)
    assert abs(b) < 1e-9
    assert abs(d - cam.pitch) < 1e-9
    # Left in the picture is positive bearing, the same sign as beacon.Sighting.
    b_left, _ = pixel_to_angles(cam.cx - 40, cam.cy, cam)
    b_right, _ = pixel_to_angles(cam.cx + 40, cam.cy, cam)
    assert b_left > 0.05 and b_right < -0.05
    # Down the picture is a larger depression.
    _, d_down = pixel_to_angles(cam.cx, cam.cy + 40, cam)
    _, d_up = pixel_to_angles(cam.cx, cam.cy - 40, cam)
    assert d_down > cam.pitch > d_up
    # Round trip inside the frame. These are the angles fix_from consumes.
    for bearing in np.linspace(-0.5, 0.5, 7):
        for depression in np.linspace(0.15, 0.9, 6):
            px = angles_to_pixel(float(bearing), float(depression), cam)
            assert px is not None
            u, v = px
            if not (1 <= u < cam.width - 1 and 1 <= v < cam.height - 1):
                continue
            b2, d2 = pixel_to_angles(u, v, cam)
            assert abs(b2 - bearing) < 1e-6
            assert abs(d2 - depression) < 1e-6
    # A centre sighting is a fix beacon.fix_from will take: straight ahead, 30 degrees down.
    from autonomy.beacon import Sighting
    sight_b, sight_d = pixel_to_angles(cam.cx, cam.cy, cam)
    got = fix_from(Sighting(sight_b, sight_d, 0.0), 0.0, 6.5, np.zeros(2), 1.0, 0.01, 0.01, 0.01)
    assert got is not None
    rng = (6.5 - 1.0) / np.tan(np.radians(30))
    assert np.allclose(got[0], [-rng, 0.0], atol=1e-6)


def _scene(w, h, lamps, n, fps, rng, lamp_rate=1.0, t0=0.0):
    """lamps: list of (u, v, diameter, kind) kind in {code, steady, square, off}."""
    cam = ForwardCamera(w, h)
    reader = BlinkReader(cam)
    bg = rng.integers(30, 70, size=(h, w, 3), dtype=np.uint8)
    hits = []
    for i in range(n):
        t = i / fps
        frame = bg.copy()
        for u, v, diameter, kind in lamps:
            lit = False
            if kind == "code":
                lit = blink_on(t, t0=t0, rate=lamp_rate)
            elif kind == "steady":
                lit = True
            elif kind == "square":
                lit = (t * 4.0) % 1.0 < 0.5          # 4 Hz, one of light.py's rhythms
            if lit:
                paint_lamp(frame, u, v, diameter)
        hits.append((t, reader.observe(frame, t)))
    return reader, hits


def _locked_after(hits):
    return [(t, locks) for t, locks in hits if t >= PERIOD]


def test_code_is_read_and_fakes_are_not():
    rng = np.random.default_rng(211)
    w, h, fps = 160, 120, 25.0
    lamps = [
        (40.0, 40.0, 4.0, "code"),
        (100.0, 40.0, 6.0, "steady"),
        (40.0, 90.0, 5.0, "square"),
    ]
    n = int(2.3 * PERIOD * fps)
    reader, hits = _scene(w, h, lamps, n, fps, rng)
    locked = _locked_after(hits)
    assert locked, "the buffer never filled"
    assert any(locks for _, locks in locked), "the code was not accepted in the second cycle"
    for _, locks in locked:
        for lk in locks:
            assert np.hypot(lk.u - 40.0, lk.v - 40.0) < 2.0
            assert np.hypot(lk.u - 100.0, lk.v - 40.0) > 20.0
            assert np.hypot(lk.u - 40.0, lk.v - 90.0) > 20.0
    # One lamp, one rising edge, and it stays a sighting.
    assert reader.accept_events == 1
    cam = ForwardCamera(w, h)
    bearing, depression = pixel_to_angles(40.0, 40.0, cam)
    last = next(locks for _, locks in reversed(locked) if locks)
    assert abs(last[0].bearing - bearing) < 0.01
    assert abs(last[0].depression - depression) < 0.01
    from autonomy.beacon import Sighting
    assert isinstance(last[0].sighting(), Sighting)
    fix = fix_from(last[0].sighting(), 0.2, 8.0, np.array([1.0, 2.0]), 1.0, 0.02, 0.02, 0.02)
    assert fix is not None


def test_phase_and_one_percent_clock_still_read():
    rng = np.random.default_rng(7)
    w, h, fps = 160, 120, 25.0
    n = int(2.4 * PERIOD * fps)
    for t0, rate in ((0.47, 1.0), (0.0, 1.01), (0.2, 0.99)):
        reader, hits = _scene(w, h, [(80.0, 60.0, 3.0, "code")], n, fps, rng, lamp_rate=rate, t0=t0)
        # blink_on inside _scene uses t0 and rate only for kind==code via the arguments.
        locked = [locks for _, locks in _locked_after(hits) if locks]
        assert locked, f"missed t0={t0} rate={rate}"
        assert np.hypot(locked[-1][0].u - 80.0, locked[-1][0].v - 60.0) < 2.0
        assert reader.accept_events == 1


def test_ten_frames_a_second_still_reads():
    """2 frames a bit, the slow documented camera (the down camera is 10 fps)."""
    rng = np.random.default_rng(10)
    reader, hits = _scene(160, 120, [(70.0, 50.0, 5.0, "code")], int(2.5 * PERIOD * 10), 10.0, rng)
    locked = [locks for _, locks in _locked_after(hits) if locks]
    assert locked
    assert np.hypot(locked[-1][0].u - 70.0, locked[-1][0].v - 50.0) < 2.0


def test_random_flicker_and_complement_do_not_lock():
    rng = np.random.default_rng(99)
    w, h, fps = 160, 120, 25.0
    n = int(2.2 * PERIOD * fps)
    cam = ForwardCamera(w, h)
    # Complement of the code, and four random on/off patterns, none of them the code.
    for seed in range(4):
        local = np.random.default_rng(1000 + seed)
        reader = BlinkReader(cam)
        bg = rng.integers(30, 70, size=(h, w, 3), dtype=np.uint8)
        pattern = local.integers(0, 2, size=n)
        for i in range(n):
            t = i / fps
            frame = bg.copy()
            if pattern[i]:
                paint_lamp(frame, 80.0, 60.0, 6.0)
            reader.observe(frame, t)
        assert reader.accept_events == 0, f"random pattern {seed} was accepted"

    reader = BlinkReader(cam)
    bg = rng.integers(30, 70, size=(h, w, 3), dtype=np.uint8)
    for i in range(n):
        t = i / fps
        frame = bg.copy()
        if not blink_on(t):
            paint_lamp(frame, 80.0, 60.0, 6.0)
        reader.observe(frame, t)
    assert reader.accept_events == 0


def test_a_bright_code_keeps_its_slot_among_dimmer_lights():
    """One track slot. A dim lamp is on every frame; the dock code is brighter and blinks."""
    rng = np.random.default_rng(5)
    cam = ForwardCamera(160, 120)
    reader = BlinkReader(cam, max_tracks=1)
    bg = rng.integers(30, 50, size=(cam.height, cam.width, 3), dtype=np.uint8)
    fps = 25.0
    locked = False
    for i in range(int(2.3 * PERIOD * fps)):
        t = i / fps
        frame = bg.copy()
        paint_lamp(frame, 40.0, 40.0, 4.0, value=210)          # always on, dimmer
        if blink_on(t):
            paint_lamp(frame, 110.0, 70.0, 6.0, value=255)
        locks = reader.observe(frame, t)
        if t >= PERIOD and any(np.hypot(lk.u - 110.0, lk.v - 70.0) < 2.0 for lk in locks):
            locked = True
        if t >= PERIOD:
            for lk in locks:
                assert np.hypot(lk.u - 40.0, lk.v - 40.0) > 20.0
    assert locked
    assert reader.accept_events == 1


def test_read_returns_one_sighting_then_none():
    rng = np.random.default_rng(3)
    cam = ForwardCamera(96, 72)
    beacon = BlinkBeacon(cam)
    bg = rng.integers(30, 70, size=(cam.height, cam.width, 3), dtype=np.uint8)
    fps = 25.0
    seen = None
    for i in range(int(2.3 * PERIOD * fps)):
        t = i / fps
        frame = bg.copy()
        if blink_on(t):
            paint_lamp(frame, 48.0, 36.0, 4.0)
        beacon.push(frame, t)
        s = beacon.read()
        assert beacon.read() is None
        if t >= PERIOD and s is not None:
            seen = s
    assert seen is not None
    b, d = pixel_to_angles(48.0, 36.0, cam)
    assert abs(seen.bearing - b) < 0.02
    assert abs(seen.depression - d) < 0.02
    assert seen.t > PERIOD
    # BIT_S is the public rate the lamp and the reader share.
    assert abs(BIT_S - 0.2) < 1e-12


def test_moving_lamp_lock_reports_current_position():
    """A lock is the lamp's position at t, not its mid-window position. At
    10 px/s a median over the whole 6.2 s code window sat 37 px behind the
    lamp, and matching blobs against the frozen last position lost the track
    on the code's 0.8 s dark runs (8 px of travel, the whole gate)."""
    rng = np.random.default_rng(421)
    w, h, fps = 320, 240, 25.0
    cam = ForwardCamera(w, h)
    reader = BlinkReader(cam)
    bg = rng.integers(30, 70, size=(h, w, 3), dtype=np.uint8)
    speed = 10.0
    checked = 0
    for i in range(int(2.3 * PERIOD * fps)):
        t = i / fps
        u = 60.0 + speed * t
        frame = bg.copy()
        if blink_on(t):
            paint_lamp(frame, u, 120.0, 6.0)
        locks = reader.observe(frame, t)
        if t >= PERIOD:
            assert locks, f"moving lamp lost at t={t:.2f}"
            assert np.hypot(locks[0].u - u, locks[0].v - 120.0) < 3.0
            checked += 1
    assert checked > 0
    assert reader.accept_events == 1
