"""Explicit, offline-only one-shot worker orchestration."""

from .runner import WorkerResult, run_once, sync_jobs

__all__ = ["WorkerResult", "run_once", "sync_jobs"]
