"""KB document ingestion (src/cmon/kb/ingest): readers, extracted blocks, safety, reconciliation, change
detection and mapping suggestions. Criteria KI-1..KI-8 follow the coordinator's brief; contract refs are to
docs/next-phase/kb/kb-contract.md v2. Fixtures are synthetic and built here (tests/kb_fixtures.py)."""

from __future__ import annotations

import datetime as dt
import io
import json
import logging
import os
import shutil
import stat
import sys
import zipfile

import pytest

from kb_fixtures import bitmap, make_docx, make_pdf, make_xlsx, text_png, zip_bytes
from cmon.kb.ingest import ExtractionCache, Limits, Ocr, UploadRegistry, ingest, ingest_batch, rows_as_dicts
from cmon.kb.ingest import ocr as ocr_mod
from cmon.kb.ingest.pdf import PypdfBackend, UnavailableBackend, pdf_backend
from cmon.kb.ingest.safety import IngestError, parse_xml

HAS_TESS = shutil.which("tesseract") is not None
needs_tesseract = pytest.mark.skipif(not HAS_TESS, reason="tesseract binary not installed")
try:
    import pypdf  # noqa: F401
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False
needs_pypdf = pytest.mark.skipif(not HAS_PYPDF, reason="optional extra kb (pypdf) not installed")
NO_OCR = Ocr(enabled=False)


def blocks(r, kind):
    return [b for b in r["blocks"] if b["kind"] == kind]


def values(block):
    return [[c["value"] for c in row["cells"]] for row in block["content"]["rows"]]


def headers(block):
    return [h["text"] for h in block["content"]["headers"]]


def assert_balanced(r):
    rec = r["reconciliation"]
    assert rec["balanced"]
    for unit, c in rec["counts"].items():
        assert c["read"] == c["accepted"] + c["rejected"] + c["skipped"] + c["unresolved"], unit
    for item in rec["items"]:
        if item["status"] != "accepted":
            assert item["reason_code"] and item["reason"], item


def assert_provenance(r):
    """Every cell, header and paragraph has a locator naming where it came from (KI-2)."""
    for b in r["blocks"]:
        assert b["document_id"] == r["document"]["document_id"] and b["block_id"].startswith(b["document_id"])
        if b["kind"] == "table":
            for h in b["content"]["headers"]:
                assert {"row", "col"} <= set(h["locator"])
            for row in b["content"]["rows"]:
                for c in row["cells"]:
                    assert c["locator"]["row"] == row["row"] and c["locator"]["col"] == c["col"]
                    assert {"sheet", "page", "section", "table"} & set(c["locator"]), c["locator"]
        if b["kind"] == "text":
            for p in b["content"]["paragraphs"]:
                assert {"page", "section", "paragraph", "image", "part"} & set(p["locator"]), p["locator"]


# A two-sheet inventory with a title row, an empty row, an empty column, dates, a merged header and a formula.
def inventory_xlsx(order=("Host name", "IP Address", "Environment", "Site")):
    base = {"Host name": ["web-01", "db-01"], "IP Address": ["192.0.2.10", "192.0.2.20"],
            "Environment": ["PROD", "DR"], "Site": ["DC1", "DC2"]}
    rows = [["Server inventory (synthetic)"], list(order) + [None, "Commissioned"]]
    for i in range(2):
        rows.append([base[h][i] for h in order] + [None, dt.date(2024, 3, 1 + i)])
    rows.append([None] * 6)
    return make_xlsx([
        {"name": "Servers", "rows": rows},
        {"name": "Flows", "rows": [["Consumer", "Provider", "Port"], [("inline", "web-01"), "db-01", "1521/tcp"],
                                   ["web-01", "api-02", ("=TEXT(8443)", "8443/tcp")]]},
        {"name": "Teams", "rows": [["Ownership", None], ["Team", "Country"], ["Platform Team", "XA"]],
         "merges": ["A1:B1"], "state": "hidden"},
        {"name": "Notes", "rows": []},
    ])


# ---- KI-1 readers ---------------------------------------------------------------------------------------

def test_ki1_xlsx_reads_every_sheet_with_strings_dates_formulas_and_empty_rows():
    r = ingest(inventory_xlsx(), "inventory.xlsx", ocr=NO_OCR)
    assert r["status"] == "EXTRACTED" and r["document"]["format"] == "xlsx"
    assert [s["name"] for s in r["meta"]["sheets"]] == ["Servers", "Flows", "Teams", "Notes"]
    t = {b["locator"]["sheet"]: b for b in blocks(r, "table")}
    assert sorted(t) == ["Flows", "Servers", "Teams"]
    s = t["Servers"]
    assert headers(s) == ["Host name", "IP Address", "Environment", "Site", "Commissioned"]
    assert values(s) == [["web-01", "192.0.2.10", "PROD", "DC1", "2024-03-01"],
                         ["db-01", "192.0.2.20", "DR", "DC2", "2024-03-02"]]
    assert s["content"]["empty_columns"] == [] and s["content"]["preamble"][0]["text"].startswith("Server inventory")
    assert s["content"]["rows"][0]["cells"][4]["type"] == "date"
    f = t["Flows"]
    assert values(f)[0][0] == "web-01"                                    # inline string
    formula = f["content"]["rows"][1]["cells"][2]
    assert formula["value"] == "8443/tcp" and formula["formula"] is True   # cached value, never evaluated
    assert_balanced(r)
    assert_provenance(r)
    items = {(i["unit"], i["locator"].get("sheet"), i["locator"].get("row")): i for i in r["reconciliation"]["items"]}
    assert items[("row", "Servers", 1)]["reason_code"] == "ABOVE_HEADER"
    assert items[("sheet", "Notes", None)]["reason_code"] == "EMPTY"


