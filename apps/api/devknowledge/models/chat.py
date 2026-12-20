"""Conversation and message ORM models (matches 0003_conversations)."""

from __future__ import annotations

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from devknowledge.db.base import Base, TimestampMixin

from .identity import JSON_DICT


def _uuid() -> Mapped[uuid.UUID]:
    return mapped_column(sa.Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)


class Conversation(Base, TimestampMixin):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = _uuid()
    repository_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(sa.Text(), default="New conversation", nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = _uuid()
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(
        sa.Enum("user", "assistant", "system", name="message_role", native_enum=False), nullable=False
    )
    content: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    claims: Mapped[dict[str, object] | None] = mapped_column(JSON_DICT, nullable=True)
    citations: Mapped[list[dict[str, object]] | None] = mapped_column(JSON_DICT, nullable=True)
    retrieval_trace: Mapped[dict[str, object] | None] = mapped_column(JSON_DICT, nullable=True)
    token_usage: Mapped[dict[str, object] | None] = mapped_column(JSON_DICT, nullable=True)
    model: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), default=sa.func.now(), nullable=False)
