from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.games.league.config import LEAGUE_RATING_CONFIG
from app.games.league.metrics import (
    aggregate_by_champion,
    aggregate_by_role,
    aggregate_matchups,
    build_insights,
    build_match_summaries,
    champion_rankings,
    compute_summary,
    filter_matches,
    participant_metric_values,
    rating_metrics_from_summary,
    split_insights,
)
from app.games.league.riot_provider import normalize_platform_region
from app.games.league.schemas import (
    LeagueProfile,
    LeagueRatingResponse,
    LeagueStatsResponse,
    LeagueSyncResponse,
)
from app.models import GameAccount, Match, MatchParticipant, MetricSnapshot, Rating
from app.providers.base import GameProvider, NormalizedMatch, PlayerProfile
from app.providers.cache import get_cached, make_cache_key, set_cached
from app.services.rating import (
    InsufficientPersonalHistoryError,
    compute_personal_rating_from_matches,
)

NO_DATA_MESSAGE = "No stored League of Legends matches for this account yet. Run a sync first."
SOURCE_LABEL = "Official Riot Games API data (League of Legends Match-V5)"


class NoMatchDataError(Exception):
    """Raised when stats/ratings are requested before data has been synced."""


def _source_details(_matches: list[NormalizedMatch]) -> tuple[str, str]:
    return "riot", SOURCE_LABEL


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
        }
    )
    data.setdefault("played_at", match.played_at)
    return NormalizedMatch.model_validate(data)


def load_account_matches(db: Session, account_id: str) -> list[NormalizedMatch]:
    rows = db.execute(
        select(Match, MatchParticipant)
        .join(MatchParticipant, MatchParticipant.match_id == Match.id)
        .where(
            Match.game == "league",
            MatchParticipant.game_account_id == account_id,
            MatchParticipant.is_tracked.is_(True),
        )
    ).all()
    matches = [normalized_from_db(match, participant) for match, participant in rows]
    return sorted(matches, key=lambda item: item.played_at, reverse=True)


def _rating_metrics_for_matches(matches: list[NormalizedMatch]) -> dict[str, float]:
    return rating_metrics_from_summary(compute_summary(matches))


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
            Rating.game == "league",
            Rating.scope == scope,
        )
        .order_by(Rating.created_at.desc())
    )
    if existing is None:
        existing = Rating(
            game_account_id=account_id,
            game="league",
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
    existing = db.scalar(select(Match).where(Match.game == "league", Match.provider_id == match.external_id))
    if existing is None:
        existing = Match(
            game="league",
            provider_id=match.external_id,
            queue=match.queue,
            map_name=match.map_name,
            patch=match.patch,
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
                percentile=None,
            )
        )
    stored = True
    return stored, True


def _load_profile(db: Session, account: GameAccount) -> LeagueProfile | None:
    try:
        platform_region = normalize_platform_region(account.region)
    except Exception:
        return None
    cache_key = make_cache_key(
        "riot",
        "league",
        "profile",
        {"game_name": account.game_name.lower(), "tag_line": account.tag_line.lower(), "region": platform_region},
    )
    cached = get_cached(db, cache_key)
    profile: PlayerProfile | None = None
    if isinstance(cached, dict):
        try:
            profile = PlayerProfile.model_validate(cached)
        except Exception:
            profile = None
    metadata = profile.metadata if profile is not None else {}
    version = metadata.get("ddragon_version") if isinstance(metadata, dict) else None
    if not version:
        champion_cache = get_cached(db, make_cache_key("riot", "league", "champions", {}))
        if isinstance(champion_cache, dict):
            version = champion_cache.get("version")
    icon_id = metadata.get("profile_icon_id") if isinstance(metadata, dict) else None
    icon_url = (
        f"https://ddragon.leagueoflegends.com/cdn/{version}/img/profileicon/{icon_id}.png"
        if version and icon_id not in (None, "")
        else None
    )
    summoner_level = metadata.get("summoner_level") if isinstance(metadata, dict) else None
    ranked = metadata.get("ranked") if isinstance(metadata, dict) and isinstance(metadata.get("ranked"), dict) else {}
    return LeagueProfile(
        game_name=profile.game_name if profile is not None else account.game_name,
        tag_line=profile.tag_line if profile is not None else account.tag_line,
        region=platform_region,
        summoner_level=int(summoner_level) if isinstance(summoner_level, (int, float)) else None,
        profile_icon_id=int(icon_id) if isinstance(icon_id, (int, float)) else None,
        profile_icon_url=str(icon_url) if icon_url else None,
        ranked=ranked,
        ddragon_version=str(version) if version else None,
    )


