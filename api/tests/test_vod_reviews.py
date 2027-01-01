from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.models import (
    GameAccount,
    Match,
    OrganizationMembership,
    User,
    VODComment,
    VODReview,
)
from app.services.vod_urls import validate_vod_url
from tests.org_test_utils import ApiHarness


def _member_id(harness: ApiHarness, org_id: str, viewer: str, email: str) -> str:
    response = harness.client(viewer).get(f"/organizations/{org_id}/members")
    assert response.status_code == 200, response.text
    for member in response.json():
        if member["user_id"] == harness.user_id(email):
            return member["id"]
    raise AssertionError(f"Member {email} not found")


def _setup_vod(h: ApiHarness):
    h.register("owner@example.com")
    h.register("manager@example.com")
    h.register("coach@example.com")
    h.register("player@example.com")
    h.register("other-player@example.com")
    h.register("outsider@example.com")
    org = h.create_org("owner@example.com")
    org_id = org["id"]
    h.invite_and_accept("owner@example.com", "manager@example.com", "manager", org_id=org_id)
    h.invite_and_accept("owner@example.com", "coach@example.com", "coach", org_id=org_id)
    h.invite_and_accept("owner@example.com", "player@example.com", "player", org_id=org_id)
    h.invite_and_accept("owner@example.com", "other-player@example.com", "player", org_id=org_id)
    return {
        "org_id": org_id,
        "owner_id": _member_id(h, org_id, "owner@example.com", "owner@example.com"),
        "manager_id": _member_id(h, org_id, "owner@example.com", "manager@example.com"),
        "coach_id": _member_id(h, org_id, "owner@example.com", "coach@example.com"),
        "player_id": _member_id(h, org_id, "owner@example.com", "player@example.com"),
        "other_player_id": _member_id(h, org_id, "owner@example.com", "other-player@example.com"),
    }


def _review_payload(subject_id: str, **overrides):
    body = {
        "subject_membership_id": subject_id,
        "game": "valorant",
        "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "title": "Round review",
        "duration_ms": 600000,
    }
    body.update(overrides)
    return body


def _create_review(h: ApiHarness, org_id: str, actor: str, subject_id: str, **overrides):
    response = h.client(actor).post(
        f"/organizations/{org_id}/vod-reviews",
        json=_review_payload(subject_id, **overrides),
    )
    return response


def test_url_validation_rejects_and_normalizes() -> None:
    rejected = [
        "http://www.youtube.com/watch?v=abc",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "data:text/html,<script>alert(1)</script>",
        "ftp://youtube.com/video",
        "//youtube.com/watch?v=abc",
        "https://localhost/watch?v=abc",
        "https://foo.localhost/watch?v=abc",
        "https://127.0.0.1/watch?v=abc",
        "https://10.0.0.5/watch?v=abc",
        "https://192.168.1.10/watch?v=abc",
        "https://172.16.0.1/watch?v=abc",
        "https://[::1]/watch?v=abc",
        "https://user:password@youtube.com/watch?v=abc",
        "https://user@youtube.com/watch?v=abc",
        "https://youtube.com@evil.com/watch?v=abc",
        "https://example.com/watch?v=abc",
        "https://youtube.com.evil.com/watch?v=abc",
        "https://evil-youtube.com/watch?v=abc",
        "https://youtube.co/watch?v=abc",
        "https://www.twitch.tv.evil.com/videos/1",
        "https://twitch.tv:8443/videos/1",
        "https://youtube.com./watch?v=abc",
        "https://youtube.com/watch?v=abc def",
        "https://youtube.com\\@evil.com/watch?v=abc",
        "",
    ]
    for candidate in rejected:
        with pytest.raises(ValueError):
            validate_vod_url(candidate)

    assert validate_vod_url("https://www.youtube.com/watch?v=abc") == "https://www.youtube.com/watch?v=abc"
    assert validate_vod_url("HTTPS://WWW.YOUTUBE.COM:443/watch?v=abc#frag") == "https://www.youtube.com/watch?v=abc"
    assert validate_vod_url("https://youtu.be/abc") == "https://youtu.be/abc"
    assert validate_vod_url("https://www.twitch.tv/videos/123") == "https://www.twitch.tv/videos/123"
    assert validate_vod_url("https://clips.twitch.tv/ClipSlug") == "https://clips.twitch.tv/ClipSlug"


