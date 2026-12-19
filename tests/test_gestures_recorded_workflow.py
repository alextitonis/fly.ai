"""Regression tests: the recorded-clips workflow (record -> measure --clips) fails clearly, never hangs.

  - record(): a camera that stops delivering frames mid-gesture spun the
    capture loop forever; it now says so after 3 s without a frame.
  - recorded(): an empty folder, a stray .npz, a wrong frame shape or an
    unknown gesture died later with a bare KeyError/IndexError; each now
    names the folder or file.
  - the train/test split: a single take (record --takes 1) or a partial last
    take held out every clip and trained on an empty set; _take_split holds
    out the last take then, and refuses a single take up front.

gestures.py imports cv2 and the fly brain at module level, so this pulls
record()/recorded()/_take_split() out of the source (as test_choose_hue_wrap
does) with a stub cv2 and a fake clock (each time() call advances 0.1 s).
"""
from __future__ import annotations

import ast
import threading
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

GESTURES = ["still", "swipe left", "swipe right", "swipe up", "swipe down", "push", "pull"]
W, H, FPS, FRAMES = 64, 48, 25, 30
_source = (Path(__file__).resolve().parent.parent / "drone" / "gestures.py").read_text()


class _Clock:
    def __init__(self):
        self.t = 0.0

    def time(self):
        self.t += 0.1
        return self.t


def _cv2(camera_ok: bool):
    class Cam:
        def isOpened(self):
            return True

        def read(self):
            return (True, np.zeros((H, W, 3), np.uint8)) if camera_ok else (False, None)

        def release(self):
            pass

    return SimpleNamespace(
        VideoCapture=lambda i: Cam(),
        flip=lambda f, c: f,
        cvtColor=lambda f, c: f[:, :, 0],
        resize=lambda f, wh, interpolation=None: np.zeros((wh[1], wh[0]), np.uint8),
        putText=lambda *a: None,
        imshow=lambda *a: None,
        waitKey=lambda *a: 0,
        destroyAllWindows=lambda: None,
        COLOR_BGR2GRAY=6,
        INTER_AREA=3,
    )


def _load(out_dir: Path, camera_ok: bool = True):
    tree = ast.parse(_source)
    body = [n for n in tree.body if isinstance(n, ast.FunctionDef)
            and n.name in ("record", "recorded", "_take_split")]
    ns = {"np": np, "cv2": _cv2(camera_ok), "time": _Clock(), "Path": Path,
          "GESTURES": GESTURES, "W": W, "H": H, "FPS": FPS, "FRAMES": FRAMES, "OUT": out_dir}
    exec(compile(ast.Module(body=body, type_ignores=[]), "gestures", "exec"), ns)
    return ns


def _write_clips(folder: Path, takes: list[int], shape=(FRAMES, H, W), gesture=None):
    folder.mkdir(parents=True, exist_ok=True)
    for i, take in enumerate(takes):
        g = gesture or GESTURES[i % len(GESTURES)]
        np.savez_compressed(folder / f"{take:03d}_{i}.npz",
                            frames=np.zeros(shape, np.uint8), gesture=g, take=take)


def test_record_gives_up_when_the_camera_dies(tmp_path):
    ns = _load(tmp_path, camera_ok=False)
    box: dict = {}

    def go():
        try:
            ns["record"](SimpleNamespace(takes=1, camera=0))
        except BaseException as exc:  # noqa: BLE001
            box["error"] = exc

    thread = threading.Thread(target=go, daemon=True)
    thread.start()
    thread.join(10.0)
    assert not thread.is_alive(), "record hung on a dead camera"
    assert isinstance(box.get("error"), SystemExit)
    assert "camera stopped delivering frames" in str(box["error"])


def test_record_still_saves_a_take(tmp_path):
    ns = _load(tmp_path, camera_ok=True)
    ns["record"](SimpleNamespace(takes=1, camera=0))
    files = sorted((tmp_path / "my_hand").glob("*.npz"))
    assert len(files) == len(GESTURES)
    assert all(np.load(f)["frames"].shape == (FRAMES, H, W) for f in files)


def test_recorded_empty_folder_says_so(tmp_path):
    ns = _load(tmp_path)
    with pytest.raises(SystemExit, match="no recordings"):
        ns["recorded"](tmp_path, 0)


def test_recorded_names_a_bad_file(tmp_path):
    ns = _load(tmp_path)
    _write_clips(tmp_path, [0], shape=(10, H, W))
    with pytest.raises(SystemExit, match=r"frames are \(10, 48, 64\)"):
        ns["recorded"](tmp_path, 0)

    _write_clips(tmp_path, [0], gesture="wave")
    with pytest.raises(SystemExit, match="not one of"):
        ns["recorded"](tmp_path, 0)


def test_take_split_holds_out_the_last_third(tmp_path):
    ns = _load(tmp_path)
    takes = np.array([t for t in range(12) for _ in range(7)])
    test = ns["_take_split"](takes)
    assert int((~test).sum()) == 56 and int(test.sum()) == 28
    assert set(takes[test]) == {8, 9, 10, 11}


def test_take_split_partial_last_take_keeps_a_train_set(tmp_path):
    ns = _load(tmp_path)
    test = ns["_take_split"](np.array([0] * 7 + [1]))
    assert int((~test).sum()) == 7 and int(test.sum()) == 1


def test_take_split_single_take_says_so(tmp_path):
    ns = _load(tmp_path)
    with pytest.raises(SystemExit, match="single take"):
        ns["_take_split"](np.zeros(7, int))
