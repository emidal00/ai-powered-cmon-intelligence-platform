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

from cmon.kb.ingest.classify import header_signature
from cmon.kb.ingest.model import col_letter
from cmon.kb.model.normalise import norm_id, norm_key, norm_text
from cmon.kb.model.sentences import other_claims, identifiers, statements
from cmon.kb.model.schema import (CI_TYPES, DOCUMENTED, ENTITY_TYPES, INFERRED, LOC_TYPES, OUT_OF_SCOPE_HEADERS,
                                  RELATIONSHIP_TYPES)

_SPLIT = re.compile(r"\s*[,;\n]\s*")
_COUNTRY = re.compile(r"^[A-Z]{2}$")
FREE_TEXT_FIELDS = ("name", "owner_team", "oncall_ref", "description", "contact", "notes")


_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}")
_DATE_OR_IP = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,3}(?:\.\d{1,3}){3}")
# A phone-like run: digits (with spaces, dashes, dots or brackets) that stand alone, not part of an identifier
# token such as qz-perf-000000 or a serial written as one word.
_PHONE = re.compile(r"(?<![\w-])\+?\(?\d[\d ()-]{6,}\d(?![\w-])")
_DIGITS6 = re.compile(r"(?<![\w-])\d{6,}(?![\w-])")
FREE = "free"            # free text, names, contact and person fields: the existing rule, on standalone digits
IDENTIFIER = "identifier"  # id, hostname, asset, serial, alias: e-mail only, plus formatted phone numbers
VALUE = "value"          # any other value: e-mail and phone patterns


def _personal(v: Any, kind: str = FREE) -> bool:
    """KB personal-data check (contract 7.2; KB-D5). E-mail addresses and phone numbers are kept out of every
    field. The ``no_personal_data`` digit rule (6+ digits) applies to free text and contact or person fields,
    and only to digits standing alone, so identifiers such as ``qz-perf-000000`` are values, not personal
    data. The alert-side rule (``intake._personal``) is unchanged."""
    if not isinstance(v, str) or not v:
        return False
    if _EMAIL.search(v):
        return True
    text = _DATE_OR_IP.sub(" ", v)
    phone = _PHONE.search(text)
    if kind == IDENTIFIER:
        return bool(phone and re.search(r"[ +()]", phone.group(0)))
    if phone:
        return True
    return kind == FREE and bool(_DIGITS6.search(text))


_FREE_FIELDS = ("name", "owner_team", "oncall_ref", "contact", "contact_name", "description", "notes", "owner",
                "manager", "person", "comment", "remarks")
_ID_WORDS = ("id", "host", "hostname", "asset", "serial", "resource", "fqdn", "ip", "ip_address", "tag")


def field_kind(field: str) -> str:
    """The personal-data class of a mapped field."""
    if field in ("id", "alias") or field.startswith(("monitored_as:", "rel:", "rev:")):
        return IDENTIFIER
    name = field.split(":", 1)[1] if ":" in field else field
    if name in _FREE_FIELDS:
        return FREE
    if any(w in name.split("_") for w in _ID_WORDS):
        return IDENTIFIER
    return VALUE


class MappingError(ValueError):
    pass


@dataclass(frozen=True)
class Ref:
    type: str
    id: str
    subtype: str | None = None
    country: str | None = None  # a row's own country column, when mapped
    loose: bool = False  # a text-rule identifier: its type is taken from a known entity with that key, if any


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
    sentence: str | None = None  # the stated sentence (its provenance, AA-2a)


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
    labels: list = field(default_factory=list)  # OCR identifier tokens with no statement (matched, never trusted)
    cell_issues: list = field(default_factory=list)  # (column, reason[, code]): one value flagged, row kept
    held: dict | None = None  # a monitoring row with no inventory identifier: held as a candidate (D5 row 2)

    def close(self, outcome: str, code: str | None = None, reason: str = "") -> "Item":
        if self.outcome is None:
            self.outcome, self.reason_code, self.reason = outcome, code, reason
        return self


def mapping_signature(columns: list) -> str:
    """The ingest classifier's ``header_signature`` (ordered, normalised header texts): one confirmation is
    reused for every table with the same headers."""
    return header_signature([c if isinstance(c, str) else c.get("text", "") for c in columns])


