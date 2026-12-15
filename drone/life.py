"""Who is down there? The patrol's people-and-animals step from the air: our own camera step, nothing of the connectome in it.

    python drone/life.py dev                  # both candidates on runs/clips/aerial_life/dev, leave one shoot out; picks one
    python drone/life.py test                 # the test, once, with the rules below
    python drone/life.py frames --clip X.mp4  # what it calls on one clip, frame by frame

Two candidates, tried on the dev clips only (12-01):
  coco    a stock COCO detector (torchvision Faster R-CNN, MobileNet V3 large FPN, its own weights, untouched), run on the
          whole picture and on its four quarters blown up, since from the air people are a few dozen pixels. COCO knows
          "person" and ten animals (bird, cat, dog, horse, sheep, cow, elephant, bear, zebra, giraffe). A picture's score
          for a kind is its best box of that kind; a clip's is the mean over LOOKS pictures. Gives boxes, so a position.
  readout smoke.py's pattern: MobileNet V3 small's ImageNet features, untouched, and a 3-way logistic regression
          (person / animal / nothing) trained on the other dev shoots. Says what is in view, not where.
A clip is called person (animal) when its person (animal) score reaches CUT_PERSON (CUT_ANIMAL); both can be called.

Dev result 12-01 (runs/life/dev.json; cutoffs = the lowest keeping empty clips under 3% called, per kind):
  coco     people 16 of 21 at 0.45, animals 18 of 27 at 0.90, 0 of 21 empty. Its animal score fires on plain trees and
           fields (0.53 on "plains with trees"), so the animal cutoff had to go high. Herds get called person too (9 of 27).
           ~2.5 s a picture on this CPU (five passes); areas under the curve 0.89 people, 0.95 animals.
  readout  people 4 of 21 at 0.75, animals 24 of 27 at 0.40, 0 of 21 empty. Areas 0.77 people, 0.92 animals.
Picked on dev, before the test: hybrid = coco's person score for people, the readout (trained on all dev clips) for
animals; dev 16 of 21 people, 24 of 27 animals, 0 of 21 empty. Where an animal is: coco's best animal box if any, else
the middle of the picture.

Clips: runs/clips/aerial_life/<dev|test>/<person|animal|none>/, 120 Pexels clips at 640 wide, first 20 s, picked 12-01 by
title alone from aerial searches (rules: person words and no animal or city words; animal words and no person, zoo or
close-up words; landscape searches with terrain words and none of those), at most 3 a shoot, 40 a kind, whole shoots put
on one side with a fixed seed before any clip was looked at: dev 24 person / 28 animal / 24 none, test 16 / 12 / 16.
14 of the 120 were gone from Pexels (404) and not replaced: on disk dev 21 / 27 / 21, test 14 / 11 / 12.
A shoot: Pexels ids whose first five digits are within 1, as in smoke.py. Each clip's licence is Pexels'; check before
posting any in a demo. Labels come from titles: an "empty" landscape may hold a far-off walker nobody named.

Rules for the test, fixed 12-01 before the test clips ran (see test()):
    PEOPLE   at least 75% of the person clips called person (12 of 16 picked; 11 of the 14 on disk)
    ANIMALS  at least 75% of the animal clips called animal (9 of 12 picked; 9 of the 11 on disk)
    FALSE    at most 2 of the empty clips called anything (16 picked, 12 on disk)
Reported, no rule: person clips called animal and the reverse, area under the curve for each kind, time per picture.

RETRY, people only (12-01, `dev2` / `test2`): DroneEye, a YOLO11s trained on VisDrone drone footage (see the class), at
1280 on 720p clips (runs/clips/aerial_life720/). Dev = all the person and empty clips above, now used up for testing.
New test clips picked 12-01 by the same title rules from new Pexels searches, leaving out any shoot within 1 of a dev
clip, at most 3 a shoot, 30 person / 24 empty, before any was looked at. Rules fixed before the new clips were picked:
    PEOPLE   at least 75% of the new person clips called
    FALSE    at most 10% of the new empty clips called
    BEATS    area under the curve at least 0.05 above coco's person score on the same clips
CUT_DRONE: the lowest cutoff with at most 3% of dev empty clips called.
Dev 12-02 (runs/life/dev2.json): CUT_DRONE 0.15, 30 of 35 person clips, 0 of 33 empty, area 0.97. At 720p coco did about
as well (28 of 35 at 0.45, 1 empty, area 0.97): most of the first test's people misses came from shrinking clips to 640.
RESULT retry test 12-02 (runs/life/test2.json): 1 of 3 as run. PEOPLE PASS 24 of 29 (83%). FALSE MISS 3 of 23 (13%, limit
2). BEATS MISS: area 0.91 against coco's 0.96 (coco: 20 of 29 at 0.45, 0 empty). Looked at after the test: two of the
three "empty" calls are "aerial view of a forest road" clips from the same shoot as "man walking on a dirt road in the
forest", and both frames show that man on the road (score 0.79): the title labels were wrong, the detector right. The third
is a white speck on a field (0.20). Relabelled after the fact, which is not the result to quote: PEOPLE 26 of 31, FALSE
1 of 21, both pass; BEATS still misses. Reported: 0.02 s a picture on this CPU against coco's 2.6 s (five passes), which
matters on a drone; misses are people the model scores near 0 while coco is sure (a woman walking in grass, 0.02 vs 0.99),
so the two disagree in useful ways. Both test sets are used up. Next, if wanted: the VisDrone eye in flight (fast enough to
run every frame), coco on a second look when the VisDrone eye fires, labels checked by eye on new test clips.

RESULT test 12-01 (runs/life/test.json): 1 of 3. PEOPLE MISSED: 6 of 14 (43%). ANIMALS MISSED: 8 of 11 (73%, one clip
short). FALSE PASS: 1 of 12 (pine trees from above, animal 0.46). Reported: areas 0.83 people, 0.98 animals; herds called
person 3 of 11, people called animal 0; 2.6 s a picture on this CPU. Why people missed, from looking at their frames after
the test: the walkers and cyclists are 10-20 px specks on a trail from high up, or under the canopy, and stock COCO was not
trained on people that small; shrinking the clips to 640 wide cost detail a real camera keeps. The dev clips had more
close, framed people. Not fit to fly as it is. The test clips are used up. Next, if wanted: a detector trained on aerial
people (search-and-rescue sets such as HERIDAL or SARD, or VisDrone), full-resolution tiles, and new held-out clips
picked the same way; animals are near (0.98 area) and may only need the cutoff checked on new clips.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

import cv2
import numpy as np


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


HERE = Path(__file__).resolve().parent
CLIPS = HERE / "runs" / "clips" / "aerial_life"
OUT = HERE / "runs" / "life"
LOOKS = 6
KINDS = ("person", "animal", "none")
COCO_ANIMALS = (16, 17, 18, 19, 20, 21, 22, 23, 24, 25)     # bird cat dog horse sheep cow elephant bear zebra giraffe
COCO_PERSON = 1
CUT_PERSON = 0.45          # set on dev 12-01 (coco person score): 16 of 21 person clips, 0 of 21 empty
CUT_ANIMAL = 0.4           # set on dev 12-01 (readout animal score): 24 of 27 animal clips, 0 of 21 empty
METHOD = "hybrid"          # set on dev 12-01: coco for people, the readout for animals (see the docstring)


def frames_of(path: Path, looks: int = LOOKS) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(path))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    out = []
    for at in np.linspace(total * 0.05, max(total * 0.95 - 1, 0), looks).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(at))
        ok, f = cap.read()
        if ok:
            out.append(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
    cap.release()
    return out


def shoot_of(name: str) -> str:
    m = re.search(r"pexels(\d+)$", name)
    return f"p{m.group(1)[:5]}" if m else name


def shoots(names: list[str]) -> list[str]:
    """Runs of five-digit id prefixes within 1 are one shoot (smoke.py's rule)."""
    pre = [int(m.group(1)[:5]) if (m := re.search(r"pexels(\d+)$", n)) else None for n in names]
    groups: dict[int, int] = {}
    for g, p in enumerate(sorted({p for p in pre if p is not None})):
        groups[p] = groups[p - 1] if p - 1 in groups else g
    return [f"s{groups[p]}" if p is not None else n for n, p in zip(names, pre)]


def auc(score: np.ndarray, y: np.ndarray) -> float:
    p, n = score[y == 1], score[y == 0]
    if not len(p) or not len(n):
        return float("nan")
    return float(((p[:, None] > n[None]).sum() + 0.5 * (p[:, None] == n[None]).sum()) / (len(p) * len(n)))


class CocoEye:
    """For flight: look(picture) -> list of (kind, score, (u, v)) with u, v the box centre in -1..1 across and down."""

    def __init__(self, threads: int = 2, min_score: float = 0.2):
        import torch
        from torchvision.models.detection import FasterRCNN_MobileNet_V3_Large_FPN_Weights, fasterrcnn_mobilenet_v3_large_fpn
        torch.set_num_threads(threads)
        self.torch = torch
        self.net = fasterrcnn_mobilenet_v3_large_fpn(weights=FasterRCNN_MobileNet_V3_Large_FPN_Weights.COCO_V1, box_score_thresh=min_score).eval()

    def _boxes(self, rgb: np.ndarray, x0: int, y0: int, scale: float) -> list:
        x = self.torch.from_numpy(rgb.astype(np.float32).transpose(2, 0, 1) / 255)
        with self.torch.no_grad():
            r = self.net([x])[0]
        out = []
        for b, l, s in zip(r["boxes"].numpy(), r["labels"].numpy(), r["scores"].numpy()):
            kind = "person" if l == COCO_PERSON else "animal" if l in COCO_ANIMALS else None
            if kind:
                cx, cy = (b[0] + b[2]) / 2 / scale + x0, (b[1] + b[3]) / 2 / scale + y0
                out.append((kind, float(s), cx, cy))
        return out

    def look(self, rgb: np.ndarray) -> list[tuple[str, float, tuple[float, float]]]:
        h, w = rgb.shape[:2]
        found = self._boxes(rgb, 0, 0, 1.0)
        for y0 in (0, h // 2):                     # the four quarters, each blown up 2x: small figures get big enough
            for x0 in (0, w // 2):
                q = cv2.resize(rgb[y0:y0 + h // 2, x0:x0 + w // 2], (w, h), interpolation=cv2.INTER_LINEAR)
                found += self._boxes(q, x0, y0, 2.0)
        return [(k, s, (cx / (w / 2) - 1, cy / (h / 2) - 1)) for k, s, cx, cy in found]

    def scores(self, rgb: np.ndarray) -> dict[str, float]:
        best = {"person": 0.0, "animal": 0.0}
        for k, s, _ in self.look(rgb):
            best[k] = max(best[k], s)
        return best


class Features:
    """smoke.py's frozen MobileNet V3 small features, whole picture (from the air there is no horizon to cut)."""

    def __init__(self, threads: int = 2):
        import torch
        from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small
        torch.set_num_threads(threads)
        self.torch = torch
        self.net = mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1).eval()
        self.net.classifier = torch.nn.Identity()
        self.mean, self.std = np.array([0.485, 0.456, 0.406], np.float32), np.array([0.229, 0.224, 0.225], np.float32)

    def __call__(self, pictures: list[np.ndarray]) -> np.ndarray:
        x = np.stack([cv2.resize(p, (224, 224), interpolation=cv2.INTER_AREA) for p in pictures]).astype(np.float32) / 255
        with self.torch.no_grad():
            return self.net(self.torch.from_numpy(((x - self.mean) / self.std).transpose(0, 3, 1, 2))).numpy()


def clip_list(side: str) -> list[tuple[Path, str]]:
    return [(f, k) for k in KINDS for f in sorted((CLIPS / side / k).glob("*.mp4"))]


def coco_scores(side: str, eye: CocoEye | None = None) -> list[dict]:
    eye = eye or CocoEye()
    rows = []
    for f, k in clip_list(side):
        fr = frames_of(f)
        per = [eye.scores(p) for p in fr] or [{"person": 0.0, "animal": 0.0}]
        rows.append({"name": f.stem, "kind": k, "person": round(float(np.mean([s["person"] for s in per])), 3),
                     "animal": round(float(np.mean([s["animal"] for s in per])), 3),
                     "person_frames": [round(s["person"], 2) for s in per], "animal_frames": [round(s["animal"], 2) for s in per]})
        print(json.dumps({k2: v for k2, v in rows[-1].items() if not k2.endswith("frames")}), flush=True)
    return rows


def readout_scores(side_rows: list[tuple[Path, str]], feats: Features, train_rows: list[tuple[Path, str]] | None = None) -> list[dict]:
    """Leave one shoot out within side_rows (train_rows None), or train on train_rows and score side_rows."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    def load(rows):
        out = []
        for f, k in rows:
            fr = frames_of(f)
            if fr:
                out.append({"name": f.stem, "kind": k, "x": feats(fr)})
        return out

    data = load(side_rows)
    fit = lambda X, Y: make_pipeline(StandardScaler(), LogisticRegression(C=0.01, max_iter=3000, class_weight="balanced")).fit(X, Y)
    res = []
    if train_rows is None:
        who = np.array(shoots([d["name"] for d in data]))
        for s in np.unique(who):
            tr = [d for d, w in zip(data, who) if w != s]
            top = fit(np.concatenate([d["x"] for d in tr]), np.concatenate([[d["kind"]] * len(d["x"]) for d in tr]))
            for d, w in zip(data, who):
                if w == s:
                    p = top.predict_proba(d["x"]).mean(0)
                    res.append({"name": d["name"], "kind": d["kind"], **{c: round(float(v), 3) for c, v in zip(top.classes_, p)}})
    else:
        tr = load(train_rows)
        top = fit(np.concatenate([d["x"] for d in tr]), np.concatenate([[d["kind"]] * len(d["x"]) for d in tr]))
        for d in data:
            p = top.predict_proba(d["x"]).mean(0)
            res.append({"name": d["name"], "kind": d["kind"], **{c: round(float(v), 3) for c, v in zip(top.classes_, p)}})
    return res


def summary(rows: list[dict], cp: float, ca: float) -> dict:
    k = np.array([r["kind"] for r in rows])
    p, a = np.array([r["person"] for r in rows]), np.array([r["animal"] for r in rows])
    cpers, cani = p >= cp, a >= ca
    return {"person_clips": int((k == "person").sum()), "animal_clips": int((k == "animal").sum()), "none_clips": int((k == "none").sum()),
            "person_called": int(cpers[k == "person"].sum()), "animal_called": int(cani[k == "animal"].sum()),
            "none_called_any": int((cpers | cani)[k == "none"].sum()),
            "person_called_animal": int(cani[k == "person"].sum()), "animal_called_person": int(cpers[k == "animal"].sum()),
            "auc_person": round(auc(p, (k == "person").astype(int)), 3), "auc_animal": round(auc(a, (k == "animal").astype(int)), 3)}


def best_cuts(rows: list[dict], max_false: float = 0.06) -> tuple[float, float]:
    """The lowest cutoffs that keep empty clips called below max_false for each kind on its own (dev only)."""
    k = np.array([r["kind"] for r in rows])
    cuts = []
    for kind in ("person", "animal"):
        s = np.array([r[kind] for r in rows])
        neg = s[k == "none"]
        for c in np.round(np.arange(0.05, 0.96, 0.05), 2):
            if (neg >= c).mean() <= max_false / 2:
                cuts.append(float(c))
                break
        else:
            cuts.append(0.95)
    return cuts[0], cuts[1]


def dev() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    coco = coco_scores("dev")
    t_coco = time.perf_counter() - t0
    read = readout_scores(clip_list("dev"), Features())
    res = {}
    for name, rows in (("coco", coco), ("readout", read)):
        cp, ca = best_cuts(rows)
        res[name] = {"cut_person": cp, "cut_animal": ca, **summary(rows, cp, ca), "at_0.5": summary(rows, 0.5, 0.5)}
    res["coco_s_per_clip"] = round(t_coco / max(len(coco), 1), 2)
    (OUT / "dev.json").write_text(json.dumps({"summary": res, "coco": coco, "readout": read}, indent=1))
    print(json.dumps(res, indent=1))


def test() -> None:
    eye = CocoEye() if METHOD in ("coco", "hybrid") else None
    if METHOD == "hybrid":
        rows = coco_scores("test", eye)
        read = {r["name"]: r for r in readout_scores(clip_list("test"), Features(), clip_list("dev"))}
        for r in rows:
            r["coco_animal"], r["animal"] = r["animal"], read[r["name"]]["animal"]
    elif METHOD == "coco":
        rows = coco_scores("test", eye)
    else:
        rows = readout_scores(clip_list("test"), Features(), clip_list("dev"))
    s = summary(rows, CUT_PERSON, CUT_ANIMAL)
    if eye is not None:
        pic = frames_of(clip_list("test")[0][0], 1)[0]
        t0 = time.perf_counter()
        for _ in range(3):
            eye.look(pic)
        s["s_per_picture"] = round((time.perf_counter() - t0) / 3, 2)
    s["method"], s["cut_person"], s["cut_animal"] = METHOD, CUT_PERSON, CUT_ANIMAL
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "test.json").write_text(json.dumps({"summary": s, "clips": rows}, indent=1))
    print(json.dumps(s, indent=1))
    print(f"PEOPLE   {s['person_called']} of {s['person_clips']}: {'PASS' if s['person_called'] >= 0.75 * s['person_clips'] else 'MISS'}")
    print(f"ANIMALS  {s['animal_called']} of {s['animal_clips']}: {'PASS' if s['animal_called'] >= 0.75 * s['animal_clips'] else 'MISS'}")
    print(f"FALSE    {s['none_called_any']} of {s['none_clips']}: {'PASS' if s['none_called_any'] <= 2 else 'MISS'}")


CLIPS2 = HERE / "runs" / "clips" / "aerial_life720"
VISDRONE = Path.home() / "fly-data" / "visdrone-yolo11s" / "model.safetensors"
CUT_DRONE = 0.15           # set on dev2 12-02: 30 of 35 person clips, 0 of 33 empty (0.2 gives the same)
VISDRONE_NAMES = ["pedestrian", "people", "bicycle", "car", "van", "truck", "tricycle", "awning-tricycle", "bus", "motor", "others"]


class DroneEye:
    """People from the air, retry (12-01): YOLO11s trained on VisDrone (drone footage, mostly small people and vehicles),
    weights from Hugging Face dronefreak/visdrone-yolo11s as safetensors (no pickle), loaded into ultralytics' own YOLO11s,
    run at 1280. Licence: the weights are AGPL-3.0 and VisDrone is CC BY-NC-SA 3.0, so research and non-commercial use only;
    a product needs its own training data. look(picture) -> [(score, (u, v))] for pedestrian/people boxes."""

    def __init__(self, threads: int = 2):
        import torch
        from safetensors.torch import load_file
        from ultralytics import YOLO
        from ultralytics.nn.tasks import DetectionModel
        torch.set_num_threads(threads)
        m = DetectionModel("yolo11s.yaml", nc=11, verbose=False)
        m.load_state_dict(load_file(str(VISDRONE)))
        m.eval()
        m.names = dict(enumerate(VISDRONE_NAMES))
        self.yolo = YOLO("yolo11s.yaml", task="detect")
        self.yolo.model = m

    def look(self, rgb: np.ndarray) -> list[tuple[float, tuple[float, float]]]:
        h, w = rgb.shape[:2]
        r = self.yolo.predict(np.ascontiguousarray(rgb[:, :, ::-1]), imgsz=1280, conf=0.05, verbose=False)[0]
        out = []
        for b in r.boxes:
            if int(b.cls) in (0, 1):
                x0, y0, x1, y1 = b.xyxy[0].tolist()
                out.append((float(b.conf), ((x0 + x1) / w - 1, (y0 + y1) / h - 1)))
        return out

    def score(self, rgb: np.ndarray) -> float:
        return max((s for s, _ in self.look(rgb)), default=0.0)


def person_rows(side: str, coco: bool = True) -> list[dict]:
    """Each clip's person score from the VisDrone eye and, for comparison, coco's (both mean over LOOKS pictures)."""
    eye, ce = DroneEye(), CocoEye() if coco else None
    rows = []
    for k in ("person", "none"):
        for f in sorted((CLIPS2 / side / k).glob("*.mp4")):
            fr = frames_of(f)
            if not fr:
                print("unreadable, not called:", f.stem, flush=True)
                rows.append({"name": f.stem, "kind": k, "drone": 0.0, "coco": 0.0, "drone_frames": []})
                continue
            d = [eye.score(p) for p in fr]
            rows.append({"name": f.stem, "kind": k, "drone": round(float(np.mean(d)), 3), "drone_frames": [round(x, 2) for x in d],
                         "coco": round(float(np.mean([ce.scores(p)["person"] for p in fr])), 3) if ce else None})
            print(json.dumps({a: b for a, b in rows[-1].items() if a != "drone_frames"}), flush=True)
    return rows


def person_summary(rows: list[dict], cut: float, coco_cut: float = CUT_PERSON) -> dict:
    k = np.array([r["kind"] for r in rows])
    d, c = np.array([r["drone"] for r in rows]), np.array([r["coco"] or 0.0 for r in rows])
    y = (k == "person").astype(int)
    return {"person_clips": int(y.sum()), "none_clips": int((y == 0).sum()), "cut": cut,
            "person_called": int((d[y == 1] >= cut).sum()), "none_called": int((d[y == 0] >= cut).sum()),
            "auc": round(auc(d, y), 3), "coco_auc": round(auc(c, y), 3),
            "coco_person_called": int((c[y == 1] >= coco_cut).sum()), "coco_none_called": int((c[y == 0] >= coco_cut).sum()),
            "by_cut": {str(x): [int((d[y == 1] >= x).sum()), int((d[y == 0] >= x).sum())] for x in (0.2, 0.3, 0.4, 0.5, 0.6)}}


def dev2() -> None:
    rows = person_rows("dev")
    k = np.array([r["kind"] for r in rows])
    neg = np.array([r["drone"] for r in rows])[k == "none"]
    cut = next((float(c) for c in np.round(np.arange(0.05, 0.96, 0.05), 2) if (neg >= c).mean() <= 0.03), 0.95)
    res = person_summary(rows, cut)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "dev2.json").write_text(json.dumps({"summary": res, "clips": rows}, indent=1))
    print(json.dumps(res, indent=1))


def test2() -> None:
    rows = person_rows("test")
    s = person_summary(rows, CUT_DRONE)
    eye = DroneEye()
    pic = frames_of(next((CLIPS2 / "test" / "person").glob("*.mp4")), 1)[0]
    eye.look(pic)
    t0 = time.perf_counter()
    for _ in range(5):
        eye.look(pic)
    s["s_per_picture"] = round((time.perf_counter() - t0) / 5, 3)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "test2.json").write_text(json.dumps({"summary": s, "clips": rows}, indent=1))
    print(json.dumps(s, indent=1))
    print(f"PEOPLE  {s['person_called']} of {s['person_clips']}: {'PASS' if s['person_called'] >= 0.75 * s['person_clips'] else 'MISS'}")
    print(f"FALSE   {s['none_called']} of {s['none_clips']}: {'PASS' if s['none_called'] <= 0.10 * s['none_clips'] else 'MISS'}")
    print(f"BEATS   area {s['auc']} vs coco {s['coco_auc']}: {'PASS' if s['auc'] - s['coco_auc'] >= 0.05 else 'MISS'}")


def frames(clip: str) -> None:
    eye = CocoEye()
    for i, p in enumerate(frames_of(Path(clip))):
        print(i, [(k, round(s, 2), (round(u, 2), round(v, 2))) for k, s, (u, v) in eye.look(p) if s >= 0.3])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    sub.add_parser("dev")
    sub.add_parser("test")
    sub.add_parser("dev2")
    sub.add_parser("test2")
    f = sub.add_parser("frames")
    f.add_argument("--clip", required=True, action=_SingleValueAction)
    a = ap.parse_args()
    {"dev": dev, "test": test, "dev2": dev2, "test2": test2}.get(a.what, lambda: frames(a.clip))()


if __name__ == "__main__":
    main()
