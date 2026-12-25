from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.games.valorant.config import VALORANT_RATING_CONFIG
from app.games.valorant.metrics import (
    aggregate_by_agent,
    aggregate_by_map,
    aggregate_by_role,
    build_match_summaries,
    compute_summary,
    filter_matches,
    participant_metric_values,
    rating_metrics_from_summary,
)
from app.games.valorant.schemas import (
    ValorantRatingResponse,
    ValorantStatsResponse,
    ValorantSyncResponse,
)
from app.models import GameAccount, Match, MatchParticipant, MetricSnapshot, Rating
from app.providers.base import GameProvider, NormalizedMatch
from app.services.rating import compute_rating, percentile_from_points

NO_DATA_MESSAGE = "No stored Valorant matches for this account yet. Run a sync first."


def _source_details(matches: list[NormalizedMatch]) -> tuple[str, str]:
    providers = {match.provider.lower() for match in matches}
    if providers == {"screenshot"}:
        formats = {getattr(match, "source_format", None) for match in matches}
        if formats == {"ingame"}:
            return (
                "screenshot",
                "In-game scoreboard screenshots; ACS, ADR, HS%, KAST, and rating are unavailable. "
                "Performance Score is stored separately and is not ACS.",
            )
        if formats == {"tracker_gg"}:
            return "screenshot", "User-confirmed Tracker.gg scoreboard screenshots; only displayed metrics are available."
        return "screenshot", "User-confirmed scoreboard screenshots; only screenshot-visible metrics are available."
    if "screenshot" in providers:
        return "multiple", "Mixed provider and user-confirmed screenshot data; some metrics may be unavailable."
    if providers == {"riot"}:
        return "riot", "Official Riot Games API data (player opt-in required)"
    if providers == {"henrik"}:
        return "henrik", "HenrikDev public Valorant API data"
    if len(providers) > 1:
        return "multiple", "Mixed historical and official provider data"
    if providers:
        return "legacy", "Data imported from an unavailable historical provider"
    return "unknown", "Data source unavailable"


class NoMatchDataError(Exception):
    """Raised when stats/ratings are requested before data has been synced."""


def _rating_metric_points() -> dict[str, dict[str, Any]]:
    points: dict[str, dict[str, Any]] = {}
    for category in VALORANT_RATING_CONFIG["categories"].values():
        for metric in category["metrics"]:
            points[metric["key"]] = metric
    return points


def _metric_percentile(metric_key: str, value: float) -> float | None:
    alias = {"adr": "damage_per_round"}.get(metric_key, metric_key)
    definition = _rating_metric_points().get(alias)
    if definition is None:
        return None
    return percentile_from_points(value, definition["points"], definition.get("direction", "higher"))


def normalized_from_db(match: Match, participant: MatchParticipant) -> NormalizedMatch:
    data: dict[str, Any] = dict(participant.stats_json or {})
    data.update(
        {
            "game": match.game,
            "provider": match.source,
            "external_id": match.provider_id,
            "player_ref": participant.player_ref,
            "queue": match.queue,
            "map_name": match.map_name,
            "played_at": match.played_at,
            "character": participant.character,
            "role": participant.role,
            "team_id": participant.team,
            "result": participant.result,
            "raw": match.raw_json if isinstance(match.raw_json, dict) else {},
        }
    )
    data.setdefault("played_at", match.played_at)
    return NormalizedMatch.model_validate(data)


def load_account_matches(db: Session, account_id: str) -> list[NormalizedMatch]:
    rows = db.execute(
        select(Match, MatchParticipant)
        .join(MatchParticipant, MatchParticipant.match_id == Match.id)
        .where(
            Match.game == "valorant",
            MatchParticipant.game_account_id == account_id,
            MatchParticipant.is_tracked.is_(True),
        )
    ).all()
    matches = [normalized_from_db(match, participant) for match, participant in rows]
    return sorted(matches, key=lambda item: item.played_at, reverse=True)


def save_rating(
    db: Session,
    account_id: str,
    scope: str,
    result: dict[str, Any],
) -> Rating:
    now = datetime.now(timezone.utc)
    explanation = {
        "formula": result.get("formula"),
        "explanation": result.get("explanation"),
        "source": result.get("source"),
        "benchmark_note": result.get("benchmark_note"),
        "version": result.get("version"),
        "overall": result.get("overall"),
    }
    existing = db.scalar(
        select(Rating)
        .where(
            Rating.game_account_id == account_id,
            Rating.game == "valorant",
            Rating.scope == scope,
        )
        .order_by(Rating.created_at.desc())
    )
    if existing is None:
        existing = Rating(
            game_account_id=account_id,
            game="valorant",
            scope=scope,
            overall=float(result["overall"]),
            categories_json=result["categories"],
            explanation_json=explanation,
            created_at=now,
        )
        db.add(existing)
    else:
        existing.overall = float(result["overall"])
        existing.categories_json = result["categories"]
        existing.explanation_json = explanation
        existing.created_at = now
    db.commit()
    db.refresh(existing)
    return existing


