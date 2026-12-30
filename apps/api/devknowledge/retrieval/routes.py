"""Code search API."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.ai.embeddings import build_embedding_provider
from devknowledge.auth.dependencies import current_user
from devknowledge.config import Settings
from devknowledge.models.identity import User
from devknowledge.repositories.service import get_for_workspace
from devknowledge.retrieval.service import retrieve
from devknowledge.shared.dependencies import get_session, get_settings
from devknowledge.shared.rate_limit import limit_ai_action
from devknowledge.workspaces.service import require_workspace

router = APIRouter(tags=["search"])


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    mode: Literal["semantic", "keyword", "hybrid"] = "hybrid"
    top_k: int = Field(default=8, ge=1, le=20)
    rerank: bool = True


@router.post("/repositories/{repository_id}/search")
async def search(
    repository_id: uuid.UUID,
    payload: SearchRequest,
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    _rate: None = Depends(limit_ai_action),
) -> dict[str, object]:
    await require_workspace(session, workspace_id, user.id)
    await get_for_workspace(session, workspace_id, repository_id)
    provider = build_embedding_provider(settings)
    result = await retrieve(
        session,
        repository_id=repository_id,
        query=payload.query,
        settings=settings,
        provider=provider,
        mode=payload.mode,
        top_k=payload.top_k,
        rerank=payload.rerank,
    )
    return {
        "results": [
            {
                "chunk_id": str(candidate.chunk_id),
                "path": candidate.path,
                "symbol_name": candidate.symbol_name,
                "symbol_type": candidate.symbol_type,
                "start_line": candidate.start_line,
                "end_line": candidate.end_line,
                "content": candidate.content,
                "scores": {
                    "keyword_rank": candidate.keyword_rank,
                    "vector_similarity": candidate.vector_score,
                    "rrf": candidate.rrf_score,
                    "rerank": candidate.rerank_score,
                },
            }
            for candidate in result.candidates
        ],
        "trace": result.trace,
        "latency_ms": result.latency_ms,
        "token_count": result.token_count,
    }
