"""Visible, user-operated Chromium sessions in isolated local profiles.

A dedicated worker thread owns each Playwright persistent context. Browser
opening never navigates a marketplace or collects data. The user manually
signs in using the opened window. No credentials or cookies are exported.
"""

from dataclasses import dataclass
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Callable, Protocol

from app.scenarios import Marketplace


class SessionLauncher(Protocol):
    def run(
        self,
        profile_dir: Path,
        stop: Event,
        ready: Callable[[], None],
    ) -> None: ...


class ChromiumLauncher:
    """Optional Playwright implementation, invoked only when UI requests it."""

    def run(
        self,
        profile_dir: Path,
        stop: Event,
        ready: Callable[[], None],
    ) -> None:
        from playwright.sync_api import sync_playwright

        profile_dir.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as playwright:
            context = playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                headless=False,
                no_viewport=True,
            )
            try:
                context.new_page().goto("about:blank")
                ready()
                stop.wait()
            finally:
                context.close()


@dataclass(frozen=True)
class BrowserSnapshot:
    state: str
    marketplace: str | None
    error: str | None = None


class BrowserSessionManager:
    """One visible browser at a time; tracks lifecycle, never login status."""

    def __init__(
        self, data_dir: Path, launcher: SessionLauncher | None = None
    ) -> None:
        self._data_dir = data_dir
        self._launcher = launcher or ChromiumLauncher()
        self._guard = Lock()
        self._stop = Event()
        self._thread: Thread | None = None
        self._state = "idle"
        self._marketplace: str | None = None
        self._error: str | None = None

    def snapshot(self) -> BrowserSnapshot:
        with self._guard:
            return BrowserSnapshot(self._state, self._marketplace, self._error)

    def start(self, marketplace: Marketplace) -> None:
        if not isinstance(marketplace, Marketplace):
            raise ValueError("unknown marketplace")
        with self._guard:
            if self._state in {"starting", "running", "stopping"}:
                raise RuntimeError("another browser session is active")
            self._state = "starting"
            self._marketplace = marketplace.value
            self._error = None
            self._stop = Event()
            thread = Thread(
                target=self._run,
                args=(marketplace, self._stop),
                daemon=True,
                name="pricehunter-visible-browser",
            )
            self._thread = thread
            thread.start()

    def _run(self, marketplace: Marketplace, stop: Event) -> None:
        # Fixed path components only: never accept a browser profile path from HTTP.
        profile_dir = self._data_dir / "browser_profiles" / marketplace.value

        def ready() -> None:
            with self._guard:
                self._state = "stopping" if stop.is_set() else "running"

        try:
            self._launcher.run(profile_dir, stop, ready)
        except Exception:
            # Browser backend exceptions can contain profile paths or system data.
            with self._guard:
                self._state = "error"
                self._error = (
                    "Не удалось открыть Chromium. Установите браузерное "
                    "дополнение и проверьте наличие графического сеанса."
                )
            return
        with self._guard:
            self._state = "idle"
            self._marketplace = None
            self._error = None

    def stop(self) -> None:
        with self._guard:
            if self._state not in {"starting", "running", "stopping"}:
                return
            self._stop.set()
            self._state = "stopping"
            thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=3)

    def close(self) -> None:
        self.stop()