def test_vod_isolation_and_permissions() -> None:
    with ApiHarness() as h:
        ids = _setup_vod(h)
        org_id = ids["org_id"]

        created = _create_review(h, org_id, "coach@example.com", ids["player_id"])
        assert created.status_code == 201, created.text
        review_id = created.json()["id"]
        assert created.json()["status"] == "pending"

        # Nonmembers cannot list, read, create, or mutate reviews or comments.
        outsider = h.client("outsider@example.com")
        assert outsider.get(f"/organizations/{org_id}/vod-reviews").status_code == 404
        assert outsider.get(f"/organizations/{org_id}/vod-reviews/{review_id}").status_code == 404
        assert outsider.post(
            f"/organizations/{org_id}/vod-reviews", json=_review_payload(ids["player_id"])
        ).status_code == 404
        assert outsider.patch(
            f"/organizations/{org_id}/vod-reviews/{review_id}", json={"title": "x"}
        ).status_code == 404
        assert outsider.delete(f"/organizations/{org_id}/vod-reviews/{review_id}").status_code == 404
        assert outsider.post(
            f"/organizations/{org_id}/vod-reviews/{review_id}/comments",
            json={"timestamp_ms": 1000, "tag": "mechanics", "body": "Hi"},
        ).status_code == 404

        # A member of a different organization is 404 even with valid IDs/paths.
        other_org = h.create_org("outsider@example.com", "Outsider Org")
        assert outsider.get(f"/organizations/{other_org['id']}/vod-reviews/{review_id}").status_code == 404
        assert outsider.post(
            f"/organizations/{other_org['id']}/vod-reviews",
            json=_review_payload(ids["player_id"]),
        ).status_code == 404

        # Same-org player not assigned to the review gets 403.
        other_player = h.client("other-player@example.com")
        assert other_player.get(f"/organizations/{org_id}/vod-reviews/{review_id}").status_code == 403
        assert other_player.post(
            f"/organizations/{org_id}/vod-reviews/{review_id}/comments",
            json={"timestamp_ms": 1000, "tag": "other", "body": "Not mine"},
        ).status_code == 403
        assert other_player.get(f"/organizations/{org_id}/vod-reviews").json()["items"] == []

        # Assigned player can view and list their review, but cannot create reviews/status.
        player = h.client("player@example.com")
        assert player.get(f"/organizations/{org_id}/vod-reviews/{review_id}").status_code == 200
        assert len(player.get(f"/organizations/{org_id}/vod-reviews").json()["items"]) == 1
        assert player.post(
            f"/organizations/{org_id}/vod-reviews", json=_review_payload(ids["other_player_id"])
        ).status_code == 403
        assert player.patch(
            f"/organizations/{org_id}/vod-reviews/{review_id}", json={"status": "in_review"}
        ).status_code == 403
        assert player.delete(f"/organizations/{org_id}/vod-reviews/{review_id}").status_code == 403

        # Coach leaves a comment; player can reply but cannot edit/delete coach feedback.
        coach = h.client("coach@example.com")
        coach_comment = coach.post(
            f"/organizations/{org_id}/vod-reviews/{review_id}/comments",
            json={"timestamp_ms": 1000, "tag": "mechanics", "body": "Watch the crosshair placement."},
        )
        assert coach_comment.status_code == 201, coach_comment.text
        coach_comment_id = coach_comment.json()["id"]

        player_reply = player.post(
            f"/organizations/{org_id}/vod-reviews/{review_id}/comments",
            json={"timestamp_ms": 1500, "tag": "other", "body": "Thanks, I will review it."},
        )
        assert player_reply.status_code == 201, player_reply.text
        reply_id = player_reply.json()["id"]

        assert player.patch(
            f"/organizations/{org_id}/vod-reviews/{review_id}/comments/{coach_comment_id}",
            json={"body": "Player overwrite"},
        ).status_code == 403
        assert player.delete(
            f"/organizations/{org_id}/vod-reviews/{review_id}/comments/{coach_comment_id}"
        ).status_code == 403
        # Player can edit and delete their own reply.
        assert player.patch(
            f"/organizations/{org_id}/vod-reviews/{review_id}/comments/{reply_id}",
            json={"body": "Updated reply", "timestamp_ms": 1600},
        ).status_code == 200
        assert player.delete(
            f"/organizations/{org_id}/vod-reviews/{review_id}/comments/{reply_id}"
        ).status_code == 204

        # Staff roles can create/manage reviews and edit/delete comments.
        for actor in ("owner@example.com", "manager@example.com", "coach@example.com"):
            assert h.client(actor).get(f"/organizations/{org_id}/vod-reviews/{review_id}").status_code == 200
            assert h.client(actor).patch(
                f"/organizations/{org_id}/vod-reviews/{review_id}", json={"title": f"{actor} title"}
            ).status_code == 200
        manager = h.client("manager@example.com")
        assert manager.patch(
            f"/organizations/{org_id}/vod-reviews/{review_id}/comments/{coach_comment_id}",
            json={"body": "Manager edit"},
        ).status_code == 200
        assert manager.delete(
            f"/organizations/{org_id}/vod-reviews/{review_id}/comments/{coach_comment_id}"
        ).status_code == 204

        # Review cannot target a staff membership, only an active organization player.
        assert _create_review(h, org_id, "owner@example.com", ids["coach_id"]).status_code == 422
        assert _create_review(h, org_id, "owner@example.com", str(uuid4())).status_code == 404
        assert _create_review(h, org_id, "owner@example.com", "not-a-member").status_code == 422


