"""
SerpTect — Web UI Deliverable Reports API
Exposes generated markdown & HTML reports, version history, and diff comparison.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import FileResponse
from core.application import ReportingUseCases
from core.security.path_guard import PathGuard

router = APIRouter(prefix="/api/v1/projects/{tenant_slug}/reports", tags=["Reports"])


@router.get("")
def list_reports(tenant_slug: str):
    """Lists all deliverable reports and documents available for the tenant."""
    reports_dir = Path.cwd() / "tenants" / tenant_slug / "reports"
    if not reports_dir.exists():
        return {
            "status": "SUCCESS",
            "tenant_slug": tenant_slug,
            "total_reports": 0,
            "reports": []
        }

    reports = []
    for f in reports_dir.iterdir():
        if f.is_file() and f.suffix.lower() in [".md", ".html", ".csv", ".json", ".txt", ".xlsx"]:
            stat = f.stat()
            reports.append({
                "filename": f.name,
                "extension": f.suffix.lower(),
                "size_bytes": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
                "path": str(f.relative_to(Path.cwd()))
            })

    # Sort newest modified first
    reports.sort(key=lambda x: x["modified_at"], reverse=True)

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "total_reports": len(reports),
        "reports": reports
    }


@router.get("/view")
def view_report(tenant_slug: str, filename: str = Query(..., description="Report filename")):
    """Safely retrieves full text content of a deliverable report."""
    reports_dir = (Path.cwd() / "tenants" / tenant_slug / "reports").resolve()
    target_file = (reports_dir / filename).resolve()

    # Enforce path security
    try:
        guard = PathGuard(workspace_root=Path.cwd())
        guard.validate_tenant_access(str(target_file), active_tenant_slug=tenant_slug, is_write=False)
    except Exception as e:
        raise HTTPException(status_code=403, detail=f"Access denied: {str(e)}")

    if not target_file.exists() or not target_file.is_file():
        raise HTTPException(status_code=404, detail=f"Report '{filename}' not found.")

    try:
        content = target_file.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        content = target_file.read_text(encoding="utf-8-sig", errors="replace")

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "filename": filename,
        "extension": target_file.suffix.lower(),
        "size_bytes": target_file.stat().st_size,
        "line_count": len(content.splitlines()),
        "content": content
    }


@router.get("/download")
def download_report(tenant_slug: str, filename: str = Query(..., description="Report filename to download")):
    """Safely serves deliverable file for browser download."""
    reports_dir = (Path.cwd() / "tenants" / tenant_slug / "reports").resolve()
    target_file = (reports_dir / filename).resolve()

    # Enforce path security
    try:
        guard = PathGuard(workspace_root=Path.cwd())
        guard.validate_tenant_access(str(target_file), active_tenant_slug=tenant_slug, is_write=False)
    except Exception as e:
        raise HTTPException(status_code=403, detail=f"Access denied: {str(e)}")

    if not target_file.exists() or not target_file.is_file():
        raise HTTPException(status_code=404, detail=f"Report '{filename}' not found.")

    media_type = "application/octet-stream"
    suf = target_file.suffix.lower()
    if suf == ".html":
        media_type = "text/html; charset=utf-8"
    elif suf == ".md":
        media_type = "text/markdown; charset=utf-8"
    elif suf == ".csv":
        media_type = "text/csv; charset=utf-8"
    elif suf == ".txt":
        media_type = "text/plain; charset=utf-8"
    elif suf == ".xlsx":
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    return FileResponse(
        path=str(target_file),
        filename=target_file.name,
        media_type=media_type
    )


@router.get("/versions")
def list_report_versions(tenant_slug: str):
    """Returns versioned deliverable snapshots."""
    r_uc = ReportingUseCases()
    return r_uc.list_report_versions(tenant_slug)


@router.get("/diff")
def compare_versions(tenant_slug: str, v1: str = Query(...), v2: str = Query(...)):
    """Computes line-by-line diff between two report versions."""
    r_uc = ReportingUseCases()
    diff_res = r_uc.compare_report_versions(tenant_slug, v1, v2)
    return diff_res
