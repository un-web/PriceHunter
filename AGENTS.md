# Codex instructions — Price Hunter

Read README.md, ROADMAP.md, docs/REQUIREMENTS.md, docs/ARCHITECTURE.md, docs/SECURITY.md and relevant documentation before any implementation.

## Mission
Build a local single-user app finding anomalously low prices in public search/category catalogs of Ozon, Wildberries, Yandex Market, Megamarket and AliExpress. Operator signs into their own marketplace accounts manually in a visible, dedicated browser profile when needed; no automated sign-in, credential collection, shopping cart monitoring or automated purchase. 50–200 manually managed scenarios. Telegram and email alerts.

## Stack and boundaries
Proposed: Python 3.12+, Playwright/Chromium only where allowed, FastAPI, Pydantic, SQLAlchemy + Alembic, SQLite WAL, APScheduler, Jinja2 + HTMX, Chart.js, pytest, Ruff. Keep domain code independent of browser, sites, storage and messaging. Use dependency injection and independent marketplace adapters.

## Rules
- Work on the assigned issue only. Feature branch -> PR -> green CI and technical review -> merge; the owner has authorized automatic merging when acceptance criteria and checks pass. Never push feature code directly to main.
- Implement tests with fixtures and fake adapters before live marketplace access. Never call real marketplaces or send messages from CI.
- Use Decimal or integer minor units for prices, never float; preserve currency, region, seller, variant, price conditions, UTC observation timestamp and provenance.
- Browser-session login is interactive and local; credentials and cookies never leave the dedicated profile. Telegram sends alerts and supports operator-approved scenario commands from the paired private chat. Do not assert that login authorizes crawling. Respect marketplace terms, robots and published limits where applicable. Stop on CAPTCHA, access-denied or rate-limit; no bypasses or identity/proxy rotation to evade restrictions.
- Never commit secrets, local databases, browser profiles, cookies, personal data or logs. Redact sensitive details.
- Missing results are not sold-out evidence. Distinguish parse errors, access restrictions, unavailable items and empty lists.
- Do not claim untested integration works. Record significant architecture decisions in docs/decisions/.
- Requirements change v1.1 on 2026-12-13 explicitly supersedes anonymous-only access; user approved browser account mode. Other material scope changes need approval.

## Definition of done
Acceptance criteria met; relevant deterministic tests and lint run; docs updated; limitations recorded; PR opened. Report in Russian: changed files, behavior, test results, risks and next proposed issue.
