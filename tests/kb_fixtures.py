"""Synthetic document builders for the KB ingestion tests (standard library only; generic names only)."""

from __future__ import annotations

import datetime as dt
import io
import struct
import zipfile
import zlib
from xml.sax.saxutils import escape

CT = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def col(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def zip_bytes(parts: dict[str, bytes | str], compression: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression) as z:
        for name, data in parts.items():
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data, compress_type=compression)
    return buf.getvalue()


def make_xlsx(sheets: list[dict], *, date1904: bool = False, extra_parts: dict | None = None) -> bytes:
    """sheets: [{name, rows: [[value...]] or {(row, col): value}, merges: [..], state, start_row}].
    Values: str (shared), ("inline", s), int/float, bool, date/datetime (date style), ("=F", cached)
    for a formula, None (no cell)."""
    shared: list[str] = []

    def sidx(s: str) -> int:
        if s not in shared:
            shared.append(s)
        return shared.index(s)
    epoch = dt.datetime(1904, 1, 1) if date1904 else dt.datetime(1899, 12, 30)
    parts: dict[str, bytes | str] = {}
    wb_sheets, rels = [], []
    for i, sh in enumerate(sheets, 1):
        rows = sh["rows"]
        cells = rows if isinstance(rows, dict) else {(r + sh.get("start_row", 1), c + 1): v
                                                     for r, row in enumerate(rows) for c, v in enumerate(row)}
        by_row: dict[int, list] = {}
        for (r, c), v in sorted(cells.items()):
            by_row.setdefault(r, []).append((c, v))
        xml_rows = []
        for r in sorted(by_row):
            cs = []
            for c, v in by_row[r]:
                ref = f"{col(c)}{r}"
                if v is None:
                    continue
                if isinstance(v, tuple) and v[0] == "inline":
                    cs.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(v[1])}</t></is></c>')
                elif isinstance(v, tuple) and str(v[0]).startswith("="):
                    cached = v[1]
                    if isinstance(cached, str):
                        cs.append(f'<c r="{ref}" t="str"><f>{escape(v[0][1:])}</f><v>{escape(cached)}</v></c>')
                    else:
                        cs.append(f'<c r="{ref}"><f>{escape(v[0][1:])}</f><v>{cached}</v></c>')
                elif isinstance(v, bool):
                    cs.append(f'<c r="{ref}" t="b"><v>{int(v)}</v></c>')
                elif isinstance(v, (dt.date, dt.datetime)):
                    d = v if isinstance(v, dt.datetime) else dt.datetime(v.year, v.month, v.day)
                    serial = (d - epoch).total_seconds() / 86400
                    serial = int(serial) if serial == int(serial) else serial
                    cs.append(f'<c r="{ref}" s="1"><v>{serial}</v></c>')
                elif isinstance(v, (int, float)):
                    cs.append(f'<c r="{ref}"><v>{v}</v></c>')
                else:
                    cs.append(f'<c r="{ref}" t="s"><v>{sidx(str(v))}</v></c>')
            xml_rows.append(f'<row r="{r}">{"".join(cs)}</row>')
        merges = "".join(f'<mergeCell ref="{m}"/>' for m in sh.get("merges", []))
        merges = f'<mergeCells count="{len(sh.get("merges", []))}">{merges}</mergeCells>' if merges else ""
        parts[f"xl/worksheets/sheet{i}.xml"] = (CT + f'<worksheet xmlns="{NS_MAIN}"><sheetData>{"".join(xml_rows)}'
                                                f'</sheetData>{merges}</worksheet>')
        state = f' state="{sh["state"]}"' if sh.get("state") else ""
        wb_sheets.append(f'<sheet name="{escape(sh["name"])}" sheetId="{i}"{state} r:id="rId{i}"/>')
        rels.append(f'<Relationship Id="rId{i}" Type="{NS_R}/worksheet" Target="worksheets/sheet{i}.xml"/>')
    n = len(sheets)
    rels.append(f'<Relationship Id="rId{n + 1}" Type="{NS_R}/sharedStrings" Target="sharedStrings.xml"/>')
    rels.append(f'<Relationship Id="rId{n + 2}" Type="{NS_R}/styles" Target="styles.xml"/>')
    pr = '<workbookPr date1904="1"/>' if date1904 else ""
    parts["xl/workbook.xml"] = (CT + f'<workbook xmlns="{NS_MAIN}" xmlns:r="{NS_R}">{pr}<sheets>{"".join(wb_sheets)}'
                                f'</sheets></workbook>')
    parts["xl/_rels/workbook.xml.rels"] = (CT + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                                           f'relationships">{"".join(rels)}</Relationships>')
    parts["xl/sharedStrings.xml"] = (CT + f'<sst xmlns="{NS_MAIN}" count="{len(shared)}" uniqueCount="{len(shared)}">'
                                     + "".join(f"<si><t>{escape(s)}</t></si>" for s in shared) + "</sst>")
    parts["xl/styles.xml"] = (CT + f'<styleSheet xmlns="{NS_MAIN}"><cellXfs count="2"><xf numFmtId="0"/>'
                              '<xf numFmtId="14" applyNumberFormat="1"/></cellXfs></styleSheet>')
    parts["[Content_Types].xml"] = (CT + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                                    '<Default Extension="xml" ContentType="application/xml"/></Types>')
    parts.update(extra_parts or {})
    return zip_bytes(parts)


