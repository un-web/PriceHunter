# Acceptance criteria

## v0.1
- Python project installs from declared dependencies.
- Validated configuration and scenario schema support query/category, filters, schedule and thresholds.
- Schema migrations create database consistently; money is not float.
- Marketplace abstract adapter and a working deterministic fake are supplied.
- Tests run without internet or credentials and CI runs lint/tests.
- No real requests or notification sends in test suite.

## Product v1.0
- Operator can manage up to 200 scenario configurations and execute schedules, pausing individual sites/scenarios.
- Results preserve source, price conditions, SKU/variant, region and observation time where available.
- Explainable anomaly candidates; unverified offers cannot masquerade as confirmed.
- Telegram and email sent independently with persistent retry/dedup.
- Application recovers pending jobs and notifications after restart.
- Local UI shows scenario/job/adapter states, historical observations and audit trail.
- Each live marketplace adapter has feasibility evidence and independent validation. Unsupported sites are explicitly marked, never fabricated.
- No auto-purchase, no marketplace auth and no protection bypass.
