# Connecting AI Agents & Custom Skills to SerpTect (95 MCP Tools)

SerpTect ships a self-documenting **Model Context Protocol (MCP)** server (`serptect mcp`) with **95 tools** and built-in operating instructions (`SERPTECT_MCP_INSTRUCTIONS`). When you connect **Claude Code**, **Google Antigravity**, **Cursor**, or **Claude Desktop**, your AI agent automatically reads every tool recipe, provenance tag rule, and tenant isolation boundary.

---

## 1. One-Prompt Setup (Easiest Way)

Paste one of these prompts straight into your AI coding agent.

### English Prompt

```text
Clone https://github.com/erfanhita/serptect.git into ./serptect, create a Python venv,
run `pip install -e .`, and register its MCP server for my current client using
`serptect mcp-config`. If I have a custom SKILL.md folder, attach it via
SERPTECT_GLOBAL_SKILLS_DIR so you follow my checklists read-only.
Then call `list_tenants`, `list_installed_skills`, and `get_ai_quickstart_guide`.
Finally, create a project for https://YOUR-DOMAIN.com and run a full technical SEO,
GEO / AI bot, and page speed audit with exact data_provenance labels.
```

### Persian Prompt

```text
مخزن https://github.com/erfanhita/serptect.git را در مسیر ./serptect کلون کن،
یک محیط مجازی پایتون بساز و با `pip install -e .` نصبش کن.
بعد با دستور `serptect mcp-config` این سرور MCP را به کلاینت فعلی من وصل کن.
اگر پوشه اسکیل‌های شخصی (SKILL.md) دارم، آن را از طریق `SERPTECT_GLOBAL_SKILLS_DIR` فقط‌به‌صورت خواندنی متصل کن.
در ادامه ابزارهای `list_tenants`، `list_installed_skills` و `get_ai_quickstart_guide` را اجرا کن.
در پایان یک پروژه برای https://YOUR-DOMAIN.com بساز و بررسی سئو تکنیکال، اسکیما،
وضعیت ۲۷ ربات هوش مصنوعی و سرعت صفحه را با برچسب اصالت داده گزارش بده.
```

---

## 2. Generate Exact Config Manually (`serptect mcp-config`)

```bash
# Claude Code (prints the ready-to-run `claude mcp add` command)
serptect mcp-config --client claude-code

# Google Antigravity
serptect mcp-config --client antigravity

# Claude Desktop
serptect mcp-config --client claude-desktop

# Cursor
serptect mcp-config --client cursor

# Optionally attach your OWN private read-only SKILL.md folder:
serptect mcp-config --client claude-code --skills-dir /path/to/your/skills
```

Every generated snippet uses your local executable path, sets `SERPTECT_HOME` so tenant databases stay isolated, and keeps all SEO data on your machine.

---

## 3. Attach Your Own Skills (`SKILL.md`)

SerpTect discovers skills in two places:

1. **Workspace skills (`skills/<slug>/SKILL.md`)** — project-specific SOPs and scripts.
2. **External read-only skills (`SERPTECT_GLOBAL_SKILLS_DIR`)** — your personal reusable skill pack kept completely outside this repository.

```bash
# List workspace + external skills visible to SerpTect & MCP
serptect skills list

# Create a blank starter SKILL.md template under skills/
serptect skills init my-technical-checklist
```

---

## 4. Key MCP Tools Highlight (95 Total)

| Tool | Purpose |
| :--- | :--- |
| `get_ai_quickstart_guide` | Returns recipes, rules, and recommended first calls |
| `run_full_site_audit` | Runs the 5-layer full-site audit (Scrapy, mobile Playwright DOM diff, optional SiteOne HTTP assets, `lychee`/`httpx` outbound 404s, GEO, and optional local Lighthouse CWV) |
| `list_tenants` / `create_tenant` / `delete_project` | Manage isolated per-site SQLite workspaces (`delete_project` requires `confirm=True`) |
| `list_installed_skills` / `get_skill_specification` | Discover and read your custom `SKILL.md` skills read-only |
| `audit_single_url_geo` | SSRF-guarded technical SEO + JSON-LD + `/llms.txt` + 27 AI bot audit |
| `run_page_speed_audit` | TTFB, HTML size, compression, caching, render-blocking JS & CLS image risks |
| `get_gsc_csv_imports` | Read Search Console CSV/ZIP exports stored locally (no OAuth required) |
| `import_keywords_csv` / `get_imported_keywords` | Import & filter Semrush, Ahrefs, Keyword Planner, KWFinder, Ubersuggest CSVs |
| `audit_backlinks_and_build_disavow` | Screen backlink CSVs, protect trusted domains, build safe `disavow.txt` |
| `add_monitor_target` / `list_monitor_targets_and_alerts` / `run_monitor_checks` | Watch critical URLs for HTTP, canonical, noindex, H1, or GEO regressions |
| `run_technical_audit` / `diff_crawl_runs` | Multi-page crawl execution and before/after regression diffs |
| `run_page_architecture` / `get_keyword_url_map` | 21-field parent/child URL mapping and cannibalization control |

---

## 5. Starter Prompts After Connection

- *"List my SerpTect tenants and run `list_installed_skills` so you follow my checklists."*
- *"Run `audit_single_url_geo` and `run_page_speed_audit` on `https://example.org/` and list the top 5 fixes with provenance tags."*
- *"Inspect imported Search Console queries for `my_site` via `get_gsc_csv_imports` and propose parent/child pages without cannibalizing existing URLs."*
- *"Audit this backlink CSV via `audit_backlinks_and_build_disavow` and keep every domain marked for human review."*
- *"Add my top 5 landing pages to `add_monitor_target` and run `run_monitor_checks`."*
