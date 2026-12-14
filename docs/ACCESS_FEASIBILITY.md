# PH-007 — access feasibility for public catalog monitoring

Assessment date: 2026-12-12. This is a conservative desk review of publicly discoverable official materials, **not** an authorization to crawl. Project scope: local, anonymous consumer-catalog browsing, 50–200 configured scenarios. No account login, checkout or bypasses.

## Decision matrix

| Marketplace | Status for anonymous automated catalog monitoring | Evidence | Integration decision |
| --- | --- | --- | --- |
| Ozon | RESTRICTED for automated consumer-site parsing | The [Ozon user agreement](https://docs.ozon.ru/legal/terms-of-use/user-agreement/) prohibits bots and parsers on its services. The [Ozon developer guidance](https://dev.ozon.ru/start/298-Seller-API-kak-izbezhat-blokirovok) directs automation to permitted public APIs. [Seller API](https://docs.ozon.ru/global/api/intro/) requires seller credentials. | PH-009 provides an offline fixture adapter. Live collection requires a documented permitted source or explicit authorization covering the intended use. |
| Wildberries | UNKNOWN — permission not established | Official [WB API docs](https://dev.wildberries.ru/docs/openapi/api-information) describe token/auth-based integration. Public docs availability does not imply public consumer-product data permission. | Do not assume seller API provides an anonymous shopping feed. |
| Yandex Market | UNKNOWN — permission not established | [Consumer terms](https://yandex.ru/legal/market_termsofuse/ru/) and [seller integration overview](https://www.yandex.ru/support/marketplace/ru/tools/api-modules) are different contexts. Seller APIs are not anonymous consumer catalog APIs. | Check binding consumer terms and any official consumer API/public data agreements. |
| Megamarket | UNKNOWN — permission not established | [Website terms](https://megamarket.ru/info/eula/) govern website use and mention API integrations; this does not establish a general catalog collection right. | Manual terms review and, where needed, permission before live integration. |
| AliExpress | CONDITIONAL / RESTRICTED — explicit clearance needed | Official [Terms of Use](https://terms.alicdn.com/legal-agreement/terms/suit_bu1_aliexpress/suit_bu1_aliexpress202204182115_66077.html), as updated in 2026, restrict uses of site content not expressly permitted and discuss automated/bot-like activity as a potential enforcement reason. | No automated live adapter without a documented permitted integration path or permission. |

## Key findings

1. Published seller APIs require business authentication or token-based access and must not be used as evidence that anonymous consumer catalog crawling is permitted.
2. Open product pages do not automatically mean that scheduled bulk data collection is permitted.
3. Before any live adapter, check site-specific current terms, robots guidance, documented rate restrictions, and whether the planned use is authorized for the chosen regional domain.
4. An access denial, CAPTCHA, unexpected challenge or rate limit causes the task to stop and record ACCESS_RESTRICTED / CAPTCHA; no retries intended to defeat the restriction.
5. The above statuses are intentionally conservative. **UNKNOWN is not SUPPORTED**.
6. Anonymous prices can differ by delivery region, promotion, payment method and user state. Record region and price conditions in every observation.

## Engineering gate for PH-008 and PH-009

- PH-008 may build a browser abstraction using mocks/local test HTML only.
- PH-009 (live Ozon) is gated on documented acceptable-use evidence or explicit permission; if unavailable, implement a fixture-based adapter and report UNSUPPORTED/UNKNOWN, not fabricated live results.
- Repeat this gate for Wildberries, Yandex Market, Megamarket and AliExpress.
- CI and unit tests must never contact live marketplace websites.
- Permission/evidence review must be rechecked before releasing live integrations because site policies can change.

## Open verification checklist

- [ ] Obtain/verify current official consumer website acceptable-use text for each regional domain.
- [ ] Verify robots guidance and whether it applies to the planned browser workflow.
- [ ] Identify permitted official feeds, partnership/public search APIs or approved export channels, including auth requirements and quotas.
- [ ] Record site-specific allowed limits or explicit permission (if obtained).
- [ ] Document manual staged validation of prices and variant/region availability.
- [ ] Set status to SUPPORTED only when positive evidence has been recorded, with date and citation.

This review does not give a blanket legal interpretation of any marketplace's policies.
