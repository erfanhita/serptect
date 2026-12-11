"""
SerpTect — FastAPI Web Application
Provides the unified REST API backend and serves the Persian RTL Web Management Dashboard.
"""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from core.db import init_database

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


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ensure database schema is verified on web startup."""
    try:
        init_database()
    except Exception:
        pass
    yield


app = FastAPI(
    title="SerpTect — Web Management Panel",
    description="Engineering-grade SEO Management & Monitoring Dashboard",
    version="1.0.0",
    lifespan=lifespan
)

# Enable CORS for local client development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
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


@app.get("/", response_class=FileResponse)
def serve_index():
    """Serves the main Persian RTL single-page dashboard."""
    index_file = TEMPLATES_DIR / "index.html"
    return FileResponse(str(index_file))


@app.get("/health")
def healthcheck():
    """Basic healthcheck endpoint."""
    return {"status": "HEALTHY", "application": "SerpTect Web UI"}
