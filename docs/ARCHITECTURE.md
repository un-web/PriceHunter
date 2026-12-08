# Architecture

Modular monolith, local deployment, persistent queue and domain logic independent of site adapters.

```text
UI/API -> Scenario manager -> Scheduler/Job queue -> Executor
                                          -> Marketplace adapter -> Observations
Observations -> Normalization -> Price history -> Anomaly detector
Anomaly detector -> Product/price verification -> Persistent notification outbox
Outbox -> Telegram and SMTP (independent retries)
DB -> Dashboard, history, diagnostics
```

## Boundaries
- `app/domain`: scenarios, products, offers, prices and anomaly events.
- `app/marketplaces`: common async adapter contract, fake adapter, site adapters.
- `app/browser`: browser lifecycle/navigation, only when authorized.
- `app/scenarios`, `app/scheduler`: validation, scheduling, persistence, lifecycle.
- `app/collector`: raw observations, provenance and normalization.
- `app/analytics`: baselines, matching and anomaly detection.
- `app/database`: SQLAlchemy models, migrations, repositories.
- `app/notifications`: durable outbox, Telegram and SMTP transports.
- `app/api`, `app/web`: local application and UI.

## Data invariants
Product model is distinct from marketplace offer, seller, variant and price observation. Money is Decimal or integer minor units plus ISO currency, never float. UTC timestamps, region and price conditions must be recorded. Anomaly detection yields an explainable candidate with evidence/confidence. No unsupported comparison of differing SKUs or prices with different shipping/payment conditions.

## Operational invariants
One job is a scenario-marketplace execution. Scheduler persists due times, run status, attempts and next retry. Site failures isolate adapters; persistent outbox records each channel independently. Limit resource use based on measured throughput, not assumed 200 scenarios can run simultaneously.
