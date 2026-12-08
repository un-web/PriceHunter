# Codex instructions — Price Hunter

Read README.md, ROADMAP.md, docs/REQUIREMENTS.md, docs/ARCHITECTURE.md, docs/SECURITY.md and relevant documentation before any implementation.

## Mission
Build a local single-user app finding anomalously low prices in public search/category catalogs of Ozon, Wildberries, Yandex Market, Megamarket and AliExpress. No marketplace login, shopping cart monitoring or automated purchase. 50–200 manually managed scenarios. Telegram and email alerts.

## Stack and boundaries
Proposed: Python 3.12+, Playwright/Chromium only where allowed, FastAPI, Pydantic, SQLAlchemy + Alembic, SQLite WAL, APScheduler, Jinja2 + HTMX, Chart.js, pytest, Ruff. Keep domain code independent of browser, sites, storage and messaging. Use dependency injection and independent marketplace adapters.

## Rules
- Work on the assigned issue only. Feature branch -> PR -> user approval; never merge or push feature code directly to main.
- Implement tests with fixtures and fake adapters before live marketplace access. Never call real marketplaces or send messages from CI.
- Use Decimal or integer minor units for prices, never float; preserve currency, region, seller, variant, price conditions, UTC observation timestamp and provenance.
- Respect marketplace terms, robots and published limits where applicable. Stop on CAPTCHA, access-denied or rate-limit; no bypasses or identity/proxy rotation to evade restrictions.
- Never commit secrets, local databases, browser profiles, cookies, personal data or logs. Redact sensitive details.
- Missing results are not sold-out evidence. Distinguish parse errors, access restrictions, unavailable items and empty lists.
- Do not claim untested integration works. Record significant architecture decisions in docs/decisions/.
- Do not change agreed requirements or start another milestone without approval.

## Definition of done
Acceptance criteria met; relevant deterministic tests and lint run; docs updated; limitations recorded; PR opened. Report in Russian: changed files, behavior, test results, risks and next proposed issue.