def test_ki1_xlsx_merged_cells_repeat_the_value_and_are_flagged_hidden_sheet_flagged():
    r = ingest(inventory_xlsx(), "inventory.xlsx", ocr=NO_OCR)
    teams = next(b for b in blocks(r, "table") if b["locator"]["sheet"] == "Teams")
    assert teams["content"]["merged"] == ["A1:B1"]
    assert headers(teams) == ["Team", "Country"]           # the merged title row is preamble, not the header
    assert teams["content"]["preamble"][0]["text"] == "Ownership Ownership"
    kinds = {(f["kind"], f["locator"].get("sheet")) for f in r["flags"]}
    assert ("merged_cells", "Teams") in kinds and ("hidden_sheet", "Teams") in kinds


def test_ki1_xlsx_merged_header_names_every_column():
    x = make_xlsx([{"name": "S", "rows": [["Location", None, "Owner"], ["Site", "Room", None],
                                          ["DC1", "R1", "Ops"]], "merges": ["A1:B1", "C1:C2"]}])
    t = blocks(ingest(x, "m.xlsx", ocr=NO_OCR), "table")[0]
    assert headers(t) == ["Location", "Location", "Owner"]
    assert t["content"]["headers"][1]["locator"]["col"] == 2


def test_ki1_xlsx_1904_dates_and_xlsm_macros_flagged():
    x = make_xlsx([{"name": "S", "rows": [["Name", "Date"], ["a", dt.date(2025, 1, 2)]]}], date1904=True,
                  extra_parts={"xl/vbaProject.bin": b"\x00macro"})
    r = ingest(x, "book.xlsm", ocr=NO_OCR)
    assert values(blocks(r, "table")[0]) == [["a", "2025-01-02"]]
    assert any(f["kind"] == "macro_present" for f in r["flags"])


@pytest.mark.parametrize("delim", [",", ";", "\t", "|"])
def test_ki1_csv_dialect_is_sniffed(delim):
    text = delim.join(["hostname", "ip", "site"]) + "\n" + delim.join(["web-01", "192.0.2.1", "DC1"]) + "\n"
    r = ingest(text.encode(), "inv.csv", ocr=NO_OCR)
    assert r["meta"]["delimiter"] == delim and values(blocks(r, "table")[0]) == [["web-01", "192.0.2.1", "DC1"]]


@pytest.mark.parametrize("enc,expect,guessed", [("utf-8-sig", "utf-8-sig", False), ("utf-16", "utf-16", False),
                                                ("cp1252", "cp1252", False)])
def test_ki1_csv_encoding_is_detected(enc, expect, guessed):
    text = "name,site\nZürich gateway,DC1\nCafé “api”,DC2\n"
    r = ingest(text.encode(enc), "e.csv", ocr=NO_OCR)
    assert r["meta"]["encoding"] == expect
    assert values(blocks(r, "table")[0])[0][0] == "Zürich gateway"
    assert any(f["kind"] == "encoding_guess" for f in r["flags"]) is guessed


def test_ki1_csv_latin1_last_resort_is_flagged_and_formula_like_values_kept_as_text():
    data = "name,note\nx,=1+1\n".encode() + b"y,\x81\x8d\x8f\n"  # bytes undefined in cp1252
    r = ingest(data, "f.csv", ocr=NO_OCR)
    assert r["meta"]["encoding"] == "latin-1"
    kinds = {f["kind"] for f in r["flags"]}
    assert {"encoding_guess", "formula_like_values"} <= kinds
    cellx = blocks(r, "table")[0]["content"]["rows"][0]["cells"][1]
    assert cellx["value"] == "=1+1" and cellx["formula_like"] is True


def arch_docx(image=None):
    body = [("title", "Payments platform architecture (synthetic)"), ("h1", "1 Overview"),
            ("p", "The gateway gw-01 depends on api-01."), ("p", ""), ("h2", "1.1 Flows"),
            ("table", [["#", "From", "To", "Port"], ["1", "gw-01", "api-01", "8443/tcp"],
                       ["2", "api-01", "db-01", ""], ["", "api-02", "", ""]],
             {"vmerge": {(3, 3): "restart", (4, 3): "cont"}}),
            ("h1", "2 Resilience"), ("ins", "api-01 and api-02 run active/active."), ("del", "removed sentence"),
            ("table", [["Zone", "Mode"], ["Primary and standby", None]], {"span": {(2, 1): 2}}),
            ("h1", "3 Open points")]
    if image is not None:
        body.insert(6, ("image", image))
    return make_docx(body)


def test_ki1_docx_headings_sections_paragraphs_tables_and_tracked_changes():
    r = ingest(arch_docx(), "arch.docx", ocr=NO_OCR)
    assert r["meta"]["title"] == "Payments platform architecture (synthetic)"
    texts = {b["locator"]["section"]: b["content"]["text"] for b in blocks(r, "text")}
    assert texts == {"1 Overview": "The gateway gw-01 depends on api-01.",
                     "2 Resilience": "api-01 and api-02 run active/active."}   # deleted text is not read
    t1, t2 = blocks(r, "table")
    assert t1["locator"] == {"section": "1 Overview > 1.1 Flows", "table": 1}
    assert values(t1) == [["1", "gw-01", "api-01", "8443/tcp"], ["2", "api-01", "db-01", None],
                          [None, "api-02", "db-01", None]]           # vMerge takes the value from above
    assert t1["content"]["rows"][2]["cells"][2]["merged_from"] == "C3"
    assert values(t2) == [["Primary and standby", "Primary and standby"]]  # gridSpan repeats
    kinds = {f["kind"] for f in r["flags"]}
    assert {"tracked_changes", "merged_cells"} <= kinds
    sec = {i["locator"]["section"]: i for i in r["reconciliation"]["items"] if i["unit"] == "section"}
    assert sec["3 Open points"]["reason_code"] == "EMPTY"
    assert sec["1 Overview > 1.1 Flows"]["status"] == "accepted"   # a table counts as content
    assert_balanced(r)
    assert_provenance(r)


