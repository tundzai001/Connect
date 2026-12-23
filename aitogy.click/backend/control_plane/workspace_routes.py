"""Network, group, membership, invitation, and pairing APIs.

This module keeps the useful Brancher workspace features separate from the
transport code in ``main.py``.  WebRTC/MQTT do not know anything about roles.
"""

from __future__ import annotations

from datetime import timedelta
import re
import secrets
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert

from .auth import hash_password
from .entities import (
    Device,
    Command,
    DeviceGroup,
    Invitation,
    Network,
    NetworkMember,
    PairingToken,
    User,
    utc_now,
)
from .schemas import (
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
from .security import hash_token


AUTHENTICATION_REQUIRED = "authentication required"
MEMBER_NOT_FOUND = "member not found"
NO_MANAGE_MOBILE_BASES = "không có quyền quản lý Base 4G"
NO_MANAGE_FIXED_BASES = "không có quyền quản lý Base cố định"
NO_VIEW_MOBILE_BASES = "không có quyền xem Base 4G"

ROLE_LEVEL = {"viewer": 0, "member": 1, "admin": 2, "owner": 3}
VALID_ROLES = set(ROLE_LEVEL)


def _unprovisioned_connection(device: Device) -> tuple[str, str]:
    if device.mqtt_connected:
        return "unprovisioned", "mqtt"
    if device.websocket_connected:
        return "unprovisioned", "websocket"
    return "offline", "none"


def _name(value: str, maximum: int) -> str:
    value = value.strip()
    if not value or len(value) > maximum:
        raise HTTPException(status_code=400, detail="name is required and too long")
    return value


def _email(value: str) -> str:
    value = value.strip().lower()
    if len(value) > 320 or "@" not in value or value.startswith("@") or value.endswith("@"):
        raise HTTPException(status_code=400, detail="valid email is required")
    return value


def _username(value: str) -> str:
    value = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,127}", value):
        raise HTTPException(
            status_code=400,
            detail="username must be 3-128 characters using letters, numbers, dot, dash or underscore",
        )
    return value


def _hash_token(value: str) -> str:
    return hash_token(value)


async def _network_role(session, network_id: str, user: User | None, auth_enabled: bool, minimum: str):
    network = await session.get(Network, network_id)
    if network is None:
        raise HTTPException(status_code=404, detail="network not found")
    if not auth_enabled:
        return network, "owner"
    if user is None:
        raise HTTPException(status_code=401, detail=AUTHENTICATION_REQUIRED)
    if getattr(user, "role", "") in {"owner", "admin"}:
        return network, user.role
    if network.owner_id == user.id:
        role = "owner"
    else:
        membership = await session.scalar(
            select(NetworkMember).where(
                NetworkMember.network_id == network_id,
                NetworkMember.user_id == user.id,
            )
        )
        role = membership.role if membership else ""
    if ROLE_LEVEL.get(role, -1) < ROLE_LEVEL[minimum]:
        raise HTTPException(status_code=403, detail="insufficient network permissions")
    return network, role


async def _group(session, group_id: str) -> DeviceGroup:
    group = await session.get(DeviceGroup, group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="group not found")
    return group


def _check_device_type_permission(device: Device, user: User, minimum: str) -> None:
    dev_type = getattr(device, "device_type", "fixed_base")
    if minimum != "viewer":
        if dev_type == "mobile_4g" and not getattr(user, "can_manage_mobile_bases", True):
            raise HTTPException(status_code=403, detail=NO_MANAGE_MOBILE_BASES)
        if dev_type == "fixed_base" and not getattr(user, "can_manage_fixed_bases", True):
            raise HTTPException(status_code=403, detail=NO_MANAGE_FIXED_BASES)
    elif dev_type == "mobile_4g" and not getattr(user, "can_view_mobile_bases", True):
        raise HTTPException(status_code=403, detail=NO_VIEW_MOBILE_BASES)


async def device_network_id(session, device: Device) -> str | None:
    if device.group_id:
        return (await _group(session, device.group_id)).network_id
    return device.network_id


async def require_device_role(
    session,
    device: Device,
    user: User | None,
    auth_enabled: bool,
    minimum: str = "viewer",
) -> str:
    """Apply the old network membership rule to device APIs as well."""
    if not auth_enabled:
        return "owner"
    if user is None:
        raise HTTPException(status_code=401, detail=AUTHENTICATION_REQUIRED)
    global_role = getattr(user, "role", "")
    if global_role in {"owner", "admin"}:
        return global_role

    _check_device_type_permission(device, user, minimum)

    network_id = await device_network_id(session, device)
    if not network_id:
        raise HTTPException(status_code=403, detail="device is not assigned to a network")
    _, role = await _network_role(session, network_id, user, auth_enabled, minimum)
    return role



async def require_shell_access(session, device: Device, user: User | None, auth_enabled: bool) -> None:
    role = await require_device_role(session, device, user, auth_enabled, "member")
    if role in {"owner", "admin"}:
        return
    network_id = await device_network_id(session, device)
    membership = await session.scalar(
        select(NetworkMember).where(
            NetworkMember.network_id == network_id,
            NetworkMember.user_id == user.id,
        )
    )
    if membership is None or not membership.sudo_allowed:
        raise HTTPException(status_code=403, detail="shell access requires explicit permission")


