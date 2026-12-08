# Browser engine

Chromium/Playwright can be used where terms and site access rules permit. The engine is separate from site selectors and domain decisions.

Responsibilities: lifecycle, navigation, consent and region handling, safe waiting for page content, bounded retries, timeouts, screen/page evidence for debugging (redacted), and cancellation.

Functional user journey: open public catalog or search page -> apply supported public filters -> sort -> inspect listings -> open shortlisted product page -> read public price and variant -> persist observation.

Respect access restrictions and cease execution on CAPTCHA or blocked/rate-limited responses. Do not provide evasion behavior. Record a site capability matrix and browser availability evidence before any live implementation.