def make_docx(body: list[tuple], *, extra_parts: dict | None = None) -> bytes:
    """body items: ("title"|"h1"|"h2"|"h3", text), ("p", text), ("ins", text), ("del", text),
    ("image", png_bytes), ("chart",), ("table", rows, {"span": {(r, c): n}, "vmerge": {(r, c): "restart"|"cont"}})."""
    media: dict[str, bytes] = {}
    rels = []
    out = []

    def run(t: str) -> str:
        return f'<w:r><w:t xml:space="preserve">{escape(t)}</w:t></w:r>'

    def image(png: bytes) -> str:
        k = len(media) + 1
        media[f"word/media/image{k}.png"] = png
        rels.append(f'<Relationship Id="rIdImg{k}" Type="{NS_R}/image" Target="media/image{k}.png"/>')
        return ('<w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/'
                'wordprocessingDrawing"><a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                '<a:graphicData><pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
                f'<pic:blipFill><a:blip r:embed="rIdImg{k}"/></pic:blipFill></pic:pic></a:graphicData></a:graphic>'
                '</wp:inline></w:drawing></w:r>')
    styles = {"title": "Title", "h1": "Heading1", "h2": "Heading2", "h3": "Heading3"}
    for item in body:
        kind = item[0]
        if kind in styles:
            out.append(f'<w:p><w:pPr><w:pStyle w:val="{styles[kind]}"/></w:pPr>{run(item[1])}</w:p>')
        elif kind == "p":
            out.append(f"<w:p>{run(item[1])}</w:p>")
        elif kind == "ins":
            out.append(f'<w:p><w:ins w:id="1" w:author="Editor">{run(item[1])}</w:ins></w:p>')
        elif kind == "del":
            out.append(f'<w:p><w:del w:id="2" w:author="Editor"><w:r><w:delText>{escape(item[1])}</w:delText>'
                       '</w:r></w:del></w:p>')
        elif kind == "image":
            out.append(f"<w:p>{image(item[1])}</w:p>")
        elif kind == "chart":
            out.append('<w:p><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/'
                       '2006/wordprocessingDrawing"/></w:drawing></w:r></w:p>')
        elif kind == "table":
            rows, opts = item[1], (item[2] if len(item) > 2 else {})
            trs = []
            for r, row in enumerate(rows, 1):
                tcs = []
                for c, v in enumerate(row, 1):
                    pr = ""
                    if (r, c) in opts.get("span", {}):
                        pr += f'<w:gridSpan w:val="{opts["span"][(r, c)]}"/>'
                    if (r, c) in opts.get("vmerge", {}):
                        pr += ('<w:vMerge w:val="restart"/>' if opts["vmerge"][(r, c)] == "restart"
                               else "<w:vMerge/>")
                    tcs.append(f'<w:tc>{"<w:tcPr>" + pr + "</w:tcPr>" if pr else ""}<w:p>{run(v) if v else ""}'
                               '</w:p></w:tc>')
                trs.append(f'<w:tr>{"".join(tcs)}</w:tr>')
            out.append(f'<w:tbl>{"".join(trs)}</w:tbl>')
    styles_xml = (CT + f'<w:styles xmlns:w="{NS_W}">' + "".join(
        f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{nm}"/></w:style>'
        for sid, nm in (("Title", "Title"), ("Heading1", "heading 1"), ("Heading2", "heading 2"),
                        ("Heading3", "heading 3"))) + "</w:styles>")
    parts: dict[str, bytes | str] = {
        "[Content_Types].xml": CT + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                                    '<Default Extension="xml" ContentType="application/xml"/></Types>',
        "word/document.xml": CT + f'<w:document xmlns:w="{NS_W}" xmlns:r="{NS_R}"><w:body>{"".join(out)}'
                                  '<w:sectPr/></w:body></w:document>',
        "word/styles.xml": styles_xml,
        "word/_rels/document.xml.rels": CT + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                                             f'relationships">{"".join(rels)}</Relationships>',
        **media}
    parts.update(extra_parts or {})
    return zip_bytes(parts)


