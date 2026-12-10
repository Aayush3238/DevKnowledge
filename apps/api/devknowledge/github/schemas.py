"""GitHub repository response contract (no credentials)."""

from __future__ import annotations

from pydantic import BaseModel


class GitHubRepositoryResponse(BaseModel):
    github_id: int
    owner_login: str
    name: str
    full_name: str
    default_branch: str
    description: str | None = None
    html_url: str
    is_private: bool

    model_config = {"from_attributes": True}
