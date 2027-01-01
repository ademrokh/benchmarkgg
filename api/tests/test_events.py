from datetime import datetime, timezone

from sqlalchemy import select

from app.core.timezones import format_in_timezone, validate_iana_timezone
from app.models import MemberAvailability, OrganizationEvent
from tests.org_test_utils import ApiHarness


def _member_id(harness: ApiHarness, org_id: str, viewer: str, email: str) -> str:
    response = harness.client(viewer).get(f"/organizations/{org_id}/members")
    assert response.status_code == 200, response.text
    for member in response.json():
        if member["user_id"] == harness.user_id(email):
            return member["id"]
    raise AssertionError(f"Member {email} not found")


def _event_payload(start: str, end: str, participant_ids: list[str], **overrides):
    body = {
        "title": "Scrim block",
        "description": "Practice scrim",
        "event_type": "scrim",
        "game": "valorant",
        "starts_at": start,
        "ends_at": end,
        "timezone": "America/New_York",
        "participant_membership_ids": participant_ids,
    }
    body.update(overrides)
    return body


def _setup_org(h: ApiHarness):
    h.register("owner@example.com")
    h.register("manager@example.com")
    h.register("coach@example.com")
    h.register("player@example.com")
    h.register("other@example.com")
    h.register("outsider@example.com")
    org = h.create_org("owner@example.com")
    org_id = org["id"]
    h.invite_and_accept("owner@example.com", "manager@example.com", "manager", org_id=org_id)
    h.invite_and_accept("owner@example.com", "coach@example.com", "coach", org_id=org_id)
    h.invite_and_accept("owner@example.com", "player@example.com", "player", org_id=org_id)
    h.invite_and_accept("owner@example.com", "other@example.com", "player", org_id=org_id)
    return {
        "org": org,
        "org_id": org_id,
        "owner_id": _member_id(h, org_id, "owner@example.com", "owner@example.com"),
        "manager_id": _member_id(h, org_id, "owner@example.com", "manager@example.com"),
        "coach_id": _member_id(h, org_id, "owner@example.com", "coach@example.com"),
        "player_id": _member_id(h, org_id, "owner@example.com", "player@example.com"),
        "other_id": _member_id(h, org_id, "owner@example.com", "other@example.com"),
    }


def test_event_permissions_and_nonmember_isolation() -> None:
    with ApiHarness() as h:
        ids = _setup_org(h)
        org_id = ids["org_id"]
        payload = _event_payload(
            "2026-03-10T18:00:00-04:00",
            "2026-03-10T20:00:00-04:00",
            [ids["player_id"]],
        )

        # Nonmember cannot enumerate or create events or availability.
        outsider = h.client("outsider@example.com")
        assert outsider.get(f"/organizations/{org_id}/events").status_code == 404
        assert outsider.get(f"/organizations/{org_id}/availability").status_code == 404
        assert outsider.post(f"/organizations/{org_id}/events", json=payload).status_code == 404
        assert outsider.post(
            f"/organizations/{org_id}/availability",
            json={
                "starts_at": "2026-03-10T18:00:00-04:00",
                "ends_at": "2026-03-10T19:00:00-04:00",
                "timezone": "America/New_York",
                "kind": "available",
            },
        ).status_code == 404

        # Player can view/respond but cannot create, edit, or delete events.
        player = h.client("player@example.com")
        assert player.get(f"/organizations/{org_id}/events").status_code == 200
        assert player.post(f"/organizations/{org_id}/events", json=payload).status_code == 403

        created = h.client("coach@example.com").post(f"/organizations/{org_id}/events", json=payload)
        assert created.status_code == 201, created.text
        event_id = created.json()["id"]
        assert player.patch(f"/organizations/{org_id}/events/{event_id}", json={"title": "New"}).status_code == 403
        assert player.delete(f"/organizations/{org_id}/events/{event_id}").status_code == 403

        # Coach, manager, and owner can manage events.
        assert h.client("coach@example.com").patch(
            f"/organizations/{org_id}/events/{event_id}", json={"title": "Coach edit"}
        ).status_code == 200
        assert h.client("manager@example.com").patch(
            f"/organizations/{org_id}/events/{event_id}", json={"title": "Manager edit"}
        ).status_code == 200
        assert h.client("owner@example.com").patch(
            f"/organizations/{org_id}/events/{event_id}", json={"title": "Owner edit"}
        ).status_code == 200

        # Cross-organization event ID through another org path is 404.
        org_b = h.create_org("outsider@example.com", "Other Org")
        assert h.client("outsider@example.com").get(
            f"/organizations/{org_b['id']}/events/{event_id}"
        ).status_code == 404
        assert h.client("player@example.com").get(
            f"/organizations/{org_b['id']}/events/{event_id}"
        ).status_code == 404

        # Event detail includes attendee status.
        detail = player.get(f"/organizations/{org_id}/events/{event_id}")
        assert detail.status_code == 200
        assert detail.json()["participants"][0]["response"] == "invited"
        assert detail.json()["starts_at_utc"].endswith("Z")


