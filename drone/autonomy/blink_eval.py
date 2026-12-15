"""Run the dock-light reader on real daylight clips and print the measured numbers.

From drone/:

    python -m autonomy.blink_eval
    python -m autonomy.blink_eval --cache ~/.cache/fly-ai-dock-blink

Clips are downloaded from Wikimedia Commons into the cache (not the repo). Each frame is
scaled to the forward camera, 640 x 480, at at most 25 fps, which is the camera rate in
light.py. The no-lamp pass is the false-accept measurement: new accepts per minute (a
lock turning on) and frames that carry a sighting per minute. Minutes are frames divided
by the output frame rate. Two further passes paint the blink code on as a white disk,
eight diameters at once, then again with the diameters moved four places along, so a size
is not tied to one spot in the picture. A hit, counted only after the first code period,
is an accepted lock within 3 px of that disk's centre. Decode time is wall time inside
BlinkReader.observe, not ffmpeg, averaged over every frame of all three passes.

--only and --seconds cut the run short. The numbers in drone/README.md are a full run,
with neither flag. The script checks each file's Commons licence and byte size before
reading it, and stops if either has changed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

from .blink import BIT_S, CODE, PERIOD, BlinkReader, ForwardCamera, blink_on, paint_lamp


class _SingleValueAction(argparse.Action):
    """Store a scalar option, rejecting a repeated occurrence.

    Plain ``argparse`` silently keeps the last value when a scalar
    option is given twice, so a duplicated flag (for example from a
    copied command line) would quietly discard the first value
    instead of failing closed like the rest of this CLI.
    """

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        seen = getattr(namespace, "_single_value_options_seen", None)
        if seen is None:
            seen = set()
            namespace._single_value_options_seen = seen
        if self.dest in seen:
            parser.error(f"argument {option_string}: may only be given once")
        seen.add(self.dest)
        setattr(namespace, self.dest, values)


# MATCH_PX lives here: a hit is the lamp's own centre, not a neighbour.
MATCH_PX = 3.0
SIZES = (1, 2, 3, 4, 6, 8, 12, 16)
# Far enough apart that two disks never share a track (the gate is 8 px).
POSITIONS = (
    (70.0, 36.0),
    (230.0, 48.0),
    (400.0, 40.0),
    (570.0, 52.0),
    (90.0, 200.0),
    (250.0, 220.0),
    (430.0, 190.0),
    (575.0, 240.0),
)

# Licence strings are the Commons extmetadata values, copied exactly.
CLIPS = (
    {
        "slug": "alicante",
        "title": "File:Walking in ALICANTE - Spain - 4K 60fps (UHD).webm",
        "page": "https://commons.wikimedia.org/wiki/File:Walking_in_ALICANTE_-_Spain_-_4K_60fps_(UHD).webm",
        "url": "https://upload.wikimedia.org/wikipedia/commons/f/f9/Walking_in_ALICANTE_-_Spain_-_4K_60fps_%28UHD%29.webm",
        "bytes": 2153533688,
        "licence_short": "CC BY 3.0",
        "licence": "Creative Commons Attribution 3.0",
        "licence_url": "https://creativecommons.org/licenses/by/3.0",
        "artist": "POPtravel",
    },
    {
        "slug": "fontainebleau",
        "title": "File:Forêt de Fontainebleau - Arbonne-la-Forêt - Drone.webm",
        "page": "https://commons.wikimedia.org/wiki/File:For%C3%AAt_de_Fontainebleau_-_Arbonne-la-For%C3%AAt_-_Drone.webm",
        "url": "https://upload.wikimedia.org/wikipedia/commons/5/51/For%C3%AAt_de_Fontainebleau_-_Arbonne-la-For%C3%AAt_-_Drone.webm",
        "bytes": 45524076,
        "licence_short": "CC BY 3.0",
        "licence": "Creative Commons Attribution 3.0",
        "licence_url": "https://creativecommons.org/licenses/by/3.0",
        "artist": "filmaviator",
    },
    {
        "slug": "hyrcanian",
        "title": "File:In the Middle Of Hyrcanian Forests Of Iran.webm",
        "page": "https://commons.wikimedia.org/wiki/File:In_the_Middle_Of_Hyrcanian_Forests_Of_Iran.webm",
        "url": "https://upload.wikimedia.org/wikipedia/commons/4/44/In_the_Middle_Of_Hyrcanian_Forests_Of_Iran.webm",
        "bytes": 163998245,
        "licence_short": "CC BY 3.0",
        "licence": "Creative Commons Attribution 3.0",
        "licence_url": "https://creativecommons.org/licenses/by/3.0",
        "artist": "Reza Rafizadeh",
    },
    {
        "slug": "beach",
        "title": "File:Aerial view of sand beach. Top view sea waves. Drone footage.webm",
        "page": "https://commons.wikimedia.org/wiki/File:Aerial_view_of_sand_beach._Top_view_sea_waves._Drone_footage.webm",
        "url": "https://upload.wikimedia.org/wikipedia/commons/c/c6/Aerial_view_of_sand_beach._Top_view_sea_waves._Drone_footage.webm",
        "bytes": 26381662,
        "licence_short": "CC BY 3.0",
        "licence": "Creative Commons Attribution 3.0",
        "licence_url": "https://creativecommons.org/licenses/by/3.0",
        "artist": "Nature video, HD - 4K",
    },
    {
        "slug": "strand",
        "title": "File:Strandwellenfrequenz (etwa 0,3 Hertz).webm",
        "page": "https://commons.wikimedia.org/wiki/File:Strandwellenfrequenz_(etwa_0,3_Hertz).webm",
        "url": "https://upload.wikimedia.org/wikipedia/commons/e/e2/Strandwellenfrequenz_%28etwa_0%2C3_Hertz%29.webm",
        "bytes": 30509386,
        "licence_short": "CC0",
        "licence": "Creative Commons Zero, Public Domain Dedication",
        "licence_url": "http://creativecommons.org/publicdomain/zero/1.0/deed.en",
        "artist": "Rhetos",
    },
    {
        "slug": "dashcam",
        "title": "File:Dashcam recording example - Panorama II BlackBox Dashcam daylight.mp4.ogv",
        "page": "https://commons.wikimedia.org/wiki/File:Dashcam_recording_example_-_Panorama_II_BlackBox_Dashcam_daylight.mp4.ogv",
        "url": "https://upload.wikimedia.org/wikipedia/commons/e/eb/Dashcam_recording_example_-_Panorama_II_BlackBox_Dashcam_daylight.mp4.ogv",
        "bytes": 73237816,
        "licence_short": "CC0",
        "licence": "Creative Commons Zero, Public Domain Dedication",
        "licence_url": "http://creativecommons.org/publicdomain/zero/1.0/deed.en",
        "artist": "Fernost",
    },
)

UA = {"User-Agent": "fly.ai-dock-blink-eval/0.1 (daylight clip check; research) python-urllib"}


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def live_licence(title: str) -> dict:
    q = urllib.parse.urlencode({
        "action": "query", "format": "json", "titles": title, "prop": "imageinfo",
        "iiprop": "extmetadata|url|size",
        "iiextmetadatafilter": "LicenseShortName|UsageTerms|LicenseUrl|Artist",
    })
    d = json.loads(_get("https://commons.wikimedia.org/w/api.php?" + q))
    page = next(iter(d["query"]["pages"].values()))
    ii = page["imageinfo"][0]
    meta = ii.get("extmetadata") or {}

    def g(k: str) -> str:
        return ((meta.get(k) or {}).get("value") or "").replace("\n", " ").strip()

    return {"short": g("LicenseShortName"), "terms": g("UsageTerms"), "url": g("LicenseUrl"),
            "artist_html": g("Artist"), "bytes": ii.get("size"), "description": ii.get("descriptionurl")}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure(clip: dict, cache: Path) -> Path:
    path = cache / f"{clip['slug']}{Path(clip['url']).suffix}"
    # ogv suffix: Path of the url keeps .ogv. webm stays webm. The query-less url ends with the suffix.
    if path.is_file() and path.stat().st_size == clip["bytes"]:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    print(f"downloading {clip['slug']} -> {path}", flush=True)
    subprocess.check_call(["curl", "-L", "--fail", "--retry", "3", "-o", str(tmp), clip["url"]])
    if tmp.stat().st_size != clip["bytes"]:
        raise SystemExit(f"{clip['slug']}: got {tmp.stat().st_size} bytes, Commons lists {clip['bytes']}")
    tmp.replace(path)
    return path


def probe(path: Path) -> tuple[float, float]:
    """(duration seconds, source frames per second)."""
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=avg_frame_rate,r_frame_rate",
        "-show_entries", "format=duration",
        "-of", "json", str(path),
    ])
    d = json.loads(raw)
    duration = float(d["format"]["duration"])
    st = d["streams"][0]

    def frac(s: str) -> float:
        if not s or s == "0/0":
            return 0.0
        a, b = s.split("/")
        return float(a) / float(b) if float(b) else 0.0

    fps = frac(st.get("avg_frame_rate", "")) or frac(st.get("r_frame_rate", ""))
    if fps <= 1:
        raise SystemExit(f"no frame rate in {path}")
    return duration, fps


def frames(path: Path, w: int, h: int, fps: float, seconds: float | None):
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps={fps},scale={w}:{h}:flags=bilinear",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    if seconds is not None:
        cmd[1:1] = ["-t", str(seconds)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    nbytes = w * h * 3
    i = 0
    assert proc.stdout is not None
    try:
        while True:
            buf = proc.stdout.read(nbytes)
            if len(buf) < nbytes:
                break
            yield i / fps, np.frombuffer(buf, np.uint8).reshape(h, w, 3).copy()
            i += 1
    finally:
        proc.stdout.close()
        proc.kill()
        proc.wait()


def layout(shift: int) -> list[tuple[float, float, int]]:
    return [(POSITIONS[(i + shift) % len(POSITIONS)], int(SIZES[i]),) for i in range(len(SIZES))]


def hit(locks, u: float, v: float) -> bool:
    return any((lk.u - u) ** 2 + (lk.v - v) ** 2 <= MATCH_PX ** 2 for lk in locks)


def run_clip(path: Path, fps: float, cam: ForwardCamera, lamps, seconds: float | None) -> dict:
    reader = BlinkReader(cam)
    decode = 0.0
    n = 0
    # per size, frames after one code period, and how many of those saw that lamp
    seen = {px: [0, 0] for px in SIZES} if lamps else None
    t0 = time.perf_counter()
    for t, frame in frames(path, cam.width, cam.height, fps, seconds):
        if lamps:
            for (u, v), px in lamps:
                if blink_on(t):
                    paint_lamp(frame, u, v, px)
        a = time.perf_counter()
        locks = reader.observe(frame, t)
        decode += time.perf_counter() - a
        n += 1
        if seen is not None and t >= PERIOD:
            for (u, v), px in lamps:
                seen[px][0] += 1
                if hit(locks, u, v):
                    seen[px][1] += 1
        if n % 500 == 0:
            print(f"  {path.name} t={t:.0f}s frames={n} accepts={reader.accept_events} locked_frames={reader.locked_frames}", flush=True)
    return {
        "frames": n,
        "seconds_watched": n / fps if fps else 0.0,
        "wall_s": time.perf_counter() - t0,
        "decode_s": decode,
        "accept_events": reader.accept_events,
        "locked_frames": reader.locked_frames,
        "seen": seen,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "fly-ai-dock-blink", action=_SingleValueAction)
    ap.add_argument("--max-fps", type=float, default=25.0, action=_SingleValueAction)
    ap.add_argument("--only", action="append", default=None, help="slug, repeatable; default is every clip")
    ap.add_argument("--seconds", type=float, default=None, help="stop each clip early; not the measurement", action=_SingleValueAction)
    ap.add_argument("--skip-licence-check", action="store_true")
    args = ap.parse_args()
    want = set(args.only) if args.only else None
    clips = [c for c in CLIPS if want is None or c["slug"] in want]
    if want and len(clips) != len(want):
        raise SystemExit(f"unknown slug in {sorted(want)}")
    cam = ForwardCamera()
    args.cache.mkdir(parents=True, exist_ok=True)

    ready = []
    for c in clips:
        if not args.skip_licence_check:
            live = live_licence(c["title"])
            if live["terms"] != c["licence"] or live["short"] != c["licence_short"]:
                raise SystemExit(
                    f"{c['slug']}: Commons now says {live['short']!r} / {live['terms']!r}, "
                    f"the script has {c['licence_short']!r} / {c['licence']!r}"
                )
            if live["bytes"] != c["bytes"]:
                raise SystemExit(f"{c['slug']}: Commons size {live['bytes']} != {c['bytes']}")
            print(f"licence ok {c['slug']}: {live['short']} — {live['terms']}", flush=True)
        path = ensure(c, args.cache)
        duration, src_fps = probe(path)
        fps = min(src_fps, args.max_fps)
        ready.append({**c, "path": path, "duration_s": duration, "src_fps": src_fps, "fps": fps})

    false_rows = []
    # size -> [frames, hits] pooled over clips and the two position shifts
    pooled = {px: [0, 0] for px in SIZES}
    per_pass = []
    decode_s = 0.0
    decode_n = 0

    for clip in ready:
        print(f"\n== {clip['slug']}  {clip['duration_s']:.1f}s source  {clip['src_fps']:.3f} fps -> {clip['fps']:.3f} fps", flush=True)
        blank = run_clip(clip["path"], clip["fps"], cam, None, args.seconds)
        decode_s += blank["decode_s"]
        decode_n += blank["frames"]
        false_rows.append({"slug": clip["slug"], **{k: blank[k] for k in ("frames", "seconds_watched", "accept_events", "locked_frames", "decode_s")}})
        print(f"  no lamp: events={blank['accept_events']} locked_frames={blank['locked_frames']} frames={blank['frames']}", flush=True)
        for shift in (0, 4):
            lamps = layout(shift)
            got = run_clip(clip["path"], clip["fps"], cam, lamps, args.seconds)
            decode_s += got["decode_s"]
            decode_n += got["frames"]
            row = {"slug": clip["slug"], "shift": shift, "frames": got["frames"]}
            by = {}
            for px, (frames_n, hits_n) in got["seen"].items():
                pooled[px][0] += frames_n
                pooled[px][1] += hits_n
                by[str(px)] = {"frames": frames_n, "hits": hits_n, "rate": (hits_n / frames_n if frames_n else None)}
            row["by_size"] = by
            per_pass.append(row)
            brief = " ".join(f"{px}:{by[str(px)]['rate']:.2f}" if by[str(px)]["rate"] is not None else f"{px}:na" for px in SIZES)
            print(f"  lamps shift {shift}: {brief}", flush=True)

    watched = sum(r["seconds_watched"] for r in false_rows)
    events = sum(r["accept_events"] for r in false_rows)
    locked = sum(r["locked_frames"] for r in false_rows)
    minutes = watched / 60.0 if watched else 0.0
    report = {
        "camera": {"width": cam.width, "height": cam.height, "hfov_deg": 90.0, "pitch_deg": 30.0,
                   "vfov_deg": float(np.degrees(cam.vfov))},
        "code_bits": "".join(map(str, CODE)),
        "bit_s": BIT_S,
        "period_s": PERIOD,
        "match_px": MATCH_PX,
        "sizes_px": list(SIZES),
        "max_fps": args.max_fps,
        "truncated_seconds": args.seconds,
        "clips": [{k: c[k] for k in ("slug", "title", "page", "url", "licence_short", "licence", "licence_url", "artist", "duration_s", "src_fps", "fps", "bytes")} for c in ready],
        "false": {
            "seconds_watched": watched,
            "minutes": minutes,
            "accept_events": events,
            "accept_events_per_min": (events / minutes if minutes else None),
            "locked_frames": locked,
            "locked_frames_per_min": (locked / minutes if minutes else None),
            "decode_s_per_frame": (decode_s / decode_n if decode_n else None),
            "decode_frames": decode_n,
            "per_clip": false_rows,
        },
        "detection": {
            "by_size": [{"px": px, "frames": pooled[px][0], "hits": pooled[px][1],
                         "rate": (pooled[px][1] / pooled[px][0] if pooled[px][0] else None)} for px in SIZES],
            "passes": per_pass,
        },
    }
    # hashes after the run so a failed licence check doesn't spend time on them
    for c, row in zip(ready, report["clips"]):
        row["sha256"] = sha256(c["path"])
    out = args.cache / "report.json"
    out.write_text(json.dumps(report, indent=1))
    print("\n---", flush=True)
    print(f"no lamp: {watched/60:.2f} min watched, {events} new accepts ({report['false']['accept_events_per_min']:.4f} / min), "
          f"{locked} frames with a sighting ({report['false']['locked_frames_per_min']:.4f} / min)", flush=True)
    print(f"decode {report['false']['decode_s_per_frame']*1e3:.2f} ms/frame over {decode_n} frames "
          f"(BlinkReader.observe only, all three passes)", flush=True)
    for row in report["detection"]["by_size"]:
        rate = row["rate"]
        print(f"  {row['px']:2d} px  {rate:.4f}  ({row['hits']}/{row['frames']})" if rate is not None else f"  {row['px']} px  no frames", flush=True)
    print(f"wrote {out}", flush=True)


if __name__ == "__main__":
    main()