def _persist_match(
    db: Session,
    account: GameAccount,
    match: NormalizedMatch,
) -> tuple[bool, bool]:
    stored = False
    existing = db.scalar(select(Match).where(Match.game == "valorant", Match.provider_id == match.external_id))
    if existing is None:
        existing = Match(
            game="valorant",
            provider_id=match.external_id,
            queue=match.queue,
            map_name=match.map_name,
            played_at=match.played_at,
            source=match.provider,
            raw_json=match.raw,
        )
        db.add(existing)
        db.flush()
        stored = True

    participant = db.scalar(
        select(MatchParticipant).where(
            MatchParticipant.match_id == existing.id,
            MatchParticipant.game_account_id == account.id,
        )
    )
    if participant is not None:
        return stored, False

    stats_payload = match.model_dump(mode="json", exclude={"raw", "players"})
    participant = MatchParticipant(
        match_id=existing.id,
        game_account_id=account.id,
        player_ref=match.player_ref,
        character=match.character,
        role=match.role,
        team=match.team_id,
        result=match.result,
        is_tracked=True,
        stats_json=stats_payload,
    )
    db.add(participant)
    db.flush()
    for metric_key, value in participant_metric_values(match).items():
        db.add(
            MetricSnapshot(
                participant_id=participant.id,
                metric=metric_key,
                value=float(value),
                percentile=_metric_percentile(metric_key, float(value)),
            )
        )
    stored = True
    return stored, True


async def sync_valorant_account(
    db: Session,
    account: GameAccount,
    provider: GameProvider,
    *,
    queue: str = "all",
    limit: int = 20,
) -> ValorantSyncResponse:
    profile = await provider.fetch_profile(
        account.game_name,
        account.tag_line,
        db=db,
        region=account.region,
        platform=account.platform,
    )
    character_roles = profile.metadata.get("character_roles") or {}
    matches = await provider.fetch_matches(
        account.game_name,
        account.tag_line,
        queue=queue,
        limit=max(1, min(limit, 100)),
        character_names=profile.character_names,
        map_names=profile.map_names,
        character_roles=character_roles,
        db=db,
        region=account.region,
        platform=account.platform,
    )

    new_match_count = 0
    existing_match_count = 0
    for match in matches:
        stored_new, _participant_new = _persist_match(db, account, match)
        if stored_new:
            new_match_count += 1
        else:
            existing_match_count += 1
    db.commit()

    rating_queue = None if queue.lower() == "all" else queue.lower()
    stored_matches = filter_matches(load_account_matches(db, account.id), queue=rating_queue)
    stored_matches = [match for match in stored_matches if match.provider.lower() != "screenshot"]
    rating_overall = None
    if stored_matches:
        summary = compute_summary(stored_matches)
        rating_result = compute_rating(rating_metrics_from_summary(summary), VALORANT_RATING_CONFIG)
        save_rating(db, account.id, f"valorant:{(rating_queue or 'all').lower()}", rating_result)
        rating_overall = rating_result["overall"]

    return ValorantSyncResponse(
        account_id=account.id,
        source=provider.provider_name,
        profile_game_name=profile.game_name,
        profile_tag_line=profile.tag_line,
        queue=queue,
        matches_fetched=len(matches),
        matches_stored=new_match_count,
        matches_existing=existing_match_count,
        rating_overall=rating_overall,
        synced_at=datetime.now(timezone.utc),
    )


def get_valorant_stats(
    db: Session,
    account: GameAccount,
    *,
    queue: str | None = "competitive",
    agent: str | None = None,
    map_name: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> ValorantStatsResponse:
    account_matches = load_account_matches(db, account.id)
    available_queues = sorted(
        {match.queue.strip().lower() for match in account_matches if match.queue.strip()}
    )
    matches = filter_matches(
        account_matches,
        queue=queue,
        agent=agent,
        map_name=map_name,
        start_date=start_date,
        end_date=end_date,
    )
    if not matches:
        raise NoMatchDataError(NO_DATA_MESSAGE)
    summary = compute_summary(matches)
    source, data_source_label = _source_details(matches)
    return ValorantStatsResponse(
        account_id=account.id,
        source=source,
        data_source_label=data_source_label,
        fetched_at=datetime.now(timezone.utc),
        filters={
            "queue": queue,
            "agent": agent,
            "map": map_name,
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
        },
        available_queues=available_queues,
        summary=summary,
        by_agent=aggregate_by_agent(matches),
        by_map=aggregate_by_map(matches),
        by_role=aggregate_by_role(matches),
        matches=build_match_summaries(matches),
    )


def get_valorant_rating(
    db: Session,
    account: GameAccount,
    *,
    queue: str | None = "competitive",
    start_date: date | None = None,
    end_date: date | None = None,
) -> ValorantRatingResponse:
    matches = filter_matches(
        load_account_matches(db, account.id),
        queue=queue,
        start_date=start_date,
        end_date=end_date,
    )
    matches = [match for match in matches if match.provider.lower() != "screenshot"]
    if not matches:
        raise NoMatchDataError(
            "No provider-backed Valorant metrics are available to calculate a rating. "
            "Screenshot-imported matches are excluded because screenshots do not contain every rating metric."
        )
    summary = compute_summary(matches)
    result = compute_rating(rating_metrics_from_summary(summary), VALORANT_RATING_CONFIG)
    _source, data_source_label = _source_details(matches)
    scope = f"valorant:{(queue or 'all').lower()}"
    if start_date or end_date:
        start_scope = start_date.isoformat() if start_date else ""
        end_scope = end_date.isoformat() if end_date else ""
        scope = f"{scope}:{start_scope}:{end_scope}"
    save_rating(db, account.id, scope, result)
    return ValorantRatingResponse(
        account_id=account.id,
        scope=scope,
        overall=float(result["overall"]),
        categories=result["categories"],
        explanation=str(result["explanation"]),
        formula=str(result["formula"]),
        version=str(result["version"]),
        source=str(result["source"]),
        data_source_label=data_source_label,
        benchmark_note=str(result["benchmark_note"]),
        generated_at=datetime.now(timezone.utc),
    )
