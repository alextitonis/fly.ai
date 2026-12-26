"""Export Fly Radio for the website: the shows, the stimulus contexts, the wing motor neurons and the caption
readout as one small JSON the browser radio (world/radio.html) loads. The brain itself is the same
`flybrain export --web` files the Simulation page already serves (/simulation/connectome/).

    python radio/export_web.py            # writes world/src/radio/radio.json (bundled into the page)

Re-run it whenever radio/channels.py, flytalk.CONTEXTS / WING_MN or the cached readout (radio/model/) change.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import numpy as np  # noqa: E402

import channels  # noqa: E402
import decode  # noqa: E402
from flytalk import CONTEXTS, NAMES, WING_MN, windows  # noqa: E402

OUT = HERE.parent / "world" / "src" / "radio" / "radio.json"


def main() -> None:
    meta = json.loads(decode.META_PATH.read_text())
    d = np.load(decode.READOUT_PATH, allow_pickle=False)
    def _num(v):
        return not isinstance(v, bool) and isinstance(v, (int, float)) and v == v and v not in (float("inf"), float("-inf"))
    try:
        raw_dt, rest, cv = meta["fingerprint"]["dt"], meta["rest"], meta["cv_score"]
        arrs = {k: d[k] for k in ("P", "mu", "sd", "w", "b")}
    except (KeyError, TypeError, IndexError):
        raise ValueError(f"readout meta/arrays missing fingerprint.dt, rest, cv_score or P/mu/sd/w/b: {meta!r}") from None
    if (not _num(raw_dt) or raw_dt <= 0 or not _num(rest) or not _num(cv)
            or any(not isinstance(a, np.ndarray) or a.dtype == bool
                   or not np.issubdtype(a.dtype, np.number) or not np.all(np.isfinite(a)) for a in arrs.values())
            or arrs["P"].ndim != 2 or 0 in arrs["P"].shape):
        raise ValueError(f"readout needs positive finite dt, finite rest/cv_score and finite numeric P/mu/sd/w/b, not dt={raw_dt!r}, rest={rest!r}, cv={cv!r}")
    dt = float(raw_dt)
    steps = windows(dt)[1]
    if isinstance(steps, bool) or not isinstance(steps, int) or steps <= 0:
        raise ValueError(f"caption window steps must be a positive int, not {steps!r}")
    P = arrs["P"]
    if P.shape[0] != steps:
        raise SystemExit(f"readout expects {P.shape[0]} features, the caption window is {steps} steps")
    channels.assign_columns()
    out = {
        "dt": dt,
        "caption_steps": steps,
        "caption_every_s": 2.0,
        "contexts": {name: [{"types": list(types), "amount": amount} for types, amount in CONTEXTS[name]] for name in NAMES},
        "names": NAMES,
        "wing_mn": WING_MN,
        "rest": float(meta["rest"]),
        "readout": {"mu": d["mu"].astype(float).round(6).tolist(), "P": P.astype(float).round(6).tolist(),
                    "sd": d["sd"].astype(float).round(6).tolist(), "w": d["w"].astype(float).round(6).tolist(),
                    "b": np.atleast_1d(d["b"]).astype(float).round(6).tolist(), "cv_score": float(meta["cv_score"]),
                    "trained_at": meta.get("trained_at")},
        "shows": [{"id": s.id, "name": s.name, "tagline": s.tagline, "noise": s.noise,
                   "turn_seconds": list(s.turn_seconds) if s.turn_seconds else None,
                   "cast": [{"role": m.role, "name": m.name, "context": m.context, "pitch": m.pitch, "tone": m.tone}
                            for m in s.cast]} for s in channels.SHOWS],
    }
    try:
        payload = json.dumps(out, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError):
        raise ValueError("radio export is not finite JSON (check contexts, wing_mn and shows)") from None
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(payload)
    print(f"wrote {OUT} ({OUT.stat().st_size / 1000:.1f} KB): {len(out['shows'])} shows, readout {P.shape}")


if __name__ == "__main__":
    main()
