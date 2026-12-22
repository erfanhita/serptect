"""
SerpTect — Content Briefs Hub & Writer DOCX Export API
Provides categorized content briefs (Articles, Core Services/Products, Brands, Category+Brand, Landing Pages)
with full in-UI viewing (no download required) and writer-tailored v3.0 monochrome RTL .docx generation.
"""

from __future__ import annotations

import io
import json
import re
import urllib.parse
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, Response

import core.content.brief_docx_builder as brief_docx_builder
from core.content.brief_docx_builder import build_writer_brief_docx
from core.security.path_guard import PathGuard

router = APIRouter(prefix="/api/v1/projects/{tenant_slug}/content-briefs", tags=["Content Briefs"])

BRIEF_CATEGORIES = [
    {
        "key": "articles",
        "label_en": "Articles & Blog",
        "label_fa": "مقالات و وبلاگ",
        "description": "بریف‌های محتوایی برای نگارش و به‌روزرسانی مقالات و راهنماهای وبلاگ",
        "description_en": "Content briefs for writing and updating editorial articles and guides",
    },
    {
        "key": "devices",
        "label_en": "Core Products & Services",
        "label_fa": "خدمات و محصولات اصلی",
        "description": "بریف‌های لندینگ و صفحات تجاری برای خدمات، ستون‌های تخصصی و محصولات اصلی",
        "description_en": "Content briefs for core commercial and service landing pages",
    },
    {
        "key": "brands",
        "label_en": "Collections / Hubs",
        "label_fa": "هاب موضوعی و مجموعه‌ها",
        "description": "بریف‌های صفحات هاب، دسته‌بندی یا مجموعه‌های اصلی سایت",
        "description_en": "Content briefs for hub, collection, or brand category pages",
    },
    {
        "key": "device_brands",
        "label_en": "Sub-category Pages",
        "label_fa": "زیرمجموعه و ترکیب‌ها",
        "description": "بریف‌های صفحات فرود ترکیبی و زیرمجموعه‌های تخصصی",
        "description_en": "Content briefs for combined sub-category or attribute landing pages",
    },
    {
        "key": "landings",
        "label_en": "Landing & Core Pages",
        "label_fa": "صفحات پایه و فرود",
        "description": "صفحات معرفی، درباره ما، تماس با ما، نمونه‌کارها و لندینگ‌های تبدیلی",
        "description_en": "Core brand pages, case studies, about/contact, and conversion landings",
    },
]

VALID_CATEGORY_KEYS = {c["key"] for c in BRIEF_CATEGORIES}


