# ADR-0002 — Operator-owned authenticated browser session

**Decision date:** 2026-12-13  
**Status:** accepted by project owner.

## Context and superseded assumption

The original v1.0 requirements stated "anonymous access only" and "no marketplace login." This assumption is **superseded**. The project owner clarified that Price Hunter automates ordinary user-visible browser interactions with marketplace search/category pages, using the operator's own existing account when required. Telegram is only an alert transport, never an input or authentication channel.

## Decision

Use an optional, visible Playwright/Chromium persistent browser context with a **dedicated application profile** outside the repository. The operator completes sign-in, MFA, consent and any access challenges manually. UI permits opening/closing the browser and viewing basic status. The application does not collect passwords, export cookies, or automate login. No automatic purchases or cart actions. Anonymous browsing remains possible.

Account login is not blanket permission for automated harvesting. Any live catalog automation is separately authorized per marketplace, bounded, and stopped on access restrictions. Until a verified allowed integration is available, scenario-check buttons use explicitly labeled fixture data only.

## Consequences

- Remove old anonymous-only statement from requirements and Codex instructions.
- Add profile lifecycle and local-only UI controls; protect state-changing endpoints against CSRF/cross-origin requests.
- Keep browser sessions local, exclude from Git, and avoid remote browser services or shared automation profiles.
- Telegram/SMTP remain outbound notification channels only.
- Future live adapters must capture displayed account/region/price conditions and obey the marketplace's terms, quotas and consent boundaries.