def test_event_validation_rejects_bad_inputs() -> None:
    with ApiHarness() as h:
        ids = _setup_org(h)
        org_id = ids["org_id"]
        owner = h.client("owner@example.com")
        url = f"/organizations/{org_id}/events"

        def post(body):
            return owner.post(url, json=body)

        # ends_at must be after starts_at (equal is rejected too).
        assert post(_event_payload("2026-03-10T18:00:00Z", "2026-03-10T18:00:00Z", [])).status_code == 422
        assert post(_event_payload("2026-03-10T18:00:00Z", "2026-03-10T17:00:00Z", [])).status_code == 422
        # Naive datetimes rejected for events.
        assert post(_event_payload("2026-03-10T18:00:00", "2026-03-10T19:00:00", [])).status_code == 422
        # Invalid game, event type, and timezone rejected.
        assert post(_event_payload("2026-03-10T18:00:00Z", "2026-03-10T19:00:00Z", [], game="dota")).status_code == 422
        assert post(_event_payload("2026-03-10T18:00:00Z", "2026-03-10T19:00:00Z", [], event_type="meeting")).status_code == 422
        assert post(_event_payload("2026-03-10T18:00:00Z", "2026-03-10T19:00:00Z", [], timezone="Mars/Olympus")).status_code == 422
        # Nonmember and removed member participants rejected.
        assert post(_event_payload("2026-03-10T18:00:00Z", "2026-03-10T19:00:00Z", ["not-a-member"])).status_code == 422
        assert owner.delete(f"/organizations/{org_id}/members/{ids['other_id']}").status_code == 204
        assert post(_event_payload("2026-03-10T18:00:00Z", "2026-03-10T19:00:00Z", [ids["other_id"]])).status_code == 422

        # Availability rejects naive datetimes, bad intervals, invalid kind/timezone.
        availability_body = {
            "starts_at": "2026-03-10T18:00:00Z",
            "ends_at": "2026-03-10T19:00:00Z",
            "timezone": "UTC",
            "kind": "available",
        }
        assert h.client("player@example.com").post(
            f"/organizations/{org_id}/availability",
            json={**availability_body, "starts_at": "2026-03-10T18:00:00"},
        ).status_code == 422
        assert h.client("player@example.com").post(
            f"/organizations/{org_id}/availability",
            json={**availability_body, "ends_at": "2026-03-10T17:00:00Z"},
        ).status_code == 422
        assert h.client("player@example.com").post(
            f"/organizations/{org_id}/availability",
            json={**availability_body, "timezone": "Not/AZone"},
        ).status_code == 422
        assert h.client("player@example.com").post(
            f"/organizations/{org_id}/availability",
            json={**availability_body, "kind": "maybe"},
        ).status_code == 422