def _register_network_listing_routes(router, database, current_user, auth_enabled):
    @router.get("/networks", responses={401: {"description": "Authentication required"}})
    async def list_networks(user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            query = select(Network).order_by(Network.name)
            if auth_enabled:
                if user is None:
                    raise HTTPException(status_code=401, detail=AUTHENTICATION_REQUIRED)
                memberships = select(NetworkMember.network_id).where(NetworkMember.user_id == user.id)
                query = query.where(or_(Network.owner_id == user.id, Network.id.in_(memberships)))
            networks = (await session.scalars(query)).all()
            result = []
            for network in networks:
                role = "owner" if not auth_enabled or network.owner_id == getattr(user, "id", None) else "member"
                if role != "owner":
                    membership = await session.scalar(
                        select(NetworkMember).where(
                            NetworkMember.network_id == network.id,
                            NetworkMember.user_id == user.id,
                        )
                    )
                    role = membership.role if membership else "viewer"
                group_count = await session.scalar(
                    select(func.count(DeviceGroup.id)).where(DeviceGroup.network_id == network.id)
                )
                result.append({"id": network.id, "name": network.name, "role": role, "group_count": int(group_count or 0)})
            return {"networks": result}



def _register_network_management_routes(router, database, current_user, add_audit, auth_enabled, revoke_devices):
    @router.post("/networks", status_code=status.HTTP_201_CREATED, responses={400: {"description": "Invalid request"}})
    async def create_network(request: NetworkRequest, user=Depends(current_user)) -> dict[str, Any]:
        name = _name(request.name, 160)
        async with database.sessions() as session:
            network = Network(id=f"net_{secrets.token_urlsafe(12)}", name=name, owner_id=getattr(user, "id", None))
            session.add(network)
            await session.flush()
            if auth_enabled and user is not None:
                session.add(NetworkMember(network_id=network.id, user_id=user.id, role="admin"))
            add_audit(session, "network.created", user, details={"network_id": network.id, "name": name})
            await session.commit()
        return {"network": {"id": network.id, "name": network.name, "role": "owner", "group_count": 0}}

    @router.get("/networks/{network_id}", responses={401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}})
    async def get_network(network_id: str, user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            network, role = await _network_role(session, network_id, user, auth_enabled, "viewer")
            groups = (await session.scalars(select(DeviceGroup).where(DeviceGroup.network_id == network.id).order_by(DeviceGroup.name))).all()
            member_count = await session.scalar(select(func.count(NetworkMember.id)).where(NetworkMember.network_id == network.id))
        return {
            "network": {"id": network.id, "name": network.name, "role": role, "member_count": int(member_count or 0)},
            "groups": [{"id": group.id, "name": group.name} for group in groups],
        }

    @router.patch("/networks/{network_id}", responses={400: {"description": "Invalid request"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}})
    async def update_network(network_id: str, request: NetworkRequest, user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            network, _ = await _network_role(session, network_id, user, auth_enabled, "admin")
            network.name = _name(request.name, 160)
            add_audit(session, "network.renamed", user, details={"network_id": network.id, "name": network.name})
            await session.commit()
            return {"network": {"id": network.id, "name": network.name}}

    @router.delete("/networks/{network_id}", responses={401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}})
    async def delete_network(network_id: str, user=Depends(current_user)) -> dict[str, bool]:
        revoked_device_ids: list[str] = []
        async with database.sessions() as session:
            network, _ = await _network_role(session, network_id, user, auth_enabled, "owner")
            group_ids = (await session.scalars(select(DeviceGroup.id).where(DeviceGroup.network_id == network.id))).all()
            devices = (await session.scalars(select(Device).where(
                or_(Device.network_id == network.id, Device.group_id.in_(group_ids))
            ))).all()
            revoked_device_ids = [device.id for device in devices]
            for device in devices:
                device.network_id = None
                device.group_id = None
                device.device_token_hash = None
                device.provisioned = False
                device.status, device.transport = _unprovisioned_connection(device)
            add_audit(session, "network.deleted", user, details={"network_id": network.id})
            await session.delete(network)
            await session.commit()
        await revoke_devices(revoked_device_ids, "network access revoked")
        return {"deleted": True}


def _register_group_routes(router, database, current_user, add_audit, auth_enabled, revoke_devices):
    @router.get("/networks/{network_id}/groups", responses={401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}})
    async def list_groups(network_id: str, user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            network, _ = await _network_role(session, network_id, user, auth_enabled, "viewer")
            groups = (await session.scalars(select(DeviceGroup).where(DeviceGroup.network_id == network.id).order_by(DeviceGroup.name))).all()
            devices = (await session.scalars(select(Device).where(Device.group_id.in_([group.id for group in groups])))).all() if groups else []
        counts: dict[str, int] = {}
        for device in devices:
            counts[device.group_id] = counts.get(device.group_id, 0) + 1
        return {"groups": [{"id": group.id, "name": group.name, "device_count": counts.get(group.id, 0)} for group in groups]}

    @router.post("/networks/{network_id}/groups", status_code=status.HTTP_201_CREATED, responses={400: {"description": "Invalid request"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}})
    async def create_group(network_id: str, request: GroupRequest, user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            network, _ = await _network_role(session, network_id, user, auth_enabled, "admin")
            group = DeviceGroup(id=f"grp_{secrets.token_urlsafe(12)}", network_id=network.id, name=_name(request.name, 120))
            session.add(group)
            add_audit(session, "group.created", user, details={"network_id": network.id, "group_id": group.id})
            await session.commit()
        return {"group": {"id": group.id, "name": group.name, "network_id": network_id}}

    @router.patch("/groups/{group_id}", responses={400: {"description": "Invalid request"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}})
    async def update_group(group_id: str, request: GroupRequest, user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            group = await _group(session, group_id)
            await _network_role(session, group.network_id, user, auth_enabled, "admin")
            group.name = _name(request.name, 120)
            add_audit(session, "group.renamed", user, details={"group_id": group.id, "name": group.name})
            await session.commit()
        return {"group": {"id": group.id, "name": group.name, "network_id": group.network_id}}

    @router.delete("/groups/{group_id}", responses={401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}})
    async def delete_group(group_id: str, user=Depends(current_user)) -> dict[str, bool]:
        revoked_device_ids: list[str] = []
        async with database.sessions() as session:
            group = await _group(session, group_id)
            await _network_role(session, group.network_id, user, auth_enabled, "admin")
            devices = (await session.scalars(select(Device).where(Device.group_id == group.id))).all()
            revoked_device_ids = [device.id for device in devices]
            for device in devices:
                device.group_id = None
                device.device_token_hash = None
                device.provisioned = False
                device.status, device.transport = _unprovisioned_connection(device)
            add_audit(session, "group.deleted", user, details={"group_id": group.id})
            await session.delete(group)
            await session.commit()
        await revoke_devices(revoked_device_ids, "group access revoked")
        return {"deleted": True}


def _register_member_listing_routes(router, database, current_user, auth_enabled):
    @router.get("/networks/{network_id}/members", responses={401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}})
    async def list_members(network_id: str, user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            network, _ = await _network_role(session, network_id, user, auth_enabled, "admin")
            members = (await session.scalars(select(NetworkMember).where(NetworkMember.network_id == network.id))).all()
            user_ids = [member.user_id for member in members]
            users = (await session.scalars(select(User).where(User.id.in_(user_ids)))).all() if user_ids else []
            by_id = {item.id: item for item in users}
        result = []
        if network.owner_id and network.owner_id in by_id:
            owner = by_id[network.owner_id]
            result.append({"user_id": owner.id, "username": owner.username, "email": owner.email, "display_name": owner.display_name or "", "role": "owner"})
        result.extend({
            "user_id": member.user_id,
            "username": by_id.get(member.user_id).username if by_id.get(member.user_id) else "",
            "email": by_id.get(member.user_id).email if by_id.get(member.user_id) else None,
            "display_name": by_id.get(member.user_id).display_name if by_id.get(member.user_id) else "",
            "role": member.role,
            "sudo_allowed": member.sudo_allowed,
            "can_manage_fixed_bases": getattr(member, "can_manage_fixed_bases", True),
            "can_manage_mobile_bases": getattr(member, "can_manage_mobile_bases", True),
        } for member in members if member.user_id != network.owner_id)
        return {"members": result}



def _register_project_user_routes(router, database, current_user, add_audit, auth_enabled):
    @router.post("/networks/{network_id}/users", status_code=status.HTTP_201_CREATED, responses={403: {"description": "Insufficient permissions"}, 400: {"description": "Invalid request"}, 401: {"description": "Authentication required"}, 404: {"description": "Resource not found"}})
    async def create_project_user(network_id: str, request: ProjectUserRequest, user=Depends(current_user)) -> dict[str, Any]:
        username = _username(request.username)
        email = _email(request.email) if request.email else None
        async with database.sessions() as session:
            network, actor_role = await _network_role(session, network_id, user, auth_enabled, "admin")
            if actor_role == "admin" and request.role == "admin":
                raise HTTPException(status_code=403, detail="only the owner can create administrators")
            target = await session.scalar(select(User).where(User.username == username))
            created = target is None
            if target is None:
                target = User(
                    id=f"user_{secrets.token_urlsafe(16)}",
                    username=username,
                    email=email,
                    display_name=request.display_name.strip()[:160],
                    password_hash=hash_password(request.password),
                    role="member",
                    can_view_mobile_bases=request.can_manage_mobile_bases,
                    can_manage_fixed_bases=request.can_manage_fixed_bases,
                    can_manage_mobile_bases=request.can_manage_mobile_bases,
                )
                session.add(target)
                await session.flush()
            membership = await session.scalar(
                select(NetworkMember).where(
                    NetworkMember.network_id == network.id,
                    NetworkMember.user_id == target.id,
                )
            )
            if membership is None:
                membership = NetworkMember(
                    network_id=network.id,
                    user_id=target.id,
                    role=request.role,
                    can_manage_fixed_bases=request.can_manage_fixed_bases,
                    can_manage_mobile_bases=request.can_manage_mobile_bases,
                )
                session.add(membership)
            else:
                membership.role = request.role
                membership.can_manage_fixed_bases = request.can_manage_fixed_bases
                membership.can_manage_mobile_bases = request.can_manage_mobile_bases
            add_audit(session, "user.created" if created else "member.added", user, details={"network_id": network.id, "user_id": target.id, "role": request.role})
            await session.commit()
        return {"user": {"id": target.id, "username": target.username, "email": target.email, "display_name": target.display_name}, "role": membership.role, "created": created}


async def _respond_invitation(database, add_audit, auth_enabled, invitation_id: str, accept: bool, user):
    if not auth_enabled or user is None:
        raise HTTPException(status_code=401, detail=AUTHENTICATION_REQUIRED)
    async with database.sessions() as session:
        invitation = await session.get(Invitation, invitation_id)
        if invitation is None or not user.email or invitation.email != user.email or invitation.status != "pending":
            raise HTTPException(status_code=404, detail="invitation not found")
        if invitation.expires_at < utc_now():
            invitation.status = "expired"
            await session.commit()
            raise HTTPException(status_code=410, detail="invitation expired")
        invitation.status = "accepted" if accept else "declined"
        invitation.responded_at = utc_now()
        if accept:
            membership = await session.scalar(select(NetworkMember).where(NetworkMember.network_id == invitation.network_id, NetworkMember.user_id == user.id))
            if membership is None:
                session.add(NetworkMember(network_id=invitation.network_id, user_id=user.id, role=invitation.role))
            else:
                membership.role = invitation.role
        add_audit(session, f"invitation.{invitation.status}", user, details={"invitation_id": invitation.id, "network_id": invitation.network_id})
        await session.commit()
    return {"status": invitation.status}


def _register_network_invitation_routes(router, database, current_user, add_audit, auth_enabled):
    @router.post("/networks/{network_id}/invitations", status_code=status.HTTP_201_CREATED, responses={403: {"description": "Insufficient permissions"}, 400: {"description": "Invalid request"}, 401: {"description": "Authentication required"}, 404: {"description": "Resource not found"}})
    async def create_invitation(network_id: str, request: InvitationRequest, user=Depends(current_user)) -> dict[str, Any]:
        email = _email(request.email)
        async with database.sessions() as session:
            network, actor_role = await _network_role(session, network_id, user, auth_enabled, "admin")
            if actor_role == "admin" and request.role == "admin":
                raise HTTPException(status_code=403, detail="only the owner can invite administrators")
            invitation = await session.scalar(select(Invitation).where(Invitation.network_id == network.id, Invitation.email == email, Invitation.status == "pending"))
            if invitation is None:
                invitation = Invitation(id=f"inv_{secrets.token_urlsafe(12)}", network_id=network.id, email=email, role=request.role, created_by=getattr(user, "id", None), expires_at=utc_now() + timedelta(days=7))
                session.add(invitation)
            else:
                invitation.role = request.role
                invitation.expires_at = utc_now() + timedelta(days=7)
            add_audit(session, "invitation.created", user, details={"network_id": network.id, "email": email, "role": request.role})
            await session.commit()
        return {"invitation": {"id": invitation.id, "network_id": invitation.network_id, "email": invitation.email, "role": invitation.role, "status": invitation.status, "expires_at": invitation.expires_at}}

    @router.get("/networks/{network_id}/invitations", responses={401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}})
    async def list_network_invitations(network_id: str, user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            network, _ = await _network_role(session, network_id, user, auth_enabled, "admin")
            invitations = (
                await session.scalars(
                    select(Invitation)
                    .where(Invitation.network_id == network.id, Invitation.status == "pending")
                    .order_by(Invitation.created_at.desc())
                )
            ).all()
        return {
            "invitations": [
                {
                    "id": item.id,
                    "email": item.email,
                    "role": item.role,
                    "status": item.status,
                    "expires_at": item.expires_at,
                }
                for item in invitations
            ]
        }

    @router.delete("/networks/{network_id}/invitations/{invitation_id}", responses={403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}})
    async def cancel_invitation(network_id: str, invitation_id: str, user=Depends(current_user)) -> dict[str, bool]:
        async with database.sessions() as session:
            network, actor_role = await _network_role(session, network_id, user, auth_enabled, "admin")
            invitation = await session.get(Invitation, invitation_id)
            if invitation is None or invitation.network_id != network.id:
                raise HTTPException(status_code=404, detail="invitation not found")
            if actor_role == "admin" and invitation.role == "admin":
                raise HTTPException(status_code=403, detail="only the owner can cancel administrator invitations")
            if invitation.status == "pending":
                invitation.status = "cancelled"
                invitation.responded_at = utc_now()
                add_audit(session, "invitation.cancelled", user, details={"invitation_id": invitation.id, "network_id": network.id})
                await session.commit()
        return {"cancelled": True}



def _register_user_invitation_routes(router, database, current_user, add_audit, auth_enabled):
    @router.get("/invitations")
    async def list_my_invitations(user=Depends(current_user)) -> dict[str, Any]:
        if not auth_enabled or user is None:
            return {"invitations": []}
        async with database.sessions() as session:
            invitations = (await session.scalars(select(Invitation).where(Invitation.email == user.email, Invitation.status == "pending").order_by(Invitation.created_at.desc()))).all() if user.email else []
            networks = (await session.scalars(select(Network).where(Network.id.in_([item.network_id for item in invitations])))).all() if invitations else []
            names = {item.id: item.name for item in networks}
        return {"invitations": [{"id": item.id, "network_id": item.network_id, "network_name": names.get(item.network_id, ""), "email": item.email, "role": item.role, "expires_at": item.expires_at} for item in invitations]}


    @router.post("/invitations/{invitation_id}/accept", responses={401: {"description": "Authentication required"}, 404: {"description": "Resource not found"}, 410: {"description": "Resource expired"}})
    async def accept_invitation(invitation_id: str, user=Depends(current_user)):
        return await _respond_invitation(database, add_audit, auth_enabled, invitation_id, True, user)

    @router.post("/invitations/{invitation_id}/decline", responses={401: {"description": "Authentication required"}, 404: {"description": "Resource not found"}, 410: {"description": "Resource expired"}})
    async def decline_invitation(invitation_id: str, user=Depends(current_user)):
        return await _respond_invitation(database, add_audit, auth_enabled, invitation_id, False, user)


async def _network_device_ids(session, network_id: str) -> list[str]:
    group_ids = (await session.scalars(
        select(DeviceGroup.id).where(DeviceGroup.network_id == network_id)
    )).all()
    devices = (await session.scalars(select(Device).where(
        or_(Device.network_id == network_id, Device.group_id.in_(group_ids))
    ))).all()
    return [device.id for device in devices]


def _apply_member_permissions(member: NetworkMember, request: MemberRoleRequest) -> None:
    fixed_bases_perm = getattr(request, "can_manage_fixed_bases", None)
    if fixed_bases_perm is not None:
        member.can_manage_fixed_bases = fixed_bases_perm
    mobile_bases_perm = getattr(request, "can_manage_mobile_bases", None)
    if mobile_bases_perm is not None:
        member.can_manage_mobile_bases = mobile_bases_perm


def _register_update_member_route(router, database, current_user, add_audit, auth_enabled, revoke_devices):
    @router.patch("/networks/{network_id}/members/{target_user_id}", responses={403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}})
    async def update_member(network_id: str, target_user_id: str, request: MemberRoleRequest, user=Depends(current_user)) -> dict[str, Any]:
        revoke_device_ids: list[str] = []
        async with database.sessions() as session:
            network, actor_role = await _network_role(session, network_id, user, auth_enabled, "admin")
            if target_user_id == network.owner_id or (actor_role == "admin" and request.role == "admin"):
                raise HTTPException(status_code=403, detail="only the owner can change this member")
            member = await session.scalar(select(NetworkMember).where(NetworkMember.network_id == network.id, NetworkMember.user_id == target_user_id))
            if member is None:
                raise HTTPException(status_code=404, detail=MEMBER_NOT_FOUND)
            previous_role = member.role
            member.role = request.role
            _apply_member_permissions(member, request)
            if ROLE_LEVEL.get(request.role, -1) < ROLE_LEVEL.get(previous_role, -1):
                revoke_device_ids = await _network_device_ids(session, network.id)
            add_audit(session, "member.role_updated", user, details={"network_id": network.id, "user_id": target_user_id, "role": request.role})
            await session.commit()
        await revoke_devices(revoke_device_ids, "network membership permissions changed", revoke_agent=False)
        return {
            "user_id": target_user_id,
            "role": request.role,
            "can_manage_fixed_bases": getattr(member, "can_manage_fixed_bases", True),
            "can_manage_mobile_bases": getattr(member, "can_manage_mobile_bases", True),
        }


