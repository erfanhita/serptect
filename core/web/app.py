"""
SerpTect — FastAPI Web Application
Provides the unified REST API backend and serves the bilingual (EN LTR / FA RTL) Web Management Dashboard.
Defaults to English (en / LTR) unless overridden via SERPTECT_DEFAULT_LANG=fa.
"""

import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware

from core.db import init_database
from core.db.connection import _is_test_environment
from core.db.migration import sync_registry_to_db

# Import routers
from core.web.api.dashboard import router as dashboard_router
from core.web.api.projects import router as projects_router
from core.web.api.seo_overview import router as seo_overview_router
from core.web.api.keywords import router as keywords_router
from core.web.api.technical import router as technical_router
from core.web.api.competitors import router as competitors_router
from core.web.api.workflows import router as workflows_router
from core.web.api.reports import router as reports_router
from core.web.api.approvals import router as approvals_router
from core.web.api.ai_operations import router as ai_operations_router
from core.web.api.logs import router as logs_router
from core.web.api.integrations import router as integrations_router
from core.web.api.system_health import router as system_health_router
from core.web.api.tasks import router as tasks_router
from core.web.api.article_audit import router as article_audit_router
from core.web.api.content_briefs import router as content_briefs_router
from core.web.api.gsc_analytics import router as gsc_analytics_router
from core.web.api.url_manager import router as url_manager_router
from core.web.api.seo_tools import router as seo_tools_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ensure database schema and CLI-registered tenants are synced on web startup."""
    try:
        if not _is_test_environment():
            init_database()
            sync_registry_to_db()
    except Exception:
        pass
    yield


app = FastAPI(
    title="SerpTect — Web Management Panel",
    description="Engineering-grade SEO Management & Monitoring Dashboard",
    version="1.1.0",
    lifespan=lifespan
)

# Restrict CORS to localhost by default; override via SERPTECT_CORS_ORIGINS (comma-separated)
_cors_env = os.getenv("SERPTECT_CORS_ORIGINS", "").strip()
_cors_origins = (
    [o.strip() for o in _cors_env.split(",") if o.strip()]
    if _cors_env
    else ["http://127.0.0.1:8000", "http://localhost:8000", "http://127.0.0.1:8080", "http://localhost:8080"]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=None if _cors_env else r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

# Mount static assets
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Register API Routers
app.include_router(dashboard_router)
app.include_router(projects_router)
app.include_router(seo_overview_router)
app.include_router(keywords_router)
app.include_router(technical_router)
app.include_router(competitors_router)
app.include_router(workflows_router)
app.include_router(reports_router)
app.include_router(approvals_router)
app.include_router(ai_operations_router)
app.include_router(logs_router)
app.include_router(integrations_router)
app.include_router(system_health_router)
app.include_router(tasks_router)
app.include_router(article_audit_router)
app.include_router(content_briefs_router)
app.include_router(gsc_analytics_router)
app.include_router(url_manager_router)
app.include_router(seo_tools_router)


SUPPORTED_UI_LANGS = ("en", "fa")


def get_default_ui_lang() -> str:
    """Resolve default UI language from SERPTECT_DEFAULT_LANG (defaults to 'en')."""
    raw = os.getenv("SERPTECT_DEFAULT_LANG", "en").strip().lower()
    if raw in ("fa", "fa-ir", "persian"):
        return "fa"
    return "en"


@app.get("/api/v1/ui-config")
def get_ui_config():
    """Returns Web UI internationalization defaults."""
    default_lang = get_default_ui_lang()
    return {
        "status": "SUCCESS",
        "default_lang": default_lang,
        "default_dir": "rtl" if default_lang == "fa" else "ltr",
        "supported_langs": list(SUPPORTED_UI_LANGS),
    }


@app.get("/", response_class=HTMLResponse)
def serve_index(lang: Optional[str] = Query(default=None)):
    """Serves the bilingual single-page dashboard (defaults to English LTR)."""
    index_file = TEMPLATES_DIR / "index.html"
    html = index_file.read_text(encoding="utf-8")

    default_lang = get_default_ui_lang()
    if lang and lang.strip().lower() in ("en", "fa"):
        effective_lang = lang.strip().lower()
    else:
        effective_lang = default_lang

    effective_dir = "rtl" if effective_lang == "fa" else "ltr"
    html = re.sub(
        r"<html\b[^>]*>",
        f'<html lang="{effective_lang}" dir="{effective_dir}" data-theme="light" data-default-lang="{default_lang}">',
        html,
        count=1,
        flags=re.IGNORECASE,
    )
    return HTMLResponse(content=html, media_type="text/html; charset=utf-8")


@app.get("/health")
def healthcheck():
    """Basic healthcheck endpoint."""
    return {
        "status": "HEALTHY",
        "application": "SerpTect Web UI",
        "default_lang": get_default_ui_lang(),
        "supported_langs": list(SUPPORTED_UI_LANGS),
    }
