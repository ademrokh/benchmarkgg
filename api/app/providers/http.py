from __future__ import annotations

import asyncio
import logging
import os
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.providers.base import ProviderBlockedError, ProviderNotFoundError, ProviderUnavailableError

logger = logging.getLogger(__name__)

DEFAULT_USER_AGENT = os.getenv(
    "PROVIDER_USER_AGENT",
    "BenchmarkGGBot/0.1 (+https://benchmarkgg.app; educational esports analytics)",
)


@dataclass
class ProviderHttpConfig:
    provider: str
    min_interval_seconds: float = 1.5
    max_retries: int = 2
    timeout_seconds: float = 20.0
    user_agent: str = DEFAULT_USER_AGENT
    respect_robots: bool = True
    backoff_base_seconds: float = 0.5


class ProviderHttpClient:
    """Polite async HTTP client shared by provider adapters.

    Enforces one request per interval, retries transient failures with
    exponential backoff, checks robots.txt, and stops immediately on 403/429.
    """

    def __init__(
        self,
        config: ProviderHttpConfig,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.config = config
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            headers={"User-Agent": config.user_agent, "Accept-Language": "en-US,en;q=0.9"},
            timeout=config.timeout_seconds,
            follow_redirects=True,
            transport=transport,
        )
        self._throttle_lock = asyncio.Lock()
        self._last_request = 0.0
        self._robots: dict[str, RobotFileParser] = {}

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> "ProviderHttpClient":
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.aclose()

    async def _throttle(self) -> None:
        async with self._throttle_lock:
            now = time.monotonic()
            wait = self.config.min_interval_seconds - (now - self._last_request)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request = time.monotonic()

    async def _robots_for(self, url: str) -> RobotFileParser:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin in self._robots:
            return self._robots[origin]
        parser = RobotFileParser()
        robots_url = f"{origin}/robots.txt"
        try:
            response = await self._client.get(robots_url)
            if response.status_code == 200:
                parser.parse(response.text.splitlines())
            else:
                parser.parse([])
        except httpx.HTTPError:
            parser.parse([])
        self._robots[origin] = parser
        return parser

    async def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        content: str | bytes | None = None,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        if self.config.respect_robots:
            parser = await self._robots_for(url)
            if not parser.can_fetch(self.config.user_agent, url):
                raise ProviderBlockedError(f"robots.txt disallows {url}")

        last_error: Exception | None = None
        for attempt in range(self.config.max_retries + 1):
            await self._throttle()
            try:
                response = await self._client.request(
                    method,
                    url,
                    headers=headers,
                    content=content,
                    params=params,
                )
            except httpx.HTTPError as exc:
                last_error = exc
                logger.warning(
                    "Provider %s request failed (attempt %s/%s): %s",
                    self.config.provider,
                    attempt + 1,
                    self.config.max_retries + 1,
                    exc,
                )
            else:
                if response.status_code in (403, 429):
                    raise ProviderBlockedError(
                        f"{self.config.provider} blocked the request with HTTP {response.status_code}."
                    )
                if response.status_code == 404:
                    raise ProviderNotFoundError(f"{self.config.provider} resource not found: {url}")
                if response.status_code >= 500:
                    last_error = ProviderUnavailableError(
                        f"{self.config.provider} returned HTTP {response.status_code}."
                    )
                    logger.warning(
                        "Provider %s returned %s (attempt %s/%s)",
                        self.config.provider,
                        response.status_code,
                        attempt + 1,
                        self.config.max_retries + 1,
                    )
                elif response.status_code >= 400:
                    raise ProviderUnavailableError(
                        f"{self.config.provider} returned HTTP {response.status_code}: {url}"
                    )
                else:
                    return response

            if attempt < self.config.max_retries:
                await asyncio.sleep(self.config.backoff_base_seconds * (2**attempt))

        raise ProviderUnavailableError(f"{self.config.provider} request failed: {last_error}") from last_error
