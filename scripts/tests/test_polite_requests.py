import asyncio
from dataclasses import dataclass, field
from typing import Any

import pytest

from scripts.scrape.polite_requests import (
    API_HOST,
    PoliteRequests,
    RequestCapReached,
    SourceRefused,
)

API = f"https://{API_HOST}/a"


@dataclass
class FakeResponse:
    status: int = 200


@dataclass
class FakeContext:
    statuses: list[int] = field(default_factory=list)
    sent: list[tuple[str, str]] = field(default_factory=list)
    timeouts: list[float | None] = field(default_factory=list)

    async def get(self, url: str, timeout: float | None = None) -> FakeResponse:
        self.timeouts.append(timeout)
        self.sent.append(("GET", url))
        return FakeResponse(self.statuses.pop(0) if self.statuses else 200)

    async def post(self, url: str, data: Any = None) -> FakeResponse:
        self.sent.append(("POST", url))
        return FakeResponse(self.statuses.pop(0) if self.statuses else 200)


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def polite(
    context: FakeContext, clock: FakeClock, max_requests: int = 10
) -> PoliteRequests:
    return PoliteRequests(
        context,  # pyrefly: ignore[bad-argument-type]
        max_requests,
        clock=clock,
        sleep=clock.sleep,
    )


def test_the_first_request_goes_at_once():
    clock = FakeClock()
    requests = polite(FakeContext(), clock)

    asyncio.run(requests.get(API))

    assert clock.slept == []
    assert requests.requests_sent == 1


def test_request_starts_are_at_least_five_seconds_apart():
    clock = FakeClock()
    requests = polite(FakeContext(), clock)

    async def three() -> None:
        await requests.get(API)
        clock.now += 2.0
        await requests.post("https://example.com/b", {})
        await requests.get("https://example.com/c")

    asyncio.run(three())

    assert clock.slept == [3.0, 5.0]


def test_the_cap_stops_a_request_before_it_is_sent():
    clock = FakeClock()
    context = FakeContext()
    requests = polite(context, clock, max_requests=2)

    async def three() -> None:
        await requests.get(API)
        await requests.get("https://example.com/b")
        await requests.get("https://example.com/c")

    with pytest.raises(RequestCapReached):
        asyncio.run(three())

    assert len(context.sent) == 2
    assert requests.requests_sent == 2


@pytest.mark.parametrize("status", [403, 429])
def test_a_refusal_raises_and_names_the_status(status: int):
    clock = FakeClock()
    requests = polite(FakeContext(statuses=[status]), clock)

    with pytest.raises(SourceRefused) as refused:
        asyncio.run(requests.get(API))

    assert refused.value.status == status


def test_any_other_error_status_is_returned_for_the_caller_to_handle():
    clock = FakeClock()
    requests = polite(FakeContext(statuses=[500]), clock)

    response = asyncio.run(requests.get(API))

    assert response.status == 500


def test_after_a_refusal_no_further_request_is_sent():
    clock = FakeClock()
    context = FakeContext(statuses=[429])
    requests = polite(context, clock)

    async def two() -> None:
        with pytest.raises(SourceRefused):
            await requests.get(API)
        await requests.get("https://example.com/b")

    with pytest.raises(SourceRefused):
        asyncio.run(two())

    assert len(context.sent) == 1


@pytest.mark.parametrize("status", [403, 429])
def test_a_refusal_from_the_storage_host_is_just_a_response(status: int):
    context = FakeContext(statuses=[status, 200])
    requests = polite(context, FakeClock())
    storage = "https://downloads.govinity.com/file.pdf?signature=placeholder"

    async def two() -> int:
        first = await requests.get(storage)
        await requests.get(API)
        return first.status

    assert asyncio.run(two()) == status
    assert len(context.sent) == 2


def test_a_timeout_is_passed_to_the_request():
    context = FakeContext()
    requests = polite(context, FakeClock())

    asyncio.run(requests.get(API, timeout_ms=120_000))

    assert context.timeouts == [120_000]
