"""
SerpTect — Writer Content Brief DOCX Generator
Implements the owner-approved `writer-content-brief-standard` v3.0 (articles) and `landing-2.1`
(commercial landings), delegating OOXML/RTL primitives to `docx_rtl_primitives`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Optional

from docx import Document
from docx.shared import Pt

from core.content.docx_rtl_primitives import (
    BLACK_HEX,
    DEFAULT_FONT,
    TABLE_ALT_BG,
    TABLE_HEADER_BG,
    _add_bullet,
    _add_hyperlink,
    _add_mixed_runs,
    _add_paragraph,
    _add_section_heading,
    _add_styled_table,
    _apply_rtl_paragraph,
    _configure_rtl_document,
    _ensure_child,
    _fmt_run,
    _patch_ooxml_rtl_archive,
    _set_table_rtl_and_borders,
)

# Temporary owner preference (2026-12-03): omit the internal-linking table section from
# exported writer Word (.docx) files for `devices` while keeping all internal_links intact
# in brief JSON files so re-enabling it later is a single-line change (`set()`).
TEMP_OMIT_INTERNAL_LINKS_DOCX_CATEGORIES = {"devices"}


def _strip_urls_from_title_boundary(text: str) -> str:
    """Strips parenthetical or inline URLs from 2.7 overlap items so only page titles/topics remain."""
    cleaned = re.sub(r"\s*\(?\s*https?://[^\s\)]+\s*\)?", "", str(text or "")).strip()
    cleaned = re.sub(r"\s*\(?\s*/[^\s\)]+/\s*\)?", "", cleaned).strip()
    return cleaned.strip(" —-·")


def _clean_broad_intent(raw_intent: str) -> str:
    """Reduces intent string to broad writer-level classification (e.g. 'Informational')."""
    txt = str(raw_intent or "").strip()
    if not txt:
        return "Informational"
    if "Transactional" in txt or "\u062a\u0631\u0627\u06a9\u0646\u0634\u06cc" in txt:
        return "Transactional / Local Service"
    if "Buying" in txt or "\u0631\u0627\u0647\u0646\u0645\u0627\u06cc \u062e\u0631\u06cc\u062f" in txt or "\u062e\u0631\u06cc\u062f" in txt:
        return "Informational / Buying Guide"
    if "Commercial" in txt or "\u062a\u062c\u0627\u0631\u06cc" in txt or "\u062e\u062f\u0645\u0627\u062a\u06cc" in txt:
        return "Commercial / Service"
    if "Informational" in txt or "\u0627\u0637\u0644\u0627\u0639\u0627\u062a\u06cc" in txt:
        return "Informational"
    return txt.split("\u0647\u0645\u0631\u0627\u0647")[0].strip()


def _clean_page_type(raw_type: str) -> str:
    txt = str(raw_type or "").strip()
    if not txt or "\u0645\u0642\u0627\u0644\u0647 \u0648\u0628\u0644\u0627\u06af" in txt:
        return "Blog Article"
    return txt


def _persian_digit(n: int) -> str:
    return str(n)


def _build_article_writer_docx(doc: Document, brief: Dict[str, Any]) -> None:
    """Renders strict v3.0 article writer brief."""
    writer = brief.get("writer_brief") or {}
    title_text = brief.get("title") or writer.get("primary_keyword") or "Content Brief"
    _add_section_heading(doc, f"Writer Content Brief — {title_text}", level=1)

    sec_no = 1
    _add_section_heading(doc, f"{_persian_digit(sec_no)}. Page Specs & Writing Guide", level=2)
    sec_no += 1
    pf = writer.get("page_facts") or {}
    seo_meta = writer.get("seo_metadata") or {}
    seo_title = pf.get("seo_title") or seo_meta.get("seo_title") or "-"
    meta_desc = pf.get("meta_description") or seo_meta.get("meta_description") or "-"
    sec_kws = pf.get("secondary_keywords") or writer.get("secondary_keywords") or []

    facts_rows = [
        ["Page Type", _clean_page_type(pf.get("page_type") or brief.get("brief_type_label_fa") or "Blog Article")],
        ["Primary Keyword", pf.get("primary_keyword") or writer.get("primary_keyword") or "-"],
        ["Secondary Keywords", " · ".join(sec_kws) if sec_kws else "-"],
        ["SEO Title", seo_title],
        ["Meta Description", meta_desc],
        ["H1 Heading", pf.get("h1") or seo_meta.get("h1") or "-"],
        ["Target URL", pf.get("url_slug") or brief.get("target_url") or "-"],
        ["Search Intent", _clean_broad_intent(pf.get("search_intent") or writer.get("search_intent_closing") or "")],
        ["Target Readers", pf.get("readers") or "-"],
    ]
    _add_styled_table(doc, ["Field", "Value"], facts_rows, key_col_bold=True)

    _add_section_heading(doc, f"{_persian_digit(sec_no)}. Heading Outline", level=2)
    sec_no += 1
    outline_sections = writer.get("outline_sections") or []
    if outline_sections:
        for sec_item in outline_sections:
            raw_heading = str(sec_item.get("heading") or "").strip()
            if raw_heading.startswith("H1 ") or raw_heading.startswith("H1—") or raw_heading.startswith("H1 —"):
                continue

            is_intro = "Intro" in raw_heading or raw_heading.startswith("\u0645\u0642\u062f\u0645\u0647")
            clean_heading = "Introduction" if is_intro else raw_heading
            has_table = bool(sec_item.get("embedded_table") and (sec_item["embedded_table"].get("rows") or []))

            p_head = doc.add_paragraph()
            _apply_rtl_paragraph(p_head, after_pt=3.0 if (is_intro or has_table) else 2.0, line_spacing=1.35, rtl=True)
            p_head.paragraph_format.space_before = Pt(6 if clean_heading.startswith("H2") or is_intro else 3)

            head_size = 11.0 if clean_heading.startswith("H2") or is_intro else 10.5
            heading_display = f"\u200f{clean_heading}" if re.match(r"^[A-Za-z]", clean_heading) else clean_heading
            _fmt_run(p_head.add_run(heading_display), size=head_size, bold=True, color_hex=BLACK_HEX, rtl=True)

            act = (sec_item.get("action") or "").strip().upper()
            if act:
                _fmt_run(p_head.add_run(f" - [{act}]"), size=head_size, bold=True, color_hex=BLACK_HEX, rtl=True)

            if is_intro or has_table:
                for b in sec_item.get("bullets") or []:
                    _add_bullet(doc, str(b), color_hex=BLACK_HEX)

            if has_table:
                emb = sec_item["embedded_table"]
                emb_title = (emb.get("title") or "").strip()
                if emb_title:
                    _add_section_heading(doc, emb_title, level=3)
                _add_styled_table(doc, emb.get("columns") or [], emb.get("rows") or [])
    else:
        for sec_item in writer.get("section_instructions") or []:
            _add_paragraph(doc, str(sec_item.get("heading") or ""), color_hex=BLACK_HEX)

    faqs = writer.get("faqs") or []
    if faqs:
        _add_section_heading(doc, f"{_persian_digit(sec_no)}. Frequently Asked Questions (FAQs)", level=2)
        sec_no += 1
        for faq in faqs:
            q_text = faq.get("question", "") if isinstance(faq, dict) else str(faq)
            q_clean = q_text.strip().rstrip(":").strip()
            if q_clean:
                _add_bullet(doc, q_clean, color_hex=BLACK_HEX)

    link_rows = []
    for l in writer.get("internal_links_to_add") or []:
        link_rows.append([l.get("anchor_text", ""), l.get("destination", ""), "New Link (Add)"])
    for l in writer.get("internal_links_to_keep") or []:
        link_rows.append([l.get("anchor_text", ""), l.get("destination", ""), "Keep Existing Link"])
    for l in writer.get("internal_links_to_edit") or []:
        new_a = (l.get("new_anchor") or l.get("anchor_text") or "").strip()
        if new_a:
            link_rows.append([new_a, l.get("destination", ""), "Edit Link"])

    if link_rows:
        _add_section_heading(doc, f"{_persian_digit(sec_no)}. Internal Linking", level=2)
        sec_no += 1
        _add_styled_table(
            doc,
            ["Anchor Text", "Destination URL", "Action"],
            link_rows,
            ltr_col_indices={1},
            key_col_bold=True,
        )

    overlap = writer.get("do_not_overlap_with") or []
    if overlap:
        _add_section_heading(doc, f"{_persian_digit(sec_no)}. Do Not Overlap With", level=2)
        for ov in overlap:
            cleaned_ov = _strip_urls_from_title_boundary(str(ov))
            if cleaned_ov:
                _add_bullet(doc, cleaned_ov, color_hex=BLACK_HEX)


def _build_landing_brief_docx(
    doc: Document,
    brief: Dict[str, Any],
    include_internal_links: bool = True,
) -> None:
    """Renders concise, writer-focused commercial landing brief (landing-2.1)."""
    lb = brief.get("landing_brief") or brief.get("writer_brief") or {}
    identity = lb.get("page_identity") or lb.get("page_facts") or {}
    title_text = brief.get("title") or identity.get("primary_keyword") or "Landing Page Brief"
    _add_section_heading(doc, f"Landing Page Brief — {title_text}", level=1)

    sec_no = 1
    _add_section_heading(doc, f"{_persian_digit(sec_no)}. Page Identity", level=2)
    sec_no += 1
    sec_kws = identity.get("secondary_keywords") or lb.get("secondary_keywords") or []
    id_rows = [
        ["Page Type", identity.get("page_type") or brief.get("brief_type_label_fa") or "Service Landing (Transactional)"],
        ["Primary Keyword", identity.get("primary_keyword") or "-"],
        ["Secondary Keywords", " · ".join(sec_kws) if sec_kws else "-"],
        ["SEO Title", identity.get("seo_title") or "-"],
        ["Meta Description", identity.get("meta_description") or "-"],
        ["H1 Heading", identity.get("h1") or "-"],
        ["Target URL", identity.get("url_slug") or brief.get("target_url") or "-"],
        ["Search Intent", identity.get("search_intent") or identity.get("commercial_intent") or "-"],
        ["Target Word Count", identity.get("total_word_count") or identity.get("content_density_rule") or "-"],
    ]
    _add_styled_table(doc, ["Field", "Value"], id_rows, key_col_bold=True)

    rules = lb.get("writing_rules") or {}
    rule_groups = [
        ("must_say", "What Must Be Included"),
        ("must_not_say", "What Must Be Avoided"),
        ("how_to_write", "Tone & Writing Style"),
        ("how_not_to_write", "Anti-Patterns to Avoid"),
    ]
    if any(rules.get(k) for k, _ in rule_groups):
        _add_section_heading(doc, f"{_persian_digit(sec_no)}. Landing Page Writer Guidelines", level=2)
        sec_no += 1
        for key, heading_en in rule_groups:
            items = rules.get(key) or []
            if items:
                _add_section_heading(doc, heading_en, level=3)
                for item in items:
                    _add_bullet(doc, str(item), color_hex=BLACK_HEX)

    sections = lb.get("sections") or lb.get("page_blocks") or []
    if sections:
        _add_section_heading(doc, f"{_persian_digit(sec_no)}. Section Structure, Word Budgets & CTAs", level=2)
        sec_no += 1
        for idx, sec in enumerate(sections, start=1):
            topic = str(sec.get("topic") or sec.get("title") or "").strip()
            wc = str(sec.get("word_count") or sec.get("word_budget") or "").strip()
            header_lbl = f"Section {_persian_digit(idx)} — {topic}" + (f" ({wc})" if wc else "")
            _add_section_heading(doc, header_lbl, level=3)

            heading_txt = sec.get("heading") or sec.get("html_heading")
            if heading_txt:
                _add_bullet(doc, str(heading_txt), lead_bold="Suggested Heading", color_hex=BLACK_HEX)
            goal_txt = sec.get("goal") or sec.get("conversion_goal")
            if goal_txt:
                _add_bullet(doc, str(goal_txt), lead_bold="Section Goal", color_hex=BLACK_HEX)
            for point in sec.get("what_to_write") or sec.get("copy_guidance") or []:
                _add_bullet(doc, str(point), lead_bold="Key Points", color_hex=BLACK_HEX)

            cta = sec.get("cta")
            if isinstance(cta, dict) and cta.get("has_cta"):
                place = str(cta.get("placement") or "").strip()
                copy_txt = str(cta.get("copy") or "").strip()
                cta_line = f"Placement: {place}" if place else ""
                if copy_txt:
                    cta_line = f"{cta_line} — {copy_txt}" if cta_line else copy_txt
                _add_bullet(doc, cta_line, lead_bold="Call to Action (CTA)", color_hex=BLACK_HEX)
            elif isinstance(cta, dict) and cta.get("has_cta") is False:
                _add_bullet(doc, "None", lead_bold="Call to Action (CTA)", color_hex=BLACK_HEX)

            emb = sec.get("embedded_table")
            if emb and (emb.get("rows") or []):
                emb_title = (emb.get("title") or "").strip()
                if emb_title:
                    _add_paragraph(doc, emb_title, size=10.5, bold=True, color_hex=BLACK_HEX, after_pt=3.0)
                _add_styled_table(doc, emb.get("columns") or [], emb.get("rows") or [])

    faqs = lb.get("faqs") or []
    if faqs:
        _add_section_heading(doc, f"{_persian_digit(sec_no)}. Frequently Asked Questions (FAQs)", level=2)
        sec_no += 1
        faq_rows = []
        for f in faqs:
            if isinstance(f, dict):
                q = str(f.get("question") or "").strip().rstrip(":").strip()
                hint = str(f.get("answer_hint") or f.get("answer_guidance") or "-").strip()
                if q:
                    faq_rows.append([q, hint])
            else:
                q_s = str(f).strip().rstrip(":").strip()
                if q_s:
                    faq_rows.append([q_s, "-"])
        if faq_rows:
            _add_styled_table(doc, ["Question", "Answer Guidance"], faq_rows, key_col_bold=True)

    if include_internal_links:
        links_obj = lb.get("internal_links") or lb.get("internal_link_architecture") or {}
        link_rows = []
        for item in links_obj.get("conversion_and_sibling") or links_obj.get("conversion_and_sibling_links") or []:
            link_rows.append([item.get("anchor_text", ""), item.get("destination", ""), item.get("status_label", "Landing / Order")])
        for item in links_obj.get("brand_pages") or links_obj.get("child_brand_grid") or []:
            link_rows.append([item.get("anchor_text", ""), item.get("destination", ""), item.get("status_label", "Brand Landing")])
        for item in links_obj.get("related_landings") or []:
            link_rows.append([item.get("anchor_text", ""), item.get("destination", ""), item.get("status_label", "Related Landing")])

        if link_rows:
            _add_section_heading(doc, f"{_persian_digit(sec_no)}. Internal Linking (Landings & Conversion Pages)", level=2)
            sec_no += 1
            _add_styled_table(
                doc,
                ["Anchor Text", "Destination URL", "Placement"],
                link_rows,
                ltr_col_indices={1},
                key_col_bold=True,
            )

    overlap = lb.get("do_not_overlap_with") or []
    if overlap:
        _add_section_heading(doc, f"{_persian_digit(sec_no)}. Do Not Overlap With", level=2)
        for ov in overlap:
            cleaned_ov = _strip_urls_from_title_boundary(str(ov))
            if cleaned_ov:
                _add_bullet(doc, cleaned_ov, color_hex=BLACK_HEX)


def build_writer_brief_docx(
    brief: Dict[str, Any],
    output_path: Path,
    include_internal_links: Optional[bool] = None,
) -> Path:
    """Generates a clean, monochrome black, strictly RTL Word (.docx) brief deliverable."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    category_key = str(brief.get("category") or "articles").strip()
    is_landing_brief = bool(brief.get("landing_brief") or category_key != "articles")

    effective_include_links = (
        category_key not in TEMP_OMIT_INTERNAL_LINKS_DOCX_CATEGORIES
        if include_internal_links is None
        else bool(include_internal_links)
    )

    doc = Document()
    _configure_rtl_document(doc)

    if is_landing_brief:
        _build_landing_brief_docx(doc, brief, include_internal_links=effective_include_links)
    else:
        _build_article_writer_docx(doc, brief)

    doc.save(str(output_path))
    _patch_ooxml_rtl_archive(output_path)
    return output_path