def test_workflow_transitions_and_status_enforcement() -> None:
    with ApiHarness() as h:
        ids = _setup_vod(h)
        org_id = ids["org_id"]
        coach = h.client("coach@example.com")
        player = h.client("player@example.com")
        review = _create_review(h, org_id, "coach@example.com", ids["player_id"]).json()
        url = f"/organizations/{org_id}/vod-reviews/{review['id']}"

        # Pending cannot jump directly to completed.
        assert coach.patch(url, json={"status": "completed"}).status_code == 400
        assert coach.patch(url, json={"status": "in_review"}).status_code == 200
        assert coach.get(url).json()["status"] == "in_review"
        # Same-status and backwards transitions rejected.
        assert coach.patch(url, json={"status": "in_review"}).status_code == 400
        assert coach.patch(url, json={"status": "pending"}).status_code == 400
        assert coach.patch(url, json={"status": "completed"}).status_code == 200
        # Completed cannot go back to pending, but staff can reopen to in_review.
        assert coach.patch(url, json={"status": "pending"}).status_code == 400
        assert coach.patch(url, json={"status": "in_review"}).status_code == 200
        assert coach.get(url).json()["status"] == "in_review"
        # Players cannot alter status.
        assert player.patch(url, json={"status": "completed"}).status_code == 403