def test_conflict_detection_half_open_and_confirm_override() -> None:
    with ApiHarness() as h:
        ids = _setup_org(h)
        org_id = ids["org_id"]
        owner = h.client("owner@example.com")
        player = h.client("player@example.com")
        events_url = f"/organizations/{org_id}/events"

        first = owner.post(
            events_url,
            json=_event_payload("2026-03-10T18:00:00Z", "2026-03-10T20:00:00Z", [ids["player_id"]]),
        )
        assert first.status_code == 201, first.text
        first_id = first.json()["id"]
        # Not accepted yet: invited participant does not conflict.
        overlap_body = _event_payload("2026-03-10T19:00:00Z", "2026-03-10T21:00:00Z", [ids["player_id"]])
        invited_no_conflict = owner.post(events_url, json=overlap_body)
        assert invited_no_conflict.status_code == 201, invited_no_conflict.text
        invited_event_id = invited_no_conflict.json()["id"]

        # Player accepts first event.
        accepted = player.put(
            f"{events_url}/{first_id}/response", json={"response": "accepted"}
        )
        assert accepted.status_code == 200
        assert accepted.json()["participants"][0]["response"] == "accepted"

        # Touching intervals do not conflict (half-open [start, end)).
        touching = owner.post(
            events_url,
            json=_event_payload("2026-03-10T20:00:00Z", "2026-03-10T21:00:00Z", [ids["player_id"]]),
        )
        assert touching.status_code == 201, touching.text

        # Overlapping accepted event returns 409 with structured conflicts and writes nothing.
        before_count = len(owner.get(events_url, params={"start": "2026-03-10T00:00:00Z", "end": "2026-03-11T00:00:00Z"}).json()["items"])
        conflict = owner.post(events_url, json=overlap_body)
        assert conflict.status_code == 409, conflict.text
        detail = conflict.json()["detail"]
        assert detail["message"] == "Scheduling conflict detected."
        assert len(detail["conflicts"]) == 1
        summary = detail["conflicts"][0]
        assert summary["type"] == "event"
        assert summary["event_id"] == first_id
        assert summary["membership_id"] == ids["player_id"]
        assert summary["title"] == "Scrim block"
        assert summary["starts_at"].startswith("2026-03-10T18:00:00")
        assert summary["ends_at"].startswith("2026-03-10T20:00:00")
        after_count = len(owner.get(events_url, params={"start": "2026-03-10T00:00:00Z", "end": "2026-03-11T00:00:00Z"}).json()["items"])
        assert after_count == before_count

        # Explicit confirmation saves and still returns the conflict list.
        confirmed = owner.post(f"{events_url}?confirm_conflicts=true", json=overlap_body)
        assert confirmed.status_code == 201, confirmed.text
        assert len(confirmed.json()["conflicts"]) == 1
        confirmed_id = confirmed.json()["id"]
        assert owner.get(f"{events_url}/{confirmed_id}").status_code == 200

        # Edit reruns conflict checks and writes nothing on 409.
        edit = owner.patch(
            f"{events_url}/{confirmed_id}",
            json={"starts_at": "2026-03-10T18:30:00Z", "ends_at": "2026-03-10T19:30:00Z"},
        )
        assert edit.status_code == 409
        assert owner.get(f"{events_url}/{confirmed_id}").json()["starts_at_utc"].startswith("2026-03-10T19:00:00")
        edited = owner.patch(
            f"{events_url}/{confirmed_id}?confirm_conflicts=true",
            json={"starts_at": "2026-03-10T18:30:00Z", "ends_at": "2026-03-10T19:30:00Z"},
        )
        assert edited.status_code == 200
        assert len(edited.json()["conflicts"]) == 1
        # Body-level confirmation is also supported.
        body_confirm = owner.post(events_url, json={**overlap_body, "confirm_conflicts": True})
        assert body_confirm.status_code == 201, body_confirm.text
        assert len(body_confirm.json()["conflicts"]) >= 1

        # Touching edit has no conflict.
        no_conflict_edit = owner.patch(
            f"{events_url}/{invited_event_id}",
            json={"starts_at": "2026-03-10T20:00:00Z", "ends_at": "2026-03-10T21:00:00Z"},
        )
        assert no_conflict_edit.status_code == 200
        assert no_conflict_edit.json()["conflicts"] == []


