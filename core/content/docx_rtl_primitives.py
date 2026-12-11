"""
SerpTect — Reusable OOXML / Persian RTL Word (.docx) Primitives
Provides monochrome black styling, full OOXML RTL paragraph/table/numbering helpers,
clickable URL hyperlink encoding, and post-save OOXML archive RTL patching.
"""

from __future__ import annotations

import re
import shutil
import urllib.parse
import zipfile
from pathlib import Path
from typing import List, Optional

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

DEFAULT_FONT = "Vazirmatn"
BLACK_HEX = "000000"
TABLE_HEADER_BG = "F3F4F6"
TABLE_ALT_BG = "F9FAFB"


def _ensure_child(parent, tag_name: str, insert_first: bool = False):
    el = parent.find(qn(tag_name))
    if el is None:
        el = OxmlElement(tag_name)
        if insert_first:
            parent.insert(0, el)
        else:
            parent.append(el)
    return el


def _configure_rtl_document(doc: Document) -> None:
    """Applies strict Persian RTL properties at the section and style levels."""
    sec = doc.sections[0]
    sec.top_margin = Inches(0.8)
    sec.bottom_margin = Inches(0.8)
    sec.left_margin = Inches(0.85)
    sec.right_margin = Inches(0.85)

    sec_bidi = _ensure_child(sec._sectPr, "w:bidi")
    sec_bidi.set(qn("w:val"), "1")

    for style_name in ("Normal", "Heading 1", "Heading 2", "Heading 3", "List Bullet"):
        if style_name not in doc.styles:
            continue
        st = doc.styles[style_name]
        st.font.name = DEFAULT_FONT
        if style_name == "Normal":
            st.font.size = Pt(10.5)

        pPr = st.element.get_or_add_pPr()
        _ensure_child(pPr, "w:bidi").set(qn("w:val"), "1")
        _ensure_child(pPr, "w:jc").set(qn("w:val"), "right")

        rPr = st.element.get_or_add_rPr()
        rFonts = _ensure_child(rPr, "w:rFonts", insert_first=True)
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rFonts.set(qn(attr), DEFAULT_FONT)
        for theme_attr in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
            if qn(theme_attr) in rFonts.attrib:
                del rFonts.attrib[qn(theme_attr)]
        rFonts.set(qn("w:hint"), "cs")

        _ensure_child(rPr, "w:rtl").set(qn("w:val"), "1")
        lang = _ensure_child(rPr, "w:lang")
        lang.set(qn("w:val"), "en-US")
        lang.set(qn("w:bidi"), "fa-IR")


def _set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def _set_cell_margins(cell, top=95, bottom=95, left=130, right=130) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_table_rtl_and_borders(table, border_hex: str = "CBD5E1") -> None:
    """Sets OOXML schema-ordered <w:bidiVisual/>, full table width, and clean borders on tables."""
    tblPr = table._tbl.tblPr

    if tblPr.find(qn("w:bidiVisual")) is None:
        bidi_el = OxmlElement("w:bidiVisual")
        insert_idx = 0
        for idx, child in enumerate(list(tblPr)):
            if child.tag in (qn("w:tblStyle"), qn("w:tblpPr"), qn("w:tblOverlap")):
                insert_idx = idx + 1
        tblPr.insert(insert_idx, bidi_el)

    tbl_w = tblPr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        bidi_idx = list(tblPr).index(tblPr.find(qn("w:bidiVisual")))
        tblPr.insert(bidi_idx + 1, tbl_w)
    tbl_w.set(qn("w:w"), "5000")
    tbl_w.set(qn("w:type"), "pct")

    existing_borders = tblPr.find(qn("w:tblBorders"))
    if existing_borders is not None:
        tblPr.remove(existing_borders)
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{border_hex}"/>'
        "</w:tblBorders>"
    )
    tbl_look = tblPr.find(qn("w:tblLook"))
    if tbl_look is not None:
        tblPr.insert(list(tblPr).index(tbl_look), borders)
    else:
        tblPr.append(borders)


def _apply_rtl_paragraph(p, after_pt: float = 5.0, line_spacing: float = 1.45, rtl: bool = True) -> None:
    pPr = p._p.get_or_add_pPr()
    _ensure_child(pPr, "w:bidi").set(qn("w:val"), "1" if rtl else "0")
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if rtl else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_after = Pt(after_pt)
    if line_spacing:
        p.paragraph_format.line_spacing = line_spacing