def test_ki1_docx_embedded_image_without_ocr_is_image_not_read():
    r = ingest(arch_docx(text_png(["WEB GATEWAY"])), "arch.docx", ocr=NO_OCR)
    img = blocks(r, "image")[0]
    assert img["content"]["ocr"]["status"] == "unavailable" and img["locator"]["part"] == "word/media/image1.png"
    item = next(i for i in r["reconciliation"]["items"] if i["unit"] == "image")
    assert item["status"] == "unresolved" and item["reason_code"] == "IMAGE_NOT_READ"
    assert "OCR unavailable" in item["reason"]
    assert not [b for b in r["blocks"] if b["method"] == "OCR"]


def arch_pdf():
    p1 = [("text", 72, 720, "Integration overview", 14),
          ("text", 72, 690, "The gateway gw-01 depends on api-01 over port 8443.", 10)]
    y = 650
    for row in (("Source", "Target", "Port"), ("gw-01", "api-01", "8443/tcp"), ("api-01", "db-01", "1521/tcp"),
                ("api-02", "db-01", "1521/tcp")):
        for xx, v in zip((72, 220, 380), row):
            p1.append(("text", xx, y, v, 10))
        y -= 16
    p1.append(("text", 72, 560, "db-01 fails over to db-02 (active/standby).", 10))
    w, h, px = bitmap(["WEB GATEWAY", "ORACLE"])
    return make_pdf([p1, [("image", w, h, px, 0, 0, 612, int(612 * h / w))], []])


@needs_pypdf
def test_ki1_pdf_text_per_page_and_a_simple_table_inferred_from_layout():
    r = ingest(arch_pdf(), "arch.pdf", ocr=NO_OCR)
    assert r["status"] == "EXTRACTED" and r["meta"]["pages"] == 3 and r["meta"]["pdf_backend"].startswith("pypdf")
    t = blocks(r, "table")[0]
    assert t["locator"] == {"page": 1, "table": 1} and headers(t) == ["Source", "Target", "Port"]
    assert values(t) == [["gw-01", "api-01", "8443/tcp"], ["api-01", "db-01", "1521/tcp"],
                         ["api-02", "db-01", "1521/tcp"]]
    assert t["confidence"] == "LOW" and t["evidence"] == "INFERRED"          # contract §7.1
    assert any(f["reason_code"] == "LAYOUT_NOT_PRESERVED" for f in r["flags"])
    txt = blocks(r, "text")[0]
    assert txt["locator"] == {"page": 1}
    assert txt["content"]["text"].splitlines() == ["Integration overview",
                                                   "The gateway gw-01 depends on api-01 over port 8443.",
                                                   "db-01 fails over to db-02 (active/standby)."]
    assert_balanced(r)
    assert_provenance(r)


@needs_pypdf
def test_ki1_pdf_scanned_page_is_flagged_and_unresolved_without_ocr_blank_page_skipped():
    r = ingest(arch_pdf(), "arch.pdf", ocr=NO_OCR)
    assert any(f["kind"] == "scanned_page" and f["locator"] == {"page": 2} for f in r["flags"])
    pages = {i["locator"]["page"]: i for i in r["reconciliation"]["items"] if i["unit"] == "page"}
    assert pages[2]["status"] == "unresolved" and pages[2]["reason_code"] == "IMAGE_NOT_READ"
    assert pages[3]["status"] == "skipped" and pages[3]["reason_code"] == "EMPTY"


@needs_pypdf
def test_ki1_pdf_encrypted_is_rejected_with_a_reason_and_never_decrypted():
    r = ingest(make_pdf([[("text", 72, 700, "secret", 10)]], encrypt=True), "e.pdf", ocr=NO_OCR)
    assert r["status"] == "FAILED" and r["reason_code"] == "ENCRYPTED" and "not decrypted" in r["reason"]
    assert r["blocks"] == [] and r["reconciliation"]["counts"]["document"]["rejected"] == 1


@needs_pypdf
def test_ki1_pdf_uncompressed_content_stream_and_damaged_file():
    r = ingest(make_pdf([[("text", 72, 700, "plain stream", 10)]], compress=False), "p.pdf", ocr=NO_OCR)
    assert blocks(r, "text")[0]["content"]["text"] == "plain stream"
    bad = ingest(b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF", "b.pdf",
                 ocr=NO_OCR)
    assert bad["status"] in ("FAILED", "EXTRACTED")
    assert_balanced(bad)


def test_ki1_pdf_without_pypdf_is_unsupported_with_the_reason():
    r = ingest(make_pdf([[("text", 72, 700, "x", 10)]]), "a.pdf", ocr=NO_OCR, pdf=UnavailableBackend())
    assert r["status"] == "FAILED" and r["reason_code"] == "UNSUPPORTED_FORMAT"
    assert r["reason"].startswith("pypdf not installed")


def test_ki1_pdf_backend_degrades_when_pypdf_cannot_be_imported(monkeypatch):
    monkeypatch.setitem(sys.modules, "pypdf", None)  # import pypdf -> ImportError
    assert isinstance(pdf_backend(), UnavailableBackend)


def test_ki1_markdown_sections_and_pipe_tables_json_list_is_a_table():
    md = b"# Overview\n\nThe api-01 service runs on host-07.\n\n## Ports\n\n| From | To | Port |\n|---|---|---|\n" \
         b"| api-01 | db-01 | 1521 |\n\n## Empty\n"
    r = ingest(md, "notes.md", ocr=NO_OCR)
    assert blocks(r, "text")[0]["locator"] == {"section": "Overview"}
    assert values(blocks(r, "table")[0]) == [["api-01", "db-01", "1521"]]
    assert_balanced(r)
    j = json.dumps([{"hostname": "web-01", "ip": "192.0.2.1", "tags": ["a"]}, {"hostname": "web-02"}]).encode()
    r = ingest(j, "inv.json", ocr=NO_OCR)
    assert headers(blocks(r, "table")[0]) == ["hostname", "ip", "tags"]
    assert values(blocks(r, "table")[0]) == [["web-01", "192.0.2.1", '["a"]'], ["web-02", None, None]]


# ---- KI-1 OCR (Owner-approved local Tesseract) ---------------------------------------------------------