def _register_update_member_sudo_route(router, database, current_user, add_audit, auth_enabled, revoke_devices):
    @router.put("/networks/{network_id}/members/{target_user_id}/sudo", responses={403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}})
    async def update_member_sudo(network_id: str, target_user_id: str, request: MemberSudoRequest, user=Depends(current_user)) -> dict[str, Any]:
        revoke_device_ids: list[str] = []
        async with database.sessions() as session:
            network, actor_role = await _network_role(session, network_id, user, auth_enabled, "admin")
            target_role = await session.scalar(select(NetworkMember).where(NetworkMember.network_id == network.id, NetworkMember.user_id == target_user_id))
            if target_role is None:
                raise HTTPException(status_code=404, detail=MEMBER_NOT_FOUND)
            if actor_role == "admin" and target_role.role != "member":
                raise HTTPException(status_code=403, detail="administrators may only manage member privileged access")
            target_role.sudo_allowed = request.allowed
            if not request.allowed:
                revoke_device_ids = await _network_device_ids(session, network.id)
            add_audit(session, "member.sudo_updated", user, details={"network_id": network.id, "user_id": target_user_id, "allowed": request.allowed})
            await session.commit()
        await revoke_devices(revoke_device_ids, "privileged access changed", revoke_agent=False)
        return {"user_id": target_user_id, "sudo_allowed": request.allowed}