async def sync_league_account(
    db: Session,
    account: GameAccount,
    provider: GameProvider,
    *,
    queue: str = "all",
    limit: int = 20,
) -> LeagueSyncResponse:
    profile = await provider.fetch_profile(
        account.game_name,
        account.tag_line,
        db=db,
        region=account.region,
        platform=account.platform,
    )
    try:
        platform_region = normalize_platform_region(account.region)
    except Exception:
        platform_region = account.region.strip().lower()
    # Keep synced profile metadata (rank, level, icon) available to later stats requests.
    set_cached(
        db,
        cache_key=make_cache_key(
            "riot",
            "league",
            "profile",
            {"game_name": account.game_name.lower(), "tag_line": account.tag_line.lower(), "region": platform_region},
        ),
        game="league",
        provider=profile.provider or "riot",
        url=profile.source_url or "",
        payload=profile.model_dump(mode="json"),
        ttl_seconds=6 * 60 * 60,
    )
    effective_queue = (queue or "all").strip().lower()
    matches = await provider.fetch_matches(
        account.game_name,
        account.tag_line,
        queue=effective_queue,
        limit=max(1, min(limit, 100)),
        db=db,
        region=account.region,
        platform=account.platform,
    )
    if not matches and effective_queue in {"ranked_solo", "ranked_flex", "ranked"}:
        # Unranked accounts have no ranked history; fall back to all queues so sync is not empty.
        effective_queue = "all"
        matches = await provider.fetch_matches(
            account.game_name,
            account.tag_line,
            queue=effective_queue,
            limit=max(1, min(limit, 100)),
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

    rating_queue = None if effective_queue == "all" else effective_queue
    stored_matches = filter_matches(load_account_matches(db, account.id), queue=rating_queue)
    rating_overall = None
    if stored_matches:
        try:
            rating_result = compute_personal_rating_from_matches(
                stored_matches,
                LEAGUE_RATING_CONFIG,
                _rating_metrics_for_matches,
            )
        except InsufficientPersonalHistoryError:
            pass
        else:
            save_rating(db, account.id, f"league:{(rating_queue or 'all').lower()}", rating_result)
            rating_overall = rating_result["overall"]

    metadata = profile.metadata if isinstance(profile.metadata, dict) else {}
    ranked = metadata.get("ranked") if isinstance(metadata.get("ranked"), dict) else {}
    summoner_level = metadata.get("summoner_level")
    profile_icon_id = metadata.get("profile_icon_id")
    return LeagueSyncResponse(
        account_id=account.id,
        source=provider.provider_name,
        profile_game_name=profile.game_name,
        profile_tag_line=profile.tag_line,
        queue=effective_queue,
        matches_fetched=len(matches),
        matches_stored=new_match_count,
        matches_existing=existing_match_count,
        rating_overall=rating_overall,
        summoner_level=int(summoner_level) if isinstance(summoner_level, (int, float)) else None,
        profile_icon_id=int(profile_icon_id) if isinstance(profile_icon_id, (int, float)) else None,
        ranked=ranked,
        synced_at=datetime.now(timezone.utc),
    )


def get_league_stats(
    db: Session,
    account: GameAccount,
    *,
    queue: str | None = "ranked_solo",
    role: str | None = None,
    champion: str | None = None,
) -> LeagueStatsResponse:
    all_matches = load_account_matches(db, account.id)
    if not all_matches:
        raise NoMatchDataError(NO_DATA_MESSAGE)
    matches = filter_matches(all_matches, queue=queue, role=role, champion=champion)
    if not matches:
        raise NoMatchDataError("No stored League matches match the selected filters.")

    summary = compute_summary(matches)
    source, data_source_label = _source_details(matches)
    by_champion = aggregate_by_champion(matches)
    most_played, highest_winrate, lowest_winrate = champion_rankings(by_champion)
    by_role = aggregate_by_role(matches)
    matchups, matchups_by_role, best_by_role, worst_by_role = aggregate_matchups(matches)
    insights = build_insights(summary, by_role[0].role if by_role else None)
    strengths, focus_areas, improvement_plan = split_insights(insights)

    return LeagueStatsResponse(
        account_id=account.id,
        source=source,
        data_source_label=data_source_label,
        fetched_at=datetime.now(timezone.utc),
        filters={"queue": queue, "role": role, "champion": champion},
        profile=_load_profile(db, account),
        summary=summary,
        by_champion=by_champion,
        most_played_champions=most_played,
        highest_winrate_champions=highest_winrate,
        lowest_winrate_champions=lowest_winrate,
        by_role=by_role,
        matchups=matchups,
        matchups_by_role=matchups_by_role,
        best_matchup_by_role=best_by_role,
        worst_matchup_by_role=worst_by_role,
        insights=insights,
        strengths=strengths,
        focus_areas=focus_areas,
        improvement_plan=improvement_plan,
        matches=build_match_summaries(matches),
    )


def get_league_rating(
    db: Session,
    account: GameAccount,
    *,
    queue: str | None = "ranked_solo",
) -> LeagueRatingResponse:
    matches = filter_matches(load_account_matches(db, account.id), queue=queue)
    if not matches:
        raise NoMatchDataError(NO_DATA_MESSAGE)
    try:
        result = compute_personal_rating_from_matches(
            matches,
            LEAGUE_RATING_CONFIG,
            _rating_metrics_for_matches,
        )
    except InsufficientPersonalHistoryError as exc:
        raise NoMatchDataError(str(exc)) from exc
    _source, data_source_label = _source_details(matches)
    scope = f"league:{(queue or 'all').lower()}"
    save_rating(db, account.id, scope, result)
    return LeagueRatingResponse(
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
