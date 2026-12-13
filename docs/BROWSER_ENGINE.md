# Browser engine — operator-owned session

The operator uses a normal visible Chromium browser, opened from the local UI, to sign into their own marketplace account when necessary. Playwright may automate allowed catalog navigation once a marketplace-specific adapter and permission gate are satisfied. The browser engine is separate from selectors, session management and domain decisions.

Responsibilities: dedicated persistent local profiles (never the default Chrome user profile), visible browser lifecycle, manual sign-in and MFA, navigation and region settings, safe waiting for content, timeouts, cancellation and restriction reporting. Do not collect cookies or export storage state. The browser profile contains secrets and must stay outside Git.

Functional user journey (only after integration approval): open catalog or search page -> apply supported public filters -> sort -> inspect listings -> open shortlisted product page -> read public price and variant -> persist observation.

Respect access restrictions and cease execution on CAPTCHA or blocked/rate-limited responses. Do not provide evasion behavior. Record a site capability matrix and browser availability evidence before any live implementation.


## First UI milestone
Browser start/stop and status controls are available locally; start opens `about:blank` for interactive sign-in, not automated catalog collection. A separate Run test check action executes deterministic offline fixture-based scanning, without reusing account cookies or making requests to marketplace websites.

Official Playwright documentation: https://playwright.dev/python/docs/api/class-browsertype and https://playwright.dev/python/docs/auth .
