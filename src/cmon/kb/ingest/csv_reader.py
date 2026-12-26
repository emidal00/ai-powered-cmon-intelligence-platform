"""CSV/TSV, TXT/MD and JSON readers (standard library ``csv`` and ``json``).

Encoding:
- a byte-order mark decides (UTF-8, UTF-16 LE/BE);
- otherwise strict UTF-8 is tried, then Windows-1252;
- Latin-1 is the last resort (it always decodes); that choice is flagged so a person checks accented text.

CSV dialect: sniffed from the first 64 KB among comma, semicolon, tab and pipe. When sniffing fails, comma (tab
for .tsv) is used and flagged. Values stay strings; nothing is converted or evaluated. A value starting with =, +,
-, @ (a spreadsheet formula if the data is opened elsewhere) is marked ``formula_like`` and flagged.

TXT/MD: sections by Markdown headings (``#``), paragraphs split on blank lines; pipe tables become table blocks.
JSON: a list of objects is a table (keys in first-seen order); anything else is one text block.
"""

from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

from cmon.kb.ingest.model import EMPTY, INVALID_VALUE, OVER_LIMIT, TEXT, Extraction, cell, tabulate
from cmon.kb.ingest.safety import IngestError, Limits

_FORMULA_START = ("=", "+", "-", "@")


def decode(data: bytes) -> tuple[str, str, bool]:
    """(text, encoding, guessed). ``guessed`` is True only for the Latin-1 last resort."""
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace"), "utf-8-sig", False
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16").lstrip("\ufeff"), "utf-16", False
        except UnicodeDecodeError:
            raise IngestError("corrupt", "the UTF-16 text is damaged") from None
    for enc in ("utf-8", "cp1252"):
        try:
            return data.decode(enc), enc, False
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1"), "latin-1", True


def _text(data: bytes, x: Extraction) -> str:
    text, enc, guessed = decode(data)
    x.meta["encoding"] = enc
    if guessed:
        x.flag("encoding_guess", "ENCODING_GUESSED",
               "the text is neither UTF-8 nor Windows-1252; it was read as Latin-1, check accented characters")
    return text


def _is_number(v: str) -> bool:
    try:
        float(v)
        return True
    except ValueError:
        return False


def formula_like(v: str) -> bool:
    return len(v) > 1 and v[:1] in _FORMULA_START and not _is_number(v)


def read_csv(data: bytes, x: Extraction, limits: Limits = Limits(), *, tsv: bool = False) -> None:
    text = _text(data, x)
    try:
        delim = csv.Sniffer().sniff(text[:65536], delimiters=",;\t|").delimiter
    except csv.Error:
        delim = "\t" if tsv else ","
        x.flag("dialect_guess", "DIALECT_GUESSED", f"the delimiter could not be detected; {delim!r} was used")
    x.meta["delimiter"] = delim
    tloc = {"table": 1}
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delim, quotechar='"', doublequote=True, strict=False)
    grid: list[tuple[int, list[dict[str, Any]]]] = []
    widths: set[int] = set()
    cells_total = 0
    try:
        for n, row in enumerate(reader, 1):
            cells_total += len(row)
            if cells_total > limits.max_cells:
                x.reconciliation.note("row", {**tloc, "row": n}, "skipped", OVER_LIMIT,
                                      f"over the {limits.max_cells}-cell file limit")
                continue
            cs = [cell(v if v.strip() else None, "string", {**tloc, "row": n, "col": cn},
                       **({"formula_like": True} if formula_like(v) else {})) for cn, v in enumerate(row, 1)]
            if any(c["value"] is not None for c in cs):
                widths.add(len(row))
            grid.append((n, cs))
    except csv.Error:
        raise IngestError("corrupt", "the CSV text could not be split into rows") from None
    if len(widths) > 1:
        x.flag("ragged_rows", "RAGGED_ROWS", f"rows have {len(widths)} different field counts; columns are kept by "
                                             "position")
    if any(c.get("formula_like") for _, cs in grid for c in cs):
        x.flag("formula_like_values", "FORMULA_LIKE", "some values start like a spreadsheet formula; they are kept "
                                                      "as text and must be escaped on export")
    if tabulate(x, grid, tloc, limits.max_rows) is None:
        x.reconciliation.note("table", tloc, "skipped", EMPTY, "no content")
    else:
        x.reconciliation.note("table", tloc, "accepted")


_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_PIPE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_PIPE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


