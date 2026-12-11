"""Code intelligence tables: files, chunks, symbols, relationships, embeddings, routes.

Revision ID: 0002_code_intelligence
Revises: 0001_initial_schema
Create Date: 2026-12-11
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = "0002_code_intelligence"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None

EMBEDDING_DIMENSION = 768

ENUM_TYPES = {
    "chunk_type": ["symbol", "block", "file_summary", "doc", "config_section"],
    "chunk_symbol_type": [
        "function",
        "class",
        "method",
        "module",
        "interface",
        "route",
        "model",
        "other",
    ],
}

TABLES = (
    "api_endpoints",
    "code_relationships",
    "code_symbols",
    "chunk_embeddings",
    "code_chunks",
    "repository_files",
    "embedding_profiles",
)


def _enum(name: str) -> sa.Enum:
    return sa.Enum(*ENUM_TYPES[name], name=name, create_type=False)


def _uuid() -> sa.Column:
    return sa.Column(
        "id",
        postgresql.UUID(as_uuid=True),
        primary_key=True,
        server_default=sa.text("gen_random_uuid()"),
    )


def _created_at() -> sa.Column:
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def _updated_at() -> sa.Column:
    return sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    for name, labels in ENUM_TYPES.items():
        values = ", ".join(f"'{label}'" for label in labels)
        op.execute(f"CREATE TYPE {name} AS ENUM ({values})")
    op.execute("CREATE TYPE file_status AS ENUM ('active', 'deleted')")
    op.execute(
        "CREATE TYPE relationship_type AS ENUM "
        "('imports', 'calls', 'inherits', 'implements', 'contains', 'defines', 'uses_model', 'exports')"
    )

    op.create_table(
        "embedding_profiles",
        _uuid(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("dimension", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        _created_at(),
    )
    op.create_unique_constraint("uq_embedding_profiles_name", "embedding_profiles", ["name"])

    op.create_table(
        "repository_files",
        _uuid(),
        sa.Column(
            "repository_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("commit_sha", sa.Text(), nullable=False),
        sa.Column("is_indexable", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("skip_reason", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("active", "deleted", name="file_status", create_type=False),
            nullable=False,
            server_default="active",
        ),
        sa.Column("last_indexed_at", sa.DateTime(timezone=True), nullable=True),
        _created_at(),
        _updated_at(),
    )
    op.create_unique_constraint("uq_repository_files_repo_path", "repository_files", ["repository_id", "path"])
    op.create_index("ix_repository_files_repo_hash", "repository_files", ["repository_id", "content_hash"])
    op.create_index("ix_repository_files_repo_status", "repository_files", ["repository_id", "status"])
    op.execute("CREATE INDEX ix_repository_files_path_trgm ON repository_files USING gin (path gin_trgm_ops)")

    op.create_table(
        "code_chunks",
        _uuid(),
        sa.Column(
            "repository_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repository_files.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("chunk_type", _enum("chunk_type"), nullable=False),
        sa.Column("symbol_name", sa.Text(), nullable=True),
        sa.Column("symbol_type", _enum("chunk_symbol_type"), nullable=True),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("imports", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("commit_sha", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(
                "setweight(to_tsvector('english', coalesce(symbol_name, '')), 'A') || "
                "setweight(to_tsvector('english', coalesce(file_path, '')), 'B') || "
                "setweight(to_tsvector('english', coalesce(content, '')), 'C')",
                persisted=True,
            ),
            nullable=False,
        ),
        _created_at(),
        _updated_at(),
    )
    op.create_index("ix_code_chunks_search", "code_chunks", ["search_vector"], postgresql_using="gin")
    op.execute("CREATE INDEX ix_code_chunks_symbol_trgm ON code_chunks USING gin (symbol_name gin_trgm_ops)")
    op.create_index("ix_code_chunks_repo_file_lines", "code_chunks", ["repository_id", "file_id", "start_line"])
    op.create_index("ix_code_chunks_repo_hash", "code_chunks", ["repository_id", "content_hash"])

    op.create_table(
        "chunk_embeddings",
        sa.Column(
            "chunk_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("code_chunks.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "profile_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("embedding_profiles.id"),
            primary_key=True,
        ),
        sa.Column(
            "repository_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("embedding", Vector(EMBEDDING_DIMENSION), nullable=False),
        sa.Column("embedded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "ix_chunk_embeddings_vector",
        "chunk_embeddings",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.create_index("ix_chunk_embeddings_repo", "chunk_embeddings", ["repository_id"])

    op.create_table(
        "code_symbols",
        _uuid(),
        sa.Column(
            "repository_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repository_files.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "parent_symbol_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("code_symbols.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("qualified_name", sa.Text(), nullable=False),
        sa.Column("kind", _enum("chunk_symbol_type"), nullable=False),
        sa.Column("signature", sa.Text(), nullable=True),
        sa.Column("docstring", sa.Text(), nullable=True),
        sa.Column("start_line", sa.Integer(), nullable=False),
        sa.Column("end_line", sa.Integer(), nullable=False),
        sa.Column("language", sa.Text(), nullable=False),
        sa.Column("commit_sha", sa.Text(), nullable=False),
        _created_at(),
    )
    op.create_index("ix_code_symbols_repo_name", "code_symbols", ["repository_id", "name"])
    op.create_index("ix_code_symbols_file", "code_symbols", ["file_id"])
    op.create_index("ix_code_symbols_parent", "code_symbols", ["parent_symbol_id"])
    op.execute("CREATE INDEX ix_code_symbols_name_trgm ON code_symbols USING gin (name gin_trgm_ops)")

    op.create_table(
        "code_relationships",
        _uuid(),
        sa.Column(
            "repository_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_symbol_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("code_symbols.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "target_symbol_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("code_symbols.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "source_file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repository_files.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "target_file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repository_files.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("external_ref", sa.Text(), nullable=True),
        sa.Column(
            "relationship_type",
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
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.8"),
        sa.Column("commit_sha", sa.Text(), nullable=False),
        _created_at(),
    )
    op.create_check_constraint(
        "ck_code_relationships_endpoints",
        "code_relationships",
        "(source_symbol_id IS NOT NULL AND target_symbol_id IS NOT NULL) OR (source_file_id IS NOT NULL)",
    )
    op.create_index(
        "ix_code_relationships_repo_type",
        "code_relationships",
        ["repository_id", "relationship_type"],
    )
    op.create_index("ix_code_relationships_source_symbol", "code_relationships", ["source_symbol_id"])
    op.create_index("ix_code_relationships_target_symbol", "code_relationships", ["target_symbol_id"])
    op.create_index("ix_code_relationships_source_file", "code_relationships", ["source_file_id"])

    op.create_table(
        "api_endpoints",
        _uuid(),
        sa.Column(
            "repository_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "file_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("repository_files.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "symbol_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("code_symbols.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("http_method", sa.Text(), nullable=False),
        sa.Column("route_path", sa.Text(), nullable=False),
        sa.Column("handler_name", sa.Text(), nullable=False),
        sa.Column("framework", sa.Text(), nullable=True),
        sa.Column("commit_sha", sa.Text(), nullable=False),
        _created_at(),
    )
    op.create_unique_constraint(
        "uq_api_endpoints_repo_method_path_handler",
        "api_endpoints",
        ["repository_id", "http_method", "route_path", "handler_name"],
    )

    op.execute(
        "CREATE TRIGGER trg_repository_files_updated_at BEFORE UPDATE ON repository_files "
        "FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
    )
    op.execute(
        "CREATE TRIGGER trg_code_chunks_updated_at BEFORE UPDATE ON code_chunks "
        "FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_code_chunks_updated_at ON code_chunks")
    op.execute("DROP TRIGGER IF EXISTS trg_repository_files_updated_at ON repository_files")
    for table in TABLES:
        op.drop_table(table)
    for name in ("relationship_type", "file_status", *reversed(ENUM_TYPES)):
        op.execute(f"DROP TYPE {name}")
