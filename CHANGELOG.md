# Changelog

All notable changes to **SerpTect** are documented in this file.

## [1.1.0] - 2026-12-22

### Added
- **Google Search Console CSV / ZIP Import (No OAuth Required):** Added `core/application/gsc_csv_importer.py`, REST endpoints (`POST /api/v1/projects/{tenant_slug}/gsc/import-csv` & `GET /imports`), bilingual Web UI modal & viewer (`Import GSC CSV / ZIP`), CLI (`serptect gsc import|stats`), and MCP tool (`get_gsc_csv_imports`). Supports full Google Search Console `.zip` bundles and localized English/Persian CSV headers.
- **AI Agent & Custom Skills Onboarding:** Added `serptect mcp-config --client claude-code|antigravity|claude-desktop|cursor|json --skills-dir <path>`, `serptect skills list|init`, and [docs/AI_AGENTS.md](docs/AI_AGENTS.md).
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
