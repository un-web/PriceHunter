"""Offline bounded navigation tests using a fake driver."""

import asyncio

import pytest

from app.browser import BrowserEngine, BrowserStatus, NavigationPolicy


class FakeDriver:
    def __init__(self, text: str = "public catalog") -> None:
        self.text = text
        self.urls: list[str] = []
        self.closed = False

    async def open(self, url: str) -> None:
        self.urls.append(url)

    async def visible_text(self) -> str:
        return self.text

    async def close(self) -> None:
        self.closed = True


def engine(driver: FakeDriver, max_visits: int = 2) -> BrowserEngine:
    policy = NavigationPolicy(
        allowed_hosts=frozenset({"example.test"}),
        max_visits=max_visits,
    )
    return BrowserEngine(driver, policy)


def test_allowlist_and_limit() -> None:
    fake = FakeDriver()
    navigator = engine(fake, max_visits=1)
    invalid = asyncio.run(navigator.visit("file:///etc/passwd"))
    assert invalid.status == BrowserStatus.INVALID_URL
    wrong_host = asyncio.run(navigator.visit("https://evil.example/"))
    assert wrong_host.status == BrowserStatus.INVALID_URL
    assert not fake.urls
    good = asyncio.run(navigator.visit("https://example.test/catalog"))
    assert good.status == BrowserStatus.OK
    assert good.text == "public catalog"
    limited = asyncio.run(navigator.visit("https://example.test/page2"))
    assert limited.status == BrowserStatus.LIMIT_REACHED
    assert len(fake.urls) == 1


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("CAPTCHA challenge", BrowserStatus.CAPTCHA),
        ("Access denied", BrowserStatus.ACCESS_RESTRICTED),
        ("Too many requests", BrowserStatus.ACCESS_RESTRICTED),
    ],
)
def test_blocking_challenge_stops_session(text: str, expected: BrowserStatus) -> None:
    navigator = engine(FakeDriver(text))
    result = asyncio.run(navigator.visit("https://example.test"))
    assert result.status == expected
    assert navigator.stopped
    assert (
        asyncio.run(navigator.visit("https://example.test/next")).status
        == BrowserStatus.LIMIT_REACHED
    )


def test_close() -> None:
    fake = FakeDriver()
    navigator = engine(fake)
    asyncio.run(navigator.close())
    assert fake.closed and navigator.stopped


def test_timeouts_are_reported() -> None:
    class SlowDriver(FakeDriver):
        async def open(self, url: str) -> None:
            await asyncio.sleep(2)

    with pytest.raises(ValueError):
        NavigationPolicy(
            allowed_hosts=frozenset({"example.test"}),
            timeout_seconds=0.001,
        )

    navigator = BrowserEngine(
        SlowDriver(),
        NavigationPolicy(
            allowed_hosts=frozenset({"example.test"}),
            timeout_seconds=1,
        ),
    )
    result = asyncio.run(navigator.visit("https://example.test"))
    assert result.status == BrowserStatus.TIMEOUT
