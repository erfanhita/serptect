<div align="center">

# SerpTect

**Free, open-source Python CLI, MCP server, and bilingual EN/FA web dashboard for technical SEO audits, JavaScript rendering diffs, 21-field site architecture, and AI/GEO readiness — running 100% locally on your machine.**

**English** · [**فارسی (Persian)**](docs/README.fa.md)

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-234E5E.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](pyproject.toml)
[![CI](https://github.com/erfanhita/serptect/actions/workflows/ci.yml/badge.svg)](https://github.com/erfanhita/serptect/actions/workflows/ci.yml)
[![Release](https://img.shields.io/badge/Release-v1.1.0-1E5631.svg)](CHANGELOG.md)
[![Web UI: FastAPI EN/FA](https://img.shields.io/badge/Web_UI-FastAPI_%28EN%2FFA%29-009688.svg)](#3-launch-the-bilingual-web-ui)

Replace scattered spreadsheets and recurring cloud crawler fees. Run a **one-line SEO & GEO audit** in seconds, launch a local **Docker or FastAPI dashboard**, or connect SerpTect straight to **Claude Desktop, Cursor, or Antigravity via MCP**.

If SerpTect saves you time or catches a hidden technical SEO bug, consider giving it a **Star** — it helps other developers and SEOs find the project.

[One-Line Audit](#quick-start) · [MCP Setup](#mcp-server-claude-desktop--cursor--antigravity) · [Docker](#docker-one-command-launch) · [Comparison](#serptect-vs-traditional-crawlers) · [Product Page](https://erfanhita.com/projects/serptect/)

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

## Quick Start

### 1. Install (Lightweight Core or Full Extras)

```bash
git clone https://github.com/erfanhita/serptect.git
cd serptect

python3 -m venv .venv
source .venv/bin/activate

# Fast, lightweight core install (CLI + Web UI + MCP — no Chromium/WeasyPrint required)
pip install -e .

# Optional extras when you need Scrapy, Playwright DOM diffing, ML clustering, or PDF export:
# pip install -e ".[crawler,browser,analytics,dev]"
# playwright install chromium
```

### 2. Run a One-Line Live SEO & GEO Audit (Zero Config)

```bash
serptect audit https://erfanhita.com/ --geo --html report.html --json report.json
```

In seconds, SerpTect checks HTTP status, redirect hops, desktop pixel width estimates for `<title>` (`<= 580px`) and meta description (`<= 920px`), canonical tags, heading hierarchy, internal/external links, JSON-LD/OpenGraph/microdata, `/llms.txt`, and `robots.txt` access across **27 AI crawlers** — and writes a **zero-CDN standalone HTML report** you can open or share immediately.

### 3. Run the Demo & Launch the Bilingual Web UI

```bash
# Initializes an isolated sample project (DemoTech Store / seo_demo_001) and registers it in SQLite
serptect demo

# Launches the FastAPI dashboard on localhost (EN LTR by default; bound to 127.0.0.1 for safety)
serptect web --host 127.0.0.1 --port 8000

# Optional: start directly in Persian (RTL)
# serptect web --lang fa --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` — **`DemoTech Store (seo_demo_001)`** appears immediately with sample findings, keyword clusters, and architecture views.

*(The standalone scripts `python run_project.py --demo` and `python run_web.py` remain supported and also bind safely to `127.0.0.1` by default.)*

---

## Docker (One-Command Launch)

```bash
docker compose up --build
```

The container pre-loads the demo project and exposes the dashboard strictly on `http://127.0.0.1:8000` on your host machine. Set `SERPTECT_DEFAULT_LANG=fa` to default to Persian (RTL).

---

## Google Search Console (CSV / ZIP Import — No OAuth Needed)

Export directly from **Google Search Console → Performance → Export → Download CSV** (`.zip` or individual `.csv` files for Queries, Pages, Dates, Countries, or Devices) and import them straight into any isolated tenant:

```bash
serptect gsc import seo_demo_001 ~/Downloads/example.com-Performance.zip
serptect gsc stats seo_demo_001
```

You can also upload directly inside the Web UI (**Search Console → Import GSC CSV / ZIP**), and connected AI agents can query the imported metrics via the `get_gsc_csv_imports` MCP tool.

---

## AI Agents (Claude Code · Antigravity · Claude Desktop · Cursor) & Custom Skills

Generate exact, copy-paste MCP config for your local environment with one command (optionally attaching your own read-only `SKILL.md` skills directory):

```bash
# Claude Code (one-line command)
serptect mcp-config --client claude-code --skills-dir /path/to/your/skills

# Google Antigravity / Claude Desktop / Cursor (JSON config)
serptect mcp-config --client antigravity
serptect mcp-config --client cursor
serptect mcp-config --client claude-desktop

# Manage workspace & custom skills
serptect skills list
serptect skills init my-audit-checklist
```

Full step-by-step setup and starter prompts: **[docs/AI_AGENTS.md](docs/AI_AGENTS.md)**.

---

## SerpTect vs. Traditional Crawlers

| Capability | Screaming Frog (Paid) | Sitebulb (Paid) | SerpTect (Apache 2.0) |
| :--- | :---: | :---: | :---: |
| **Price & License** | Annual per-seat license | Annual per-seat license | **Free / Apache 2.0** |
| **One-Line CLI + Standalone HTML/JSON Report** | Partial (GUI/CLI) | GUI-first | **Built-in (`serptect audit`)** |
| **Raw HTML vs. Playwright DOM Diff** | Via JS rendering config | Via Chrome crawl | **Dual-layer SSRF-guarded** |
| **21-Field URL Architecture & Cannibalization Matrix** | External sheets | External sheets | **Built-in parent/child matrix** |
| **GEO / `/llms.txt` / 27 AI Bot Audit** | Manual custom extraction | Limited | **Built-in `SchemaGeoAnalyzer`** |
| **Per-Site Isolated SQLite WAL + PathGuard** | Project files | Local DB | **Strict tenant isolation** |
| **MCP Server for AI Agents** | No | No | **Built-in (`serptect mcp`)** |
| **Native Bilingual EN (LTR) / FA (RTL) Web UI** | English | English | **Live toggle (EN/FA)** |

---

## Core Architecture (`228` Python Files · `164` Core Modules · `91` FastAPI Routes)

- **`core/cli.py`**: Unified `serptect` CLI (`audit`, `demo`, `web`, `mcp`, `version`) with SSRF-guarded live fetching and zero-CDN HTML report export.
- **`core/crawler/`**: Multi-engine crawl execution (`scrapy_seo`, Playwright DOM worker, Crawl4AI adapter, Screaming Frog normalization), SSRF URL validator (`SSRFGuard`), internal PageRank & orphan graph analyzer (`pagerank.py`), hop-by-hop redirect tracer, and `SchemaGeoAnalyzer`.
- **`core/keywords/`**: Bilingual keyword normalizer, deterministic intent classifier, lexical clusterer, business-relevance scorer (`KeywordQualifier`), 21-field architecture adapter, and `.xlsx` master workbook exporter.
- **`core/url_manager/`**: Legacy sitemap/GSC migration synthesizer validating single-hop `301`/`410` maps and exporting Nginx / `.htaccess` / Next.js rules.
- **`core/security/` & `core/db/`**: Fail-closed `PathGuard` and `PreToolGuard` keeping each project's `tenants/<slug>/data/tenant_seo.db` (SQLite WAL) strictly isolated.
- **`core/web/` & `core/mcp_server.py`**: Bilingual EN/FA FastAPI dashboard (`91` route handlers) with localhost-only default CORS/bind and MCP server bindings.

Key optional environment variables (`.env.example`):
- `SERPTECT_DEFAULT_LANG`: `en` (English LTR default) or `fa` (Persian RTL). Switchable live from the Web UI navbar.
- `SERPTECT_HOME`: External private workspace root when keeping client tenants outside the code repository.
- `SERPTECT_CORS_ORIGINS`: Comma-separated list of allowed CORS origins (defaults to localhost only).
- `SERPTECT_GLOBAL_SKILLS_DIR`: Optional directory for external read-only domain skill definitions.
- `SERPTECT_PAGE_ARCH_ENGINE_DIR`: Optional path for external 21-field page architecture engine rules.

---

## Running Tests

```bash
pip install -e ".[dev]"
pytest -q
```

All tests (`61` test modules) run strictly against isolated temporary fixtures enforced by `PROD_DB_GUARD`, with zero impact on production tenant databases.

---

## Contributing & Community

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), open issues using the templates in `.github/ISSUE_TEMPLATE/`, and track releases in [CHANGELOG.md](CHANGELOG.md).

## Frequently Asked Questions

**Does SerpTect include private client workspaces or proprietary agency rules?**
No. Only the sanitized Python engines, bilingual FastAPI Web UI, CLI, MCP server bindings, tests, and a clean starter `tenants/_template/` directory are published.

**Why does `pip install -e .` skip Playwright and WeasyPrint?**
So you can install and run `serptect audit`, `serptect web`, and `serptect mcp` in seconds without heavy Chromium downloads or native Cairo/Pango system dependencies. Install optional extras (`pip install -e ".[browser,pdf]"`) whenever you need them.

**What license governs SerpTect?**
SerpTect is open source under the [Apache License 2.0](LICENSE).

---

## Maintainer & Links

- **Author:** [Erfan Hita](https://github.com/erfanhita) · [erfanhita.com](https://erfanhita.com/) · [SerpTect Product Page](https://erfanhita.com/projects/serptect/)
- **Releases & Changelog:** [CHANGELOG.md](CHANGELOG.md)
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
