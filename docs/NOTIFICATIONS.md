# Notifications

Required independent channels: Telegram Bot API and email through SMTP/TLS.

Each verified or explicitly labeled unverified anomaly event is persisted before send. Outbox uses stable idempotency key per anomaly+channel+significant price change, retry backoff with bounded attempts, independent per-channel state, and delivery audit. Do not notify on every identical scan result.

Suggested defaults (operator configurable): immediate candidate alert after verification, repeat after additional 5% drop, daily digest, fault summaries. These defaults await confirmation.

Message includes product, marketplace, variant, current price, reference basis, deviation, verification confidence, observation timestamp, region, and direct source link. Never imply checkout price where only a public listing price is known.

## Telegram private chat setup

Put the dedicated bot token in the local `.env` as
`PRICEHUNTER_TELEGRAM_BOT_TOKEN`. Run
`price-hunter-dispatch --env-file .env --pair-telegram`, send the
displayed one-time `/start` command to that bot in a private chat, and
press Enter in the terminal. The command reads Bot API updates and
saves the selected chat locally. It sends no message and leaves the
outbox untouched.

Use a bot dedicated to Price Hunter. Pairing uses `getUpdates` and can
acknowledge older queued updates while searching. An existing webhook
or another active poller must be resolved separately. The pairing file
`telegram-pairing.json` in the local data directory contains the chat
identifier and a token fingerprint. Keep it private and out of Git.
Run pairing again after replacing the token. An explicit
`PRICEHUNTER_TELEGRAM_CHAT_ID` continues to work for manual setups.

Dispatch still defaults to dry run. Use `--send-confirmed` explicitly
to allow delivery through the paired chat.
