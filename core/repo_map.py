"""
SerpTect — Lightweight Repository Index & Architecture Map
Provides instantaneous reference for agents without recursively scanning directories.
"""

from typing import Dict, List, Any

REPO_INDEX = {
    "core": {
        "description": "Deterministic Python SEO core and domain logic",
        "modules": {
            "core/application": "Application Use Cases & Query/Audit/GSC/Health Services (keyword_query_service, tag_audit_service, gsc_analytics_service, gsc_metrics, gsc_insights, system_health_service)",
            "core/content": "Content Brief builders & reusable OOXML/RTL primitives (docx_rtl_primitives, brief_docx_builder)",
            "core/crawler": "Technical crawlers (Scrapy, Playwright, SiteOne), live_sync, and decomposed TechnicalIssueAuditor",
            "core/db": "SQLite WAL database connection, schema, domain repositories package (core/db/repositories/), and migrations",
            "core/engine": "DAG execution engine, Execution Profiles, and task routing",
            "core/management": "SEO Operations domain (TaskEngine, KeywordMapper, ContentManager, QAEngine, AnomalyDetector, QuotaCalculator)",
            "core/operator": "Conversational Operator (engine, intent_router, formatters, intake_extractor, registry, feedback_log)",
            "core/pipeline.py": "Legacy multi-stage pipeline orchestrator",
            "core/providers": "Deterministic SEO providers, Quota Manager, Provenance Enforcer, GDrive, GSC",
            "core/research": "Autonomous researcher, Chrome CDP browser bridge, keyword harvesters",
            "core/security": "PathGuard, ApprovalGate, pre_tool_guard",
            "core/skills": "SkillRegistry & deterministic helper script executor across workspace skills",
            "core/url_manager": "URL migration engine, taxonomy, and modular exporters package (core/url_manager/exporters/)",
            "core/web": "FastAPI Web UI backend (thin routers in core/web/api/) & Vanilla RTL Dashboard",
            "core/mcp_server.py": "Master MCP Server exposing atomic and consolidated tools across 11 groups",
        }
    },
    "tenants": {
        "description": "Multi-tenant isolated client workspaces (<tenant_slug>/)",
        "subdirs": ["checkpoints", "data", "knowledge", "reports", "artifacts", "imports"]
    },
    ".agents": {
        "description": "Antigravity Agent definitions, hooks, and 66 operational SerpTect skills",
        "skills": [
            "ai-visibility-rank-diagnosis",
            "arabic-native-voice",
            "article-localization",
            "article-visuals-from-data",
            "client-communication-log",
            "clean-architecture-guard",
            "client-onboarding",
            "client-reporting",
            "cold-reader-content",
            "competitor-analysis",
            "content-brief",
            "content-production-management",
            "content-review-lens",
            "content-strategy",
            "content-triple-review",
            "disavow-builder",
            "english-native-voice",
            "faq-authoring",
            "gsc-desktop-free-connect",
            "guest-post-pipeline",
            "internal-link-automation-rules",
            "keyword-clustering",
            "keyword-gap-pruning",
            "keyword-planning",
            "keyword-research",
            "keyword-targeting",
            "keyword-targeting-management",
            "meaning-first-rewrite",
            "monthly-performance-analysis",
            "multilingual-glossary-method",
            "native-localization-qa",
            "offpage-link-principles",
            "page-pruning",
            "performer-seo-strategy",
            "persian-clarity-editor",
            "persian-foreign-term-form",
            "persian-native-voice",
            "persian-native-voice-2",
            "persian-word-clarity",
            "pillar-clustering",
            "project-context-manager",
            "relevance-gate",
            "reportage-title-rules",
            "reportage-writing",
            "reporting",
            "selective-workflow-rerun",
            "seo-article-writer",
            "seo-business-discovery",
            "seo-content-brief-builder",
            "seo-content-update-brief-builder",
            "serptect-operator",
            "seo-management",
            "seo-page-targeting",
            "seo-practice-playbook",
            "seo-project-onboarding",
            "seo-proposal",
            "seo-quality-assurance",
            "seo-redirect-chain-audit",
            "seo-reporting",
            "seo-strategy-documentation",
            "seo-title-framework",
            "seo-title-h1-meta-optimization",
            "task-management",
            "technical-seo-audit",
            "wordpress-mcp-connect",
            "wordpress-polylang-ops",
            "workflow-recovery"
        ]
    },
    "tests": {
        "description": "Automated regression and verification test suite (260+ passing in tests/)",
    }
}

def get_repo_summary() -> Dict[str, Any]:
    return REPO_INDEX
