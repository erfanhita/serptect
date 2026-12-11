"""
SerpTect — URL Migration Developer Execution Word Specification Exporter (.docx)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

from core.url_manager.exporters.common import (
    DEFAULT_FONT,
    SECTION_SHORT_FA,
    clean_dev_server_rules,
    file_prefix,
    format_old_path_display,
    http_code_label,
    sorted_new_pages_for_dev,
    sorted_redirects_for_dev,
    tenant_reports_dir,
)
from core.url_manager.migration_engine import load_tenant_url_migration


def _ensure_xml_child(parent, tag_name: str, insert_first: bool = False):
    el = parent.find(qn(tag_name))
    if el is None:
        el = OxmlElement(tag_name)
        if insert_first:
            parent.insert(0, el)
        else:
            parent.append(el)
    return el


def _configure_docx_rtl(doc: Document) -> None:
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width = Inches(11.69)
    sec.page_height = Inches(8.27)
    sec.top_margin = Inches(0.5)
    sec.bottom_margin = Inches(0.5)
    sec.left_margin = Inches(0.45)
    sec.right_margin = Inches(0.45)
    _ensure_xml_child(sec._sectPr, "w:bidi").set(qn("w:val"), "1")

    for style_name in ("Normal", "Heading 1", "Heading 2", "Heading 3"):
        if style_name not in doc.styles:
            continue
        st = doc.styles[style_name]
        st.font.name = DEFAULT_FONT
        if style_name == "Normal":
            st.font.size = Pt(9.5)
        pPr = st.element.get_or_add_pPr()
        _ensure_xml_child(pPr, "w:bidi").set(qn("w:val"), "1")
        _ensure_xml_child(pPr, "w:jc").set(qn("w:val"), "right")
        rPr = st.element.get_or_add_rPr()
        rFonts = _ensure_xml_child(rPr, "w:rFonts", insert_first=True)
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rFonts.set(qn(attr), DEFAULT_FONT)
        _ensure_xml_child(rPr, "w:rtl").set(qn("w:val"), "1")
        lang = _ensure_xml_child(rPr, "w:lang")
        lang.set(qn("w:val"), "en-US")
        lang.set(qn("w:bidi"), "fa-IR")


def _add_rtl_para(doc: Document, text: str, bold: bool = False, size_pt: float = 9.5, color_hex: str = "0F172A", space_after: float = 4):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.space_after = Pt(space_after)
    _ensure_xml_child(p._p.get_or_add_pPr(), "w:bidi").set(qn("w:val"), "1")
    r = p.add_run(text)
    r.bold = bold
    r.font.name = DEFAULT_FONT
    r.font.size = Pt(size_pt)
    r.font.color.rgb = RGBColor.from_string(color_hex)
    _ensure_xml_child(r._r.get_or_add_rPr(), "w:rtl").set(qn("w:val"), "1")
    return p


def _add_docx_table(
    doc: Document,
    headers: List[str],
    rows: List[List[str]],
    ltr_cols: set[int],
    col_widths_in: Optional[List[float]] = None,
    center_cols: Optional[set[int]] = None,
) -> None:
    center_cols = center_cols or set()
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    tblPr = tbl._tbl.tblPr
    if tblPr.find(qn("w:bidiVisual")) is None:
        tblPr.insert(0, OxmlElement("w:bidiVisual"))
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:left w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        '</w:tblBorders>'
    )
    tblPr.append(borders)

    hdr_row = tbl.rows[0]
    hdr_trPr = hdr_row._tr.get_or_add_trPr()
    hdr_trPr.append(OxmlElement("w:tblHeader"))
    hdr_trPr.append(OxmlElement("w:cantSplit"))

    for i, h in enumerate(headers):
        cell = hdr_row.cells[i]
        if col_widths_in and i < len(col_widths_in):
            cell.width = Inches(col_widths_in[i])
        cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="1E293B"/>'))
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i in center_cols else WD_ALIGN_PARAGRAPH.RIGHT
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        _ensure_xml_child(p._p.get_or_add_pPr(), "w:bidi").set(qn("w:val"), "1")
        r = p.add_run(h)
        r.bold = True
        r.font.name = DEFAULT_FONT
        r.font.size = Pt(8.5)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        _ensure_xml_child(r._r.get_or_add_rPr(), "w:rtl").set(qn("w:val"), "1")

    for r_idx, row_vals in enumerate(rows):
        row_obj = tbl.add_row()
        row_obj._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        cells = row_obj.cells
        bg = "F8FAFC" if r_idx % 2 == 1 else "FFFFFF"
        for i, val in enumerate(row_vals):
            cell = cells[i]
            if col_widths_in and i < len(col_widths_in):
                cell.width = Inches(col_widths_in[i])
            tcPr = cell._tc.get_or_add_tcPr()
            if bg != "FFFFFF":
                tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{bg}"/>'))
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            pPr = p._p.get_or_add_pPr()
            if i in ltr_cols:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i in center_cols else WD_ALIGN_PARAGRAPH.LEFT
                _ensure_xml_child(pPr, "w:bidi").set(qn("w:val"), "0")
                r = p.add_run(str(val))
                r.font.name = "Consolas"
                r.font.size = Pt(8)
                r.bold = i in center_cols
                r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
                _ensure_xml_child(r._r.get_or_add_rPr(), "w:rtl").set(qn("w:val"), "0")
            else:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i in center_cols else WD_ALIGN_PARAGRAPH.RIGHT
                _ensure_xml_child(pPr, "w:bidi").set(qn("w:val"), "1")
                r = p.add_run(str(val))
                r.font.name = DEFAULT_FONT
                r.font.size = Pt(8.5)
                r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
                _ensure_xml_child(r._r.get_or_add_rPr(), "w:rtl").set(qn("w:val"), "1")


def export_url_migration_docx(
    tenant_slug: str,
    data: Optional[Dict[str, Any]] = None,
    workspace_root: Optional[Path] = None,
) -> Path:
    """Generates a clean, zero-fluff A4 Landscape Developer Execution Spec (.docx)."""
    data = data or load_tenant_url_migration(tenant_slug, workspace_root=workspace_root)
    if not data:
        raise FileNotFoundError(f"URL migration dataset not found for tenant '{tenant_slug}'")

    rep_dir = tenant_reports_dir(tenant_slug, workspace_root=workspace_root)
    out_path = rep_dir / f"{file_prefix(tenant_slug)}_URL_Migration_and_Architecture_Spec.docx"

    doc = Document()
    _configure_docx_rtl(doc)
    s = data["summary"]
    domain = data["domain"].rstrip("/")
    sorted_red = sorted_redirects_for_dev(data["redirect_map"])
    sorted_new = sorted_new_pages_for_dev(data["new_pages"])

    _add_rtl_para(doc, f"URL Architecture & Redirect Map Spec — {domain}", bold=True, size_pt=13.5, color_hex="0F172A", space_after=4)
    _add_rtl_para(
        doc,
        f"New URL Naming Standard: lowercase ASCII English, no trailing slash (except /), no dates, no non-ASCII characters | Totals: {s['redirects_301_count']} 301 redirects, {s['gone_410_explicit_count']} 410 Gone, {s['new_pages_create_count']} new pages (total active 200 URLs: {s['final_new_site_pages_count']})",
        size_pt=8.5,
        color_hex="334155",
        space_after=8,
    )

    _add_rtl_para(doc, "1. Global Server Rules (Nginx / Next.js / CDN Prerequisite)", bold=True, size_pt=11, color_hex="0F172A", space_after=4)
    _add_docx_table(
        doc,
        ["HTTP Code", "Source Pattern", "Target / Behavior", "Implementation Note"],
        clean_dev_server_rules(data),
        ltr_cols={0, 1, 2},
        center_cols={0},
        col_widths_in=[0.75, 3.8, 2.35, 3.85],
    )

    _add_rtl_para(
        doc,
        f"2. Legacy & Redirect URL Table ({len(sorted_red)} URLs — match sources with and without trailing slash)",
        bold=True, size_pt=11, color_hex="0F172A", space_after=4,
    )
    red_rows = []
    for idx, r in enumerate(sorted_red, start=1):
        code = http_code_label(r["http_action"])
        live_code = str(r.get("live_http_label") or "200")
        old_disp = format_old_path_display(r["source_path"])
        new_disp = r["target_path"] if code != "410" else "410 GONE"
        red_rows.append([str(idx), SECTION_SHORT_FA.get(r["target_section"], r["target_section"]), old_disp, live_code, code, new_disp])
    _add_docx_table(
        doc,
        ["#", "Section", "Current URL (Old Path)", "Live", "New", "Target URL (New Path)"],
        red_rows,
        ltr_cols={0, 2, 3, 4, 5},
        center_cols={0, 3, 4},
        col_widths_in=[0.42, 0.88, 4.45, 0.68, 0.58, 3.74],
    )

    _add_rtl_para(doc, f"3. New Pages to Create ({len(sorted_new)} pages)", bold=True, size_pt=11, color_hex="0F172A", space_after=4)
    np_rows = [
        [str(idx), SECTION_SHORT_FA.get(np["target_section"], np["target_section"]), np["page_name"], np["target_path"], np["parent_new_path"] or "/"]
        for idx, np in enumerate(sorted_new, start=1)
    ]
    _add_docx_table(
        doc,
        ["#", "Section", "Page Name", "Target URL (New Path)", "Parent Path"],
        np_rows,
        ltr_cols={0, 3, 4},
        center_cols={0},
        col_widths_in=[0.5, 1.0, 3.1, 3.55, 2.6],
    )

    _add_rtl_para(doc, "4. Technical Implementation Notes", bold=True, size_pt=10.5, color_hex="0F172A", space_after=3)
    dev_notes = [
        f"1) Base domain for all paths above is {domain}. All 301 redirects must resolve in exactly 1 hop with no chains.",
        "2) For non-ASCII legacy paths, server rules must match both raw UTF-8 and percent-encoded variants (with/without trailing slash).",
        "3) Update all internal navigation, footer, breadcrumb, and article links to absolute new paths starting with '/'.",
        "4) Include only final HTTP 200 URLs (Section 2 destinations + Section 3 new pages) in the new sitemap.xml.",
    ]
    for note in dev_notes:
        _add_rtl_para(doc, note, size_pt=8.5, color_hex="334155", space_after=2.5)

    doc.save(str(out_path))
    return out_path
