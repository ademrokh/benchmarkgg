import asyncio

import httpx
import pytest

from app.providers.base import ProviderBlockedError, ProviderNotFoundError, ProviderUnavailableError
from app.providers.http import ProviderHttpClient, ProviderHttpConfig


ROBOTS_ALLOW = "User-agent: *\nAllow: /\n"
ROBOTS_DENY = "User-agent: *\nDisallow: /private\n"


def run(coro):
    return asyncio.run(coro)


def make_client(handler, **overrides) -> ProviderHttpClient:
    config = ProviderHttpConfig(
        provider="test",
        min_interval_seconds=0.0,
        max_retries=2,
        backoff_base_seconds=0.0,
        **overrides,
    )
    transport = httpx.MockTransport(handler)
    return ProviderHttpClient(config, transport=transport)


def test_provider_client_retries_transient_errors() -> None:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS_ALLOW)
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(503)
        return httpx.Response(200, text="ok")

    async def scenario() -> None:
        async with make_client(handler) as client:
            response = await client.request("GET", "https://example.com/profile")
            assert response.status_code == 200
            assert response.text == "ok"

    run(scenario())
    assert calls["count"] == 2


def test_provider_client_stops_on_403_and_429() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS_ALLOW)
        return httpx.Response(403)

    async def scenario() -> None:
        async with make_client(handler) as client:
            with pytest.raises(ProviderBlockedError):
                await client.request("GET", "https://example.com/profile")
            with pytest.raises(ProviderBlockedError):
                await client.request("POST", "https://example.com/profile")

    run(scenario())


def test_provider_client_respects_robots_txt() -> None:
    requested = {"profile": False}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS_DENY)
        requested["profile"] = True
        return httpx.Response(200, text="ok")

    async def scenario() -> None:
        async with make_client(handler) as client:
            with pytest.raises(ProviderBlockedError):
                await client.request("GET", "https://example.com/private/profile")

    run(scenario())
    assert requested["profile"] is False


def test_provider_client_raises_typed_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=ROBOTS_ALLOW)
        if request.url.path == "/missing":
            return httpx.Response(404)
        return httpx.Response(500)

    async def scenario() -> None:
        async with make_client(handler) as client:
            with pytest.raises(ProviderNotFoundError):
                await client.request("GET", "https://example.com/missing")
            with pytest.raises(ProviderUnavailableError):
                await client.request("GET", "https://example.com/broken")

    run(scenario())
