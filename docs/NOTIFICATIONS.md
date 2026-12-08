# Notifications

Required independent channels: Telegram Bot API and email through SMTP/TLS.

Each verified or explicitly labeled unverified anomaly event is persisted before send. Outbox uses stable idempotency key per anomaly+channel+significant price change, retry backoff with bounded attempts, independent per-channel state, and delivery audit. Do not notify on every identical scan result.

Suggested defaults (operator configurable): immediate candidate alert after verification, repeat after additional 5% drop, daily digest, fault summaries. These defaults await confirmation.

Message includes product, marketplace, variant, current price, reference basis, deviation, verification confidence, observation timestamp, region, and direct source link. Never imply checkout price where only a public listing price is known.