def _fmt_run(
    run,
    size: float = 10.5,
    bold: bool = False,
    italic: bool = False,
    color_hex: Optional[str] = None,
    font_name: str = DEFAULT_FONT,
    rtl: bool = True,
) -> None:
    run.font.name = font_name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    rPr = run._r.get_or_add_rPr()

    rf = _ensure_child(rPr, "w:rFonts", insert_first=True)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(attr), font_name)
    if rtl:
        rf.set(qn("w:hint"), "cs")

    sz_val = str(int(round(size * 2)))
    _ensure_child(rPr, "w:sz").set(qn("w:val"), sz_val)
    _ensure_child(rPr, "w:szCs").set(qn("w:val"), sz_val)
    _ensure_child(rPr, "w:rtl").set(qn("w:val"), "1" if rtl else "0")

    lang = _ensure_child(rPr, "w:lang")
    lang.set(qn("w:val"), "en-US")
    lang.set(qn("w:bidi"), "fa-IR")

    if color_hex:
        run.font.color.rgb = RGBColor.from_string(color_hex)
    if bold:
        _ensure_child(rPr, "w:bCs")
    if italic:
        _ensure_child(rPr, "w:iCs")


def _encode_url_for_word(raw_url: str) -> str:
    """Percent-encodes non-ASCII path characters so Word/Google Docs hyperlinks open reliably."""
    url_str = str(raw_url or "").strip()
    if not url_str.startswith(("http://", "https://")):
        return url_str
    parts = urllib.parse.urlsplit(url_str)
    safe_path = urllib.parse.quote(urllib.parse.unquote(parts.path), safe="/-._~")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, safe_path, parts.query, parts.fragment))


def _add_hyperlink(p, text: str, url: str, size: float = 10.0, bold: bool = False, rtl: bool = False) -> None:
    """Adds a real clickable external hyperlink (<w:hyperlink>) to a Word paragraph."""
    target_href = _encode_url_for_word(url)
    r_id = p.part.relate_to(
        target_href,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    rf = OxmlElement("w:rFonts")
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(attr), DEFAULT_FONT)
    if rtl:
        rf.set(qn("w:hint"), "cs")
    rPr.append(rf)

    if bold:
        rPr.append(OxmlElement("w:b"))
        rPr.append(OxmlElement("w:bCs"))

    color = OxmlElement("w:color")
    color.set(qn("w:val"), BLACK_HEX)
    rPr.append(color)

    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    rPr.append(underline)

    sz_val = str(int(round(size * 2)))
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), sz_val)
    rPr.append(sz)
    sz_cs = OxmlElement("w:szCs")
    sz_cs.set(qn("w:val"), sz_val)
    rPr.append(sz_cs)

    rtl_el = OxmlElement("w:rtl")
    if not rtl:
        rtl_el.set(qn("w:val"), "0")
    rPr.append(rtl_el)

    run.append(rPr)
    t_el = OxmlElement("w:t")
    t_el.set(qn("xml:space"), "preserve")
    t_el.text = text
    run.append(t_el)
    hyperlink.append(run)
    p._p.append(hyperlink)


def _add_mixed_runs(
    p,
    text: str,
    size: float = 10.5,
    bold: bool = False,
    color_hex: Optional[str] = BLACK_HEX,
) -> None:
    """
    Splits out pure URL/path segments (https://... or /slug/) into LTR-isolated runs
    (and clickable hyperlinks for http/https URLs) inside an RTL paragraph.
    """
    pattern = re.compile(r"(https?://[^\s\)\]]+|/(?:[^\s\)\],\u060c\u061b:]+/)*)")
    pos = 0
    for m in pattern.finditer(text):
        token = m.group(0)
        if token == "/":
            continue
        if m.start() > pos:
            _fmt_run(p.add_run(text[pos:m.start()]), size=size, bold=bold, color_hex=color_hex, rtl=True)
        if token.startswith(("http://", "https://")):
            _add_hyperlink(p, token, token, size=size, bold=bold, rtl=False)
        else:
            _fmt_run(p.add_run(token), size=size, bold=bold, color_hex=color_hex, rtl=False)
        pos = m.end()
    if pos < len(text):
        _fmt_run(p.add_run(text[pos:]), size=size, bold=bold, color_hex=color_hex, rtl=True)


