from datetime import datetime, timedelta, timezone
from hashlib import sha256

from sqlalchemy import select

from app.models import (
    GameAccount,
    Match,
    Organization,
    OrganizationInvitation,
    OrganizationMemberGameAccount,
    OrganizationMembership,
    User,
)
from tests.org_test_utils import ApiHarness


def _member_by_email(harness: ApiHarness, org_id: str, actor_email: str, target_email: str) -> dict:
    response = harness.client(actor_email).get(f"/organizations/{org_id}/members")
    assert response.status_code == 200, response.text
    target_id = harness.user_id(target_email)
    for member in response.json():
        if member["user_id"] == target_id:
            return member
    raise AssertionError(f"Member {target_email} not found")


def test_create_organization_creates_one_owner_membership_atomically() -> None:
    with ApiHarness() as h:
        owner, owner_user = h.register("owner@example.com")
        created = owner.post("/organizations", json={"name": "  Alpha   Esports  "})
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["name"] == "Alpha Esports"
        assert body["slug"] == "alpha-esports"
        assert body["role"] == "owner"
        assert body["created_by_user_id"] == owner_user["id"]

        with h.Session() as db:
            memberships = db.scalars(
                select(OrganizationMembership).where(OrganizationMembership.organization_id == body["id"])
            ).all()
            assert len(memberships) == 1
            assert memberships[0].user_id == owner_user["id"]
            assert memberships[0].role == "owner"
            assert memberships[0].status == "active"
            assert memberships[0].id == body["membership_id"]

        duplicate = owner.post("/organizations", json={"name": "Another", "slug": "alpha-esports"})
        assert duplicate.status_code == 409


def test_list_only_own_organizations_and_private_detail() -> None:
    with ApiHarness() as h:
        h.register("alice@example.com")
        h.register("bob@example.com")
        alpha = h.create_org("alice@example.com", "Alice Org")
        h.create_org("bob@example.com", "Bob Org")

        listed = h.client("alice@example.com").get("/organizations")
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()] == [alpha["id"]]

        detail = h.client("alice@example.com").get(f"/organizations/{alpha['id']}")
        assert detail.status_code == 200
        assert detail.json()["slug"] == "alice-org"

        for method, path, body in [
            ("get", f"/organizations/{alpha['id']}", None),
            ("patch", f"/organizations/{alpha['id']}", {"name": "Hacked"}),
            ("delete", f"/organizations/{alpha['id']}?confirm=true", None),
            ("get", f"/organizations/{alpha['id']}/members", None),
            ("post", f"/organizations/{alpha['id']}/invitations", {"email": "x@example.com", "role": "player"}),
            ("get", f"/organizations/{alpha['id']}/invitations", None),
            ("post", f"/organizations/{alpha['id']}/transfer-ownership", {"new_owner_membership_id": alpha["membership_id"]}),
        ]:
            response = getattr(h.client("bob@example.com"), method)(path, json=body) if body is not None else getattr(h.client("bob@example.com"), method)(path)
            assert response.status_code == 404, (method, path, response.status_code, response.text)


def test_cross_organization_ids_are_hidden() -> None:
    with ApiHarness() as h:
        h.register("owner@example.com")
        h.register("outsider@example.com")
        org_a = h.create_org("owner@example.com", "Org A")
        org_b = h.create_org("owner@example.com", "Org B")
        h.invite_and_accept("owner@example.com", "outsider@example.com", "manager", org_id=org_b["id"])

        outsider = h.client("outsider@example.com")
        members_b = outsider.get(f"/organizations/{org_b['id']}/members").json()
        owner_membership_b = next(m["id"] for m in members_b if m["role"] == "owner")
        # Manager in B is an active member but lacks owner-level role.
        assert outsider.patch(
            f"/organizations/{org_b['id']}/members/{owner_membership_b}", json={"role": "player"}
        ).status_code == 403
        assert outsider.delete(f"/organizations/{org_b['id']}/members/{owner_membership_b}").status_code == 403

        # Organization A IDs used through organization B path must look missing.
        members_a = h.client("owner@example.com").get(f"/organizations/{org_a['id']}/members").json()
        owner_membership_a = members_a[0]["id"]
        assert outsider.patch(
            f"/organizations/{org_b['id']}/members/{owner_membership_a}",
            json={"role": "coach"},
        ).status_code == 404
        assert outsider.delete(f"/organizations/{org_b['id']}/members/{owner_membership_a}").status_code == 404
        assert outsider.put(
            f"/organizations/{org_b['id']}/members/{owner_membership_a}/game-accounts",
            json={"game_account_ids": []},
        ).status_code == 404


