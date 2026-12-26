"""Change detection: a content hash, so unchanged files are not re-parsed, plus re-upload detection.

- ``ExtractionCache`` keys each extraction by ``(sha256, reader version, OCR engine, PDF backend, limits)``.
  The same bytes under any name give the cached extraction, so nothing is re-parsed. A new reader version or
  OCR engine re-parses, because its output can differ.
- ``UploadRegistry`` records upload events. It reports:
  - ``re_upload``: the same bytes were uploaded before, possibly under another name;
  - ``changed``: this name was uploaded before with different bytes, and which document it supersedes.

Both are in memory. The KB store (kb-contract §5) persists documents and upload events; these classes hold the
rules, so a store can wrap them. No clock is read: the caller passes the event time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from cmon.kb.ingest.model import document_id


@dataclass
class ExtractionCache:
    entries: dict[tuple, dict[str, Any]] = field(default_factory=dict)
    hits: int = 0
    misses: int = 0

    def get(self, key: tuple) -> dict[str, Any] | None:
        got = self.entries.get(key)
        if got is None:
            self.misses += 1
        else:
            self.hits += 1
        return got

    def put(self, key: tuple, value: dict[str, Any]) -> None:
        self.entries[key] = value


@dataclass
class UploadRegistry:
    events: list[dict[str, Any]] = field(default_factory=list)
    _by_sha: dict[str, list[int]] = field(default_factory=dict)
    _by_name: dict[str, list[int]] = field(default_factory=dict)

    def record(self, name: str, sha256: str, *, uploader: str | None = None, at: str | None = None,
               country_scope: tuple[str, ...] = ()) -> dict[str, Any]:
        key = name.strip().lower()
        same = self._by_sha.get(sha256, [])
        named = self._by_name.get(key, [])
        prev_shas = [self.events[i]["sha256"] for i in named]
        differing = [s for s in prev_shas if s != sha256]
        ev = {"event": len(self.events) + 1, "document_id": document_id(sha256), "sha256": sha256, "name": name,
              "uploader": uploader, "at": at, "country_scope": list(country_scope),
              "re_upload": bool(same),
              "previous_names": sorted({self.events[i]["name"] for i in same} - {name}),
              "changed": bool(differing) and prev_shas[-1] != sha256,
              "supersedes": document_id(prev_shas[-1]) if prev_shas and prev_shas[-1] != sha256 else None}
        self.events.append(ev)
        self._by_sha.setdefault(sha256, []).append(len(self.events) - 1)
        self._by_name.setdefault(key, []).append(len(self.events) - 1)
        return ev
