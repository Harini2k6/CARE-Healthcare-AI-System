"""Read-only XLSX reader built on the Python standard library (zipfile + ElementTree).

openpyxl is not installed in this environment and Phase 3 rules forbid unnecessary installs.
An .xlsx file is a zip archive of XML parts; this module reads one worksheet into a list
of rows. It never writes to the workbook.

Supported cell types: shared strings, inline strings, formula strings, booleans, numbers.
Numbers are returned as int when integral, else float. Empty cells are returned as None.
"""

from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

_NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS = {"m": _NS_MAIN, "r": _NS_REL}
_CELL_REF = re.compile(r"([A-Z]+)")


def _column_index(cell_ref: str) -> int:
    letters = _CELL_REF.match(cell_ref).group(1)
    index = 0
    for ch in letters:
        index = index * 26 + (ord(ch) - 64)
    return index - 1


def _text(element: ET.Element) -> str:
    return "".join(t.text or "" for t in element.iter(f"{{{_NS_MAIN}}}t"))


def list_sheets(path: str | Path) -> list[str]:
    with zipfile.ZipFile(path) as zf:
        workbook = ET.fromstring(zf.read("xl/workbook.xml"))
    return [s.get("name") for s in workbook.find("m:sheets", _NS)]


def read_sheet(path: str | Path, sheet_name: str) -> list[list[object]]:
    """Return the worksheet as a rectangular list of rows (first row = header)."""
    with zipfile.ZipFile(path) as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            shared = [_text(si) for si in root.findall("m:si", _NS)]

        workbook = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        targets = {r.get("Id"): r.get("Target") for r in rels}
        target = None
        for sheet in workbook.find("m:sheets", _NS):
            if sheet.get("name") == sheet_name:
                target = targets[sheet.get(f"{{{_NS_REL}}}id")]
                break
        if target is None:
            raise KeyError(f"Sheet {sheet_name!r} not found; available: {list_sheets(path)}")
        target = target.lstrip("/")
        if not target.startswith("xl/"):
            target = "xl/" + target
        sheet_root = ET.fromstring(zf.read(target))

    rows: list[list[object]] = []
    for row in sheet_root.iter(f"{{{_NS_MAIN}}}row"):
        values: dict[int, object] = {}
        for cell in row.findall("m:c", _NS):
            cell_type = cell.get("t")
            v = cell.find("m:v", _NS)
            if cell_type == "s" and v is not None:
                value: object = shared[int(v.text)]
            elif cell_type == "inlineStr":
                value = _text(cell)
            elif cell_type == "b" and v is not None:
                value = int(v.text)
            elif cell_type in ("str", "e") and v is not None:
                value = v.text
            elif v is not None and v.text is not None:
                number = float(v.text)
                value = int(number) if number.is_integer() else number
            else:
                value = None
            values[_column_index(cell.get("r"))] = value
        if values:
            rows.append([values.get(i) for i in range(max(values) + 1)])

    width = max((len(r) for r in rows), default=0)
    return [r + [None] * (width - len(r)) for r in rows]
