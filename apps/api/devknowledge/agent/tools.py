"""Read-only investigation tools. All outputs are treated as untrusted data."""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.agent.errors import ToolNotAllowed
from devknowledge.ai.embeddings import EmbeddingProvider
from devknowledge.architecture import service as architecture_service
from devknowledge.config import Settings
from devknowledge.models.code import CodeChunk, CodeRelationship, CodeSymbol, RepositoryFile
from devknowledge.retrieval.service import retrieve

MAX_TOOL_OUTPUT = 8192

ALLOWED_TOOLS = (
    "search_code",
    "find_symbol",
    "find_references",
    "read_file",
    "trace_call",
    "inspect_dependencies",
    "list_routes",
)


def _wrap(data: dict[str, Any]) -> dict[str, Any]:
    """Explicitly mark repository-derived content as untrusted."""
    serialized = json.dumps(data, default=str)
    return {
        "data": data,
        "untrusted": f"<untrusted_tool_result>\n{serialized[:MAX_TOOL_OUTPUT]}\n</untrusted_tool_result>",
    }


def _safe_path(path: str) -> bool:
    return bool(path) and not path.startswith("/") and ".." not in path.split("/")


async def execute_tool(
    name: str,
    args: dict[str, Any],
    session: AsyncSession,
    *,
    repository_id: uuid.UUID,
    settings: Settings,
    embeddings: EmbeddingProvider,
) -> dict[str, Any]:
    if name not in ALLOWED_TOOLS:
        raise ToolNotAllowed()

    if name == "search_code":
        result = await retrieve(
            session,
            repository_id=repository_id,
            query=str(args.get("query", "")),
            settings=settings,
            provider=embeddings,
            mode=str(args.get("mode", "hybrid")),
            top_k=min(int(args.get("top_k", 5)), 10),
        )
        return _wrap({"results": [candidate.as_trace() for candidate in result.candidates]})

    if name == "find_symbol":
        query = str(args.get("name", ""))
        rows = (
            (
                await session.execute(
                    select(CodeSymbol)
                    .where(
                        CodeSymbol.repository_id == repository_id,
                        or_(CodeSymbol.name.ilike(f"%{query}%"), CodeSymbol.qualified_name.ilike(f"%{query}%")),
                    )
                    .limit(20)
                )
            )
            .scalars()
            .all()
        )
        return _wrap(
            {
                "symbols": [
                    {
                        "id": str(row.id),
                        "name": row.name,
                        "qualified_name": row.qualified_name,
                        "kind": row.kind,
                        "lines": [row.start_line, row.end_line],
                    }
                    for row in rows
                ]
            }
        )

    if name == "find_references":
        symbol_id = uuid.UUID(str(args.get("symbol_id", "")))
        rows = (
            (
                await session.execute(
                    select(CodeSymbol)
                    .join(CodeRelationship, CodeRelationship.source_symbol_id == CodeSymbol.id)
                    .where(
                        CodeRelationship.target_symbol_id == symbol_id,
                        CodeSymbol.repository_id == repository_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        return _wrap({"references": [{"id": str(row.id), "name": row.name} for row in rows]})

    if name == "read_file":
        path = str(args.get("path", ""))
        if not _safe_path(path):
            return _wrap({"error": "unsafe_path"})
        file = await session.scalar(
            select(RepositoryFile).where(
                RepositoryFile.repository_id == repository_id,
                RepositoryFile.path == path,
                RepositoryFile.status == "active",
            )
        )
        if file is None:
            return _wrap({"error": "file_not_found"})
        start = int(args.get("start_line", 1))
        end = int(args.get("end_line", start + 80))
        chunks = (
            (
                await session.execute(
                    select(CodeChunk).where(
                        CodeChunk.repository_id == repository_id,
                        CodeChunk.file_id == file.id,
                        CodeChunk.end_line >= start,
                        CodeChunk.start_line <= end,
                    )
                )
            )
            .scalars()
            .all()
        )
        return _wrap(
            {
                "path": path,
                "chunks": [
                    {
                        "lines": [row.start_line, row.end_line],
                        "symbol": row.symbol_name,
                        "content": row.content[:MAX_TOOL_OUTPUT],
                    }
                    for row in chunks
                ],
            }
        )

    if name == "trace_call":
        symbol_id = uuid.UUID(str(args.get("symbol_id", "")))
        return _wrap(await architecture_service.flow(session, repository_id, symbol_id))

    if name == "inspect_dependencies":
        return _wrap(
            await architecture_service.graph(
                session, repository_id, root=args.get("root"), depth=min(int(args.get("depth", 2)), 3)
            )
        )

    # list_routes
    return _wrap(await architecture_service.endpoints(session, repository_id, str(args.get("query", "")) or None))


__all__ = ["ALLOWED_TOOLS", "execute_tool"]
