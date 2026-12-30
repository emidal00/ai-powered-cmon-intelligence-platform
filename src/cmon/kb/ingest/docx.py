""".docx reader (zipfile + ElementTree).

Walks the document body in order:
- The Title style goes to ``meta.title``. Headings (Heading N, in several languages, or an outline level) open
  sections. The paragraphs under a heading form that section, with the heading path as its locator.
- Tables become table blocks located by section and table number. A cell spanning columns (``gridSpan``) repeats
  its value with ``merged_from``; a vertically merged cell (``vMerge``) takes the value from the cell above.
- Embedded images (``a:blip``, ``v:imagedata``) are resolved through the relationships and sent to OCR when it is
  available. Charts, SmartArt and embedded objects are flagged; their content is not read.
- Tracked changes: inserted text is read, deleted text is not, and both are flagged.
- Comments, headers, footers and footnotes are not part of the body: flagged as not read.
- Macros in .docm (``vbaProject.bin``) are flagged ``macro_present`` and never run.
"""

from __future__ import annotations

import re
from typing import Any

from cmon.kb.ingest.model import EMPTY, IMAGE_NOT_READ, TEXT, Extraction, cell, tabulate
from cmon.kb.ingest.ocr import Ocr, add_image
from cmon.kb.ingest.safety import Limits, SafeZip, ns_local, parse_xml
from cmon.kb.ingest.xlsx import _target

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_HEADING = re.compile(r"^(?:heading|überschrift|titre|titolo|kop|título|encabezado)\s*(\d)$", re.I)


def _attr(el: Any, name: str, ns: str = W) -> str | None:
    return el.get(f"{{{ns}}}{name}") if el is not None else None


def _child(el: Any, name: str) -> Any:
    return next((c for c in el if ns_local(c.tag) == name), None) if el is not None else None


class _Para:
    def __init__(self) -> None:
        self.out: list[str] = []
        self.images: list[str] = []      # relationship ids of embedded pictures
        self.other_drawings = 0          # charts, SmartArt, shapes without a picture
        self.objects = 0
        self.deleted = self.inserted = False


def _walk(node: Any, p: _Para, deleted: bool = False) -> None:
    name = ns_local(node.tag)
    if name == "drawing" or name == "pict":
        rids = [e.get(f"{{{R}}}embed") or e.get(f"{{{R}}}id") for e in node.iter()
                if ns_local(e.tag) in ("blip", "imagedata")]
        rids = [r for r in rids if r]
        if rids:
            p.images.extend(rids)
        else:
            p.other_drawings += 1
        # text boxes inside drawings carry real text: keep walking for <w:t>
    elif name == "object":
        p.objects += 1
        return
    if name == "del":
        p.deleted = deleted = True
    elif name == "ins":
        p.inserted = True
    if name in ("t", "delText") and node.text and not deleted and name == "t":
        p.out.append(node.text)
    elif name == "tab":
        p.out.append("\t")
    elif name in ("br", "cr"):
        p.out.append("\n")
    for c in node:
        _walk(c, p, deleted)