def column_names(columns: list) -> list[str]:
    """Column names as ``cmon.kb.ingest.rows_as_dicts`` gives them (a blank header is ``column C``; a repeated
    header gets `` (2)``). ``columns`` are header texts or ingest header dicts ``{col, text}``."""
    out, seen = [], {}
    for i, c in enumerate(columns):
        text, col = (c, i + 1) if isinstance(c, str) else (c.get("text", ""), c.get("col", i + 1))
        base = norm_text(text) or f"column {col_letter(col)}"
        seen[base] = seen.get(base, 0) + 1
        out.append(base if seen[base] == 1 else f"{base} ({seen[base]})")
    return out


def _type(t: Any) -> str:
    k = norm_key(t or "")
    if k in ENTITY_TYPES or k in VOCAB_ENTITY_TYPES:
        return k
    raise MappingError(f"unknown entity type {t!r}; one of {', '.join(ENTITY_TYPES + VOCAB_ENTITY_TYPES)}")


# vocabulary holders: a monitoring tool, and the country's glossary (abbreviation -> meaning, D5)
VOCAB_ENTITY_TYPES = ("monitoring_tool", "glossary")
# a table with no identifier column names its subject by rule (D5): the one monitoring tool the document names,
# or the country's glossary
SUBJECTS = ("@document_tool", "@glossary")


# Common wording for CI types in inventories (generic vocabulary, not a scenario list).
SUBTYPE_SYNONYMS = {"virtual_machine": "vm", "database": "db_instance", "db": "db_instance",
                    "database_instance": "db_instance", "database_server": "db_instance", "mq": "middleware",
                    "esb": "middleware", "message_queue": "middleware", "integration": "middleware",
                    "network": "network_device", "switch": "network_device", "router": "network_device",
                    "firewall": "network_device", "lb": "load_balancer", "san": "storage", "nas": "storage",
                    "physical_server": "server", "data_center": "datacenter", "data_centre": "datacenter",
                    "dc": "datacenter"}


def _subtype(t: str, s: Any) -> str | None:
    if s in (None, ""):
        return None
    k = norm_key(s)
    k = SUBTYPE_SYNONYMS.get(k, k)
    allowed = CI_TYPES if t == "ci" else LOC_TYPES if t == "location" else None
    if allowed is not None and k not in allowed:
        raise MappingError(f"unknown {t} subtype {s!r}; one of {', '.join(allowed)}")
    return k


def entity_kind(value: str) -> tuple[str, str | None] | None:
    """A type-column value as (entity type, subtype), from the store vocabulary; None when it is not one."""
    k = norm_key(value)
    if k in ENTITY_TYPES:
        return k, None
    for et in ("location", "ci"):
        try:
            st = _subtype(et, value)
        except MappingError:
            continue
        if st:
            return et, st
    return None


def kind_key(et: str, st: str | None) -> str:
    return f"{et}:{st}" if st else et


def validate_mapping(m: dict) -> dict:
    """A confirmed mapping in canonical form, or MappingError. A mixed-type table (D6) has
    ``{split_by: <type column>, types: {"<entity type>[:<subtype>]": mapping}}``, one mapping per type."""
    if isinstance(m, dict) and "split_by" in m:
        col = norm_text(m.get("split_by") or "")
        if not col or not isinstance(m.get("types"), dict) or not m["types"]:
            raise MappingError("a split mapping needs 'split_by' (the type column) and 'types'")
        types = {}
        for key, sub in m["types"].items():
            v = validate_mapping(sub)
            if kind_key(v["entity_type"], v["subtype"]) != key and v["entity_type"] != key.split(":")[0]:
                raise MappingError(f"type {key!r}: its mapping is for {v['entity_type']}")
            et, _, st = key.partition(":")
            v["entity_type"], v["subtype"] = _type(et), _subtype(_type(et), st or None)
            types[kind_key(v["entity_type"], v["subtype"])] = v
        return {"split_by": col, "types": dict(sorted(types.items()))}
    if not isinstance(m, dict) or not isinstance(m.get("columns"), dict):
        raise MappingError("a mapping needs 'entity_type' and 'columns'")
    et = _type(m.get("entity_type"))
    cols = {}
    for h, f in m["columns"].items():
        f = str(f).strip()
        head = f.split(":")
        if f in ("id", "name", "country", "subtype", "owning_country", "shared_by", "alias", "skip", "out_of_scope",
                 "reltype"):
            pass
        elif head[0] == "relattr" and len(head) == 2 and norm_key(head[1]):
            f = f"relattr:{norm_key(head[1])}"
        elif head[0] == "vocab" and len(head) == 2 and head[1] in VOCAB_FIELDS:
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
    subject = m.get("subject")
    if subject is not None and subject not in SUBJECTS:
        raise MappingError(f"subject must be one of {', '.join(SUBJECTS)}")
    if "id" not in cols.values() and subject is None:
        raise MappingError("a mapping needs one 'id' column")
    out = {"entity_type": et, "subtype": _subtype(et, m.get("subtype")), "columns": dict(sorted(cols.items()))}
    if subject is not None:
        out["subject"] = subject
    return out


