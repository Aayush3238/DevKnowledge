"""Conversation persistence and the grounded answer workflow."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.ai.answers import Answer, validate_answer
from devknowledge.ai.embeddings import EmbeddingProvider
from devknowledge.ai.llm import LLMProvider
from devknowledge.config import Settings
from devknowledge.models.chat import Conversation, Message
from devknowledge.retrieval.service import retrieve
from devknowledge.retrieval.types import RetrievalResult

from .errors import ConversationNotFound


async def create_conversation(
    session: AsyncSession, repository_id: uuid.UUID, user_id: uuid.UUID, title: str | None
) -> Conversation:
    conversation = Conversation(
        repository_id=repository_id,
        user_id=user_id,
        title=(title or "New conversation")[:200],
    )
    session.add(conversation)
    await session.commit()
    await session.refresh(conversation)
    return conversation


async def list_conversations(session: AsyncSession, repository_id: uuid.UUID, user_id: uuid.UUID) -> list[Conversation]:
    result = await session.execute(
        select(Conversation)
        .where(
            Conversation.repository_id == repository_id,
            Conversation.user_id == user_id,
            Conversation.archived_at.is_(None),
        )
        .order_by(Conversation.updated_at.desc())
    )
    return list(result.scalars().all())


async def get_conversation(
    session: AsyncSession, conversation_id: uuid.UUID, repository_id: uuid.UUID, user_id: uuid.UUID
) -> Conversation:
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.repository_id == repository_id,
            Conversation.user_id == user_id,
        )
    )
    if conversation is None:
        raise ConversationNotFound()
    return conversation


async def list_messages(session: AsyncSession, conversation_id: uuid.UUID) -> list[Message]:
    result = await session.execute(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at.asc())
    )
    return list(result.scalars().all())


async def answer_question(
    session: AsyncSession,
    *,
    conversation: Conversation,
    question: str,
    settings: Settings,
    embeddings: EmbeddingProvider,
    llm: LLMProvider,
    top_k: int = 8,
    mode: str = "hybrid",
    rerank: bool = True,
) -> tuple[Answer, RetrievalResult]:
    history = [
        {"role": message.role, "content": message.content}
        for message in (await list_messages(session, conversation.id))[-10:]
    ]
    result = await retrieve(
        session,
        repository_id=conversation.repository_id,
        query=question,
        settings=settings,
        provider=embeddings,
        mode=mode,
        top_k=top_k,
        rerank=rerank,
    )
    answer = validate_answer(await llm.generate(question, result.candidates, history), result.candidates)

    session.add(Message(conversation_id=conversation.id, role="user", content=question))
    session.add(
        Message(
            conversation_id=conversation.id,
            role="assistant",
            content=answer.content,
            claims={"claims": [claim.as_dict() for claim in answer.claims]},
            citations=answer.citations,
            retrieval_trace=result.trace,
            token_usage=answer.token_usage,
            model=llm.model_id,
        )
    )
    await session.commit()
    return answer, result
