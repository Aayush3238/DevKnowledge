"""Evaluation ORM models (matches 0004_evaluation)."""

from __future__ import annotations

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from devknowledge.db.base import Base
from devknowledge.models.identity import JSON_DICT, TEXT_ARRAY


def _uuid() -> Mapped[uuid.UUID]:
    return mapped_column(sa.Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)


class EvalQuery(Base):
    __tablename__ = "eval_queries"

    id: Mapped[uuid.UUID] = _uuid()
    repository_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid(as_uuid=True), nullable=True)
    query: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    expected_files: Mapped[list[str]] = mapped_column(TEXT_ARRAY, default=list, nullable=False)
    expected_symbols: Mapped[list[str]] = mapped_column(TEXT_ARRAY, default=list, nullable=False)
    ground_truth_answer: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    category: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    difficulty: Mapped[str] = mapped_column(sa.Text(), default="medium", nullable=False)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), default=sa.func.now(), nullable=False)


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: Mapped[uuid.UUID] = _uuid()
    strategy: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    config: Mapped[dict[str, object]] = mapped_column(JSON_DICT, default=dict, nullable=False)
    metrics: Mapped[dict[str, object]] = mapped_column(JSON_DICT, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), default=sa.func.now(), nullable=False)


class EvalResult(Base):
    __tablename__ = "eval_results"

    id: Mapped[uuid.UUID] = _uuid()
    run_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False
    )
    query_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("eval_queries.id", ondelete="CASCADE"), nullable=False
    )
    retrieved_chunk_ids: Mapped[list[str]] = mapped_column(
        sa.JSON().with_variant(ARRAY(sa.Text()), "postgresql"), default=list, nullable=False
    )
    latency_ms: Mapped[int] = mapped_column(sa.Integer(), default=0, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(sa.Integer(), default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(sa.Integer(), default=0, nullable=False)
    precision_at_k: Mapped[float] = mapped_column(sa.Float(), default=0.0, nullable=False)
    recall_at_k: Mapped[float] = mapped_column(sa.Float(), default=0.0, nullable=False)
    mrr: Mapped[float] = mapped_column(sa.Float(), default=0.0, nullable=False)
    faithfulness: Mapped[float] = mapped_column(sa.Float(), default=0.0, nullable=False)
    citation_correctness: Mapped[float] = mapped_column(sa.Float(), default=0.0, nullable=False)
    context_relevance: Mapped[float] = mapped_column(sa.Float(), default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), default=sa.func.now(), nullable=False)
