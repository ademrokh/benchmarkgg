from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx
from fastapi import HTTPException, status


class RiotValorantProvider:
    def __init__(
        self,
        api_key: str,
        account_region: str = "americas",
        match_region: str = "americas",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key
        self.account_region = account_region
        self.match_region = match_region
        self._client = client

    async def _get(
        self,
        base_url: str,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="RIOT_API_KEY is not configured.",
            )

        url = f"{base_url}{path}"
        headers = {"X-Riot-Token": self.api_key}
        try:
            if self._client is not None:
                response = await self._client.get(url, headers=headers, params=params)
            else:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.get(url, headers=headers, params=params)
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Riot API is unavailable.",
            ) from exc

        if response.status_code == 404:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Riot resource not found.")
        if response.status_code == 429:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Riot API rate limit exceeded.")
        if response.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Riot API returned HTTP {response.status_code}.",
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Riot API returned invalid JSON.") from exc
        if not isinstance(payload, dict):
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Riot API returned an invalid payload.")
        return payload

    async def get_account(self, game_name: str, tag_line: str) -> dict[str, Any]:
        base_url = f"https://{self.account_region}.api.riotgames.com"
        encoded_name = quote(game_name, safe="")
        encoded_tag = quote(tag_line, safe="")
        return await self._get(
            base_url,
            f"/riot/account/v1/accounts/by-riot-id/{encoded_name}/{encoded_tag}",
        )

    async def get_match_ids(self, puuid: str, start: int = 0, count: int = 20) -> dict[str, Any]:
        base_url = f"https://{self.match_region}.api.riotgames.com"
        payload = await self._get(
            base_url,
            f"/val/match/v1/matchlists/by-puuid/{puuid}",
            params={"startIndex": start, "count": count},
        )
        match_ids = payload.get("History", payload.get("history", []))
        if not isinstance(match_ids, list):
            match_ids = []
        normalized_ids = [
            item.get("matchId") if isinstance(item, dict) else str(item)
            for item in match_ids[:count]
        ]
        return {"puuid": puuid, "history": [match_id for match_id in normalized_ids if match_id]}

    async def get_match(self, match_id: str) -> dict[str, Any]:
        base_url = f"https://{self.match_region}.api.riotgames.com"
        return await self._get(base_url, f"/val/match/v1/matches/{match_id}")