def _ref(d: dict) -> Ref:
    t = _type(d.get("type"))
    return Ref(t, norm_text(d.get("id") or ""), _subtype(t, d.get("subtype")), d.get("country"), bool(d.get("loose")))


def read(document_id: str, blocks: list[dict], mappings: dict[str, dict], country: str,
         scope: tuple = ()) -> tuple[list[Item], list]:
    """Items in ``(block order, row or paragraph)`` order, and the out-of-scope columns (P-6) as
    ``{block_id, column}``. Accepts ``cmon.kb.extract/1`` blocks (``cmon.kb.ingest``) and the compact test shape."""
    items, not_extracted = [], []
    app_cc: dict[str, str] = {}  # application id -> country stated by another table of this document
    tools: set[str] = set()  # monitoring tools the document's tables name (subject "@document_tool")
    for b in blocks:
        if b.get("kind") == "table":
            columns, sig, rows, _ = _table_rows(b.get("content") or {})
            m = mappings.get(sig)
            for sub in ((list(m["types"].values()) if "split_by" in m else [m]) if m else []):
                for c, fld in sub["columns"].items():
                    if fld.startswith("monitored_as:"):
                        tools.add(fld.split(":", 1)[1])
                    elif fld == "id" and sub["entity_type"] == "monitoring_tool":
                        tools |= {norm_text(dict(zip(columns, row)).get(c) or "") for row in rows} - {""}
            if m and "split_by" not in m and m["entity_type"] == "application":
                by = {v: c for c, v in m["columns"].items()}
                if by.get("country"):
                    for row in rows:
                        cells = dict(zip(columns, row))
                        cc = norm_text(cells.get(by["country"]) or "").upper()
                        if _COUNTRY.match(cc) and cells.get(by["id"]):
                            app_cc[norm_id(cells[by["id"]])] = cc
    app_cc["@document_tool"] = sorted(tools)
    scope = (tuple(scope), app_cc)
    for b in blocks:
        kind, bid, loc = b.get("kind"), str(b["block_id"]), dict(b.get("locator") or {})
        content = b.get("content") or {}
        container = {k: loc[k] for k in ("sheet", "table", "page", "section", "image", "part") if k in loc}
        ocr = b.get("method") == "OCR" or (kind == "image" and "candidates" in content)
        if kind == "table" and content.get("legacy"):  # SD-14: a CMON reference file (cmon.kb.legacy)
            from cmon.kb.legacy import legacy_items
            got, skipped = legacy_items(document_id, b, country)
            items += got
            not_extracted += skipped
        elif kind == "table":
            _table(document_id, bid, container, content, mappings, country, items, not_extracted, scope)
        elif kind == "text" and "paragraphs" in content:
            for p in content["paragraphs"]:
                _paragraph(Item(document_id, bid, container, {**loc, **(p.get("locator") or {})}, ""),
                           p.get("text") or "", ocr, items)
        elif kind == "image" and "candidate_labels" in content:  # ingest image: OCR text is its own text block
            st = (content.get("ocr") or {}).get("status")
            it = Item(document_id, bid, container, loc, "")
            if st == "read":
                it.close("skipped", "OCR_LABEL_ONLY", "labels read by OCR are processed from the OCR text block")
            else:
                it.close("unresolved", "IMAGE_NOT_READ", (content.get("ocr") or {}).get("reason") or "image not read")
            items.append(it)
            items.append(Item(document_id, bid, container, {**loc, "part": "edges"}, "").close(
                "skipped", "DIAGRAM_EDGES_NOT_READ", "connections, arrows and layout are never interpreted"))
        elif kind in ("text", "image"):
            text = norm_text(content.get("text") or "")
            it = Item(document_id, bid, container, loc, "" if _personal(text) else text[:500])
            if _personal(text):
                items.append(it.close("skipped", "PERSONAL_DATA", "text looks like personal data; not stored"))
                continue
            for c in content.get("candidates") or []:
                cl = _candidate(c, ocr)
                if cl is None:
                    not_extracted.append({"block_id": bid, "column": c.get("predicate"), "reason": "out of scope"})
                    continue
                it.claims.append(cl)
            if not it.claims and "candidates" not in content and text:
                it.claims += [c for c in (_candidate(x, ocr) for x in [st.candidate() for st in statements(text)[0]]
                                          + ([] if ocr else other_claims(text))) if c]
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