def test_permission_matrix_forbidden_actions() -> None:
    with ApiHarness() as h:
        h.register("owner@example.com")
        org = h.create_org("owner@example.com")
        org_id = org["id"]
        h.invite_and_accept("owner@example.com", "manager@example.com", "manager", org_id=org_id)
        h.invite_and_accept("owner@example.com", "coach@example.com", "coach", org_id=org_id)
        h.invite_and_accept("owner@example.com", "player@example.com", "player", org_id=org_id)

        manager = h.client("manager@example.com")
        coach = h.client("coach@example.com")
        player = h.client("player@example.com")

        # Everyone active can view organization and roster.
        for client in (manager, coach, player):
            assert client.get(f"/organizations/{org_id}").status_code == 200
            assert client.get(f"/organizations/{org_id}/members").status_code == 200

        # Patch allowed for manager, forbidden for coach/player.
        assert manager.patch(f"/organizations/{org_id}", json={"name": "Renamed"}).status_code == 200
        assert coach.patch(f"/organizations/{org_id}", json={"name": "No"}).status_code == 403
        assert player.patch(f"/organizations/{org_id}", json={"name": "No"}).status_code == 403

        # Only owner can delete/transfer; manager gets 403.
        assert manager.delete(f"/organizations/{org_id}?confirm=true").status_code == 403
        assert coach.delete(f"/organizations/{org_id}?confirm=true").status_code == 403
        assert player.delete(f"/organizations/{org_id}?confirm=true").status_code == 403
        assert manager.post(
            f"/organizations/{org_id}/transfer-ownership",
            json={"new_owner_membership_id": org["membership_id"]},
        ).status_code == 403

        # Invitation management owner/manager only.
        invite_body = {"email": "new@example.com", "role": "player"}
        assert coach.post(f"/organizations/{org_id}/invitations", json=invite_body).status_code == 403
        assert player.post(f"/organizations/{org_id}/invitations", json=invite_body).status_code == 403
        assert coach.get(f"/organizations/{org_id}/invitations").status_code == 403
        assert player.get(f"/organizations/{org_id}/invitations").status_code == 403
        invitation = manager.post(f"/organizations/{org_id}/invitations", json=invite_body)
        assert invitation.status_code == 201
        invitation_id = invitation.json()["id"]
        assert coach.delete(f"/organizations/{org_id}/invitations/{invitation_id}").status_code == 403
        assert player.delete(f"/organizations/{org_id}/invitations/{invitation_id}").status_code == 403
        assert manager.delete(f"/organizations/{org_id}/invitations/{invitation_id}").status_code == 204

        # Member management owner/manager only; managers cannot touch owners or promote to owner.
        coach_member = _member_by_email(h, org_id, "owner@example.com", "coach@example.com")
        player_member = _member_by_email(h, org_id, "owner@example.com", "player@example.com")
        assert coach.patch(f"/organizations/{org_id}/members/{player_member['id']}", json={"role": "coach"}).status_code == 403
        assert player.patch(f"/organizations/{org_id}/members/{player_member['id']}", json={"role": "coach"}).status_code == 403
        assert coach.delete(f"/organizations/{org_id}/members/{player_member['id']}").status_code == 403
        assert player.delete(f"/organizations/{org_id}/members/{player_member['id']}").status_code == 403
        owner_membership = _member_by_email(h, org_id, "owner@example.com", "owner@example.com")
        assert manager.patch(
            f"/organizations/{org_id}/members/{owner_membership['id']}", json={"role": "player"}
        ).status_code == 403
        assert manager.delete(f"/organizations/{org_id}/members/{owner_membership['id']}").status_code == 403
        assert manager.patch(
            f"/organizations/{org_id}/members/{player_member['id']}", json={"role": "owner"}
        ).status_code == 403
        assert manager.patch(
            f"/organizations/{org_id}/members/{coach_member['id']}", json={"role": "player"}
        ).status_code == 200