def test_comment_validation_body_tags_and_duration() -> None:
    with ApiHarness() as h:
        ids = _setup_vod(h)
        org_id = ids["org_id"]
        coach = h.client("coach@example.com")
        review = _create_review(h, org_id, "coach@example.com", ids["player_id"], duration_ms=10000).json()
        url = f"/organizations/{org_id}/vod-reviews/{review['id']}"

        def add_comment(**body):
            payload = {"timestamp_ms": 1000, "tag": "mechanics", "body": "Good trade."}
            payload.update(body)
            return coach.post(f"{url}/comments", json=payload)

        # Negative timestamp rejected; timestamp > duration rejected; equal accepted.
        assert add_comment(timestamp_ms=-1).status_code == 422
        assert add_comment(timestamp_ms=10001).status_code == 422
        assert add_comment(timestamp_ms=10000).status_code == 201
        # Controlled tag set: invalid rejected, all valid tags allowed.
        assert add_comment(tag="strategy").status_code == 422
        for tag in [
            "mechanics",
            "decision_making",
            "positioning",
            "communication",
            "objective_play",
            "other",
        ]:
            assert add_comment(tag=tag).status_code == 201, tag
        # Bounded body: blank rejected, >2000 rejected, exactly 2000 accepted.
        assert add_comment(body="   ").status_code == 422
        assert add_comment(body="x" * 2001).status_code == 422
        assert add_comment(body="y" * 2000).status_code == 201
        comment = add_comment(body="Editable").json()
        assert coach.patch(f"{url}/comments/{comment['id']}", json={"timestamp_ms": 10001}).status_code == 422
        assert coach.patch(f"{url}/comments/{comment['id']}", json={"timestamp_ms": -5}).status_code == 422
        assert coach.patch(f"{url}/comments/{comment['id']}", json={"tag": "bad"}).status_code == 422
        assert coach.patch(f"{url}/comments/{comment['id']}", json={"body": "z" * 2001}).status_code == 422
        assert coach.patch(f"{url}/comments/{comment['id']}", json={}).status_code == 422

        # Review duration must be non-negative; cannot shrink below existing comment timestamps.
        assert coach.patch(url, json={"duration_ms": -1}).status_code == 422
        assert coach.patch(url, json={"duration_ms": 500}).status_code == 422
        assert coach.patch(url, json={"duration_ms": 12000}).status_code == 200
        # When duration is unknown, any nonnegative timestamp is accepted.
        no_duration = _create_review(
            h, org_id, "coach@example.com", ids["player_id"], duration_ms=None
        ).json()
        no_duration_url = f"/organizations/{org_id}/vod-reviews/{no_duration['id']}"
        assert coach.post(
            f"{no_duration_url}/comments",
            json={"timestamp_ms": 999999999, "tag": "other", "body": "Long video"},
        ).status_code == 201

        # URL validation is rerun on PATCH.
        assert coach.patch(url, json={"video_url": "http://youtube.com/watch?v=x"}).status_code == 422
        assert coach.patch(url, json={"video_url": "https://youtube.com.evil.com/watch?v=x"}).status_code == 422
        updated = coach.patch(url, json={"video_url": "HTTPS://YOUTU.BE/abc#frag"})
        assert updated.status_code == 200
        assert updated.json()["video_url"] == "https://youtu.be/abc"


def test_delete_review_cascades_comments_and_preserves_shared_data() -> None:
    with ApiHarness() as h:
        ids = _setup_vod(h)
        org_id = ids["org_id"]
        owner = h.client("owner@example.com")
        coach = h.client("coach@example.com")
        player = h.client("player@example.com")

        account = player.post(
            "/accounts", json={"game": "valorant", "riot_id": "Player#VOD", "region": "eu"}
        ).json()
        assert owner.put(
            f"/organizations/{org_id}/members/{ids['player_id']}/game-accounts",
            json={"game_account_ids": [account["id"]]},
        ).status_code == 200
        with h.Session() as db:
            db.add(
                Match(
                    game="valorant",
                    provider_id="vod-shared-match",
                    queue="competitive",
                    played_at=datetime(2026, 1, 1, tzinfo=UTC),
                    source="henrik",
                )
            )
            db.commit()

        review = _create_review(h, org_id, "coach@example.com", ids["player_id"]).json()
        url = f"/organizations/{org_id}/vod-reviews/{review['id']}"
        comment = coach.post(
            f"{url}/comments",
            json={"timestamp_ms": 1000, "tag": "positioning", "body": "Hold back."},
        ).json()
        assert player.post(
            f"{url}/comments",
            json={"timestamp_ms": 2000, "tag": "other", "body": "Understood."},
        ).status_code == 201

        deleted = coach.delete(url)
        assert deleted.status_code == 204
        assert coach.get(url).status_code == 404

        with h.Session() as db:
            assert db.get(VODReview, review["id"]) is None
            assert db.scalar(select(VODComment).where(VODComment.id == comment["id"])) is None
            assert db.scalar(select(VODComment).where(VODComment.review_id == review["id"])) is None
            assert db.get(User, h.user_id("player@example.com")) is not None
            assert db.get(OrganizationMembership, ids["player_id"]) is not None
            assert db.get(GameAccount, account["id"]) is not None
            assert db.scalar(select(Match).where(Match.provider_id == "vod-shared-match")) is not None

        # Deleting the organization cascades remaining reviews/comments too.
        review2 = _create_review(h, org_id, "owner@example.com", ids["player_id"]).json()
        assert coach.post(
            f"/organizations/{org_id}/vod-reviews/{review2['id']}/comments",
            json={"timestamp_ms": 500, "tag": "other", "body": "Org delete test."},
        ).status_code == 201
        assert owner.delete(f"/organizations/{org_id}?confirm=true").status_code == 204
        with h.Session() as db:
            assert db.get(VODReview, review2["id"]) is None
            assert db.scalar(select(VODComment).where(VODComment.review_id == review2["id"])) is None
            assert db.get(GameAccount, account["id"]) is not None
            assert db.get(User, h.user_id("player@example.com")) is not None


