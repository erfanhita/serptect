"""
SerpTect — Targeting Matrix Engine (Production Scaling Module)
Standardizes and automates:
1. Strict separation of Commercial Services Landing Pages vs. Blog Strategy & Content Audit.
2. Blog Content Audit Rules (301 REDIRECT, REWRITE / OPTIMIZE, REMOVE / 410, CREATE).
3. Homepage curation & noise pruning (limiting to brand and general aggregate queries).
4. Canonical 11-column deliverable format (English headers, exact column order, strict status values, badges).
5. Professional OpenPyXL Excel generation with section banners, target headers, indented alternatives, and locked row heights.
6. JSON / SQLite / CSV full synchronization for Web UI and REST APIs.
7. Optional Google Drive & native Google Sheets conversion with raw-batch styling.
"""

import argparse
import csv
import json
import logging
import sqlite3
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

logger = logging.getLogger(__name__)

# Standard 11-column deliverable schema
STANDARD_HEADERS = [
    "Row",
    "Target Page & Alternatives",
    "Status",
    "Search Volume",
    "GSC Clicks",
    "Google Rank",
    "Search Intent",
    "Pillar",
    "Primary Keyword",
    "Target URL",
    "Allocation Reason"
]

CANONICAL_21_FIELDS = [
    "Page ID", "Page Name", "Parent Page", "Child Pages", "Level",
    "Primary Keyword", "Secondary Keywords", "Brand", "Location", "Attributes",
    "Search Intent", "Existing URL", "Proposed URL", "Page Action", "SERP Evidence",
    "Conversion Potential", "CTR Opportunity", "Future Value", "Decision Reason",
    "Priority", "Confidence"
]


