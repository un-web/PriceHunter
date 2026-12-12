"""Browser-agnostic, bounded public catalog navigation primitives."""

import asyncio
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from urllib.parse import urlsplit


class BrowserStatus(StrEnum):
    OK = "ok"
    CAPTCHA = "captcha"
    ACCESS_RESTRICTED = "access_restricted"
    TIMEOUT = "timeout"
    NAVIGATION_ERROR = "navigation_error"
    INVALID_URL = "invalid_url"
    LIMIT_REACHED = "limit_reached"


@dataclass(frozen=True)
class NavigationPolicy:
    """Explicitly allowed domains and finite operation limits."""

    allowed_hosts: frozenset[str]
    max_visits: int = 50
    timeout_seconds: float = 30.0

    def __post_init__(self) -> None:
        if not self.allowed_hosts:
            raise ValueError("allowed_hosts must not be empty")
        if not 1 <= self.max_visits <= 500:
            raise ValueError("max_visits must be within 1..500")
        if not 1 <= self.timeout_seconds <= 120:
            raise ValueError("timeout_seconds must be within 1..120")


@dataclass(frozen=True)
class BrowserResult:
    status: BrowserStatus
    url: str
    text: str | None = None
    reason: str | None = None


class BrowserDriver(Protocol):
    async def open(self, url: str) -> None: ...

    async def visible_text(self) -> str: ...

    async def close(self) -> None: ...


class BrowserEngine:
    """Control driver navigation without attempting to bypass access controls."""

    def __init__(self, driver: BrowserDriver, policy: NavigationPolicy) -> None:
        self.driver = driver
        self.policy = policy
        self.visits = 0
        self.stopped = False

    def _permitted(self, url: str) -> bool:
        try:
            parts = urlsplit(url)
        except ValueError:
            return False
        return (
            parts.scheme in ("https", "http")
            and parts.hostname is not None
            and parts.hostname.casefold() in self.policy.allowed_hosts
            and parts.username is None
            and parts.password is None
        )

    async def visit(self, url: str) -> BrowserResult:
        if self.stopped or self.visits >= self.policy.max_visits:
            return BrowserResult(
                BrowserStatus.LIMIT_REACHED, url, reason="bounded session stopped"
            )
        if not self._permitted(url):
            return BrowserResult(
                BrowserStatus.INVALID_URL, url, reason="outside explicit allowlist"
            )

        self.visits += 1
        try:
            await asyncio.wait_for(
                self.driver.open(url), timeout=self.policy.timeout_seconds
            )
            text = await asyncio.wait_for(
                self.driver.visible_text(), timeout=self.policy.timeout_seconds
            )
        except TimeoutError:
            return BrowserResult(BrowserStatus.TIMEOUT, url)
        except asyncio.CancelledError:
            raise
        except Exception:
            return BrowserResult(
                BrowserStatus.NAVIGATION_ERROR,
                url,
                reason="driver navigation failed",
            )

        normalized = text.casefold()
        if "captcha" in normalized or "капча" in normalized:
            self.stopped = True
            return BrowserResult(BrowserStatus.CAPTCHA, url)
        if any(
            term in normalized
            for term in (
                "access denied",
                "доступ ограничен",
                "too many requests",
                "rate limit exceeded",
            )
        ):
            self.stopped = True
            return BrowserResult(BrowserStatus.ACCESS_RESTRICTED, url)
        return BrowserResult(BrowserStatus.OK, url, text=text)

    async def close(self) -> None:
        self.stopped = True
        await self.driver.close()
