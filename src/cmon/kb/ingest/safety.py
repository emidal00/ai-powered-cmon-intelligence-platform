"""Validation and safety for uploaded Knowledge Base documents (kb-contract §7.2). Standard library only.

Every uploaded file is untrusted data. It is parsed, and never executed or evaluated. This module provides:
- the limits (per file, per batch, ZIP entries and ratios, image pixels);
- the format check: the file extension, the declared MIME type and the magic bytes must agree;
- a guarded ZIP reader, which reads members in memory only and never extracts them to disk;
- a guarded XML parser: any DOCTYPE or ENTITY is refused, so no entity is expanded and no external reference
  is resolved.

Error messages name the rule and the limit, never document content, so they are safe to log.
"""

from __future__ import annotations

import io
import struct
import zipfile
from dataclasses import dataclass
from typing import Any, Iterable
from xml.etree import ElementTree as ET

MB = 1024 * 1024


class IngestError(ValueError):
    """The file is rejected as a whole. ``code`` is stable (for tests and the UI); the message has no content."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Limits:
    max_file_bytes: int = 20 * MB            # kb-contract §7.2
    max_batch_bytes: int = 100 * MB
    max_batch_files: int = 50
    max_zip_entries: int = 2000
    max_total_bytes: int = 200 * MB          # all decompressed ZIP members, or all PDF streams, together
    max_entry_bytes: int = 64 * MB           # one decompressed member or stream
    max_ratio: int = 100                     # decompressed / compressed, per member
    max_rows: int = 200_000                  # per table; rows past it are counted and skipped
    max_cells: int = 2_000_000               # per file
    max_pages: int = 2000                    # PDF
    max_images: int = 200                    # images sent to OCR per file; the rest are IMAGE_NOT_READ
    max_images_per_page: int = 20            # PDF: images sent to OCR per page
    max_pixels: int = 40_000_000             # per image (decompression-bomb guard before OCR)


FORMATS = {
    "xlsx": {"ext": (".xlsx", ".xlsm"), "mime": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                                  "application/vnd.ms-excel.sheet.macroenabled.12")},
    "docx": {"ext": (".docx", ".docm"), "mime": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                                  "application/vnd.ms-word.document.macroenabled.12")},
    "pdf": {"ext": (".pdf",), "mime": ("application/pdf",)},
    "csv": {"ext": (".csv", ".tsv"), "mime": ("text/csv", "text/plain", "text/tab-separated-values",
                                              "application/csv", "application/vnd.ms-excel")},
    "text": {"ext": (".txt", ".md"), "mime": ("text/plain", "text/markdown", "text/x-markdown")},
    "json": {"ext": (".json",), "mime": ("application/json", "text/json", "text/plain")},
    "image": {"ext": (".png", ".jpg", ".jpeg"), "mime": ("image/png", "image/jpeg", "image/jpg")},
}
GENERIC_MIME = ("", "application/octet-stream", "binary/octet-stream")
ACCEPTED = ", ".join(e for spec in FORMATS.values() for e in spec["ext"])
# Formats refused with a specific reason (no guessing, no conversion).
KNOWN_UNSUPPORTED = (
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "a legacy Office binary file (.xls, .doc) or an encrypted Office file; "
                                          "save an unencrypted .xlsx or .docx"),
    (b"{\\rtf", "RTF is not supported; save it as .docx"),
    (b"GIF8", "GIF images are not supported; use PNG or JPG"),
    (b"Rar!", "archives are not accepted; upload the documents themselves"),
    (b"7z\xbc\xaf", "archives are not accepted; upload the documents themselves"),
    (b"\x1f\x8b", "compressed archives are not accepted; upload the documents themselves"),
)
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"


def check_batch(files: Iterable[tuple[str, bytes]], limits: Limits = Limits()) -> None:
    """A batch of uploads: at most ``max_batch_files`` files and ``max_batch_bytes`` in total."""
    files = list(files)
    if len(files) > limits.max_batch_files:
        raise IngestError("batch_too_large", f"{len(files)} files; the limit is {limits.max_batch_files} per batch")
    total = sum(len(d) for _, d in files)
    if total > limits.max_batch_bytes:
        raise IngestError("batch_too_large", f"{total} bytes; the limit is {limits.max_batch_bytes} per batch")


def detect_format(name: str, data: bytes, mime: str | None = None, limits: Limits = Limits()) -> str:
    """The format (xlsx, docx, pdf, csv, text, json, image), or IngestError. The extension, the declared MIME type
    (when it is given and not generic) and the magic bytes must agree. Nothing is guessed from content alone."""
    if len(data) > limits.max_file_bytes:
        raise IngestError("too_large", f"file is {len(data)} bytes; the limit is {limits.max_file_bytes}")
    if not data:
        raise IngestError("empty", "file is empty")
    for magic, why in KNOWN_UNSUPPORTED:
        if data.startswith(magic):
            raise IngestError("unsupported", why)
    low = name.lower()
    fmt = next((f for f, spec in FORMATS.items() if low.endswith(spec["ext"])), None)
    if fmt is None:
        raise IngestError("unsupported", f"unsupported file type; accepted: {ACCEPTED}")
    m = (mime or "").split(";")[0].strip().lower()
    if m and m not in GENERIC_MIME and m not in FORMATS[fmt]["mime"]:
        raise IngestError("mime_mismatch", f"declared type {m!r} does not match a {fmt} file")
    if fmt in ("xlsx", "docx"):
        if not data.startswith(b"PK\x03\x04"):
            raise IngestError("magic_mismatch", f"not a {fmt} file (no ZIP signature)")
        try:
            names = set(zipfile.ZipFile(io.BytesIO(data)).namelist())
        except zipfile.BadZipFile:
            raise IngestError("corrupt", f"the {fmt} container is damaged") from None
        need = "xl/workbook.xml" if fmt == "xlsx" else "word/document.xml"
        if "[Content_Types].xml" not in names or need not in names:
            raise IngestError("magic_mismatch", f"a ZIP file, but not a {fmt} document")
    elif fmt == "pdf":
        if b"%PDF-" not in data[:1024]:
            raise IngestError("magic_mismatch", "not a PDF file (no %PDF header)")
    elif fmt == "image":
        want = PNG_MAGIC if low.endswith(".png") else JPEG_MAGIC
        if not data.startswith(want):
            raise IngestError("magic_mismatch", f"the content is not a {'PNG' if want == PNG_MAGIC else 'JPEG'} image")
        image_size(data, limits)
    else:  # text formats: no binary content
        head = data[:8192]
        if data.startswith((b"PK\x03\x04", b"%PDF", PNG_MAGIC, JPEG_MAGIC)):
            raise IngestError("magic_mismatch", "a binary file named as a text file")
        if not head.startswith((b"\xff\xfe", b"\xfe\xff")) and head.count(b"\x00") > len(head) // 100:
            raise IngestError("magic_mismatch", "binary content in a text file")
    return fmt


def image_size(data: bytes, limits: Limits = Limits()) -> tuple[int, int]:
    """(width, height) of a PNG or JPEG from its header, refusing images over ``max_pixels``."""
    w = h = 0
    if data.startswith(PNG_MAGIC) and data[12:16] == b"IHDR":
        w, h = struct.unpack(">II", data[16:24])
    elif data.startswith(JPEG_MAGIC):
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seg = struct.unpack(">H", data[i + 2:i + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                break
            i += 2 + seg
    if not w or not h:
        raise IngestError("corrupt", "the image header cannot be read")
    if w * h > limits.max_pixels:
        raise IngestError("too_large", f"image is {w}x{h} pixels; the limit is {limits.max_pixels} pixels")
    return w, h


class SafeZip:
    """Members of an OOXML container, read under the limits. Declared sizes are checked first; the actual
    decompressed size is then enforced while reading, so a member cannot exceed its limit even if its header lies."""

    def __init__(self, data: bytes, limits: Limits = Limits()) -> None:
        self.limits = limits
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise IngestError("corrupt", "the container is damaged") from None
        infos = self.zip.infolist()
        if len(infos) > limits.max_zip_entries:
            raise IngestError("zip_bomb", f"{len(infos)} entries; the limit is {limits.max_zip_entries}")
        total = 0
        for i in infos:
            if i.filename.startswith("/") or "\\" in i.filename or ".." in i.filename.split("/"):
                raise IngestError("unsafe_path", "a member path leaves the container")
            if i.flag_bits & 0x1:
                raise IngestError("encrypted", "the document is password-protected")
            total += i.file_size
            if i.file_size > limits.max_entry_bytes:
                raise IngestError("zip_bomb", f"a member declares {i.file_size} bytes; the limit is "
                                              f"{limits.max_entry_bytes}")
            if i.compress_size and i.file_size > 1024 * 1024 and i.file_size / i.compress_size > limits.max_ratio:
                raise IngestError("zip_bomb", f"compression ratio over {limits.max_ratio}:1")
        if total > limits.max_total_bytes:
            raise IngestError("zip_bomb", f"{total} bytes decompressed; the limit is {limits.max_total_bytes}")
        self.names = sorted(i.filename for i in infos)
        self._names = set(self.names)
        self._read_total = 0

    def has(self, name: str) -> bool:
        return name in self._names

    def read(self, name: str) -> bytes:
        cap = self.limits.max_entry_bytes
        info = self.zip.getinfo(name)
        out = bytearray()
        with self.zip.open(info) as fh:
            while True:
                chunk = fh.read(1 << 16)
                if not chunk:
                    break
                out += chunk
                if len(out) > cap:
                    raise IngestError("zip_bomb", f"a member decompresses past {cap} bytes")
                if info.compress_size and len(out) > 1024 * 1024 and len(out) / info.compress_size > self.limits.max_ratio:
                    raise IngestError("zip_bomb", f"compression ratio over {self.limits.max_ratio}:1")
        self._read_total += len(out)
        if self._read_total > self.limits.max_total_bytes:
            raise IngestError("zip_bomb", f"members decompress past {self.limits.max_total_bytes} bytes")
        return bytes(out)


def parse_xml(data: bytes) -> ET.Element:
    """Parse one XML part with no DTD. A DOCTYPE, and so any entity declaration (internal or external), is refused
    before parsing. That rules out entity-expansion bombs and external entity fetches."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in data[:4]:  # UTF-16 or UTF-32: check the decoded text
        try:
            text = data.decode("utf-32" if b"\x00\x00" in data[:4] else "utf-16")
        except UnicodeDecodeError:
            raise IngestError("corrupt", "an XML part has an unreadable encoding") from None
        text = text.lstrip("\ufeff")
        text = text.replace(text[:text.find("?>") + 2], "", 1) if text.startswith("<?xml") else text
        data = text.encode("utf-8")
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise IngestError("xml_entities", "XML with a DTD or entity declarations is refused")
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        raise IngestError("corrupt", "an XML part is not well formed") from None


def ns_local(tag: Any) -> str:
    """``{namespace}name`` -> ``name``."""
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""
