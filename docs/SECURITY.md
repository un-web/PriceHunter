# Security and compliance

Repository is currently public. No tokens, SMTP credentials, Telegram chat identifiers, cookies, browser profiles, recipient emails, local databases, logs or personal information in commits.

Use local environment and appropriate OS credential management for secrets. Include only sanitized examples. Redact URLs if query parameters contain sensitive information.

Treat marketplace HTML and product data as untrusted input. Never execute site content as code; escape UI content, validate URLs and inputs.

Respect marketplace terms and published restrictions. Prefer permitted APIs, exports and public documented integrations when available. Stop on CAPTCHA, rate limiting, access denied or explicit restriction. No anti-bot bypass, fingerprint spoofing, proxy rotation to evade restrictions, automated CAPTCHA solutions or hidden internal API assumptions. Record per-marketplace feasibility before implementing a live adapter.

Do not run live browsing or notification sends in CI. For operator safety, only bind the local dashboard to localhost by default; require explicit opt-in for remote access.
