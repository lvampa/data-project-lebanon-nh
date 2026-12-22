"""Every request to Govinity goes through here, so the pace and the cap hold everywhere.

The gap is between the starts of two requests, for listing, detail and document requests
alike. The cap is checked before a request is sent, so a run never goes over it.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any
from urllib.parse import urlparse

from playwright.async_api import APIRequestContext, APIResponse

MIN_GAP_SECONDS = 5.0
REFUSED_STATUSES = frozenset({403, 429})
# Only the API host can refuse the run. The signed-URL storage host answers 403 for a
# deleted or expired file, which is one document's problem and not a ban.
API_HOST = "api-public.govinity.com"


class RequestCapReached(Exception):
    pass


class SourceRefused(Exception):
    def __init__(self, url: str, status: int) -> None:
        super().__init__(f"{url} answered {status}")
        self.url = url
        self.status = status


class PoliteRequests:
    def __init__(
        self,
        context: APIRequestContext,
        max_requests: int,
        gap_seconds: float = MIN_GAP_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._context = context
        self._max_requests = max_requests
        self._gap_seconds = gap_seconds
        self._clock = clock
        self._sleep = sleep
        self._sent = 0
        self._last_start: float | None = None
        self._refused: SourceRefused | None = None

    @property
    def requests_sent(self) -> int:
        return self._sent

    async def get(self, url: str, timeout_ms: float | None = None) -> APIResponse:
        await self._wait_for_turn(url)
        if timeout_ms is None:
            return self._checked(url, await self._context.get(url))
        return self._checked(url, await self._context.get(url, timeout=timeout_ms))

    async def post(self, url: str, data: Mapping[str, Any]) -> APIResponse:
        await self._wait_for_turn(url)
        return self._checked(url, await self._context.post(url, data=data))

    async def _wait_for_turn(self, url: str) -> None:
        if self._refused is not None:
            raise self._refused
        if self._sent >= self._max_requests:
            raise RequestCapReached
        if self._last_start is not None:
            wait = self._gap_seconds - (self._clock() - self._last_start)
            if wait > 0:
                await self._sleep(wait)
        self._last_start = self._clock()
        self._sent += 1

    def _checked(self, url: str, response: APIResponse) -> APIResponse:
        if response.status in REFUSED_STATUSES and urlparse(url).hostname == API_HOST:
            # Once refused, every later call raises too, so no caller can send another.
            self._refused = SourceRefused(url, response.status)
            raise self._refused
        return response