def _paragraph(it: Item, text: str, ocr: bool, items: list) -> None:
    """One paragraph: text-rule statements (INFERRED), or for OCR text the identifier labels (QA ruling: OCR
    identifiers are matched against known entities only, never trusted alone)."""
    items.append(it)
    text = norm_text(text)
    if not text:
        it.close("skipped", "EMPTY", "empty paragraph")
        return
    if _personal(text):  # contract 7.2: the no_personal_data rule on extracted values; the text is not stored
        it.close("skipped", "PERSONAL_DATA", "paragraph looks like personal data ('@' or 6+ digits); not stored")
        return
    it.text = text[:500]
    found, notes = statements(text)
    cands = [st.candidate() for st in found] + ([] if ocr else other_claims(text))
    it.claims = list({repr(c): c for c in (_candidate(x, ocr) for x in cands) if c is not None}.values())
    if not it.claims and ocr:
        it.labels = identifiers(text)
        if not it.labels:
            it.close("skipped", "OCR_LABEL_ONLY", "OCR text with no identifier; nothing extracted")
    elif not it.claims:
        it.close("skipped", "STATEMENT_NOT_EXTRACTED",
                 "; ".join(notes) or "no rule recognised a statement; nothing guessed")


def _candidate(c: dict, ocr: bool) -> Claim | None:
    pred = norm_key(c.get("predicate") or "")
    if pred in OUT_OF_SCOPE_HEADERS:
        return None
    subj = _ref(c.get("subject") or {})
    if _personal(subj.id, IDENTIFIER) or (c.get("object") and _personal((c["object"] or {}).get("id"), IDENTIFIER)) \
            or _personal(c.get("value"), VALUE):
        return None  # personal data is never an identifier or a value
    method = "OCR" if ocr else "TEXT_RULE"
    conf = "LOW" if ocr else (c.get("confidence") or "MEDIUM")
    flags = ("OCR",) if ocr else ("TEXT_RULE",)
    if c.get("object"):
        if not ocr and c.get("explicit"):
            flags = ("TEXT_RULE", "EXPLICIT")  # AA-2a candidate: clearly supported once both ends are
        return Claim("relationship", subj, pred, _ref(c["object"]), attributes=dict(c.get("attributes") or {}),
                     method=method, evidence_class=INFERRED, confidence=conf, flags=flags,
                     sentence=(c.get("sentence") or "")[:500] or None)
    if pred in ("is_a", "exists"):
        return Claim("entity", subj, "is_a", value=subj.subtype or subj.type, method=method, evidence_class=INFERRED,
                     confidence=conf, flags=flags)
    return Claim("attribute", subj, pred, value=_val(c.get("value")), method=method, evidence_class=INFERRED,
                 confidence=conf, flags=flags)


def _val(v: Any) -> Any:
    return norm_text(v) if isinstance(v, str) else v


def _table_rows(content: dict) -> tuple[list, str, list, list]:
    if "headers" in content:  # cmon.kb.extract/1
        heads = content["headers"]
        columns = column_names(heads)
        sig = mapping_signature(heads)
        pos = {h["col"]: i for i, h in enumerate(heads)}
        rows, numbers = [], []
        for r in content.get("rows") or []:
            vals = [""] * len(columns)
            for c in r["cells"]:
                if c["col"] in pos and c.get("value") is not None:
                    vals[pos[c["col"]]] = c["value"] if isinstance(c["value"], str) else _cell_text(c["value"])
            rows.append(vals)
            numbers.append(r["row"])
    else:
        columns = column_names(content.get("columns") or [])
        sig = mapping_signature(content.get("columns") or [])
        rows = content.get("rows") or []
        numbers = list(range(1, len(rows) + 1))
    return columns, sig, rows, numbers


