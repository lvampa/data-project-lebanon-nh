"""Every request to Govinity goes through here, so the pace and the cap hold everywhere.

The gap is between the starts of two requests, for listing, detail and document requests
alike. The cap is checked before a request is sent, so a run never goes over it.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from playwright.async_api import APIRequestContext, APIResponse

MIN_GAP_SECONDS = 5.0
REFUSED_STATUSES = frozenset({403, 429})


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

    @property
    def requests_sent(self) -> int:
        return self._sent

    async def get(self, url: str) -> APIResponse:
        raise NotImplementedError

    async def post(self, url: str, data: Mapping[str, Any]) -> APIResponse:
        raise NotImplementedError
