# Requirements v1.1 — operator-browser mode (13 December 2026)

## Confirmed
- Detect **anomalously low prices** while viewing public marketplace catalogs, not cart prices.
- Five targets: Ozon, Wildberries, Yandex Market, Megamarket, AliExpress.
- Local, single-user application. **Operator-owned browser session is supported**: the user signs into their own marketplace account interactively in a normal visible Chromium session; the app never requests or stores account passwords. Anonymous access is optional and is no longer a restriction.
- Operator manually creates/edits 50–200 search/category scenarios; scheduled execution is automatic.
- Browser UI automation may navigate a search/category, apply available filters, inspect user-visible listings and capture displayed prices for later local analysis, where permitted by applicable site terms and controls.
- Analyze candidate prices and track history when feasible; **Telegram and email are notification channels only**, not marketplace data providers or automation controllers.
- Never buy automatically.

## Browser control and MVP acceptance
- Local UI shows session status and provides explicit Open browser, Close browser and Run test check controls.
- A dedicated persistent Chromium profile under the local ignored data directory can retain the user's own sign-in between runs. The operator performs sign-in and any consent/MFA manually; there is no automated credentials entry, CAPTCHA handling or challenge bypass.
- Browser opening does **not** imply permission to automate a given marketplace. Real catalog automation remains per-site opt-in, subject to access feasibility; until approved, Run test check uses offline fixtures and clearly labels synthetic results.
- No checkout, purchasing, payment changes, stealth, or transfer/export of browser profile/cookies.
- The UI must be localhost-only and protect all state-changing routes from cross-origin/CSRF requests.

## Dashboard and catalog watchlist (14 December 2026)

Use responsive page navigation on phone, tablet and desktop. Scenarios have an optional user-named folder. Compare anomalies across searches in one folder while retaining each scenario’s thresholds. Confirmed Telegram and email alerts include the folder and scenario recorded at detection.

The operator manually maintains a separate watchlist of catalog product links. Read prices from catalog observations, preserving the seller, variant, region, conditions and observation time. The list is local to Price Hunter. Personal marketplace carts and checkout remain outside the collection boundary.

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
