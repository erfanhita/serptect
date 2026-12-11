"""
SerpTect — URL Migration Master Multi-Sheet Persian RTL Excel Exporter (.xlsx)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.url_manager.exporters.common import (
    DEFAULT_FONT,
    SECTION_SHORT_FA,
    SECTION_SORT_ORDER,
    clean_dev_server_rules,
    file_prefix,
    format_old_path_display,
    http_code_label,
    sorted_new_pages_for_dev,
    sorted_redirects_for_dev,
    tenant_reports_dir,
)
from core.url_manager.migration_engine import load_tenant_url_migration


def _style_sheet_rtl(ws) -> None:
    ws.views.sheetView[0].rightToLeft = True


def _apply_header_style(ws, row_idx: int, col_count: int, fill_hex: str = "1E293B") -> None:
    fill = PatternFill(start_color=fill_hex, end_color=fill_hex, fill_type="solid")
    font = Font(name=DEFAULT_FONT, size=10, bold=True, color="FFFFFF")
    align = Alignment(horizontal="right", vertical="center", wrap_text=True)
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    ws.row_dimensions[row_idx].height = 28
    for c in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = fill
        cell.font = font
        cell.alignment = align
        cell.border = border


def _style_data_row(
    ws,
    row_idx: int,
    col_count: int,
    ltr_cols: set[int],
    badge_col: Optional[int] = None,
    badge_val: str = "",
    extra_badges: Optional[Dict[int, str]] = None,
) -> None:
    thin = Side(style="thin", color="E2E8F0")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    alt_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    badge_fills = {
        "301": ("DBEAFE", "1D4ED8"),
        "200": ("D1FAE5", "047857"),
        "410": ("FEE2E2", "B91C1C"),
        "404": ("FEF3C7", "B45309"),
        "301→404": ("FEE2E2", "B91C1C"),
        "Migrated": ("D1FAE5", "047857"),
        "New": ("DBEAFE", "1D4ED8"),
    }
    badge_map: Dict[int, str] = {}
    if badge_col and badge_val:
        badge_map[badge_col] = badge_val
    if extra_badges:
        badge_map.update(extra_badges)
    for c in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.border = border
        if c in ltr_cols:
            cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            cell.font = Font(name="Consolas", size=9.5, color="0F172A")
        else:
            cell.alignment = Alignment(horizontal="right", vertical="center", wrap_text=True)
            cell.font = Font(name=DEFAULT_FONT, size=9.5, color="0F172A")
        if row_idx % 2 == 1:
            cell.fill = alt_fill
        if c in badge_map and badge_map[c] in badge_fills:
            bg, fg = badge_fills[badge_map[c]]
            cell.fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")
            cell.font = Font(name=DEFAULT_FONT, size=9, bold=True, color=fg)
            cell.alignment = Alignment(horizontal="center", vertical="center")


def export_url_migration_xlsx(
    tenant_slug: str,
    data: Optional[Dict[str, Any]] = None,
    workspace_root: Optional[Path] = None,
) -> Path:
    data = data or load_tenant_url_migration(tenant_slug, workspace_root=workspace_root)
    if not data:
        raise FileNotFoundError(f"URL migration dataset not found for tenant '{tenant_slug}'")

    rep_dir = tenant_reports_dir(tenant_slug, workspace_root=workspace_root)
    out_path = rep_dir / f"{file_prefix(tenant_slug)}_URL_Migration_Master.xlsx"

    wb = Workbook()
    domain = data["domain"].rstrip("/")
    sorted_red = sorted_redirects_for_dev(data["redirect_map"])
    sorted_new = sorted_new_pages_for_dev(data["new_pages"])

    # Sheet 1: Developer Execution Redirect Table
    ws1 = wb.active
    ws1.title = "01_Execution_Redirects"
    _style_sheet_rtl(ws1)
    h1 = ["#", "Section", "Old URL", "Encoded Path", "Live Status", "New HTTP Code", "New URL"]
    for c, h in enumerate(h1, 1):
        ws1.cell(row=1, column=c, value=h)
    _apply_header_style(ws1, 1, len(h1), "1E293B")
    for idx, r in enumerate(sorted_red, start=2):
        code = http_code_label(r["http_action"])
        live_code = str(r.get("live_http_label") or "200")
        old_path_disp = format_old_path_display(r["source_path"])
        new_disp = r["target_path"] if code != "410" else "410 GONE"
        vals = [
            idx - 1,
            SECTION_SHORT_FA.get(r["target_section"], r["target_section"]),
            f"{domain}{old_path_disp}",
            r["source_encoded_path"],
            live_code,
            code,
            f"{domain}{new_disp}" if code != "410" else "410 GONE",
        ]
        for c, v in enumerate(vals, 1):
            ws1.cell(row=idx, column=c, value=v)
        _style_data_row(ws1, idx, len(h1), ltr_cols={1, 3, 4, 5, 6, 7}, extra_badges={5: live_code, 6: code})
    ws1.freeze_panes = "A2"
    ws1.auto_filter.ref = f"A1:{get_column_letter(len(h1))}{len(sorted_red) + 1}"
    for col_i, w in enumerate([8, 13, 52, 40, 13, 13, 48], 1):
        ws1.column_dimensions[get_column_letter(col_i)].width = w

    # Sheet 2: New Pages to Create
    ws2 = wb.create_sheet("02_New_Pages")
    _style_sheet_rtl(ws2)
    h2 = ["#", "Section / Template", "Page Name", "New URL", "Parent Path"]
    for c, h in enumerate(h2, 1):
        ws2.cell(row=1, column=c, value=h)
    _apply_header_style(ws2, 1, len(h2), "047857")
    for idx, np in enumerate(sorted_new, start=2):
        vals = [
            idx - 1,
            SECTION_SHORT_FA.get(np["target_section"], np["target_section"]),
            np["page_name"],
            f"{domain}{np['target_path']}",
            np["parent_new_path"] or "/",
        ]
        for c, v in enumerate(vals, 1):
            ws2.cell(row=idx, column=c, value=v)
        _style_data_row(ws2, idx, len(h2), ltr_cols={1, 4, 5})
    ws2.freeze_panes = "A2"
    ws2.auto_filter.ref = f"A1:{get_column_letter(len(h2))}{len(sorted_new) + 1}"
    for col_i, w in enumerate([8, 15, 42, 52, 34], 1):
        ws2.column_dimensions[get_column_letter(col_i)].width = w

    # Sheet 3: Complete New Site URLs (Sitemap 200)
    ws3 = wb.create_sheet("03_Final_Sitemap_200")
    _style_sheet_rtl(ws3)
    h3 = ["#", "Section", "Origin", "Page Name", "Final URL (HTTP 200)", "Parent Path"]
    for c, h in enumerate(h3, 1):
        ws3.cell(row=1, column=c, value=h)
    _apply_header_style(ws3, 1, len(h3), "1D4ED8")
    bp_sorted = sorted(
        data["target_site_blueprint"],
        key=lambda x: (SECTION_SORT_ORDER.get(x.get("target_section", ""), 9), int(x.get("architecture_level") or 0), x.get("target_path", "")),
    )
    for idx, bp in enumerate(bp_sorted, start=2):
        orig_lbl = "Migrated" if bp["origin"] == "MIGRATED_EXISTING" else "New"
        vals = [
            idx - 1,
            SECTION_SHORT_FA.get(bp["target_section"], bp["target_section"]),
            orig_lbl,
            bp["page_name"],
            bp["target_url"],
            bp["parent_new_path"] or "/",
        ]
        for c, v in enumerate(vals, 1):
            ws3.cell(row=idx, column=c, value=v)
        _style_data_row(ws3, idx, len(h3), ltr_cols={1, 5, 6}, badge_col=3, badge_val=orig_lbl)
    ws3.freeze_panes = "A2"
    ws3.auto_filter.ref = f"A1:{get_column_letter(len(h3))}{len(bp_sorted) + 1}"
    for col_i, w in enumerate([8, 14, 12, 42, 52, 34], 1):
        ws3.column_dimensions[get_column_letter(col_i)].width = w

    # Sheet 4: Global Server Rules
    ws4 = wb.create_sheet("04_Server_Rules")
    _style_sheet_rtl(ws4)
    h4 = ["HTTP Code", "Source Pattern", "Target / Behavior", "Implementation Note"]
    for c, h in enumerate(h4, 1):
        ws4.cell(row=1, column=c, value=h)
    _apply_header_style(ws4, 1, len(h4), "B45309")
    for idx, sr in enumerate(clean_dev_server_rules(data), start=2):
        for c, v in enumerate(sr, 1):
            ws4.cell(row=idx, column=c, value=v)
        _style_data_row(ws4, idx, len(h4), ltr_cols={1, 2, 3}, badge_col=1, badge_val=sr[0])
    for col_i, w in enumerate([12, 54, 34, 62], 1):
        ws4.column_dimensions[get_column_letter(col_i)].width = w

    wb.save(str(out_path))
    return out_path