def _register_member_permissions_routes(router, database, current_user, add_audit, auth_enabled, revoke_devices):
    _register_update_member_route(router, database, current_user, add_audit, auth_enabled, revoke_devices)
    _register_update_member_sudo_route(router, database, current_user, add_audit, auth_enabled, revoke_devices)



async def _retain_previous_owner_membership(session, network, previous_owner_id):
    if previous_owner_id:
        previous_membership = await session.scalar(select(NetworkMember).where(NetworkMember.network_id == network.id, NetworkMember.user_id == previous_owner_id))
        if previous_membership is None:
            session.add(NetworkMember(network_id=network.id, user_id=previous_owner_id, role="admin"))
        else:
            previous_membership.role = "admin"


def _register_member_management_routes(router, database, current_user, add_audit, auth_enabled, revoke_devices):
    @router.delete("/networks/{network_id}/members/{target_user_id}", responses={400: {"description": "Invalid request"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}})
    async def remove_member(network_id: str, target_user_id: str, user=Depends(current_user)) -> dict[str, bool]:
        revoke_device_ids: list[str] = []
        async with database.sessions() as session:
            network, actor_role = await _network_role(session, network_id, user, auth_enabled, "admin")
            if target_user_id == network.owner_id:
                raise HTTPException(status_code=400, detail="network owner cannot be removed")
            member = await session.scalar(select(NetworkMember).where(NetworkMember.network_id == network.id, NetworkMember.user_id == target_user_id))
            if member is None:
                raise HTTPException(status_code=404, detail=MEMBER_NOT_FOUND)
            if actor_role == "admin" and member.role == "admin":
                raise HTTPException(status_code=403, detail="only the owner can remove administrators")
            revoke_device_ids = await _network_device_ids(session, network.id)
            await session.delete(member)
            add_audit(session, "member.removed", user, details={"network_id": network.id, "user_id": target_user_id})
            await session.commit()
        await revoke_devices(revoke_device_ids, "network membership revoked", revoke_agent=False)
        return {"removed": True}

    @router.post("/networks/{network_id}/transfer-ownership", responses={400: {"description": "Invalid request"}, 404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}})
    async def transfer_ownership(network_id: str, request: TransferOwnershipRequest, user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            network, _ = await _network_role(session, network_id, user, auth_enabled, "owner")
            if request.user_id == network.owner_id:
                raise HTTPException(status_code=400, detail="user already owns the network")
            target = await session.get(User, request.user_id)
            membership = await session.scalar(select(NetworkMember).where(NetworkMember.network_id == network.id, NetworkMember.user_id == request.user_id))
            if target is None or membership is None:
                raise HTTPException(status_code=404, detail="target user is not a network member")
            previous_owner_id = network.owner_id
            network.owner_id = target.id
            membership.role = "admin"
            await _retain_previous_owner_membership(session, network, previous_owner_id)
            add_audit(session, "network.ownership_transferred", user, details={"network_id": network.id, "new_owner_id": target.id})
            await session.commit()
        return {"network_id": network.id, "owner_id": target.id}


def _register_pairing_routes(router, database, current_user, add_audit, auth_enabled):
    @router.post("/tokens/create", responses={400: {"description": "Invalid request"}, 401: {"description": "Authentication required"}, 403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}})
    async def create_pairing_token(request: PairingTokenRequest, user=Depends(current_user)) -> dict[str, Any]:
        network_id, group_id = request.network_id, request.group_id
        if not network_id and (group_id or request.device_type != "fixed_base"):
            raise HTTPException(400, "Hãy chọn dự án.")
        async with database.sessions() as session:
            if network_id:
                await _network_role(session, network_id, user, auth_enabled, "admin")
                if group_id and (await _group(session, group_id)).network_id != network_id:
                    raise HTTPException(400, "group does not belong to network")
            elif auth_enabled and getattr(user, "role", "") not in {"admin", "owner"}:
                raise HTTPException(403, "administrator access required")
            if request.device_id:
                device = await session.get(Device, request.device_id)
                if device is None:
                    raise HTTPException(404, "device not found")
                await require_device_role(session, device, user, auth_enabled, "admin")
                _validate_pi_pairing(device, group_id, network_id)
            token = secrets.token_urlsafe(32)
            record = PairingToken(
                id=f"pair_{secrets.token_urlsafe(12)}", token_hash=_hash_token(token),
                network_id=network_id, group_id=group_id, device_type=request.device_type,
                target_device_id=request.device_id, created_by=getattr(user, "id", None),
                expires_at=utc_now() + timedelta(minutes=10),
            )
            session.add(record)
            add_audit(session, "pairing_token.created", user, request.device_id,
                      {"network_id": network_id, "group_id": group_id, "device_type": request.device_type})
            await session.commit()
        return {"token": token, "expires_at": record.expires_at, "network_id": network_id, "group_id": group_id}

    @router.post("/tokens/verify", responses={404: {"description": "Resource not found"}})
    async def verify_pairing_token(request: PairingVerifyRequest) -> dict[str, Any]:
        async with database.sessions() as session:
            record = await session.scalar(select(PairingToken).where(PairingToken.token_hash == _hash_token(request.token)))
            if record is None:
                raise HTTPException(status_code=404, detail="pairing token not found")
            expired = record.expires_at < utc_now()
            status_value = "used" if record.used_at else "pending"
            return {
                "valid": not expired and record.used_at is None,
                "status": "expired" if expired else status_value,
                "network_id": record.network_id,
                "group_id": record.group_id,
                "expires_at": record.expires_at,
            }