def test_declined_cancelled_and_unavailability_conflicts() -> None:
    with ApiHarness() as h:
        ids = _setup_org(h)
        org_id = ids["org_id"]
        owner = h.client("owner@example.com")
        player = h.client("player@example.com")
        other = h.client("other@example.com")
        events_url = f"/organizations/{org_id}/events"

        first = owner.post(
            events_url,
            json=_event_payload("2026-03-11T18:00:00Z", "2026-03-11T20:00:00Z", [ids["player_id"]]),
        ).json()
        player.put(f"{events_url}/{first['id']}/response", json={"response": "accepted"})

        # Declining removes the accepted conflict.
        assert player.put(f"{events_url}/{first['id']}/response", json={"response": "declined"}).status_code == 200
        overlap = _event_payload("2026-03-11T19:00:00Z", "2026-03-11T21:00:00Z", [ids["player_id"]])
        assert owner.post(events_url, json=overlap).status_code == 201

        # Accept again, then delete event after response: retained as cancelled.
        player.put(f"{events_url}/{first['id']}/response", json={"response": "accepted"})
        assert owner.delete(f"{events_url}/{first['id']}").status_code == 204
        cancelled = owner.get(f"{events_url}/{first['id']}")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"
        # Cancelled events do not block and cannot be answered.
        assert owner.post(events_url, json=overlap).status_code == 201
        assert player.put(f"{events_url}/{first['id']}/response", json={"response": "accepted"}).status_code == 409

        # Deleting an event without attendee responses removes it entirely.
        fresh = owner.post(
            events_url,
            json=_event_payload("2026-03-12T18:00:00Z", "2026-03-12T19:00:00Z", [ids["player_id"]]),
        ).json()
        assert owner.delete(f"{events_url}/{fresh['id']}").status_code == 204
        assert owner.get(f"{events_url}/{fresh['id']}").status_code == 404

        # Unavailability conflicts; availability does not conflict by itself.
        availability_url = f"/organizations/{org_id}/availability"
        available = player.post(
            availability_url,
            json={
                "starts_at": "2026-03-13T18:00:00Z",
                "ends_at": "2026-03-13T20:00:00Z",
                "timezone": "UTC",
                "kind": "available",
            },
        )
        assert available.status_code == 201, available.text
        target = _event_payload("2026-03-13T18:30:00Z", "2026-03-13T19:30:00Z", [ids["player_id"]])
        assert owner.post(events_url, json=target).status_code == 201

        unavailable = player.post(
            availability_url,
            json={
                "starts_at": "2026-03-13T18:00:00Z",
                "ends_at": "2026-03-13T20:00:00Z",
                "timezone": "UTC",
                "kind": "unavailable",
                "note": "Dentist",
            },
        )
        assert unavailable.status_code == 201
        blocked = owner.post(events_url, json=target)
        assert blocked.status_code == 409
        conflict_summary = blocked.json()["detail"]["conflicts"][0]
        assert conflict_summary["type"] == "unavailable"
        assert conflict_summary["availability_id"] == unavailable.json()["id"]
        assert conflict_summary["note"] == "Dentist"
        # Confirming saves even with unavailability and still returns warning.
        confirmed = owner.post(f"{events_url}?confirm_conflicts=true", json=target)
        assert confirmed.status_code == 201
        assert confirmed.json()["conflicts"][0]["type"] == "unavailable"

        # Availability list filters by date/member; cross-org membership filter 404.
        listed = other.get(availability_url, params={"membership_id": ids["player_id"]})
        assert listed.status_code == 200
        assert len(listed.json()) == 2
        assert owner.get(availability_url, params={"membership_id": "missing"}).status_code == 404
        org_b = h.create_org("owner@example.com", "Org B")
        assert owner.get(
            f"/organizations/{org_b['id']}/availability", params={"membership_id": ids["player_id"]}
        ).status_code == 404


