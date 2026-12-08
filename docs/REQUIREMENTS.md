# Requirements v1.0 — baseline

## Confirmed
- Detect **anomalously low prices** while viewing public marketplace catalogs, not cart prices.
- Five targets: Ozon, Wildberries, Yandex Market, Megamarket, AliExpress.
- Anonymous access only. Local, single-user application.
- Operator manually creates/edits 50–200 search/category scenarios; scheduled execution is automatic.
- Analyze candidate prices and track history when feasible; alerts via Telegram and email.
- Never buy automatically.

## Scenario fields
Name, enabled flag, marketplace set, query or category reference, filters, exclusions, sort, price range, scan depth, schedule, priority, region, anomaly method/threshold, notification preferences. Expose unsupported per-site filtering clearly.

## Observation fields
Source, URL, source ID when visible, title, model/SKU/variant, seller, price, currency, price type and applicable conditions, shipping when visible, region, availability/uncertainty, timestamp in UTC and provenance. Do not represent listing price as final checkout price without evidence.

## Reliability
Recover queue and notification outbox after restart; don't lose historical records. Distinguish access denied, CAPTCHA, parse errors, empty page, missing price and out-of-stock evidence. Disappearance from search is not proof of unavailability.

## Proposed defaults, not user-approved
Anomaly threshold 35%; further drop 5% for repeats; detail-page verification; deduplication; daily digest; error alerts. Make configurable.

## Pending decisions
Local OS/RAM, operating hours, delivery region(s), exact sampling frequency, email provider, recipients. Earlier mentions of Windows 11 / 32GB were only proposals.
