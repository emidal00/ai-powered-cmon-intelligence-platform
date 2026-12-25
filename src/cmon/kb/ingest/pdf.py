"""PDF reading behind a small interface (kb-contract §7.1, OP-2 decided: pypdf, optional extra ``kb``).

``pdf_backend()`` returns the reader to use. Today that is ``PypdfBackend`` when pypdf is importable, and
otherwise ``UnavailableBackend``, which rejects the PDF as UNSUPPORTED_FORMAT with the reason "pypdf not
installed". The core never imports pypdf at module load, so it imports and its tests run without the extra.
Another library could slot in later as another backend with the same ``read`` method.

Per page:
- Text comes from pypdf's layout mode. Lines that line up in the same columns for at least three lines become a
  table block (``confidence: LOW``, ``evidence: INFERRED``, flagged "layout not preserved"); the other lines form a
  text block for the page.
- Images on the page (DCT/JPEG streams, and 8-bit grey or RGB Flate streams, rebuilt as PNG) go to OCR, up to
  ``Limits.max_images_per_page``.
- A page with images and no text layer is flagged ``scanned_page``. If OCR reads it, the page is accepted with
  ``method: OCR``; otherwise it is unresolved with IMAGE_NOT_READ.
- Encrypted PDFs are rejected with a reason and never decrypted. A damaged page is rejected; the other pages are
  still read.
"""

from __future__ import annotations

import io
import re
import struct
import zlib
from typing import Any, Protocol

from cmon.kb.ingest.model import DAMAGED, EMPTY, IMAGE_NOT_READ, OVER_LIMIT, TEXT, Extraction, cell, tabulate
from cmon.kb.ingest.ocr import Ocr, add_image
from cmon.kb.ingest.safety import IngestError, Limits

LAYOUT_NOT_PRESERVED = "LAYOUT_NOT_PRESERVED"


class PdfBackend(Protocol):
    name: str

    def read(self, data: bytes, x: Extraction, limits: Limits, ocr: Ocr | None) -> None: ...


class UnavailableBackend:
    name = "none"

    def read(self, data: bytes, x: Extraction, limits: Limits, ocr: Ocr | None) -> None:
        raise IngestError("unsupported", "pypdf not installed (pip install -e \".[kb]\")")


class PypdfBackend:
    name = "pypdf"

    def __init__(self) -> None:
        import pypdf  # noqa: F401 - optional extra "kb"
        self.version = pypdf.__version__

    def read(self, data: bytes, x: Extraction, limits: Limits, ocr: Ocr | None) -> None:
        import logging

        from pypdf import PdfReader
        from pypdf.errors import PyPdfError

        logging.getLogger("pypdf").setLevel(logging.ERROR)  # pypdf warnings can quote document content
        x.meta["pdf_backend"] = f"pypdf {self.version}"
        try:
            reader = PdfReader(io.BytesIO(data), strict=False)
            encrypted = reader.is_encrypted
        except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise IngestError("corrupt", "the PDF structure cannot be read") from None
        if encrypted:
            raise IngestError("encrypted", "the PDF is encrypted; it is not decrypted (upload an unencrypted copy)")
        try:
            pages = reader.pages
            n = len(pages)
        except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            raise IngestError("corrupt", "the PDF page tree cannot be read") from None
        x.meta["pages"] = n
        for pn in range(1, n + 1):
            ploc = {"page": pn}
            if pn > limits.max_pages:
                x.reconciliation.note("page", ploc, "skipped", OVER_LIMIT, f"over the {limits.max_pages}-page limit")
                continue
            try:
                page = pages[pn - 1]
                text = page.extract_text(extraction_mode="layout") or ""
                images = list(_images(page, limits.max_images_per_page + 1))
            except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError, zlib.error,
                    struct.error, IndexError):
                x.reconciliation.note("page", ploc, "rejected", DAMAGED, "the page content cannot be read")
                continue
            _emit_page(x, pn, text, images, limits, ocr)


def pdf_backend() -> PdfBackend:
    try:
        return PypdfBackend()
    except ImportError:
        return UnavailableBackend()


def _png(width: int, height: int, colors: int, pixels: bytes) -> bytes:
    """Raw 8-bit grey or RGB pixels -> a PNG (filter 0 per row)."""
    row = width * colors
    raw = b"".join(b"\x00" + pixels[i * row:(i + 1) * row] for i in range(height))

    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0 if colors == 1 else 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def _images(page: Any, cap: int, depth: int = 0) -> Any:
    """(data or None, reason) for each image XObject on the page (and in its forms), in resource-name order."""
    res = page.get("/Resources") if depth == 0 else page
    res = res.get_object() if res is not None else None
    xobjs = res.get("/XObject") if res is not None else None
    xobjs = xobjs.get_object() if xobjs is not None else {}
    count = 0
    for name in sorted(xobjs):
        obj = xobjs[name].get_object()
        sub = obj.get("/Subtype")
        if sub == "/Form" and depth < 3:
            inner = obj.get("/Resources")
            if inner is not None:
                for item in _images(inner.get_object(), cap - count, depth + 1):
                    count += 1
                    yield item
            continue
        if sub != "/Image":
            continue
        count += 1
        if count > cap:
            return
        filt = obj.get("/Filter")
        filters = [str(f) for f in (filt if isinstance(filt, list) else [filt] if filt is not None else [])]
        try:
            if filters and filters[-1] == "/DCTDecode":
                yield obj.get_data(), ""
                continue
            cs = obj.get("/ColorSpace")
            cs = cs.get_object() if hasattr(cs, "get_object") else cs
            colors = {"/DeviceGray": 1, "/DeviceRGB": 3}.get(str(cs))
            w, h, bpc = int(obj.get("/Width", 0)), int(obj.get("/Height", 0)), int(obj.get("/BitsPerComponent", 8))
            if colors and bpc == 8 and set(filters) <= {"/FlateDecode"} and w > 0 and h > 0 and w * h <= 40_000_000:
                px = obj.get_data()
                if len(px) >= w * h * colors:
                    yield _png(w, h, colors, px[:w * h * colors]), ""
                    continue
            yield None, f"image encoding not supported for OCR ({', '.join(filters) or 'raw'}, {cs})"
        except Exception:  # noqa: BLE001 - one undecodable image is reported, not fatal
            yield None, "the image stream cannot be decoded"


