"""Mapping-driven source intake with a dry-run report (contracts.md section 3).

A mapping (schema ``cmon.mapping/1``) is Abd's three tables from
docs/next-phase/vision-alignment/source-mapping-templates.md section 2: a header,
field mappings and value maps, held as one JSON document. :func:`load_mapping`
also reads the three template CSV files into the same structure.

:func:`dry_run` applies a mapping to rows from :func:`read_rows` and returns a
``cmon.intake-report/1`` report. It writes nothing and never guesses: an
unlisted severity refuses the row and names the value; a row from another
country is refused (MR-6); every refused row says why. Its output is a draft
proposal only: :func:`draft_catalogue` builds a DRAFT ``cmon.catalogue/1``
document, which the existing loaders accept only with ``allow_draft=True``.

Standard library only, deterministic, no network.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from cmon.models import Severity, alert_from_dict
from cmon.reference import _ONCALL, DEPENDENCY_TYPES, ROLES, ReferenceDataError, canonical_hash

SCHEMA = "cmon.mapping/1"
REPORT_SCHEMA = "cmon.intake-report/1"
SOURCE_KINDS = ("application_dictionary", "application_architecture", "cmon_dictionary", "defined_alerts",
                "inventory", "location_mapping", "actual_alerts")
SOURCE_FORMATS = ("csv", "xlsx", "json", "document", "other")
STATUSES = ("DRAFT", "APPROVED", "RETIRED")
IF_ABSENT = ("REFUSE_ROW", "VISIBLE", "UNKNOWN", "MISSING_KNOWLEDGE")
UNLISTED = ("REFUSE", "UNKNOWN", "OTHER", "MISSING")
SAFETY_FIELDS = ("alert_id", "timestamp", "severity", "resource_id")  # MR-4: no defaults
# Transform -> (min args, max args); templates section 2.4. Nothing else is accepted.
TRANSFORMS = {"none": (0, 0), "trim": (0, 0), "lower": (0, 0), "upper": (0, 0), "split_list": (0, 0),
              "first_non_empty": (2, 8), "prefix": (1, 1), "to_utc": (0, 2), "epoch_ms_to_utc": (0, 0),
              "parse_threshold": (1, 8), "constant": (0, 0)}
# CMON fields a mapping of this kind must address (MR-1, source-intake-checklist).
KIND_MIN = {"actual_alerts": ("alert_id", "timestamp", "resource_id", "severity", "title", "source", "category"),
            "defined_alerts": ("tool_rule_id", "target", "metric", "severity", "enabled"),
            "inventory": ("inventory_id", "hostname"),
            "location_mapping": ("resource_id", "platform_id"),
            "application_dictionary": ("application_id", "name", "resource_id"),
            "application_architecture": ("from", "to", "type", "section")}
KEY_FIELDS = ("alert_id", "resource_id", "application_id", "tool_rule_id", "inventory_id")
PHASES = ("P1", "P2", "P3", "P4")  # KB phases; a field of a later phase is mapped but ignored (MR-8)
PERSONAL_DATA_FIELDS = ("name", "title", "description", "purpose", "owner_team", "oncall_ref", "hostname")
MISSING_LABEL = {"type": "interaction type"}
SHEET_KEY = "__sheet__"
PREVIEW_MAX = 20
MAX_ROWS = 10_000
MAX_BODY_BYTES = 2 * 1024 * 1024

_COUNTRY = re.compile(r"^[A-Z]{2}$")
_MAP_ID = re.compile(r"^MAP-[A-Z]{2}-[A-Z0-9-]{1,40}$")
_TZ = re.compile(r"^[+-]\d{2}:\d{2}$")
_DIGIT_RUN = re.compile(r"\d{6,}")
_CALL = re.compile(r"^([a-z_]+)(?:\((.*)\))?$")
_SAMPLES = Path(__file__).with_name("fixtures") / "intake"


class MappingError(ReferenceDataError):
    """A mapping failed validation; the message names the file and the field."""


def _fail(file: str, path: str, problem: str) -> MappingError:
    return MappingError(f"{file}: {path}: {problem}")


# --------------------------------------------------------------------------------------
# Mapping model and loading
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Field:
    cmon_field: str
    required: str
    sheet: str | None
    column: str | None
    transform: str
    args: tuple[str, ...]
    value_map_id: str | None
    default: Any
    if_absent: str
    phase: str = "P1"


@dataclass(frozen=True)
class Mapping:
    header: dict
    fields: tuple[Field, ...]
    value_maps: dict
    doc: dict
    content_hash: str

    @property
    def mapping_id(self) -> str:
        return self.header["mapping_id"]

    @property
    def country(self) -> str:
        return self.header["country"]

    @property
    def kind(self) -> str:
        return self.header["source_kind"]


def load_mapping(doc_or_path: Any, *, mapping_id: str | None = None) -> Mapping:
    """A mapping from a dict, a ``cmon.mapping/1`` JSON file, or a directory holding the three template CSVs
    (``mapping-header.csv``, ``field-mapping.csv``, ``value-mapping.csv``). Raises :class:`MappingError`."""
    if isinstance(doc_or_path, dict):
        return parse_mapping(doc_or_path, "mapping")
    path = Path(doc_or_path)
    if path.is_dir():
        return parse_mapping(mapping_doc_from_csv(path, mapping_id), str(path.name))
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise _fail(path.name, "", f"cannot read mapping ({exc})") from None
    return parse_mapping(doc, path.name)


def _split_args(text: str) -> list[str]:
    return [a.strip() for a in text.split(",")] if text.strip() else []


def mapping_doc_from_csv(folder: Path, mapping_id: str | None = None) -> dict:
    """The three template CSVs -> a ``cmon.mapping/1`` dict. A value-map row with source value ``*`` states the
    rule for unlisted values (REFUSE, UNKNOWN, OTHER, MISSING); without it the rule is REFUSE."""
    def rows(name: str) -> list[dict]:
        with open(folder / name, encoding="utf-8-sig", newline="") as fh:
            return [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(fh)]
    headers = rows("mapping-header.csv")
    ids = sorted({h["mapping_id"] for h in headers})
    if mapping_id is None:
        if len(ids) != 1:
            raise _fail(folder.name, "mapping-header.csv", f"holds {len(ids)} mappings; name one of {ids}")
        mapping_id = ids[0]
    head = [h for h in headers if h["mapping_id"] == mapping_id]
    if len(head) != 1:
        raise _fail(folder.name, "mapping-header.csv", f"needs exactly one row for {mapping_id}")
    header = {k: v for k, v in head[0].items() if k != "notes"}
    if header.get("version", "").isdigit():
        header["version"] = int(header["version"])
    fields = []
    for r in rows("field-mapping.csv"):
        if r.get("mapping_id") != mapping_id:
            continue
        m = _CALL.match(r.get("transform", "") or "none")
        name, args = (m.group(1), _split_args(m.group(2) or "")) if m else (r.get("transform", ""), [])
        fields.append({"cmon_field": r.get("cmon_field", ""), "required": r.get("required", ""),
                       "source_field": r.get("source_field") or None, "transform": name, "args": args,
                       "value_map_id": r.get("value_map_id") or None, "default": r.get("default") or None,
                       "if_absent": r.get("if_absent", ""), **({"phase": r["phase"]} if r.get("phase") else {})})
    vmaps: dict[str, dict] = {}
    for r in rows("value-mapping.csv"):
        if r.get("mapping_id") != mapping_id:
            continue
        vm = vmaps.setdefault(r["value_map_id"], {"field": r.get("cmon_field", ""), "values": {}, "unlisted": "REFUSE"})
        if r.get("source_value") == "*":
            vm["unlisted"] = r.get("cmon_value", "")
        else:
            vm["values"][r.get("source_value", "")] = r.get("cmon_value", "")
    return {"schema": SCHEMA, "header": header, "fields": fields, "value_maps": vmaps}


def parse_mapping(doc: Any, file: str = "mapping") -> Mapping:
    """Validate a ``cmon.mapping/1`` document (header, fields, value maps; MR-1, MR-4, MR-5)."""
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        raise _fail(file, "schema", f"must be {SCHEMA!r}")
    extra = set(doc) - {"schema", "header", "fields", "value_maps"}
    if extra:
        raise _fail(file, sorted(extra)[0], "is not allowed")
    h = doc.get("header")
    if not isinstance(h, dict):
        raise _fail(file, "header", "must be an object")
    for key in ("mapping_id", "source_kind", "country", "version", "source_system", "source_format",
                "source_document", "source_document_version", "submitted_by_role", "validated_by_role",
                "approved_by_role", "status"):
        if key not in h or h[key] in (None, ""):
            raise _fail(file, f"header.{key}", "is required")
    if not isinstance(h["mapping_id"], str) or not _MAP_ID.match(h["mapping_id"]):
        raise _fail(file, "header.mapping_id", f"{h['mapping_id']!r} does not match {_MAP_ID.pattern}")
    if not isinstance(h["country"], str) or not _COUNTRY.match(h["country"]):
        raise _fail(file, "header.country", "must be two upper-case letters (one country per mapping)")
    if isinstance(h["version"], bool) or not isinstance(h["version"], int) or h["version"] < 1:
        raise _fail(file, "header.version", "must be an integer >= 1")
    for key, allowed in (("source_kind", SOURCE_KINDS), ("source_format", SOURCE_FORMATS), ("status", STATUSES)):
        if h[key] not in allowed:
            raise _fail(file, f"header.{key}", f"{h[key]!r} is not one of {', '.join(allowed)}")
    roles = [str(h[k]).strip().lower() for k in ("submitted_by_role", "validated_by_role", "approved_by_role")]
    if len(set(roles)) != 3:
        raise _fail(file, "header.approved_by_role", "submitter, validator and approver must be three different roles")
    if h.get("time_zone") and not _TZ.match(str(h["time_zone"])):
        raise _fail(file, "header.time_zone", "must look like +03:00")
    for key, value in h.items():
        if isinstance(value, str) and "@" in value:
            raise _fail(file, f"header.{key}", "must not contain an e-mail address (roles only)")

    vmaps = doc.get("value_maps") or {}
    if not isinstance(vmaps, dict):
        raise _fail(file, "value_maps", "must be an object")
    for vid, vm in vmaps.items():
        p = f"value_maps.{vid}"
        if not isinstance(vm, dict) or not isinstance(vm.get("field"), str) or not isinstance(vm.get("values"), dict):
            raise _fail(file, p, "needs 'field' and 'values'")
        if set(vm) - {"field", "values", "unlisted", "notes"}:
            raise _fail(file, p, f"{sorted(set(vm) - {'field', 'values', 'unlisted', 'notes'})[0]} is not allowed")
        if vm.get("unlisted", "REFUSE") not in UNLISTED:
            raise _fail(file, f"{p}.unlisted", f"{vm.get('unlisted')!r} is not one of {', '.join(UNLISTED)}")
        if vm["field"] == "severity":
            if vm.get("unlisted", "REFUSE") != "REFUSE":
                raise _fail(file, f"{p}.unlisted", "a severity value map must refuse unlisted values (MR-5)")
            for src, val in vm["values"].items():
                if str(val).strip().upper() not in Severity.__members__:
                    raise _fail(file, f"{p}.values.{src}", f"{val!r} is not a CMON severity")

    raw_fields = doc.get("fields")
    if not isinstance(raw_fields, list) or not raw_fields:
        raise _fail(file, "fields", "must be a non-empty array")
    fields: list[Field] = []
    seen: set[tuple[str | None, str]] = set()
    for i, f in enumerate(raw_fields):
        p = f"fields[{i}]"
        if not isinstance(f, dict):
            raise _fail(file, p, "must be an object")
        if set(f) - {"cmon_field", "required", "source_field", "transform", "args", "value_map_id", "default",
                     "if_absent", "notes", "phase"}:
            raise _fail(file, p, "has a key that is not allowed")
        name = f.get("cmon_field")
        if not isinstance(name, str) or not re.match(r"^[a-z][a-z0-9_]{0,63}$", name):
            raise _fail(file, f"{p}.cmon_field", "must be a lower-case field name")
        p = f"fields[{i}] ({name})"
        if f.get("phase", "P1") not in PHASES:
            raise _fail(file, f"{p}.phase", f"must be one of {', '.join(PHASES)}")
        if f.get("required") not in ("MIN", "OPT"):
            raise _fail(file, f"{p}.required", "must be MIN or OPT")
        tr = f.get("transform") or "none"
        args = f.get("args") or []
        if tr not in TRANSFORMS:
            raise _fail(file, f"{p}.transform", f"{tr!r} is not an allowed transform ({', '.join(TRANSFORMS)})")
        lo, hi = TRANSFORMS[tr]
        if not isinstance(args, list) or not all(isinstance(a, str) for a in args) or not lo <= len(args) <= hi:
            raise _fail(file, f"{p}.args", f"{tr} takes {lo} to {hi} text argument(s)")
        if f.get("if_absent") not in IF_ABSENT:
            raise _fail(file, f"{p}.if_absent", f"must be one of {', '.join(IF_ABSENT)}")
        default = f.get("default")
        if default not in (None, "") and name in SAFETY_FIELDS:
            raise _fail(file, f"{p}.default", f"a default is forbidden for {name} (MR-4)")
        if name == "country" and default not in (None, "") and default != h["country"]:
            raise _fail(file, f"{p}.default", f"must be the mapping's country {h['country']} (MR-6)")
        if tr == "constant" and default in (None, ""):
            raise _fail(file, f"{p}.default", "the constant transform needs a default")
        src = f.get("source_field")
        if src is not None and not isinstance(src, str):
            raise _fail(file, f"{p}.source_field", "must be text or null")
        if f["required"] == "MIN" and not src and default in (None, "") and tr not in ("constant", "first_non_empty"):
            raise _fail(file, p, "MIN field is not addressed: no source_field, default or transform (MR-1)")
        vid = f.get("value_map_id")
        if vid is not None:
            if vid not in vmaps:
                raise _fail(file, f"{p}.value_map_id", f"unknown value map {vid!r}")
            if vmaps[vid]["field"] != name:
                raise _fail(file, f"{p}.value_map_id", f"{vid} maps {vmaps[vid]['field']!r}, not {name!r}")
        sheet, column = None, src or None
        if src and "!" in src:
            sheet, column = (s.strip() for s in src.split("!", 1))
        if (sheet, name) in seen:
            raise _fail(file, p, "is mapped twice")
        seen.add((sheet, name))
        fields.append(Field(name, f["required"], sheet, column, tr, tuple(args), vid,
                            None if default == "" else default, f["if_absent"], f.get("phase", "P1")))
    names = {f.cmon_field for f in fields}
    for need in KIND_MIN.get(h["source_kind"], ()):
        if need not in names:
            raise _fail(file, "fields", f"{need} is a minimum field for {h['source_kind']} and is not addressed (MR-1)")
    return Mapping(dict(h), tuple(fields), {k: dict(v) for k, v in vmaps.items()}, doc, canonical_hash(doc))


# --------------------------------------------------------------------------------------
# Reading rows
# --------------------------------------------------------------------------------------


def read_rows(path_or_text: Any, source_format: str, *, sheet: str | None = None) -> list[dict]:
    """Rows of a CSV or JSON source (a :class:`~pathlib.Path`, a file name, or the text itself). ``sheet`` tags
    every row with the sheet it came from, for mappings whose source fields read ``Sheet!Column``.
    Excel files are exported to CSV first (one file per sheet)."""
    if isinstance(path_or_text, Path) or (isinstance(path_or_text, str) and "\n" not in path_or_text
                                          and os.path.isfile(path_or_text)):
        text = Path(path_or_text).read_text(encoding="utf-8-sig")
    else:
        text = str(path_or_text).lstrip("\ufeff")
    if source_format == "csv":
        reader = csv.DictReader(io.StringIO(text))
        rows = [{(k or "").strip(): v for k, v in r.items() if k is not None}
                for r in reader if any((v or "").strip() for v in r.values() if isinstance(v, str))]
    elif source_format == "json":
        rows = json.loads(text)
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError("a JSON source must be a list of objects")
    else:
        raise ValueError(f"source format {source_format!r}: only csv and json are read (export xlsx to csv)")
    if sheet is not None:
        rows = [{**r, SHEET_KEY: sheet} for r in rows]
    return rows


# --------------------------------------------------------------------------------------
# Applying a mapping
# --------------------------------------------------------------------------------------


def _empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _get(row: dict, column: str | None) -> Any:
    if not column:
        return None
    if column in row:
        return row[column]
    cur: Any = row
    for part in column.split("."):  # simple JSON path a.b.c
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _strptime_format(fmt: str) -> str:
    for token, code in (("YYYY", "%Y"), ("DD", "%d"), ("MM", "%m"), ("HH", "%H"), ("mm", "%M"), ("ss", "%S")):
        fmt = fmt.replace(token, code)
    return fmt


def _tz(text: str) -> timezone:
    sign = -1 if text.startswith("-") else 1
    hh, mm = text[1:].split(":")
    return timezone(sign * timedelta(hours=int(hh), minutes=int(mm)))


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


_OPS = {">=": "ge", "<=": "le", ">": "gt", "<": "lt"}


def _threshold(text: str, patterns: Iterable[str]) -> dict | None:
    for pattern in patterns:
        rx = re.escape(pattern).replace(r"\{op\}", r"(?P<op>>=|<=|>|<)").replace(
            r"\{value\}", r"(?P<value>-?\d+(?:\.\d+)?)").replace(r"\{n\}", r"(?P<n>\d+)")
        m = re.fullmatch(rx, text.strip())
        if m:
            g = m.groupdict()
            return {"operator": _OPS[g["op"]] if g.get("op") else None, "value": g.get("value"),
                    "duration_minutes": int(g["n"]) if g.get("n") else None}
    # A declared pattern with a duration, written without it ("> 80"): keep operator and value, and say the
    # duration is missing, so it is told apart from a text no pattern can read.
    for pattern in patterns:
        if "{n}" in pattern and "{value}" in pattern:
            head = pattern[:pattern.index("{value}") + len("{value}")]
            found = _threshold(text, [head])
            if found and found["operator"]:
                return {**found, "duration_minutes": None, "duration_missing": True}
    return None


class _BadValue(ValueError):
    pass


def _transform(f: Field, raw: Any, row: dict, header: dict) -> Any:
    t = f.transform
    if t == "first_non_empty":
        return next((_get(row, c) for c in f.args if not _empty(_get(row, c))), None)
    if t == "none":
        return raw
    s = str(raw)
    if t == "trim":
        return s.strip()
    if t == "lower":
        return s.strip().lower()
    if t == "upper":
        return s.strip().upper()
    if t == "prefix":
        return f.args[0] + s.strip()
    if t == "split_list":
        sep = header.get("list_separator") or ";"
        return [p.strip() for p in s.split(sep) if p.strip()]
    if t == "to_utc":
        fmt = f.args[0] if f.args else header.get("date_format", "")
        zone = f.args[1] if len(f.args) > 1 else header.get("time_zone", "")
        if not fmt or not zone or not _TZ.match(zone):
            raise _BadValue(f"{f.cmon_field}: to_utc needs a date format and a time zone")
        try:
            return _iso(datetime.strptime(s.strip(), _strptime_format(fmt)).replace(tzinfo=_tz(zone)))
        except ValueError:
            raise _BadValue(f"{f.cmon_field} {s!r} does not match {fmt}") from None
    if t == "epoch_ms_to_utc":
        if isinstance(raw, bool) or not re.fullmatch(r"-?\d{1,16}", s.strip()):
            raise _BadValue(f"{f.cmon_field} {s!r} is not a millisecond epoch")
        return _iso(datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=int(s.strip())))
    if t == "parse_threshold":
        return _threshold(s, f.args)
    raise _BadValue(f"unknown transform {t}")  # unreachable: parse_mapping checks the list


def _personal(value: Any) -> bool:
    return isinstance(value, str) and ("@" in value or bool(_DIGIT_RUN.search(value)))


@dataclass
class _Row:
    index: int
    row_ref: str
    record: dict
    provenance: dict
    reasons: list
    codes: list
    absent: list            # (field, if_absent)
    defaults: list          # fields filled from the mapping default (DERIVED)
    unlisted: list          # (field, value, rule)
    fallbacks: list         # (field, column used) when first_non_empty skipped an empty first column
    missing_edge: dict | None = None


def _row_ref(row: dict, index: int, fmt: str) -> str:
    sheet = row.get(SHEET_KEY)
    unit = "record" if fmt == "json" else "row"
    return f"{sheet} {unit} {index}" if sheet else f"{unit} {index}"


def _unread(r: "_Row", f: Field, raw: Any) -> None:
    """Keep the source column and value of a field that could not be read (empty, not parseable, or not in its
    value map), so a consumer can name the field and value (Abd G-E). Kept out of the dry-run report."""
    r.provenance.setdefault("unread", []).append(
        {"field": f.cmon_field, "column": f.column or ",".join(f.args),
         "value": "" if _empty(raw) else (raw if isinstance(raw, (str, int, float)) else str(raw))})


def _apply_row(m: Mapping, row: dict, index: int, source_name: str, phase: str = "P1") -> _Row:
    h = m.header
    sheet = row.get(SHEET_KEY)
    sheets = sorted({f.sheet for f in m.fields if f.sheet})
    fmt = "json" if h["source_format"] == "json" else "csv"
    r = _Row(index, _row_ref(row, index, fmt), {}, {}, [], [], [], [], [], [])
    r.provenance = {"mapping_id": m.mapping_id, "version": h["version"], "source_document": h["source_document"],
                    "source_document_version": h["source_document_version"], "source_name": source_name,
                    "row_ref": r.row_ref}
    if sheets and sheet not in sheets:
        r.reasons.append(f"row has no known sheet; this mapping reads {', '.join(sheets)}")
        r.codes.append("UNKNOWN_SHEET")
        return r
    if sheet:
        r.provenance["sheet"] = sheet
    raw_values: dict[str, Any] = {}
    for f in m.fields:
        if (f.sheet is not None and f.sheet != sheet) or f.phase > phase:
            continue
        raw = _get(row, f.column)
        raw_values[f.cmon_field] = raw
        if f.transform == "constant":
            r.record[f.cmon_field] = f.default
            r.defaults.append(f.cmon_field)
            continue
        value = None
        if not (_empty(raw) and f.transform != "first_non_empty"):
            try:
                value = _transform(f, raw, row, h)
            except _BadValue as exc:
                r.reasons.append(str(exc))
                r.codes.append("BAD_VALUE")
                continue
            if f.transform == "first_non_empty" and not _empty(value) and _empty(_get(row, f.args[0])):
                r.fallbacks.append((f.cmon_field, next(c for c in f.args if not _empty(_get(row, c)))))
        if _empty(value) or value == []:
            if f.default is not None:
                r.record[f.cmon_field] = f.default
                r.defaults.append(f.cmon_field)
                continue
            r.absent.append((f.cmon_field, f.if_absent))
            _unread(r, f, raw)
            if f.if_absent == "REFUSE_ROW":
                where = f" (source {', '.join(f.args) if f.transform == 'first_non_empty' else repr(f.column)})"
                r.reasons.append(f"required field {f.cmon_field} is empty{where}")
                r.codes.append("MISSING_REQUIRED")
            r.record[f.cmon_field] = "UNKNOWN" if f.if_absent == "UNKNOWN" else None
            continue
        if f.value_map_id is not None:
            vm = m.value_maps[f.value_map_id]
            rule = vm.get("unlisted", "REFUSE")
            mapped = []
            for item in (value if isinstance(value, list) else [value]):
                key = str(item)
                if key in vm["values"]:
                    mapped.append(vm["values"][key])
                    continue
                shown = str(raw).strip() if not isinstance(raw, list) else key
                r.unlisted.append((f.cmon_field, shown, rule))
                _unread(r, f, raw)
                if rule == "UNKNOWN":
                    mapped.append("UNKNOWN")
                elif rule == "OTHER":
                    mapped.append("other")
                else:
                    mapped.append(None)
                    r.codes.append("UNLISTED_VALUE")
                    label = MISSING_LABEL.get(f.cmon_field, f.cmon_field)
                    if rule == "MISSING":
                        r.reasons.append(f"unmapped {label} {shown!r} not in {f.value_map_id}; relationship not used, "
                                         f"listed as MISSING")
                    else:
                        r.reasons.append(f"{f.cmon_field} {shown!r} not in {f.value_map_id}")
            mapped = [True if v == "true" else False if v == "false" else v for v in mapped]
            value = mapped if isinstance(value, list) else mapped[0]
        r.record[f.cmon_field] = value
    # Country is fixed per mapping (MR-6).
    own = r.record.get("country")
    if isinstance(own, str) and own and own not in ("UNKNOWN",) and own.upper() != m.country:
        r.reasons.append(f"country {own!r} is not the mapping's country {m.country} (MR-6)")
        r.codes.append("WRONG_COUNTRY")
    r.record["country"] = m.country
    # Personal-data check on free text (MR-9). The value is not repeated in the report.
    for name in PERSONAL_DATA_FIELDS:
        if _personal(r.record.get(name)):
            r.reasons.append(f"{name} looks like personal data ('@' or a run of 6+ digits); value not shown (MR-9)")
            r.codes.append("PERSONAL_DATA")
    if m.kind == "actual_alerts" and not r.reasons:
        try:
            alert_from_dict(alert_dict(r.record))
        except (ValueError, KeyError, TypeError) as exc:
            r.reasons.append(f"not a valid CMON alert: {exc}")
            r.codes.append("BAD_VALUE")
    if m.kind == "application_architecture" and r.reasons and "WRONG_COUNTRY" not in r.codes \
            and "PERSONAL_DATA" not in r.codes and r.record.get("from") and r.record.get("to"):
        section = r.record.get("section")
        raw_type = raw_values.get("type")
        doc = f"document v{h['source_document_version']}" + (f" {section}" if section else "")
        if "UNLISTED_VALUE" in r.codes:
            evidence = f"unmapped interaction type {str(raw_type).strip()!r} ({doc})"
        elif not section:
            evidence = f"no document section ({doc}): relationship not DOCUMENTED, so not used"
        else:
            evidence = f"{'; '.join(r.reasons)} ({doc})"
        r.missing_edge = {"from": r.record["from"], "to": r.record["to"], "type": None, "status": "MISSING",
                          "provenance": {"source": "intake", "ref": f"{m.mapping_id} v{h['version']}",
                                         "document": h["source_document"], "section": section or None},
                          "evidence": evidence, "used_by_rules": False}
    return r


def _key(m: Mapping, record: dict) -> tuple:
    for k in KEY_FIELDS:
        if record.get(k):
            return (k, str(record[k]))
    if m.kind == "application_architecture":
        return ("edge", str(record.get("from")), str(record.get("to")), str(record.get("type")))
    return ("record", canonical_hash(record))


def alert_dict(record: dict) -> dict:
    """A normalised ``actual_alerts`` record -> the dict :func:`cmon.models.alert_from_dict` reads."""
    out = {k: record.get(k) for k in ("alert_id", "timestamp", "country", "resource_id", "source", "category",
                                      "severity", "title")}
    out["description"] = record.get("description") or ""
    out["location"] = record.get("location")
    out["state"] = record.get("state")
    if record.get("tool_rule_id"):
        out["attributes"] = {"tool_rule_id": str(record["tool_rule_id"])}
    return out


@dataclass(frozen=True)
class IntakeResult:
    mapping: Mapping
    loaded: tuple[_Row, ...]      # sorted by record key
    refused: tuple[_Row, ...]     # sorted by (reasons, row_ref)
    rows: tuple[_Row, ...]        # every row, input order
    phase: str = "P1"

    def records(self) -> list[dict]:
        return [dict(r.record) for r in self.loaded]


def _check_phase(phase: str) -> None:
    if phase not in PHASES:
        raise ValueError(f"phase must be one of {', '.join(PHASES)}")


def normalise(mapping: Mapping, rows: list[dict], source_name: str = "", *, phase: str = "P1") -> IntakeResult:
    """Apply ``mapping`` to every row. Pure: nothing is written or loaded. Fields of a phase after ``phase``
    are mapped but ignored (MR-8), so P1 output is the same with those columns present or absent."""
    _check_phase(phase)
    applied = [_apply_row(mapping, row, i, source_name, phase) for i, row in enumerate(rows, start=1)]
    ok = [r for r in applied if not r.reasons]
    by_key: dict[tuple, list[_Row]] = {}
    for r in ok:
        by_key.setdefault((r.provenance.get("sheet"),) + _key(mapping, r.record), []).append(r)
    for key, group in by_key.items():
        if len(group) > 1:  # every copy refused: which one "wins" would depend on row order (MR-7)
            for r in group:
                r.reasons.append(f"duplicate {key[1]} {key[2]!r}")
                r.codes.append("DUPLICATE_KEY")
    loaded = sorted((r for r in applied if not r.reasons),
                    key=lambda r: ((r.provenance.get("sheet") or ""),) + _key(mapping, r.record))
    refused = sorted((r for r in applied if r.reasons), key=lambda r: (r.reasons, r.row_ref))
    return IntakeResult(mapping, tuple(loaded), tuple(refused), tuple(applied), phase)


def _rows_hash(rows: list[dict]) -> str:
    """SHA-256 of the canonical row set; order-independent, so shuffled rows hash the same (MR-7)."""
    lines = sorted(json.dumps(r, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
                   for r in rows)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def dry_run(mapping: Mapping, rows: list[dict], source_name: str, *, phase: str = "P1") -> dict:
    """The ``cmon.intake-report/1`` dry-run report (MR-2). Writes nothing; the output is a draft proposal."""
    res = normalise(mapping, rows, source_name, phase=phase)
    unlisted: dict[tuple[str, str, str], int] = {}
    absent: dict[tuple[str, str], int] = {}
    defaults: dict[str, int] = {}
    fallbacks: dict[tuple[str, str], int] = {}
    outcomes = {k: 0 for k in IF_ABSENT}
    for r in res.rows:
        for item in r.unlisted:
            unlisted[item] = unlisted.get(item, 0) + 1
        for item in r.absent:
            absent[item] = absent.get(item, 0) + 1
        for name in r.defaults:
            defaults[name] = defaults.get(name, 0) + 1
        for item in r.fallbacks:
            fallbacks[item] = fallbacks.get(item, 0) + 1
        for outcome in sorted({o for _, o in r.absent}):
            outcomes[outcome] += 1
    rows_loaded, refused = len(res.loaded), len(res.refused)
    missing_edges = sorted((r.missing_edge for r in res.refused if r.missing_edge),
                           key=lambda e: (e["from"], e["to"], e["evidence"]))
    return {
        "schema": REPORT_SCHEMA, "draft": True,
        "mapping_id": mapping.mapping_id, "mapping_version": mapping.header["version"],
        "mapping_status": mapping.header["status"], "source_kind": mapping.kind, "country": mapping.country,
        "source_name": source_name, "source_sha256": _rows_hash(rows),
        "rows_read": len(rows), "rows_loaded": rows_loaded,
        "rows_refused": [{"row_ref": r.row_ref, "reasons": list(r.reasons), "codes": sorted(set(r.codes))}
                         for r in res.refused],
        "unlisted_values": [{"field": f, "value": v, "count": n, "rule": rule}
                            for (f, v, rule), n in sorted(unlisted.items())],
        "absent_fields": [{"field": f, "if_absent": o, "count": n} for (f, o), n in sorted(absent.items())],
        "outcomes": outcomes,
        "defaults_used": [{"field": f, "count": n, "label": "DERIVED"} for f, n in sorted(defaults.items())],
        "phase": phase,
        "phase_ignored_fields": sorted({f.cmon_field for f in mapping.fields if f.phase > phase}),
        "fallbacks_used": [{"field": f, "used": c, "count": n} for (f, c), n in sorted(fallbacks.items())],
        "records_preview": [{"record": dict(r.record),
                             "provenance": {k: v for k, v in r.provenance.items() if k != "unread"},
                             "derived": sorted(r.defaults)} for r in res.loaded[:PREVIEW_MAX]],
        "missing_edges": missing_edges,
        "checks": {"rows_add_up": len(rows) == rows_loaded + refused,
                   "cross_country_rows": sum(1 for r in res.loaded if r.record.get("country") != mapping.country),
                   "cross_country_refused": sum(1 for r in res.refused if "WRONG_COUNTRY" in r.codes),
                   "personal_data_flags": sum(1 for r in res.refused if "PERSONAL_DATA" in r.codes)},
    }


# --------------------------------------------------------------------------------------
# Draft catalogue (feeds the existing cmon.catalogue/1 format; a proposal, never loaded as approved)
# --------------------------------------------------------------------------------------

PENDING_APPROVAL = {"status": "DRAFT", "submitted_by": "Intake submitter (pending)",
                    "validated_by": "Intake validator (pending)", "approved_by": "Intake approver (pending)",
                    "approved_at": "1970-01-01T00:00:00Z",
                    "change_reason": "Draft proposal from a mapping intake; not used until three-role approval"}


def draft_catalogue(app_result: IntakeResult, arch_result: IntakeResult | None = None, *,
                    version: int = 1) -> tuple[dict, list[str]]:
    """A DRAFT ``cmon.catalogue/1`` document from an application dictionary intake (and optionally an
    architecture intake), plus the list of items left out and why. ``reference.parse_catalogue`` accepts it only
    with ``allow_draft=True`` (R7.2: nothing is used before three-role approval). Nothing is guessed: an
    application with UNKNOWN criticality or customer-facing flag stays out, and so does an edge whose ends are not
    in the draft."""
    country = app_result.mapping.country
    notes: list[str] = []
    apps: dict[str, dict] = {}
    comps: dict[str, dict] = {}
    for r in app_result.loaded:
        rec = r.record
        if r.provenance.get("sheet") == "Apps" or ("application_id" in rec and "resource_id" not in rec):
            aid = rec["application_id"]
            missing = [k for k in ("criticality", "customer_facing", "owner_team", "oncall_ref")
                       if rec.get(k) in (None, "UNKNOWN")]
            if missing:
                notes.append(f"{aid} left out: {', '.join(missing)} unknown")
                continue
            oncall = rec["oncall_ref"]
            if not _ONCALL.match(oncall):  # never rewritten here: declare prefix(oncall-) in the mapping (3.5)
                notes.append(f"{aid} left out: oncall_ref {oncall!r} does not match {_ONCALL.pattern}")
                continue
            apps[aid] = {"application_id": aid, "name": rec["name"], "criticality": rec["criticality"],
                         "customer_facing": rec["customer_facing"], "owner_team": rec["owner_team"],
                         "oncall_ref": oncall, "dictionary_id": None, "customer_impact_evidence_fields": []}
    for r in app_result.loaded:
        rec = r.record
        if "resource_id" not in rec:
            continue
        ids = rec.get("application_ids") or []
        ids = [ids] if isinstance(ids, str) else list(ids)
        kept = sorted(a for a in ids if a in apps)
        for a in sorted(set(ids) - set(kept)):
            notes.append(f"{rec['resource_id']}: application {a} is not in the draft")
        dc = rec.get("data_center")
        comps[rec["resource_id"]] = {
            "resource_id": rec["resource_id"], "name": rec.get("name") or rec["resource_id"],
            "category": rec["category"], "role": rec.get("role") if rec.get("role") in ROLES else "other",
            "data_center": dc if dc and dc != "UNKNOWN" else "", "application_ids": kept,
            "owner_team": None, "oncall_ref": None, "monitored_by": []}
    deps = []
    for r in (arch_result.loaded if arch_result else ()):
        rec = r.record
        if rec["from"] not in comps or rec["to"] not in comps:
            notes.append(f"edge {rec['from']} -[{rec['type']}]-> {rec['to']} left out: end not in the draft")
            continue
        if rec["type"] not in DEPENDENCY_TYPES:
            notes.append(f"edge {rec['from']} -> {rec['to']} left out: type {rec['type']!r} unknown")
            continue
        deps.append({"from": rec["from"], "to": rec["to"], "type": rec["type"]})
    dcs = sorted({c["data_center"] for c in comps.values() if c["data_center"]})
    doc = {"schema": "cmon.catalogue/1", "country": country, "version": version, "approval": dict(PENDING_APPROVAL),
           "data_centers": [{"dc_id": d, "name": f"{d} (from intake)"} for d in dcs],
           "applications": [apps[k] for k in sorted(apps)], "business_services": [],
           "components": [comps[k] for k in sorted(comps)],
           "dependencies": sorted(deps, key=lambda d: (d["from"], d["to"], d["type"]))}
    return doc, sorted(notes)


# --------------------------------------------------------------------------------------
# Helpers for the web routes (contracts.md 3.4); the routes themselves live in web/server.py
# --------------------------------------------------------------------------------------


def dry_run_request(body: Any, country: str, body_bytes: int = 0) -> tuple[int, dict]:
    """``POST /api/intake/dry-run?country=CC``: body ``{"mapping": {...}, "rows": [...]}`` or
    ``{"mapping": {...}, "csv": "..."}``. Returns (status, payload); nothing is stored."""
    if body_bytes > MAX_BODY_BYTES:
        return 413, {"error": f"request larger than {MAX_BODY_BYTES} bytes"}
    if not isinstance(body, dict) or "mapping" not in body or ("rows" in body) == ("csv" in body):
        return 400, {"error": "send {\"mapping\": {...}} with exactly one of \"rows\" or \"csv\""}
    try:
        mapping = load_mapping(body["mapping"])
    except MappingError as exc:
        return 400, {"error": str(exc)}
    if mapping.country != country:
        return 400, {"error": f"mapping country {mapping.country} is not this server's country {country}"}
    try:
        rows = read_rows(body["csv"], "csv") if "csv" in body else body["rows"]
    except (ValueError, csv.Error) as exc:
        return 400, {"error": f"cannot read rows: {exc}"}
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return 400, {"error": "rows must be a list of objects"}
    if len(rows) > MAX_ROWS:
        return 413, {"error": f"more than {MAX_ROWS} rows"}
    return 200, dry_run(mapping, rows, str(body.get("source_name") or "request"))


def intake_samples(country: str, root: Path = _SAMPLES) -> dict:
    """``GET /api/intake/samples?country=CC``: the bundled synthetic sample mappings and sources of one country."""
    out = []
    index = root / country / "samples.json"
    if index.is_file():
        for s in json.loads(index.read_text(encoding="utf-8"))["samples"]:
            mapping = json.loads((root / country / "mappings" / s["mapping"]).read_text(encoding="utf-8"))
            rows: list[dict] = []
            for src in s["sources"]:
                rows += read_rows(root / country / "sources" / src["file"], src["format"], sheet=src.get("sheet"))
            out.append({"title": s["title"], "stretch": bool(s.get("stretch")), "mapping": mapping,
                        "sources": s["sources"], "rows": rows})
    return {"schema": "cmon.intake-samples/1", "country": country, "samples": out}


def load_sample(country: str, mapping_id: str, root: Path = _SAMPLES) -> tuple[Mapping, list[dict], str]:
    """One bundled sample: its mapping, rows and source name."""
    for s in intake_samples(country, root)["samples"]:
        if s["mapping"]["header"]["mapping_id"] == mapping_id:
            return load_mapping(s["mapping"]), s["rows"], " + ".join(x["file"] for x in s["sources"])
    raise KeyError(mapping_id)


def main(argv: list[str] | None = None) -> None:
    """``python -m cmon.intake MAPPING SOURCE [SHEET=SOURCE ...] [--format csv|json]``: print a dry-run report."""
    import argparse
    p = argparse.ArgumentParser(description="CMON mapping intake dry run (synthetic data only; writes nothing).")
    p.add_argument("mapping", help="cmon.mapping/1 JSON file or a folder of the three template CSVs")
    p.add_argument("sources", nargs="+", help="source file, or SHEET=FILE for a sheet of a multi-sheet source")
    p.add_argument("--format", choices=["csv", "json"], help="source format (default: from the file suffix)")
    args = p.parse_args(argv)
    mapping = load_mapping(args.mapping)
    rows: list[dict] = []
    for spec in args.sources:
        sheet, _, file = spec.rpartition("=") if "=" in spec else (None, "", spec)
        fmt = args.format or ("json" if file.endswith(".json") else "csv")
        rows += read_rows(Path(file), fmt, sheet=sheet or None)
    print(json.dumps(dry_run(mapping, rows, " + ".join(Path(s.rpartition("=")[2]).name for s in args.sources)),
                     indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
