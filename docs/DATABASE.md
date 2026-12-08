# Data model proposal

Core tables: `marketplaces`, `scenarios`, `scenario_marketplaces`, `jobs`, `runs`, `products`, `offers`, `observations`, `price_history`, `anomalies`, `notification_outbox`, `delivery_attempts`, `settings`.

A product is the normalized model/spec; offer identifies a marketplace listing + seller + variant. Observations hold raw/provenance and parsing status. Price history is append-only and retains currency, conditions, region, shipping and UTC time. Anomalies point to reference evidence and verification status. Outbox has per-channel delivery state and idempotency key.

Use SQLAlchemy and Alembic; SQLite WAL for local single-user application, with foreign keys enabled and explicit transaction boundaries. Store monetary amounts as integer minor units or Decimal normalized to database integer, never floating point.