def test_game_account_linking_ownership_and_permissions() -> None:
    with ApiHarness() as h:
        h.register("owner@example.com")
        h.register("player@example.com")
        h.register("other@example.com")
        org = h.create_org("owner@example.com")
        org_id = org["id"]
        h.invite_and_accept("owner@example.com", "player@example.com", "player", org_id=org_id)
        h.invite_and_accept("owner@example.com", "other@example.com", "player", org_id=org_id)

        player = h.client("player@example.com")
        other = h.client("other@example.com")
        owner = h.client("owner@example.com")

        player_account = player.post(
            "/accounts", json={"game": "valorant", "riot_id": "Player#ONE", "region": "eu"}
        ).json()
        player_league = player.post(
            "/accounts", json={"game": "league", "riot_id": "Player#LOL", "region": "euw"}
        ).json()
        other_account = other.post(
            "/accounts", json={"game": "valorant", "riot_id": "Other#TWO", "region": "eu"}
        ).json()

        player_member = _member_by_email(h, org_id, "owner@example.com", "player@example.com")
        other_member = _member_by_email(h, org_id, "owner@example.com", "other@example.com")

        # Player can assign own linked account.
        linked = player.put(
            f"/organizations/{org_id}/members/{player_member['id']}/game-accounts",
            json={"game_account_ids": [player_account["id"], player_league["id"], player_account["id"]]},
        )
        assert linked.status_code == 200, linked.text
        assert {a["riot_id"] for a in linked.json()["game_accounts"]} == {"Player#ONE", "Player#LOL"}

        # Player cannot assign another member's roster account.
        assert player.put(
            f"/organizations/{org_id}/members/{other_member['id']}/game-accounts",
            json={"game_account_ids": []},
        ).status_code == 403

        # Another user's GameAccount cannot be linked, even by owner.
        forbidden_link = owner.put(
            f"/organizations/{org_id}/members/{player_member['id']}/game-accounts",
            json={"game_account_ids": [other_account["id"]]},
        )
        assert forbidden_link.status_code == 403
        assert "belong" in forbidden_link.json()["detail"].lower()

        # Owner replaces associations and can remove all.
        replaced = owner.put(
            f"/organizations/{org_id}/members/{player_member['id']}/game-accounts",
            json={"game_account_ids": [player_account["id"]]},
        )
        assert replaced.status_code == 200
        assert [a["id"] for a in replaced.json()["game_accounts"]] == [player_account["id"]]
        cleared = owner.put(
            f"/organizations/{org_id}/members/{player_member['id']}/game-accounts",
            json={"game_account_ids": []},
        )
        assert cleared.status_code == 200
        assert cleared.json()["game_accounts"] == []

        # Owner can assign their own linked account too; coach cannot.
        owner_account = owner.post(
            "/accounts", json={"game": "valorant", "riot_id": "Owner#ONE", "region": "eu"}
        ).json()
        owner_member = _member_by_email(h, org_id, "owner@example.com", "owner@example.com")
        assert owner.put(
            f"/organizations/{org_id}/members/{owner_member['id']}/game-accounts",
            json={"game_account_ids": [owner_account["id"]]},
        ).status_code == 200
        h.invite_and_accept("owner@example.com", "coach@example.com", "coach", org_id=org_id)
        coach = h.client("coach@example.com")
        coach_account = coach.post(
            "/accounts", json={"game": "valorant", "riot_id": "Coach#ONE", "region": "eu"}
        ).json()
        coach_member = _member_by_email(h, org_id, "owner@example.com", "coach@example.com")
        assert coach.put(
            f"/organizations/{org_id}/members/{coach_member['id']}/game-accounts",
            json={"game_account_ids": [coach_account["id"]]},
        ).status_code == 403

        # Cross-organization member ID cannot be used.
        org_b = h.create_org("owner@example.com", "Org B")
        assert owner.put(
            f"/organizations/{org_b['id']}/members/{player_member['id']}/game-accounts",
            json={"game_account_ids": [player_account["id"]]},
        ).status_code == 404


