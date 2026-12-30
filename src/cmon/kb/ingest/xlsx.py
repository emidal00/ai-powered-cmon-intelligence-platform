""".xlsx reader: zipfile + ElementTree, no third-party library.

Reads every worksheet in workbook order: shared and inline strings, numbers, booleans, error values, and
dates (from the cell style's number format, 1900 or 1904 date system). Formulas are never evaluated: the value
the file has cached is used and the cell is marked ``formula``. Merged ranges are flagged; the top-left value is
also given to every covered cell, marked ``merged_from``, so a merged header still names each column. Hidden
sheets, chart sheets, macros (``macro_present``: never run) and external links (never fetched) are flagged.
Rows the file does not contain are not counted; rows present but empty are counted and skipped. Embedded
images (xl/media) go to OCR when it is available. One table per worksheet (``table: 1``).
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from cmon.kb.ingest.model import (DAMAGED, EMPTY, NOT_A_WORKSHEET, OVER_LIMIT, PART_MISSING, Extraction, cell,
                                  col_letter, tabulate)
from cmon.kb.ingest.ocr import Ocr, add_image
from cmon.kb.ingest.safety import IngestError, Limits, SafeZip, ns_local, parse_xml

_REF = re.compile(r"^([A-Z]{1,3})(\d+)$")
_BUILTIN_DATE = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | set(range(50, 59))
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _col_num(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


def _split_ref(ref: str) -> tuple[int, int]:
    m = _REF.match(ref or "")
    if not m:
        raise ValueError(ref)
    return int(m.group(2)), _col_num(m.group(1))


def _texts(el: Any) -> str:
    """All <t> text under a shared or inline string, skipping phonetic runs (<rPh>)."""
    out: list[str] = []

    def walk(node: Any) -> None:
        name = ns_local(node.tag)
        if name == "rPh":
            return
        if name == "t" and node.text:
            out.append(node.text)
        for child in node:
            walk(child)
    walk(el)
    return "".join(out)


def _is_date_format(code: str) -> bool:
    code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", code.lower())
    return code not in ("general", "@") and any(ch in code for ch in "dmyhs")


def _target(base: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    parts = (base.rsplit("/", 1)[0] + "/" + target).split("/")
    out: list[str] = []
    for p in parts:
        if p == "..":
            if out:
                out.pop()
        elif p and p != ".":
            out.append(p)
    return "/".join(out)


def read_xlsx(data: bytes, x: Extraction, limits: Limits = Limits(), ocr: Ocr | None = None) -> None:
    z = SafeZip(data, limits)
    wb = parse_xml(z.read("xl/workbook.xml"))
    date1904 = any(ns_local(e.tag) == "workbookPr" and e.get("date1904") in ("1", "true") for e in wb.iter())
    epoch = datetime(1904, 1, 1) if date1904 else datetime(1899, 12, 30)
    rels: dict[str, str] = {}
    if z.has("xl/_rels/workbook.xml.rels"):
        for r in parse_xml(z.read("xl/_rels/workbook.xml.rels")):
            rels[r.get("Id", "")] = _target("xl/workbook.xml", r.get("Target", ""))
    shared: list[str] = []
    if z.has("xl/sharedStrings.xml"):
        shared = [_texts(si) for si in parse_xml(z.read("xl/sharedStrings.xml")) if ns_local(si.tag) == "si"]
    date_styles: set[int] = set()
    if z.has("xl/styles.xml"):
        st = parse_xml(z.read("xl/styles.xml"))
        custom = {int(f.get("numFmtId", "-1")): f.get("formatCode", "") for f in st.iter()
                  if ns_local(f.tag) == "numFmt"}
        xfs = next((e for e in st.iter() if ns_local(e.tag) == "cellXfs"), None)
        for i, xf in enumerate(xfs if xfs is not None else []):
            fid = int(xf.get("numFmtId", "0"))
            if fid in _BUILTIN_DATE or (fid in custom and _is_date_format(custom[fid])):
                date_styles.add(i)
    if any(n.lower().endswith("vbaproject.bin") for n in z.names):
        x.flag("macro_present", "MACRO_PRESENT", "the workbook contains macros; they are never run, data only is read")
    if any(n.startswith("xl/externalLinks/") for n in z.names):
        x.flag("external_links", "EXTERNAL_LINK", "the workbook links to other workbooks; linked values are not "
                                                 "fetched, only the cached values are read")
    sheets = [s for s in wb.iter() if ns_local(s.tag) == "sheet"]
    x.meta["sheets"] = []
    cells_total = 0
    for idx, s in enumerate(sheets, 1):
        name = s.get("name") or f"Sheet{idx}"
        state = s.get("state") or "visible"
        rid = s.get(f"{{{R_NS}}}id") or s.get("id") or ""
        path = rels.get(rid, "")
        x.meta["sheets"].append({"name": name, "index": idx, "state": state})
        sloc = {"sheet": name}
        if state != "visible":
            x.flag("hidden_sheet", "HIDDEN_SHEET", f"sheet is {state}; it is read like any other", sheet=name)
        if not path or not z.has(path):
            x.reconciliation.note("sheet", sloc, "rejected", PART_MISSING, "the sheet part is missing from the file")
            continue
        if "/worksheets/" not in path:
            x.reconciliation.note("sheet", sloc, "skipped", NOT_A_WORKSHEET, "a chart or dialog sheet, not cells")
            continue
        try:
            root = parse_xml(z.read(path))
        except IngestError as exc:
            if exc.code in ("zip_bomb", "xml_entities"):
                raise
            x.reconciliation.note("sheet", sloc, "rejected", DAMAGED, str(exc))
            continue
        tloc = {"sheet": name, "table": 1}
        grid: list[tuple[int, list[dict[str, Any]]]] = []
        next_row = 0
        for row in root.iter():
            if ns_local(row.tag) != "row":
                continue
            rn = int(row.get("r") or next_row + 1)
            next_row = rn
            cells: list[dict[str, Any]] = []
            next_col = 0
            for c in row:
                if ns_local(c.tag) != "c":
                    continue
                ref = c.get("r")
                try:
                    cn = _split_ref(ref)[1] if ref else next_col + 1
                except ValueError:
                    cn = next_col + 1
                next_col = cn
                value, vtype = _value(c, shared, date_styles, epoch)
                f_el = next((e for e in c if ns_local(e.tag) == "f"), None)
                if value is None and f_el is None:
                    continue
                extra = {"formula": True} if f_el is not None else {}
                cells.append(cell(value, vtype, {**tloc, "row": rn, "col": cn}, **extra))
            cells_total += len(cells)
            if cells_total > limits.max_cells:
                x.reconciliation.note("row", {**tloc, "row": rn}, "skipped", OVER_LIMIT,
                                      f"over the {limits.max_cells}-cell file limit")
                continue
            grid.append((rn, cells))
        merges = sorted(m.get("ref") for m in root.iter() if ns_local(m.tag) == "mergeCell" and m.get("ref"))
        if merges:
            _apply_merges(x, name, tloc, grid, merges)
        blk = tabulate(x, grid, tloc, limits.max_rows, merged=merges)
        if blk is None:
            x.reconciliation.note("sheet", sloc, "skipped", EMPTY, "empty sheet")
        else:
            x.reconciliation.note("sheet", sloc, "accepted")
            x.reconciliation.note("table", tloc, "accepted")
    for part in (n for n in z.names if n.startswith("xl/media/")):
        add_image(x, z.read(part), {"part": part}, ocr, limits, label=part)


def _value(c: Any, shared: list[str], date_styles: set[int], epoch: datetime) -> tuple[Any, str]:
    t = c.get("t") or "n"
    v_el = next((e for e in c if ns_local(e.tag) == "v"), None)
    v = v_el.text if v_el is not None else None
    if t == "s":
        try:
            return (shared[int(v)] if v is not None else None), "string"
        except (ValueError, IndexError):
            return None, "unreadable"
    if t == "inlineStr":
        is_el = next((e for e in c if ns_local(e.tag) == "is"), None)
        return (_texts(is_el) if is_el is not None else None), "string"
    if t == "str":
        return v, "string"
    if t == "b":
        return ((v == "1") if v is not None else None), "boolean"
    if t == "e":
        return v, "error"
    if v is None:
        return None, "string"
    try:
        num = float(v)
    except ValueError:
        return v, "string"
    if int(c.get("s") or 0) in date_styles:
        try:
            dt = epoch + timedelta(days=num)
        except OverflowError:
            return num, "number"
        return (dt.date().isoformat() if num == int(num) else dt.isoformat(timespec="seconds")), "date"
    if num.is_integer() and "." not in v and "e" not in v.lower():
        return int(num), "number"
    return num, "number"


MAX_MERGE_CELLS = 10_000


def _apply_merges(x: Extraction, sheet: str, tloc: dict[str, Any], grid: list[tuple[int, list[dict[str, Any]]]],
                  merges: list[str]) -> None:
    """Repeat each merged range's top-left value in its covered cells (marked ``merged_from``). One flag per sheet."""
    rows = {n: cs for n, cs in grid}
    too_big = []
    for m in merges:
        try:
            a, b = m.split(":") if ":" in m else (m, m)
            (r0, c0), (r1, c1) = _split_ref(a), _split_ref(b)
        except ValueError:
            too_big.append(m)
            continue
        if (r1 - r0 + 1) * (c1 - c0 + 1) > MAX_MERGE_CELLS:
            too_big.append(m)
            continue
        top = next((c for c in rows.get(r0, []) if c["col"] == c0), None)
        if top is None:
            continue
        top["merge"] = m
        for r in range(r0, r1 + 1):
            if r not in rows:
                rows[r] = []
                grid.append((r, rows[r]))
            for cn in range(c0, c1 + 1):
                if (r, cn) == (r0, c0) or any(c["col"] == cn for c in rows[r]):
                    continue
                rows[r].append(cell(top["value"], top["type"], {**tloc, "row": r, "col": cn}, merged_from=top["ref"]))
            rows[r].sort(key=lambda c: c["col"])
    grid.sort(key=lambda rc: rc[0])
    x.flag("merged_cells", "MERGED_CELLS", f"{len(merges)} merged range(s); the top-left value is repeated in the "
                                           "covered cells (marked merged_from)", sheet=sheet)
    if too_big:
        x.flag("merged_cells", "MERGED_CELLS", f"{len(too_big)} merged range(s) too large or unreadable; not "
                                               "repeated", sheet=sheet)
