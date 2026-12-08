# Roadmap

| Milestone | Work | Exit gate |
|---|---|---|
| v0.1 | Foundation: configuration, DB, adapter interface, fake adapter, tests, CI | Deterministic tests green |
| v0.2 | Browser engine, feasibility review, Ozon proof of concept | Documented safe access and manual validation |
| v0.3 | Normalization, price history, anomaly algorithms, product verification | Representative fixture tests pass |
| v0.4 | Telegram, email, persistent notification outbox | Mock transport and idempotency tests pass |
| v0.5 | Scheduler, scenario editor and dashboard | Restart recovery and scenario workflows pass |
| v0.6–v0.9 | WB, Yandex Market, Megamarket, AliExpress and cross-market matching | Per-market feasibility and accuracy verified |
| v1.0 | Reliability, capacity, backup, documentation | Measured throughput and acceptance checklist pass |

## Backlog IDs
PH-001 Bootstrap/CI; PH-002 config; PH-003 scenario models; PH-004 database/migrations; PH-005 adapter interface/fake; PH-006 logging; PH-007 access feasibility; PH-008 browser engine; PH-009 Ozon; PH-010 normalization; PH-011 price history; PH-012 anomaly engine; PH-013 verification; PH-014 notification outbox; PH-015 Telegram; PH-016 SMTP; PH-017 scheduler; PH-018 dashboard; PH-019 scenario editor; PH-020 Wildberries; PH-021 Yandex Market; PH-022 Megamarket; PH-023 AliExpress; PH-024 cross-market matching; PH-025 load testing; PH-026 recovery; PH-027 release docs.

Each live adapter is gated by a documented feasibility and acceptable-use assessment. Never bypass blocks to meet a milestone.
