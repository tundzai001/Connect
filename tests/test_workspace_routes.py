"""Exercise workspace APIs' membership, invitation, placement and pairing paths."""

from datetime import timedelta
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aitogy.click"))

from fastapi import HTTPException

from backend.control_plane.entities import Device, DeviceGroup, Invitation, Network, NetworkMember, PairingToken, User, utc_now
from backend.control_plane.schemas import (
    GroupRequest,
    InvitationRequest,
    MemberRoleRequest,
    MemberSudoRequest,
    MoveDeviceRequest,
    NetworkRequest,
    PairingTokenRequest,
    PairingVerifyRequest,
    ProjectUserRequest,
    RegisterDeviceRequest,
    TransferOwnershipRequest,
)
from backend.control_plane.security import hash_token
from backend.control_plane.workspace_routes import (
    _email,
    _name,
    _network_role,
    _require_device_move_permission,
    _username,
    build_workspace_router,
)


class SessionContext:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *_args):
        return False


def rows(items):
    return SimpleNamespace(all=lambda: items)


class WorkspaceRouteTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.owner = SimpleNamespace(id="owner", username="owner", role="owner", email="owner@example.com")
        self.network = Network(id="net-1", name="Field network", owner_id="owner")
        self.group = DeviceGroup(id="group-1", network_id="net-1", name="North")
        self.device = Device(
            id="rover-1", name="Rover", platform="esp32", group_id=None,
            provisioned=True, mqtt_connected=True, websocket_connected=False,
            transport="mqtt", inventory={"board": "esp32"}, tags={"site": "north"},
        )
        self.session = MagicMock()
        self.session.get = AsyncMock()
        self.session.scalar = AsyncMock()
        self.session.scalars = AsyncMock()
        self.session.commit = AsyncMock()
        self.session.flush = AsyncMock()
        self.session.add = MagicMock()
        self.session.add_all = MagicMock()
        self.session.delete = AsyncMock()
        self.session.execute = AsyncMock()
        self.database = SimpleNamespace(sessions=lambda: SessionContext(self.session))
        self.audit = MagicMock()
        self.revoke = AsyncMock()
        self.credentials = MagicMock(return_value={"device_token": "registered-token", "command_signing_key": "signed-key"})
        self.endpoints = self.make_endpoints(auth_enabled=False)

    def make_endpoints(self, auth_enabled):
        router = build_workspace_router(
            self.database,
            current_user=lambda: self.owner,
            add_audit=self.audit,
            auth_enabled=auth_enabled,
            revoke_device_sessions=self.revoke,
            issue_device_credentials=self.credentials,
        )
        return {route.name: route.endpoint for route in router.routes if hasattr(route, "endpoint")}

    async def test_network_group_listing_and_device_placement(self):
        created = await self.endpoints["create_network"](NetworkRequest(name="  Survey  "), self.owner)
        self.assertEqual(created["network"]["name"], "Survey")
        self.assertEqual(created["network"]["group_count"], 0)
        self.session.add.assert_called_once()
        self.assertIsInstance(self.session.add.call_args.args[0], Network)
        self.session.commit.assert_awaited_once()

        self.session.scalars.side_effect = [rows([self.network]), rows([self.group]), rows([self.device])]
        self.session.scalar.side_effect = [2, 1]
        listed = await self.endpoints["list_networks"](self.owner)
        self.assertEqual(listed["networks"][0]["group_count"], 2)
        self.session.scalars.side_effect = [rows([self.group])]
        self.session.get.side_effect = [self.network]
        details = await self.endpoints["get_network"]("net-1", self.owner)
        self.assertEqual(details["groups"], [{"id": "group-1", "name": "North"}])

        self.session.get.side_effect = [self.network]
        made_group = await self.endpoints["create_group"]("net-1", GroupRequest(name="South"), self.owner)
        self.assertEqual(made_group["group"]["name"], "South")
        self.session.get.side_effect = [self.network]
        renamed = await self.endpoints["update_network"]("net-1", NetworkRequest(name=" Renamed "), self.owner)
        self.assertEqual(renamed["network"]["name"], "Renamed")
        self.session.get.side_effect = [self.group, self.network]
        renamed_group = await self.endpoints["update_group"]("group-1", GroupRequest(name="South 2"), self.owner)
        self.assertEqual(renamed_group["group"]["name"], "South 2")
        self.session.get.side_effect = [self.network]
        self.device.group_id = "group-1"
        self.session.scalars.side_effect = [rows([self.group]), rows([self.device])]
        groups = await self.endpoints["list_groups"]("net-1", self.owner)
        self.assertEqual(groups["groups"][0]["device_count"], 1)

        self.device.group_id = None
        self.session.get.side_effect = [self.device, self.group, self.network]
        moved = await self.endpoints["move_device"]("rover-1", MoveDeviceRequest(group_id="group-1"), self.owner)
        self.assertEqual(moved["group_id"], "group-1")
        self.assertEqual(self.device.group_id, "group-1")

        self.session.get.side_effect = [self.device, self.group, self.network]
        unbound = await self.endpoints["unbind_device"]("rover-1", self.owner)
        self.assertTrue(unbound["unbound"])
        self.assertEqual((self.device.status, self.device.transport), ("unprovisioned", "mqtt"))
        self.assertEqual(self.device.inventory, {})
        self.revoke.assert_awaited_with("rover-1", "device unbound", revoke_agent=True)

    async def test_member_user_and_invitation_lifecycle(self):
        self.session.get.side_effect = [self.network]
        self.session.scalar.side_effect = [None, None]
        created = await self.endpoints["create_project_user"](
            "net-1",
            ProjectUserRequest(username="new.user", password="correct horse", display_name="New user"),
            self.owner,
        )
        self.assertTrue(created["created"])
        self.session.flush.assert_awaited_once()

        member = NetworkMember(network_id="net-1", user_id="member", role="admin", can_manage_mobile_bases=True)
        self.session.get.side_effect = [self.network]
        self.session.scalar.side_effect = [member]
        self.session.scalars.side_effect = [rows(["group-1"]), rows([self.device])]
        updated = await self.endpoints["update_member"](
            "net-1", "member", MemberRoleRequest(role="viewer", can_manage_mobile_bases=False), self.owner,
        )
        self.assertEqual(updated["role"], "viewer")
        self.assertFalse(member.can_manage_mobile_bases)
        self.revoke.assert_awaited_with("rover-1", "network membership permissions changed", revoke_agent=False)

        self.session.get.side_effect = [self.network]
        self.session.scalar.side_effect = [member]
        self.session.scalars.side_effect = [rows(["group-1"]), rows([self.device])]
        await self.endpoints["update_member_sudo"](
            "net-1", "member", MemberSudoRequest(allowed=False), self.owner,
        )
        self.assertFalse(member.sudo_allowed)

        self.session.get.side_effect = [self.network]
        self.session.scalar.side_effect = [None]
        invite = await self.endpoints["create_invitation"](
            "net-1", InvitationRequest(email="  Guest@Example.com ", role="viewer"), self.owner,
        )
        self.assertEqual(invite["invitation"]["email"], "guest@example.com")
        invitation = Invitation(
            id="invite-1", network_id="net-1", email="guest@example.com", role="viewer",
            status="pending", expires_at=utc_now() + timedelta(days=1),
        )
        self.session.get.side_effect = [self.network]
        self.session.scalars.side_effect = [rows([invitation])]
        listed = await self.endpoints["list_network_invitations"]("net-1", self.owner)
        self.assertEqual(listed["invitations"][0]["id"], "invite-1")

        self.session.get.side_effect = [self.network, invitation]
        cancelled = await self.endpoints["cancel_invitation"]("net-1", "invite-1", self.owner)
        self.assertTrue(cancelled["cancelled"])
        self.assertEqual(invitation.status, "cancelled")

        invited_user = SimpleNamespace(id="guest", email="guest@example.com")
        authenticated_endpoints = self.make_endpoints(auth_enabled=True)
        invitation.status = "pending"
        self.session.get.side_effect = [invitation]
        self.session.scalar.side_effect = [None]
        accepted = await authenticated_endpoints["accept_invitation"]("invite-1", invited_user)
        self.assertEqual(accepted["status"], "accepted")
        self.assertEqual(self.session.add.call_args.args[0].user_id, "guest")

        invitation.status = "pending"
        self.session.get.side_effect = [invitation]
        declined = await authenticated_endpoints["decline_invitation"]("invite-1", invited_user)
        self.assertEqual(declined["status"], "declined")

        expired = Invitation(
            id="expired", network_id="net-1", email=invited_user.email, role="member", status="pending",
            expires_at=utc_now() - timedelta(seconds=1),
        )
        self.session.get.side_effect = [expired]
        with self.assertRaises(HTTPException) as expired_error:
            await authenticated_endpoints["accept_invitation"]("expired", invited_user)
        self.assertEqual(expired_error.exception.status_code, 410)
        self.assertEqual(expired.status, "expired")
        self.assertEqual(await self.endpoints["list_my_invitations"](None), {"invitations": []})

    async def test_pairing_issue_verify_register_and_idempotent_retry(self):
        self.session.get.side_effect = [self.network, self.group]
        created = await self.endpoints["create_pairing_token"](
            PairingTokenRequest(network_id="net-1", group_id="group-1"), self.owner,
        )
        self.assertEqual(created["group_id"], "group-1")
        record = PairingToken(
            id="pair-1", token_hash=hash_token("a" * 24), network_id="net-1", group_id="group-1",
            created_by="owner", expires_at=utc_now() + timedelta(minutes=5),
        )
        self.session.scalar.side_effect = [record]
        verified = await self.endpoints["verify_pairing_token"](PairingVerifyRequest(token="a" * 24))
        self.assertTrue(verified["valid"])

        request = RegisterDeviceRequest(pairing_token="a" * 24, device_id="rover-1", name="Paired rover")
        self.session.scalar.side_effect = [record, None]
        self.session.get.side_effect = [self.device]
        registered = await self.endpoints["register_device"](request)
        self.assertEqual(registered["command_signing_key"], "signed-key")
        self.assertTrue(self.device.provisioned)
        self.assertEqual(self.device.name, "Paired rover")
        self.assertEqual(self.device.device_token_hash, hash_token("registered-token"))
        self.revoke.assert_awaited_with("rover-1", "device re-paired", revoke_agent=False)

        self.session.scalar.side_effect = [record]
        self.session.get.side_effect = [self.device]
        replay = await self.endpoints["register_device"](request)
        self.assertEqual(replay["status"], "registered")
        self.assertEqual(replay["device_token"], "registered-token")

    async def test_transfer_ownership_retains_previous_owner_as_admin(self):
        member = NetworkMember(network_id="net-1", user_id="new-owner", role="member")
        new_owner = SimpleNamespace(id="new-owner")
        previous_owner = NetworkMember(network_id="net-1", user_id="owner", role="member")
        self.session.get.side_effect = [self.network, new_owner]
        self.session.scalar.side_effect = [member, previous_owner]
        result = await self.endpoints["transfer_ownership"](
            "net-1", TransferOwnershipRequest(user_id="new-owner"), self.owner,
        )
        self.assertEqual(result["owner_id"], "new-owner")
        self.assertEqual(member.role, "admin")
        self.assertEqual(previous_owner.role, "admin")

    async def test_network_and_group_deletion_unprovision_attached_devices(self):
        self.device.group_id = "group-1"
        self.session.get.side_effect = [self.network]
        self.session.scalars.side_effect = [rows(["group-1"]), rows([self.device])]
        deleted_network = await self.endpoints["delete_network"]("net-1", self.owner)
        self.assertTrue(deleted_network["deleted"])
        self.assertIsNone(self.device.group_id)
        self.assertFalse(self.device.provisioned)
        self.assertEqual((self.device.status, self.device.transport), ("unprovisioned", "mqtt"))

        self.device.group_id = "group-1"
        self.device.provisioned = True
        self.session.get.side_effect = [self.group, self.network]
        self.session.scalars.side_effect = [rows([self.device])]
        deleted_group = await self.endpoints["delete_group"]("group-1", self.owner)
        self.assertTrue(deleted_group["deleted"])
        self.assertIsNone(self.device.group_id)
        self.assertFalse(self.device.provisioned)
        self.assertEqual(self.revoke.await_count, 2)

    async def test_member_listing_and_removal_include_revocation(self):
        guest = SimpleNamespace(id="guest", username="guest", email="guest@example.com", display_name="Guest")
        owner_user = SimpleNamespace(id="owner", username="owner", email="owner@example.com", display_name="Owner")
        members = [
            NetworkMember(network_id="net-1", user_id="owner", role="owner"),
            NetworkMember(network_id="net-1", user_id="guest", role="member", sudo_allowed=True),
        ]
        self.session.get.side_effect = [self.network]
        self.session.scalars.side_effect = [rows(members), rows([guest, owner_user])]
        listing = await self.endpoints["list_members"]("net-1", self.owner)
        self.assertEqual([item["user_id"] for item in listing["members"]], ["owner", "guest"])
        self.assertTrue(listing["members"][1]["sudo_allowed"])

        self.session.get.side_effect = [self.network]
        self.session.scalar.side_effect = [members[1]]
        self.session.scalars.side_effect = [rows(["group-1"]), rows([self.device])]
        removed = await self.endpoints["remove_member"]("net-1", "guest", self.owner)
        self.assertTrue(removed["removed"])
        self.session.delete.assert_awaited_once_with(members[1])
        self.revoke.assert_awaited_with("rover-1", "network membership revoked", revoke_agent=False)

    async def test_existing_project_user_membership_is_updated_and_user_invitations_listed(self):
        existing = SimpleNamespace(id="guest", username="guest", email="guest@example.com", display_name="Guest")
        membership = NetworkMember(network_id="net-1", user_id="guest", role="viewer")
        self.session.get.side_effect = [self.network]
        self.session.scalar.side_effect = [existing, membership]
        updated = await self.endpoints["create_project_user"](
            "net-1",
            ProjectUserRequest(
                username="GUEST", password="correct horse", display_name=" Updated ", role="member",
                can_manage_fixed_bases=False,
            ),
            self.owner,
        )
        self.assertFalse(updated["created"])
        self.assertEqual(membership.role, "member")
        self.assertFalse(membership.can_manage_fixed_bases)

        invitation = Invitation(
            id="invite-2", network_id="net-1", email=self.owner.email, role="member",
            status="pending", expires_at=utc_now() + timedelta(days=1),
        )
        authenticated = self.make_endpoints(auth_enabled=True)
        self.session.scalars.side_effect = [rows([invitation]), rows([self.network])]
        pending = await authenticated["list_my_invitations"](self.owner)
        self.assertEqual(pending["invitations"][0]["network_name"], self.network.name)

    async def test_registration_can_create_device_after_pairing_insert(self):
        record = PairingToken(
            id="pair-new", token_hash=hash_token("b" * 24), network_id="net-1", group_id="group-1",
            expires_at=utc_now() + timedelta(minutes=5),
        )
        self.device.group_id = "group-1"
        self.session.scalar.side_effect = [record, None]
        self.session.get.side_effect = [None, self.device]
        request = RegisterDeviceRequest(pairing_token="b" * 24, device_id="rover-1", name="New rover")
        result = await self.endpoints["register_device"](request)
        self.assertEqual(result["name"], "New rover")
        self.session.execute.assert_awaited_once()
        self.assertTrue(self.device.provisioned)

    async def test_pi_pairing_token_sets_role_and_rejects_a_different_device(self):
        self.device.platform = "linux"
        self.device.provisioned = False
        self.session.get.side_effect = [self.network, self.group, self.device]
        await self.endpoints["create_pairing_token"](PairingTokenRequest(
            network_id="net-1", group_id="group-1", device_type="environment_monitoring",
            device_id=self.device.id,
        ), self.owner)
        record = self.session.add.call_args.args[0]
        self.assertEqual(record.target_device_id, self.device.id)
        self.session.scalar.side_effect = [record, record, None]
        self.session.get.side_effect = [self.device]
        with self.assertRaises(HTTPException) as wrong_device:
            await self.endpoints["register_device"](RegisterDeviceRequest(
                pairing_token="x" * 24, device_id="other-pi",
            ))
        self.assertEqual(wrong_device.exception.status_code, 409)
        await self.endpoints["register_device"](RegisterDeviceRequest(
            pairing_token="x" * 24, device_id=self.device.id,
        ))
        self.assertEqual(self.device.device_type, "environment_monitoring")
        self.assertEqual(self.device.group_id, "group-1")

    async def test_pi_can_pair_directly_into_a_project_without_a_group(self):
        self.device.provisioned = False
        self.device.platform = "linux"
        self.session.get.side_effect = [self.network, self.device]
        await self.endpoints["create_pairing_token"](PairingTokenRequest(
            network_id=self.network.id, device_type="environment_monitoring",
        ), self.owner)
        record = self.session.add.call_args.args[0]
        self.assertIsNone(record.group_id)
        self.session.scalar.side_effect = [record, None]
        await self.endpoints["register_device"](RegisterDeviceRequest(
            pairing_token="x" * 24, device_id=self.device.id,
        ))
        self.assertEqual(self.device.network_id, self.network.id)
        self.assertIsNone(self.device.group_id)
        self.assertEqual(self.device.device_type, "environment_monitoring")

    async def test_base_pi_pairing_token_can_be_created_without_project(self):
        created = await self.endpoints["create_pairing_token"](
            PairingTokenRequest(device_type="fixed_base"), self.owner,
        )
        self.assertIsNone(created["network_id"])
        self.assertIsNone(created["group_id"])
        self.assertEqual(self.session.add.call_args.args[0].device_type, "fixed_base")

    async def test_auth_and_conflicting_workspace_operations_are_rejected(self):
        auth_endpoints = self.make_endpoints(auth_enabled=True)
        with self.assertRaises(HTTPException) as missing_user:
            await auth_endpoints["list_networks"](None)
        self.assertEqual(missing_user.exception.status_code, 401)

        admin = SimpleNamespace(id="admin", role="admin", email="admin@example.com")
        self.session.get.side_effect = [self.network]
        with self.assertRaises(HTTPException) as admin_invite:
            await auth_endpoints["create_invitation"](
                "net-1", InvitationRequest(email="root@example.com", role="admin"), admin,
            )
        self.assertEqual(admin_invite.exception.status_code, 403)

        group_from_other_network = DeviceGroup(id="foreign", network_id="other-net", name="Foreign")
        self.session.get.side_effect = [self.network, group_from_other_network]
        with self.assertRaises(HTTPException) as foreign_group:
            await auth_endpoints["create_pairing_token"](
                PairingTokenRequest(network_id="net-1", group_id="foreign"), self.owner,
            )
        self.assertEqual(foreign_group.exception.status_code, 400)

    async def test_workspace_validators_and_member_role_checks(self):
        self.assertEqual((_name(" Field ", 20), _email(" Guest@Example.com "), _username("User_1")),
                         ("Field", "guest@example.com", "user_1"))
        for invalid, callback in (
            ("  ", lambda value: _name(value, 20)),
            ("missing-domain", _email),
            ("bad name", _username),
        ):
            with self.subTest(value=invalid), self.assertRaises(HTTPException):
                callback(invalid)
        with self.assertRaises(HTTPException) as cross_network:
            _require_device_move_permission("network-a", "network-b", "member", "admin")
        self.assertEqual(cross_network.exception.status_code, 403)

        member = SimpleNamespace(id="member", role="member")
        network = Network(id="net-1", name="Field network", owner_id="owner")
        self.session.get.side_effect = [network]
        self.session.scalar.side_effect = [member]
        with self.assertRaises(HTTPException) as insufficient:
            await _network_role(self.session, "net-1", member, True, "admin")
        self.assertEqual(insufficient.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