@needs_tesseract
def test_ki1_ocr_reads_an_uploaded_png_as_inferred_low_review_needed_labels_only():
    r = ingest(text_png(["WEB GATEWAY", "ORACLE"]), "diagram.png")
    img, txt = blocks(r, "image")[0], blocks(r, "text")[0]
    assert img["method"] == "OCR" and img["content"]["structure"] == "DIAGRAM_EDGES_NOT_READ"
    labels = [c["text"] for c in img["content"]["candidate_labels"]]
    assert labels == ["WEB GATEWAY", "ORACLE"]
    assert all(c["evidence_class"] == "INFERRED" and c["status"] == "PENDING_REVIEW"
               for c in img["content"]["candidate_labels"])
    assert txt["method"] == "OCR" and txt["review_needed"] and txt["confidence"] == "LOW"
    assert txt["evidence"] == "INFERRED" and "Review" in txt["content"]["caveat"]
    assert any(f["reason_code"] == "DIAGRAM_EDGES_NOT_READ" for f in r["flags"])
    assert "connections" in " ".join(r["run_notes"]).lower()
    assert img["content"]["ocr"]["engine"].startswith("tesseract")


@needs_tesseract
@needs_pypdf
def test_ki1_ocr_reads_a_scanned_pdf_page_and_a_docx_image():
    r = ingest(arch_pdf(), "arch.pdf")
    pages = {i["locator"]["page"]: i for i in r["reconciliation"]["items"] if i["unit"] == "page"}
    assert pages[2]["status"] == "accepted"
    ocr_text = next(b for b in blocks(r, "text") if b["method"] == "OCR")
    assert ocr_text["locator"] == {"page": 2, "image": 1} and "GATEWAY" in ocr_text["content"]["text"]
    d = ingest(arch_docx(text_png(["WEB GATEWAY"])), "arch.docx")
    assert [b["content"]["text"] for b in blocks(d, "text") if b["method"] == "OCR"] == ["WEB GATEWAY"]


@needs_tesseract
def test_ki1_ocr_is_deterministic():
    data = text_png(["WEB GATEWAY", "ORACLE"])
    a, b = ingest(data, "a.png"), ingest(data, "b.png")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_ki1_ocr_missing_binary_degrades_to_image_not_read():
    r = ingest(text_png(["WEB"]), "x.png", ocr=Ocr(binary="cmon-no-such-tesseract"))
    assert r["status"] == "EXTRACTED"
    item = next(i for i in r["reconciliation"]["items"] if i["unit"] == "image")
    assert item["status"] == "unresolved" and item["reason"] == "image not read (OCR unavailable)"


def _fake_tesseract(tmp_path, body):
    p = tmp_path / "fake-tesseract"
    p.write_text("#!/bin/sh\n" + body)
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p)


def test_ki1_ocr_timeout_is_enforced(tmp_path):
    ocr = Ocr(binary=_fake_tesseract(tmp_path, 'case "$1" in --version) echo "tesseract 0.0";; *) sleep 5;; esac\n'),
              timeout=0.5)
    r = ingest(text_png(["WEB"]), "x.png", ocr=ocr)
    item = next(i for i in r["reconciliation"]["items"] if i["unit"] == "image")
    assert item["reason_code"] == "IMAGE_NOT_READ" and "timed out" in item["reason"]


def test_ki1_ocr_runs_with_fixed_arguments_in_a_private_temporary_directory(tmp_path):
    log = tmp_path / "calls.txt"
    script = (f'echo "$@|$PWD|$TMPDIR|$(env | wc -l)" >> {log}\n'
              'case "$1" in --version) echo "tesseract 0.0";; *) cat >/dev/null; '
              'printf "level\\tpage_num\\tblock_num\\tpar_num\\tline_num\\tword_num\\tleft\\ttop\\twidth\\theight'
              '\\tconf\\ttext\\n5\\t1\\t1\\t1\\t1\\t1\\t0\\t0\\t1\\t1\\t95.0\\tLABEL\\n";; esac\n')
    ocr = Ocr(binary=_fake_tesseract(tmp_path, script))
    r = ingest(text_png(["WEB"]), "x.png", ocr=ocr)
    assert blocks(r, "text")[0]["content"]["text"] == "LABEL"
    call = [ln for ln in log.read_text().splitlines() if not ln.startswith("--version")][0]
    args, cwd, tmpdir, nenv = call.split("|")
    assert args == "stdin stdout -l eng --psm 3 tsv"            # fixed list; the image goes on stdin
    assert cwd == tmpdir and os.path.basename(cwd).startswith("cmon-ocr-") and not os.path.exists(cwd)
    assert int(nenv) <= 6                                       # minimal environment


def test_ki1_ocr_limits_images_per_file():
    img = text_png(["WEB"])
    d = make_docx([("p", "x")] + [("image", img)] * 3)
    r = ingest(d, "many.docx", ocr=NO_OCR, limits=Limits(max_images=2))
    reasons = [i["reason"] for i in r["reconciliation"]["items"] if i["unit"] == "image"]
    assert len(reasons) == 3 and "2-image limit" in reasons[2]


# ---- KI-2 common output and provenance -----------------------------------------------------------------

def test_ki2_extracted_blocks_follow_the_contract_shape():
    r = ingest(inventory_xlsx(), "inventory.xlsx", ocr=NO_OCR)
    assert r["schema"] == "cmon.kb.extract/1"
    assert r["document"]["document_id"] == "D-" + r["document"]["sha256"][:16]
    for b in r["blocks"]:
        assert set(b) >= {"block_id", "document_id", "kind", "locator", "content", "method", "confidence"}
        assert b["kind"] in ("table", "text", "image", "unsupported")
    cellx = blocks(r, "table")[0]["content"]["rows"][0]["cells"][0]
    assert cellx["locator"] == {"sheet": "Servers", "table": 1, "row": 3, "col": 1} and cellx["ref"] == "A3"


