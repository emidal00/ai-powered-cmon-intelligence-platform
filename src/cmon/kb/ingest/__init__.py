"""Knowledge Base document ingestion: untrusted upload -> extracted blocks + reconciliation (kb-contract §1, §7).

    from cmon.kb.ingest import ingest
    result = ingest(data, "inventory.xlsx", mime="application/vnd...sheet")

``ingest`` never raises for a bad file. It returns ``status: "EXTRACTED"`` with the blocks, or ``status:
"FAILED"`` with a ``reason_code`` and a ``reason``. Either way the document itself is counted in the
reconciliation. Readers: xlsx/xlsm, docx/docm, csv/tsv, txt/md, json, png/jpg (OCR), and pdf (pypdf, optional
extra ``kb``). Standard library only, apart from those two Owner-approved local tools. No network.

Logging: only the document id, the format, counts and reason codes are logged, never names or content.
"""

from __future__ import annotations

import logging
from typing import Any

from cmon.kb.ingest.classify import suggest
from cmon.kb.ingest.csv_reader import read_csv, read_json, read_text
from cmon.kb.ingest.docx import read_docx
from cmon.kb.legacy import suggestion as legacy_suggestion
from cmon.kb.ingest.model import READER_VERSION, SCHEMA, UNSUPPORTED_FORMAT, Extraction, rows_as_dicts, sha256
from cmon.kb.ingest.ocr import Ocr, read_image
from cmon.kb.ingest.pdf import PdfBackend, pdf_backend, read_pdf
from cmon.kb.ingest.registry import ExtractionCache, UploadRegistry
from cmon.kb.ingest.safety import IngestError, Limits, check_batch, detect_format
from cmon.kb.ingest.xlsx import read_xlsx

__all__ = ["ingest", "ingest_batch", "suggest", "rows_as_dicts", "Limits", "Ocr", "ExtractionCache",
           "UploadRegistry", "IngestError", "pdf_backend", "SCHEMA", "READER_VERSION"]

log = logging.getLogger("cmon.kb.ingest")

_CODES = {"unsupported": UNSUPPORTED_FORMAT, "mime_mismatch": UNSUPPORTED_FORMAT, "magic_mismatch": UNSUPPORTED_FORMAT}
_DEFAULT_OCR: Ocr | None = None


def default_ocr() -> Ocr:
    global _DEFAULT_OCR
    if _DEFAULT_OCR is None:
        _DEFAULT_OCR = Ocr()
    return _DEFAULT_OCR


def _read(fmt: str, data: bytes, x: Extraction, limits: Limits, ocr: Ocr, pdf: PdfBackend, name: str) -> None:
    if fmt == "xlsx":
        read_xlsx(data, x, limits, ocr)
    elif fmt == "docx":
        read_docx(data, x, limits, ocr)
    elif fmt == "csv":
        read_csv(data, x, limits, tsv=name.lower().endswith(".tsv"))
    elif fmt == "text":
        read_text(data, x, limits)
    elif fmt == "json":
        read_json(data, x, limits)
    elif fmt == "image":
        read_image(data, x, limits, ocr)
    elif fmt == "pdf":
        read_pdf(data, x, limits, ocr, pdf)


def ingest(data: bytes, name: str, *, mime: str | None = None, limits: Limits = Limits(), ocr: Ocr | None = None,
           pdf: PdfBackend | None = None, cache: ExtractionCache | None = None,
           with_suggestion: bool = True, registry: UploadRegistry | None = None, uploader: str | None = None,
           at: str | None = None) -> dict[str, Any]:
    """Read one uploaded file. The same bytes give the same result (and, with ``cache``, are not re-parsed).

    With ``registry``, the upload is recorded first. A byte-identical re-upload returns ``status:
    "ALREADY_UPLOADED"`` with the existing ``document_id`` and is not extracted again (QA ruling)."""
    sha = sha256(data)
    if registry is not None:
        ev = registry.record(name, sha, uploader=uploader, at=at)
        if ev["re_upload"]:
            log.info("kb ingest %s: already uploaded, not extracted again", ev["document_id"])
            return {"schema": SCHEMA, "status": "ALREADY_UPLOADED", "reason_code": "ALREADY_UPLOADED",
                    "reason": "the same content was uploaded before; it is not extracted again",
                    "document": {"document_id": ev["document_id"], "sha256": sha, "size": len(data)},
                    "upload": ev, "reparsed": False}
    ocr = ocr if ocr is not None else default_ocr()
    pdf = pdf if pdf is not None else pdf_backend()
    key = (sha, READER_VERSION, ocr.engine, pdf.name, limits, with_suggestion, name.lower().rsplit(".", 1)[-1],
           (mime or "").lower())
    if cache is not None:
        hit = cache.get(key)
        if hit is not None:
            log.info("kb ingest %s: unchanged, not re-parsed", hit["document"]["document_id"])
            return {**hit, "reparsed": False}
    fmt = "unknown"
    x = Extraction(sha, len(data), fmt)
    try:
        fmt = detect_format(name, data, mime, limits)
        x.format = fmt
        _read(fmt, data, x, limits, ocr, pdf, name)
    except IngestError as exc:
        code = _CODES.get(exc.code, exc.code.upper())
        x.blocks.clear()
        out = x.to_dict()
        out["reconciliation"] = {"counts": {"document": {"read": 1, "accepted": 0, "rejected": 1, "skipped": 0,
                                                         "unresolved": 0}},
                                 "items": [{"unit": "document", "locator": {}, "status": "rejected",
                                            "reason_code": code, "reason": str(exc)}], "balanced": True}
        out.update(status="FAILED", reason_code=code, reason=str(exc), suggestion=None)
        log.info("kb ingest %s: rejected (%s)", x.document_id, code)
    else:
        x.reconciliation.note("document", {}, "accepted")
        out = x.to_dict()
        out.update(status="EXTRACTED", reason_code=None, reason=None,
                   suggestion=(None if not with_suggestion else legacy_suggestion(out) if out["meta"].get("legacy_schema")
                               else suggest(out)))
        if any(b["method"] == "OCR" for b in x.blocks):
            out["run_notes"] = ["Images were read by OCR: box labels only, as INFERRED candidates for review. "
                                "Connections, arrows and layout were not read (DIAGRAM_EDGES_NOT_READ)."]
        log.info("kb ingest %s: %s, %d block(s), %d flag(s)", x.document_id, fmt, len(x.blocks), len(x.flags))
    out["reparsed"] = True
    if registry is not None:
        out["upload"] = ev
    if cache is not None:
        cache.put(key, {k: v for k, v in out.items() if k != "reparsed"})
    return out


def ingest_batch(files: list[tuple[str, bytes, str | None]], *, limits: Limits = Limits(), ocr: Ocr | None = None,
                 pdf: PdfBackend | None = None, cache: ExtractionCache | None = None) -> list[dict[str, Any]]:
    """Several files (name, bytes, MIME). The batch limits apply first; files are read in ``(sha256, name)``
    order, so the result does not depend on upload order."""
    check_batch([(n, d) for n, d, _ in files], limits)
    order = sorted(files, key=lambda f: (sha256(f[1]), f[0]))
    return [ingest(d, n, mime=m, limits=limits, ocr=ocr, pdf=pdf, cache=cache) for n, d, m in order]