def _table(doc_id, bid, container, content, mappings, country, items, not_extracted, scope=((), {})) -> None:
    columns, sig, rows, numbers = _table_rows(content)
    top = mappings.get(sig)
    subs = list(top["types"].values()) if top and "split_by" in top else [top] if top else []
    for c in columns:
        if norm_key(c) in OUT_OF_SCOPE_HEADERS or (subs and all(s["columns"].get(c) == "out_of_scope" for s in subs)):
            not_extracted.append({"block_id": bid, "column": c, "reason": "out of scope (P-6)"})
    seen = set()
    for r_i, row in enumerate(rows):
        loc = {**container, "row": numbers[r_i]}
        cells = {c: norm_text(v) if v is not None else "" for c, v in zip(columns, row)}
        m, why = top, None
        if top and "split_by" in top:  # D6: each row extracts under its own type's confirmed mapping
            k = entity_kind(cells.get(top["split_by"], "")) if cells.get(top["split_by"]) else None
            m = top["types"].get(kind_key(*k)) if k else None
            if m is None:
                why = (f"type {cells.get(top['split_by'])!r}: no confirmed mapping for this entity type"
                       if cells.get(top["split_by"]) else "no type in this row")
        def kept(c: str) -> bool:  # only mapped, in-scope values are ever stored as evidence text
            return bool(m) and m["columns"].get(c, "skip") not in ("skip", "out_of_scope") \
                and norm_key(c) not in OUT_OF_SCOPE_HEADERS
        it = Item(doc_id, bid, container, loc,
                  " | ".join(f"{c}={v}" for c, v in cells.items()
                             if v and kept(c) and not _personal(v, field_kind(m["columns"].get(c, "skip"))))[:500])
        items.append(it)
        if not any(cells.values()):
            it.close("skipped", "EMPTY", "empty row")
            continue
        if m is None and why:
            it.close("unresolved", "TYPE_NOT_CONFIRMED", why)
            continue
        if m is None and len(columns) == 1:  # a one-column table of notes is read as text statements
            items.pop()
            _paragraph(Item(doc_id, bid, container, loc, ""), cells[columns[0]], False, items)
            continue
        if m is None:
            it.close("skipped", "NO_MAPPING", "no confirmed mapping for this table's headers")
            continue
        sig = json.dumps({c: v.casefold() for c, v in cells.items()}, sort_keys=True)  # D4 row 4: case only
        if sig in seen:
            it.close("skipped", "DUPLICATE_ROW", "the same row appears earlier in this table")
            continue
        seen.add(sig)
        _row(it, m, cells, country, scope)
        for issue in it.cell_issues:  # each flagged value is its own reconciliation item, unresolved
            col, why = issue[0], issue[1]
            code = issue[2] if len(issue) > 2 else "INVALID_VALUE"
            extra = {"cell": issue[3]} if len(issue) > 3 else {}
            items.append(Item(doc_id, bid, container, {**loc, "column": col, **extra}, "").close(
                "skipped" if code == "PERSONAL_DATA" else "unresolved", code, f"{col}: {why}"))


_APP_CODE = re.compile(r"^APP(?:-[A-Z0-9]+)+$", re.I)


def _app_country(v: str, scope: tuple) -> str | None:
    """The one in-scope country code among an application code's segments (APP-XA-PAY, APP-MBK-XB)."""
    if not _APP_CODE.match(v or ""):
        return None
    hits = {s.upper() for s in v.split("-")[1:] if s.upper() in scope}
    return hits.pop() if len(hits) == 1 else None


