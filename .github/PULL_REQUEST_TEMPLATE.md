## Summary
<!-- Briefly describe what this PR fixes or adds -->

## Checklist
- [ ] `pytest -q` passes locally
- [ ] No private client data, `.env`, credentials, or SQLite `*.db` files included
- [ ] Live fetches route through `core.crawler.security.SSRFGuard`
- [ ] Docs updated if user-facing behavior changed
