"""Tests that photoreceptor eye drive is plotted at true azimuth in vision.ipynb."""
import json
from pathlib import Path
from types import SimpleNamespace

import matplotlib.pyplot as plt
import numpy as np
from flybrain import Blob, Eyes


def test_right_target():
    root = Path(__file__).resolve().parents[1] / "notebooks"
    nb = json.loads((root / "vision.ipynb").read_text(encoding="utf-8"))
    az = np.array([1., .5, 0., -.5, -1., .5, .5, .5, .5, .5])
    env = dict(np=np, plt=plt, az=az, Blob=Blob, Eyes=Eyes, brain=SimpleNamespace(dt=.02))
    exec("".join(nb["cells"][5]["source"]).split("plt.show()")[0], env)
    ax = env["axes"][3]
    if ax.images:
        im = ax.images[0]
        data = im.get_array()
        edges = np.linspace(*im.get_extent()[2:], len(data) + 1)
    else:
        mesh = ax.collections[0]
        edges = mesh.get_coordinates()[:, 0, 1]
        data = mesh.get_array().reshape(len(edges) - 1, -1)
    dark = np.flatnonzero(data[:, 50] == 0)
    lo, hi = edges[dark[0]], edges[dark[-1] + 1]
    plt.close(env["fig"])
    print(lo, hi, (lo + hi) / 2)
    assert np.isclose((lo + hi) / 2, .5)
