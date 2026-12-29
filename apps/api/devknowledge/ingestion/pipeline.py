"""Ingestion pipeline: parse -> persist files/symbols/chunks/relationships -> embed."""

from __future__ import annotations

import re
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.ai.embeddings import EmbeddingProvider
from devknowledge.config import Settings
from devknowledge.ingestion.chunker import chunk_file
from devknowledge.ingestion.parser import parse_file
from devknowledge.ingestion.types import ParsedFile, SourceFile
from devknowledge.models.code import (
    ApiEndpoint,
    ChunkEmbedding,
    CodeChunk,
    CodeRelationship,
    CodeSymbol,
    EmbeddingProfile,
    RepositoryFile,
)

ProgressCallback = Callable[[str, int, int], Awaitable[None]]
_ROUTE_RE = re.compile(r'@(?:app|router)\.(get|post|put|patch|delete)\(\s*["\']([^"\']+)["\']')
_METHOD_MAP = {"get": "GET", "post": "POST", "put": "PUT", "patch": "PATCH", "delete": "DELETE"}


@dataclass
class PipelineResult:
    files_seen: int = 0
    files_indexed: int = 0
    files_unchanged: int = 0
    chunks_written: int = 0
    symbols_written: int = 0
    relationships_written: int = 0
    skipped: list[dict[str, object]] = field(default_factory=list)
    parse_errors: list[str] = field(default_factory=list)


async def _noop(_stage: str, _done: int, _total: int) -> None:
    return None


async def _ensure_profile(session: AsyncSession, provider: EmbeddingProvider) -> EmbeddingProfile:
    profile = await session.scalar(select(EmbeddingProfile).where(EmbeddingProfile.name == provider.model_id))
    if profile is None:
        profile = EmbeddingProfile(
            name=provider.model_id,
            provider="gemini" if provider.model_id.startswith("gemini") else "local",
            model=provider.model_id,
            dimension=provider.dimension,
            is_active=await session.scalar(select(EmbeddingProfile.id).limit(1)) is None,
        )
        session.add(profile)
        await session.flush()
    return profile


async def _clear_file(session: AsyncSession, file_id: uuid.UUID) -> None:
    await session.execute(delete(ApiEndpoint).where(ApiEndpoint.file_id == file_id))
    await session.execute(delete(CodeRelationship).where(CodeRelationship.source_file_id == file_id))
    await session.execute(delete(CodeChunk).where(CodeChunk.file_id == file_id))
    await session.execute(delete(CodeSymbol).where(CodeSymbol.file_id == file_id))


async def _link_relationships(
    session: AsyncSession,
    repository_id: uuid.UUID,
    commit_sha: str,
    file_id: uuid.UUID,
    parsed: ParsedFile,
    symbol_ids: Mapping[str, uuid.UUID],
    path_to_file: Mapping[str, uuid.UUID],
) -> int:
    written = 0
    for parent_name, child_id in symbol_ids.items():
        if "." not in parent_name:
            continue
        parent = parent_name.rsplit(".", 1)[0]
        if parent in symbol_ids:
            session.add(
                CodeRelationship(
                    repository_id=repository_id,
                    source_symbol_id=symbol_ids[parent],
                    target_symbol_id=child_id,
                    relationship_type="contains",
                    confidence=1.0,
                    commit_sha=commit_sha,
                )
            )
            written += 1

    for entry in parsed.imports:
        module = entry.module.strip("./")
        target = path_to_file.get(module) or path_to_file.get(f"{module}.py") or path_to_file.get(f"{module}/index.ts")
        session.add(
            CodeRelationship(
                repository_id=repository_id,
                source_file_id=file_id,
                target_file_id=target,
                external_ref=None if target else entry.module,
                relationship_type="imports",
                confidence=0.9 if target else 0.5,
                commit_sha=commit_sha,
            )
        )
        written += 1
    return written


async def prune_files(session: AsyncSession, repository_id: uuid.UUID, paths: list[str]) -> int:
    """Mark deleted files and remove their derived chunks/symbols/relationships."""
    removed = 0
    for path in paths:
        record = await session.scalar(
            select(RepositoryFile).where(
                RepositoryFile.repository_id == repository_id,
                RepositoryFile.path == path,
            )
        )
        if record is None:
            continue
        await _clear_file(session, record.id)
        record.status = "deleted"
        removed += 1
    await session.commit()
    return removed


