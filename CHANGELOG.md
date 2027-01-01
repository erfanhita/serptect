# Changelog

All notable changes to **SerpTect** are documented in this file.

## [1.3.0] - 2027-01-01

### Added
- **Unified 5-Layer Full-Site Audit Pipeline (`FullSiteAuditPipeline`):** Combines `ScrapySeoEngine` (HTML, link graph, canonicals, hreflang, schemas, SimHash duplicates), mobile-first `PlaywrightRendererPool` (DOM diff, console errors, `robots.txt`-blocked CSS/JS), optional `SiteOne Crawler` Rust HTTP (asset health, oversized images >100 KB, Brotli, caching, SSL), `OutboundLinkChecker` (`lychee` Rust CLI with built-in async `httpx` fallback), `SchemaGeoAnalyzer` (27 AI bots + `/llms.txt`), and optional local `Google Lighthouse` Core Web Vitals (zero API key or quota).
- **7-Tab Excel, Markdown & Deck-Ready JSON Exports:** Every full audit outputs `audit_report.xlsx` (Executive Summary, Issues Summary, All Pages, All Findings, Outbound Links, Assets & Images, CWV & Templates), `audit_report.md`, and `audit_report.json` (`schema_version: "1.0"`, `deck_ready: true`, `slide_cards`).
- **Outbound External Link Checker (`core/crawler/outbound_link_checker.py`):** Checks unique external URLs concurrently through `SSRFGuard`, separates real broken links (`404`/`5xx`) from bot-gated WAFs (`403`/`429`/`999`), and maps every issue back to source `Inlinks`.
- **Zero-Quota Local Core Web Vitals (`core/crawler/cwv_auditor.py`):** Runs official Google Lighthouse CLI against Playwright's installed Chromium binary to report mobile/desktop `LCP`, `CLS`, `TBT`, `FCP`, `TTFB`, and 4 category scores per template URL.
- **Web UI, CLI & MCP Integration:** Added `Full 5-Layer Audit` button, summary card, engine health cards (`lychee` & `Lighthouse Local`), and `.xlsx`/`.json`/`.md` download endpoints (`/full-audit`, `/full-audit/latest`, `/full-audit/download`) in Crawl Studio; added `serptect full-audit <url> --out <dir>` CLI command and `scripts/full_site_crawl.py`; added `run_full_site_audit` MCP tool (now **95 tools**).
- **10 Additional Screaming Frog-Parity Rules in `TechnicalIssueAuditor`:** Mixed Content, Meta Refresh, Missing Viewport, Missing OpenGraph, URL length/uppercase/underscore hygiene, internal `nofollow`, JS console errors, and CSS/JS resources blocked by `robots.txt` for Googlebot.

### Fixed
- **JS Diff False Positives on Large (>250 KB) SSR Pages:** `PlaywrightRendererPool.compare_raw_vs_rendered()` now accepts pre-extracted full-document `raw_page` signals from `ScrapySeoAdapter`, eliminating truncated `raw_html[:250000]` footer diffs and redundant re-parsing.
- **SiteOne Non-HTML Asset False Positives:** `SiteOneNormalizer` now classifies HTML vs images/fonts/JS/CSS/XML accurately via SiteOne integer `type` codes and MIME types, eliminating false `Missing Title/H1/Meta` findings on static assets while surfacing broken assets and oversized images (`>100 KB`) / bundles (`>250 KB`).
- **Playwright Aborted-Asset Console Noise:** Suppressed synthetic `net::ERR_FAILED` console entries caused by Playwright's own asset-blocking route handler so `JS_CONSOLE_ERRORS` reflects real page defects only.
- **Optional Binary Path Discovery:** Removed local workspace assumptions; `lychee` and `lighthouse` resolve cleanly via `SERPTECT_TOOLS_DIR`, `SERPTECT_HOME`, workspace `tools/`/`TOOLS/`, and system `PATH`.

## [1.2.0] - 2026-12-22

