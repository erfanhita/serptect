<div align="center">

# SerpTect

**Free, open-source Screaming Frog alternative, 95-tool SEO MCP server, and bilingual EN/FA web dashboard. Run a 5-layer full-site technical SEO audit, outbound 404 check, JS DOM diff, local Lighthouse Core Web Vitals, site architecture map, and AI/GEO audit on your own machine.**

**English** · [**فارسی (Persian)**](docs/README.fa.md)

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-234E5E.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](pyproject.toml)
[![CI](https://github.com/erfanhita/serptect/actions/workflows/ci.yml/badge.svg)](https://github.com/erfanhita/serptect/actions/workflows/ci.yml)
[![Release](https://img.shields.io/badge/Release-v1.3.0-1E5631.svg)](CHANGELOG.md)
[![MCP: 95 Tools](https://img.shields.io/badge/MCP-95_Tools-2563EB.svg)](#let-your-ai-agent-set-up--run-serptect-1-prompt)
[![Web UI: EN / FA](https://img.shields.io/badge/Web_UI-FastAPI_EN%2FFA-009688.svg)](#english-dashboard-showcase)
[![Support: USDT BEP20](https://img.shields.io/badge/Support-USDT_BEP20-26A17B.svg)](docs/SUPPORT.md)

Stop paying annual per-seat fees for desktop crawlers or juggling 5 spreadsheets per site. Give your AI coding agent one prompt to connect SerpTect, click **Full 5-Layer Audit** inside the Crawl Studio web UI, or run `serptect full-audit` to export a 7-tab Excel workbook, Markdown summary, and structured JSON report.

If SerpTect saves you an hour of audit work or catches a hidden SEO bug, please **give it a Star** so more developers and SEOs find this open-source crawler.

[More Than a Crawler](#more-than-a-crawler--full-local-seo-workspace) · [5-Layer Full Audit](#5-layer-full-site-audit-screaming-frog-parity) · [1-Prompt AI Setup](#let-your-ai-agent-set-up--run-serptect-1-prompt) · [Quick Start](#manual-quick-start-30-seconds) · [Comparison](#serptect-vs-paid-crawlers) · [Product Page](https://erfanhita.com/projects/serptect/) · [Support (USDT)](docs/SUPPORT.md)

</div>

---

<div align="center">
  <img src="./docs/screenshots/serptect-demo-en.gif" alt="SerpTect English FastAPI dashboard animated walkthrough: Overview, Keywords CSV and Page Architecture, Search Console CSV import, Speed/Disavow/Monitor toolkit, and Projects management" width="900" />
</div>

---

## More Than a Crawler — Full Local SEO Workspace

Crawling is only one slice of an SEO project. SerpTect brings the full workflow into one isolated local workspace per site, with zero annual subscriptions:

| Area | What You Can Do |
| :--- | :--- |
| **Site Architecture & Keywords** | Import CSVs from Semrush, Ahrefs, Keyword Planner, KWFinder, or Ubersuggest, tag search intent, and map parent/child URLs to stop keyword cannibalization |
| **Search Console (No OAuth)** | Upload `.zip`/`.csv` exports directly and keep real clicks, impressions, CTR, and position separate from estimates |
| **Redirects & Site Migration** | Plan `301`/`410` redirects with inline overrides and export rules for Nginx, `.htaccess`, and Next.js plus `.xlsx`/`.docx`/`.md` specs |
| **Article Auditing & Content Pruning** | Separate genuine blog posts from commercial or broken URLs so you know what to keep, merge (`301`), or remove (`410`) |
| **Competitor Gaps & Content Briefs** | Analyze competitor topic gaps, read briefs straight in the dashboard, and export clean writer-ready `.docx` briefs (including RTL support) |
| **5-Layer Crawl, Speed & Outbound 404s** | Run full-site crawls, mobile JS DOM diffs, broken external link checks (with source `Inlinks`), asset checks, and optional local Lighthouse CWV |
| **Disavow, Monitoring & GEO** | Screen suspicious backlinks into safe `disavow.txt`, watch key URLs for regressions, and audit JSON-LD, `/llms.txt`, and 27 AI bots |
| **AI Agents (95 MCP Tools)** | Connect Claude Code, Cursor, Antigravity, or Claude Desktop and load your own `SKILL.md` checklists read-only |

---

## 5-Layer Full-Site Audit (Screaming Frog Parity)

Starting in **v1.3.0**, `FullSiteAuditPipeline` combines 5 crawl and diagnostic layers into one command, one Web UI button (**Full 5-Layer Audit** in Crawl Studio), and one MCP tool (`run_full_site_audit`).

| Layer | Engine | What It Checks | Dependency |
| :--- | :--- | :--- | :--- |
| **1. Backbone Crawl** | `ScrapySeoEngine` | Status codes, redirects, meta refresh, canonicals, `hreflang`, title/meta pixel width, mixed content, URL hygiene, SimHash duplicates, PageRank & orphans | Built-in (`[crawler]`) |
| **2. JS & Mobile Check** | `PlaywrightRendererPool` | Raw HTML vs. rendered DOM diff (no 250 KB truncation), mobile emulation, JS console errors, CSS/JS blocked by `robots.txt` for Googlebot | Built-in (`[browser]`) |
| **3. Assets & Infra** | `SiteOne Crawler` | Static asset 404s, oversized images (>100 KB), heavy JS/CSS bundles (>250 KB), Brotli/gzip compression, cache headers, SSL & security headers | Optional binary |
| **4. Outbound 404s** | `lychee` Rust CLI or `httpx` | Concurrent external link checks mapped back to source `Inlinks`; separates broken (`404`/`5xx`) from bot-gated WAF codes (`403`/`429`/`999`) | Built-in `httpx` (optional `lychee`) |
| **5. GEO & Core Web Vitals** | `SchemaGeoAnalyzer` + `Lighthouse` | JSON-LD `@graph`, `/llms.txt`, 27 AI bots, plus mobile/desktop `LCP`, `CLS`, `TBT`, `FCP`, `TTFB` with zero PageSpeed API quota | GEO built-in (optional `lighthouse`) |

Every run writes three local deliverables into your chosen output folder:
- **`audit_report.xlsx`** — 7 tabs: `Executive Summary`, `Issues Summary`, `All Pages`, `All Findings`, `Outbound Links`, `Assets & Images`, and `CWV & Templates`.
- **`audit_report.md`** — concise prioritized report ready to paste into GitHub issues or developer tickets.
- **`audit_report.json`** — structured output (`schema_version: "1.0"`, `deck_ready: true`, `slide_cards`) for downstream automation or report decks.

For example, suppose you run `serptect full-audit https://example.org/ --out ./audit-out` on a 44-page static site. With the optional binaries installed, SerpTect checks all 44 HTML pages, builds the link graph, scans external URLs with source `Inlinks`, flags images over 100 KB, tests AI bot rules across 27 crawlers, and audits template Core Web Vitals locally in roughly 1 minute with zero API keys.

---

## Let Your AI Agent Set Up & Run SerpTect (1 Prompt)

SerpTect ships **95 MCP tools** with built-in operating instructions (`SERPTECT_MCP_INSTRUCTIONS`) and a `get_ai_quickstart_guide` tool. Connect **Claude Code**, **Google Antigravity**, **Cursor**, or **Claude Desktop**, and the agent learns every tool, provenance rule, and workflow automatically. You do not have to explain SerpTect internals.

Paste this prompt into your AI coding agent:

```text
Clone https://github.com/erfanhita/serptect.git into ./serptect, create a Python venv,
run `pip install -e .`, and register its MCP server for my current client using
`serptect mcp-config`. If I have a custom SKILL.md folder, attach it via
SERPTECT_GLOBAL_SKILLS_DIR so you follow my checklists read-only.
Then call `list_tenants`, `list_installed_skills`, and `get_ai_quickstart_guide`.
Finally, create a project for https://YOUR-DOMAIN.com and run a full technical SEO,
GEO / AI bot, and page speed audit with exact data_provenance labels.
```

What happens next?
- Your agent installs the lightweight core (`pip install -e .`) in seconds without heavy Chromium or PDF binaries.
- It registers the SEO MCP server using local paths and keeps every site isolated in `tenants/<slug>/data/tenant_seo.db`.
- It reads your own `SKILL.md` rules read-only, runs real checks through `SSRFGuard`, and returns prioritized fixes tagged with honest provenance (`FIRST_PARTY_MEASURED`, `FIELD_OBSERVED`, `USER_IMPORTED`, `THIRD_PARTY_ESTIMATE`, or `MODEL_HYPOTHESIS`).

### Manual MCP Config Generator (One Command)

```bash
# Claude Code (prints the ready-to-run `claude mcp add` command)
serptect mcp-config --client claude-code --skills-dir /path/to/your/skills

# Google Antigravity, Cursor, or Claude Desktop (prints exact JSON)
serptect mcp-config --client antigravity
serptect mcp-config --client cursor
serptect mcp-config --client claude-desktop

# Inspect installed skills or create your own SKILL.md template
serptect skills list
serptect skills init my-technical-audit
```

Full prompts and agent recipes live in **[docs/AI_AGENTS.md](docs/AI_AGENTS.md)**.

---

## English Dashboard Showcase

All screenshots below show the English LTR interface running against the isolated synthetic starter project (`DemoTech Store` / `seo_demo_001`).

| Project Overview & One-Click First Crawl | Keywords CSV Import & Site Architecture Map |
| :---: | :---: |
| ![SerpTect English project overview dashboard](./docs/screenshots/serptect-en-overview.webp) | ![SerpTect English keywords CSV import and site architecture keyword-mapping table](./docs/screenshots/serptect-en-architecture.webp) |
| **Search Console CSV / ZIP Import (No OAuth)** | **Speed · Backlink Disavow · Regression Monitor** |
| ![SerpTect English Search Console CSV import dashboard](./docs/screenshots/serptect-en-gsc.webp) | ![SerpTect English Speed audit, Disavow builder, and Regression Watchlist toolkit](./docs/screenshots/serptect-en-toolkit.webp) |

*Need Persian RTL? The top navbar switches live between English (LTR) and Persian (RTL) with no restart. See the Persian screenshots and guide in [**docs/README.fa.md**](docs/README.fa.md).*

---

## Manual Quick Start (30 Seconds)

### 1. Install Lightweight Core (or Optional Extras)

```bash
git clone https://github.com/erfanhita/serptect.git
cd serptect
python3 -m venv .venv
source .venv/bin/activate

# Fast core install: CLI + FastAPI Web UI + 95-tool MCP server
pip install -e .

# Optional extras for Scrapy crawling, Playwright DOM diffing, ML clustering, or tests:
# pip install -e ".[crawler,browser,analytics,dev]"
# playwright install chromium
```

### 2. Optional Speed Boosters (Zero-Quota Binaries)

SerpTect runs full-site audits out of the box with Scrapy, Playwright, and its built-in async `httpx` link checker. To turn on Rust speed checks and local Google Lighthouse Core Web Vitals, install any of these optional Apache-2.0 / MIT tools on your system `PATH` or point `SERPTECT_TOOLS_DIR` to a folder containing them:

```bash
export SERPTECT_TOOLS_DIR=/path/to/tools
# Expected optional layout (or simply put them in PATH):
#   $SERPTECT_TOOLS_DIR/lychee/lychee                                   # Apache-2.0 Rust broken link checker
#   $SERPTECT_TOOLS_DIR/siteone-crawler/siteone-crawler/siteone-crawler # MIT HTTP asset & header auditor
#   $SERPTECT_TOOLS_DIR/lighthouse/node_modules/.bin/lighthouse         # Apache-2.0 local CWV CLI (uses Playwright Chromium)
```

### 3. Run One-Line Real-World SEO Commands

```bash
# 5-layer full-site crawl -> 7-tab Excel, Markdown, and deck-ready JSON
serptect full-audit https://example.org/ --out ./audit-out --max-urls 500

# Single-URL technical SEO + Schema/JSON-LD + /llms.txt + 27 AI bots -> offline HTML & JSON
serptect audit https://example.org/ --geo --html report.html --json report.json

# TTFB, HTML weight, gzip/br compression, render-blocking JS, and CLS image checks
serptect speed https://example.org/

# Import Google Search Console .zip/.csv exports with zero Google Cloud OAuth setup
serptect gsc import seo_demo_001 ~/Downloads/Performance.zip
serptect gsc stats seo_demo_001

# Import Semrush, Ahrefs, Keyword Planner, KWFinder, or Ubersuggest keyword CSVs
serptect keywords import seo_demo_001 ~/Downloads/keywords.csv
serptect keywords list seo_demo_001

# Audit backlink CSVs, protect trusted domains (.edu/.gov/github), export disavow.txt
serptect disavow ~/Downloads/backlinks.csv --out disavow.txt

# Watch key URLs for 404 drops, removed canonicals, added noindex, or GEO score drops
serptect monitor add seo_demo_001 https://your-site.com/ --cadence weekly
serptect monitor run seo_demo_001
```

### 4. Launch the Demo & Bilingual Web UI (or Remove Demo Anytime)

```bash
serptect demo
serptect web --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. **`DemoTech Store (seo_demo_001)`** loads immediately with sample findings, keyword clusters, and architecture rows. Click **`Delete Demo`** in **Settings → Projects** (or run `serptect delete seo_demo_001 --yes`) when you want to keep only your own sites.

### 5. Docker (One Command)

```bash
docker compose up --build
```

The container pre-loads the demo project and binds strictly to `http://127.0.0.1:8000` on your host machine. Set `SERPTECT_DEFAULT_LANG=fa` for Persian RTL.

---

## SerpTect vs. Paid Crawlers

| Capability | Screaming Frog (Paid) | Sitebulb (Paid) | SerpTect v1.3.0 (Apache 2.0) |
| :--- | :---: | :---: | :---: |
| **License & Price** | Annual per-seat fee | Annual per-seat fee | **Free / Apache 2.0** |
| **5-Layer Audit + 7-Tab Excel Export** | Desktop tabs/CSV | Paid desktop UI | **Built-in (`serptect full-audit`)** |
| **Outbound Broken Links + Inlinks** | Built-in | Built-in | **Built-in `httpx` / optional `lychee`** |
| **Local Core Web Vitals (No API Quota)** | PSI API key | PSI API key | **Optional local Lighthouse CLI** |
| **1-Prompt AI Agent Setup (MCP)** | No | No | **95 self-documenting MCP tools** |
| **Custom `SKILL.md` Rules Support** | No | No | **Read-only via `SERPTECT_GLOBAL_SKILLS_DIR`** |
| **GSC CSV/ZIP Import (No OAuth)** | API only | API only | **Built-in Web UI, CLI & MCP** |
| **Keywords CSV Import + Intent Tagging** | Manual sheets | Manual sheets | **Built-in (5 presets + EN/FA)** |
| **Backlink Spam & Safe `disavow.txt`** | No | No | **Built-in (`serptect disavow`)** |
| **Raw HTML vs. Playwright DOM Diff** | JS render toggle | Chrome crawl | **Full-document diff (no 250 KB cap)** |
| **Site Architecture & Keyword Mapping** | External sheets | External sheets | **Built-in parent/child URL map** |
| **GEO / `/llms.txt` / 27 AI Bots** | Custom extract | Limited | **Built-in `SchemaGeoAnalyzer`** |
| **Isolated Per-Site SQLite WAL** | Project files | Local DB | **Strict `PathGuard` isolation** |
| **Bilingual EN (LTR) / FA (RTL) UI** | English | English | **Live navbar toggle** |

*Honest scope note: SerpTect does not replace a global cloud backlink index or third-party search volume database (like Ahrefs or Semrush). Export CSVs from those tools or Google Search Console and import them into SerpTect for analysis, mapping, and action.*

---

## Architecture & Verification (`173` Core Modules · `108` Routes · `95` MCP Tools)

- **`core/cli.py`**: Unified `serptect` CLI (`full-audit`, `audit`, `speed`, `gsc`, `keywords`, `disavow`, `monitor`, `demo`, `delete`, `web`, `mcp`, `mcp-config`, `skills`, `version`).
- **`core/crawler/`**: `FullSiteAuditPipeline`, SSRF-guarded `ScrapySeoEngine`, mobile-first `PlaywrightRendererPool`, `SiteOne` normalizer, `OutboundLinkChecker` (`lychee` + `httpx`), `LocalCwvAuditor` (Lighthouse CLI), PageRank graph (`pagerank.py`), `TechnicalIssueAuditor` (10 added Screaming Frog-parity rules), and `SchemaGeoAnalyzer`.
- **`core/application/`**: `gsc_csv_importer.py`, `keywords_csv_importer.py`, `backlink_disavow.py`, `speed_audit.py`, `monitor_service.py`, `tenant_use_cases.py`, and reporting services.
- **`core/keywords/`, `core/url_manager/` & `core/content/`**: Deterministic intent classifier, clustering, structured URL-to-keyword mapping adapter (21-column page schema), `.xlsx` master workbook exporter, Nginx / `.htaccess` / Next.js redirect synthesizer, competitor content gap analyzer, and writer-ready RTL `.docx` brief builder.
- **`core/security/` & `core/db/`**: Fail-closed `PathGuard`, `PreToolGuard`, and `PROD_DB_GUARD` isolating `tenants/<slug>/data/tenant_seo.db`.
- **`core/web/` & `core/mcp_server.py`**: Bilingual EN/FA FastAPI dashboard (`108` routes including article auditing/pruning, content briefs, URL migration, and `Full 5-Layer Audit`, localhost-only default bind and CORS) and `95`-tool self-documenting MCP server.

Run the isolated verification suite locally:

```bash
pip install -e ".[dev]"
pytest -q
```

**`344 passed, 10 skipped`** across `63` test files (`243` Python files total) when `SERPTECT_TOOLS_DIR` points to optional `lychee`, `SiteOne`, and `Lighthouse` binaries, with clean fallback skips when those optional binaries are absent. CI runs automatically on GitHub Actions for **Python 3.11 and 3.12**.

---

## Contributing & Community

Read [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), open issues with `.github/ISSUE_TEMPLATE/`, join [GitHub Discussions](https://github.com/erfanhita/serptect/discussions), and track releases in [CHANGELOG.md](CHANGELOG.md).

## Frequently Asked Questions

**Does SerpTect require `lychee`, `SiteOne`, or `Lighthouse` to work?**
No. Built-in `Scrapy`, `Playwright`, `SchemaGeoAnalyzer`, and async `httpx` external link checking cover the core audit workflow. Add those optional open-source binaries only if you want Rust HTTP speed and zero-quota local Lighthouse scores.

**Does the public repo include private client data or personal skills?**
No. Only the sanitized Python engines, Web UI, CLI, MCP server, tests, and `tenants/_template/` are published. Private tenants, credentials, databases, and personal `SKILL.md` directories stay strictly outside Git.

**Can I use SerpTect without Google Cloud OAuth credentials?**
Yes. Export a `.zip` or `.csv` file from Google Search Console (`Performance → Export → Download CSV`) and upload it through the Web UI or `serptect gsc import`.

**What happens when I connect my own `SKILL.md` folder to MCP?**
Set `SERPTECT_GLOBAL_SKILLS_DIR` (or pass `--skills-dir` to `serptect mcp-config`). Your AI agent discovers those skills read-only via `list_installed_skills` and reads them via `get_skill_specification` without changing your files.

**Which license covers SerpTect?**
SerpTect is open source under the [Apache License 2.0](LICENSE).

---

## Maintainer & Links

- **Author:** [Erfan Hita](https://github.com/erfanhita) · [erfanhita.com](https://erfanhita.com/) · [SerpTect Product Page](https://erfanhita.com/projects/serptect/)
- **Releases:** [v1.3.0 Release Notes](https://github.com/erfanhita/serptect/releases/tag/v1.3.0) · [CHANGELOG.md](CHANGELOG.md)
- **License:** [Apache License 2.0](LICENSE)

---

<details>
<summary><strong>Optional: Support Independent Development (USDT · BEP20)</strong></summary>

<br>

SerpTect is free, open-source software maintained independently with no ads or paid tiers. If it helps your technical SEO workflow, optional support via USDT is appreciated.

| Field | Value |
| :--- | :--- |
| **Cryptocurrency** | USDT (Tether) |
| **Network** | BNB Smart Chain |
| **Standard** | `BEP20` |

**Wallet Address:**

```text
0x8035a4dEbC778803934A343FF27a2C702eb70BcA
```

<img src="./docs/assets/usdt-bep20-qr.jpg" alt="QR code for USDT wallet address 0x8035a4dEbC778803934A343FF27a2C702eb70BcA on BNB Smart Chain (BEP20)" width="210" height="210" />

> **Warning:** Only send USDT via BNB Smart Chain (BEP20). Sending assets through another network may result in permanent loss of funds.

</details>
