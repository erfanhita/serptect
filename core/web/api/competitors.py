"""
SerpTect — Web UI Competitors API
Exposes competitor market profiles, content gap analysis, and BM25 required entity extraction.
"""

import csv
from pathlib import Path
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from core.application import ContentUseCases

router = APIRouter(prefix="/api/v1/projects/{tenant_slug}/competitors", tags=["Competitors"])


class AnalyzeKeywordRequest(BaseModel):
    keyword: str = Field(..., description="Target keyword to extract competitor headings & BM25 entities")
    cluster_id: Optional[str] = Field(None, description="Optional cluster identifier")


@router.get("")
def list_competitors(tenant_slug: str):
    """Returns competitive landscape and content gap audit for tenant."""
    comp_csv = Path.cwd() / "tenants" / tenant_slug / "data" / "Competitor_Analysis.csv"

    competitors = []
    if comp_csv.exists():
        with open(comp_csv, mode="r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            competitors = list(reader)

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "data_provenance": "FIELD_OBSERVED",
        "total_competitors": len(competitors),
        "competitors": competitors
    }


@router.post("/analyze-keyword")
def analyze_keyword_competition(tenant_slug: str, req: AnalyzeKeywordRequest):
    """
    Extracts competitor headings H1-H6, publication dates, and ranks BM25 entities
    for the given target keyword using Trafilatura and BM25s.
    """
    c_uc = ContentUseCases()
    brief = c_uc.generate_content_brief(
        client_slug=tenant_slug,
        target_keyword=req.keyword,
        cluster_id=req.cluster_id
    )

    return {
        "status": "SUCCESS",
        "tenant_slug": tenant_slug,
        "data_provenance": "FIELD_OBSERVED",
        "brief": brief
    }