def test_event_response_and_availability_delete_permissions() -> None:
    with ApiHarness() as h:
        ids = _setup_org(h)
        org_id = ids["org_id"]
        owner = h.client("owner@example.com")
        manager = h.client("manager@example.com")
        coach = h.client("coach@example.com")
        player = h.client("player@example.com")
        other = h.client("other@example.com")
        events_url = f"/organizations/{org_id}/events"
        availability_url = f"/organizations/{org_id}/availability"

        event = owner.post(
            events_url,
            json=_event_payload("2026-03-14T18:00:00Z", "2026-03-14T19:00:00Z", [ids["player_id"]]),
        ).json()
        # A non-participant member cannot respond to another member's invitation.
        assert other.put(f"{events_url}/{event['id']}/response", json={"response": "accepted"}).status_code == 403
        # Participant can respond for themselves only.
        assert player.put(
            f"{events_url}/{event['id']}/response", json={"response": "accepted"}
        ).status_code == 200
        assert owner.get(f"{events_url}/{event['id']}").json()["participants"][0]["membership_id"] == ids["player_id"]

        created = player.post(
            availability_url,
            json={
                "starts_at": "2026-03-15T18:00:00Z",
                "ends_at": "2026-03-15T19:00:00Z",
                "timezone": "UTC",
                "kind": "unavailable",
            },
        ).json()
        # Another member cannot delete it.
        assert other.delete(f"{availability_url}/{created['id']}").status_code == 403
        # Coach cannot remove another member's availability.
        assert coach.delete(f"{availability_url}/{created['id']}").status_code == 403
        # Manager must supply a documented reason.
        assert manager.delete(f"{availability_url}/{created['id']}").status_code == 422
        assert manager.delete(f"{availability_url}/{created['id']}?reason=Rescheduling").status_code == 204
        # Owner can delete own entry without a reason.
        own = owner.post(
            availability_url,
            json={
                "starts_at": "2026-03-15T20:00:00Z",
                "ends_at": "2026-03-15T21:00:00Z",
                "timezone": "UTC",
                "kind": "unavailable",
            },
        ).json()
        assert owner.delete(f"{availability_url}/{own['id']}").status_code == 204


def test_timezone_dst_boundary_utc_persistence_and_display() -> None:
    with ApiHarness() as h:
        ids = _setup_org(h)
        org_id = ids["org_id"]
        owner = h.client("owner@example.com")
        events_url = f"/organizations/{org_id}/events"

        # Spring-forward in America/New_York is 2026-03-08 02:00 EST -> 03:00 EDT (07:00 UTC).
        created = owner.post(
            events_url,
            json=_event_payload(
                "2026-03-08T01:30:00-05:00",
                "2026-03-08T04:00:00-04:00",
                [],
                timezone="America/New_York",
            ),
        )
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["starts_at_utc"] == "2026-03-08T06:30:00Z"
        assert body["ends_at_utc"] == "2026-03-08T08:00:00Z"
        assert body["timezone"] == "America/New_York"

        # Persisted value is UTC-aware in the database.
        with h.Session() as db:
            stored = db.scalar(select(OrganizationEvent).where(OrganizationEvent.id == body["id"]))
            assert stored is not None
            assert stored.starts_at_utc.tzinfo is not None
            assert stored.starts_at_utc == datetime(2026, 3, 8, 6, 30, tzinfo=timezone.utc)
            assert stored.ends_at_utc == datetime(2026, 3, 8, 8, 0, tzinfo=timezone.utc)

        # Display values carry the correct offset on both sides of the DST transition.
        start_local = datetime.fromisoformat(format_in_timezone(datetime(2026, 3, 8, 6, 30, tzinfo=timezone.utc), "America/New_York"))
        end_local = datetime.fromisoformat(format_in_timezone(datetime(2026, 3, 8, 8, 0, tzinfo=timezone.utc), "America/New_York"))
        assert start_local.hour == 1 and start_local.minute == 30
        assert start_local.utcoffset().total_seconds() == -5 * 3600
        assert end_local.hour == 4
        assert end_local.utcoffset().total_seconds() == -4 * 3600
        # Fall-back boundary: 2026-11-01 06:00 UTC is 01:00 EST (after fall back at 06:00 UTC).
        fall_local = datetime.fromisoformat(format_in_timezone(datetime(2026, 11, 1, 6, 0, tzinfo=timezone.utc), "America/New_York"))
        assert fall_local.hour == 1
        assert fall_local.utcoffset().total_seconds() == -5 * 3600
        fall_before = datetime.fromisoformat(format_in_timezone(datetime(2026, 11, 1, 5, 30, tzinfo=timezone.utc), "America/New_York"))
        assert fall_before.utcoffset().total_seconds() == -4 * 3600

        # Offset-bearing input is normalized to UTC when stored.
        offset_event = owner.post(
            events_url,
            json=_event_payload(
                "2026-06-01T12:00:00+02:00",
                "2026-06-01T13:00:00+02:00",
                [],
                timezone="Europe/Berlin",
            ),
        )
        assert offset_event.status_code == 201
        assert offset_event.json()["starts_at_utc"] == "2026-06-01T10:00:00Z"

        # Availability stores UTC aware as well.
        avail = h.client("player@example.com").post(
            f"/organizations/{org_id}/availability",
            json={
                "starts_at": "2026-03-08T01:30:00-05:00",
                "ends_at": "2026-03-08T04:00:00-04:00",
                "timezone": "America/New_York",
                "kind": "unavailable",
            },
        )
        assert avail.status_code == 201
        assert avail.json()["starts_at_utc"] == "2026-03-08T06:30:00Z"
        with h.Session() as db:
            stored_avail = db.scalar(select(MemberAvailability).where(MemberAvailability.id == avail.json()["id"]))
            assert stored_avail is not None and stored_avail.starts_at_utc.tzinfo is not None


