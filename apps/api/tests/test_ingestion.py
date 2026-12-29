"""Ingestion stage tests: safe extraction, parsing, chunking, persistence and idempotency."""

from __future__ import annotations

import hashlib
import io
import tarfile
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.ai.embeddings import DeterministicEmbeddingProvider
from devknowledge.config import Settings
from devknowledge.ingestion.archive import extract_tarball
from devknowledge.ingestion.chunker import chunk_file
from devknowledge.ingestion.parser import parse_file
from devknowledge.ingestion.pipeline import index_repository
from devknowledge.ingestion.types import SourceFile
from devknowledge.models.code import ChunkEmbedding, CodeChunk, CodeSymbol, RepositoryFile
from devknowledge.models.identity import Repository, Workspace

PYTHON_SOURCE = b'''"""Sample module."""
import os
from collections import defaultdict


class Service:
    def run(self, value):
        return value + 1


def top_level(a, b):
    return a + b
'''

TYPESCRIPT_SOURCE = b"""import { helper } from "./helper";

export class AuthService {
  login(user: string) {
    return user;
  }
}

export function logout(): void {}
"""


def _source(path: str, content: bytes, language: str) -> SourceFile:
    return SourceFile(
        path=path,
        content=content,
        language=language,
        size_bytes=len(content),
        content_hash=hashlib.sha256(content).hexdigest(),
    )


def _tarball(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for path, content in entries.items():
            info = tarfile.TarInfo(path)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def test_tarball_extraction_filters_unsafe_and_irrelevant_files() -> None:
    data = _tarball(
        {
            "src/app.py": PYTHON_SOURCE,
            "node_modules/pkg/index.js": b"module.exports = 1;",
            "assets/logo.png": b"\x89PNG\x00\x00",
            "README.md": b"# Title\n\nBody text",
            "../escape.py": b"print('escape')",
        }
    )
    files, skipped = extract_tarball(data, Settings(environment="test"))
    assert sorted(file.path for file in files) == ["README.md", "src/app.py"]
    reasons = {item["reason"] for item in skipped}
    assert "excluded_directory" in reasons
    assert "excluded_file_pattern" in reasons
    assert "unsafe_path" in reasons or "excluded_file_pattern" in reasons


def test_tree_sitter_extracts_symbols_and_imports() -> None:
    parsed = parse_file(_source("src/app.py", PYTHON_SOURCE, "python"))
    names = {symbol.name for symbol in parsed.symbols}
    assert {"Service", "run", "top_level"} <= names
    assert any(symbol.kind == "class" for symbol in parsed.symbols)
    assert any(symbol.qualified_name == "Service.run" for symbol in parsed.symbols)
    assert any("collections" in entry.module for entry in parsed.imports)

    ts_parsed = parse_file(_source("src/auth.ts", TYPESCRIPT_SOURCE, "typescript"))
    assert {"AuthService", "login", "logout"} <= {symbol.name for symbol in ts_parsed.symbols}


def test_chunks_preserve_symbol_metadata_and_bounds() -> None:
    parsed = parse_file(_source("src/app.py", PYTHON_SOURCE, "python"))
    chunks = chunk_file(parsed, Settings(environment="test"))
    assert any(chunk.chunk_type == "file_summary" for chunk in chunks)
    symbols = [chunk for chunk in chunks if chunk.chunk_type == "symbol"]
    assert {chunk.symbol_name for chunk in symbols} >= {"Service", "top_level"}
    assert all(chunk.start_line >= 1 and chunk.end_line >= chunk.start_line for chunk in chunks)
    assert all(chunk.token_count > 0 for chunk in chunks)
    assert all(len(chunk.content) < 6_200 for chunk in chunks)


async def _seed_repository(session: AsyncSession) -> Repository:
    user_id = uuid.uuid4()
    workspace = Workspace(name="W", slug=f"w-{user_id.hex[:8]}", owner_user_id=user_id)
    session.add(workspace)
    await session.flush()
    repository = Repository(
        workspace_id=workspace.id,
        github_repo_id=9001,
        owner_login="octo",
        name="demo",
        full_name="octo/demo",
        default_branch="main",
        html_url="https://github.com/octo/demo",
        created_by=user_id,
    )
    session.add(repository)
    await session.commit()
    return repository


async def test_pipeline_is_idempotent_and_handles_changed_files(db_sessionmaker) -> None:
    settings = Settings(environment="test", embedding_batch_size=2)
    provider = DeterministicEmbeddingProvider(64)
    files = [_source("src/app.py", PYTHON_SOURCE, "python")]

    async with db_sessionmaker() as session:
        repository = await _seed_repository(session)
        first = await index_repository(
            session,
            repository_id=repository.id,
            commit_sha="sha1",
            files=files,
            settings=settings,
            provider=provider,
        )
        assert first.chunks_written > 0
        chunks_after_first = await session.scalar(select(func.count()).select_from(CodeChunk))
        embeddings_after_first = await session.scalar(select(func.count()).select_from(ChunkEmbedding))

        second = await index_repository(
            session,
            repository_id=repository.id,
            commit_sha="sha1",
            files=files,
            settings=settings,
            provider=provider,
        )
        assert second.files_unchanged == 1 and second.chunks_written == 0
        assert await session.scalar(select(func.count()).select_from(CodeChunk)) == chunks_after_first
        assert await session.scalar(select(func.count()).select_from(ChunkEmbedding)) == embeddings_after_first

        changed = [_source("src/app.py", PYTHON_SOURCE + b"\ndef extra():\n    return 3\n", "python")]
        await index_repository(
            session,
            repository_id=repository.id,
            commit_sha="sha2",
            files=changed,
            settings=settings,
            provider=provider,
        )
        symbols = (await session.scalars(select(CodeSymbol.name))).all()
        assert "extra" in symbols
        stale = await session.scalar(
            select(func.count()).select_from(RepositoryFile).where(RepositoryFile.commit_sha == "sha1")
        )
        assert stale == 0


async def test_unchanged_files_backfill_missing_embeddings(db_sessionmaker) -> None:
    settings = Settings(environment="test", embedding_batch_size=4)
    provider = DeterministicEmbeddingProvider(64)
    files = [_source("src/app.py", PYTHON_SOURCE, "python")]
    async with db_sessionmaker() as session:
        repository = await _seed_repository(session)
        await index_repository(
            session,
            repository_id=repository.id,
            commit_sha="sha1",
            files=files,
            settings=settings,
            provider=provider,
        )
        total = await session.scalar(select(func.count()).select_from(ChunkEmbedding))
        assert total and total > 0
        await session.execute(delete(ChunkEmbedding))
        await session.commit()

        # Same content hash -> unchanged file, but embeddings must be restored.
        await index_repository(
            session,
            repository_id=repository.id,
            commit_sha="sha1",
            files=files,
            settings=settings,
            provider=provider,
        )
        assert await session.scalar(select(func.count()).select_from(ChunkEmbedding)) == total