def _safe_tenant_briefs_dir(tenant_slug: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", tenant_slug):
        raise HTTPException(status_code=400, detail="Invalid tenant slug")
    target = Path.cwd() / "tenants" / tenant_slug / "content_briefs"
    guard = PathGuard(workspace_root=Path.cwd())
    try:
        return guard.validate_tenant_access(str(target), active_tenant_slug=tenant_slug, is_write=False)
    except Exception as exc:
        raise HTTPException(status_code=403, detail=f"Access denied: {exc}")


def _safe_brief_file(tenant_slug: str, brief_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", brief_id):
        raise HTTPException(status_code=400, detail="Invalid brief ID")
    briefs_dir = _safe_tenant_briefs_dir(tenant_slug)
    target = briefs_dir / f"{brief_id}.json"
    guard = PathGuard(workspace_root=Path.cwd())
    try:
        resolved = guard.validate_tenant_access(str(target), active_tenant_slug=tenant_slug, is_write=False)
    except Exception as exc:
        raise HTTPException(status_code=403, detail=f"Access denied: {exc}")
    if not resolved.exists() or not resolved.is_file():
        raise HTTPException(status_code=404, detail=f"Content brief '{brief_id}' not found.")
    return resolved


def _load_brief_json(brief_path: Path) -> Dict[str, Any]:
    try:
        return json.loads(brief_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to parse brief JSON: {exc}")


def _exports_dir(tenant_slug: str) -> Path:
    briefs_dir = _safe_tenant_briefs_dir(tenant_slug)
    target = briefs_dir / "exports"
    guard = PathGuard(workspace_root=Path.cwd())
    try:
        return guard.validate_tenant_access(str(target), active_tenant_slug=tenant_slug, is_write=True)
    except Exception as exc:
        raise HTTPException(status_code=403, detail=f"Access denied: {exc}")


def _is_landing_brief(data: Dict[str, Any]) -> bool:
    return bool(data.get("landing_brief") or (data.get("category") or "articles") != "articles")


def _docx_filename_for_brief(data: Dict[str, Any], brief_id: str) -> str:
    """Returns exact SEO Title-based .docx filename."""
    if _is_landing_brief(data):
        lb = data.get("landing_brief") or data.get("writer_brief") or {}
        ident = lb.get("page_identity") or lb.get("page_facts") or {}
        raw_title = ident.get("seo_title") or data.get("title") or brief_id
    else:
        wb = data.get("writer_brief") or {}
        pf = wb.get("page_facts") or {}
        seo_meta = wb.get("seo_metadata") or {}
        raw_title = pf.get("seo_title") or seo_meta.get("seo_title") or data.get("title") or brief_id

    # Keep exact title text; strip only path separators / control chars / leading dots for OS & traversal safety
    safe_title = re.sub(r"[/\\\x00\r\n\t]+", " ", str(raw_title or "")).strip()
    safe_title = re.sub(r"\s{2,}", " ", safe_title).lstrip(".")
    if not safe_title:
        safe_title = brief_id
    return f"{safe_title}.docx"


def _docx_path_for_brief(tenant_slug: str, brief_id: str, data: Dict[str, Any]) -> Path:
    exp_dir = _exports_dir(tenant_slug)
    filename = _docx_filename_for_brief(data, brief_id)
    target = exp_dir / filename
    guard = PathGuard(workspace_root=Path.cwd())
    try:
        return guard.validate_tenant_access(str(target), active_tenant_slug=tenant_slug, is_write=True)
    except Exception as exc:
        raise HTTPException(status_code=403, detail=f"Access denied: {exc}")


@router.get("")
def list_content_briefs(
    tenant_slug: str,
    category: Optional[str] = Query("ALL", description="ALL, articles, devices, brands, device_brands, landings"),
    search: Optional[str] = Query(None, description="Search keyword in title, primary keyword, or URL"),
):
    """Lists content briefs grouped by page category for the active tenant."""
    briefs_dir = _safe_tenant_briefs_dir(tenant_slug)
    all_briefs: List[Dict[str, Any]] = []

    if briefs_dir.exists():
        for json_file in sorted(briefs_dir.glob("*.json")):
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
            except Exception:
                continue
            brief_id = data.get("brief_id") or json_file.stem
            is_landing = _is_landing_brief(data)
            docx_filename = _docx_filename_for_brief(data, brief_id)
            docx_file = briefs_dir / "exports" / docx_filename
            metrics = data.get("metrics_snapshot") or {}

            if is_landing:
                landing_b = data.get("landing_brief") or data.get("writer_brief") or {}
                identity = landing_b.get("page_identity") or landing_b.get("page_facts") or {}
                primary_kw = identity.get("primary_keyword") or landing_b.get("primary_keyword") or ""
                sec_kws = identity.get("secondary_keywords") or landing_b.get("secondary_keywords") or []
                wc_target = identity.get("total_word_count") or identity.get("content_density_rule") or ""
                brief_std = landing_b.get("brief_standard_version") or "landing-2.1"
            else:
                writer_b = data.get("writer_brief") or {}
                primary_kw = writer_b.get("primary_keyword") or ""
                sec_kws = writer_b.get("secondary_keywords") or []
                wc_target = (writer_b.get("word_count") or {}).get("target_range") or ""
                brief_std = writer_b.get("writer_standard_version") or "3.0"

            all_briefs.append({
                "brief_id": brief_id,
                "category": data.get("category") or "articles",
                "category_label_fa": data.get("category_label_fa") or "Articles & Blog",
                "brief_type": data.get("brief_type") or "UPDATE",
                "brief_type_label_fa": data.get("brief_type_label_fa") or "Content Update",
                "brief_standard_version": brief_std,
                "priority": data.get("priority") or "HIGH",
                "status": data.get("status") or ("READY_FOR_LANDING" if is_landing else "READY_FOR_WRITER"),
                "status_label_fa": data.get("status_label_fa") or ("Ready for Landing" if is_landing else "Ready for Writer"),
                "title": data.get("title") or primary_kw or brief_id,
                "target_url": data.get("target_url") or "",
                "primary_keyword": primary_kw,
                "secondary_keywords_count": len(sec_kws),
                "word_count_target": wc_target,
                "impressions_16m": metrics.get("gsc_impressions_16m", 0),
                "clicks_16m": metrics.get("gsc_clicks_16m", 0),
                "avg_position": metrics.get("gsc_avg_position"),
                "ctr_pct": metrics.get("gsc_ctr_pct"),
                "updated_at": data.get("updated_at") or "",
                "data_provenance": data.get("data_provenance") or ["FIRST_PARTY_MEASURED"],
                "docx_generated": docx_file.exists(),
                "docx_filename": docx_filename,
                "download_docx_url": f"/api/v1/projects/{tenant_slug}/content-briefs/{brief_id}/download-docx",
            })

    priority_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    all_briefs.sort(
        key=lambda b: (
            priority_order.get(str(b.get("priority") or "").upper(), 2),
            -(int(b.get("impressions_16m") or 0)),
            str(b.get("brief_id") or ""),
        )
    )

    category_counts = {c["key"]: 0 for c in BRIEF_CATEGORIES}
    for item in all_briefs:
        cat_k = item["category"]
        if cat_k in category_counts:
            category_counts[cat_k] += 1

    categories_payload = [
        {**c, "count": category_counts.get(c["key"], 0)}
        for c in BRIEF_CATEGORIES
    ]

    filtered = all_briefs
    cat_filter = (category or "ALL").strip()
    if cat_filter and cat_filter.upper() != "ALL":
        if cat_filter not in VALID_CATEGORY_KEYS:
            raise HTTPException(status_code=400, detail=f"Invalid category '{cat_filter}'")
        filtered = [b for b in filtered if b["category"] == cat_filter]

    if search and search.strip():
        q = search.strip().lower()
        filtered = [
            b for b in filtered
            if q in (b["title"] or "").lower()
            or q in (b["primary_keyword"] or "").lower()
            or q in (b["target_url"] or "").lower()
        ]

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "data_provenance": "FIRST_PARTY_MEASURED",
        "total_briefs": len(all_briefs),
        "filtered_count": len(filtered),
        "categories": categories_payload,
        "briefs": filtered,
    }


def _ensure_fresh_docx(tenant_slug: str, brief_path: Path, data: Dict[str, Any], brief_id: str) -> Path:
    """Ensures the exported .docx exists and is newer than both the brief JSON and the DOCX builder module."""
    out_path = _docx_path_for_brief(tenant_slug, brief_id, data)
    builder_mtime = Path(brief_docx_builder.__file__).stat().st_mtime
    source_mtime = max(brief_path.stat().st_mtime, builder_mtime)
    if not out_path.exists() or out_path.stat().st_mtime < source_mtime:
        build_writer_brief_docx(data, out_path)
    return out_path


@router.get("/download-all-docx")
def download_all_briefs_zip(
    tenant_slug: str,
    category: Optional[str] = Query("ALL", description="ALL, articles, devices, brands, device_brands, landings"),
    search: Optional[str] = Query(None, description="Optional search filter matching the active list view"),
):
    """Packages all matching writer .docx files (by category or ALL) into a single ZIP archive."""
    briefs_dir = _safe_tenant_briefs_dir(tenant_slug)
    cat_filter = (category or "ALL").strip()
    is_all = not cat_filter or cat_filter.upper() == "ALL"
    if not is_all and cat_filter not in VALID_CATEGORY_KEYS:
        raise HTTPException(status_code=400, detail=f"Invalid category '{cat_filter}'")

    cat_labels = {c["key"]: (c.get("label_en") or c["label_fa"]) for c in BRIEF_CATEGORIES}
    priority_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    matched_records: List[Dict[str, Any]] = []
    q = search.strip().lower() if (search and search.strip()) else ""

    if briefs_dir.exists():
        for json_file in sorted(briefs_dir.glob("*.json")):
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
            except Exception:
                continue
            brief_cat = str(data.get("category") or "articles").strip()
            if not is_all and brief_cat != cat_filter:
                continue

            brief_id = data.get("brief_id") or json_file.stem
            is_landing = _is_landing_brief(data)
            if is_landing:
                lb = data.get("landing_brief") or data.get("writer_brief") or {}
                ident = lb.get("page_identity") or lb.get("page_facts") or {}
                primary_kw = ident.get("primary_keyword") or lb.get("primary_keyword") or ""
            else:
                wb = data.get("writer_brief") or {}
                primary_kw = wb.get("primary_keyword") or ""

            title_val = data.get("title") or primary_kw or brief_id
            url_val = data.get("target_url") or ""
            if q and (q not in title_val.lower() and q not in primary_kw.lower() and q not in url_val.lower()):
                continue

            metrics = data.get("metrics_snapshot") or {}
            matched_records.append({
                "brief_id": brief_id,
                "brief_path": json_file,
                "data": data,
                "category": brief_cat,
                "priority": str(data.get("priority") or "HIGH").upper(),
                "impressions": int(metrics.get("gsc_impressions_16m") or 0),
            })

    if not matched_records:
        raise HTTPException(status_code=404, detail="No content briefs found for download in this category.")

    matched_records.sort(
        key=lambda r: (
            priority_order.get(r["priority"], 2),
            -r["impressions"],
            r["brief_id"],
        )
    )

    buf = io.BytesIO()
    seen_arcnames = set()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rec in matched_records:
            out_path = _ensure_fresh_docx(tenant_slug, rec["brief_path"], rec["data"], rec["brief_id"])
            if is_all:
                folder_name = cat_labels.get(rec["category"], rec["category"])
                arcname = f"{folder_name}/{out_path.name}"
            else:
                arcname = out_path.name

            if arcname in seen_arcnames:
                stem = arcname[:-5] if arcname.endswith(".docx") else arcname
                suffix_n = 2
                while f"{stem}_{suffix_n}.docx" in seen_arcnames:
                    suffix_n += 1
                arcname = f"{stem}_{suffix_n}.docx"
            seen_arcnames.add(arcname)
            zf.write(out_path, arcname=arcname)

    zip_bytes = buf.getvalue()
    count = len(matched_records)
    if is_all:
        utf8_zip_name = f"All Content Briefs ({count} files).zip"
        ascii_zip_name = f"{tenant_slug}_all_content_briefs.zip"
    else:
        cat_label = cat_labels.get(cat_filter, cat_filter)
        utf8_zip_name = f"{cat_label} Briefs ({count} files).zip"
        ascii_zip_name = f"{tenant_slug}_{cat_filter}_briefs.zip"

    encoded_name = urllib.parse.quote(utf8_zip_name, safe="")
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{ascii_zip_name}"; filename*=UTF-8\'\'{encoded_name}',
            "X-Briefs-Count": str(count),
            "Access-Control-Expose-Headers": "Content-Disposition, X-Briefs-Count",
        },
    )


