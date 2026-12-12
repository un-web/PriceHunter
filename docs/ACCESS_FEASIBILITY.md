# PH-007 — access feasibility for public catalog monitoring

Assessment date: 2026-12-12. This is a conservative desk review of publicly discoverable official materials, **not** an authorization to crawl. Project scope: local, anonymous consumer-catalog browsing, 50–200 configured scenarios. No account login, checkout or bypasses.

## Decision matrix

| Marketplace | Status for anonymous automated catalog monitoring | Evidence | Integration decision |
| --- | --- | --- | --- |
| Ozon | UNKNOWN — permission not established | Official [Seller API](https://docs.ozon.ru/global/api/intro/) requires seller API credentials; [OAuth/app access](https://docs.ozon.ru/api/oauth-and-apps/) targets authorized apps, not anonymous consumer catalog collection. | No live adapter until consumer-site access rights and applicable restrictions are confirmed. |
| Wildberries | UNKNOWN — permission not established | Official [WB API docs](https://dev.wildberries.ru/docs/openapi/api-information) describe token/auth-based integration. Public docs availability does not imply public consumer-product data permission. | Do not assume seller API provides an anonymous shopping feed. |
| Yandex Market | UNKNOWN — permission not established | [Consumer terms](https://yandex.ru/legal/market_termsofuse/ru/) refer to a service license. The [documented seller API](https://yandex.ru/dev/market/partner-api/doc/ru/) manages seller data. | Confirm with Market whether a consumer feed supports anonymous monitoring and local history. |
| Megamarket | RESTRICTED for anonymous website collection | Section 1.5 of the [website terms](https://megamarket.ru/info/eula/) restricts extraction. Sections 3.1 and 4.1 of the [agent terms](https://megamarket.ru/info/ai-terms/) allow selected actions such as reading prices after account sign-in and user approval. The [OpenAPI](https://openapi.megamarket.ru/) serves seller integrations. | Seek a separate permitted feed that works without a marketplace account. |
| AliExpress | RESTRICTED for systematic collection from AliExpress.com | Section 3.2(a) of the [AliExpress.com terms](https://terms.alicdn.com/legal-agreement/terms/suit_bu1_aliexpress/suit_bu1_aliexpress202204182115_66077.html) requires written permission for systematic collection into a database. Confirm the applicable terms separately for other regional domains. | Obtain a permitted source with region and use rights documented before implementation. |

## First live test

The updated [WB API authorization guide](https://dev.wildberries.ru/knowledge-base/articles/019d49a1-0d73-71e9-be3e-b2c44567470c/sistema-avtorizatsii-wb-api)
confirms that documented WB API tokens grant access to store data.

The review has yet to confirm an anonymous catalog source for the first live
test. Request confirmation from one target marketplace for an official feed
or read-only endpoint that permits recurring query or category price checks
and local history. Ask for the supported regions, required credentials,
pagination and rate limits, applicable price conditions, and whether an
independently retrieved detail record is available for verification. A
source requiring a marketplace account or extra operator credentials falls
outside the current onboarding goal and requires a separate scope decision.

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
