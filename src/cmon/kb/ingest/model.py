"""The neutral "extracted blocks" structure every reader emits (schema ``cmon.kb.extract/1``, kb-contract §1).

- ``document``: ``{document_id, sha256, size, format}``. ``document_id`` comes from the content alone
  (``D-`` + the first 16 hex characters of sha256), so the same bytes are the same document whatever the name.
- ``blocks``: ``{block_id, document_id, kind: table|text|image|unsupported, locator, content, method, confidence}``.
  - table content: ``headers`` and ``rows``; every cell has its own locator ``{sheet, table, row, col}`` and ``ref``.
  - text content: ``paragraphs``; every paragraph has its own locator ``{page, section, paragraph}``.
  - image content: what the image is and what OCR read from it. OCR text is also emitted as a text block with
    ``method: "OCR"`` and ``review_needed: true``.
- ``flags``: things a person should know (merged cells, macros, scanned pages, tracked changes), each with a
  ``reason_code``, a ``reason`` and a locator.
- ``reconciliation``: every document, sheet, page, table, section, paragraph, image and row is counted as read,
  then as exactly one of accepted, rejected, skipped or unresolved. ``read = accepted + rejected + skipped +
  unresolved`` holds for every unit kind. Each item not accepted is listed with its locator, reason code and
  reason. Nothing is dropped silently.

The statuses mean:
- ``skipped``: content that is not data (an empty row, a title above the header, a blank page, an item over a
  limit);
- ``unresolved``: content that could not be read and needs a person (an image with no OCR, undecodable text);
- ``rejected``: content that is invalid (a damaged part).

Values are kept as data (strings, numbers, ISO dates). Nothing is evaluated. There are no timestamps, so the same
bytes always give the same extraction. Standard library only.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

SCHEMA = "cmon.kb.extract/1"
READER_VERSION = "2"  # 2: CMON reference files (cmon.kb.legacy). Bump when any reader's output changes; part of the reparse cache key
STATUSES = ("accepted", "rejected", "skipped", "unresolved")
UNITS = ("document", "sheet", "page", "table", "section", "paragraph", "image", "row")

# Reason codes (kb-contract §1, plus the ones the readers need).
UNSUPPORTED_FORMAT = "UNSUPPORTED_FORMAT"
IMAGE_NOT_READ = "IMAGE_NOT_READ"
EMPTY = "EMPTY"
INVALID_VALUE = "INVALID_VALUE"
ABOVE_HEADER = "ABOVE_HEADER"
OVER_LIMIT = "OVER_LIMIT"
TEXT_NOT_DECODED = "TEXT_NOT_DECODED"
NOT_A_WORKSHEET = "NOT_A_WORKSHEET"
PART_MISSING = "PART_MISSING"
DAMAGED = "DAMAGED"
OCR_NO_TEXT = "OCR_NO_TEXT"

TABLE, TEXT, IMAGE, UNSUPPORTED = "table", "text", "image", "unsupported"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def document_id(sha: str) -> str:
    return "D-" + sha[:16]


def col_letter(n: int) -> str:
    """1 -> A, 27 -> AA."""
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def loc(**where: Any) -> dict[str, Any]:
    """A locator: only the keys that apply (None values are dropped)."""
    return {k: v for k, v in where.items() if v is not None}


@dataclass
class Reconciliation:
    counts: dict[str, dict[str, int]] = field(default_factory=dict)
    items: list[dict[str, Any]] = field(default_factory=list)

    def note(self, unit: str, locator: dict[str, Any], status: str, reason_code: str | None = None,
             reason: str | None = None, *, listed: bool | None = None) -> None:
        if status not in STATUSES or unit not in UNITS:
            raise ValueError(f"{unit}/{status}")
        if status != "accepted" and not reason_code:
            raise ValueError("a non-accepted item needs a reason code")
        c = self.counts.setdefault(unit, {"read": 0, **{s: 0 for s in STATUSES}})
        c["read"] += 1
        c[status] += 1
        if listed is None:  # accepted rows and paragraphs are counted, not listed (there are many)
            listed = status != "accepted" or unit not in ("row", "paragraph")
        if listed:
            self.items.append({"unit": unit, "locator": dict(locator), "status": status,
                               "reason_code": reason_code, "reason": reason})

    def balanced(self) -> bool:
        return all(c["read"] == sum(c[s] for s in STATUSES) for c in self.counts.values())

    def to_dict(self) -> dict[str, Any]:
        return {"counts": {k: dict(v) for k, v in sorted(self.counts.items())}, "items": list(self.items),
                "balanced": self.balanced()}


@dataclass
class Extraction:
    sha256: str
    size: int
    format: str
    blocks: list[dict[str, Any]] = field(default_factory=list)
    flags: list[dict[str, Any]] = field(default_factory=list)
    reconciliation: Reconciliation = field(default_factory=Reconciliation)
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def document_id(self) -> str:
        return document_id(self.sha256)

    def add_block(self, kind: str, locator: dict[str, Any], content: dict[str, Any], *, method: str = "PARSE",
                  confidence: str = "HIGH", **extra: Any) -> dict[str, Any]:
        b = {"block_id": f"{self.document_id}:B{len(self.blocks) + 1:04d}", "document_id": self.document_id,
             "kind": kind, "locator": dict(locator), "content": content, "method": method,
             "confidence": confidence, **extra}
        self.blocks.append(b)
        return b

    def flag(self, kind: str, reason_code: str, reason: str, **where: Any) -> None:
        self.flags.append({"kind": kind, "reason_code": reason_code, "reason": reason, "locator": loc(**where)})

    def to_dict(self) -> dict[str, Any]:
        kinds: dict[str, int] = {}
        for b in self.blocks:
            kinds[b["kind"]] = kinds.get(b["kind"], 0) + 1
        return {"schema": SCHEMA, "reader_version": READER_VERSION,
                "document": {"document_id": self.document_id, "sha256": self.sha256, "size": self.size,
                             "format": self.format},
                "meta": dict(self.meta), "blocks": self.blocks, "flags": self.flags,
                "reconciliation": self.reconciliation.to_dict(),
                "summary": {"blocks": dict(sorted(kinds.items())),
                            "rows": sum(len(b["content"]["rows"]) for b in self.blocks if b["kind"] == TABLE),
                            "flags": len(self.flags)}}


def cell(value: Any, vtype: str, locator: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"col": locator["col"], "ref": f"{col_letter(locator['col'])}{locator['row']}", "value": value,
            "type": vtype, "locator": locator, **extra}


def is_blank(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def _filled(cs: list[dict[str, Any]]) -> int:
    return sum(1 for c in cs if not is_blank(c["value"]))


def _own(cs: list[dict[str, Any]]) -> int:
    """Non-blank cells that hold their own value (a merged range's repeated copies do not count)."""
    return sum(1 for c in cs if not is_blank(c["value"]) and "merged_from" not in c)


def tabulate(x: Extraction, grid: list[tuple[int, list[dict[str, Any]]]], locator: dict[str, Any],
             max_rows: int, *, method: str = "PARSE", confidence: str = "HIGH",
             **extra: Any) -> dict[str, Any] | None:
    """Turn a grid of (row number, cells) into a table block, reconciling every row.

    - Empty columns are dropped and listed in ``empty_columns``.
    - The header is the first row with at least two cells holding their own value (copies from a merged range
      do not count, so a title merged across the columns is not the header), or the only non-blank row. Non-blank rows
      above it are kept in ``preamble`` and skipped as ABOVE_HEADER.
    - Each later row is accepted, skipped as EMPTY, or skipped as OVER_LIMIT.

    Returns None when the grid has no content; the caller then reconciles the container."""
    for n, cs in grid:
        if not _filled(cs):
            x.reconciliation.note("row", {**locator, "row": n}, "skipped", EMPTY, "empty row")
    filled = [(n, cs) for n, cs in grid if _filled(cs)]
    if not filled:
        return None
    used = sorted({c["col"] for _, cs in filled for c in cs if not is_blank(c["value"])})
    empty_cols = sorted({c["col"] for _, cs in grid for c in cs} - set(used))
    hi = next((i for i, (_, cs) in enumerate(filled) if _own(cs) >= min(2, len(used))), 0)
    preamble = []
    for n, cs in filled[:hi]:
        x.reconciliation.note("row", {**locator, "row": n}, "skipped", ABOVE_HEADER,
                              "above the header row (title or note); kept as preamble text")
        preamble.append({"row": n, "text": " ".join(str(c["value"]) for c in cs if not is_blank(c["value"]))})
    hn, hcells = filled[hi]
    by_col = {c["col"]: c for c in hcells}
    headers = [{"col": col, "ref": f"{col_letter(col)}{hn}",
                "text": "" if is_blank(by_col.get(col, {}).get("value")) else str(by_col[col]["value"]).strip(),
                "locator": {**locator, "row": hn, "col": col}} for col in used]
    x.reconciliation.note("row", {**locator, "row": hn}, "accepted")
    rows = []
    for i, (n, cs) in enumerate(filled[hi + 1:]):
        if i >= max_rows:
            x.reconciliation.note("row", {**locator, "row": n}, "skipped", OVER_LIMIT, f"over the {max_rows}-row limit")
            continue
        rows.append({"row": n, "cells": [c for c in cs if c["col"] in used]})
        x.reconciliation.note("row", {**locator, "row": n}, "accepted")
    content = {"header_row": hn, "headers": headers, "rows": rows, "empty_columns": empty_cols,
               "preamble": preamble, **extra}
    return x.add_block(TABLE, locator, content, method=method, confidence=confidence)


def _text(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    return v if isinstance(v, str) else str(v)


def rows_as_dicts(block: dict[str, Any]) -> list[dict[str, Any]]:
    """A table block as ``{header: value}`` rows, the shape ``intake.read_rows`` returns, so an intake mapping
    can be applied to any table read here. A blank header becomes ``column C``; a repeated header gets ``(2)``."""
    names: dict[int, str] = {}
    seen: dict[str, int] = {}
    for h in block["content"]["headers"]:
        base = h["text"] or f"column {col_letter(h['col'])}"
        seen[base] = seen.get(base, 0) + 1
        names[h["col"]] = base if seen[base] == 1 else f"{base} ({seen[base]})"
    out = []
    for r in block["content"]["rows"]:
        d = {name: "" for name in names.values()}
        for c in r["cells"]:
            if c["col"] in names and c["value"] is not None:
                d[names[c["col"]]] = _text(c["value"])
        out.append(d)
    return out
