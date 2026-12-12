# SerpTect

A multi-tenant, deterministic SEO automation, technical auditing, keyword mapping, and reporting platform engineered on a **Script-First** architecture with strict data-provenance guarantees.

## Key Capabilities

- **Technical SEO & Multi-Engine Crawling (`core/crawler/`):**
  - SSRF-guarded crawler architecture supporting **Scrapy** (`scrapy_seo`), **Playwright** JS DOM diffing, **Crawl4AI**, **Screaming Frog** log normalization, and deterministic offline/fixture testing.
  - Evaluates HTTP status codes, redirect chains/loops, canonical reciprocity, `hreflang`, internal PageRank & link-graph orphan detection, `robots.txt` directives, XML sitemaps, and Schema/GEO readiness (`llms.txt`, JSON-LD, OpenGraph, AI crawler access).
- **Keyword Intelligence & Page Architecture (`core/keywords/`):**
  - Deterministic search intent classification, lexical + synonym clustering, business-relevance opportunity scoring (`KeywordQualifier`), 21-field Page Architecture mapping adapter, and multi-sheet `.xlsx` deliverable exporters.
- **URL Migration Engine (`core/url_manager/`):**
  - Synthesizes legacy WordPress sitemaps, Redirection rules, and 16-month Search Console history into validated single-hop 301/410 redirect maps, generating Nginx, `.htaccess`, Next.js, CSV, `.docx`, and 4-sheet `.xlsx` specs.
- **Strict Tenant Isolation & Provenance (`core/security/`, `core/db/`, `core/providers/`):**
  - Fail-closed path guarding (`PathGuard`, `PreToolGuard`) keeping tenant workspaces (`tenants/<slug>/`) and SQLite databases strictly isolated.
  - Explicit provenance tags (`FIRST_PARTY_MEASURED`, `FIELD_OBSERVED`, `THIRD_PARTY_ESTIMATE`, `MODEL_HYPOTHESIS`) enforced across deliverables.
- **FastAPI Web Dashboard & MCP Server (`core/web/`, `core/mcp_server.py`):**
  - Interactive bilingual (English LTR default / Persian RTL toggle) project dashboard, workboard, GSC analytics viewer, content brief DOCX builder, URL migration studio, and Model Context Protocol tool bindings.

## Project Structure

```text
serptect/
├── core/                  # Application services, crawlers, DB, keyword & URL engines, Web UI
│   ├── application/       # Use cases, GSC metrics/insights, system health
│   ├── content/           # Competitor BM25 analyzer & DOCX brief builder
│   ├── crawler/           # Multi-engine crawlers, SSRF guard, issue auditor, Schema/GEO
│   ├── db/                # SQLite schema & multi-tenant repositories
│   ├── engine/            # Execution profile classifier
│   ├── intake/            # Tenant project brief models
│   ├── keywords/          # Importer, intent classifier, clusterer, qualifier, targeting matrix
│   ├── management/        # Keyword mapper, QA engine, feedback tracker, task ICE engine
│   ├── operator/          # Conversational intent router & project operator
│   ├── providers/         # GSC provider, Drive manager, CSV ingestion, provenance
│   ├── reporting/         # HTML dashboard & Markdown audit generators
│   ├── research/          # Suggest harvester, competitor harvester, autonomous researcher
│   ├── security/          # Fail-closed path & pre-tool guards
│   ├── url_manager/       # Deterministic URL migration engine & exporters
│   └── web/               # FastAPI server, routers, HTML templates & JS assets
├── scripts/               # CLI runners & environment integration scripts
├── skills/                # Pluggable domain skill directory (with sample template)
├── tenants/
│   └── _template/         # Clean starter tenant brief template
├── tests/                 # Automated pytest suite using isolated temp workspaces
├── run_project.py         # CLI demo, scaffolding & pipeline runner
├── run_web.py             # FastAPI web dashboard launcher
├── pyproject.toml         # Project metadata & dependencies
└── requirements.txt       # Python dependencies
```

## Quick Start

### 1. Environment Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env
```

Optional environment variables:
- `SERPTECT_DEFAULT_LANG`: Default Web UI language — `en` (English LTR, default) or `fa` (Persian RTL). Users can switch languages live from the top bar.
- `SERPTECT_HOME`: Optional external private client workspace root (used with editable install `pip install -e`).
- `SERPTECT_GLOBAL_SKILLS_DIR`: Optional directory containing external read-only skill definitions.
- `SERPTECT_PAGE_ARCH_ENGINE_DIR`: Optional directory containing `page_architecture_engine.py`.

### 2. Run the Isolated Demo Pipeline

```bash
python run_project.py --demo
```

### 3. Launch the Web UI

```bash
python run_web.py --host 127.0.0.1 --port 8000
# Optional: default to Persian (RTL) instead of English (LTR)
python run_web.py --lang fa --host 127.0.0.1 --port 8000
```

### 4. Run Tests

```bash
pytest
```

## License

Licensed under the [Apache License 2.0](LICENSE).

