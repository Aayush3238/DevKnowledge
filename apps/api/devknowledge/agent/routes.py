"""Investigation endpoints with bounded execution and step streaming."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.agent.service import investigate
from devknowledge.auth.dependencies import current_user
from devknowledge.config import Settings
from devknowledge.models.identity import User
from devknowledge.repositories.service import get_for_workspace
from devknowledge.shared.dependencies import get_session, get_settings
from devknowledge.shared.rate_limit import limit_ai_action
from devknowledge.workspaces.service import require_workspace

router = APIRouter(tags=["agent"])


class InvestigationRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)


async def _authorize(session: AsyncSession, workspace_id: uuid.UUID, repository_id: uuid.UUID, user: User) -> None:
    await require_workspace(session, workspace_id, user.id)
    await get_for_workspace(session, workspace_id, repository_id)


@router.post("/repositories/{repository_id}/investigations/sync")
async def investigate_sync(
    repository_id: uuid.UUID,
    payload: InvestigationRequest,
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    _rate: None = Depends(limit_ai_action),
) -> dict[str, object]:
    await _authorize(session, workspace_id, repository_id, user)
    result = await investigate(session, repository_id=repository_id, question=payload.question, settings=settings)
    return result.as_dict()


@router.post("/repositories/{repository_id}/investigations")
async def investigate_stream(
    repository_id: uuid.UUID,
    payload: InvestigationRequest,
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    _rate: None = Depends(limit_ai_action),
) -> StreamingResponse:
    await _authorize(session, workspace_id, repository_id, user)
    result = await investigate(session, repository_id=repository_id, question=payload.question, settings=settings)

    async def stream() -> AsyncIterator[str]:
        for step in result.steps:
            yield f"event: step\ndata: {json.dumps(step)}\n\n"
        if result.fallback:
            yield f"event: fallback\ndata: {json.dumps({'reason': result.unresolved})}\n\n"
        yield f"event: answer\ndata: {json.dumps(result.answer.as_dict() if result.answer else {})}\n\n"
        yield f"event: done\ndata: {json.dumps(result.budget)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")
