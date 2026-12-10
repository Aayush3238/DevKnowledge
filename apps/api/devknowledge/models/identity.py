"""Identity, workspace, repository and job models (matches 0001_initial_schema)."""

from __future__ import annotations

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, CITEXT, INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from devknowledge.db.base import Base, TimestampMixin

CI_TEXT = sa.String(collation="NOCASE").with_variant(CITEXT(), "postgresql")
JSON_DICT = sa.JSON().with_variant(JSONB(), "postgresql")
TEXT_ARRAY = sa.JSON().with_variant(ARRAY(sa.Text()), "postgresql")
IP_ADDRESS = sa.String().with_variant(INET(), "postgresql")


def _uuid_column() -> Mapped[uuid.UUID]:
    return mapped_column(sa.Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _fk(
    column: str, table: str, *, nullable: bool = False, cascade: bool = False
) -> Mapped[uuid.UUID]:
    return mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey(f"{table}.{column}", ondelete="CASCADE" if cascade else None),
        nullable=nullable,
    )


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_column()
    email: Mapped[str] = mapped_column(CI_TEXT, unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    github_id: Mapped[int | None] = mapped_column(sa.BigInteger(), unique=True, nullable=True)
    is_active: Mapped[bool] = mapped_column(sa.Boolean(), default=True, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True), nullable=True
    )


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = _uuid_column()
    user_id: Mapped[uuid.UUID] = _fk("id", "users", cascade=True)
    token_hash: Mapped[bytes] = mapped_column(
        sa.LargeBinary(), unique=True, index=True, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False, index=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(IP_ADDRESS, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), default=sa.func.now(), nullable=False
    )


class OAuthAccount(Base, TimestampMixin):
    __tablename__ = "oauth_accounts"
    __table_args__ = (sa.UniqueConstraint("provider", "provider_account_id"),)

    id: Mapped[uuid.UUID] = _uuid_column()
    user_id: Mapped[uuid.UUID] = _fk("id", "users", cascade=True)
    provider: Mapped[str] = mapped_column(
        sa.Enum("github", name="oauth_provider", native_enum=False), nullable=False
    )
    provider_account_id: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    access_token_enc: Mapped[bytes] = mapped_column(sa.LargeBinary(), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(TEXT_ARRAY, default=list, nullable=False)
    token_expires_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True), nullable=True
    )


class Workspace(Base, TimestampMixin):
    __tablename__ = "workspaces"

    id: Mapped[uuid.UUID] = _uuid_column()
    name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    slug: Mapped[str] = mapped_column(CI_TEXT, unique=True, index=True, nullable=False)
    owner_user_id: Mapped[uuid.UUID] = _fk("id", "users")


class WorkspaceMember(Base):
    __tablename__ = "workspace_members"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(
        sa.Enum("owner", "admin", "member", "viewer", name="workspace_role", native_enum=False),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), default=sa.func.now(), nullable=False
    )


class Repository(Base, TimestampMixin):
    __tablename__ = "repositories"
    __table_args__ = (sa.UniqueConstraint("workspace_id", "github_repo_id"),)

    id: Mapped[uuid.UUID] = _uuid_column()
    workspace_id: Mapped[uuid.UUID] = _fk("id", "workspaces", cascade=True)
    github_repo_id: Mapped[int] = mapped_column(sa.BigInteger(), nullable=False)
    owner_login: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    full_name: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    default_branch: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    description: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    html_url: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    is_private: Mapped[bool] = mapped_column(sa.Boolean(), default=False, nullable=False)
    status: Mapped[str] = mapped_column(
        sa.Enum(
            "connected",
            "indexing",
            "indexed",
            "stale",
            "failed",
            name="repo_status",
            native_enum=False,
        ),
        default="connected",
        nullable=False,
    )
    last_indexed_commit_sha: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    indexed_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID] = _fk("id", "users")
    deleted_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True), nullable=True, index=True
    )


class RepositoryConnection(Base):
    __tablename__ = "repository_connections"

    id: Mapped[uuid.UUID] = _uuid_column()
    repository_id: Mapped[uuid.UUID] = _fk("id", "repositories", cascade=True)
    provider: Mapped[str] = mapped_column(
        sa.Enum("github", name="oauth_provider", native_enum=False),
        default="github",
        nullable=False,
    )
    connection_type: Mapped[str] = mapped_column(
        sa.Enum("oauth", "github_app", "public", name="connection_type", native_enum=False),
        nullable=False,
    )
    oauth_account_id: Mapped[uuid.UUID | None] = _fk("id", "oauth_accounts", nullable=True)
    scopes: Mapped[list[str]] = mapped_column(TEXT_ARRAY, default=list, nullable=False)
    connected_by: Mapped[uuid.UUID] = _fk("id", "users")
    is_active: Mapped[bool] = mapped_column(sa.Boolean(), default=True, nullable=False)
    connected_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), default=sa.func.now(), nullable=False
    )
    disconnected_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True), nullable=True
    )


class IndexingJob(Base, TimestampMixin):
    __tablename__ = "indexing_jobs"

    id: Mapped[uuid.UUID] = _uuid_column()
    repository_id: Mapped[uuid.UUID] = _fk("id", "repositories", cascade=True)
    kind: Mapped[str] = mapped_column(
        sa.Enum("full", "incremental", "refresh", "reembed", name="job_kind", native_enum=False),
        nullable=False,
    )
    trigger: Mapped[str] = mapped_column(
        sa.Enum("manual", "webhook", "scheduled", name="job_trigger", native_enum=False),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        sa.Enum(
            "queued",
            "running",
            "succeeded",
            "failed",
            "dead_letter",
            "cancelled",
            name="job_status",
            native_enum=False,
        ),
        default="queued",
        nullable=False,
    )
    external_delivery_id: Mapped[str | None] = mapped_column(sa.Text(), unique=True, nullable=True)
    base_commit_sha: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    target_commit_sha: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    stage: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    files_added: Mapped[int] = mapped_column(sa.Integer(), default=0, nullable=False)
    files_modified: Mapped[int] = mapped_column(sa.Integer(), default=0, nullable=False)
    files_deleted: Mapped[int] = mapped_column(sa.Integer(), default=0, nullable=False)
    chunks_written: Mapped[int] = mapped_column(sa.Integer(), default=0, nullable=False)
    error: Mapped[dict[str, object] | None] = mapped_column(JSON_DICT, nullable=True)
    attempts: Mapped[int] = mapped_column(sa.Integer(), default=0, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = _uuid_column()
    actor_user_id: Mapped[uuid.UUID | None] = _fk("id", "users", nullable=True)
    action: Mapped[str] = mapped_column(sa.Text(), nullable=False)
    target_type: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    target_id: Mapped[str | None] = mapped_column(sa.Text(), nullable=True)
    # SQLAlchemy reserves the attribute name "metadata" for the table MetaData.
    extra: Mapped[dict[str, object]] = mapped_column(
        "metadata", JSON_DICT, default=dict, nullable=False
    )
    ip_address: Mapped[str | None] = mapped_column(IP_ADDRESS, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), default=sa.func.now(), nullable=False
    )