def test_ki2_rows_as_dicts_feed_the_intake_mapping_shape():
    from cmon import intake
    r = ingest(b"hostname,ip\nweb-01,192.0.2.1\n", "a.csv", ocr=NO_OCR)
    assert rows_as_dicts(blocks(r, "table")[0]) == intake.read_rows("hostname,ip\nweb-01,192.0.2.1\n", "csv")


# ---- KI-3 validation and safety ------------------------------------------------------------------------

@pytest.mark.parametrize("name,data,mime,code", [
    ("a.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 64, None, "UNSUPPORTED_FORMAT"),
    ("a.exe", b"MZ\x90\x00", None, "UNSUPPORTED_FORMAT"),
    ("a.rtf.docx", b"{\\rtf1 hello}", None, "UNSUPPORTED_FORMAT"),
    ("a.pdf", b"hello", None, "UNSUPPORTED_FORMAT"),
    ("a.png", b"GIF89a....", None, "UNSUPPORTED_FORMAT"),
    ("a.csv", b"a,b\n1,2\n", "application/pdf", "UNSUPPORTED_FORMAT"),
    ("a.csv", b"PK\x03\x04binary", None, "UNSUPPORTED_FORMAT"),
    ("a.docx", None, None, "UNSUPPORTED_FORMAT"),
    ("a.xlsx", b"PK\x03\x04junk", None, "CORRUPT"),
    ("a.csv", b"", None, "EMPTY"),
])
def test_ki3_unsupported_or_mismatched_files_are_rejected_with_a_reason(name, data, mime, code):
    if data is None:
        data = zip_bytes({"readme.txt": "not a document"})
    r = ingest(data, name, mime=mime, ocr=NO_OCR)
    assert r["status"] == "FAILED" and r["reason_code"] == code and r["reason"]
    assert r["reconciliation"]["items"][0]["reason_code"] == code


def test_ki3_size_limits_file_and_batch():
    big = b"a,b\n" + b"1,2\n" * 100
    r = ingest(big, "a.csv", ocr=NO_OCR, limits=Limits(max_file_bytes=100))
    assert r["reason_code"] == "TOO_LARGE"
    assert Limits().max_file_bytes == 20 * 1024 * 1024 and Limits().max_batch_files == 50
    with pytest.raises(IngestError) as e:
        ingest_batch([("a.csv", b"a\n1\n", None)] * 3, limits=Limits(max_batch_files=2), ocr=NO_OCR)
    assert e.value.code == "batch_too_large"
    with pytest.raises(IngestError):
        ingest_batch([("a.csv", big, None)] * 2, limits=Limits(max_batch_bytes=len(big)), ocr=NO_OCR)


def test_ki3_zip_bomb_guards_ratio_entries_and_actual_size():
    bomb = make_xlsx([{"name": "S", "rows": [["a"]]}], extra_parts={"xl/media/pad.bin": b"\x00" * (8 * 1024 * 1024)})
    r = ingest(bomb, "bomb.xlsx", ocr=NO_OCR)
    assert r["status"] == "FAILED" and r["reason_code"] == "ZIP_BOMB" and "ratio" in r["reason"]
    many = make_xlsx([{"name": "S", "rows": [["a"]]}], extra_parts={f"x/{i}.xml": "<a/>" for i in range(30)})
    assert ingest(many, "m.xlsx", ocr=NO_OCR, limits=Limits(max_zip_entries=20))["reason_code"] == "ZIP_BOMB"
    # a member whose header under-declares its size is still stopped while reading
    big = make_xlsx([{"name": "S", "rows": [["a" * 5000]]}])
    r = ingest(big, "b.xlsx", ocr=NO_OCR, limits=Limits(max_entry_bytes=2000))
    assert r["reason_code"] == "ZIP_BOMB"


def test_ki3_zip_member_paths_cannot_leave_the_container():
    x = make_xlsx([{"name": "S", "rows": [["a"]]}], extra_parts={"../evil.xml": "<a/>"})
    assert ingest(x, "p.xlsx", ocr=NO_OCR)["reason_code"] == "UNSAFE_PATH"


@pytest.mark.parametrize("payload", [
    b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "xx">]><a>&x;</a>',
    b'<?xml version="1.0"?><!DOCTYPE a SYSTEM "http://example.invalid/a.dtd"><a/>',
    b'<!DOCTYPE lol [<!ENTITY a "a"><!ENTITY b "&a;&a;">]><r>&b;</r>',
    '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>'.encode("utf-16"),
])
def test_ki3_xml_with_a_dtd_or_entities_is_refused(payload):
    with pytest.raises(IngestError) as e:
        parse_xml(payload)
    assert e.value.code == "xml_entities"


