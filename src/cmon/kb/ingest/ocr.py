"""Local OCR with the Tesseract binary (Owner-approved, OP-3). There is no Python wrapper and no network.

- The binary runs as a subprocess with a timeout, a minimal environment and one thread (``OMP_THREAD_LIMIT=1``,
  so the result is deterministic). The image goes in on stdin and TSV comes out on stdout: no temporary file, and
  no path taken from the upload.
- Only PNG and JPEG are sent, after a pixel-count guard (``safety.image_size``). Other image formats inside
  documents (EMF, WMF, TIFF, GIF) are IMAGE_NOT_READ.
- Every OCR result is ``method: "OCR"``, ``evidence: "INFERRED"``, ``confidence: "LOW"`` and ``review_needed:
  true`` (kb-business-rules: OCR readings are LOW until confirmed).
- Diagram structure (connections, arrows, layout) is never interpreted: each image read by OCR carries
  ``structure: "DIAGRAM_EDGES_NOT_READ"`` and a flag. Text labels become ``candidate_labels`` with
  ``evidence_class: "INFERRED"`` and ``status: "PENDING_REVIEW"``.
- QA ruling: OCR misreads identifiers ("api01" as "api0l"). An identifier from OCR is a candidate only
  (``may_create_entity``, ``may_merge`` and ``may_raise_question`` are all false), and identifier-like tokens are
  flagged OCR_IDENTIFIER_REVIEW.
- If the binary is missing, fails or times out, the image is "not read" with the reason, and nothing is guessed.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import Any

from cmon.kb.ingest.model import IMAGE, IMAGE_NOT_READ, OCR_NO_TEXT, TEXT, Extraction, sha256
from cmon.kb.ingest.safety import JPEG_MAGIC, PNG_MAGIC, IngestError, Limits, image_size

CAVEAT = ("Read by OCR from an image: characters can be misread (for example 0/O, 1/I, 5/S). "
          "Review against the original before approval. Diagram structure is not interpreted.")
DIAGRAM_EDGES_NOT_READ = "DIAGRAM_EDGES_NOT_READ"
OCR_IDENTIFIER_REVIEW = "OCR_IDENTIFIER_REVIEW"
_IDENT = re.compile(r"(?=\S*[A-Za-z])(?=\S*\d)[A-Za-z0-9][A-Za-z0-9._-]*")
# QA ruling: an identifier that came from OCR never creates a component, a merge or a question on its own.
OCR_USE = {"may_create_entity": False, "may_merge": False, "may_raise_question": False}


def candidate(text: str, confidence: float) -> dict[str, Any]:
    """One OCR text line as a review candidate. Identifier-like tokens (letters and digits) are listed, so the
    extraction stage can only match them against identifiers from other sources, never trust them alone."""
    return {"text": text, "confidence": confidence, "method": "OCR", "evidence_class": "INFERRED",
            "status": "PENDING_REVIEW", "review_needed": True,
            "identifier_tokens": [m.group(0) for m in _IDENT.finditer(text)], **OCR_USE}


@dataclass
class OcrResult:
    status: str                       # read | no_text | unavailable | failed | unsupported
    reason: str = ""
    lines: list[dict[str, Any]] = field(default_factory=list)   # {text, confidence}
    mean_confidence: float | None = None


class Ocr:
    """The Tesseract binary. ``Ocr(enabled=False)`` (or a missing binary) degrades every image to not read."""

    def __init__(self, binary: str = "tesseract", *, timeout: float = 30.0, lang: str = "eng",
                 enabled: bool = True) -> None:
        self.binary, self.timeout, self.lang, self.enabled = binary, timeout, lang, enabled
        self._path: str | None = shutil.which(binary) if enabled else None
        self._version: str | None = None

    @property
    def available(self) -> bool:
        return self._path is not None

    @property
    def engine(self) -> str:
        """``tesseract 5.3.4`` (part of the reparse cache key), or ``none``."""
        if not self.available:
            return "none"
        if self._version is None:
            try:
                out = subprocess.run([self._path, "--version"], capture_output=True, timeout=10, env=self._env(),
                                     check=False)
                first = (out.stdout or out.stderr).decode("utf-8", "replace").splitlines()
                self._version = first[0].strip() if first else "tesseract"
            except (OSError, subprocess.SubprocessError):
                self._version = "tesseract (version unknown)"
        return self._version

    @staticmethod
    def _env() -> dict[str, str]:
        return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "OMP_THREAD_LIMIT": "1", "LC_ALL": "C"}

    def read(self, data: bytes) -> OcrResult:
        if not self.available:
            return OcrResult("unavailable", "image not read (OCR unavailable)")
        if not data.startswith((PNG_MAGIC, JPEG_MAGIC)):
            return OcrResult("unsupported", "image format not supported for OCR (PNG and JPEG only)")
        try:
            # Fixed argument list; the image on stdin; cwd and TMPDIR in a private directory removed afterwards.
            with tempfile.TemporaryDirectory(prefix="cmon-ocr-") as tmp:
                proc = subprocess.run([self._path, "stdin", "stdout", "-l", self.lang, "--psm", "3", "tsv"],
                                      input=data, capture_output=True, timeout=self.timeout, cwd=tmp,
                                      env={**self._env(), "TMPDIR": tmp}, check=False)
        except subprocess.TimeoutExpired:
            return OcrResult("failed", f"OCR timed out after {self.timeout:g} s")
        except OSError:
            return OcrResult("unavailable", "image not read (OCR unavailable)")
        if proc.returncode != 0:
            return OcrResult("failed", f"OCR failed (exit {proc.returncode})")  # stderr may echo content: not kept
        return _parse_tsv(proc.stdout.decode("utf-8", "replace"))


def _parse_tsv(tsv: str) -> OcrResult:
    lines: dict[tuple[int, int, int, int], list[tuple[str, float]]] = {}
    for row in tsv.splitlines()[1:]:
        f = row.split("\t")
        if len(f) < 12 or f[0] != "5":
            continue
        text = f[11].strip()
        try:
            conf = float(f[10])
        except ValueError:
            continue
        if text and conf >= 0:
            lines.setdefault((int(f[1]), int(f[2]), int(f[3]), int(f[4])), []).append((text, conf))
    out = [{"text": " ".join(t for t, _ in ws), "confidence": round(sum(c for _, c in ws) / len(ws), 1)}
           for _, ws in sorted(lines.items())]
    if not out:
        return OcrResult("no_text", "OCR found no text in the image")
    words = [c for ws in lines.values() for _, c in ws]
    return OcrResult("read", "", out, round(sum(words) / len(words), 1))


def image_format(data: bytes) -> str:
    if data.startswith(PNG_MAGIC):
        return "png"
    if data.startswith(JPEG_MAGIC):
        return "jpeg"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if data.startswith(b"GIF8"):
        return "gif"
    if data[:4] == b"\xd7\xcd\xc6\x9a" or data[:4] == b"\x01\x00\x09\x00":
        return "wmf"
    if data[:4] == b"\x01\x00\x00\x00" and data[40:44] == b" EMF":
        return "emf"
    return "unknown"


def add_image(x: Extraction, data: bytes, locator: dict[str, Any], ocr: Ocr | None, limits: Limits,
              *, label: str = "image") -> dict[str, Any]:
    """Add an image block (and, when OCR reads text, a text block) and reconcile the image:
    - accepted: OCR read text;
    - unresolved: OCR_NO_TEXT, or IMAGE_NOT_READ with the reason (OCR unavailable, unsupported format, too large,
      over the per-file image limit, failed)."""
    fmt = image_format(data)
    content: dict[str, Any] = {"format": fmt, "bytes": len(data), "sha256": sha256(data),
                               "structure": DIAGRAM_EDGES_NOT_READ, "candidate_labels": []}
    n_images = sum(1 for b in x.blocks if b["kind"] == IMAGE)
    if n_images >= limits.max_images:
        res = OcrResult("unsupported", f"over the {limits.max_images}-image limit for OCR in one file")
    elif fmt not in ("png", "jpeg"):
        res = OcrResult("unsupported", f"{fmt.upper()} images are not read (OCR takes PNG and JPEG)")
    else:
        try:
            content["width"], content["height"] = image_size(data, limits)
        except IngestError as exc:
            res = OcrResult("unsupported", str(exc))
        else:
            res = (ocr or Ocr(enabled=False)).read(data)
    content["ocr"] = {"status": res.status, "reason": res.reason or None,
                      "engine": ocr.engine if ocr is not None else "none", "mean_confidence": res.mean_confidence}
    method = "OCR" if res.status == "read" else "NONE"
    if res.status == "read":
        content["candidate_labels"] = [candidate(ln["text"], ln["confidence"]) for ln in res.lines]
    blk = x.add_block(IMAGE, locator, content, method=method, confidence="LOW", evidence="INFERRED",
                      review_needed=True)
    if res.status == "read":
        ids = sorted({t for c in content["candidate_labels"] for t in c["identifier_tokens"]})
        if ids:
            x.flag("ocr_identifier", OCR_IDENTIFIER_REVIEW,
                   f"{len(ids)} identifier-like token(s) read by OCR; OCR misreads characters (0/O, 1/l), so they "
                   "are candidates only: they never create a component, a merge or a question on their own",
                   **locator)
        paras = [{"index": i, "text": ln["text"], "ocr_confidence": ln["confidence"],
                  "locator": {**locator, "line": i}} for i, ln in enumerate(res.lines, 1)]
        x.add_block(TEXT, locator, {"path": [label], "paragraphs": paras, "text": "\n".join(p["text"] for p in paras),
                                    "caveat": CAVEAT},
                    method="OCR", confidence="LOW", evidence="INFERRED", review_needed=True,
                    source_block=blk["block_id"])
        x.reconciliation.note("image", locator, "accepted")
        x.flag("ocr", DIAGRAM_EDGES_NOT_READ, "labels read by OCR (INFERRED, review needed); connections, arrows "
                                              "and layout were not read", **locator)
    elif res.status == "no_text":
        x.reconciliation.note("image", locator, "unresolved", OCR_NO_TEXT, res.reason)
    else:
        x.reconciliation.note("image", locator, "unresolved", IMAGE_NOT_READ, res.reason)
    return blk


def read_image(data: bytes, x: Extraction, limits: Limits = Limits(), ocr: Ocr | None = None) -> None:
    """A PNG or JPEG upload: one image, read by OCR when it is available."""
    add_image(x, data, {"image": 1}, ocr, limits, label="uploaded image")
