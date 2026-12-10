"""Repository connection API contracts."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ConnectRepositoryRequest(BaseModel):
    github_repo_id: int = Field(gt=0)


class RepositoryResponse(BaseModel):
    id: uuid.UUID
    github_repo_id: int
    full_name: str
    default_branch: str
    html_url: str
    is_private: bool
    status: str
    indexed_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
