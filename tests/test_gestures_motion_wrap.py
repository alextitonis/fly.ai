"""Regression test: gestures.motion's correlators must not wrap around the picture edge.

motion() shifted one Reichardt arm with np.roll, so the correlator at the
right edge multiplied transients from the left edge (and vice versa, and
vertically). A hand approaching the camera touches both edges in the same
frames, and the old code invented motion on the wrong side of the picture:
on a synthetic push clip its raw correlator read leftward energy 1.71 at the
right-edge columns (where the edge only expands rightward) and inflated
rightward there by 18%; after pooling that is up to 0.14 of full scale,
~0.32 V on a T4/T5 neuron against a 0.8 V cap.

gestures.py imports cv2 and the fly brain at module level, so this pulls
motion() and its _shift() helper out of the source (as test_choose_hue_wrap
does) with a numpy GaussianBlur standing in for cv2's.
"""
from __future__ import annotations

import ast
from pathlib import Path

import numpy as np

W, H = 64, 48


def _gauss_blur(img, ksize, sigma):
    """cv2.GaussianBlur(img, (0, 0), sigma): separable, reflect-101 borders."""
    r = int(np.ceil(3 * sigma))
    x = np.arange(-r, r + 1)
    k = np.exp(-x * x / (2 * sigma * sigma))
    k /= k.sum()

    def conv(a, axis):
        pad = np.pad(a, [(r, r) if i == axis else (0, 0) for i in range(a.ndim)], mode="reflect")
        out = np.zeros_like(a)
        for i, wgt in enumerate(k):
            sl = [slice(None)] * a.ndim
            sl[axis] = slice(i, i + a.shape[axis])
            out += wgt * pad[tuple(sl)]
        return out

    return conv(conv(img, 0), 1)


class _Cv2:
    GaussianBlur = staticmethod(_gauss_blur)


_source = (Path(__file__).resolve().parent.parent / "drone" / "gestures.py").read_text()
_tree = ast.parse(_source)
_body = [n for n in _tree.body if isinstance(n, ast.FunctionDef) and n.name in ("motion", "_shift")]
_ns = {"np": np, "cv2": _Cv2, "W": W, "H": H, "POOL": 5.0, "MOTION_FLOOR": 4e-4}
exec(compile(ast.Module(body=_body, type_ignores=[]), "gestures.motion", "exec"), _ns)
motion, _shift = _ns["motion"], _ns["_shift"]


def _push(horizontal: bool, T: int = 30) -> np.ndarray:
    """A hand approaching: a bright rect growing 2 px/frame until it touches both edges."""
    fr = np.full((T, H, W), 0.2, np.float32)
    for t in range(T):
        if horizontal:
            half = 8 + 2 * t
            fr[t, 14:34, max(0, 32 - half):min(W, 32 + half)] = 0.9
        else:
            half = 6 + 2 * t
            fr[t, max(0, 24 - half):min(H, 24 + half), 22:42] = 0.9
    return fr


def test_shift_does_not_wrap():
    b = np.array([[1.0, 2.0, 3.0, 4.0]])
    assert _shift(b, 2, axis=1).tolist() == [[3.0, 4.0, 0.0, 0.0]]
    assert _shift(b.T, 1, axis=0).ravel().tolist() == [2.0, 3.0, 4.0, 0.0]


def test_push_has_no_ghost_at_the_far_edge():
    m = motion(_push(horizontal=True))
    leftward_at_right_edge = float(m[:, :, 1][:, :, :, W - 4:].sum())
    rightward_at_right_edge = float(m[:, :, 0][:, :, :, W - 4:].sum())
    # the right edge only ever expands rightward; the old roll invented leftward here
    assert leftward_at_right_edge < 0.01 * max(rightward_at_right_edge, 1.0)
    assert rightward_at_right_edge > 0


def test_push_vertical_has_no_ghost_at_the_far_edge():
    m = motion(_push(horizontal=False))
    upward_at_bottom_edge = float(m[:, :, 2][:, :, H - 4:, :].sum())
    downward_at_bottom_edge = float(m[:, :, 3][:, :, H - 4:, :].sum())
    assert upward_at_bottom_edge < 0.01 * max(downward_at_bottom_edge, 1.0)
    assert downward_at_bottom_edge > 0


def test_mid_frame_motion_reads_its_direction():
    fr = np.full((30, H, W), 0.2, np.float32)
    for t in range(30):
        fr[t, 18:30, 10 + t:18 + t] = 0.9
    m = motion(fr)
    assert float(m[:, :, 0].sum()) > 1000      # rightward
    assert float(m[:, :, 1].sum()) == 0.0      # and no leftward anywhere
