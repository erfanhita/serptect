<div align="center">

# SerpTect

**Free, open-source Python CLI, 94-tool MCP server, and bilingual EN/FA web dashboard for technical SEO audits, JavaScript DOM diffs, site architecture & keyword mapping, and AI/GEO readiness. Runs 100% locally.**

**English** · [**فارسی (Persian)**](docs/README.fa.md)

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-234E5E.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](pyproject.toml)
[![CI](https://github.com/erfanhita/serptect/actions/workflows/ci.yml/badge.svg)](https://github.com/erfanhita/serptect/actions/workflows/ci.yml)
[![Release](https://img.shields.io/badge/Release-v1.2.0-1E5631.svg)](CHANGELOG.md)
[![MCP: 94 Tools](https://img.shields.io/badge/MCP-94_Tools-2563EB.svg)](#let-your-ai-agent-set-up--run-serptect-1-prompt)
[![Web UI: EN / FA](https://img.shields.io/badge/Web_UI-FastAPI_EN%2FFA-009688.svg)](#english-dashboard-showcase)
[![Support: USDT BEP20](https://img.shields.io/badge/Support-USDT_BEP20-26A17B.svg)](docs/SUPPORT.md)

Stop paying annual per-seat fees for desktop crawlers or juggling 5 spreadsheets per site. Give your AI coding agent one prompt to connect SerpTect, or run a single CLI command to get an offline HTML audit, Search Console stats, keyword CSV clustering, backlink disavow screening, speed diagnostics, and GEO bot checks.

If SerpTect saves you an hour of audit work or finds a hidden SEO bug, please **give it a Star** so more developers and SEOs discover it.

[1-Prompt AI Setup](#let-your-ai-agent-set-up--run-serptect-1-prompt) · [Screenshots](#english-dashboard-showcase) · [Manual Quick Start](#manual-quick-start-30-seconds) · [Comparison](#serptect-vs-paid-crawlers) · [Product Page](https://erfanhita.com/projects/serptect/) · [Support (USDT)](docs/SUPPORT.md)

</div>

---

<div align="center">
  <img src="./docs/screenshots/serptect-demo-en.gif" alt="SerpTect English FastAPI dashboard animated walkthrough: Overview, Keywords CSV and Page Architecture, Search Console CSV import, Speed/Disavow/Monitor toolkit, and Projects management" width="900" />
</div>

---

## Let Your AI Agent Set Up & Run SerpTect (1 Prompt)

SerpTect ships **94 MCP tools** with built-in operating instructions (`SERPTECT_MCP_INSTRUCTIONS`) and a `get_ai_quickstart_guide` tool. Connect **Claude Code**, **Google Antigravity**, **Cursor**, or **Claude Desktop**, and the agent automatically learns every tool, provenance rule, and workflow. You do not need to explain SerpTect internals.

Paste this single prompt into your AI coding agent:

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
- It registers the MCP server using exact local paths and keeps every site isolated in `tenants/<slug>/data/tenant_seo.db`.
- It reads your own `SKILL.md` rules in read-only mode, runs real audits through `SSRFGuard`, and returns prioritized fixes tagged with honest provenance (`FIRST_PARTY_MEASURED`, `FIELD_OBSERVED`, `USER_IMPORTED`, `THIRD_PARTY_ESTIMATE`, or `MODEL_HYPOTHESIS`).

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

# Fast core install: CLI + FastAPI Web UI + 94-tool MCP server
pip install -e .

# Optional extras for Scrapy crawling, Playwright DOM diffing, ML clustering, or PDF export:
# pip install -e ".[crawler,browser,analytics,dev]"
# playwright install chromium
```

### 2. Run One-Line Real-World SEO Commands

```bash
# Technical SEO + Schema/JSON-LD + /llms.txt + 27 AI bots -> offline HTML & JSON report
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

### 3. Launch the Demo & Bilingual Web UI (or Remove Demo Anytime)

```bash
serptect demo
serptect web --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. **`DemoTech Store (seo_demo_001)`** loads immediately with sample findings, keyword clusters, and architecture rows. Click **`Delete Demo`** in **Settings → Projects** (or run `serptect delete seo_demo_001 --yes`) when you are ready to work only on your own sites.

### 4. Docker (One Command)

```bash
docker compose up --build
```

The container pre-loads the demo project and binds strictly to `http://127.0.0.1:8000` on your host machine. Set `SERPTECT_DEFAULT_LANG=fa` for Persian RTL.

---

## Real-World SEO Example (Zero Config)

For example, suppose you run `serptect audit https://your-site.com/ --geo --html report.html`. In under 3 seconds, SerpTect checks:
- HTTP status and multi-hop `301`/`302` redirect chains.
- Desktop title pixel width (`<= 580 px`) and meta description pixel width (`<= 920 px`).
- Canonical URLs, `<h1>` structure, internal/external links, and images missing `alt` text.
- JSON-LD `@graph`, OpenGraph, Microdata, `/llms.txt` validity, and `robots.txt` rules across **27 AI crawlers** (`GPTBot`, `OAI-SearchBot`, `ClaudeBot`, `PerplexityBot`, and 23 others).
- Every finding is written to a zero-CDN standalone HTML file you can email directly to a developer or client.

---

## SerpTect vs. Paid Crawlers

| Capability | Screaming Frog (Paid) | Sitebulb (Paid) | SerpTect v1.2.0 (Apache 2.0) |
| :--- | :---: | :---: | :---: |
| **License & Price** | Annual per-seat fee | Annual per-seat fee | **Free / Apache 2.0** |
| **1-Prompt AI Agent Setup (MCP)** | No | No | **94 self-documenting MCP tools** |
| **Custom `SKILL.md` Rules Support** | No | No | **Read-only via `SERPTECT_GLOBAL_SKILLS_DIR`** |
| **GSC CSV/ZIP Import (No OAuth)** | API only | API only | **Built-in Web UI, CLI & MCP** |
| **Keywords CSV Import + Intent Tagging** | Manual sheets | Manual sheets | **Built-in (5 presets + EN/FA)** |
| **Backlink Spam & Safe `disavow.txt`** | No | No | **Built-in (`serptect disavow`)** |
| **Speed / CWV Readiness + Monitor** | PSI API config | Partial | **Built-in zero-key + optional PSI** |
| **Raw HTML vs. Playwright DOM Diff** | JS render toggle | Chrome crawl | **Dual-layer SSRF-guarded** |
| **Site Architecture & Keyword Mapping** | External sheets | External sheets | **Built-in parent/child URL map (zero cannibalization)** |
| **GEO / `/llms.txt` / 27 AI Bots** | Custom extract | Limited | **Built-in `SchemaGeoAnalyzer`** |
| **Isolated Per-Site SQLite WAL** | Project files | Local DB | **Strict `PathGuard` isolation** |
| **Bilingual EN (LTR) / FA (RTL) UI** | English | English | **Live navbar toggle** |

*Honest scope note: SerpTect does not replace a global cloud backlink index or third-party search volume database (like Ahrefs or Semrush). Export CSVs from those tools or Google Search Console and import them into SerpTect for analysis, mapping, and action.*

---

## Architecture & Verification (`170` Core Modules · `101` Routes · `94` MCP Tools)

- **`core/cli.py`**: Unified `serptect` CLI (`audit`, `speed`, `gsc`, `keywords`, `disavow`, `monitor`, `demo`, `delete`, `web`, `mcp`, `mcp-config`, `skills`, `version`).
- **`core/crawler/`**: SSRF-guarded `Scrapy` crawler, `Playwright` DOM renderer, `Crawl4AI` adapter, internal PageRank & orphan graph (`pagerank.py`), redirect tracer, and `SchemaGeoAnalyzer`.
- **`core/application/`**: `gsc_csv_importer.py`, `keywords_csv_importer.py`, `backlink_disavow.py`, `speed_audit.py`, `monitor_service.py`, `tenant_use_cases.py`, and reporting services.
- **`core/keywords/` & `core/url_manager/`**: Deterministic intent classifier, clustering, structured URL-to-keyword mapping adapter (21-column page schema), `.xlsx` master workbook exporter, and Nginx / `.htaccess` / Next.js redirect synthesizer.
- **`core/security/` & `core/db/`**: Fail-closed `PathGuard`, `PreToolGuard`, and `PROD_DB_GUARD` isolating `tenants/<slug>/data/tenant_seo.db`.
- **`core/web/` & `core/mcp_server.py`**: Bilingual EN/FA FastAPI dashboard (`101` routes, localhost-only default bind and CORS) and `94`-tool self-documenting MCP server.

Run the isolated verification suite locally:

```bash
pip install -e ".[dev]"
pytest -q
```

**`332 passed, 10 skipped`** across `63` test files (`236` Python files total), verified automatically on GitHub Actions CI for **Python 3.11 and 3.12**.

---

## Contributing & Community

Read [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), open issues with `.github/ISSUE_TEMPLATE/`, join [GitHub Discussions](https://github.com/erfanhita/serptect/discussions), and track releases in [CHANGELOG.md](CHANGELOG.md).

## Frequently Asked Questions

**Does the public repo include private client data or personal skills?**
No. Only the sanitized Python engines, Web UI, CLI, MCP server, tests, and `tenants/_template/` are published. Private tenants, credentials, databases, and personal `SKILL.md` directories stay strictly outside Git.

**Can I use SerpTect without Google Cloud OAuth credentials?**
Yes. Export a `.zip` or `.csv` file from Google Search Console (`Performance → Export → Download CSV`) and upload it through the Web UI or `serptect gsc import`.

**What happens when I connect my own `SKILL.md` folder to MCP?**
Set `SERPTECT_GLOBAL_SKILLS_DIR` (or pass `--skills-dir` to `serptect mcp-config`). Your AI agent discovers those skills read-only via `list_installed_skills` and reads them via `get_skill_specification` without modifying your files.

**Which license covers SerpTect?**
SerpTect is open source under the [Apache License 2.0](LICENSE).

---

## Maintainer & Links

- **Author:** [Erfan Hita](https://github.com/erfanhita) · [erfanhita.com](https://erfanhita.com/) · [SerpTect Product Page](https://erfanhita.com/projects/serptect/)
- **Releases:** [v1.2.0 Release Notes](https://github.com/erfanhita/serptect/releases/tag/v1.2.0) · [CHANGELOG.md](CHANGELOG.md)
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
