"""Workspace and membership routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.auth.dependencies import current_user
from devknowledge.models.identity import User, Workspace
from devknowledge.shared.dependencies import get_session

from . import service
from .schemas import (
    MemberCreate,
    MemberResponse,
    MemberUpdate,
    WorkspaceCreate,
    WorkspaceResponse,
    WorkspaceUpdate,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _response(workspace: Workspace, role: str) -> WorkspaceResponse:
    return WorkspaceResponse(
        id=workspace.id,
        name=workspace.name,
        slug=workspace.slug,
        role=role,
        created_at=workspace.created_at,
    )


@router.get("", response_model=list[WorkspaceResponse])
async def list_workspaces(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[WorkspaceResponse]:
    workspaces = await service.list_for_user(session, user.id)
    results = []
    for workspace in workspaces:
        role = await service.member_role(session, workspace.id, user.id) or "viewer"
        results.append(_response(workspace, role))
    return results


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: WorkspaceCreate,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceResponse:
    workspace = await service.create(session, user.id, name=payload.name, slug=payload.slug)
    return _response(workspace, "owner")


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceResponse:
    workspace, role = await service.require_workspace(session, workspace_id, user.id)
    return _response(workspace, role)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    workspace_id: uuid.UUID,
    payload: WorkspaceUpdate,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceResponse:
    workspace, role = await service.require_workspace(session, workspace_id, user.id, "admin")
    workspace.name = payload.name
    await session.commit()
    return _response(workspace, role)


@router.get("/{workspace_id}/members", response_model=list[MemberResponse])
async def list_members(
    workspace_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[MemberResponse]:
    await service.require_workspace(session, workspace_id, user.id)
    return [
        MemberResponse(**member) for member in await service.list_members(session, workspace_id)
    ]


@router.post(
    "/{workspace_id}/members", response_model=MemberResponse, status_code=status.HTTP_201_CREATED
)
async def add_member(
    workspace_id: uuid.UUID,
    payload: MemberCreate,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> MemberResponse:
    await service.require_workspace(session, workspace_id, user.id, "admin")
    return MemberResponse(
        **await service.add_member(session, workspace_id, email=payload.email, role=payload.role)
    )


@router.patch("/{workspace_id}/members/{member_user_id}", response_model=MemberResponse)
async def update_member(
    workspace_id: uuid.UUID,
    member_user_id: uuid.UUID,
    payload: MemberUpdate,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> MemberResponse:
    await service.require_workspace(session, workspace_id, user.id, "owner")
    return MemberResponse(
        **await service.update_member(session, workspace_id, member_user_id, role=payload.role)
    )


@router.delete("/{workspace_id}/members/{member_user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    workspace_id: uuid.UUID,
    member_user_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.require_workspace(session, workspace_id, user.id, "owner")
    await service.remove_member(session, workspace_id, member_user_id)
