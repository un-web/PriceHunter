# Testing strategy

- Unit: configuration validation, money/price parsing, variant identification, anomaly thresholds, statistics and dedup.
- Contract: the fake adapter and each real adapter implement the same contract; unavailable capabilities are reported explicitly.
- Persistence: migration round-trip, idempotent jobs, recovered runs and outbox after restart.
- Notification: mocked Telegram/SMTP; independent success, retry and permanent errors.
- UI/API: scenario CRUD, input validation, run status and escaping untrusted catalog text.
- Manual staging: site access verification and recorded sanitized fixture review; **not** in CI.
- Performance: execute 50–200 configured scenarios against fake adapters, measure scheduling delays, queue persistence and memory. Live throughput to be validated separately.

CI gate: Ruff lint/format and pytest, all offline and without real credentials. Do not claim passing test runs until CI actually executes.
