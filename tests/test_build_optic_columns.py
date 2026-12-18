"""optic_columns reads inline-string workbooks (flybrain/build.py).

Some xlsx writers store text as inline strings (<is>) instead of shared
strings, and such a workbook has no xl/sharedStrings.xml. The column label
must still be read, or every photoreceptor in that column loses its azimuth.
"""
import zipfile

from flybrain.build import optic_columns

NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'


def _sheet(rows):
    return f"<worksheet {NS}><sheetData>{rows}</sheetData></worksheet>"


def _workbook(path, sheet1, sheet2, shared=None):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("xl/worksheets/sheet1.xml", sheet1)
        archive.writestr("xl/worksheets/sheet2.xml", sheet2)
        if shared is not None:
            archive.writestr("xl/sharedStrings.xml", shared)


def test_inline_string_label_without_shared_strings(tmp_path):
    header = '<row r="1"><c r="A1" t="inlineStr"><is><t>column</t></is></c></row>'
    row = ('<row r="2"><c r="A2" t="inlineStr"><is><t>ME_L_col_2_3</t></is></c>'
           '<c r="B2"><v>123</v></c><c r="C2"><v>456</v></c></row>')
    book = tmp_path / "optic.xlsx"
    _workbook(book, _sheet(header + row), _sheet(header))
    assert optic_columns(book) == {123: ("L", 2, 3), 456: ("L", 2, 3)}


def test_shared_string_label_still_read(tmp_path):
    shared = f"<sst {NS}><si><t>column</t></si><si><t>ME_R_col_4_5</t></si></sst>"
    header = '<row r="1"><c r="A1" t="s"><v>0</v></c></row>'
    row = '<row r="2"><c r="A2" t="s"><v>1</v></c><c r="E2"><v>789</v></c></row>'
    book = tmp_path / "optic.xlsx"
    _workbook(book, _sheet(header), _sheet(header + row), shared)
    assert optic_columns(book) == {789: ("R", 4, 5)}
