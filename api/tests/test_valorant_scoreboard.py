from collections.abc import Generator
from datetime import UTC, datetime
from io import BytesIO

import pytest
from app.core.database import Base, get_db
from app.games.valorant.metrics import build_match_summaries, compute_summary
from app.games.valorant.schemas import ScoreboardAnalysisContent
from app.games.valorant.scoreboard import (
    InvalidScoreboardImage,
    OCRWord,
    extract_scoreboard,
    prepare_screenshot,
)
from app.main import app
from app.models import Match, MatchParticipant
from app.providers.base import NormalizedMatch
from app.routers import valorant as valorant_router
from app.services.scoreboard_analysis import ScoreboardAnalysisProviderError
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def test_cors_preflight_allows_saved_scoreboard_put() -> None:
    response = TestClient(app).options(
        "/valorant/accounts/account-id/scoreboard/match-id",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "PUT" in response.headers["access-control-allow-methods"]


def override_get_db() -> Generator[Session, None, None]:
    db = TestSession()
    try:
        yield db
    finally:
        db.close()


class FakeReader:
    def __init__(self, words: list[OCRWord]) -> None:
        self.words = words

    def recognize(self, image, source_format) -> list[OCRWord]:
        del image, source_format
        return self.words


def word(text: str, x: int, y: int) -> OCRWord:
    return OCRWord(text=text, left=x - 15, top=y - 8, right=x + 15, bottom=y + 8)


def tracker_words() -> list[OCRWord]:
    words = [
        word("Competitive", 150, 50),
        word("Ascent", 250, 50),
        word("13 DEFEAT 9", 500, 50),
        word("01/20/2025 08:30 PM", 700, 50),
        word("ACS", 400, 100),
        word("K", 470, 100),
        word("D", 520, 100),
        word("A", 570, 100),
        word("ADR", 620, 100),
        word("HS%", 670, 100),
        word("KAST", 720, 100),
        word("FK", 770, 100),
        word("FD", 820, 100),
        word("MK", 870, 100),
        word("Team A", 150, 130),
        word("Team B", 150, 390),
    ]
    for index in range(10):
        y = 160 + index * 42
        words.extend(
            [
                word(f"Player{index}", 200, y),
                word("300", 400, y),
                word("1", 470, y),
                word("1", 520, y),
                word("1", 570, y),
                word("120", 620, y),
                word("20", 670, y),
                word("75", 720, y),
                word("1", 770, y),
                word("1", 820, y),
                word("2", 870, y),
            ]
        )
    return words


def ingame_words() -> list[OCRWord]:
    words = [
        word("Competitive", 150, 40),
        word("Lotus", 250, 40),
        word("13 DEFEAT 9", 500, 40),
        word("01/20/2025 08:30 PM", 700, 40),
        word("K/D/A", 400, 100),
        word("Performance Score", 600, 100),
        word("First Bloods", 700, 100),
        word("Plants", 800, 100),
        word("Defuses", 900, 100),
    ]
    for index in range(10):
        y = 150 + index * 42
        words.extend(
            [
                word(f"Player{index}", 180, y),
                word("Jett", 290, y),
                word("1/1/1", 400, y),
                word("250", 600, y),
                word("1", 700, y),
                word("0", 800, y),
                word("0", 900, y),
            ]
        )
    return words


def test_prepare_screenshot_rejects_non_image_bytes() -> None:
    with pytest.raises(InvalidScoreboardImage, match="not a valid supported image"):
        prepare_screenshot(b"not an image")
    with pytest.raises(InvalidScoreboardImage, match="5 MB limit"):
        prepare_screenshot(b"x" * (5 * 1024 * 1024 + 1))


def test_prepare_screenshot_rejects_gif() -> None:
    from PIL import Image

    stream = BytesIO()
    Image.new("RGB", (320, 200)).save(stream, format="GIF")
    with pytest.raises(InvalidScoreboardImage, match="Only PNG, JPEG, and WebP"):
        prepare_screenshot(stream.getvalue())


@pytest.mark.parametrize(
    ("source_format", "words", "expected_acs", "expected_performance_score"),
    [
        ("ingame", ingame_words(), None, 250),
        ("tracker_gg", tracker_words(), 300, None),
    ],
)
def test_extracts_both_supported_scoreboard_formats(
    source_format: str,
    words: list[OCRWord],
    expected_acs: int | None,
    expected_performance_score: int | None,
) -> None:
    from PIL import Image

    result = extract_scoreboard(
        Image.new("RGB", (1000, 700)),
        source_format,
        FakeReader(words),
        "Player0",
    )

    assert len(result.players) == 10
    assert result.tracked_player_index == 0
    assert [player.team for player in result.players] == ["team_a"] * 5 + ["team_b"] * 5
    assert result.map_name in {"Ascent", "Lotus"}
    assert result.players[0].acs == expected_acs
    assert result.players[0].performance_score == expected_performance_score
    assert not result.validation_errors


def test_selects_a_unique_close_match_for_ocr_confusion() -> None:
    from PIL import Image

    words = [
        word("fl1ckN", int(item.x), int(item.y)) if item.text == "Player0" else item
        for item in ingame_words()
    ]

    result = extract_scoreboard(
        Image.new("RGB", (1000, 700)),
        "ingame",
        FakeReader(words),
        "f1ckN#zen",
    )

    assert result.tracked_player_index == 0


def test_tracker_tag_disambiguates_a_close_player_name() -> None:
    from PIL import Image

    words = [
        word("f1ckN#other", int(item.x), int(item.y))
        if item.text == "Player0"
        else word("fl1ckN#zen", int(item.x), int(item.y))
        if item.text == "Player1"
        else item
        for item in tracker_words()
    ]

    result = extract_scoreboard(
        Image.new("RGB", (1000, 700)),
        "tracker_gg",
        FakeReader(words),
        "f1ckN#zen",
    )

    assert result.tracked_player_index == 1


def test_ambiguous_close_player_names_require_manual_selection() -> None:
    from PIL import Image

    words = [
        word("fl1ckN", int(item.x), int(item.y))
        if item.text == "Player0"
        else word("f1ckN_", int(item.x), int(item.y))
        if item.text == "Player1"
        else item
        for item in ingame_words()
    ]

    result = extract_scoreboard(
        Image.new("RGB", (1000, 700)),
        "ingame",
        FakeReader(words),
        "f1ckN",
    )

    assert result.tracked_player_index is None
    assert "tracked_player_index: choose your row from the scoreboard." in result.validation_errors


def test_tracker_metrics_remain_distinct_and_available() -> None:
    match = NormalizedMatch.model_validate(
        {
            "game": "valorant",
            "provider": "screenshot",
            "external_id": "tracker:test",
            "queue": "competitive",
            "played_at": datetime(2025, 1, 20, 20, 30, tzinfo=UTC),
            "character": "Unknown",
            "result": "win",
            "rounds": 22,
            "won_rounds": 13,
            "kills": 20,
            "deaths": 15,
            "assists": 4,
            "acs": 300,
            "score": 6600,
            "adr": 120,
            "damage": 2640,
            "headshot_pct": 20,
            "kast_pct": 75,
            "first_kills": 2,
            "first_deaths": 1,
            "source_format": "tracker_gg",
            "available_metrics": [
                "kills",
                "deaths",
                "assists",
                "rounds",
                "acs",
                "adr",
                "headshot_pct",
                "kast_pct",
                "first_kills",
                "first_deaths",
            ],
        }
    )

    summary = compute_summary([match])
    row = build_match_summaries([match])[0]

    assert summary.acs == 300
    assert summary.adr == 120
    assert summary.headshot_pct == 20
    assert summary.kast_pct == 75
    assert row.acs == 300
    assert row.performance_score is None


def test_individually_sorted_in_game_rows_use_team_colors() -> None:
    from PIL import Image

    image = Image.new("RGB", (1000, 700), (10, 10, 10))
    red_rows = {0, 1, 3, 7, 9}
    for index in range(10):
        y = 150 + index * 42
        color = (55, 38, 48) if index in red_rows else (22, 68, 70)
        for x in range(850, 931):
            for row_y in range(y - 10, y + 11):
                image.putpixel((x, row_y), color)

    result = extract_scoreboard(image, "ingame", FakeReader(ingame_words()), "Player0")

    assert [player.team for player in result.players] == [
        "team_a" if index in red_rows else "team_b"
        for index in range(10)
    ]


def test_tracker_normal_queue_is_not_mislabeled_as_competitive() -> None:
    from PIL import Image

    words = [
        word("Normal" if item.text == "Competitive" else item.text, int(item.x), int(item.y))
        for item in tracker_words()
    ]
    result = extract_scoreboard(
        Image.new("RGB", (1000, 700)),
        "tracker_gg",
        FakeReader(words),
        "Player0",
    )

    assert result.queue == "unrated"


def test_tracker_competitive_metadata_reads_both_scores_by_team() -> None:
    from PIL import Image

    words = [
        item
        for item in tracker_words()
        if item.text not in {"13 DEFEAT 9", "Ascent"}
    ]
    words.extend(
        [
            word("Team A", 400, 50),
            word("2", 405, 50),
            word("Team B", 480, 50),
            word("9", 485, 50),
            word("Summit", 250, 50),
        ]
    )
    result = extract_scoreboard(
        Image.new("RGB", (1000, 700)),
        "tracker_gg",
        FakeReader(words),
        "Player0",
    )

    assert result.queue == "competitive"
    assert result.map_name == "Summit"
    assert (result.team_a_rounds, result.team_b_rounds) == (2, 9)


def test_tracker_rows_are_extracted_when_kda_headers_are_combined() -> None:
    from PIL import Image

    words = [
        word("Competitive", 350, 120),
        word("Summit", 470, 120),
        word("8/11/26.1:00PM", 700, 120),
        word("Team A 2", 400, 150),
        word("Team B 9", 550, 150),
        word("ACS", 756, 310),
        word("K/D", 1055, 310),
        word("ADR", 1204, 310),
        word("HS%", 1280, 310),
        word("KAST", 1352, 310),
    ]
    for index in range(10):
        y = 350 + index * 48
        words.extend(
            [
                word(f"Player{index}", 400, y),
                word("300", 756, y),
                word("1", 826, y),
                word("1", 885, y),
                word("1", 940, y),
                word("120", 1204, y),
                word("20%", 1280, y),
                word("75%", 1352, y),
            ]
        )
        if index == 0:
            words.append(word("Diamond 1", 420, y + 12))

    result = extract_scoreboard(
        Image.new("RGB", (1875, 931)),
        "tracker_gg",
        FakeReader(words),
        "Player0",
    )

    assert len(result.players) == 10
    assert [player.player_name for player in result.players] == [f"Player{index}" for index in range(10)]
    assert [(player.kills, player.deaths, player.assists) for player in result.players] == [(1, 1, 1)] * 10
    assert [player.team for player in result.players] == ["team_a"] * 5 + ["team_b"] * 5
    assert result.tracked_player_index == 0
    assert (result.team_a_rounds, result.team_b_rounds) == (2, 9)
    assert result.played_at is not None
    assert (result.played_at.year, result.played_at.month, result.played_at.day) == (2026, 8, 11)


def test_tracker_round_pair_is_not_confused_with_the_match_timestamp() -> None:
    from PIL import Image

    words = [
        word("Competitive", 350, 120),
        word("Team A", 400, 130),
        word("12 : 13", 470, 130),
        word("Team B", 550, 130),
        word("12/22/26, 9:57 PM", 700, 130),
    ]
    result = extract_scoreboard(
        Image.new("RGB", (1000, 700)),
        "tracker_gg",
        FakeReader(words),
        "Player0",
    )

    assert (result.team_a_rounds, result.team_b_rounds) == (12, 13)


def test_scoreboard_confirmation_persists_roster_without_screenshot_bytes(monkeypatch) -> None:
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            registered = client.post(
                "/auth/register",
                json={"email": "scoreboard@example.com", "password": "correct horse battery"},
            )
            assert registered.status_code == 201, registered.text
            linked = client.post(
                "/accounts",
                json={"game": "valorant", "riot_id": "Player0#TEST", "region": "eu"},
            )
            assert linked.status_code == 201, linked.text
            account_id = linked.json()["id"]
            assert client.get(f"/valorant/accounts/{account_id}/scoreboards").json() == []

            from PIL import Image

            monkeypatch.setattr(
                valorant_router,
                "get_paddle_ocr_reader",
                lambda: FakeReader(ingame_words()),
            )
            image_stream = BytesIO()
            Image.new("RGB", (1000, 700)).save(image_stream, format="PNG")
            extraction = client.post(
                f"/valorant/accounts/{account_id}/scoreboard/extract",
                data={"source_format": "ingame"},
                files={"screenshot": ("renamed.png", image_stream.getvalue(), "image/png")},
            )
            assert extraction.status_code == 200, extraction.text
            assert len(extraction.json()["players"]) == 10
            assert extraction.json()["source_format"] == "ingame"
            invalid_image = client.post(
                f"/valorant/accounts/{account_id}/scoreboard/extract",
                data={"source_format": "ingame"},
                files={"screenshot": ("renamed.png", b"not a PNG", "image/png")},
            )
            assert invalid_image.status_code == 400

            payload = {
                "source_format": "ingame",
                "map_name": "Lotus",
                "queue": "competitive",
                "played_at": datetime(2025, 1, 20, 20, 30, tzinfo=UTC).isoformat(),
                "team_a_rounds": 2,
                "team_b_rounds": 9,
                "tracked_player_index": 0,
                "players": [
                    {
                        "player_name": f"Player{index}",
                        "team": "team_a" if index < 5 else "team_b",
                        "agent": "Jett",
                        "performance_score": 250,
                        "kills": 1,
                        "deaths": 1,
                        "assists": 1,
                    }
                    for index in range(10)
                ],
            }
            inconsistent = {**payload, "players": [dict(player) for player in payload["players"]]}
            inconsistent["players"][0]["deaths"] = 2
            validation = client.post(
                f"/valorant/accounts/{account_id}/scoreboard/validate",
                json=inconsistent,
            )
            assert validation.status_code == 200
            assert any("team_b.kills/team_a.deaths" in error for error in validation.json()["validation_errors"])
            blocked = client.post(
                f"/valorant/accounts/{account_id}/scoreboard/confirm",
                json=inconsistent,
            )
            assert blocked.status_code == 422

            response = client.post(
                f"/valorant/accounts/{account_id}/scoreboard/confirm",
                json=payload,
            )
            assert response.status_code == 201, response.text
            assert response.json()["image_retained"] is False
            match_id = response.json()["match_id"]
            saved_scoreboards = client.get(f"/valorant/accounts/{account_id}/scoreboards")
            assert saved_scoreboards.status_code == 200, saved_scoreboards.text
            assert len(saved_scoreboards.json()) == 1
            assert saved_scoreboards.json()[0]["match_id"] == match_id
            assert saved_scoreboards.json()[0]["source_format"] == "ingame"

            with TestSession() as db:
                saved_match = db.scalar(select(Match).where(Match.id == match_id))
                assert saved_match is not None
                legacy_raw = dict(saved_match.raw_json)
                legacy_raw.pop("tracked_player_index", None)
                saved_match.raw_json = legacy_raw
                legacy_participants = db.scalars(
                    select(MatchParticipant).where(MatchParticipant.match_id == match_id)
                ).all()
                for participant in legacy_participants:
                    stats = dict(participant.stats_json)
                    stats.pop("scoreboard_index", None)
                    participant.stats_json = stats
                db.commit()

            edit_url = f"/valorant/accounts/{account_id}/scoreboard/{match_id}"
            saved_details = client.get(edit_url)
            assert saved_details.status_code == 200, saved_details.text
            assert saved_details.json()["tracked_player_index"] == 0
            edited_payload = {
                **payload,
                "map_name": "Haven",
                "players": [dict(player) for player in payload["players"]],
            }
            edited_payload["players"][0]["agent"] = "Sage"
            edited_payload["players"][0]["kills"] = 2
            edited_payload["players"][5]["deaths"] = 2
            invalid_edit = {**edited_payload, "players": [dict(player) for player in edited_payload["players"]]}
            invalid_edit["players"][0]["deaths"] = 2
            invalid_update = client.put(edit_url, json=invalid_edit)
            assert invalid_update.status_code == 422
            assert client.get(edit_url).json()["map_name"] == "Lotus"

            update_response = client.put(edit_url, json=edited_payload)
            assert update_response.status_code == 200, update_response.text
            saved_scoreboards = client.get(f"/valorant/accounts/{account_id}/scoreboards")
            assert saved_scoreboards.json()[0]["map_name"] == "Haven"
            assert saved_scoreboards.json()[0]["agent"] == "Sage"
            assert saved_scoreboards.json()[0]["kills"] == 2

            async def fake_analysis(context: dict[str, object]) -> ScoreboardAnalysisContent:
                context_text = str(context)
                assert "Player0" not in context_text
                assert context["result"] == "loss"
                assert context["rounds_for"] == 2
                assert context["rounds_against"] == 9
                team_average = context.get("team_average")
                assert isinstance(team_average, dict)
                assert team_average["kills"] == 1.2
                return ScoreboardAnalysisContent(
                    summary="The match was a loss; one match is a small sample.",
                    strengths=["You recorded assists."],
                    focus_areas=["Review opening duel outcomes."],
                    next_steps=["Track opening duels across several matches."],
                )

            monkeypatch.setattr(valorant_router, "generate_scoreboard_analysis", fake_analysis)
            analysis_response = client.post(
                f"/valorant/accounts/{account_id}/scoreboard/{match_id}/analysis",
            )
            assert analysis_response.status_code == 200, analysis_response.text
            assert analysis_response.json()["match_id"] == match_id
            assert analysis_response.json()["focus_areas"] == ["Review opening duel outcomes."]

            async def rejected_analysis(context: dict[str, object]) -> ScoreboardAnalysisContent:
                raise ScoreboardAnalysisProviderError(400)

            monkeypatch.setattr(valorant_router, "generate_scoreboard_analysis", rejected_analysis)
            provider_error = client.post(
                f"/valorant/accounts/{account_id}/scoreboard/{match_id}/analysis",
            )
            assert provider_error.status_code == 502
            assert "OPENROUTER_MODEL" in provider_error.json()["detail"]

            with TestSession() as db:
                match = db.scalar(select(Match).where(Match.id == response.json()["match_id"]))
                assert match is not None
                assert match.source == "screenshot"
                assert match.map_name == "Haven"
                assert match.raw_json["tracked_player_index"] == 0
                assert len(match.raw_json["players"]) == 10
                assert "image" not in match.raw_json
                participants = list(
                    db.scalars(select(MatchParticipant).where(MatchParticipant.match_id == match.id)).all()
                )
                assert len(participants) == 10
                tracked = [participant for participant in participants if participant.is_tracked]
                assert len(tracked) == 1
                assert tracked[0].game_account_id == account_id
                assert tracked[0].character == "Sage"

            stats = client.get(f"/valorant/accounts/{account_id}/stats")
            assert stats.status_code == 200, stats.text
            assert stats.json()["source"] == "screenshot"
            assert stats.json()["matches"][0]["kills"] == 2
            assert stats.json()["summary"]["acs"] is None
            assert stats.json()["summary"]["adr"] is None
            assert stats.json()["matches"][0]["acs"] is None
            assert stats.json()["matches"][0]["performance_score"] == 250
            rating = client.get(f"/valorant/accounts/{account_id}/rating")
            assert rating.status_code == 404
            assert "Screenshot-imported matches" in rating.json()["detail"]

            client.post("/auth/logout")
            unauthenticated_analysis = client.post(
                f"/valorant/accounts/{account_id}/scoreboard/{match_id}/analysis",
            )
            assert unauthenticated_analysis.status_code == 401
            assert client.get(edit_url).status_code == 401
            unauthenticated_confirmation = client.post(
                f"/valorant/accounts/{account_id}/scoreboard/confirm",
                json=payload,
            )
            assert unauthenticated_confirmation.status_code == 401
            client.post(
                "/auth/register",
                json={"email": "other-scoreboard@example.com", "password": "correct horse battery"},
            )
            foreign_analysis = client.post(
                f"/valorant/accounts/{account_id}/scoreboard/{match_id}/analysis",
            )
            assert foreign_analysis.status_code == 404
            assert client.get(edit_url).status_code == 404
            assert client.put(edit_url, json=edited_payload).status_code == 404
            foreign_scoreboards = client.get(f"/valorant/accounts/{account_id}/scoreboards")
            assert foreign_scoreboards.status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(bind=engine)