def test_vod_list_pagination_and_filters_across_orgs() -> None:
    with ApiHarness() as h:
        ids = _setup_vod(h)
        org_a = ids["org_id"]
        org_b = h.create_org("owner@example.com", "Second Org")
        org_b_id = org_b["id"]
        h.invite_and_accept("owner@example.com", "other-player@example.com", "player", org_id=org_b_id)
        player_b_id = _member_id(h, org_b_id, "owner@example.com", "other-player@example.com")
        owner = h.client("owner@example.com")

        created_ids = []
        for index in range(3):
            response = _create_review(
                h,
                org_a,
                "owner@example.com",
                ids["player_id"],
                title=f"A{index}",
                game="valorant" if index < 2 else "league",
            )
            assert response.status_code == 201
            created_ids.append(response.json()["id"])
        # Another player's review in org A.
        other_review = _create_review(
            h, org_a, "owner@example.com", ids["other_player_id"], title="Other player"
        ).json()
        # Review in org B.
        org_b_review = _create_review(
            h, org_b_id, "owner@example.com", player_b_id, title="Org B", game="league"
        ).json()

        # List is scoped to organization A and paginates.
        page1 = owner.get(f"/organizations/{org_a}/vod-reviews", params={"page": 1, "page_size": 3})
        assert page1.status_code == 200
        assert page1.json()["total"] == 4
        assert len(page1.json()["items"]) == 3
        page2 = owner.get(f"/organizations/{org_a}/vod-reviews", params={"page": 2, "page_size": 3})
        assert len(page2.json()["items"]) == 1
        all_ids = {item["id"] for item in page1.json()["items"]} | {item["id"] for item in page2.json()["items"]}
        assert org_b_review["id"] not in all_ids
        assert other_review["id"] in all_ids

        # Filters by game, player, and status.
        by_game = owner.get(f"/organizations/{org_a}/vod-reviews", params={"game": "league"})
        assert by_game.json()["total"] == 1
        assert by_game.json()["items"][0]["id"] == created_ids[2]
        by_player = owner.get(
            f"/organizations/{org_a}/vod-reviews", params={"subject_membership_id": ids["other_player_id"]}
        )
        assert by_player.json()["total"] == 1
        assert by_player.json()["items"][0]["id"] == other_review["id"]
        by_status = owner.get(f"/organizations/{org_a}/vod-reviews", params={"status": "completed"})
        assert by_status.json()["total"] == 0
        assert owner.patch(
            f"/organizations/{org_a}/vod-reviews/{created_ids[0]}", json={"status": "in_review"}
        ).status_code == 200
        by_status = owner.get(f"/organizations/{org_a}/vod-reviews", params={"status": "in_review"})
        assert by_status.json()["total"] == 1

        # Player list only contains their own assigned review; filter cannot reveal others.
        player = h.client("player@example.com")
        player_list = player.get(f"/organizations/{org_a}/vod-reviews")
        assert player_list.json()["total"] == 3
        assert all(item["subject_membership_id"] == ids["player_id"] for item in player_list.json()["items"])
        sneaky = player.get(
            f"/organizations/{org_a}/vod-reviews", params={"subject_membership_id": ids["other_player_id"]}
        )
        assert sneaky.json()["total"] == 0
        # Org B's review is only visible through org B.
        assert owner.get(f"/organizations/{org_b_id}/vod-reviews").json()["total"] == 1
        assert player.get(f"/organizations/{org_b_id}/vod-reviews").status_code == 404
