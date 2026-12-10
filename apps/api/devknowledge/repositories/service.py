"""Repository connection lifecycle. Derived data and indexing arrive in M3."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.github.client import GitHubRepository
from devknowledge.models.identity import Repository, RepositoryConnection

from .errors import PrivateRepositoryNotSupported, RepositoryAlreadyConnected, RepositoryNotFound


async def connect(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    repo: GitHubRepository,
    oauth_account_id: uuid.UUID | None,
) -> Repository:
    if repo.is_private:
        raise PrivateRepositoryNotSupported()

    existing = await session.scalar(
        select(Repository).where(
            Repository.workspace_id == workspace_id,
            Repository.github_repo_id == repo.github_id,
        )
    )
    if existing is not None and existing.deleted_at is None:
        raise RepositoryAlreadyConnected()

    if existing is not None:
        existing.deleted_at = None
        existing.status = "connected"
        existing.owner_login = repo.owner_login
        existing.name = repo.name
        existing.full_name = repo.full_name
        existing.default_branch = repo.default_branch
        existing.description = repo.description
        existing.html_url = repo.html_url
        existing.is_private = False
        existing.created_by = user_id
        repository = existing
    else:
        repository = Repository(
            workspace_id=workspace_id,
            github_repo_id=repo.github_id,
            owner_login=repo.owner_login,
            name=repo.name,
            full_name=repo.full_name,
            default_branch=repo.default_branch,
            description=repo.description,
            html_url=repo.html_url,
            is_private=False,
            status="connected",
            created_by=user_id,
        )
        session.add(repository)
    await session.flush()

    connection = RepositoryConnection(
        repository_id=repository.id,
        provider="github",
        connection_type="oauth" if oauth_account_id else "public",
        oauth_account_id=oauth_account_id,
        scopes=["repo"] if oauth_account_id else [],
        connected_by=user_id,
        is_active=True,
    )
    session.add(connection)
    await session.commit()
    await session.refresh(repository)
    return repository


async def list_for_workspace(session: AsyncSession, workspace_id: uuid.UUID) -> list[Repository]:
    result = await session.execute(
        select(Repository)
        .where(
            Repository.workspace_id == workspace_id,
            Repository.deleted_at.is_(None),
        )
        .order_by(Repository.created_at.desc())
    )
    return list(result.scalars().all())


async def get_for_workspace(
    session: AsyncSession, workspace_id: uuid.UUID, repository_id: uuid.UUID
) -> Repository:
    repository = await session.scalar(
        select(Repository).where(
            Repository.id == repository_id,
            Repository.workspace_id == workspace_id,
            Repository.deleted_at.is_(None),
        )
    )
    if repository is None:
        raise RepositoryNotFound()
    return repository


async def disconnect(session: AsyncSession, repository: Repository) -> None:
    repository.deleted_at = datetime.now(UTC)
    repository.status = "stale"
    connections = await session.scalars(
        select(RepositoryConnection).where(
            RepositoryConnection.repository_id == repository.id,
            RepositoryConnection.is_active.is_(True),
        )
    )
    for connection in connections:
        connection.is_active = False
        connection.disconnected_at = datetime.now(UTC)
    await session.commit()