@router.get("/{brief_id}")
def get_content_brief_detail(tenant_slug: str, brief_id: str):
    """Returns full structured brief (SEO Analysis + Execution Brief) for direct in-UI reading."""
    brief_path = _safe_brief_file(tenant_slug, brief_id)
    data = _load_brief_json(brief_path)
    docx_file = _docx_path_for_brief(tenant_slug, brief_id, data)

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "brief": data,
        "docx_generated": docx_file.exists(),
        "docx_filename": docx_file.name,
        "docx_size_bytes": docx_file.stat().st_size if docx_file.exists() else 0,
        "download_docx_url": f"/api/v1/projects/{tenant_slug}/content-briefs/{brief_id}/download-docx",
    }


@router.post("/{brief_id}/generate-docx")
def generate_writer_brief_docx(tenant_slug: str, brief_id: str):
    """Generates (or regenerates) the deliverable RTL .docx file on disk."""
    brief_path = _safe_brief_file(tenant_slug, brief_id)
    data = _load_brief_json(brief_path)
    out_path = _docx_path_for_brief(tenant_slug, brief_id, data)

    build_writer_brief_docx(data, out_path)
    stat = out_path.stat()

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "brief_id": brief_id,
        "filename": out_path.name,
        "size_bytes": stat.st_size,
        "generated_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        "download_url": f"/api/v1/projects/{tenant_slug}/content-briefs/{brief_id}/download-docx",
    }


@router.get("/{brief_id}/download-docx")
def download_writer_brief_docx(tenant_slug: str, brief_id: str):
    """Serves the deliverable .docx file, building it automatically if missing or stale."""
    brief_path = _safe_brief_file(tenant_slug, brief_id)
    data = _load_brief_json(brief_path)
    out_path = _ensure_fresh_docx(tenant_slug, brief_path, data, brief_id)

    return FileResponse(
        path=str(out_path),
        filename=out_path.name,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
