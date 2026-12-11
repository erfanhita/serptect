"""
SerpTect — Web UI Keyword Research & Mapping API
Thin REST router delegating business logic to `KeywordQueryService`.
"""

from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from core.application.keyword_query_service import KeywordQueryService, classify_page_section

router = APIRouter(prefix="/api/v1/projects/{tenant_slug}/keywords", tags=["Keyword Research"])
_classify_page_section = classify_page_section


class PageReviewRequest(BaseModel):
    decision: str = Field(..., description="Decision: APPROVED, REJECTED, or REVISE_REQUESTED")
    feedback_notes: Optional[str] = Field(None, description="Operator feedback notes or rationale")
    decided_by: Optional[str] = Field("HUMAN_OPERATOR_WEB_UI", description="Operator identifier")


class SelectedServiceUpdateItem(BaseModel):
    service_id: str
    seo_title: Optional[str] = None
    h1: Optional[str] = None
    meta_description: Optional[str] = None


class BulkSelectedServiceUpdateRequest(BaseModel):
    items: List[SelectedServiceUpdateItem]


@router.get("/bank")
def get_keyword_bank(
    tenant_slug: str,
    min_volume: int = Query(0, ge=0),
    intent: Optional[str] = Query(None),
    allocation_status: Optional[str] = Query(None),
    page_type: Optional[str] = Query(None),
    section: Optional[str] = Query("ALL"),
    client_priority: Optional[str] = Query("ALL"),
    cluster: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(500, ge=1, le=2000),
):
    """Returns keywords from the Master Keyword Bank enriched with site section & target mapping."""
    return KeywordQueryService().get_keyword_bank(
        tenant_slug=tenant_slug,
        min_volume=min_volume if isinstance(min_volume, int) else 0,
        intent=intent if isinstance(intent, str) else None,
        allocation_status=allocation_status if isinstance(allocation_status, str) else None,
        page_type=page_type if isinstance(page_type, str) else None,
        section=section if isinstance(section, str) else "ALL",
        client_priority=client_priority if isinstance(client_priority, str) else "ALL",
        cluster=cluster if isinstance(cluster, str) else None,
        search=search if isinstance(search, str) else None,
        limit=limit if isinstance(limit, int) else 500,
    )


@router.get("/clusters")
def get_keyword_clusters(tenant_slug: str):
    """Returns topical keyword clusters for the tenant."""
    return KeywordQueryService().get_keyword_clusters(tenant_slug)


@router.get("/pages")
def get_page_centric_mapping(
    tenant_slug: str,
    page_type: Optional[str] = Query("ALL"),
    section: Optional[str] = Query("ALL"),
    client_priority: Optional[str] = Query("ALL"),
    action: Optional[str] = Query("ALL"),
    status: Optional[str] = Query("ALL"),
    pillar: Optional[str] = Query("ALL"),
    search: Optional[str] = Query(None),
    page_id: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Returns Page-Centric Mapping grouped by Target Pages."""
    return KeywordQueryService().get_page_centric_mapping(
        tenant_slug=tenant_slug,
        page_type=page_type if isinstance(page_type, str) else "ALL",
        section=section if isinstance(section, str) else "ALL",
        client_priority=client_priority if isinstance(client_priority, str) else "ALL",
        action=action if isinstance(action, str) else "ALL",
        status=status if isinstance(status, str) else "ALL",
        pillar=pillar if isinstance(pillar, str) else "ALL",
        search=search if isinstance(search, str) else None,
        page_id=page_id if isinstance(page_id, str) else None,
        limit=limit if isinstance(limit, int) else 100,
        offset=offset if isinstance(offset, int) else 0,
    )


@router.get("/pages/{page_id}")
def get_page_detail(tenant_slug: str, page_id: str):
    """Returns the complete 21-field architecture and all assigned keywords for a specific page."""
    result = KeywordQueryService().get_page_detail(tenant_slug, page_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"Page with ID '{page_id}' not found.")
    return result


@router.post("/pages/{page_id}/review")
def review_target_page(tenant_slug: str, page_id: str, req: PageReviewRequest):
    """Submits human operator approval/rejection on a Target Page."""
    try:
        return KeywordQueryService().review_target_page(
            tenant_slug=tenant_slug,
            page_id=page_id,
            decision=req.decision,
            feedback_notes=req.feedback_notes,
            decided_by=req.decided_by or "HUMAN_OPERATOR_WEB_UI",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/mappings")
def get_keyword_mappings(
    tenant_slug: str,
    status: Optional[str] = Query(None),
    cannibalization_risk: Optional[str] = Query(None),
    page_type: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=1500),
):
    """Returns Keyword-to-URL Master Mappings with cannibalization risk assessment."""
    return KeywordQueryService().get_keyword_mappings(
        tenant_slug=tenant_slug,
        status=status if isinstance(status, str) else None,
        cannibalization_risk=cannibalization_risk if isinstance(cannibalization_risk, str) else None,
        page_type=page_type if isinstance(page_type, str) else None,
        search=search if isinstance(search, str) else None,
        limit=limit if isinstance(limit, int) else 200,
    )


@router.get("/opportunities")
def get_page_opportunities(tenant_slug: str):
    """Returns identified high-value new page creation opportunities."""
    return KeywordQueryService().get_page_opportunities(tenant_slug)


@router.get("/selected-services")
def get_selected_services(
    tenant_slug: str,
    category: Optional[str] = Query("ALL"),
    search: Optional[str] = Query(None),
):
    """Returns the dedicated dataset for the 30 core services selected from site menu."""
    return KeywordQueryService().get_selected_services(
        tenant_slug=tenant_slug,
        category=category if isinstance(category, str) else "ALL",
        search=search if isinstance(search, str) else None,
    )


@router.post("/selected-services/save")
def save_selected_services_titles(tenant_slug: str, req: BulkSelectedServiceUpdateRequest):
    """Saves operator customized SEO Titles, H1 tags, and Meta Descriptions for selected services."""
    try:
        return KeywordQueryService().save_selected_services_titles(tenant_slug, req.items)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/cannibalization")
def get_cannibalization_warnings(tenant_slug: str):
    """Returns detected keyword cannibalization warnings."""
    return KeywordQueryService().get_cannibalization_warnings(tenant_slug)


@router.get("/architecture")
def get_page_architecture(tenant_slug: str):
    """Returns the full canonical 21-field Page Architecture mapping."""
    return KeywordQueryService().get_page_architecture(tenant_slug)