def _validate_pi_pairing(device, group_id, network_id):
    if device.provisioned:
        raise HTTPException(409, "device is already provisioned")
    if device.device_type not in {"fixed_base", "environment_monitoring"}:
        raise HTTPException(400, "Token này dành cho agent Pi/Linux.")
    if device.group_id and device.group_id != group_id:
        raise HTTPException(409, "device is already assigned to another group")
    if device.network_id and device.network_id != network_id:
        raise HTTPException(409, "device is already assigned to another network")


async def _pairing_target(session, request, token_hash, device_token):
    """Lock and validate the token and device before activating credentials."""
    record = await session.scalar(
        select(PairingToken)
        .where(PairingToken.token_hash == token_hash)
        .with_for_update()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="pairing token not found")
    if record.expires_at < utc_now():
        raise HTTPException(status_code=410, detail="pairing token expired")
    target_device_id = getattr(record, "target_device_id", None)
    if target_device_id and target_device_id != request.device_id:
        raise HTTPException(409, "Token này dành cho thiết bị khác.")
    device = await session.get(Device, request.device_id, with_for_update=True)
    if record.used_at is not None:
        if (device is None or record.device_id != request.device_id or not device.provisioned
                or device.group_id != record.group_id
                or (not record.group_id and device.network_id != record.network_id)
                or device.device_token_hash != _hash_token(device_token)):
            raise HTTPException(status_code=409, detail="pairing token already used or credentials superseded")
        return record, device, True
    if target_device_id and device is None:
        raise HTTPException(404, "device not found")
    if device is None:
        await session.execute(insert(Device).values(
            id=request.device_id,
            name=_name(request.name, 160) if request.name.strip() else request.device_id,
            group_id=record.group_id,
            network_id=record.network_id if not record.group_id else None,
        ).on_conflict_do_nothing(index_elements=[Device.id]))
        device = await session.get(Device, request.device_id, with_for_update=True)
    if getattr(record, "device_type", None):
        _validate_pi_pairing(device, record.group_id, record.network_id)
    active = await session.scalar(select(Command.id).where(
        Command.device_id == request.device_id, Command.command_type == "device.provision",
        Command.status.in_(("queued", "sent", "unavailable")), Command.expires_at > utc_now(),
    ).limit(1))
    if active is not None:
        raise HTTPException(status_code=409, detail="another activation is already in progress")
    if device.group_id and device.group_id != record.group_id:
        raise HTTPException(status_code=409, detail="device is already assigned to another group")
    if device.network_id and device.network_id != record.network_id:
        raise HTTPException(409, "device is already assigned to another network")
    return record, device, False


