"""Code intelligence ORM models (matches 0002_code_intelligence)."""

from __future__ import annotations

import uuid
from datetime import datetime

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.orm import Mapped, mapped_column

from devknowledge.db.base import Base, TimestampMixin

from .identity import TEXT_ARRAY

EMBEDDING = sa.JSON().with_variant(Vector(768), "postgresql")


def _uuid() -> Mapped[uuid.UUID]:
    return mapped_column(sa.Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _repo_fk() -> Mapped[uuid.UUID]:
    return mapped_column(sa.Uuid(as_uuid=True), sa.ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False)


class EmbeddingProfile(Base):
    __tablename__ = "embedding_profiles"

    id: Mapped[uuid.UUID] = _uuid()
    name: Mapped[str] = mapped_column(sa.Text(), unique=True, nullable=False)
    provider: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    model: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    dimension: Mapped[int] = mapped_column(sa.Integer(), nullable=False)
    is_active: Mapped[bool] = mapped_column(sa.Boolean(), default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), default=sa.func.now(), nullable=False)


class RepositoryFile(Base, TimestampMixin):
    __tablename__ = "repository_files"

    id: Mapped[uuid.UUID] = _uuid()
    repository_id: Mapped[uuid.UUID] = _repo_fk()
    path: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    language: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    size_bytes: Mapped[int] = mapped_column(sa.BigInteger(), nullable=False)
    content_hash: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    commit_sha: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    is_indexable: Mapped[bool] = mapped_column(sa.Boolean(), default=True, nullable=False)
    skip_reason: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    status: Mapped[str] = mapped_column(
        sa.Enum("active", "deleted", name="file_status", native_enum=False),
        default="active",
        nullable=False,
    )
    last_indexed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)


class CodeChunk(Base, TimestampMixin):
    __tablename__ = "code_chunks"

    id: Mapped[uuid.UUID] = _uuid()
    repository_id: Mapped[uuid.UUID] = _repo_fk()
    file_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("repository_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    file_path: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    chunk_type: Mapped[str] = mapped_column(
        sa.Enum(
            "symbol",
            "block",
            "file_summary",
            "doc",
            "config_section",
            name="chunk_type",
            native_enum=False,
        ),
        nullable=False,
    )
    symbol_name: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    symbol_type: Mapped[str | None] = mapped_column(
        sa.Enum(
            "function",
            "class",
            "method",
            "module",
            "interface",
            "route",
            "model",
            "other",
            name="chunk_symbol_type",
            native_enum=False,
        ),
        nullable=True,
    )
    start_line: Mapped[int] = mapped_column(sa.Integer(), nullable=False)
    end_line: Mapped[int] = mapped_column(sa.Integer(), nullable=False)
    content: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    token_count: Mapped[int] = mapped_column(sa.Integer(), nullable=False)
    imports: Mapped[list[str]] = mapped_column(TEXT_ARRAY, default=list, nullable=False)
    commit_sha: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    content_hash: Mapped[str] = mapped_column(sa.String(64), nullable=False)


class ChunkEmbedding(Base):
    __tablename__ = "chunk_embeddings"

    chunk_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("code_chunks.id", ondelete="CASCADE"), primary_key=True
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("embedding_profiles.id"), primary_key=True
    )
    repository_id: Mapped[uuid.UUID] = _repo_fk()
    embedding: Mapped[list[float]] = mapped_column(EMBEDDING, nullable=False)
    embedded_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), default=sa.func.now(), nullable=False)


class CodeSymbol(Base):
    __tablename__ = "code_symbols"

    id: Mapped[uuid.UUID] = _uuid()
    repository_id: Mapped[uuid.UUID] = _repo_fk()
    file_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("repository_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    parent_symbol_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("code_symbols.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    qualified_name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    kind: Mapped[str] = mapped_column(
        sa.Enum(
            "function",
            "class",
            "method",
            "module",
            "interface",
            "route",
            "model",
            "other",
            name="chunk_symbol_type",
            native_enum=False,
        ),
        nullable=False,
    )
    signature: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    docstring: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    start_line: Mapped[int] = mapped_column(sa.Integer(), nullable=False)
    end_line: Mapped[int] = mapped_column(sa.Integer(), nullable=False)
    language: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    commit_sha: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), default=sa.func.now(), nullable=False)


class CodeRelationship(Base):
    __tablename__ = "code_relationships"
    __table_args__ = (
        sa.CheckConstraint(
            "(source_symbol_id IS NOT NULL AND target_symbol_id IS NOT NULL) OR (source_file_id IS NOT NULL)",
            name="ck_code_relationships_endpoints",
        ),
    )

    id: Mapped[uuid.UUID] = _uuid()
    repository_id: Mapped[uuid.UUID] = _repo_fk()
    source_symbol_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("code_symbols.id", ondelete="CASCADE"), nullable=True
    )
    target_symbol_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("code_symbols.id", ondelete="CASCADE"), nullable=True
    )
    source_file_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("repository_files.id", ondelete="CASCADE"),
        nullable=True,
    )
    target_file_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("repository_files.id", ondelete="CASCADE"),
        nullable=True,
    )
    external_ref: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    relationship_type: Mapped[str] = mapped_column(
        sa.Enum(
            "imports",
            "calls",
            "inherits",
            "implements",
            "contains",
            "defines",
            "uses_model",
            "exports",
            name="relationship_type",
            native_enum=False,
        ),
        nullable=False,
    )
    confidence: Mapped[float] = mapped_column(sa.Float(), default=0.8, nullable=False)
    commit_sha: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), default=sa.func.now(), nullable=False)


class ApiEndpoint(Base):
    __tablename__ = "api_endpoints"

    id: Mapped[uuid.UUID] = _uuid()
    repository_id: Mapped[uuid.UUID] = _repo_fk()
    file_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("repository_files.id", ondelete="CASCADE"),
        nullable=False,
    )
    symbol_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("code_symbols.id", ondelete="CASCADE"), nullable=True
    )
    http_method: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    route_path: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    handler_name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    framework: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    commit_sha: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), default=sa.func.now(), nullable=False)