def test_event_list_pagination_and_filters() -> None:
    with ApiHarness() as h:
        ids = _setup_org(h)
        org_id = ids["org_id"]
        owner = h.client("owner@example.com")
        events_url = f"/organizations/{org_id}/events"
        for index, (game, event_type) in enumerate(
            [("valorant", "scrim"), ("league", "practice"), ("valorant", "practice")]
        ):
            response = owner.post(
                events_url,
                json=_event_payload(
                    f"2026-04-0{index + 1}T18:00:00Z",
                    f"2026-04-0{index + 1}T19:00:00Z",
                    [ids["player_id"]],
                    title=f"Event {index}",
                    game=game,
                    event_type=event_type,
                ),
            )
            assert response.status_code == 201, response.text

        page = owner.get(
            events_url,
            params={"start": "2026-04-01T00:00:00Z", "end": "2026-04-10T00:00:00Z", "page": 1, "page_size": 2},
        )
        assert page.status_code == 200
        assert page.json()["total"] == 3
        assert len(page.json()["items"]) == 2
        page2 = owner.get(
            events_url,
            params={"start": "2026-04-01T00:00:00Z", "end": "2026-04-10T00:00:00Z", "page": 2, "page_size": 2},
        )
        assert len(page2.json()["items"]) == 1

        filtered = owner.get(
            events_url,
            params={
                "start": "2026-04-01T00:00:00Z",
                "end": "2026-04-10T00:00:00Z",
                "game": "valorant",
                "event_type": "practice",
            },
        )
        assert filtered.json()["total"] == 1
        assert filtered.json()["items"][0]["title"] == "Event 2"

        # Invalid/unbounded ranges rejected.
        assert owner.get(events_url, params={"start": "2026-04-01T00:00:00", "end": "2026-04-02T00:00:00Z"}).status_code == 422
        assert owner.get(events_url, params={"start": "2026-04-03T00:00:00Z", "end": "2026-04-02T00:00:00Z"}).status_code == 422
        assert owner.get(events_url, params={"start": "2026-01-01T00:00:00Z", "end": "2028-01-01T00:00:00Z"}).status_code == 422
        assert validate_iana_timezone("UTC") == "UTC"