def read_docx(data: bytes, x: Extraction, limits: Limits = Limits(), ocr: Ocr | None = None) -> None:
    z = SafeZip(data, limits)
    names: dict[str, str] = {}
    outline: dict[str, int] = {}
    if z.has("word/styles.xml"):
        for st in parse_xml(z.read("word/styles.xml")):
            if ns_local(st.tag) != "style":
                continue
            sid = _attr(st, "styleId") or ""
            names[sid] = _attr(_child(st, "name"), "val") or sid
            lvl = _child(_child(st, "pPr"), "outlineLvl")
            if (_attr(lvl, "val") or "").isdigit():
                outline[sid] = int(_attr(lvl, "val")) + 1
    rels: dict[str, str] = {}
    if z.has("word/_rels/document.xml.rels"):
        for r in parse_xml(z.read("word/_rels/document.xml.rels")):
            if r.get("TargetMode") != "External":
                rels[r.get("Id", "")] = _target("word/document.xml", r.get("Target", ""))
            else:
                rels[r.get("Id", "")] = ""
    if any(n.lower().endswith("vbaproject.bin") for n in z.names):
        x.flag("macro_present", "MACRO_PRESENT", "the document contains macros; they are never run, text only is read")
    for prefix, what in (("word/comments", "comments"), ("word/header", "headers"), ("word/footer", "footers"),
                         ("word/footnotes", "footnotes"), ("word/endnotes", "endnotes")):
        if any(n.startswith(prefix) for n in z.names):
            x.flag("not_read", "NOT_IN_BODY", f"{what} are not part of the body and are not read")
    body = _child(parse_xml(z.read("word/document.xml")), "body")
    st = {"path": [], "paras": [], "pn": 0, "img": 0, "tables": 0, "deleted": False, "inserted": False,
          "other": 0}

    def sec() -> str | None:
        return " > ".join(st["path"]) or None

    def close_section() -> None:
        s = sec() or "(before the first heading)"
        if st["paras"]:
            x.add_block(TEXT, {"section": s}, {"path": list(st["path"]), "paragraphs": st["paras"],
                                               "text": "\n".join(p["text"] for p in st["paras"])})
            x.reconciliation.note("section", {"section": s}, "accepted")
        elif st["other"]:
            x.reconciliation.note("section", {"section": s}, "accepted")  # tables or images only
        elif st["path"]:
            x.reconciliation.note("section", {"section": s}, "skipped", EMPTY, "heading with nothing under it")
        st["paras"] = []
        st["other"] = 0

    def images(p: _Para, where: dict[str, Any]) -> None:
        st["other"] += len(p.images)
        for rid in p.images:
            st["img"] += 1
            iloc = {**where, "image": st["img"]}
            part = rels.get(rid, "")
            if part and z.has(part):
                add_image(x, z.read(part), {**iloc, "part": part}, ocr, limits, label=f"image {st['img']}")
            else:
                x.reconciliation.note("image", iloc, "unresolved", IMAGE_NOT_READ,
                                      "linked image (not embedded); it is not fetched" if rid in rels
                                      else "the image part is missing")
        if p.other_drawings or p.objects:
            x.flag("drawing", IMAGE_NOT_READ, f"{p.other_drawings + p.objects} chart(s), diagram(s) or embedded "
                                              "object(s); their content is not read", **where)

    for el in (body if body is not None else []):
        tag = ns_local(el.tag)
        if tag == "p":
            st["pn"] += 1
            pn = st["pn"]
            ppr = _child(el, "pPr")
            sid = _attr(_child(ppr, "pStyle"), "val")
            sname = names.get(sid or "", sid or "")
            level = None
            if sname and sname.lower() == "title":
                level = 0  # the document title: kept in meta, not part of section paths
            elif sname and _HEADING.match(sname):
                level = int(_HEADING.match(sname).group(1))
            elif sid in outline:
                level = outline[sid]
            lvl = _child(ppr, "outlineLvl")
            if level is None and (_attr(lvl, "val") or "").isdigit():
                level = int(_attr(lvl, "val")) + 1
            p = _Para()
            _walk(el, p)
            st["deleted"] |= p.deleted
            st["inserted"] |= p.inserted
            text = "".join(p.out).strip()
            ploc = {"section": sec(), "paragraph": pn}
            ploc = {k: v for k, v in ploc.items() if v is not None}
            images(p, ploc)
            if level == 0 and text:
                x.meta.setdefault("title", text)
                x.reconciliation.note("paragraph", ploc, "accepted")
                continue
            if level is not None and text:
                close_section()
                st["path"][:] = st["path"][:level - 1] + [text]
                x.reconciliation.note("paragraph", ploc, "accepted")
                continue
            if text:
                st["paras"].append({"index": pn, "text": text, "style": sname or None, "locator": ploc})
                x.reconciliation.note("paragraph", ploc, "accepted")
            elif p.images or p.other_drawings or p.objects:
                x.reconciliation.note("paragraph", ploc, "skipped", EMPTY, "no text (image or drawing only)",
                                      listed=False)
            else:
                x.reconciliation.note("paragraph", ploc, "skipped", EMPTY, "empty paragraph", listed=False)
        elif tag == "tbl":
            st["tables"] += 1
            st["other"] += 1
            _table(x, el, sec(), st["tables"], limits, images)
    close_section()
    if st["deleted"] or st["inserted"]:
        x.flag("tracked_changes", "TRACKED_CHANGES",
               "the document has tracked changes; inserted text is read, deleted text is not")


def _table(x: Extraction, tbl: Any, section: str | None, tno: int, limits: Limits, images: Any) -> None:
    tloc = {k: v for k, v in {"section": section, "table": tno}.items() if v is not None}
    grid: list[tuple[int, list[dict[str, Any]]]] = []
    above: dict[int, dict[str, Any]] = {}
    merged = False
    for rn, tr in enumerate((r for r in tbl if ns_local(r.tag) == "tr"), 1):
        cn = 0
        cells: list[dict[str, Any]] = []
        for tc in (c for c in tr if ns_local(c.tag) == "tc"):
            cn += 1
            tcpr = _child(tc, "tcPr")
            span = int(_attr(_child(tcpr, "gridSpan"), "val") or 1)
            vm = _child(tcpr, "vMerge")
            parts = []
            for para in (e for e in tc if ns_local(e.tag) == "p"):
                p = _Para()
                _walk(para, p)
                images(p, {**tloc, "row": rn, "col": cn})
                if "".join(p.out).strip():
                    parts.append("".join(p.out).strip())
            text = "\n".join(parts)
            cloc = {**tloc, "row": rn, "col": cn}
            if vm is not None and _attr(vm, "val") != "restart" and cn in above:
                merged = True
                c = cell(above[cn]["value"], "string", cloc, merged_from=above[cn]["ref"])
            else:
                c = cell(text or None, "string", cloc)
                above[cn] = c
            cells.append(c)
            for _ in range(1, span):
                merged = True
                cn += 1
                cells.append(cell(c["value"], "string", {**tloc, "row": rn, "col": cn}, merged_from=c["ref"]))
                above[cn] = c
        grid.append((rn, cells))
    if merged:
        x.flag("merged_cells", "MERGED_CELLS", "table has merged cells; the value is repeated in the covered cells "
                                               "(marked merged_from)", **tloc)
    if tabulate(x, grid, tloc, limits.max_rows) is None:
        x.reconciliation.note("table", tloc, "skipped", EMPTY, "empty table")
    else:
        x.reconciliation.note("table", tloc, "accepted")