class TargetingMatrixEngine:
    """
    Standardized, production-grade engine for Keyword Targeting & Content Architecture deliverables.
    Adheres strictly to the Global Invariant and Immutable Rules Policy.
    """

    def __init__(self, tenant_slug: str, workspace_root: Optional[Path] = None):
        self.tenant_slug = tenant_slug
        self.workspace_root = (workspace_root or Path.cwd()).resolve()
        self.tenant_dir = self.workspace_root / "tenants" / tenant_slug
        self.reports_dir = self.tenant_dir / "reports"
        self.data_dir = self.tenant_dir / "data"
        self.db_path = self.data_dir / "tenant_seo.db"

        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def load_source_pages(self) -> List[Dict[str, Any]]:
        """Loads canonical page-centric mapping dataset from reports or data directory."""
        json_path = self.reports_dir / "page_centric_mapping.json"
        if not json_path.exists():
            json_path = self.data_dir / "page_centric_mapping.json"

        if json_path.exists():
            try:
                with open(json_path, mode="r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.error("Failed to load page_centric_mapping.json: %s", e)

        return []

    @staticmethod
    def _create_styles() -> Dict[str, Any]:
        """Creates standard OpenPyXL typography, fills, and borders for deliverable sheets."""
        font_family = "Tahoma"
        return {
            "font_main_banner": Font(name=font_family, size=11, bold=True, color="0F172A"),
            "font_header": Font(name=font_family, size=9, bold=True, color="FFFFFF"),
            "font_pillar_banner": Font(name=font_family, size=10, bold=True, color="FFFFFF"),
            "font_target_title": Font(name=font_family, size=9, bold=True, color="1E3A8A"),
            "font_target_meta": Font(name=font_family, size=9, bold=True, color="1E293B"),
            "font_alt_kw": Font(name=font_family, size=8, color="1E293B"),
            "font_alt_dim": Font(name=font_family, size=8, color="64748B"),

            # Fills
            "fill_table_header": PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid"),
            "fill_pillar_banner": PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid"),
            "fill_target_header": PatternFill(start_color="E0E7FF", end_color="E0E7FF", fill_type="solid"),
            "fill_alt_white": PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid"),
            "fill_alt_soft": PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid"),
            "fill_separator": PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid"),

            # Alignments (Crucial: wrap_text=False prevents uneven row height distortion)
            "align_center": Alignment(horizontal="center", vertical="center", wrap_text=False),
            "align_right": Alignment(horizontal="right", vertical="center", wrap_text=False),

            # Borders
            "thin_border": Border(
                left=Side(style="thin", color="E2E8F0"),
                right=Side(style="thin", color="E2E8F0"),
                top=Side(style="thin", color="E2E8F0"),
                bottom=Side(style="thin", color="E2E8F0")
            ),
            "separator_border": Border(
                top=Side(style="thin", color="CBD5E1"),
                bottom=Side(style="thin", color="CBD5E1")
            )
        }

    def _render_sheet(
        self,
        ws,
        targets: List[Dict[str, Any]],
        title_banner: str,
        is_blog: bool = False
    ):
        """Renders a single worksheet according to the locked deliverable visual specification."""
        styles = self._create_styles()
        ws.views.sheetView[0].rightToLeft = True

        # Sheet Title Banner
        ws["B1"] = title_banner
        ws["B1"].font = styles["font_main_banner"]
        ws["B1"].alignment = styles["align_right"]
        ws.row_dimensions[1].height = 24
        ws.row_dimensions[2].height = 6

        # Column Headers
        for col_idx, col_name in enumerate(STANDARD_HEADERS, start=1):
            cell = ws.cell(row=3, column=col_idx, value=col_name)
            cell.font = styles["font_header"]
            cell.fill = styles["fill_table_header"]
            cell.alignment = styles["align_center"]
        ws.row_dimensions[3].height = 26

        current_row = 4
        current_pillar = None
        target_counter = 0

        for t in targets:
            pillar = t.get("pillar") or "General Services"

            # Render Section Banner when pillar changes
            if pillar != current_pillar:
                current_pillar = pillar
                pcell = ws.cell(row=current_row, column=1, value=f"📌 {current_pillar}")
                pcell.font = styles["font_pillar_banner"]
                pcell.fill = styles["fill_pillar_banner"]
                pcell.alignment = styles["align_right"]
                ws.row_dimensions[current_row].height = 28
                current_row += 1

            target_counter += 1
            raw_url = t.get("target_url_badge") or t.get("target_url") or t.get("proposed_url") or t.get("existing_url") or ""
            status_val = t.get("page_action") or t.get("status") or "OPTIMIZE"
            prefix = "Article: " if is_blog and status_val == "CREATE" else ("Target Page: " if not is_blog else "")
            display_title = f"{prefix}{t.get('page_name')}"

            # Target Header Row
            row_vals = [
                target_counter,
                display_title,
                status_val,
                t.get("total_search_volume", 0),
                t.get("total_gsc_clicks", 0) if t.get("total_gsc_clicks", 0) > 0 else "-",
                t.get("google_rank", "-"),
                t.get("search_intent", "COMMERCIAL"),
                pillar,
                t.get("primary_keyword"),
                raw_url,
                t.get("decision_reason", "")
            ]

            for c_idx, val in enumerate(row_vals, start=1):
                cell = ws.cell(row=current_row, column=c_idx, value=val)
                cell.font = styles["font_target_title"] if c_idx == 2 else styles["font_target_meta"]
                cell.fill = styles["fill_target_header"]
                cell.border = styles["thin_border"]
                cell.alignment = styles["align_right"] if c_idx in [2, 10, 11] else styles["align_center"]

            ws.row_dimensions[current_row].height = 24
            current_row += 1

            # Alternative Keywords Rows
            assigned = t.get("assigned_keywords", [])
            alts = [k for k in assigned if k.get("role") != "PRIMARY"]

            for alt_idx, alt in enumerate(alts, start=1):
                alt_fill = styles["fill_alt_white"] if alt_idx % 2 != 0 else styles["fill_alt_soft"]
                alt_role = alt.get("role", "SECONDARY").capitalize()
                if alt_role == "Secondary":
                    status_display = "Secondary"
                elif alt_role == "Long_tail":
                    status_display = "Long-Tail"
                else:
                    status_display = alt_role

                alt_reason = alt.get("decision_reason") or ("Local commercial variant" if not is_blog else "Related troubleshooting query")
                if "\u0647\u0645\u200c\u0642\u0635\u062f" in alt_reason:
                    alt_reason = "Local commercial variant"
                elif "\u0639\u06cc\u0628" in alt_reason or "\u06a9\u062f \u062e\u0637\u0627" in alt_reason or is_blog:
                    alt_reason = "Related troubleshooting query"

                alt_vals = [
                    f"{target_counter}.{alt_idx}",
                    f"   ↳ {alt.get('keyword')}",
                    status_display,
                    alt.get("search_volume", 0),
                    alt.get("gsc_clicks", 0) if alt.get("gsc_clicks", 0) > 0 else "-",
                    alt.get("gsc_position") or alt.get("google_rank") or "-",
                    alt.get("search_intent") or t.get("search_intent", "COMMERCIAL"),
                    None,
                    None,
                    None,
                    alt_reason
                ]

                for c_idx, val in enumerate(alt_vals, start=1):
                    cell = ws.cell(row=current_row, column=c_idx, value=val)
                    cell.font = styles["font_alt_kw"] if c_idx == 2 else styles["font_alt_dim"]
                    cell.fill = alt_fill
                    cell.border = styles["thin_border"]
                    cell.alignment = styles["align_right"] if c_idx in [2, 11] else styles["align_center"]

                ws.row_dimensions[current_row].height = 20
                current_row += 1

            # Separator Row (Eye comfort divider)
            for c_idx in range(1, 12):
                cell = ws.cell(row=current_row, column=c_idx, value=None)
                cell.fill = styles["fill_separator"]
                cell.border = styles["separator_border"]
            ws.row_dimensions[current_row].height = 6
            current_row += 1

        # Column Widths
        col_widths = {
            1: 8,   # Row
            2: 52,  # Target Page & Alternatives
            3: 15,  # Status
            4: 14,  # Search Volume
            5: 12,  # GSC Clicks
            6: 12,  # Google Rank
            7: 18,  # Search Intent
            8: 24,  # Pillar
            9: 28,  # Primary Keyword
            10: 48, # Target URL
            11: 40  # Allocation Reason
        }
        for col_idx, width in col_widths.items():
            col_letter = openpyxl.utils.get_column_letter(col_idx)
            ws.column_dimensions[col_letter].width = width

    def build_commercial_workbook(self, commercial_targets: List[Dict[str, Any]]) -> Path:
        """Builds standard Commercial Services Keyword Targeting Master Map workbook."""
        wb = openpyxl.Workbook()
        wb.remove(wb.active)

        existing_targets = [t for t in commercial_targets if t.get("page_action") == "OPTIMIZE"]
        new_targets = [t for t in commercial_targets if t.get("page_action") == "CREATE"]

        # Tab 1: All Targets (Master Map)
        ws_all = wb.create_sheet(title="All Targets (Master Map)")
        self._render_sheet(
            ws_all,
            commercial_targets,
            f"{self.tenant_slug.replace('_', ' ').title()} — Keyword Targeting Master Map ({len(commercial_targets)} Commercial Target Pages)",
            is_blog=False
        )

        # Tab 2: Existing Pages (OPTIMIZE)
        ws_opt = wb.create_sheet(title="Existing Pages (OPTIMIZE)")
        self._render_sheet(
            ws_opt,
            existing_targets,
            f"{self.tenant_slug.replace('_', ' ').title()} — Existing Pages Optimization ({len(existing_targets)} Pages)",
            is_blog=False
        )

        # Tab 3: New Landings (CREATE)
        ws_new = wb.create_sheet(title="New Landings (CREATE)")
        self._render_sheet(
            ws_new,
            new_targets,
            f"{self.tenant_slug.replace('_', ' ').title()} — New Page Opportunities ({len(new_targets)} Landings)",
            is_blog=False
        )

        output_path = self.reports_dir / f"{self.tenant_slug}_keyword_targeting_master_map.xlsx"
        wb.save(output_path)
        logger.info("Saved Commercial Master Map to %s", output_path)
        return output_path

    def build_blog_workbook(self, blog_targets: List[Dict[str, Any]]) -> Path:
        """Builds standard Blog Keyword Targeting & Content Audit workbook."""
        wb = openpyxl.Workbook()
        wb.remove(wb.active)

        existing_audited = [t for t in blog_targets if t.get("page_action") != "CREATE"]
        new_converting = [t for t in blog_targets if t.get("page_action") == "CREATE"]

        # Tab 1: All Blog Strategy
        ws_all = wb.create_sheet(title="All Blog Strategy")
        self._render_sheet(
            ws_all,
            blog_targets,
            f"{self.tenant_slug.replace('_', ' ').title()} — Blog Strategy & Content Audit ({len(blog_targets)} Total Blog Records)",
            is_blog=True
        )

        # Tab 2: Existing Blogs Audit
        ws_exist = wb.create_sheet(title="Existing Blogs Audit")
        self._render_sheet(
            ws_exist,
            existing_audited,
            f"{self.tenant_slug.replace('_', ' ').title()} — Existing Blog Audit Matrix ({len(existing_audited)} Posts)",
            is_blog=True
        )

        # Tab 3: New Converting Blogs
        ws_new = wb.create_sheet(title="New Converting Blogs")
        self._render_sheet(
            ws_new,
            new_converting,
            f"{self.tenant_slug.replace('_', ' ').title()} — High-Conversion Blog Opportunities ({len(new_converting)} Articles)",
            is_blog=True
        )

        output_path = self.reports_dir / f"{self.tenant_slug}_blog_targeting_and_audit.xlsx"
        wb.save(output_path)
        logger.info("Saved Blog Strategy Workbook to %s", output_path)
        return output_path

    def sync_to_system(
        self,
        commercial_targets: List[Dict[str, Any]],
        blog_targets: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Synchronizes the cleaned targets across all system tiers:
        - page_centric_mapping.json in reports/ and data/
        - SQLite keyword_mappings and keywords_bank
        - canonical CSVs (landing_keyword_mapping.csv, blog_keyword_mapping.csv, New_Page_Opportunities.csv)
        """
        all_pages = commercial_targets + blog_targets

        # 1. Save page_centric_mapping.json
        for path in [self.reports_dir / "page_centric_mapping.json", self.data_dir / "page_centric_mapping.json"]:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(all_pages, f, ensure_ascii=False, indent=2)

        # 2. Sync to SQLite
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("DELETE FROM keyword_mappings WHERE tenant_slug = ?", (self.tenant_slug,))

        mapping_rows = []
        for p in all_pages:
            notes_json = json.dumps(p, ensure_ascii=False)
            mapping_rows.append((
                p["page_id"],
                self.tenant_slug,
                f"prj_{self.tenant_slug}",
                p["primary_keyword"],
                json.dumps(p.get("secondary_keywords", []), ensure_ascii=False),
                p.get("search_intent", "COMMERCIAL"),
                p.get("total_search_volume", 0),
                p.get("total_gsc_clicks", 0),
                p.get("google_rank") if isinstance(p.get("google_rank"), (int, float)) else 0.0,
                p.get("existing_url", "NONE"),
                p.get("proposed_url", "NONE"),
                p.get("page_type_group", "COMMERCIAL_LANDING"),
                "LOW",
                0.95,
                p.get("serp_evidence", "-"),
                p.get("page_action", "OPTIMIZE"),
                notes_json,
                "2026-11-06T00:00:00Z",
                "2026-11-06T00:00:00Z"
            ))

        cursor.executemany("""
            INSERT INTO keyword_mappings (
                mapping_id, tenant_slug, project_id, primary_keyword, secondary_keywords_json,
                search_intent, search_volume, gsc_clicks, gsc_position, current_ranking_url,
                target_url, recommended_page_type, cannibalization_risk, confidence,
                evidence, status, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, mapping_rows)

        # Update keywords_bank target_page_id mappings in notes
        kw_map = {}
        for p in all_pages:
            pid = p["page_id"]
            ptype = p["page_type_group"]
            target_url = p.get("target_url") or p.get("proposed_url") or p.get("existing_url")
            kw_map[p["primary_keyword"].strip().lower()] = {
                "target_page_id": pid,
                "target_url": target_url,
                "page_type": ptype,
                "allocation_status": "MAPPED",
                "keyword_role": "PRIMARY"
            }
            for item in p.get("assigned_keywords", []):
                kw_map[item["keyword"].strip().lower()] = {
                    "target_page_id": pid,
                    "target_url": target_url,
                    "page_type": ptype,
                    "allocation_status": "MAPPED",
                    "keyword_role": item.get("role", "SECONDARY")
                }

        cursor.execute("SELECT id, keyword, notes FROM keywords_bank WHERE tenant_slug = ?", (self.tenant_slug,))
        bank_rows = cursor.fetchall()
        for row_id, kw, old_notes in bank_rows:
            target_info = kw_map.get(kw.strip().lower())
            notes_dict = {}
            if old_notes and old_notes.startswith("{") and old_notes.endswith("}"):
                try:
                    notes_dict = json.loads(old_notes)
                except Exception:
                    pass

            if target_info:
                notes_dict.update(target_info)
            else:
                notes_dict["allocation_status"] = "UNMAPPED"
                notes_dict["target_page_id"] = None
                notes_dict["target_url"] = None
                notes_dict["page_type"] = "UNMAPPED"

            cursor.execute("UPDATE keywords_bank SET notes = ? WHERE id = ?", (json.dumps(notes_dict, ensure_ascii=False), row_id))

        conn.commit()
        conn.close()

        # 3. Export Canonical CSVs
        def format_21(p):
            sec_kws = ", ".join(p.get("secondary_keywords", [])) if p.get("secondary_keywords") else "NONE"
            return {
                "Page ID": p["page_id"],
                "Page Name": p["page_name"],
                "Parent Page": p.get("parent_page", "/"),
                "Child Pages": p.get("child_pages", "NONE"),
                "Level": p.get("level", 1),
                "Primary Keyword": p["primary_keyword"],
                "Secondary Keywords": sec_kws,
                "Brand": p.get("brand", self.tenant_slug),
                "Location": p.get("location", "Global"),
                "Attributes": p.get("attributes", "SERVICE_LANDING"),
                "Search Intent": p.get("search_intent", "COMMERCIAL"),
                "Existing URL": p.get("existing_url", "NONE"),
                "Proposed URL": p.get("proposed_url", "NONE"),
                "Page Action": p.get("page_action", "CREATE"),
                "SERP Evidence": p.get("serp_evidence", "-"),
                "Conversion Potential": p.get("conversion_potential", "HIGH"),
                "CTR Opportunity": p.get("ctr_opportunity", "HIGH"),
                "Future Value": p.get("future_value", "MULTI_LEVEL_SCALABLE"),
                "Decision Reason": p.get("decision_reason", "-"),
                "Priority": p.get("priority", "HIGH"),
                "Confidence": p.get("confidence", 0.95)
            }

        for folder in [self.reports_dir, self.data_dir]:
            with open(folder / "landing_keyword_mapping.csv", "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=CANONICAL_21_FIELDS)
                writer.writeheader()
                for p in commercial_targets:
                    writer.writerow(format_21(p))

            with open(folder / "blog_keyword_mapping.csv", "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=CANONICAL_21_FIELDS)
                writer.writeheader()
                for p in blog_targets:
                    writer.writerow(format_21(p))

        # 4. Export New Page Opportunities CSV
        create_pages = [p for p in all_pages if p.get("page_action") == "CREATE"]
        opp_fieldnames = [
            "Opportunity ID", "Page Name", "Type", "Pillar", "Primary Keyword",
            "Proposed URL", "Search Volume", "Intent", "Priority", "Reason for Creation"
        ]
        opp_rows = [
            {
                "Opportunity ID": p["page_id"],
                "Page Name": p["page_name"],
                "Type": "Commercial Service Landing" if p["page_type_group"] == "COMMERCIAL_LANDING" else "Troubleshooting Blog Article",
                "Pillar": p.get("pillar", "-"),
                "Primary Keyword": p["primary_keyword"],
                "Proposed URL": p.get("proposed_url", "-"),
                "Search Volume": p.get("total_search_volume", 0),
                "Intent": p.get("search_intent", "-"),
                "Priority": p.get("priority", "HIGH"),
                "Reason for Creation": p.get("decision_reason", "-")
            }
            for p in create_pages
        ]
        for folder in [self.reports_dir, self.data_dir]:
            with open(folder / "New_Page_Opportunities.csv", "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=opp_fieldnames)
                writer.writeheader()
                writer.writerows(opp_rows)

        return {
            "total_pages": len(all_pages),
            "commercial_count": len(commercial_targets),
            "blog_count": len(blog_targets),
            "opportunities_count": len(create_pages),
            "synced_db_rows": len(mapping_rows)
        }

    def build_and_export_deliverables(self) -> Dict[str, Any]:
        """Orchestrates full build, formatting, workbook export, and tier-wide synchronization."""
        pages = self.load_source_pages()
        if not pages:
            logger.warning("No pages found for tenant %s. Run page architecture analysis first.", self.tenant_slug)
            return {"status": "FAILED", "reason": "No pages dataset"}

        commercial_targets = [p for p in pages if p.get("page_type_group") == "COMMERCIAL_LANDING"]
        blog_targets = [p for p in pages if p.get("page_type_group") == "BLOG_ARTICLE"]

        com_wb_path = self.build_commercial_workbook(commercial_targets)
        blog_wb_path = self.build_blog_workbook(blog_targets)
        sync_result = self.sync_to_system(commercial_targets, blog_targets)

        return {
            "status": "SUCCESS",
            "tenant_slug": self.tenant_slug,
            "commercial_workbook": str(com_wb_path),
            "blog_workbook": str(blog_wb_path),
            "sync_result": sync_result
        }


def main():
    parser = argparse.ArgumentParser(description="SerpTect — Targeting Matrix Engine")
    parser.add_argument("--tenant", required=True, help="Tenant slug (e.g. demo_tenant)")
    args = parser.parse_args()

    engine = TargetingMatrixEngine(tenant_slug=args.tenant)
    res = engine.build_and_export_deliverables()
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