def _register_pairing_device_routes(router, database, revoke_devices, issue_device_credentials):
    @router.post("/devices/register", status_code=status.HTTP_201_CREATED, responses={404: {"description": "Resource not found"}, 409: {"description": "Request conflicts with current state"}, 410: {"description": "Resource expired"}, 400: {"description": "Invalid request"}})
    async def register_device(request: RegisterDeviceRequest) -> dict[str, Any]:
        token_hash = _hash_token(request.pairing_token)
        credentials = (
            issue_device_credentials(request.device_id, request.pairing_token)
            if issue_device_credentials is not None
            else {"device_token": _hash_token(request.pairing_token + ":" + request.device_id), "command_signing_key": ""}
        )
        device_token = credentials["device_token"]
        async with database.sessions() as session:
            record, device, replayed = await _pairing_target(session, request, token_hash, device_token)
            if replayed:
                return {"device_id": device.id, "network_id": record.network_id, "group_id": record.group_id,
                        "name": device.name, "status": "registered", **credentials}
            device.network_id = record.network_id if not record.group_id else None
            device.group_id = record.group_id
            if getattr(record, "device_type", None):
                device.tags = {**(device.tags or {}), "device_type": record.device_type}
            if request.name.strip():
                device.name = _name(request.name, 160)
            device.device_token_hash = _hash_token(device_token)
            device.provisioned = True
            device.status = "online" if (device.mqtt_connected or device.websocket_connected) else "offline"
            record.used_at = utc_now()
            record.device_id = request.device_id
            await session.commit()
        await revoke_devices([request.device_id], "device re-paired", revoke_agent=False)
        return {
            "device_id": request.device_id,
            "network_id": record.network_id,
            "group_id": record.group_id,
            "name": device.name,
            "status": "registered",
            "device_token": device_token,
            "command_signing_key": credentials["command_signing_key"],
        }



