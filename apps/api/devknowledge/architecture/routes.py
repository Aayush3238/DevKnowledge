"""Architecture explorer and developer intelligence tool endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.architecture import service
from devknowledge.architecture.pr_impact import analyze_pr_impact
from devknowledge.auth.dependencies import current_user
from devknowledge.config import Settings
from devknowledge.github.dependencies import GitHubCredential, github_credential
from devknowledge.models.identity import Repository, User
from devknowledge.repositories.errors import RepositoryNotFound
from devknowledge.repositories.service import get_for_workspace
from devknowledge.shared.dependencies import get_session, get_settings
from devknowledge.shared.rate_limit import limit_ai_action
from devknowledge.workspaces.service import require_workspace

router = APIRouter(tags=["architecture"])


async def _authorize(session: AsyncSession, workspace_id: uuid.UUID, repository_id: uuid.UUID, user: User) -> None:
    await require_workspace(session, workspace_id, user.id)
    await get_for_workspace(session, workspace_id, repository_id)


@router.get("/repositories/{repository_id}/architecture/overview")
async def architecture_overview(
    repository_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    await _authorize(session, workspace_id, repository_id, user)
    return await service.overview(session, repository_id)


@router.get("/repositories/{repository_id}/architecture/tree")
async def architecture_tree(
    repository_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    await _authorize(session, workspace_id, repository_id, user)
    return await service.tree(session, repository_id)


@router.get("/repositories/{repository_id}/architecture/graph")
async def architecture_graph(
    repository_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),
    root: str | None = None,
    depth: int = Query(default=2, ge=1, le=6),
    types: str | None = None,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    await _authorize(session, workspace_id, repository_id, user)
    selected = set(types.split(",")) if types else None
    return await service.graph(session, repository_id, root=root, depth=depth, types=selected)


@router.get("/repositories/{repository_id}/architecture/flows")
async def architecture_flows(
    repository_id: uuid.UUID,
    symbol_id: uuid.UUID = Query(...),
    workspace_id: uuid.UUID = Query(...),
    max_depth: int = Query(default=4, ge=1, le=10),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    await _authorize(session, workspace_id, repository_id, user)
    return await service.flow(session, repository_id, symbol_id, max_depth)


@router.get("/repositories/{repository_id}/architecture/impact")
async def architecture_impact(
    repository_id: uuid.UUID,
    symbol_id: uuid.UUID = Query(...),
    workspace_id: uuid.UUID = Query(...),
    depth: int = Query(default=3, ge=1, le=8),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    await _authorize(session, workspace_id, repository_id, user)
    return await service.impact(session, repository_id, symbol_id, depth)


@router.get("/repositories/{repository_id}/tools/find-endpoints")
async def find_endpoints(
    repository_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),
    query: str | None = None,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    await _authorize(session, workspace_id, repository_id, user)
    return await service.endpoints(session, repository_id, query)


@router.post("/repositories/{repository_id}/tools/trace-flow")
async def trace_flow(
    repository_id: uuid.UUID,
    symbol_id: uuid.UUID = Query(...),
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    await _authorize(session, workspace_id, repository_id, user)
    return await service.flow(session, repository_id, symbol_id)


@router.post("/repositories/{repository_id}/tools/impact")
async def impact_tool(
    repository_id: uuid.UUID,
    symbol_id: uuid.UUID = Query(...),
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    await _authorize(session, workspace_id, repository_id, user)
    return await service.impact(session, repository_id, symbol_id)


@router.get("/repositories/{repository_id}/architecture/pr-impact")
async def pr_impact(
    repository_id: uuid.UUID,
    pr_number: int = Query(..., ge=1),
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    credential: GitHubCredential = Depends(github_credential),
    settings: Settings = Depends(get_settings),
    _rate: None = Depends(limit_ai_action),
) -> dict[str, object]:
    await _authorize(session, workspace_id, repository_id, user)
    repository = await session.get(Repository, repository_id)
    if repository is None or repository.workspace_id != workspace_id:
        raise RepositoryNotFound()
    return await analyze_pr_impact(
        session,
        repository_id=repository_id,
        owner=repository.owner_login,
        name=repository.name,
        pr_number=pr_number,
        token=credential.token,
        settings=settings,
    )


@router.post("/repositories/{repository_id}/tools/summarize")
async def summarize(
    repository_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, object]:
    await _authorize(session, workspace_id, repository_id, user)
    return await service.overview(session, repository_id)
