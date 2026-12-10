"""GitHub proxy routes. Tokens never appear in responses."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from devknowledge.config import Settings
from devknowledge.shared.dependencies import get_settings

from .client import GitHubClient
from .dependencies import GitHubCredential, github_credential
from .schemas import GitHubRepositoryResponse

router = APIRouter(prefix="/github", tags=["github"])


async def _client(settings: Settings) -> GitHubClient:
    return GitHubClient(settings)


@router.get("/repositories", response_model=list[GitHubRepositoryResponse])
async def list_repositories(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=100, ge=1, le=100),
    credential: GitHubCredential = Depends(github_credential),
    settings: Settings = Depends(get_settings),
) -> list[GitHubRepositoryResponse]:
    client = await _client(settings)
    try:
        repos = await client.list_repositories(credential.token, per_page=per_page)
    finally:
        await client.aclose()
    return [GitHubRepositoryResponse.model_validate(repo) for repo in repos]


@router.get("/repositories/{owner}/{repo}", response_model=GitHubRepositoryResponse)
async def get_repository(
    owner: str,
    repo: str,
    credential: GitHubCredential = Depends(github_credential),
    settings: Settings = Depends(get_settings),
) -> GitHubRepositoryResponse:
    client = await _client(settings)
    try:
        found = await client.get_repository(credential.token, owner, repo)
    finally:
        await client.aclose()
    return GitHubRepositoryResponse.model_validate(found)