def _require_device_move_permission(source_network_id, target_network_id, source_role, target_role):
    if source_network_id and source_network_id != target_network_id and (
        ROLE_LEVEL.get(source_role, -1) < ROLE_LEVEL["admin"]
        or ROLE_LEVEL.get(target_role, -1) < ROLE_LEVEL["admin"]
    ):
        raise HTTPException(status_code=403, detail="cross-network moves require administrator access in both networks")
    if not source_network_id and ROLE_LEVEL.get(target_role, -1) < ROLE_LEVEL["admin"]:
        raise HTTPException(status_code=403, detail="assigning an unbound device requires administrator access")


def _register_device_placement_routes(router, database, current_user, add_audit, auth_enabled, revoke_devices):
    @router.put("/devices/{device_id}/placement", responses={403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}})
    async def move_device(device_id: str, request: MoveDeviceRequest, user=Depends(current_user)) -> dict[str, Any]:
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail="device not found")
            group = await _group(session, request.group_id) if request.group_id else None
            target_network_id = group.network_id if group else request.network_id
            if not target_network_id or (request.network_id and request.network_id != target_network_id):
                raise HTTPException(400, "Hãy chọn dự án và cụm hợp lệ.")
            target_network, target_role = await _network_role(session, target_network_id, user, auth_enabled, "member")
            source_role = "owner"
            source_network_id = await device_network_id(session, device)
            if source_network_id:
                _, source_role = await _network_role(session, source_network_id, user, auth_enabled, "member")
            _require_device_move_permission(source_network_id, target_network.id, source_role, target_role)
            device.group_id = request.group_id
            device.network_id = None if group else target_network.id
            add_audit(session, "device.moved", user, device_id, {"group_id": request.group_id, "network_id": target_network.id})
            await session.commit()
        return {"device_id": device_id, "group_id": request.group_id}

    @router.delete("/devices/{device_id}", responses={403: {"description": "Insufficient permissions"}, 404: {"description": "Resource not found"}, 401: {"description": "Authentication required"}})
    async def unbind_device(device_id: str, user=Depends(current_user), purge: bool = False) -> dict[str, bool]:
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None:
                raise HTTPException(status_code=404, detail="device not found")
            network_id = await device_network_id(session, device)
            if network_id:
                await _network_role(session, network_id, user, auth_enabled, "admin")
            elif auth_enabled and getattr(user, "role", "") not in {"owner", "admin"}:
                raise HTTPException(status_code=403, detail="administrator access required")
            if purge:
                await session.delete(device)
                await session.flush()
                add_audit(session, "device.deleted", user, None, {"deleted_device_id": device_id})
                await session.commit()
                await revoke_devices([device_id], "device deleted")
                return {"deleted": True}
            add_audit(session, "device.unbound", user, device_id, {})
            device.network_id = None
            device.group_id = None
            device.device_token_hash = None
            device.provisioned = False
            device.status, device.transport = _unprovisioned_connection(device)
            device.inventory = {}
            device.tags = {}
            await session.commit()
        await revoke_devices([device_id], "device unbound")
        return {"unbound": True}