def _add_paragraph(
    doc: Document,
    text: str,
    size: float = 10.5,
    bold: bool = False,
    color_hex: Optional[str] = BLACK_HEX,
    after_pt: float = 5.0,
    rtl: bool = True,
):
    p = doc.add_paragraph()
    _apply_rtl_paragraph(p, after_pt=after_pt, rtl=rtl)
    if rtl:
        _add_mixed_runs(p, text, size=size, bold=bold, color_hex=color_hex)
    else:
        _fmt_run(p.add_run(text), size=size, bold=bold, color_hex=color_hex, rtl=False)
    return p


def _add_section_heading(doc: Document, title: str, level: int = 2) -> None:
    p = doc.add_paragraph(style=f"Heading {level}")
    _apply_rtl_paragraph(p, after_pt=4.0, line_spacing=1.25, rtl=True)
    p.paragraph_format.space_before = Pt(12 if level <= 2 else 7)
    size = {1: 16, 2: 13, 3: 11.5}.get(level, 11)
    _fmt_run(p.add_run(title), size=size, bold=True, color_hex=BLACK_HEX, rtl=True)


def _add_bullet(doc: Document, text: str, lead_bold: Optional[str] = None, color_hex: str = BLACK_HEX) -> None:
    p = doc.add_paragraph(style="List Bullet")
    _apply_rtl_paragraph(p, after_pt=3.0, line_spacing=1.42, rtl=True)
    pPr = p._p.get_or_add_pPr()
    ind = _ensure_child(pPr, "w:ind")
    for k in ("w:left", "w:right", "w:start", "w:end", "w:hanging", "w:firstLine"):
        if qn(k) in ind.attrib:
            del ind.attrib[qn(k)]
    ind.set(qn("w:right"), "420")
    ind.set(qn("w:hanging"), "210")

    if lead_bold:
        _fmt_run(p.add_run(f"{lead_bold}: "), size=10.5, bold=True, color_hex=BLACK_HEX, rtl=True)
    _add_mixed_runs(p, text, size=10.5, bold=False, color_hex=color_hex)


def _add_styled_table(
    doc: Document,
    headers: List[str],
    rows: List[List[str]],
    ltr_col_indices: Optional[set] = None,
    key_col_bold: bool = False,
) -> None:
    ltr_cols = ltr_col_indices or set()
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.RIGHT
    _set_table_rtl_and_borders(table)

    hdr_cells = table.rows[0].cells
    for col_idx, h_text in enumerate(headers):
        cell = hdr_cells[col_idx]
        _set_cell_shading(cell, TABLE_HEADER_BG)
        _set_cell_margins(cell, top=100, bottom=100, left=120, right=120)
        p = cell.paragraphs[0]
        _apply_rtl_paragraph(p, after_pt=0, line_spacing=1.2, rtl=True)
        _fmt_run(p.add_run(h_text), size=10, bold=True, color_hex=BLACK_HEX, rtl=True)

    for row_idx, row_vals in enumerate(rows):
        row_cells = table.rows[row_idx + 1].cells
        bg_hex = "FFFFFF" if row_idx % 2 == 0 else TABLE_ALT_BG
        for col_idx, val in enumerate(row_vals):
            cell = row_cells[col_idx]
            _set_cell_shading(cell, bg_hex)
            _set_cell_margins(cell, top=85, bottom=85, left=120, right=120)
            p = cell.paragraphs[0]
            val_str = str(val or "")
            is_pure_url_col = col_idx in ltr_cols or bool(re.fullmatch(r"https?://\S+|/\S+", val_str.strip()))
            is_bold = key_col_bold and col_idx == 0

            _apply_rtl_paragraph(p, after_pt=0, line_spacing=1.35, rtl=True)
            if is_pure_url_col:
                if val_str.strip().startswith(("http://", "https://")):
                    _add_hyperlink(p, val_str.strip(), val_str.strip(), size=10, bold=is_bold, rtl=False)
                else:
                    _fmt_run(p.add_run(val_str), size=10, bold=is_bold, color_hex=BLACK_HEX, rtl=False)
            else:
                _add_mixed_runs(p, val_str, size=10, bold=is_bold, color_hex=BLACK_HEX)

    spacer = doc.add_paragraph()
    _apply_rtl_paragraph(spacer, after_pt=4.0, line_spacing=1.0, rtl=True)


