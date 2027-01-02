import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "drone"))
import json
from autonomy.core import Detection
from autonomy.report import Reporter

def test_nonfinite_detection_is_dropped(tmp_path):
    path = tmp_path / "finds.jsonl"
    rep = Reporter(path, confirm=1)
    rep.add(Detection("fire", float("nan"), 0.0, 0.9, 0.0, "test"))
    rep.add(Detection("fire", 1.0, 2.0, float("inf"), 0.0, "test"))
    assert rep.finds == [] and path.read_text() == ""
    rep.add(Detection("fire", 1.0, 2.0, 0.9, 0.0, "test"))
    assert len(rep.finds) == 1 and json.loads(path.read_text())["kind"] == "fire"