def read_text(data: bytes, x: Extraction, limits: Limits = Limits()) -> None:
    text = _text(data, x)
    path: list[str] = []
    paras: list[dict[str, Any]] = []
    buf: list[str] = []
    pipe: list[tuple[int, str]] = []
    pn = 0
    tables = 0
    other = [0]  # tables in the current section

    def flush_para() -> None:
        nonlocal pn
        if buf:
            pn += 1
            paras.append({"index": pn, "text": " ".join(s.strip() for s in buf),
                          "locator": {"section": " > ".join(path) or None, "paragraph": pn}})
            x.reconciliation.note("paragraph", {"section": " > ".join(path) or None, "paragraph": pn}, "accepted")
            buf.clear()

    def flush_section() -> None:
        flush_para()
        sec = " > ".join(path) or "(before the first heading)"
        if paras:
            x.add_block(TEXT, {"section": sec}, {"path": list(path), "paragraphs": list(paras),
                                                 "text": "\n".join(p["text"] for p in paras)})
            x.reconciliation.note("section", {"section": sec}, "accepted")
        elif other[0]:
            x.reconciliation.note("section", {"section": sec}, "accepted")  # tables only
        elif path:
            x.reconciliation.note("section", {"section": sec}, "skipped", EMPTY, "heading with no text under it")
        paras.clear()
        other[0] = 0

    def flush_pipe() -> None:
        nonlocal tables
        if not pipe:
            return
        flush_para()
        tables += 1
        other[0] += 1
        tloc = {"section": " > ".join(path) or None, "table": tables}
        tloc = {k: v for k, v in tloc.items() if v is not None}
        grid = []
        rn = 0
        for _, line in pipe:
            if _PIPE_RULE.match(line):
                continue
            rn += 1
            parts = [p.strip() for p in line.strip().strip("|").split("|")]
            grid.append((rn, [cell(v or None, "string", {**tloc, "row": rn, "col": cn}) for cn, v in enumerate(parts, 1)]))
        if tabulate(x, grid, tloc, limits.max_rows) is None:
            x.reconciliation.note("table", tloc, "skipped", EMPTY, "empty table")
        else:
            x.reconciliation.note("table", tloc, "accepted")
        pipe.clear()

    for ln, line in enumerate(text.splitlines(), 1):
        if _PIPE_ROW.match(line):
            pipe.append((ln, line))
            continue
        flush_pipe()
        m = _MD_HEADING.match(line)
        if m:
            flush_section()
            level = len(m.group(1))
            path[:] = path[:level - 1] + [m.group(2)]
        elif line.strip():
            buf.append(line)
        else:
            flush_para()
    flush_pipe()
    flush_section()


def read_json(data: bytes, x: Extraction, limits: Limits = Limits()) -> None:
    text = _text(data, x)
    try:
        doc = json.loads(text)  # data only: json never evaluates
    except (json.JSONDecodeError, RecursionError):
        raise IngestError("corrupt", "the JSON is not well formed") from None
    from cmon.kb.legacy import read_legacy, schema_of  # SD-14: an existing CMON reference file
    if schema_of(doc):
        read_legacy(doc, x, limits)
        return
    if isinstance(doc, dict) and len(doc) == 1 and isinstance(next(iter(doc.values())), list):
        x.meta["json_root_key"] = next(iter(doc))
        doc = next(iter(doc.values()))
    if isinstance(doc, list) and doc and all(isinstance(r, dict) for r in doc):
        keys: list[str] = []
        for r in doc:
            for k in r:
                if k not in keys:
                    keys.append(k)
        tloc = {"table": 1}
        grid = [(1, [cell(k, "string", {**tloc, "row": 1, "col": i}) for i, k in enumerate(keys, 1)])]
        nested = 0
        for rn, r in enumerate(doc, 2):
            cs = []
            for i, k in enumerate(keys, 1):
                v = r.get(k)
                if isinstance(v, (dict, list)):
                    nested += 1
                    v = json.dumps(v, sort_keys=True, ensure_ascii=False)
                vtype = "boolean" if isinstance(v, bool) else "number" if isinstance(v, (int, float)) else "string"
                cs.append(cell(v, vtype, {**tloc, "row": rn, "col": i}))
            grid.append((rn, cs))
        if nested:
            x.flag("nested_values", "NESTED_JSON", f"{nested} nested value(s) kept as JSON text")
        tabulate(x, grid, tloc, limits.max_rows)
        x.reconciliation.note("table", tloc, "accepted")
    elif doc in (None, [], {}, ""):
        x.reconciliation.note("section", {"section": "json"}, "skipped", EMPTY, "empty JSON document")
    else:
        if isinstance(doc, list):
            x.flag("json_shape", INVALID_VALUE, "a JSON list whose items are not all objects; read as text")
        body = json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False)
        x.add_block(TEXT, {"section": "json"}, {"path": ["json"], "paragraphs": [
            {"index": 1, "text": body, "locator": {"section": "json", "paragraph": 1}}], "text": body},
                    confidence="MEDIUM")
        x.reconciliation.note("section", {"section": "json"}, "accepted")