def _row(it: Item, m: dict, cells: dict, country: str, scope: tuple = ((), {})) -> None:
    scope, app_cc = scope
    f = {c: m["columns"].get(c, "skip") for c in cells}
    by = {v: c for c, v in f.items()}
    ident = cells.get(by["id"], "") if "id" in by else ""
    if m.get("subject") and any(v for c, v in cells.items() if f[c].startswith("vocab:")):
        if m["subject"] == "@glossary":
            ident = "glossary"
        else:
            named = app_cc.get("@document_tool") or []
            if len(named) != 1:
                it.close("unresolved", "TOOL_NOT_STATED",
                         "the table names no monitoring tool and the document names " +
                         (f"{len(named)} ({', '.join(named)})" if named else "none") + ": which tool is it for?")
                return
            ident = named[0]
    mon = [(f[c].split(":", 1)[1], v) for c, v in cells.items() if v and f[c].startswith("monitored_as:")]
    if not ident and not mon:
        it.close("skipped", "EMPTY", "no identifier in this row")
        return
    row_cc = cells.get(by.get("country", ""), "").upper() or None
    if row_cc is None and not by.get("country"):  # no country column: an APP-<CC>- code of another country in
        for c, v in cells.items():                # the document's scope is that country's row (catalogue format)
            is_app = (f[c] == "id" and m["entity_type"] == "application") or f[c].endswith(":application")
            a = (app_cc.get(norm_id(v)) or _app_country(v, scope)) if is_app and v else None
            if a and a != country:
                it.close("skipped", "OUT_OF_SCOPE_COUNTRY", f"row is for {a} (application {v}); this run is for "
                                                            f"{country}")
                return
    if row_cc and not _COUNTRY.match(row_cc):  # KD-D3: flag the cell, keep the row
        it.cell_issues.append((by["country"], f"country {row_cc!r} is not a two-letter code; the row is kept "
                                              f"under this run's country"))
        row_cc = None
    shared = [x.upper() for x in _SPLIT.split(cells.get(by.get("shared_by", ""), "")) if x]
    owner = cells.get(by.get("owning_country", ""), "").upper() or None
    if row_cc and row_cc != country and not shared and owner is None:
        it.close("skipped", "OUT_OF_SCOPE_COUNTRY", f"row is for {row_cc}; this run is for {country}")
        return
    if not ident:  # the tool's name with no inventory identifier: never dropped, never merged (QT-4 may ask)
        ip = next((v for c, v in cells.items() if v and f[c] == "attr:ip_address"), "")
        it.held = {"tool": mon[0][0], "resource_id": mon[0][1], "ip": ip, "country": row_cc or country}
        return
    for c, v in cells.items():  # contract 7.2 / KB-D5: personal data, by field kind
        if v and f[c] not in ("skip", "out_of_scope") and norm_key(c) not in OUT_OF_SCOPE_HEADERS \
                and _personal(v, field_kind(f[c])):
            if f[c] == "id":
                it.text = ""
                it.close("rejected", "PERSONAL_DATA", f"{c} looks like personal data; value not stored")
                return
            cells[c] = ""  # only that value is dropped; the row and its other fields are kept
            it.cell_issues.append((c, "looks like personal data (e-mail, phone or a standalone 6+ digit number); "
                                      "value not stored", "PERSONAL_DATA"))
            it.text = " | ".join(x for x in it.text.split(" | ") if not x.startswith(f"{c}="))
    et = m["entity_type"]
    st = m.get("subtype")
    raw_type = None
    if by.get("subtype") and cells.get(by["subtype"]):
        try:
            st = _subtype(et, cells[by["subtype"]])
        except MappingError as exc:  # KB-D3: keep the row; the unknown type is kept as a value for review
            raw_type = cells[by["subtype"]]
            it.cell_issues.append((by["subtype"], f"{exc}; kept as the attribute declared_type for review"))
    subj = Ref(et, ident, st, row_cc)
    claims = [Claim("entity", subj, "is_a", value=st or et)]
    if raw_type:
        claims.append(Claim("attribute", subj, "declared_type", value=raw_type, flags=("UNKNOWN_SUBTYPE",)))
    if owner:
        claims.append(Claim("attribute", subj, "owning_country", value=owner))
    for cc in shared:
        claims.append(Claim("relationship", subj, "shared_by", Ref("location", cc, "country", cc)))
    rel_attrs = {f[c][8:]: v for c, v in cells.items() if v and f[c].startswith("relattr:")}
    # a dependency table's Type column names the row's relationship (cmon.reference DEPENDENCY_TYPES); a value
    # outside that vocabulary flags its cell and the row's relationship is held, the rest of the row is kept
    reltype, rel_held = None, False
    if by.get("reltype") and cells.get(by["reltype"]):
        from cmon.reference import DEPENDENCY_TYPES
        t = norm_key(cells[by["reltype"]])
        if t in DEPENDENCY_TYPES:
            reltype = t
        else:
            rel_held = True
            targets = [v for c, v in cells.items() if v and f[c].startswith(("rel:", "rev:"))]
            it.cell_issues.append((by["reltype"], f"dependency type {cells[by['reltype']]!r} is not one of "
                                                  f"{', '.join(DEPENDENCY_TYPES)}; the relationship "
                                                  f"{ident} -> {', '.join(targets)} is held", "INVALID_VALUE",
                                   {"source": ident, "targets": targets, "value": cells[by["reltype"]]}))
    vocab = {f[c][6:]: v for c, v in cells.items() if v and f[c].startswith("vocab:")}
    if vocab:
        claims += _vocab_claims(subj, vocab)
    for c, v in cells.items():
        kind = f[c]
        if not v or kind in ("id", "country", "subtype", "skip", "out_of_scope", "owning_country", "shared_by",
                             "reltype") \
                or kind.startswith(("relattr:", "vocab:")) or norm_key(c) in OUT_OF_SCOPE_HEADERS:
            continue
        if kind == "name":
            claims.append(Claim("attribute", subj, "name", value=v))
        elif kind == "alias":
            for a in _SPLIT.split(v):
                if a:  # SD-13a / AA-1: the row itself states both identifiers through a confirmed mapping
                    claims.append(Claim("attribute", subj, "alias", value=a, flags=("table alias",)))
        elif kind.startswith("monitored_as:"):
            for a in _SPLIT.split(v):
                if a:  # I-6: a proposal until confirmed, unless the resource ID is the CI's own identifier (AP-5)
                    exact = norm_id(a) == norm_id(subj.id)
                    claims.append(Claim("relationship", Ref("monitoring_tool", kind.split(":", 1)[1]), "monitored_as",
                                        subj, attributes={"resource_id": a},
                                        evidence_class=DOCUMENTED if exact else INFERRED,
                                        confidence="HIGH" if exact else "MEDIUM",
                                        flags=("AP-5 exact identifier",) if exact else ()))
        elif kind.startswith("attr:"):
            claims.append(Claim("attribute", subj, kind[5:], value=v))
            if kind == "attr:owner_team":  # D4 ruling: ownership is both the attribute and the relationship
                claims.append(Claim("relationship", subj, "owned_by", Ref("team", v)))
        else:
            if kind == "rel:owned_by:team":
                claims.append(Claim("attribute", subj, "owner_team", value=v))
            mode, rt, tt, *rest = kind.split(":")
            if rel_held and rt == "depends_on":
                continue
            if reltype and rt == "depends_on":
                rt = reltype
            for part in _SPLIT.split(v):
                if not part:
                    continue
                other = Ref(tt, part, rest[0] if rest else None)
                claims.append(Claim("relationship", subj, rt, other, attributes=dict(rel_attrs)) if mode == "rel"
                              else Claim("relationship", other, rt, subj, attributes=dict(rel_attrs)))
                if rt == "depends_on" and rel_attrs.get("port"):  # a stated port is also a network flow (D2 rule)
                    net = {k: rel_attrs[k] for k in ("port", "protocol") if rel_attrs.get(k)}
                    claims.append(Claim("relationship", subj, "communicates_with", other, attributes=net)
                                  if mode == "rel" else Claim("relationship", other, "communicates_with", subj,
                                                              attributes=net))
    it.claims = claims


