"""Extracted blocks + confirmed mappings -> claims, with a reconciliation item for everything read.

Input blocks follow kb-contract v2 section 1 (produced by ``cmon.kb.ingest``, Omar):
``{block_id, document_id, kind: table|text|image|unsupported, locator, content}``.

- ``table``: ``content = {"columns": [...], "rows": [[...], ...]}``, locator ``{sheet, table}``. Rows are read only
  through a CONFIRMED mapping (business rules 1: "a column is extracted only through a header mapping that the
  admin confirms"). Without one, every row is ``NO_MAPPING``.
- ``text``: ``content = {"text": str, "candidates": [...]}``. Candidates come from the text rules (Omar) and are
  INFERRED; a block with none is "statement not extracted", never guessed.
- ``image``: ``content = {"candidates": [...], "diagram": bool, "reason": str}``. OCR candidates are INFERRED with
  method OCR and flagged for review; a diagram's edges are never read (``DIAGRAM_EDGES_NOT_READ``).
- ``unsupported``: ``UNSUPPORTED_FORMAT`` with the reader's reason.

A confirmed mapping (``mapping_signature`` identifies a header set, so one confirmation is reused)::

    {"entity_type": "ci", "subtype": "server", "columns": {"<header>": "<field>", ...}}

Fields: ``id``, ``name``, ``country``, ``subtype``, ``owning_country``, ``shared_by`` (countries using it),
``alias``, ``monitored_as:<tool>``, ``attr:<name>``, ``rel:<type>:<target type>[:<subtype>]``,
``rev:<type>:<source type>[:<subtype>]`` (the other entity points at this row), ``skip``, ``out_of_scope``.
EOL, version, patch and licence columns are out of scope whatever the mapping says (business rules P-6).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from cmon.intake import _personal
from cmon.kb.model.normalise import norm_key, norm_text, short_hash
from cmon.kb.model.schema import (CI_TYPES, DOCUMENTED, ENTITY_TYPES, INFERRED, LOC_TYPES, OUT_OF_SCOPE_HEADERS,
                                  RELATIONSHIP_TYPES)

_SPLIT = re.compile(r"\s*[,;\n]\s*")
_COUNTRY = re.compile(r"^[A-Z]{2}$")
FREE_TEXT_FIELDS = ("name", "owner_team", "oncall_ref", "description", "contact", "notes")


class MappingError(ValueError):
    pass


@dataclass(frozen=True)
class Ref:
    type: str
    id: str
    subtype: str | None = None
    country: str | None = None  # a row's own country column, when mapped


@dataclass
class Claim:
    kind: str  # entity | attribute | relationship
    subject: Ref
    predicate: str
    object: Ref | None = None
    value: Any = None
    attributes: dict = field(default_factory=dict)
    method: str = "TABLE_MAPPING"
    evidence_class: str = DOCUMENTED
    confidence: str | None = None
    flags: tuple = ()


@dataclass
class Item:
    """One read unit (a table row, a text block, an image) and what became of it."""
    document_id: str
    block_id: str
    container: dict  # {sheet, table} or {page, section}
    locator: dict
    text: str
    claims: list[Claim] = field(default_factory=list)
    outcome: str | None = None  # accepted | rejected | skipped | unresolved
    reason_code: str | None = None
    reason: str = ""

    def close(self, outcome: str, code: str | None = None, reason: str = "") -> "Item":
        if self.outcome is None:
            self.outcome, self.reason_code, self.reason = outcome, code, reason
        return self


def mapping_signature(columns: list) -> str:
    return short_hash(*sorted(norm_key(c) for c in columns), n=24)


def _type(t: Any) -> str:
    k = norm_key(t or "")
    if k in ENTITY_TYPES or k == "monitoring_tool":
        return k
    raise MappingError(f"unknown entity type {t!r}; one of {', '.join(ENTITY_TYPES + ('monitoring_tool',))}")


def _subtype(t: str, s: Any) -> str | None:
    if s in (None, ""):
        return None
    k = norm_key(s)
    allowed = CI_TYPES if t == "ci" else LOC_TYPES if t == "location" else None
    if allowed is not None and k not in allowed:
        raise MappingError(f"unknown {t} subtype {s!r}; one of {', '.join(allowed)}")
    return k


def validate_mapping(m: dict) -> dict:
    """A confirmed mapping in canonical form, or MappingError."""
    if not isinstance(m, dict) or not isinstance(m.get("columns"), dict):
        raise MappingError("a mapping needs 'entity_type' and 'columns'")
    et = _type(m.get("entity_type"))
    cols = {}
    for h, f in m["columns"].items():
        f = str(f).strip()
        head = f.split(":")
        if f in ("id", "name", "country", "subtype", "owning_country", "shared_by", "alias", "skip", "out_of_scope"):
            pass
        elif head[0] == "attr" and len(head) == 2 and norm_key(head[1]):
            f = f"attr:{norm_key(head[1])}"
        elif head[0] == "monitored_as" and len(head) == 2 and norm_text(head[1]):
            f = f"monitored_as:{norm_text(head[1])}"
        elif head[0] in ("rel", "rev") and len(head) in (3, 4):
            rt = norm_key(head[1])
            if rt not in RELATIONSHIP_TYPES:
                raise MappingError(f"{h}: unknown relationship type {head[1]!r}")
            tt = _type(head[2])
            st = _subtype(tt, head[3]) if len(head) == 4 else None
            f = ":".join([head[0], rt, tt] + ([st] if st else []))
        else:
            raise MappingError(f"{h}: unknown field {f!r}")
        cols[norm_text(h)] = f
    if "id" not in cols.values():
        raise MappingError("a mapping needs one 'id' column")
    return {"entity_type": et, "subtype": _subtype(et, m.get("subtype")), "columns": dict(sorted(cols.items()))}


def _ref(d: dict) -> Ref:
    t = _type(d.get("type"))
    return Ref(t, norm_text(d.get("id") or ""), _subtype(t, d.get("subtype")), d.get("country"))


def read(document_id: str, blocks: list[dict], mappings: dict[str, dict], country: str) -> tuple[list[Item], list]:
    """Items in ``(block order, row)`` order, and the out-of-scope columns (P-6) as ``{block_id, column}``."""
    items, not_extracted = [], []
    for b in blocks:
        kind, bid, loc = b.get("kind"), str(b["block_id"]), dict(b.get("locator") or {})
        content = b.get("content") or {}
        container = {k: loc[k] for k in ("sheet", "table", "page", "section") if k in loc}
        if kind == "table":
            _table(document_id, bid, container, content, mappings, country, items, not_extracted)
        elif kind in ("text", "image"):
            it = Item(document_id, bid, container, loc, norm_text(content.get("text") or "")[:500])
            ocr = kind == "image"
            for c in content.get("candidates") or []:
                cl = _candidate(c, ocr)
                if cl is None:
                    not_extracted.append({"block_id": bid, "column": c.get("predicate"), "reason": "out of scope"})
                    continue
                it.claims.append(cl)
            if kind == "image" and not it.claims:
                it.close("skipped", "IMAGE_NOT_READ", content.get("reason") or "image not read")
            elif not it.claims:
                it.close("skipped", "STATEMENT_NOT_EXTRACTED", "no rule recognised a statement; nothing guessed")
            items.append(it)
            if kind == "image" and content.get("diagram"):
                items.append(Item(document_id, bid, container, {**loc, "part": "edges"}, "").close(
                    "skipped", "DIAGRAM_EDGES_NOT_READ", "connections, arrows and layout are never interpreted"))
        else:
            items.append(Item(document_id, bid, container, loc, "").close(
                "skipped", "UNSUPPORTED_FORMAT", (content or {}).get("reason") or f"block kind {kind!r} not read"))
    return items, not_extracted


def _candidate(c: dict, ocr: bool) -> Claim | None:
    pred = norm_key(c.get("predicate") or "")
    if pred in OUT_OF_SCOPE_HEADERS:
        return None
    subj = _ref(c.get("subject") or {})
    method = "OCR" if ocr else "TEXT_RULE"
    conf = "LOW" if ocr else (c.get("confidence") or "MEDIUM")
    flags = ("OCR",) if ocr else ("TEXT_RULE",)
    if c.get("object"):
        return Claim("relationship", subj, pred, _ref(c["object"]), attributes=dict(c.get("attributes") or {}),
                     method=method, evidence_class=INFERRED, confidence=conf, flags=flags)
    if pred in ("is_a", "exists"):
        return Claim("entity", subj, "is_a", value=subj.subtype or subj.type, method=method, evidence_class=INFERRED,
                     confidence=conf, flags=flags)
    return Claim("attribute", subj, pred, value=_val(c.get("value")), method=method, evidence_class=INFERRED,
                 confidence=conf, flags=flags)


def _val(v: Any) -> Any:
    return norm_text(v) if isinstance(v, str) else v


def _table(doc_id, bid, container, content, mappings, country, items, not_extracted) -> None:
    columns = [norm_text(c) for c in content.get("columns") or []]
    rows = content.get("rows") or []
    m = mappings.get(mapping_signature(columns))
    for c in columns:
        if norm_key(c) in OUT_OF_SCOPE_HEADERS or (m and m["columns"].get(c) == "out_of_scope"):
            not_extracted.append({"block_id": bid, "column": c, "reason": "out of scope (P-6)"})
    seen = set()
    for r_i, row in enumerate(rows):
        loc = {**container, "row": r_i + 1}
        cells = {c: norm_text(v) if v is not None else "" for c, v in zip(columns, row)}
        it = Item(doc_id, bid, container, loc, " | ".join(f"{c}={v}" for c, v in cells.items() if v)[:500])
        items.append(it)
        if not any(cells.values()):
            it.close("skipped", "EMPTY", "empty row")
            continue
        if m is None:
            it.close("skipped", "NO_MAPPING", "no confirmed mapping for this table's headers")
            continue
        sig = json.dumps(cells, sort_keys=True)
        if sig in seen:
            it.close("skipped", "DUPLICATE_ROW", "the same row appears earlier in this table")
            continue
        seen.add(sig)
        _row(it, m, cells, country)


def _row(it: Item, m: dict, cells: dict, country: str) -> None:
    f = {c: m["columns"].get(c, "skip") for c in cells}
    by = {v: c for c, v in f.items()}
    ident = cells.get(by["id"], "")
    if not ident:
        it.close("skipped", "EMPTY", "no identifier in this row")
        return
    row_cc = cells.get(by.get("country", ""), "").upper() or None
    if row_cc and not _COUNTRY.match(row_cc):
        it.close("rejected", "INVALID_VALUE", f"country {row_cc!r} is not a two-letter code")
        return
    shared = [x.upper() for x in _SPLIT.split(cells.get(by.get("shared_by", ""), "")) if x]
    owner = cells.get(by.get("owning_country", ""), "").upper() or None
    if row_cc and row_cc != country and not shared and owner is None:
        it.close("skipped", "OUT_OF_SCOPE_COUNTRY", f"row is for {row_cc}; this run is for {country}")
        return
    for c, v in cells.items():
        if v and f[c] in ("name", "attr:owner_team", "attr:oncall_ref") and _personal(v):
            it.close("rejected", "INVALID_VALUE", f"{c} looks like personal data ('@' or 6+ digits); value not shown")
            return
    et = m["entity_type"]
    st = m.get("subtype")
    if by.get("subtype") and cells.get(by["subtype"]):
        try:
            st = _subtype(et, cells[by["subtype"]])
        except MappingError as exc:
            it.close("rejected", "INVALID_VALUE", str(exc))
            return
    subj = Ref(et, ident, st, row_cc)
    claims = [Claim("entity", subj, "is_a", value=st or et)]
    if owner:
        claims.append(Claim("attribute", subj, "owning_country", value=owner))
    for cc in shared:
        claims.append(Claim("relationship", subj, "shared_by", Ref("location", cc, "country", cc)))
    for c, v in cells.items():
        kind = f[c]
        if not v or kind in ("id", "country", "subtype", "skip", "out_of_scope", "owning_country", "shared_by") \
                or norm_key(c) in OUT_OF_SCOPE_HEADERS:
            continue
        if kind == "name":
            claims.append(Claim("attribute", subj, "name", value=v))
        elif kind == "alias":
            for a in _SPLIT.split(v):
                if a:
                    claims.append(Claim("attribute", subj, "alias", value=a, evidence_class=INFERRED))
        elif kind.startswith("monitored_as:"):
            for a in _SPLIT.split(v):
                if a:  # I-6: a proposal until confirmed
                    claims.append(Claim("relationship", Ref("monitoring_tool", kind.split(":", 1)[1]), "monitored_as",
                                        subj, attributes={"resource_id": a}, evidence_class=INFERRED,
                                        confidence="MEDIUM"))
        elif kind.startswith("attr:"):
            claims.append(Claim("attribute", subj, kind[5:], value=v))
        else:
            mode, rt, tt, *rest = kind.split(":")
            for part in _SPLIT.split(v):
                if not part:
                    continue
                other = Ref(tt, part, rest[0] if rest else None)
                claims.append(Claim("relationship", subj, rt, other) if mode == "rel"
                              else Claim("relationship", other, rt, subj))
    it.claims = claims
