"""Graph, tree, flow and impact analysis derived from indexed code entities."""

from __future__ import annotations

import posixpath
import re
import uuid
from collections import defaultdict, deque

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.architecture.errors import SymbolNotFound
from devknowledge.models.code import ApiEndpoint, CodeChunk, CodeRelationship, CodeSymbol, RepositoryFile

_CALL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(")


async def _load(
    session: AsyncSession, repository_id: uuid.UUID
) -> tuple[list[RepositoryFile], list[CodeSymbol], list[CodeRelationship], list[CodeChunk]]:
    files = (
        (
            await session.execute(
                select(RepositoryFile).where(
                    RepositoryFile.repository_id == repository_id,
                    RepositoryFile.status == "active",
                )
            )
        )
        .scalars()
        .all()
    )
    symbols = (
        (await session.execute(select(CodeSymbol).where(CodeSymbol.repository_id == repository_id))).scalars().all()
    )
    relationships = (
        (await session.execute(select(CodeRelationship).where(CodeRelationship.repository_id == repository_id)))
        .scalars()
        .all()
    )
    chunks = (await session.execute(select(CodeChunk).where(CodeChunk.repository_id == repository_id))).scalars().all()
    return list(files), list(symbols), list(relationships), list(chunks)


def _symbol_id(value: object) -> str:
    return f"symbol:{value}"


def _file_id(value: object) -> str:
    return f"file:{value}"


async def overview(session: AsyncSession, repository_id: uuid.UUID) -> dict[str, object]:
    files, symbols, relationships, _chunks = await _load(session, repository_id)
    languages: dict[str, int] = defaultdict(int)
    for file in files:
        languages[file.language or "unknown"] += 1
    by_file: dict[str, int] = defaultdict(int)
    for symbol in symbols:
        by_file[str(symbol.file_id)] += 1
    important = sorted(files, key=lambda file: by_file.get(str(file.id), 0), reverse=True)[:10]
    return {
        "files": len(files),
        "symbols": len(symbols),
        "relationships": len(relationships),
        "languages": dict(languages),
        "key_files": [
            {"path": file.path, "language": file.language, "symbols": by_file.get(str(file.id), 0)}
            for file in important
        ],
    }


async def tree(session: AsyncSession, repository_id: uuid.UUID) -> dict[str, object]:
    files, symbols, _relationships, _chunks = await _load(session, repository_id)
    counts: dict[str, int] = defaultdict(int)
    for symbol in symbols:
        file = next((item for item in files if item.id == symbol.file_id), None)
        if file:
            counts[file.path] += 1
    nodes = [
        {
            "path": file.path,
            "name": posixpath.basename(file.path),
            "directory": posixpath.dirname(file.path),
            "language": file.language,
            "symbols": counts.get(file.path, 0),
        }
        for file in sorted(files, key=lambda item: item.path)
    ]
    return {"nodes": nodes}


def _inferred_calls(symbols: list[CodeSymbol], chunks: list[CodeChunk]) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Derive call edges by scanning symbol bodies for known symbol names (no code execution)."""
    known: dict[str, uuid.UUID] = {}
    for symbol in symbols:
        known.setdefault(symbol.name.lower(), symbol.id)
    edges: list[tuple[uuid.UUID, uuid.UUID]] = []
    for chunk in chunks:
        caller = known.get((chunk.symbol_name or "").lower())
        if caller is None:
            continue
        for match in _CALL_RE.findall(chunk.content):
            target = known.get(match.lower())
            if target is not None and target != caller:
                edges.append((caller, target))
    return edges


async def graph(
    session: AsyncSession,
    repository_id: uuid.UUID,
    *,
    root: str | None = None,
    depth: int = 2,
    types: set[str] | None = None,
) -> dict[str, object]:
    files, symbols, relationships, chunks = await _load(session, repository_id)
    file_map = {str(file.id): file for file in files}
    symbol_map = {str(symbol.id): symbol for symbol in symbols}
    nodes: dict[str, dict[str, object]] = {}
    edges: dict[str, dict[str, object]] = {}

    def add_file(file_id: object) -> str:
        key = _file_id(file_id)
        file = file_map.get(str(file_id))
        if key not in nodes and file is not None:
            nodes[key] = {
                "id": key,
                "type": "file",
                "label": posixpath.basename(file.path),
                "path": file.path,
            }
        return key

    def add_symbol(symbol_id: object) -> str:
        key = _symbol_id(symbol_id)
        symbol = symbol_map.get(str(symbol_id))
        if key not in nodes and symbol is not None:
            owner = file_map.get(str(symbol.file_id))
            nodes[key] = {
                "id": key,
                "type": "symbol",
                "label": symbol.name,
                "path": getattr(owner, "path", ""),
                "symbol_type": symbol.kind,
            }
            add_file(symbol.file_id)
        return key

    for symbol in symbols:
        add_symbol(symbol.id)
        edges[f"defines:{symbol.id}"] = {
            "id": f"defines:{symbol.id}",
            "source": _file_id(symbol.file_id),
            "target": _symbol_id(symbol.id),
            "type": "defines",
            "confidence": 1.0,
        }

    for relation in relationships:
        if relation.source_symbol_id and relation.target_symbol_id:
            source, target = add_symbol(relation.source_symbol_id), add_symbol(relation.target_symbol_id)
        elif relation.source_file_id and relation.target_file_id:
            source, target = add_file(relation.source_file_id), add_file(relation.target_file_id)
        else:
            source = add_file(relation.source_file_id)
            target = (
                _file_id(relation.target_file_id) if relation.target_file_id else f"external:{relation.external_ref}"
            )
            if relation.external_ref and target not in nodes:
                nodes[target] = {"id": target, "type": "external", "label": relation.external_ref}
        key = str(relation.id)
        edges[key] = {
            "id": key,
            "source": source,
            "target": target,
            "type": relation.relationship_type,
            "confidence": relation.confidence,
        }

    for index, (caller, callee) in enumerate(_inferred_calls(symbols, chunks)):
        key = f"call:{index}:{caller}:{callee}"
        edges[key] = {
            "id": key,
            "source": add_symbol(caller),
            "target": add_symbol(callee),
            "type": "calls",
            "confidence": 0.6,
        }

    if root:
        allowed = _traverse(list(edges.values()), root, depth)
        nodes = {key: value for key, value in nodes.items() if key in allowed}
        edges = {
            key: value for key, value in edges.items() if value["source"] in allowed and value["target"] in allowed
        }
    if types:
        edges = {key: value for key, value in edges.items() if value["type"] in types}

    return {"nodes": list(nodes.values()), "edges": list(edges.values()), "truncated": False}


def _traverse(edges: list[dict[str, object]], root: str, depth: int) -> set[str]:
    adjacency: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        adjacency[str(edge["source"])].append(str(edge["target"]))
        adjacency[str(edge["target"])].append(str(edge["source"]))
    visited = {root}
    queue = deque([(root, 0)])
    while queue:
        current, level = queue.popleft()
        if level >= depth:
            continue
        for neighbor in adjacency.get(current, []):
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append((neighbor, level + 1))
    return visited


async def flow(
    session: AsyncSession, repository_id: uuid.UUID, symbol_id: uuid.UUID, max_depth: int = 4
) -> dict[str, object]:
    files, symbols, relationships, chunks = await _load(session, repository_id)
    symbol = next((item for item in symbols if item.id == symbol_id), None)
    if symbol is None:
        raise SymbolNotFound()
    edges: list[dict[str, object]] = [
        {
            "source": relation.source_symbol_id,
            "target": relation.target_symbol_id,
            "type": relation.relationship_type,
        }
        for relation in relationships
        if relation.source_symbol_id and relation.target_symbol_id
    ]
    edges += [
        {"source": caller, "target": target, "type": "calls"} for caller, target in _inferred_calls(symbols, chunks)
    ]
    adjacency: dict[str, list[dict[str, object]]] = defaultdict(list)
    for edge in edges:
        adjacency[str(edge["source"])].append(edge)
    names = {str(item.id): item.name for item in symbols}
    steps: list[dict[str, object]] = []
    queue = deque([(str(symbol_id), 0)])
    seen = {str(symbol_id)}
    while queue:
        current, level = queue.popleft()
        if level >= max_depth:
            continue
        for edge in adjacency.get(current, []):
            target = str(edge["target"])
            steps.append(
                {
                    "from": names.get(current, current),
                    "to": names.get(target, target),
                    "type": edge["type"],
                    "depth": level + 1,
                }
            )
            if target not in seen:
                seen.add(target)
                queue.append((target, level + 1))
    return {"root": symbol.name, "steps": steps}


async def impact(
    session: AsyncSession, repository_id: uuid.UUID, symbol_id: uuid.UUID, max_depth: int = 3
) -> dict[str, object]:
    files, symbols, relationships, chunks = await _load(session, repository_id)
    symbol = next((item for item in symbols if item.id == symbol_id), None)
    if symbol is None:
        raise SymbolNotFound()
    reverse: dict[str, list[str]] = defaultdict(list)
    for relation in relationships:
        if relation.target_symbol_id:
            reverse[str(relation.target_symbol_id)].append(str(relation.source_symbol_id))
    for caller, target in _inferred_calls(symbols, chunks):
        reverse[str(target)].append(str(caller))
    queue = deque([(str(symbol_id), 0)])
    seen = {str(symbol_id)}
    affected_symbols: list[str] = []
    while queue:
        current, level = queue.popleft()
        if level >= max_depth:
            continue
        for parent in reverse.get(current, []):
            if parent not in seen:
                seen.add(parent)
                affected_symbols.append(parent)
                queue.append((parent, level + 1))
    names = {str(item.id): item.name for item in symbols}
    paths = sorted(
        {
            file.path
            for file in files
            if any(str(item.file_id) == str(file.id) and str(item.id) in seen for item in symbols)
        }
    )
    return {
        "symbol": symbol.name,
        "affected_symbols": [names.get(item, item) for item in affected_symbols],
        "affected_files": paths,
    }


async def endpoints(session: AsyncSession, repository_id: uuid.UUID, query: str | None = None) -> dict[str, object]:
    rows = (
        (await session.execute(select(ApiEndpoint).where(ApiEndpoint.repository_id == repository_id))).scalars().all()
    )
    items = [
        {
            "id": str(row.id),
            "method": row.http_method,
            "path": row.route_path,
            "handler": row.handler_name,
            "framework": row.framework,
        }
        for row in rows
        if not query or query.lower() in row.route_path.lower()
    ]
    return {"items": items}