def test_invitation_security_flow() -> None:
    with ApiHarness() as h:
        h.register("owner@example.com")
        h.register("invitee@example.com")
        h.register("wrong@example.com")
        org = h.create_org("owner@example.com")
        org_id = org["id"]

        # Owner role is not invitable.
        assert h.client("owner@example.com").post(
            f"/organizations/{org_id}/invitations", json={"email": "x@example.com", "role": "owner"}
        ).status_code == 422

        created = h.client("owner@example.com").post(
            f"/organizations/{org_id}/invitations",
            json={"email": "  Invitee@Example.COM ", "role": "coach"},
        )
        assert created.status_code == 201, created.text
        invitation = created.json()
        assert invitation["email"] == "invitee@example.com"
        assert invitation["accept_url"].startswith("http://localhost:3000/invitations/accept?token=")
        raw_token = invitation["accept_url"].split("token=", 1)[1]

        with h.Session() as db:
            stored = db.scalar(select(OrganizationInvitation).where(OrganizationInvitation.id == invitation["id"]))
            assert stored is not None
            assert stored.token_hash == sha256(raw_token.encode("utf-8")).hexdigest()
            assert stored.token_hash != raw_token
            assert len(raw_token) >= 32
            assert stored.expires_at - datetime.now(timezone.utc) <= timedelta(days=7)
            assert stored.expires_at > datetime.now(timezone.utc) + timedelta(days=6)

        # One outstanding invitation per org/email.
        duplicate = h.client("owner@example.com").post(
            f"/organizations/{org_id}/invitations",
            json={"email": "invitee@example.com", "role": "player"},
        )
        assert duplicate.status_code == 409

        listed = h.client("owner@example.com").get(f"/organizations/{org_id}/invitations")
        assert listed.status_code == 200
        assert len(listed.json()) == 1
        assert listed.json()[0]["accept_url"] is None

        # Email mismatch cannot accept.
        mismatch = h.client("wrong@example.com").post(f"/organization-invitations/{raw_token}/accept")
        assert mismatch.status_code == 403

        accepted = h.client("invitee@example.com").post(f"/organization-invitations/{raw_token}/accept")
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["membership"]["role"] == "coach"
        assert accepted.json()["already_accepted"] is False

        # Reuse by same user returns existing membership without duplicate.
        reused = h.client("invitee@example.com").post(f"/organization-invitations/{raw_token}/accept")
        assert reused.status_code == 200
        assert reused.json()["already_accepted"] is True
        with h.Session() as db:
            memberships = db.scalars(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == org_id,
                    OrganizationMembership.user_id == h.user_id("invitee@example.com"),
                )
            ).all()
            assert len(memberships) == 1

    # Invalid, revoked, expired, and resend behavior.
    with ApiHarness() as h:
        h.register("owner@example.com")
        h.register("a@example.com")
        h.register("b@example.com")
        org = h.create_org("owner@example.com")
        org_id = org["id"]
        owner = h.client("owner@example.com")

        assert h.client("a@example.com").post("/organization-invitations/not-a-real-token/accept").status_code == 404

        revoked_inv = owner.post(
            f"/organizations/{org_id}/invitations", json={"email": "a@example.com", "role": "player"}
        ).json()
        revoked_token = revoked_inv["accept_url"].split("token=", 1)[1]
        assert owner.delete(f"/organizations/{org_id}/invitations/{revoked_inv['id']}").status_code == 204
        assert h.client("a@example.com").post(f"/organization-invitations/{revoked_token}/accept").status_code == 410

        # Resend revokes the old token and issues a new one.
        inv = owner.post(
            f"/organizations/{org_id}/invitations", json={"email": "b@example.com", "role": "player"}
        ).json()
        old_token = inv["accept_url"].split("token=", 1)[1]
        resent = owner.post(f"/organizations/{org_id}/invitations/{inv['id']}/resend")
        assert resent.status_code == 200, resent.text
        new_inv = resent.json()
        assert new_inv["id"] != inv["id"]
        new_token = new_inv["accept_url"].split("token=", 1)[1]
        assert new_token != old_token
        assert h.client("b@example.com").post(f"/organization-invitations/{old_token}/accept").status_code == 410
        assert h.client("b@example.com").post(f"/organization-invitations/{new_token}/accept").status_code == 200

        # Expired invitations cannot be accepted.
        exp_inv = owner.post(
            f"/organizations/{org_id}/invitations", json={"email": "expired@example.com", "role": "player"}
        ).json()
        exp_token = exp_inv["accept_url"].split("token=", 1)[1]
        h.register("expired@example.com")
        with h.Session() as db:
            stored = db.scalar(select(OrganizationInvitation).where(OrganizationInvitation.id == exp_inv["id"]))
            stored.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()
        assert h.client("expired@example.com").post(f"/organization-invitations/{exp_token}/accept").status_code == 410


def test_invitation_db_uniqueness_guards_membership() -> None:
    with ApiHarness() as h:
        h.register("owner@example.com")
        h.register("member@example.com")
        org = h.create_org("owner@example.com")
        org_id = org["id"]

        with h.Session() as db:
            db.add(
                OrganizationMembership(
                    organization_id=org_id,
                    user_id=h.user_id("member@example.com"),
                    role="player",
                    status="active",
                )
            )
            db.commit()
            db.add(
                OrganizationMembership(
                    organization_id=org_id,
                    user_id=h.user_id("member@example.com"),
                    role="coach",
                    status="active",
                )
            )
            try:
                db.commit()
            except Exception:
                db.rollback()
            else:
                raise AssertionError("Database must reject duplicate organization memberships")
        assert h.client("member@example.com").get(f"/organizations/{org_id}").status_code == 200