VOCAB_FIELDS = ("metric", "unit", "tool_severity", "cmon_severity", "recovery", "problem", "term", "meaning")


def _vocab_claims(tool: Ref, v: dict) -> list[Claim]:
    """A monitoring-dictionary row: one ``severity_map`` / ``metric_unit`` / ``recovery_terms`` fact per entry
    on the ``monitoring_tool`` entity (contract v2), merged by ``ActiveKB.monitoring_vocabulary``."""
    out = []
    if v.get("tool_severity") and v.get("cmon_severity"):
        out.append(Claim("attribute", tool, "severity_map",
                         value={norm_text(v["tool_severity"]).casefold(): norm_text(v["cmon_severity"]).upper()}))
    if v.get("metric") and v.get("unit"):
        out.append(Claim("attribute", tool, "metric_unit", value={norm_text(v["metric"]): norm_text(v["unit"])}))
    for term in _SPLIT.split(v.get("recovery") or ""):
        if term:
            out.append(Claim("attribute", tool, "recovery_terms", value=norm_text(term).casefold()))
    if v.get("problem") and v.get("recovery"):  # a problem / recovery pair (D5 Recovery table)
        out.append(Claim("attribute", tool, "recovery_pair",
                         value={norm_text(v["problem"]).casefold(): norm_text(v["recovery"]).casefold()}))
    if v.get("term") and v.get("meaning"):  # a glossary entry (D5 Abbreviations table)
        out.append(Claim("attribute", tool, "glossary", value={norm_text(v["term"]): norm_text(v["meaning"])}))
    return out


def _cell_text(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)
