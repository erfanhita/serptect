# Connecting AI Agents & Custom Skills to SerpTect

SerpTect ships a built-in **Model Context Protocol (MCP)** server (`serptect mcp`) so your AI coding agent can audit pages, inspect Google Search Console data, manage your 21-field URL matrix, and run your own custom `SKILL.md` skills strictly inside isolated local SQLite workspaces.

---

## 1. Generate Ready-to-Paste Config Automatically

Run one command from inside your SerpTect environment:

```bash
# Claude Code (prints the exact one-line `claude mcp add` command)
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

Every generated snippet uses your actual local executable path, sets `SERPTECT_HOME` so tenant databases stay isolated, and never sends your SEO data to third-party servers.

---

## 2. Using Your Own Skills (`SKILL.md`)

SerpTect discovers skills in two clean places:

1. **Workspace skills (`skills/<slug>/SKILL.md`)** — project-specific SOPs and scripts.
2. **External read-only skills (`SERPTECT_GLOBAL_SKILLS_DIR`)** — your personal reusable skill pack kept completely outside this repository.

Useful commands:

```bash
# List all workspace + external skills visible to SerpTect & MCP
serptect skills list

# Scaffold a new blank SKILL.md template inside skills/
serptect skills init my-technical-checklist
```

Once connected via MCP, your AI agent can call:
- `list_installed_skills` — discover your available skills
- `get_skill_specification` — read your `SKILL.md` rules before acting
- `run_skill_quality_linter` — execute deterministic checks attached to a skill

---

## 3. Importing Google Search Console Data (No OAuth Setup Needed)

You do **not** need Google Cloud Console or a Service Account JSON to inspect your Search Console stats in SerpTect:

1. In Google Search Console, open **Performance → Search results**.
2. Click **Export → Download CSV** (you get a `.zip` containing `Chart.csv`, `Queries.csv`, `Pages.csv`, `Countries.csv`, and `Devices.csv`).
3. Import it via **Web UI** (*Search Console → Import GSC CSV / ZIP*) or **CLI**:

```bash
serptect gsc import my_site ~/Downloads/example.com-Performance.zip
serptect gsc stats my_site
```

*(Optional: if you prefer live automated API syncs, place your own read-only Service Account JSON at `data/gsc_credentials.json` or set `GSC_CREDENTIALS_PATH` in `.env`. Never commit credentials.)*

---

## 4. Starter Prompts for Claude Code / Antigravity / Cursor

- *"List my SerpTect tenants and run `list_installed_skills` so you follow my checklists."*
- *"Run a technical audit on `https://example.com/` with `run_technical_audit`, check AI bot access in `robots.txt`, and summarize the top 5 fixes with provenance tags."*
- *"Inspect the imported Search Console queries for `my_site` and propose parent/child page assignments without cannibalizing existing URLs."*
- *"Diff the last two crawl runs for `my_site` and flag any lost canonical tags, new 404s, or H1 regressions."*
