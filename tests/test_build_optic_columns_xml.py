"""optic_columns handles .0 numeric body IDs, inlineStr cells, empty <v/> tags, and variable sheet counts."""
import zipfile

import pytest

pytest.importorskip("pyarrow")
from flybrain.build import optic_columns

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def test_optic_columns_handles_float_zero_body_ids_empty_v_and_shared_strings(tmp_path):
    xlsx = tmp_path / "optic.xlsx"
    sst = f"""<?xml version="1.0" encoding="UTF-8"?>
    <sst xmlns="{NS}" count="2" uniqueCount="2">
      <si><t>column</t></si>
      <si><t>ME_L_col_3_7</t></si>
    </sst>"""
    sheet1 = f"""<?xml version="1.0" encoding="UTF-8"?>
    <worksheet xmlns="{NS}">
      <sheetData>
        <row r="1"><c r="A1" t="s"><v>0</v></c></row>
        <row r="2">
          <c r="A2" t="s"><v>1</v></c>
          <c r="B2"><v>10001.0</v></c>
          <c r="C2"><v/></c>
          <c r="E2"><v>9007199254740993.0</v></c>
        </row>
      </sheetData>
    </worksheet>"""
    with zipfile.ZipFile(xlsx, "w") as zf:
        zf.writestr("xl/sharedStrings.xml", sst)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1)

    got = optic_columns(xlsx)
    assert got == {
        10001: ("L", 3, 7),
        9007199254740993: ("L", 3, 7),
    }


def test_optic_columns_supports_inline_strings_without_shared_strings_table(tmp_path):
    xlsx = tmp_path / "inline.xlsx"
    sheet1 = f"""<?xml version="1.0" encoding="UTF-8"?>
    <worksheet xmlns="{NS}">
      <sheetData>
        <row r="1"><c r="A1" t="inlineStr"><is><t>header</t></is></c></row>
        <row r="2">
          <c r="A2" t="inlineStr"><is><t>ME_R_col_12_4</t></is></c>
          <c r="B2"><v>4242</v></c>
          <c r="C2"><v>12.5</v></c>
          <c r="E2"><v>-7</v></c>
        </row>
      </sheetData>
    </worksheet>"""
    with zipfile.ZipFile(xlsx, "w") as zf:
        zf.writestr("xl/worksheets/sheet1.xml", sheet1)

    assert optic_columns(xlsx) == {4242: ("R", 12, 4)}