def test_ki3_xml_entity_in_a_docx_rejects_the_file():
    d = make_docx([("p", "x")], extra_parts={
        "word/document.xml": '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY e SYSTEM "file:///etc/hostname">]>'
                             '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                             '<w:body><w:p><w:r><w:t>&e;</w:t></w:r></w:p></w:body></w:document>'})
    r = ingest(d, "x.docx", ocr=NO_OCR)
    assert r["status"] == "FAILED" and r["reason_code"] == "XML_ENTITIES"


def test_ki3_image_pixel_bomb_is_refused_before_ocr():
    head = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + (100_000).to_bytes(4, "big") * 2 + b"\x08\x00\x00\x00\x00"
    r = ingest(head + b"\x00" * 16, "huge.png", ocr=NO_OCR)
    assert r["reason_code"] == "TOO_LARGE"


def test_ki3_content_is_data_never_evaluated(monkeypatch):
    import builtins
    calls = []
    monkeypatch.setattr(builtins, "eval", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(builtins, "exec", lambda *a, **k: calls.append(a))
    payload = "__import__('os').system('echo pwned')"
    ingest(f"name,cmd\nx,{payload}\n".encode(), "e.csv", ocr=NO_OCR)
    ingest(json.dumps([{"cmd": payload}]).encode(), "e.json", ocr=NO_OCR)
    r = ingest(make_xlsx([{"name": "S", "rows": [["cmd", "v"], [payload, ("=SUM(1,2)", 3)]]}]), "e.xlsx",
               ocr=NO_OCR)
    assert calls == [] and values(blocks(r, "table")[0]) == [[payload, 3]]


def test_ki3_logs_carry_no_names_or_content(caplog):
    secret_name, secret_value = "confidential-plan.xlsx", "zz-secret-host-99"
    with caplog.at_level(logging.DEBUG):
        ingest(make_xlsx([{"name": "S", "rows": [["hostname", "ip"], [secret_value, "192.0.2.9"]]}]),
               secret_name, ocr=NO_OCR)
        ingest(b"PK\x03\x04" + secret_value.encode(), secret_name, ocr=NO_OCR)
    text = " ".join(r.getMessage() for r in caplog.records)
    assert caplog.records and secret_name not in text and secret_value not in text and "192.0.2.9" not in text


# ---- KI-4 reconciliation --------------------------------------------------------------------------------

def test_ki4_reconciliation_balances_for_every_format():
    docs = [(inventory_xlsx(), "a.xlsx"), (arch_docx(text_png(["WEB"])), "b.docx"),
            (b"a;b\n1;2\n\n;;\n3;4\n", "c.csv"), (b"# T\n\npara\n", "d.md"), (text_png(["WEB"]), "e.png")]
    if HAS_PYPDF:
        docs.append((arch_pdf(), "f.pdf"))
    for data, name in docs:
        r = ingest(data, name, ocr=NO_OCR)
        assert r["status"] == "EXTRACTED", name
        assert_balanced(r)
        assert r["reconciliation"]["counts"]["document"] == {"read": 1, "accepted": 1, "rejected": 0, "skipped": 0,
                                                             "unresolved": 0}


def test_ki4_every_row_is_counted_nothing_silently_dropped():
    rows = [["Title line"], ["hostname", "ip"]] + [[f"h-{i:02d}", f"192.0.2.{i}"] for i in range(1, 6)] + [[None, None]]
    r = ingest(make_xlsx([{"name": "S", "rows": rows}]), "r.xlsx", ocr=NO_OCR, limits=Limits(max_rows=3))
    c = r["reconciliation"]["counts"]["row"]
    assert c == {"read": 8, "accepted": 4, "rejected": 0, "skipped": 4, "unresolved": 0}  # header + 3 rows
    codes = sorted(i["reason_code"] for i in r["reconciliation"]["items"] if i["unit"] == "row")
    assert codes == ["ABOVE_HEADER", "EMPTY", "OVER_LIMIT", "OVER_LIMIT"]  # the last row is present but empty
    assert len(blocks(r, "table")[0]["content"]["rows"]) == 3


# ---- KI-5 change detection --------------------------------------------------------------------------------

def test_ki5_same_bytes_are_not_reparsed_under_another_name(monkeypatch):
    cache = ExtractionCache()
    data = inventory_xlsx()
    first = ingest(data, "inventory.xlsx", ocr=NO_OCR, cache=cache)
    import cmon.kb.ingest as pkg
    monkeypatch.setattr(pkg, "_read", lambda *a, **k: pytest.fail("re-parsed an unchanged file"))
    again = ingest(data, "inventory (copy).xlsx", ocr=NO_OCR, cache=cache)
    assert first["reparsed"] and not again["reparsed"] and cache.hits == 1
    assert {k: v for k, v in again.items() if k != "reparsed"} == {k: v for k, v in first.items() if k != "reparsed"}


def test_ki5_changed_bytes_are_reparsed():
    cache = ExtractionCache()
    a = ingest(b"hostname\nweb-01\n", "a.csv", ocr=NO_OCR, cache=cache)
    b = ingest(b"hostname\nweb-02\n", "a.csv", ocr=NO_OCR, cache=cache)
    assert b["reparsed"] and a["document"]["document_id"] != b["document"]["document_id"]


def test_ki5_upload_registry_detects_reuploads_and_changes():
    reg = UploadRegistry()
    e1 = reg.record("Inventory.xlsx", "a" * 64, uploader="editor-1", at="2026-12-25T10:00:00Z")
    e2 = reg.record("inventory-copy.xlsx", "a" * 64)
    e3 = reg.record("inventory.xlsx", "b" * 64)
    assert not e1["re_upload"] and not e1["changed"]
    assert e2["re_upload"] and e2["previous_names"] == ["Inventory.xlsx"] and e2["document_id"] == e1["document_id"]
    assert e3["changed"] and not e3["re_upload"] and e3["supersedes"] == e1["document_id"]


# ---- KI-6 classification and mapping suggestion -------------------------------------------------------------

def _cols(sugg):
    return {c["header"]: c["field"] for c in sugg["columns"]}


@pytest.mark.parametrize("order", [("Host name", "IP Address", "Environment", "Site"),
                                   ("Site", "Environment", "Host name", "IP Address"),
                                   ("IP Address", "Site", "Host name", "Environment")])
def test_ki6_inventory_mapping_is_the_same_whatever_the_column_order(order):
    r = ingest(inventory_xlsx(order), "inventory.xlsx", ocr=NO_OCR)
    s = next(t for t in r["suggestion"]["tables"] if t["locator"]["sheet"] == "Servers")
    assert s["document_class"] == "inventory"
    assert {k: v for k, v in _cols(s).items()} == {"Host name": "hostname", "IP Address": "ip_address",
                                                   "Environment": "environment", "Site": "site",
                                                   "Commissioned": None}
    ip = next(c for c in s["columns"] if c["field"] == "ip_address")
    assert ip["confidence"] == "HIGH" and any("IPv4" in b for b in ip["basis"])
    assert r["suggestion"]["document_class"] == "mixed"   # inventory + dependency list + teams in one workbook


def test_ki6_dependency_list_and_ambiguous_source_header():
    r = ingest(b"Source,Target,Port,Protocol\nweb-01,db-01,1521,tcp\napi-01,mq-01,5672,amqp\n", "d.csv", ocr=NO_OCR)
    s = r["suggestion"]["tables"][0]
    assert s["document_class"] == "dependency_list" and _cols(s) == {"Source": "source", "Target": "target",
                                                                      "Port": "port", "Protocol": "protocol"}
    src = next(c for c in s["columns"] if c["header"] == "Source")
    assert any("ambiguous header" in b for b in src["basis"])


def test_ki6_monitoring_dictionary_and_application_dictionary():
    mon = ingest(b"Tool;Alert Name;Severity;CMON Severity;Unit\nToolA;cpu high;High;MAJOR;%\n"
                 b"ToolB;disk full;CRITICAL;CRITICAL;%\n", "m.csv", ocr=NO_OCR)
    assert mon["suggestion"]["document_class"] == "monitoring_dictionary"
    assert _cols(mon["suggestion"]["tables"][0])["Unit"] == "metric_unit"
    app = ingest(b"application_id,application name,country,criticality,customer facing,owner team\n"
                 b"APP-01,Payments,XA,TIER1,Y,Team A\nAPP-02,Payments,XB,TIER2,N,Team B\n", "a.csv", ocr=NO_OCR)
    s = app["suggestion"]["tables"][0]
    assert s["document_class"] == "application_dictionary"
    assert _cols(s) == {"application_id": "application_id", "application name": "application_name",
                        "country": "country", "criticality": "criticality", "customer facing": "customer_facing",
                        "owner team": "owner_team"}
    assert s["header_signature"] and s["automatic"] is False


def test_ki6_versions_eol_and_personal_data_are_not_extracted():
    r = ingest(b"hostname,os version,end of life,contact\nweb-01,9.1,2027-01-01,someone@example.invalid\n", "v.csv",
               ocr=NO_OCR)
    cols = {c["header"]: c for c in r["suggestion"]["tables"][0]["columns"]}
    assert cols["os version"]["field"] == "version" and "P-6" in cols["os version"]["not_extracted"]
    assert cols["end of life"]["field"] == "version"
    assert cols["contact"]["field"] == "personal" and "P-6" in cols["contact"]["not_extracted"]


def test_ki6_unknown_headers_need_review_and_architecture_text_is_recognised():
    r = ingest(b"foo,bar\n1,2\n", "u.csv", ocr=NO_OCR)
    assert r["suggestion"]["document_class"] == "unknown"
    cols = r["suggestion"]["tables"][0]["columns"]
    assert all(c["needs_review"] and c["confidence"] == "LOW" for c in cols)   # values alone: LOW, review
    d = ingest(arch_docx(), "arch.docx", ocr=NO_OCR)
    assert d["suggestion"]["document_class"] == "architecture"
    assert any("depends on" in b for b in d["suggestion"]["class_basis"])


def test_ki6_no_scenario_names_in_the_vocabulary():
    src = open(os.path.join(os.path.dirname(__file__), "..", "src", "cmon", "kb", "ingest", "classify.py"),
               encoding="utf-8").read().lower()
    assert "mobile banking" not in src and "mbk" not in src


# ---- KI-7 determinism ---------------------------------------------------------------------------------------

def test_ki7_same_bytes_same_extraction_and_batch_order_does_not_matter():
    files = [("a.xlsx", inventory_xlsx(), None), ("b.docx", arch_docx(), None), ("c.csv", b"h,i\n1,2\n", None)]
    one = ingest_batch(files, ocr=NO_OCR)
    two = ingest_batch(list(reversed(files)), ocr=NO_OCR)
    assert json.dumps(one, sort_keys=True) == json.dumps(two, sort_keys=True)
    assert [r["document"]["sha256"] for r in one] == sorted(r["document"]["sha256"] for r in one)


def test_ki7_core_import_does_not_need_the_optional_extra():
    import subprocess
    code = ("import sys; sys.modules['pypdf'] = None; import cmon.kb.ingest as i; "
            "print(i.pdf_backend().name)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                         env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)})
    assert out.returncode == 0 and out.stdout.strip() == "none", out.stderr


def test_ki7_existing_kb_module_still_imports_as_a_package():
    from cmon.kb import build_enrichment, kb_view  # noqa: F401 - kb.py moved to kb/__init__.py unchanged


# ---- QA rulings: OCR identifiers are candidates only; byte-identical re-upload is "already uploaded" -------

def test_qa_ocr_identifier_is_a_candidate_only_and_flagged_for_review():
    from cmon.kb.ingest.ocr import candidate
    c = candidate("api0l connects to db-0O1", 71.0)       # typical OCR misreads of api01 / db-01
    assert c["method"] == "OCR" and c["evidence_class"] == "INFERRED" and c["review_needed"]
    assert c["identifier_tokens"] == ["api0l", "db-0O1"]
    assert c["may_create_entity"] is False and c["may_merge"] is False and c["may_raise_question"] is False


def test_qa_ocr_identifier_flag_raised_on_an_image(tmp_path):
    script = ('case "$1" in --version) echo "tesseract 0.0";; *) cat >/dev/null; '
              'printf "level\\tpage_num\\tblock_num\\tpar_num\\tline_num\\tword_num\\tleft\\ttop\\twidth\\theight'
              '\\tconf\\ttext\\n5\\t1\\t1\\t1\\t1\\t1\\t0\\t0\\t1\\t1\\t60.0\\tapi0l\\n";; esac\n')
    r = ingest(text_png(["WEB"]), "x.png", ocr=Ocr(binary=_fake_tesseract(tmp_path, script)))
    assert any(f["reason_code"] == "OCR_IDENTIFIER_REVIEW" for f in r["flags"])
    lab = blocks(r, "image")[0]["content"]["candidate_labels"][0]
    assert lab["identifier_tokens"] == ["api0l"] and lab["may_create_entity"] is False


def test_qa_byte_identical_reupload_is_already_uploaded_and_not_extracted(monkeypatch):
    reg = UploadRegistry()
    data = inventory_xlsx()
    first = ingest(data, "inventory.xlsx", ocr=NO_OCR, registry=reg, uploader="editor-1")
    import cmon.kb.ingest as pkg
    monkeypatch.setattr(pkg, "_read", lambda *a, **k: pytest.fail("re-extracted a byte-identical upload"))
    again = ingest(data, "inventory-renamed.xlsx", ocr=NO_OCR, registry=reg, uploader="editor-2")
    assert first["status"] == "EXTRACTED" and not first["upload"]["re_upload"]
    assert again["status"] == "ALREADY_UPLOADED" and again["reparsed"] is False
    assert again["document"]["document_id"] == first["document"]["document_id"]
    assert again["upload"]["previous_names"] == ["inventory.xlsx"]


# ---- kb-omar2: shared-CI, environment, site and active/standby columns ------------------------------------

SHARED_CSV = ("Hostname,IP Address,Environment (PROD/DR),Site/DC,HA Role,Owning Country,Shared By\n"
              "hub-01,192.0.2.5,PROD,XA-DC1,Active,XA,XA;XB\nhub-02,192.0.2.6,DR,XA-DC2,Standby,XA,XA;XB\n")


def _suggest(text):
    return ingest(text.encode(), "t.csv", ocr=NO_OCR)["suggestion"]["tables"][0]


def test_k2_shared_ci_columns_are_suggested_with_a_basis():
    s = _suggest(SHARED_CSV)
    cols = {c["header"]: c for c in s["columns"]}
    assert {h: (c["field"], c["confidence"]) for h, c in cols.items()} == {
        "Hostname": ("hostname", "HIGH"), "IP Address": ("ip_address", "HIGH"),
        "Environment (PROD/DR)": ("environment", "HIGH"), "Site/DC": ("site", "HIGH"),
        "HA Role": ("ha_role", "HIGH"), "Owning Country": ("owning_country", "HIGH"),
        "Shared By": ("shared_by", "HIGH")}
    assert any("country code" in b for b in cols["Owning Country"]["basis"])
    assert any("list of two-letter country codes" in b for b in cols["Shared By"]["basis"])
    assert s["document_class"] == "inventory"       # shared-CI columns never sway the document class


@pytest.mark.parametrize("header,field", [
    ("Owner Country", "owning_country"), ("Home Country", "owning_country"), ("owning_country", "owning_country"),
    ("Used By", "shared_by"), ("Consumers", "shared_by"), ("Consuming Countries", "shared_by"),
    ("Shared With", "shared_by"), ("Env", "environment"), ("Environment Type", "environment"),
    ("PROD/DR", "environment"), ("Data Centre", "site"), ("Site / DC", "site"), ("DC Name", "site"),
    ("Datacentre", "site"), ("Role (Active/Standby)", "ha_role"), ("Active/Standby", "ha_role"),
    ("Node Role", "ha_role"), ("Primary/Secondary", "ha_role"),
])
def test_k2_header_synonyms(header, field):
    values = {"owning_country": "XB", "shared_by": "XA, XB", "environment": "DR", "site": "DC2",
              "ha_role": "standby"}[field]
    s = _suggest(f'Hostname,"{header}"\nweb-01,"{values}"\n')
    col = next(c for c in s["columns"] if c["header"] == header)
    assert col["field"] == field and col["confidence"] in ("HIGH", "MEDIUM"), col


def test_k2_values_decide_between_ci_type_and_ha_role_for_a_role_header():
    assert _cols(_suggest("Hostname,Role\nweb-01,standby\nweb-02,active\n"))["Role"] == "ha_role"
    assert _cols(_suggest("Hostname,Role\nweb-01,database\nweb-02,web server\n"))["Role"] == "ci_type"


def test_k2_values_alone_stay_low_and_needs_review():
    s = _suggest("Hostname,Col B,Col C\nweb-01,XA;XB,DC1\nweb-02,XA;XC,DC2\n")
    cols = {c["header"]: c for c in s["columns"]}
    assert cols["Col B"]["field"] == "shared_by" and cols["Col B"]["confidence"] == "LOW"
    assert cols["Col B"]["needs_review"] and cols["Col C"]["confidence"] == "LOW"


def test_k2_application_serves_countries_stays_an_application_attribute():
    s = _suggest("application_id,serves_countries\nAPP-01,XA;XB\n")
    assert _cols(s)["serves_countries"] == "serves_countries"


def test_k2_header_signature_is_unchanged_by_the_match_forms():
    from cmon.kb.ingest.classify import header_signature, match_forms
    assert match_forms("Environment (PROD/DR)") == ["environment prod/dr", "environment prod dr", "environment"]
    assert header_signature(["Site/DC"]) != header_signature(["Site DC"])   # signature keeps "/" as written


def test_k2_pipeline_maps_the_new_fields_to_store_fields():
    from cmon.kb.model.pipeline import propose_mapping
    r = ingest(SHARED_CSV.encode(), "shared.csv", ocr=NO_OCR)
    m = propose_mapping(r["suggestion"]["tables"][0], blocks(r, "table")[0])["mapping"]
    assert m["entity_type"] == "ci"
    assert m["columns"] == {"Hostname": "id", "IP Address": "attr:ip_address",
                            "Environment (PROD/DR)": "attr:environment",
                            "Site/DC": "rel:located_in:location:datacenter", "HA Role": "attr:ha_role",
                            "Owning Country": "owning_country", "Shared By": "shared_by"}


def test_k2_text_classification_uses_the_kb_text_rules():
    from cmon.kb.ingest.classify import text_cues
    from cmon.kb.model.sentences import statements
    text = "The gateway gw-01 depends on api-01. api-01 does not call db-09."
    n, phrases = text_cues(text)
    assert n == len(statements(text)[0]) == 1 and phrases == ["depends on"]
    d = ingest(arch_docx(), "arch.docx", ocr=NO_OCR)
    assert d["suggestion"]["document_class"] == "architecture"
    plain = ingest(b"# Notes\n\nThe team meets on Mondays.\n", "n.md", ocr=NO_OCR)
    assert plain["suggestion"]["document_class"] == "unknown"
