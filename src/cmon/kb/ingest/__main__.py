"""``python -m cmon.kb.ingest FILE... [--full] [--no-ocr]``: read documents locally and print a summary per file
(status, blocks, reconciliation counts, flags, suggested class and column mapping). ``--full`` prints the whole
``cmon.kb.extract/1`` result. Nothing is stored and nothing leaves the machine."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from cmon.kb.ingest import Ocr, ingest


def summary(r: dict) -> dict:
    s = r.get("suggestion") or {}
    return {"document_id": r["document"]["document_id"], "format": r["document"]["format"], "status": r["status"],
            "reason_code": r["reason_code"], "reason": r["reason"], "blocks": r["summary"]["blocks"],
            "rows": r["summary"]["rows"], "reconciliation": r["reconciliation"]["counts"],
            "not_accepted": [f'{i["unit"]} {i["locator"]}: {i["reason_code"]}' for i in r["reconciliation"]["items"]
                             if i["status"] != "accepted"],
            "flags": sorted({f["reason_code"] for f in r["flags"]}),
            "document_class": s.get("document_class"), "class_basis": s.get("class_basis"),
            "mappings": [{"locator": t["locator"], "class": t["document_class"],
                          "columns": {c["header"]: f'{c["field"]} ({c["confidence"]})' for c in t["columns"]}}
                         for t in s.get("tables", [])],
            **({"run_notes": r["run_notes"]} if r.get("run_notes") else {})}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m cmon.kb.ingest", description=__doc__)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--full", action="store_true", help="print the full extraction")
    ap.add_argument("--no-ocr", action="store_true", help="do not run OCR on images")
    a = ap.parse_args(argv)
    ocr = Ocr(enabled=not a.no_ocr)
    out = []
    for p in a.files:
        r = ingest(p.read_bytes(), p.name, ocr=ocr)
        out.append({"file": p.name, **(r if a.full else summary(r))})
    json.dump(out if len(out) > 1 else out[0], sys.stdout, indent=1, ensure_ascii=False, default=str)
    sys.stdout.write("\n")
    return 0 if all(o.get("status") == "EXTRACTED" for o in out) else 1


if __name__ == "__main__":
    raise SystemExit(main())