async def index_repository(
    session: AsyncSession,
    *,
    repository_id: uuid.UUID,
    commit_sha: str,
    files: list[SourceFile],
    settings: Settings,
    provider: EmbeddingProvider,
    skipped: list[dict[str, object]] | None = None,
    progress: ProgressCallback = _noop,
    replace_all: bool = True,
) -> PipelineResult:
    result = PipelineResult(files_seen=len(files), skipped=skipped or [])
    profile = await _ensure_profile(session, provider)
    seen_paths: set[str] = set()
    pending_chunks: list[tuple[str, uuid.UUID]] = []

    existing_files = {
        row.path: row
        for row in (await session.execute(select(RepositoryFile).where(RepositoryFile.repository_id == repository_id)))
        .scalars()
        .all()
    }
    path_to_file = {path.rsplit(".", 1)[0]: row.id for path, row in existing_files.items()}
    path_to_file.update({path: row.id for path, row in existing_files.items()})

    for index, source in enumerate(files, start=1):
        seen_paths.add(source.path)
        parsed = parse_file(source)
        result.parse_errors.extend(f"{source.path}: {error}" for error in parsed.parse_errors)
        record = existing_files.get(source.path)

        if record and record.content_hash == source.content_hash and record.status == "active":
            # Chunks already exist; backfill any missing embeddings (e.g. after a
            # previous run failed during embedding, or when switching profiles).
            chunk_rows = (
                (await session.execute(select(CodeChunk).where(CodeChunk.file_id == record.id))).scalars().all()
            )
            if chunk_rows:
                embedded = set(
                    (
                        await session.execute(
                            select(ChunkEmbedding.chunk_id).where(
                                ChunkEmbedding.chunk_id.in_([row.id for row in chunk_rows]),
                                ChunkEmbedding.profile_id == profile.id,
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                pending_chunks.extend((row.content, row.id) for row in chunk_rows if row.id not in embedded)
            result.files_unchanged += 1
            await progress("parse", index, len(files))
            continue

        if record is None:
            record = RepositoryFile(repository_id=repository_id, path=source.path)
            session.add(record)
        else:
            await _clear_file(session, record.id)
        record.language = source.language
        record.size_bytes = source.size_bytes
        record.content_hash = source.content_hash
        record.commit_sha = commit_sha
        record.is_indexable = True
        record.skip_reason = None
        record.status = "active"
        record.last_indexed_at = datetime.now(UTC)
        await session.flush()

        symbol_ids: dict[str, uuid.UUID] = {}
        for symbol in parsed.symbols:
            symbol_row = CodeSymbol(
                repository_id=repository_id,
                file_id=record.id,
                name=symbol.name,
                qualified_name=symbol.qualified_name,
                kind=symbol.kind,
                signature=symbol.signature[:500],
                start_line=symbol.start_line,
                end_line=symbol.end_line,
                language=source.language or "unknown",
                commit_sha=commit_sha,
            )
            session.add(symbol_row)
            await session.flush()
            symbol_ids[symbol.qualified_name] = symbol_row.id
            result.symbols_written += 1

        result.relationships_written += await _link_relationships(
            session, repository_id, commit_sha, record.id, parsed, symbol_ids, path_to_file
        )

        lines = source.content.decode("utf-8", errors="replace").splitlines()
        for method, route in _ROUTE_RE.findall("\n".join(lines)):
            handler = next(
                (name for name in symbol_ids if name in "\n".join(lines)),
                "handler",
            )
            session.add(
                ApiEndpoint(
                    repository_id=repository_id,
                    file_id=record.id,
                    http_method=_METHOD_MAP[method],
                    route_path=route,
                    handler_name=handler,
                    framework="python-decorator",
                    commit_sha=commit_sha,
                )
            )

        for chunk in chunk_file(parsed, settings):
            chunk_row = CodeChunk(
                repository_id=repository_id,
                file_id=record.id,
                file_path=chunk.file_path,
                chunk_type=chunk.chunk_type,
                symbol_name=chunk.symbol_name,
                symbol_type=chunk.symbol_type,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                content=chunk.content,
                token_count=chunk.token_count,
                imports=chunk.imports,
                commit_sha=commit_sha,
                content_hash=chunk.content_hash,
            )
            session.add(chunk_row)
            await session.flush()
            pending_chunks.append((chunk.content, chunk_row.id))
            result.chunks_written += 1

        await progress("parse", index, len(files))

    if replace_all:
        for path, stale_file in existing_files.items():
            if path not in seen_paths:
                stale_file.status = "deleted"
                await _clear_file(session, stale_file.id)

    await session.commit()

    batch_size = max(1, settings.embedding_batch_size)
    for offset in range(0, len(pending_chunks), batch_size):
        batch = pending_chunks[offset : offset + batch_size]
        vectors = await provider.embed_documents([content for content, _ in batch])
        for (_, chunk_id), vector in zip(batch, vectors, strict=True):
            session.add(
                ChunkEmbedding(
                    chunk_id=chunk_id,
                    profile_id=profile.id,
                    repository_id=repository_id,
                    embedding=[float(value) for value in vector],
                )
            )
        await session.commit()
        await progress("embed", min(offset + batch_size, len(pending_chunks)), len(pending_chunks))

    result.files_indexed = len(files) - result.files_unchanged
    return result