def _patch_ooxml_rtl_archive(output_path: Path) -> None:
    """
    Patches word/settings.xml, word/styles.xml, and word/numbering.xml so
    MS Word, Google Docs, and LibreOffice render 100% RTL lists and tables.
    """
    tmp_path = output_path.with_suffix(".docx.tmp")
    with zipfile.ZipFile(output_path) as zi, zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zo:
        for item in zi.infolist():
            data = zi.read(item.filename)
            if item.filename == "word/settings.xml":
                data = re.sub(rb'(w:name="compatibilityMode"[^>]*w:val=")\d+(")', rb"\g<1>15\2", data)
                data = re.sub(rb'<w:zoom(?![^>]*w:percent)', rb'<w:zoom w:percent="100"', data)
                if b"w:themeFontLang" in data:
                    data = re.sub(
                        rb'<w:themeFontLang([^/>]*)(/?)>',
                        lambda m: (
                            m.group(0)
                            if b"w:bidi=" in m.group(1)
                            else b'<w:themeFontLang' + m.group(1) + b' w:bidi="fa-IR"' + m.group(2) + b'>'
                        ),
                        data,
                    )
                else:
                    data = data.replace(
                        b"</w:settings>",
                        b'<w:themeFontLang w:val="en-US" w:bidi="fa-IR"/></w:settings>',
                    )
            elif item.filename == "word/styles.xml":
                text_styles = data.decode("utf-8").replace('w:bidi="ar-SA"', 'w:bidi="fa-IR"')
                text_styles = re.sub(
                    r'<w:color w:val="(?:365F91|4F81BD|1E3A8A|1D4ED8)"[^/]*/>',
                    '<w:color w:val="000000"/>',
                    text_styles,
                )
                if "<w:pPrDefault>" in text_styles:
                    def _patch_ppr_default(m: re.Match) -> str:
                        inner = m.group(2)
                        if "<w:bidi" not in inner:
                            inner = '<w:bidi w:val="1"/>' + inner
                        if "<w:jc " not in inner:
                            inner = inner + '<w:jc w:val="right"/>'
                        return f"{m.group(1)}{inner}{m.group(3)}"

                    text_styles = re.sub(
                        r"(<w:pPrDefault>\s*<w:pPr>)(.*?)(</w:pPr>\s*</w:pPrDefault>)",
                        _patch_ppr_default,
                        text_styles,
                        count=1,
                        flags=re.DOTALL,
                    )
                if "<w:rPrDefault>" in text_styles:
                    text_styles = re.sub(
                        r"(<w:rPrDefault>\s*<w:rPr>)(?!<w:rtl)",
                        r'\1<w:rtl w:val="1"/>',
                        text_styles,
                        count=1,
                    )
                data = text_styles.encode("utf-8")
            elif item.filename == "word/numbering.xml":
                text_num = data.decode("utf-8").replace('<w:lvlJc w:val="left"/>', '<w:lvlJc w:val="right"/>')
                text_num = re.sub(r'<w:lvlText w:val="[^"]*[^"]*"/>', '<w:lvlText w:val="•"/>', text_num)
                text_num = re.sub(
                    r'<w:rFonts w:ascii="Symbol" w:hAnsi="Symbol"[^/]*/>',
                    f'<w:rFonts w:ascii="{DEFAULT_FONT}" w:hAnsi="{DEFAULT_FONT}" w:cs="{DEFAULT_FONT}" w:hint="cs"/>',
                    text_num,
                )
                text_num = re.sub(
                    r"<w:rPr>(.*?)</w:rPr>",
                    lambda m: m.group(0) if "<w:rtl" in m.group(1) else f'<w:rPr>{m.group(1)}<w:rtl w:val="1"/></w:rPr>',
                    text_num,
                    flags=re.DOTALL,
                )
                text_num = re.sub(r"<w:tabs>.*?</w:tabs>", "", text_num, flags=re.DOTALL)
                text_num = re.sub(r'<w:ind w:(?:left|start)="(\d+)" w:hanging="(\d+)"/>', r'<w:ind w:right="\1" w:hanging="\2"/>', text_num)
                text_num = re.sub(
                    r"<w:pPr>(.*?)</w:pPr>",
                    lambda m: (
                        "<w:pPr>"
                        + ("" if "<w:bidi" in m.group(1) else '<w:bidi w:val="1"/>')
                        + m.group(1)
                        + ("" if "<w:jc " in m.group(1) else '<w:jc w:val="right"/>')
                        + "</w:pPr>"
                    ),
                    text_num,
                    flags=re.DOTALL,
                )
                data = text_num.encode("utf-8")
            zo.writestr(item, data)
    shutil.move(str(tmp_path), str(output_path))
