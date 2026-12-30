"""Repository connection routes. Indexing jobs are added in M3."""

from __future__ import annotations

import uuid

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.auth.dependencies import current_user
from devknowledge.config import Settings
from devknowledge.github.client import GitHubClient
from devknowledge.github.dependencies import GitHubCredential, github_credential
from devknowledge.models.identity import IndexingJob, Repository, User
from devknowledge.shared.dependencies import get_arq_redis, get_session, get_settings
from devknowledge.shared.jobs import enqueue
from devknowledge.shared.rate_limit import limit_ai_action
from devknowledge.workspaces import service as workspace_service

from . import service
from .schemas import ConnectRepositoryRequest, RepositoryResponse

router = APIRouter(tags=["repositories"])


def _response(repository: Repository) -> RepositoryResponse:
    return RepositoryResponse(
        id=repository.id,
        github_repo_id=repository.github_repo_id,
        full_name=repository.full_name,
        default_branch=repository.default_branch,
        html_url=repository.html_url,
        is_private=repository.is_private,
        status=repository.status,
        indexed_at=repository.indexed_at,
        created_at=repository.created_at,
    )


@router.get(
    "/workspaces/{workspace_id}/repositories",
    response_model=list[RepositoryResponse],
)
async def list_repositories(
    workspace_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[RepositoryResponse]:
    await workspace_service.require_workspace(session, workspace_id, user.id)
    return [_response(repo) for repo in await service.list_for_workspace(session, workspace_id)]


@router.post(
    "/workspaces/{workspace_id}/repositories",
    status_code=status.HTTP_202_ACCEPTED,
)
async def connect_repository(
    workspace_id: uuid.UUID,
    payload: ConnectRepositoryRequest,
    credential: GitHubCredential = Depends(github_credential),
    user: User = Depends(current_user),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    arq_redis: ArqRedis = Depends(get_arq_redis),
    _rate: None = Depends(limit_ai_action),
) -> JSONResponse:
    await workspace_service.require_workspace(session, workspace_id, user.id, "admin")

    from devknowledge.repositories.errors import PrivateRepositoryNotSupported, RepositoryNotFound

    client = GitHubClient(settings, None)
    try:
        # The GitHub id is the authoritative identifier; the owner/name pair is resolved
        # from the connected account so a caller cannot connect a repo they cannot see.
        repos = await client.list_repositories(credential.token)
        match = next((repo for repo in repos if repo.github_id == payload.github_repo_id), None)
        if match is None:
            # Distinguish a private repo (unsupported in v1) from an id the user
            # cannot see at all, without exposing private repository metadata.
            all_repos = await client.list_repositories(credential.token, include_private=True)
            if any(repo.github_id == payload.github_repo_id and repo.is_private for repo in all_repos):
                raise PrivateRepositoryNotSupported()
            raise RepositoryNotFound()
    finally:
        await client.aclose()

    repository = await service.connect(
        session,
        workspace_id=workspace_id,
        user_id=user.id,
        repo=match,
        oauth_account_id=credential.account_id,
    )
    job = IndexingJob(
        repository_id=repository.id,
        kind="full",
        trigger="manual",
        status="queued",
        stage="queued",
        target_commit_sha=None,
    )
    session.add(job)
    await session.commit()

    arq_job_id = await enqueue(arq_redis, "full_index_job", str(job.id))
    if arq_job_id is not None:
        job.arq_job_id = arq_job_id
        await session.commit()

    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content={
            "repository": _response(repository).model_dump(mode="json"),
            "job_id": str(job.id),
        },
    )


@router.get("/repositories/{repository_id}", response_model=RepositoryResponse)
async def get_repository(
    repository_id: uuid.UUID,
    workspace_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> RepositoryResponse:
    await workspace_service.require_workspace(session, workspace_id, user.id)
    return _response(await service.get_for_workspace(session, workspace_id, repository_id))


@router.delete("/repositories/{repository_id}", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect_repository(
    repository_id: uuid.UUID,
    workspace_id: uuid.UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    await workspace_service.require_workspace(session, workspace_id, user.id, "admin")
    repository = await service.get_for_workspace(session, workspace_id, repository_id)
    await service.disconnect(session, repository)