def make_pdf(pages: list[list[tuple]], *, encrypt: bool = False, compress: bool = True) -> bytes:
    """pages: lists of ("text", x, y, string, size) and ("image", w, h, gray_pixels_or_jpeg, x, y, dw, dh)."""
    objs: list[bytes] = []

    def add(b: bytes) -> int:
        objs.append(b)
        return len(objs)

    def stream(d: dict, data: bytes) -> int:
        head = " ".join(f"/{k} {v}" for k, v in d.items())
        return add(f"<< {head} /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream")
    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    page_ids = []
    pages_id_placeholder = len(objs) + 1
    add(b"")  # pages object, filled in later
    for pg in pages:
        ops, xobjs = [], {}
        for it in pg:
            if it[0] == "text":
                _, x, y, s, size = it
                s2 = s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                ops.append(f"BT /F1 {size} Tf {x} {y} Td ({s2}) Tj ET")
            elif it[0] == "image":
                _, w, h, px, x, y, dw, dh = it
                if px[:3] == b"\xff\xd8\xff":
                    iid = stream({"Type": "/XObject", "Subtype": "/Image", "Width": w, "Height": h,
                                  "ColorSpace": "/DeviceRGB", "BitsPerComponent": 8, "Filter": "/DCTDecode"}, px)
                else:
                    iid = stream({"Type": "/XObject", "Subtype": "/Image", "Width": w, "Height": h,
                                  "ColorSpace": "/DeviceGray", "BitsPerComponent": 8, "Filter": "/FlateDecode"},
                                 zlib.compress(px))
                nm = f"Im{len(xobjs) + 1}"
                xobjs[nm] = iid
                ops.append(f"q {dw} 0 0 {dh} {x} {y} cm /{nm} Do Q")
        content = "\n".join(ops).encode("cp1252")
        cid = stream({"Filter": "/FlateDecode"}, zlib.compress(content)) if compress else stream({}, content)
        xo = " ".join(f"/{k} {v} 0 R" for k, v in xobjs.items())
        page_ids.append(add(f"<< /Type /Page /Parent {pages_id_placeholder} 0 R /MediaBox [0 0 612 792] "
                            f"/Resources << /Font << /F1 {font} 0 R >> /XObject << {xo} >> >> "
                            f"/Contents {cid} 0 R >>".encode()))
    objs[pages_id_placeholder - 1] = (f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_ids)}] "
                                      f"/Count {len(page_ids)} >>").encode()
    cat = add(f"<< /Type /Catalog /Pages {pages_id_placeholder} 0 R >>".encode())
    enc = None
    if encrypt:
        enc = add(b"<< /Filter /Standard /V 1 /R 2 /O (0123456789abcdef0123456789abcdef) "
                  b"/U (0123456789abcdef0123456789abcdef) /P -44 >>")
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offs = []
    for i, b in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + b + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for o in offs:
        out += f"{o:010d} 00000 n \n".encode()
    trailer = f"/Size {len(objs) + 1} /Root {cat} 0 R"
    if enc:
        trailer += f" /Encrypt {enc} 0 R /ID [<00112233445566778899aabbccddeeff> <00112233445566778899aabbccddeeff>]"
    out += f"trailer\n<< {trailer} >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