def test_last_owner_protection_and_ownership_transfer() -> None:
    with ApiHarness() as h:
        h.register("owner@example.com")
        org = h.create_org("owner@example.com")
        org_id = org["id"]
        h.invite_and_accept("owner@example.com", "manager@example.com", "manager", org_id=org_id)

        owner = h.client("owner@example.com")
        manager = h.client("manager@example.com")
        owner_member = _member_by_email(h, org_id, "owner@example.com", "owner@example.com")
        manager_member = _member_by_email(h, org_id, "owner@example.com", "manager@example.com")

        assert owner.patch(
            f"/organizations/{org_id}/members/{owner_member['id']}", json={"role": "manager"}
        ).status_code == 409
        assert owner.patch(
            f"/organizations/{org_id}/members/{owner_member['id']}", json={"status": "removed"}
        ).status_code == 409
        assert owner.delete(f"/organizations/{org_id}/members/{owner_member['id']}").status_code == 409
        assert manager.delete(f"/organizations/{org_id}/members/{owner_member['id']}").status_code == 403

        # Transfer requires owner and another active member.
        assert manager.post(
            f"/organizations/{org_id}/transfer-ownership",
            json={"new_owner_membership_id": manager_member["id"]},
        ).status_code == 403
        transferred = owner.post(
            f"/organizations/{org_id}/transfer-ownership",
            json={"new_owner_membership_id": manager_member["id"]},
        )
        assert transferred.status_code == 200, transferred.text
        assert transferred.json()["role"] == "owner"
        with h.Session() as db:
            active_owners = db.scalars(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == org_id,
                    OrganizationMembership.role == "owner",
                    OrganizationMembership.status == "active",
                )
            ).all()
            assert len(active_owners) == 1
            assert active_owners[0].user_id == h.user_id("manager@example.com")
            former_owner = db.scalar(
                select(OrganizationMembership).where(
                    OrganizationMembership.organization_id == org_id,
                    OrganizationMembership.user_id == h.user_id("owner@example.com"),
                )
            )
            assert former_owner is not None and former_owner.role == "manager"

        # New owner can now delete; former owner cannot.
        assert owner.delete(f"/organizations/{org_id}?confirm=true").status_code == 403
        assert owner.post(
            f"/organizations/{org_id}/transfer-ownership",
            json={"new_owner_membership_id": owner_member["id"]},
        ).status_code == 403
        assert manager.delete(f"/organizations/{org_id}").status_code == 400
        assert manager.delete(f"/organizations/{org_id}?confirm=true").status_code == 204


def test_delete_organization_cascades_private_data_only() -> None:
    with ApiHarness() as h:
        h.register("owner@example.com")
        h.register("member@example.com")
        org = h.create_org("owner@example.com")
        org_id = org["id"]
        h.invite_and_accept("owner@example.com", "member@example.com", "player", org_id=org_id)
        owner = h.client("owner@example.com")
        member = h.client("member@example.com")

        account = member.post(
            "/accounts", json={"game": "valorant", "riot_id": "Member#ONE", "region": "eu"}
        ).json()
        member_membership = _member_by_email(h, org_id, "owner@example.com", "member@example.com")
        assert owner.put(
            f"/organizations/{org_id}/members/{member_membership['id']}/game-accounts",
            json={"game_account_ids": [account["id"]]},
        ).status_code == 200
        pending_invite = owner.post(
            f"/organizations/{org_id}/invitations", json={"email": "pending@example.com", "role": "player"}
        ).json()
        with h.Session() as db:
            match = Match(
                game="valorant",
                provider_id="shared-org-match",
                queue="competitive",
                played_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                source="henrik",
            )
            db.add(match)
            db.commit()

        deleted = owner.delete(f"/organizations/{org_id}?confirm=true")
        assert deleted.status_code == 204
        assert owner.get(f"/organizations/{org_id}").status_code == 404

        with h.Session() as db:
            assert db.get(Organization, org_id) is None
            assert db.scalar(select(OrganizationMembership).where(OrganizationMembership.organization_id == org_id)) is None
            assert db.scalar(select(OrganizationInvitation).where(OrganizationInvitation.organization_id == org_id)) is None
            assert db.scalar(select(OrganizationMemberGameAccount)) is None
            assert db.get(User, h.user_id("owner@example.com")) is not None
            assert db.get(User, h.user_id("member@example.com")) is not None
            assert db.get(GameAccount, account["id"]) is not None
            assert db.scalar(select(Match).where(Match.provider_id == "shared-org-match")) is not None
        assert pending_invite["status"] == "pending"
