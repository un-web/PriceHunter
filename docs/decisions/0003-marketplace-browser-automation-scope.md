# ADR-0003 — Separation of browser controls and catalog automation

**Date:** 2026-12-13  
**Status:** accepted.

Opening a visible browser with the user's locally stored session is separate from collecting catalog data. UI session controls must not automatically navigate a marketplace or scrape pages. The "Run test check" action is backed only by deterministic fixtures until a particular site is approved and its adapter passes manual testing. No CAPTCHA/MFA bypass, fingerprint spoofing, proxy evasion or hidden APIs. Report unsupported and blocked functionality honestly.
