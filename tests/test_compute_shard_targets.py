"""Regression tests for mine/python/flyai_compute/data.py target encoding under NumPy 2.x."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

COMPUTE_DIR = Path(__file__).resolve().parent.parent / "mine" / "python"
if str(COMPUTE_DIR) not in sys.path:
    sys.path.insert(0, str(COMPUTE_DIR))

from flyai_compute import Fleet, mlp  # noqa: E402
from flyai_compute.data import decode_shard, encode_shard, label_classes  # noqa: E402


def test_numpy_integer_scalar_sequence_encodes_as_class_labels() -> None:
    """In NumPy 2.x isinstance(np.int64(0), int) is False; sequences of numpy integer
    scalars (e.g. list(y_arr)) must still infer class count and encode y_kind=0 labels."""
    x = [[1.0, 2.0], [3.0, 4.0], [5.0, 6.0], [7.0, 8.0]]
    y = list(np.array([0, 2, 1, 0], dtype=np.int64))

    assert label_classes(y) == 3
    shard = decode_shard(encode_shard(x, y))
    assert shard["y_kind"] == 0
    assert shard["y_dim"] == 3
    assert shard["y"] == [0, 2, 1, 0]

    uploads: list[bytes] = []
    local = Fleet(server="http://localhost", admin_token="local")
    local.upload = lambda b: uploads.append(b) or "h"
    local._start = lambda spec, wallet, order: spec
    local.train(mlp([2, 4, 3]), x, y, shards=2)
    assert [(decode_shard(b)["y_kind"], decode_shard(b)["y_dim"]) for b in uploads] == [(0, 3), (0, 3)]


def test_list_of_numpy_rows_encodes_multi_output_regression_targets() -> None:
    """A Python list of 1-D numpy target rows must encode as multi-output floats rather than raising TypeError."""
    x = [[1.0, 2.0], [3.0, 4.0]]
    y = [np.array([0.25, -0.5], dtype=np.float32), np.array([1.5, 2.0], dtype=np.float32)]

    assert label_classes(y) is None
    shard = decode_shard(encode_shard(x, y))
    assert shard["y_kind"] == 1
    assert shard["y_dim"] == 2
    assert np.allclose(shard["y"], [[0.25, -0.5], [1.5, 2.0]])


def test_bool_list_stays_class_labels() -> None:
    d = decode_shard(encode_shard([[1.0], [2.0]], [True, False]))
    assert (d["y_kind"], d["y"]) == (0, [1, 0])


def test_nonobject_json_error_body_still_raises_api_error() -> None:
    import io
    import urllib.error
    import urllib.request

    from flyai_compute.client import ApiError

    local = Fleet(server="http://localhost")
    real = urllib.request.urlopen
    for body in (b'["boom"]', b'"boom"', b"42", b'{"error": "desk is down"}', b"plain boom"):
        def boom(req, timeout=None, body=body):
            raise urllib.error.HTTPError(req.full_url, 502, "Bad Gateway", {}, io.BytesIO(body))

        urllib.request.urlopen = boom  # type: ignore[misc]
        try:
            local.config()
        except ApiError as e:
            assert e.status == 502 and any(x in str(e) for x in ("boom", "desk is down", "42"))
        else:
            raise AssertionError(f"error body {body!r} did not raise ApiError")
        finally:
            urllib.request.urlopen = real  # type: ignore[misc]
