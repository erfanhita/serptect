# Contributing to SerpTect

Thank you for helping improve **SerpTect**! Contributions of bug reports, feature ideas, documentation fixes, tests, and pull requests are welcome.

## Development Setup

```bash
git clone https://github.com/erfanhita/serptect.git
cd serptect

python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[crawler,analytics,dev]"
cp .env.example .env
```

For Playwright DOM diffing tests or PDF exports, install optional extras:

```bash
pip install -e ".[browser,pdf]"
playwright install chromium
```

## Running Tests

Always run tests against isolated temporary fixtures (enforced automatically by `PROD_DB_GUARD`):

```bash
pytest -q
```

## Ground Rules

1. **No Private Data:** Never commit `.env`, credentials, SQLite databases (`*.db`), browser profiles, or real client domains/reports.
2. **Data Provenance Integrity:** Tag metrics honestly (`FIRST_PARTY_MEASURED`, `FIELD_OBSERVED`, `THIRD_PARTY_ESTIMATE`, `MODEL_HYPOTHESIS`) — never fabricate search volumes or scores.
3. **SSRF & Tenant Safety:** Route live HTTP fetches through `core.crawler.security.SSRFGuard` and keep per-tenant files isolated via `PathGuard`.
4. **Bilingual Polish:** UI changes should keep both English (`en` / LTR default) and Persian (`fa` / RTL) clean and legible.
5. **Focused PRs:** Keep pull requests scoped to one fix or feature and include targeted `pytest` coverage.

## Pull Request Checklist

- [ ] `pytest -q` passes locally
- [ ] No personal data, credentials, or client databases added
- [ ] Relevant documentation (`README.md` / `docs/README.fa.md`) updated if user-facing behavior changed
