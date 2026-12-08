# ADR-0001: Modular local monolith

Status: proposed.

Use a local Python application with clear module boundaries, SQLite WAL, a durable internal scheduler/outbox, and independent marketplace adapters. Reassess storage and concurrency using measurements after v0.5. No distributed infrastructure in the initial release.
