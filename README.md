<div align="center">

# SerpTect

**Free, open-source Python tool for technical SEO audits, JavaScript rendering diffs, 21-field site architecture, and AI/GEO readiness — running locally on your machine with a bilingual EN/FA web dashboard.**

**English** · [**فارسی (Persian)**](docs/README.fa.md)

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-234E5E.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](pyproject.toml)
[![FastAPI Web UI](https://img.shields.io/badge/Web_UI-FastAPI_%28EN%2FFA%29-009688.svg)](#3-launch-the-bilingual-web-ui)
[![Tests: 316 Passing](https://img.shields.io/badge/pytest-316_passed-1E5631.svg)](#4-run-the-verification-suite)

Replace scattered spreadsheets and recurring cloud crawler fees. SerpTect crawls both raw server HTML (`Scrapy`) and real Chromium DOM (`Playwright`), maps every URL in a 21-field cannibalization-free architecture, scores JSON-LD / `llms.txt` / 27 AI bots, and isolates every website in its own local SQLite workspace across `226` Python modules and `91` FastAPI routes.

If SerpTect helps your technical SEO workflow or crawler tooling, consider leaving a **Star**.

[Quick Start](#quick-start) · [UI Showcase](#bilingual-web-dashboard-showcase) · [Core Engines](#why-serptect-architecture--engines) · [FAQ](#frequently-asked-questions) · [Product Page](https://erfanhita.com/projects/serptect/)

</div>

---

## Bilingual Web Dashboard Showcase

| Overview & Diagnostics (English LTR Default) | 21-Field Keyword & Page Architecture Matrix |
| :---: | :---: |
| ![SerpTect English FastAPI overview dashboard](./docs/screenshots/serptect-en-overview.webp) | ![SerpTect 21-field URL architecture workbench](./docs/screenshots/serptect-en-architecture.webp) |

Live top-bar switching also supports complete **Persian (RTL)** localization cleanly without altering underlying tenant databases:

<div align="center">
  <img src="./docs/screenshots/serptect-fa-overview.webp" alt="SerpTect Persian RTL FastAPI dashboard toggle" width="760" />
</div>

---

## Why SerpTect? Architecture & Engines

| Capability | Typical Spreadsheet / SaaS Workflow | SerpTect Engine (`core/`) |
| :--- | :--- | :--- |
| **Dual-Layer Crawl Audits** | Raw HTML OR heavy browser only | SSRF-guarded **Scrapy** raw HTTP vs **Playwright** Chromium DOM diffing (`core/crawler/`) |
| **GEO & AI Bot Readiness** | Manual spot checks | `SchemaGeoAnalyzer` checks `robots.txt` for **27 AI bots**, `/llms.txt` syntax, JSON-LD & OpenGraph |
| **Page Architecture Mapping** | Flat keyword lists causing cannibalization | Deterministic **21-field parent/child hierarchy** (`KEEP`, `OPTIMIZE`, `SPLIT`, `MERGE`, `301`, `410`) |
| **URL Migration Synthesis** | Error-prone regex sheets | Unifies WordPress sitemaps, Redirection rules & 16-month GSC history into Nginx/`.htaccess`/Next.js rules |
| **Data Integrity & Isolation** | Unverified AI volume guesses & shared folders | Strict tags (`FIRST_PARTY_MEASURED`, `FIELD_OBSERVED`, `THIRD_PARTY_ESTIMATE`, `MODEL_HYPOTHESIS`) + `PathGuard` |

### Core Modules Inside `core/`

- **`core/crawler/`**: Multi-engine crawl execution (`scrapy_seo`, Playwright DOM worker, Crawl4AI adapter, Screaming Frog normalization), SSRF URL validator, internal PageRank & orphan graph analyzer (`pagerank.py`), hop-by-hop redirect tracer, and `SchemaGeoAnalyzer`.
- **`core/keywords/`**: Bilingual keyword normalizer, deterministic intent classifier, lexical clusterer, business-relevance scorer (`KeywordQualifier`), 21-field architecture adapter, and `.xlsx` master workbook exporter.
- **`core/url_manager/`**: Legacy sitemap/GSC migration synthesizer validating single-hop `301`/`410` maps and exporting server config rules alongside `.docx`/`.xlsx` deliverables.
- **`core/security/` & `core/db/`**: Fail-closed `PathGuard` and `PreToolGuard` keeping each project's `tenants/<slug>/tenant_seo.db` (SQLite WAL) strictly isolated.
- **`core/web/` & `core/mcp_server.py`**: Bilingual EN/FA FastAPI dashboard (`91` route handlers across project health, crawl diffs, GSC insights, brief exports, workboard tasks) and Model Context Protocol server bindings.

---

## Quick Start

### 1. Environment Setup

```bash
git clone https://github.com/erfanhita/serptect.git
cd serptect

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env
```

*(Optional, required only for Playwright rendered DOM diffs)*:

```bash
playwright install chromium
```

Key optional environment variables (`.env.example`):
- `SERPTECT_DEFAULT_LANG`: `en` (English LTR default) or `fa` (Persian RTL). Switchable live from the Web UI navbar.
- `SERPTECT_HOME`: External private workspace root when keeping client tenants outside the code repository.
- `SERPTECT_GLOBAL_SKILLS_DIR`: Optional directory for external read-only domain skill definitions.
- `SERPTECT_PAGE_ARCH_ENGINE_DIR`: Optional path for external 21-field page architecture engine rules.

### 2. Run the Isolated Demo Pipeline

```bash
python run_project.py --demo
```

Runs an end-to-end sample workflow inside an isolated starter tenant without external credentials.

### 3. Launch the Bilingual Web UI

```bash
python run_web.py --host 127.0.0.1 --port 8000
# Optional: launch directly with Persian (RTL) default UI
python run_web.py --lang fa --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser to inspect crawl audits, keyword mapping tables, GEO readiness scores, and workboard tasks.

### 4. Run the Verification Suite

```bash
pytest
```

All tests (`316 passed, 10 optional/env skipped` verified on clean checkout) run strictly against isolated temporary fixtures with zero impact on production tenant databases.

---

## Example Workflow: Dual-Layer GEO & Audit Output

Every crawl run records explicit provenance and diagnostic severity:

```json
{
  "geo_score": 100,
  "tier": "OPTIMAL",
  "checks": {
    "entity_schema": true,
    "content_schema": true,
    "opengraph_metadata": true,
    "structured_html": true,
    "author_attribution": true,
    "llms_txt": true,
    "ai_bots_access": true
  },
  "data_provenance": "FIELD_OBSERVED"
}
```

For a deep engineering walkthrough of how dual-layer View Source vs Rendered DOM diffing works on live builds, read [View Source vs. Rendered DOM in Technical SEO Audits](https://erfanhita.com/blog/view-source-vs-rendered-dom-audit/).

---

## Frequently Asked Questions

**Does SerpTect include private client workspaces or proprietary agency rules?**
No. Only the sanitized Python engines, bilingual FastAPI Web UI, MCP server bindings, tests, and a clean starter `tenants/_template/` directory are published.

**Can SerpTect audit JavaScript-heavy sites and static builds alike?**
Yes. `Scrapy` checks raw HTTP status, canonical tags, redirect hops, and header markup first, while `Playwright` checks the post-hydration Chromium DOM for missing links, visual overflow, and rendered pixel title width (`<= 580 px`).

**What license governs SerpTect?**
SerpTect is open source under the [Apache License 2.0](LICENSE).

---

## Maintainer & Links

- **Author:** [Erfan Hita](https://github.com/erfanhita) · [erfanhita.com](https://erfanhita.com/) · [SerpTect Product Page](https://erfanhita.com/projects/serptect/)
- **License:** [Apache License 2.0](LICENSE)

---

## Support Independent Development

SerpTect is free, open-source software maintained independently with no ads or paid tiers. If it helps your technical SEO workflow, optional support via USDT is appreciated.

<details>
<summary><strong>View USDT (BNB Smart Chain · BEP20) details & QR code</strong></summary>

<br>

| Field | Value |
| :--- | :--- |
| **Cryptocurrency** | USDT (Tether) |
| **Network** | BNB Smart Chain |
| **Standard** | `BEP20` |

**Wallet Address (click copy icon on the right):**

```text
0x8035a4dEbC778803934A343FF27a2C702eb70BcA
```

<img src="./docs/assets/usdt-bep20-qr.jpg" alt="QR code for USDT wallet address 0x8035a4dEbC778803934A343FF27a2C702eb70BcA on BNB Smart Chain (BEP20)" width="210" height="210" />

> **Warning:** Only send USDT via BNB Smart Chain (BEP20). Sending assets through another network may result in permanent loss of funds.

</details>
