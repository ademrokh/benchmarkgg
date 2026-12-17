from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt

from app.core.config import (
    JWT_SECRET_KEY,
    RIOT_RSO_CLIENT_ID,
    RIOT_RSO_CLIENT_SECRET,
    RIOT_RSO_REDIRECT_URI,
)
from app.games.league.riot_provider import (
    account_routing_region,
    normalize_platform_region,
)
from app.providers.base import (
    ProviderAuthorizationError,
    ProviderBlockedError,
    ProviderNotFoundError,
    ProviderUnavailableError,
)

RSO_AUTHORIZE_URL = "https://auth.riotgames.com/authorize"
RSO_TOKEN_URL = "https://auth.riotgames.com/token"
RSO_SCOPE = "openid"
RSO_STATE_TTL_MINUTES = 10
RSO_STATE_PURPOSE = "riot_rso_state"
RSO_STATE_COOKIE = "benchmark_riot_rso_state"
RSO_STATE_COOKIE_PATH = "/riot/oauth"


class RsoNotConfiguredError(Exception):
    """Raised when Riot Sign On client credentials are not configured."""


class RsoStateError(Exception):
    """Raised when an OAuth state token is missing, invalid or expired."""


def riot_rso_configured() -> bool:
    return bool(RIOT_RSO_CLIENT_ID and RIOT_RSO_CLIENT_SECRET and RIOT_RSO_REDIRECT_URI)


def create_rso_state(
    user_id: str,
    region: str,
    *,
    game: str = "league",
    account_id: str | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "purpose": RSO_STATE_PURPOSE,
        "sub": user_id,
        "game": game,
        "region": region.strip().lower(),
        "nonce": secrets.token_urlsafe(16),
        "iat": now,
        "exp": now + timedelta(minutes=RSO_STATE_TTL_MINUTES),
    }
    if account_id:
        payload["account_id"] = account_id
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm="HS256")


def parse_rso_state(state: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            state,
            JWT_SECRET_KEY,
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "iat", "purpose"]},
        )
    except jwt.InvalidTokenError as exc:
        raise RsoStateError("Riot Sign On state is invalid or expired.") from exc
    if (
        not isinstance(payload, dict)
        or payload.get("purpose") != RSO_STATE_PURPOSE
        or payload.get("game") != "league"
        or not isinstance(payload.get("sub"), str)
        or not isinstance(payload.get("region"), str)
    ):
        raise RsoStateError("Riot Sign On state is invalid or expired.")
    account_id = payload.get("account_id")
    if account_id is not None and not isinstance(account_id, str):
        raise RsoStateError("Riot Sign On state is invalid or expired.")
    return payload


def _check_rso_response(response: httpx.Response, *, action: str) -> Any:
    status_code = response.status_code
    if status_code == 429:
        raise ProviderBlockedError("Riot Sign On rate limit reached. Try again later.")
    if status_code in (401, 403):
        raise ProviderAuthorizationError(f"Riot Sign On rejected {action}.")
    if status_code == 400:
        if action == "the authorization code":
            raise ProviderUnavailableError("Riot authorization code is invalid or expired.")
        raise ProviderUnavailableError("Riot Sign On rejected the request.")
    if status_code >= 500:
        raise ProviderUnavailableError(f"Riot Sign On returned HTTP {status_code}.")
    if status_code >= 400:
        raise ProviderUnavailableError(f"Riot Sign On returned HTTP {status_code}.")
    try:
        return response.json()
    except ValueError as exc:
        raise ProviderUnavailableError("Riot Sign On returned invalid JSON.") from exc


class RiotRsoClient:
    """Server-side Riot Sign On OAuth client used to prove Riot account ownership."""

    def __init__(
        self,
        *,
        client_id: str | None = None,
        client_secret: str | None = None,
        redirect_uri: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.client_id = RIOT_RSO_CLIENT_ID if client_id is None else client_id
        self.client_secret = RIOT_RSO_CLIENT_SECRET if client_secret is None else client_secret
        self.redirect_uri = RIOT_RSO_REDIRECT_URI if redirect_uri is None else redirect_uri
        self._client = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
        )

    @property
    def configured(self) -> bool:
        return bool(self.client_id and self.client_secret and self.redirect_uri)

    async def aclose(self) -> None:
        await self._client.aclose()

    def _require_configured(self) -> None:
        if not self.configured:
            raise RsoNotConfiguredError(
                "Riot Sign On is not configured on this server. Set RIOT_RSO_CLIENT_ID, "
                "RIOT_RSO_CLIENT_SECRET and RIOT_RSO_REDIRECT_URI."
            )

    def build_authorize_url(self, state: str) -> str:
        self._require_configured()
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": RSO_SCOPE,
            "state": state,
        }
        return f"{RSO_AUTHORIZE_URL}?{urlencode(params)}"

    async def exchange_code(self, code: str) -> str:
        self._require_configured()
        try:
            response = await self._client.post(
                RSO_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self.redirect_uri,
                },
                auth=(self.client_id, self.client_secret),
                headers={"Accept": "application/json"},
            )
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError("Could not reach Riot Sign On.") from exc
        payload = _check_rso_response(response, action="the authorization code")
        access_token = payload.get("access_token") if isinstance(payload, dict) else None
        if not isinstance(access_token, str) or not access_token:
            raise ProviderUnavailableError("Riot Sign On did not return an access token.")
        return access_token

    async def fetch_account_me(self, access_token: str, platform_region: str) -> dict[str, Any]:
        routing = account_routing_region(normalize_platform_region(platform_region))
        url = f"https://{routing}.api.riotgames.com/riot/account/v1/accounts/me"
        try:
            response = await self._client.get(
                url,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json",
                },
            )
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError("Could not reach Riot Games API.") from exc
        if response.status_code == 404:
            raise ProviderNotFoundError("Riot account was not found for this Riot Sign On token.")
        payload = _check_rso_response(response, action="the Riot Sign On access token")
        if not isinstance(payload, dict):
            raise ProviderUnavailableError("Riot Account-V1 returned an unexpected response.")
        return payload
