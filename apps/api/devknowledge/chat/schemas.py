"""Conversation API contracts."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ConversationResponse(BaseModel):
    id: uuid.UUID
    repository_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class MessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    mode: str = Field(default="hybrid", pattern="^(semantic|keyword|hybrid)$")
    top_k: int = Field(default=8, ge=1, le=20)
    rerank: bool = True


class MessageResponse(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    claims: dict[str, object] | None = None
    citations: list[dict[str, object]] | None = None
    retrieval_trace: dict[str, object] | None = None
    created_at: datetime