### Added
- **Google Search Console CSV / ZIP Import (No OAuth Required):** Added `core/application/gsc_csv_importer.py`, REST endpoints (`POST /api/v1/projects/{tenant_slug}/gsc/import-csv` & `GET /imports`), bilingual Web UI modal and viewer (`Import GSC CSV / ZIP`), CLI (`serptect gsc import|stats`), and MCP tool (`get_gsc_csv_imports`).
- **Multi-Source Keywords CSV Import:** Added `core/application/keywords_csv_importer.py`, REST endpoints (`POST /keywords/import-csv`, `GET /keywords/imported`), Web UI uploader/viewer, CLI (`serptect keywords import|list`), and MCP tools (`import_keywords_csv`, `get_imported_keywords`) supporting Semrush, Ahrefs, Keyword Planner, KWFinder, Ubersuggest, and custom EN/FA CSVs.
- **Backlink Spam Audit & Safe Disavow Builder:** Added `core/application/backlink_disavow.py`, `POST /backlinks/disavow`, CLI (`serptect disavow`), and MCP tool (`audit_backlinks_and_build_disavow`) with trusted-domain protection and previous-rule preservation.
- **Speed & Core Web Vitals Readiness Audit:** Added `core/application/speed_audit.py`, `POST /audit/speed`, CLI (`serptect speed`), and MCP tool (`run_page_speed_audit`) measuring TTFB, payload weight, compression, caching, render-blocking scripts, and CLS image-dimension hazards (optional `PAGESPEED_API_KEY` enrichment).
- **Scheduled Watchlist & Regression Alerts:** Added `core/application/monitor_service.py`, REST routes (`/monitor`, `/monitor/targets`, `/monitor/run`), CLI (`serptect monitor add|list|run`), and MCP tools (`add_monitor_target`, `list_monitor_targets_and_alerts`, `run_monitor_checks`).
- **Safe Project & Demo Deletion:** Added `TenantUseCases.delete_tenant`, `DELETE /api/v1/projects/{tenant_slug}`, CLI `serptect delete <slug>`, MCP `delete_project` (requiring `confirm=True`), auto-slugify on New Project creation, and Web UI `Delete` / `Delete Demo` buttons.
- **Self-Documenting 94-Tool MCP Server & One-Prompt AI Guide:** Embedded `SERPTECT_MCP_INSTRUCTIONS` on `MCPServer`, added `get_ai_quickstart_guide`, `audit_single_url_geo`, `serptect mcp-config`, and `serptect skills list|init` so Claude Code, Antigravity, Cursor, and Claude Desktop can run SerpTect and load user-provided read-only `SKILL.md` skills automatically.
- **DESIGN.md UI/UX Polish & Header Star CTA:** Added `.toolkit-panel` native styling, full EN/FA static label syncing, `tabular-nums`, RTL `letter-spacing: 0`, and a subtle bilingual **Star on GitHub** header button (`#btnGithubStar`).
- **Language-Separated Screenshots & Animated Demo GIFs:** Separate English and Persian walkthrough GIFs and 4-view WebP galleries in `docs/screenshots/`.

### Fixed
- **Honest Google Drive Status:** `/api/v1/integrations` now reports `connected: false` and `mode: "NOT_CONFIGURED"` when Drive credentials are absent.
- **Genericized Public Labels:** Removed hardcoded `"motionarray"` dashboard filter and replaced legacy project-specific category wording in Content Briefs and URL Manager.
- **CI Reliability:** Fixed `pyproject.toml` PEP 621 `project.authors`, Ubuntu 26.04 `libgdk-pixbuf` package name, Playwright Chromium installation, and `test_web_ui.py` GitHub Star link assertion.

## [1.1.0] - 2026-12-22

### Added
- **One-Line Live Audit CLI (`serptect`):** Registered console script entrypoint in `pyproject.toml` with `serptect audit <url> --geo --html report.html --json report.json`, `serptect demo`, `serptect web`, `serptect mcp`, and `serptect version`.
- **Standalone Offline HTML Audit Report:** Zero-CDN single-file HTML report covering HTTP status, meta tags, title/meta pixel widths, heading hierarchy, canonical status, internal/external links, JSON-LD/OpenGraph/microdata, `llms.txt`, and AI bot access across 27 crawlers.
- **Modular Packaging:** Optional dependency extras (`[crawler]`, `[browser]`, `[analytics]`, `[pdf]`, `[dev]`, `[all]`) in `pyproject.toml` so users can install the core CLI/API cleanly without native `weasyprint` or Chromium dependencies.
- **Docker Support:** Added `Dockerfile`, `docker-compose.yml` (bound to `127.0.0.1:8000` on host), and `.dockerignore`.
- **CI & Community Health:** Added `.github/workflows/ci.yml` (`pytest` across Python 3.11 & 3.12), `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, Issue/PR templates, and `CHANGELOG.md`.
- **MCP Configuration Guide:** Added copy-paste JSON config examples for Claude Desktop, Cursor, and Antigravity in `README.md`.
- **Persian UI Showcase:** Added Persian architecture screenshot (`docs/screenshots/serptect-fa-architecture.webp`) to `docs/README.fa.md`.

### Fixed
- **Demo Project Visibility:** `seo_demo_001` created by `python run_project.py --demo` now registers in the local SQLite DB and appears immediately in the FastAPI Web UI instead of showing an empty dashboard.
- **CLI-to-Web DB Sync:** FastAPI startup (`lifespan`) now runs `sync_registry_to_db()` safely outside test mode.
- **Safer Local Defaults:** Changed `run_web.py` default `--host` from `0.0.0.0` to `127.0.0.1` and restricted default CORS in `core/web/app.py` to localhost origins (configurable via `SERPTECT_CORS_ORIGINS`).
- **API Localization:** Added `brand_name_local` alongside legacy `brand_name_fa` in `CreateProjectRequest` (`POST /api/v1/projects`).
- **Version Alignment:** Unified FastAPI app version, `pyproject.toml`, and MCP health check on `1.1.0`.

### Changed
- **Public Repository Sanitization:** Removed outdated extension/group-buy wording from `core/providers/shared_tools.py`, `core/research/browser_bridge.py`, and launcher scripts; defaulted `TEMP_OMIT_INTERNAL_LINKS_DOCX_CATEGORIES` in `core/content/brief_docx_builder.py` to an empty set so all `.docx` briefs export internal link tables cleanly.

## [1.0.0] - 2026-12-12
- Initial public Apache 2.0 release of SerpTect multi-tenant technical SEO engine, bilingual EN/FA FastAPI Web UI, MCP server bindings, and automated `pytest` suite.