def build_workspace_router(
    database,
    current_user,
    add_audit,
    auth_enabled: bool,
    revoke_device_sessions=None,
    issue_device_credentials=None,
):
    router = APIRouter(prefix="/api")

    async def revoke_devices(
        device_ids: list[str], reason: str, revoke_agent: bool = True
    ) -> None:
        if revoke_device_sessions is None:
            return
        for device_id in set(device_ids):
            await revoke_device_sessions(device_id, reason, revoke_agent=revoke_agent)

    _register_network_listing_routes(router, database, current_user, auth_enabled)
    _register_network_management_routes(router, database, current_user, add_audit, auth_enabled, revoke_devices)
    _register_group_routes(router, database, current_user, add_audit, auth_enabled, revoke_devices)
    _register_member_listing_routes(router, database, current_user, auth_enabled)
    _register_project_user_routes(router, database, current_user, add_audit, auth_enabled)
    _register_network_invitation_routes(router, database, current_user, add_audit, auth_enabled)
    _register_user_invitation_routes(router, database, current_user, add_audit, auth_enabled)
    _register_member_permissions_routes(router, database, current_user, add_audit, auth_enabled, revoke_devices)
    _register_member_management_routes(router, database, current_user, add_audit, auth_enabled, revoke_devices)
    _register_pairing_routes(router, database, current_user, add_audit, auth_enabled)
    _register_pairing_device_routes(router, database, revoke_devices, issue_device_credentials)
    _register_device_placement_routes(router, database, current_user, add_audit, auth_enabled, revoke_devices)

    return router
