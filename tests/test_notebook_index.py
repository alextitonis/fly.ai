"""Tests for notebooks/README.md:  python -m pytest tests/test_notebook_index.py -q

The index must name every notebook in notebooks/ and no notebook that does
not exist (issue #201), and every row must carry a verdict from the issue's
vocabulary: reproduces / partly / fails / not demonstrated.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOKS = ROOT / "notebooks"
README = NOTEBOOKS / "README.md"

VERDICTS = ("reproduces", "partly", "fails", "not demonstrated")

# One table row: | `name.ipynb` | question | verdict | paper | runtime | needs |
ROW_RE = re.compile(
    r"^\|\s*`([^`]+\.ipynb)`\s*\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|\s*$"
)
VERDICT_RE = re.compile(
    r"^\s*(" + "|".join(re.escape(v) for v in VERDICTS) + r")\b"
)


def read_index(readme_path):
    """Return (rows, malformed_lines): rows maps notebook file name to its
    six table cells; malformed_lines are table-looking lines that do not
    parse as a notebook row."""
    rows, malformed = {}, []
    for line in Path(readme_path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("|") or "`" not in line:
            continue
        m = ROW_RE.match(line)
        if m:
            name = m.group(1)
            if name in rows:
                malformed.append(f"duplicate row for {name}")
            rows[name] = [c.strip() for c in m.groups()[1:]]
        elif ".ipynb" in line:
            malformed.append(line)
    return rows, malformed


def check_index(readme_path, notebooks_dir):
    """Return (missing, extra, bad_verdicts, malformed).

    missing: notebooks on disk that the index does not name.
    extra: notebooks the index names that do not exist on disk.
    bad_verdicts: rows whose verdict cell does not start with one of the
    four verdicts from issue #201.
    malformed: table lines that do not parse as a notebook row.
    """
    rows, malformed = read_index(readme_path)
    on_disk = {p.name for p in Path(notebooks_dir).glob("*.ipynb")}
    missing = sorted(on_disk - set(rows))
    extra = sorted(set(rows) - on_disk)
    bad_verdicts = sorted(
        name for name, cells in rows.items() if not VERDICT_RE.match(cells[1])
    )
    return missing, extra, bad_verdicts, malformed


def test_index_covers_every_notebook():
    assert README.is_file(), "notebooks/README.md does not exist"
    missing, extra, bad_verdicts, malformed = check_index(README, NOTEBOOKS)
    assert not missing, f"notebooks missing from the index: {missing}"
    assert not extra, f"index names notebooks that do not exist: {extra}"
    assert not bad_verdicts, f"rows with a verdict outside the vocabulary: {bad_verdicts}"
    assert not malformed, f"malformed index rows: {malformed}"


def test_index_is_not_empty():
    rows, _ = read_index(README)
    assert rows, "the index names no notebooks"


def _fake_repo(tmp_path, notebooks, index_rows):
    nb_dir = tmp_path / "notebooks"
    nb_dir.mkdir()
    for name in notebooks:
        (nb_dir / name).write_text("{}")
    lines = [
        "| Notebook | Question | Verdict | Paper | Runtime | Needs |",
        "|---|---|---|---|---|---|",
    ]
    lines += index_rows
    (nb_dir / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return nb_dir / "README.md", nb_dir


def test_checker_catches_a_missing_notebook(tmp_path):
    readme, nb_dir = _fake_repo(
        tmp_path,
        ["a.ipynb", "b.ipynb"],
        ["| `a.ipynb` | Q? | partly — x | — | 1 min | brain data only |"],
    )
    missing, extra, bad, malformed = check_index(readme, nb_dir)
    assert missing == ["b.ipynb"]
    assert extra == [] and bad == [] and malformed == []


def test_checker_catches_an_unknown_notebook(tmp_path):
    readme, nb_dir = _fake_repo(
        tmp_path,
        ["a.ipynb"],
        [
            "| `a.ipynb` | Q? | fails — x | — | 1 min | brain data only |",
            "| `ghost.ipynb` | Q? | fails — x | — | 1 min | brain data only |",
        ],
    )
    missing, extra, bad, malformed = check_index(readme, nb_dir)
    assert extra == ["ghost.ipynb"]
    assert missing == [] and bad == [] and malformed == []


def test_checker_rejects_a_verdict_outside_the_vocabulary(tmp_path):
    readme, nb_dir = _fake_repo(
        tmp_path,
        ["a.ipynb"],
        ["| `a.ipynb` | Q? | works great | — | 1 min | brain data only |"],
    )
    _, _, bad, _ = check_index(readme, nb_dir)
    assert bad == ["a.ipynb"]


def test_checker_rejects_a_malformed_row(tmp_path):
    readme, nb_dir = _fake_repo(
        tmp_path,
        ["a.ipynb"],
        ["| `a.ipynb` | Q? | partly — x | — | 1 min |"],
    )
    _, _, _, malformed = check_index(readme, nb_dir)
    assert malformed


def test_index_count_matches_disk():
    """The intro states how many notebooks the index lists; that number went
    stale once already (13 claimed while the folder held 21), and the row
    checks above cannot see it."""
    m = re.search(r"lists the (\d+) notebooks", README.read_text(encoding="utf-8"))
    assert m, "index intro does not state how many notebooks it lists"
    assert int(m.group(1)) == len(list(NOTEBOOKS.glob("*.ipynb")))


def test_looming_row_numbers_match_committed_output():
    """The looming_escape row quotes the notebook's committed markdown output
    ("quoted, not summarised"); its shrink factor and positive-control count
    drifted once (~220x / 6/6 vs the output's 257x / 16/16)."""
    import json

    nb = json.loads((NOTEBOOKS / "looming_escape.ipynb").read_text(encoding="utf-8"))
    markdown = "".join(
        "".join(output.get("data", {}).get("text/markdown", []))
        for cell in nb["cells"]
        for output in cell.get("outputs", [])
    )
    shrink = re.search(r"drops roughly (\d+)× from photoreceptors", markdown)
    control = re.search(r"DNp01 fired in (\d+/\d+) seeds", markdown)
    assert shrink and control, "looming output no longer states both numbers"
    row = read_index(README)[0]["looming_escape.ipynb"][1]
    assert f"~{shrink.group(1)}×" in row
    assert f"({control.group(1)})" in row


def test_heading_bump_row_runtime_covers_the_loop_scramble():
    """The heading_bump row's runtime quoted the "total runtime" printed at
    the end of sections 1-9 as the notebook's total, but section 10 then
    runs the loop scramble for another half hour and prints no grand
    total. The row must carry both numbers, not the first as a total."""
    import json

    nb = json.loads((NOTEBOOKS / "heading_bump.ipynb").read_text(encoding="utf-8"))
    text = "".join(
        "".join(output.get("text", []))
        for cell in nb["cells"]
        for output in cell.get("outputs", [])
    )
    total = re.search(r"total runtime ([\d.]+) min", text)
    loop = re.search(r"loop-scramble runs: ([\d.]+) min", text)
    assert total and loop, "heading_bump output no longer states both runtimes"
    runtime = read_index(README)[0]["heading_bump.ipynb"][3]
    assert f"{total.group(1)} min for sections 1–9" in runtime
    assert f"{loop.group(1)} min of loop-scramble runs" in runtime
    assert f"{total.group(1)} min total" not in runtime
