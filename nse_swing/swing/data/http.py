"""Rate-limited HTTP session with exponential backoff and NSE cookie warm-up."""
from __future__ import annotations

import logging
import random
import time
from typing import Any

import requests

log = logging.getLogger(__name__)

BROWSER_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept": "text/html,application/json,application/xhtml+xml,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
}


class FetchError(RuntimeError):
    """A source could not be fetched after all retries."""


class RateLimitedSession:
    def __init__(self, min_interval_s: float, timeout_s: float, max_retries: int,
                 backoff_base_s: float, warmup_url: str | None = None,
                 extra_headers: dict[str, str] | None = None):
        self.session = requests.Session()
        self.session.headers.update(BROWSER_HEADERS)
        if extra_headers:
            self.session.headers.update(extra_headers)
        self.min_interval_s = min_interval_s
        self.timeout_s = timeout_s
        self.max_retries = max_retries
        self.backoff_base_s = backoff_base_s
        self.warmup_url = warmup_url
        self._warmed = False
        self._last = 0.0

    def _throttle(self) -> None:
        wait = self.min_interval_s - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()

    def warmup(self) -> None:
        if self.warmup_url and not self._warmed:
            try:
                self._throttle()
                self.session.get(self.warmup_url, timeout=self.timeout_s)
                self._warmed = True
            except requests.RequestException as exc:
                log.warning("Warm-up failed for %s: %s", self.warmup_url, exc)

    def get(self, url: str, **kwargs: Any) -> requests.Response:
        """GET with retries. 404 is not retried (file not published / holiday)."""
        self.warmup()
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            self._throttle()
            try:
                resp = self.session.get(url, timeout=self.timeout_s, **kwargs)
                if resp.status_code == 404:
                    raise FetchError(f"404 Not Found: {url}")
                if resp.status_code in (401, 403):
                    # NSE drops cookies periodically: re-warm then retry.
                    self._warmed = False
                    self.warmup()
                    raise requests.HTTPError(f"{resp.status_code} for {url}")
                resp.raise_for_status()
                return resp
            except FetchError:
                raise
            except requests.RequestException as exc:
                last_exc = exc
                sleep = self.backoff_base_s * (2 ** attempt) + random.uniform(0, 0.5)
                log.info("Retry %d/%d for %s in %.1fs (%s)", attempt + 1, self.max_retries,
                         url, sleep, exc)
                time.sleep(sleep)
        raise FetchError(f"Failed after {self.max_retries} attempts: {url}: {last_exc}")

    def get_json(self, url: str) -> Any:
        resp = self.get(url, headers={"Accept": "application/json", "Referer": self.warmup_url or url})
        try:
            return resp.json()
        except ValueError as exc:
            raise FetchError(f"Non-JSON response from {url}") from exc
