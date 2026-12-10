"""Workspace CRUD and role-based access control."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.models.identity import User, Workspace, WorkspaceMember

from .errors import InsufficientRole, WorkspaceNotFound, WorkspaceSlugTaken

ROLE_RANK = {"viewer": 0, "member": 1, "admin": 2, "owner": 3}


async def member_role(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> str | None:
    row = await session.get(WorkspaceMember, (workspace_id, user_id))
    return row.role if row else None


async def require_workspace(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    min_role: str = "viewer",
) -> tuple[Workspace, str]:
    role = await member_role(session, workspace_id, user_id)
    workspace = await session.get(Workspace, workspace_id)
    if role is None or workspace is None:
        raise WorkspaceNotFound()
    if ROLE_RANK[role] < ROLE_RANK[min_role]:
        raise InsufficientRole()
    return workspace, role


async def list_for_user(session: AsyncSession, user_id: uuid.UUID) -> list[Workspace]:
    result = await session.execute(
        select(Workspace)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user_id)
        .order_by(Workspace.created_at.desc())
    )
    return list(result.scalars().all())


async def create(session: AsyncSession, user_id: uuid.UUID, *, name: str, slug: str) -> Workspace:
    existing = await session.scalar(select(Workspace).where(Workspace.slug == slug))
    if existing is not None:
        raise WorkspaceSlugTaken()
    workspace = Workspace(name=name.strip(), slug=slug.strip().lower(), owner_user_id=user_id)
    session.add(workspace)
    await session.flush()
    session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user_id, role="owner"))
    await session.commit()
    await session.refresh(workspace)
    return workspace


async def list_members(session: AsyncSession, workspace_id: uuid.UUID) -> list[dict[str, object]]:
    result = await session.execute(
        select(WorkspaceMember, User)
        .join(User, User.id == WorkspaceMember.user_id)
        .where(WorkspaceMember.workspace_id == workspace_id)
    )
    return [
        {
            "user_id": member.user_id,
            "email": user.email,
            "display_name": user.display_name,
            "role": member.role,
        }
        for member, user in result.all()
    ]


async def add_member(
    session: AsyncSession, workspace_id: uuid.UUID, *, email: str, role: str
) -> dict[str, object]:
    if role not in ROLE_RANK:
        raise InsufficientRole(message="Unknown workspace role.")
    user = await session.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        raise WorkspaceNotFound(message="User does not exist.")
    existing = await session.get(WorkspaceMember, (workspace_id, user.id))
    if existing is not None:
        raise WorkspaceSlugTaken(message="User is already a member.")
    member = WorkspaceMember(workspace_id=workspace_id, user_id=user.id, role=role)
    session.add(member)
    await session.commit()
    return {
        "user_id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "role": role,
    }


async def update_member(
    session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID, *, role: str
) -> dict[str, object]:
    if role not in ROLE_RANK:
        raise InsufficientRole(message="Unknown workspace role.")
    member = await session.get(WorkspaceMember, (workspace_id, user_id))
    if member is None:
        raise WorkspaceNotFound(message="Member does not exist.")
    member.role = role
    await session.commit()
    user = await session.get(User, user_id)
    assert user is not None
    return {
        "user_id": user_id,
        "email": user.email,
        "display_name": user.display_name,
        "role": role,
    }


async def remove_member(session: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID) -> None:
    member = await session.get(WorkspaceMember, (workspace_id, user_id))
    if member is None:
        raise WorkspaceNotFound(message="Member does not exist.")
    if member.role == "owner":
        raise InsufficientRole(message="The workspace owner cannot be removed.")
    await session.delete(member)
    await session.commit()
