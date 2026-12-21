"""optic_columns refuses a body assigned to two different optic columns.

The same body id in two columns used to be silently overwritten by the
later row, so the photoreceptor got the second column's azimuth with no
sign anything was wrong. Repeating the same assignment is fine.
"""
import zipfile

import pytest

pytest.importorskip("pyarrow")   # build is the flybrain[build] extra

from flybrain.build import optic_columns

NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'


def _workbook(path, rows):
    names = sorted({name for name, _ in rows})
    strings = "".join(f"<si><t>{name}</t></si>" for name in names)
    body_rows = "".join(
        f'<row r="{i + 2}"><c r="A{i + 2}" t="s"><v>{names.index(name)}</v></c>'
        f'<c r="B{i + 2}"><v>{body}</v></c></row>'
        for i, (name, body) in enumerate(rows))
    sheet = (f'<worksheet {NS}><sheetData><row r="1"/>'
             f"{body_rows}</sheetData></worksheet>")
    empty = f'<worksheet {NS}><sheetData><row r="1"/></sheetData></worksheet>'
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", f"<sst {NS}>{strings}</sst>")
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
        archive.writestr("xl/worksheets/sheet2.xml", empty)
    return path


def test_optic_columns_refuses_a_body_in_two_columns(tmp_path):
    path = _workbook(tmp_path / "optic.xlsx",
                     [("ME_L_col_1_2", 12345), ("ME_R_col_3_4", 12345)])
    with pytest.raises(ValueError, match="12345.*two optic columns"):
        optic_columns(path)


def test_optic_columns_allows_the_same_assignment_twice(tmp_path):
    path = _workbook(tmp_path / "optic.xlsx",
                     [("ME_L_col_1_2", 12345), ("ME_L_col_1_2", 12345)])
    assert optic_columns(path) == {12345: ("L", 1, 2)}