# A 5x7 bitmap font for synthetic "scanned" images (letters, digits, hyphen, space).
GLYPHS = {
    "A": "01110100011000111111100011000110001", "B": "11110100011000111110100011000111110",
    "C": "01110100011000010000100001000101110", "D": "11110100011000110001100011000111110",
    "E": "11111100001000011110100001000011111", "F": "11111100001000011110100001000010000",
    "G": "01110100011000010111100011000101111", "H": "10001100011000111111100011000110001",
    "I": "01110001000010000100001000010001110", "K": "10001100101010011000101001001010001",
    "L": "10000100001000010000100001000011111", "M": "10001110111010110101100011000110001",
    "N": "10001110011010110011100011000110001", "O": "01110100011000110001100011000101110",
    "P": "11110100011000111110100001000010000", "R": "11110100011000111110101001001010001",
    "S": "01111100001000001110000010000111110", "T": "11111001000010000100001000010000100",
    "U": "10001100011000110001100011000101110", "V": "10001100011000110001100010101000100",
    "W": "10001100011000110101101011010101010", "Y": "10001100010101000100001000010000100",
    "0": "01110100011001110101110011000101110", "1": "00100011000010000100001000010001110",
    "2": "01110100010000100010001000100011111", "3": "11110000010000101110000010000111110",
    "4": "00010001100101010010111110001000010", "5": "11111100001111000001000011000101110",
    "6": "00110010001000011110100011000101110", "7": "11111000010001000100010000100001000",
    "8": "01110100011000101110100011000101110", "9": "01110100011000101111000010001001100",
    "X": "10001100010101000100010101000110001", "Z": "11111000010001000100010001000011111",
    "-": "00000000000000011111000000000000000", " ": "0" * 35,
}


def bitmap(lines: list[str], scale: int = 6) -> tuple[int, int, bytes]:
    """(width, height, 8-bit grey pixels) for the lines in the bitmap font, black on white."""
    w = max(len(s) for s in lines) * 6 * scale + 8 * scale
    h = len(lines) * 10 * scale + 8 * scale
    px = bytearray(b"\xff" * (w * h))
    for li, s in enumerate(lines):
        for ci, ch in enumerate(s):
            g = GLYPHS[ch]
            for k, bit in enumerate(g):
                if bit == "1":
                    gy, gx = divmod(k, 5)
                    for yy in range(scale):
                        row = 4 * scale + li * 10 * scale + gy * scale + yy
                        start = row * w + 4 * scale + ci * 6 * scale + gx * scale
                        px[start:start + scale] = b"\x00" * scale
    return w, h, bytes(px)


def png(w: int, h: int, px: bytes) -> bytes:
    raw = b"".join(b"\x00" + px[r * w:(r + 1) * w] for r in range(h))

    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def text_png(lines: list[str], scale: int = 6) -> bytes:
    return png(*bitmap(lines, scale))
