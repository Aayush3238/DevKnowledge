"""Conversation routes with SSE answer streaming."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.ai.answers import Answer
from devknowledge.ai.embeddings import EmbeddingProvider, build_embedding_provider
from devknowledge.ai.llm import LLMProvider, build_llm_provider
from devknowledge.auth.dependencies import current_user
from devknowledge.config import Settings
from devknowledge.models.chat import Conversation, Message
from devknowledge.models.identity import User
from devknowledge.repositories.service import get_for_workspace
from devknowledge.retrieval.types import RetrievalResult
from devknowledge.shared.dependencies import get_session, get_settings
from devknowledge.shared.rate_limit import limit_ai_action
from devknowledge.workspaces.service import require_workspace

from . import service
from .schemas import ConversationCreate, ConversationResponse, MessageRequest, MessageResponse

router = APIRouter(tags=["chat"])


def _conversation_response(conversation: Conversation) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        repository_id=conversation.repository_id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _message_response(message: Message) -> MessageResponse:
    return MessageResponse(
        id=message.id,
        role=message.role,
        content=message.content,
        claims=message.claims,
        citations=message.citations,
        retrieval_trace=message.retrieval_trace,
        created_at=message.created_at,
    )


def _providers(
    settings: Settings,
    embeddings: EmbeddingProvider | None = None,
    llm: LLMProvider | None = None,
) -> tuple[EmbeddingProvider, LLMProvider]:
    return build_embedding_provider(settings, embeddings), build_llm_provider(settings, llm)


@router.post(
    "/repositories/{repository_id}/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    repository_id: uuid.UUID,
    payload: ConversationCreate,
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> ConversationResponse:
    await require_workspace(session, workspace_id, user.id)
    await get_for_workspace(session, workspace_id, repository_id)
    conversation = await service.create_conversation(session, repository_id, user.id, payload.title)
    return _conversation_response(conversation)


@router.get(
    "/repositories/{repository_id}/conversations",
    response_model=list[ConversationResponse],
)
async def list_conversations(
    repository_id: uuid.UUID,
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ConversationResponse]:
    await require_workspace(session, workspace_id, user.id)
    await get_for_workspace(session, workspace_id, repository_id)
    return [_conversation_response(item) for item in await service.list_conversations(session, repository_id, user.id)]


@router.get("/conversations/{conversation_id}", response_model=list[MessageResponse])
async def get_messages(
    conversation_id: uuid.UUID,
    repository_id: uuid.UUID = Query(...),
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[MessageResponse]:
    await require_workspace(session, workspace_id, user.id)
    await get_for_workspace(session, workspace_id, repository_id)
    conversation = await service.get_conversation(session, conversation_id, repository_id, user.id)
    return [_message_response(message) for message in await service.list_messages(session, conversation.id)]


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID,
    repository_id: uuid.UUID = Query(...),
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    await require_workspace(session, workspace_id, user.id)
    await get_for_workspace(session, workspace_id, repository_id)
    conversation = await service.get_conversation(session, conversation_id, repository_id, user.id)
    await session.delete(conversation)
    await session.commit()


async def _answer(
    conversation_id: uuid.UUID,
    repository_id: uuid.UUID,
    workspace_id: uuid.UUID,
    user: User,
    session: AsyncSession,
    settings: Settings,
    payload: MessageRequest,
    embeddings: EmbeddingProvider | None,
    llm: LLMProvider | None,
) -> tuple[Answer, RetrievalResult, Message | None]:
    await require_workspace(session, workspace_id, user.id)
    await get_for_workspace(session, workspace_id, repository_id)
    conversation = await service.get_conversation(session, conversation_id, repository_id, user.id)
    embedding_provider, llm_provider = _providers(settings, embeddings, llm)
    answer, result = await service.answer_question(
        session,
        conversation=conversation,
        question=payload.content,
        settings=settings,
        embeddings=embedding_provider,
        llm=llm_provider,
        top_k=payload.top_k,
        mode=payload.mode,
        rerank=payload.rerank,
    )
    last_message = (
        await session.execute(
            select(Message)
            .where(Message.conversation_id == conversation.id, Message.role == "assistant")
            .order_by(Message.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return answer, result, last_message


@router.post("/conversations/{conversation_id}/messages/sync")
async def post_message_sync(
    conversation_id: uuid.UUID,
    payload: MessageRequest,
    repository_id: uuid.UUID = Query(...),
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    _rate: None = Depends(limit_ai_action),
) -> dict[str, object]:
    answer, result, message = await _answer(
        conversation_id, repository_id, workspace_id, user, session, settings, payload, None, None
    )
    return {
        "answer": answer.as_dict(),
        "retrieval": result.trace,
        "message_id": str(message.id) if message else None,
    }


@router.post("/conversations/{conversation_id}/messages")
async def post_message(
    conversation_id: uuid.UUID,
    payload: MessageRequest,
    repository_id: uuid.UUID = Query(...),
    workspace_id: uuid.UUID = Query(...),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    _rate: None = Depends(limit_ai_action),
) -> StreamingResponse:
    answer, result, message = await _answer(
        conversation_id, repository_id, workspace_id, user, session, settings, payload, None, None
    )

    async def stream() -> AsyncIterator[str]:
        yield f"event: status\ndata: {json.dumps({'phase': 'retrieving'})}\n\n"
        yield f"event: sources\ndata: {json.dumps({'citations': answer.citations})}\n\n"
        for offset in range(0, len(answer.content), 80):
            chunk = answer.content[offset : offset + 80]
            yield f"event: delta\ndata: {json.dumps({'text': chunk})}\n\n"
        yield f"event: answer\ndata: {json.dumps(answer.as_dict())}\n\n"
        yield f"event: trace\ndata: {json.dumps({'retrieval': result.trace, 'tokens': answer.token_usage})}\n\n"
        yield f"event: done\ndata: {json.dumps({'message_id': str(message.id) if message else None})}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")