_GAP = re.compile(r"\S+(?: \S+)*")


def _cells(line: str) -> list[tuple[int, str]]:
    """Cells of a layout line: runs of text separated by two or more spaces, with their start column."""
    return [(m.start(), m.group(0)) for m in _GAP.finditer(line)]


def aligned_tables(lines: list[list[tuple[float, str]]], tol: float) -> list[tuple[int, int, list[float]]]:
    """Runs of 3+ consecutive lines with 2+ cells, every cell starting within ``tol`` of a column start of the
    run's first line. Returns (first line, end line, column starts)."""
    out = []
    i = 0
    while i < len(lines):
        anchors = [p for p, _ in lines[i]]
        if len(anchors) < 2:
            i += 1
            continue
        j = i + 1
        while j < len(lines) and len(lines[j]) >= 2 and all(min(abs(a - p) for a in anchors) <= tol
                                                            for p, _ in lines[j]):
            j += 1
        if j - i >= 3:
            out.append((i, j, anchors))
            i = j
        else:
            i += 1
    return out


def _emit_page(x: Extraction, pn: int, text: str, images: list[tuple[bytes | None, str]], limits: Limits,
               ocr: Ocr | None) -> None:
    ploc = {"page": pn}
    raw_lines = [ln.rstrip() for ln in text.splitlines()]
    numbered = [(i + 1, ln) for i, ln in enumerate(raw_lines) if ln.strip()]
    has_text = bool(numbered)
    if images and not has_text:
        x.flag("scanned_page", "SCANNED_PAGE", "image-only page (likely scanned); there is no text layer, so it is "
                                               "read only by OCR", page=pn)
    ocr_read = 0
    for k, (img, why) in enumerate(images, 1):
        iloc = {"page": pn, "image": k}
        if k > limits.max_images_per_page:
            x.reconciliation.note("image", iloc, "unresolved", IMAGE_NOT_READ,
                                  f"over the {limits.max_images_per_page}-image per-page OCR limit")
            continue
        if img is None:
            x.reconciliation.note("image", iloc, "unresolved", IMAGE_NOT_READ, why)
            continue
        blk = add_image(x, img, iloc, ocr, limits, label=f"page {pn} image {k}")
        ocr_read += blk["content"]["ocr"]["status"] == "read"
    if not has_text:
        if ocr_read:
            x.reconciliation.note("page", ploc, "accepted")
        elif images:
            x.reconciliation.note("page", ploc, "unresolved", IMAGE_NOT_READ,
                                  "image-only page (likely scanned) and OCR did not read it")
        else:
            x.reconciliation.note("page", ploc, "skipped", EMPTY, "blank page")
        return
    lines = [_cells(ln) for _, ln in numbered]
    used: set[int] = set()
    for t_no, (start, end, anchors) in enumerate(aligned_tables(lines, tol=2), 1):
        tloc = {"page": pn, "table": t_no}
        grid = []
        for li in range(start, end):
            used.add(li)
            rn = li - start + 1
            cs = []
            for pos, val in lines[li]:
                cn = min(range(len(anchors)), key=lambda c: abs(anchors[c] - pos)) + 1
                cs.append(cell(val, "string", {**tloc, "row": rn, "col": cn}, line=numbered[li][0]))
            grid.append((rn, cs))
        blk = tabulate(x, grid, tloc, limits.max_rows, method="LAYOUT", confidence="LOW",
                       detected="column-aligned layout lines")
        if blk is not None:
            blk["evidence"] = "INFERRED"  # contract §7.1: PDF tables are inferred, layout is not preserved
        x.reconciliation.note("table", tloc, "accepted")
        x.flag("pdf_table", LAYOUT_NOT_PRESERVED, "a table was inferred from text alignment; PDF layout is not "
                                                  "preserved, so check rows and columns", page=pn, table=t_no)
    paras = []
    for li, (ln_no, ln) in enumerate(numbered):
        if li in used:
            continue
        pl = {"page": pn, "paragraph": len(paras) + 1, "line": ln_no}
        paras.append({"index": len(paras) + 1, "text": " ".join(ln.split()), "locator": pl})
        x.reconciliation.note("paragraph", pl, "accepted")
    if paras:
        x.add_block(TEXT, ploc, {"path": [f"page {pn}"], "paragraphs": paras,
                                 "text": "\n".join(p["text"] for p in paras)}, method="PDF_TEXT", confidence="MEDIUM")
        x.reconciliation.note("section", {"page": pn, "section": f"page {pn}"}, "accepted")
    x.reconciliation.note("page", ploc, "accepted")


def read_pdf(data: bytes, x: Extraction, limits: Limits = Limits(), ocr: Ocr | None = None,
             backend: PdfBackend | None = None) -> None:
    (backend or pdf_backend()).read(data, x, limits, ocr)
