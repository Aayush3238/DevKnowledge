"""PR blast-radius analysis: diff -> changed symbols -> reverse dependencies -> potential breaks."""

from __future__ import annotations

import re
import uuid
from collections import defaultdict, deque

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from devknowledge.architecture.service import _inferred_calls
from devknowledge.config import Settings
from devknowledge.github.client import GitHubClient, PullRequestDiff
from devknowledge.models.code import ApiEndpoint, CodeChunk, CodeRelationship, CodeSymbol, RepositoryFile

_DECL_PATTERNS = (
    re.compile(r"^\s*(?:async\s+)?(?:def|class)\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:export\s+)?interface\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*func\s+(?:\([^)]*\)\s+)?([A-Za-z_]\w*)"),
    re.compile(r"^\s*(?:public|private|protected|static)\s+[\w<>\[\],\s]+\s+([A-Za-z_]\w*)\s*\("),
    re.compile(r"^\s*(?:const|let|var)\s+([A-Za-z_]\w*)\s*=\s*(?:async\s*)?\("),
)


def _symbols_from_patch(patch: str, sign: str) -> set[str]:
    names: set[str] = set()
    for line in patch.splitlines():
        if not line.startswith(sign) or line.startswith(("+++", "---")):
            continue
        body = line[1:]
        for pattern in _DECL_PATTERNS:
            match = pattern.match(body)
            if match:
                names.add(match.group(1))
                break
    return names


async def analyze_pr_impact(
    session: AsyncSession,
    *,
    repository_id: uuid.UUID,
    owner: str,
    name: str,
    pr_number: int,
    token: str,
    settings: Settings,
    client: GitHubClient | None = None,
) -> dict[str, object]:
    github = client or GitHubClient(settings)
    try:
        diff: PullRequestDiff = await github.get_pull_request_diff(token, owner, name, pr_number)
    finally:
        if client is None:
            await github.aclose()

    changed_paths = {file.path for file in diff.files if file.path}
    removed_paths = {file.path for file in diff.files if file.status == "removed"}
    added_symbols: set[str] = set()
    removed_symbols: set[str] = set()
    for file in diff.files:
        added_symbols.update(_symbols_from_patch(file.patch, "+"))
        removed_symbols.update(_symbols_from_patch(file.patch, "-"))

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
    file_by_path = {row.path: row for row in files}
    file_ids_by_path = {path: row.id for path, row in file_by_path.items()}
    changed_file_ids = {file_ids_by_path[path] for path in changed_paths if path in file_ids_by_path}

    symbols = (
        (await session.execute(select(CodeSymbol).where(CodeSymbol.repository_id == repository_id))).scalars().all()
    )
    chunks = (await session.execute(select(CodeChunk).where(CodeChunk.repository_id == repository_id))).scalars().all()
    relationships = (
        (await session.execute(select(CodeRelationship).where(CodeRelationship.repository_id == repository_id)))
        .scalars()
        .all()
    )

    reverse: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for relation in relationships:
        if relation.source_symbol_id and relation.target_symbol_id:
            reverse[relation.target_symbol_id].add(relation.source_symbol_id)
    for caller, callee in _inferred_calls(list(symbols), list(chunks)):
        reverse[callee].add(caller)

    symbol_by_id = {row.id: row for row in symbols}
    path_by_file = {row.id: row.path for row in files}
    path_by_symbol = {row.id: path_by_file[row.file_id] for row in symbols if row.file_id in path_by_file}
    decl_names = added_symbols | removed_symbols
    seed_ids = {row.id for row in symbols if row.file_id in changed_file_ids or row.name in decl_names}

    affected: dict[uuid.UUID, int] = {}
    queue = deque((symbol_id, 0) for symbol_id in seed_ids)
    while queue:
        current, depth = queue.popleft()
        if depth >= 3 or current in affected:
            continue
        affected[current] = depth
        for parent in reverse.get(current, set()):
            if parent not in affected:
                queue.append((parent, depth + 1))

    affected_symbols = [
        {"name": symbol_by_id[sid].name, "kind": symbol_by_id[sid].kind, "depth": depth}
        for sid, depth in sorted(affected.items(), key=lambda item: item[1])
        if sid in symbol_by_id
    ]
    affected_files = sorted({path_by_symbol[sid] for sid in affected if sid in path_by_symbol})

    potential_breaks: list[dict[str, object]] = []
    removed_ids = {
        row.id for row in symbols if row.name in removed_symbols or (path_by_symbol.get(row.id) in removed_paths)
    }
    for sid in removed_ids:
        callers = sorted({symbol_by_id[p].name for p in reverse.get(sid, set()) if p in symbol_by_id})
        if callers:
            potential_breaks.append(
                {
                    "severity": "high",
                    "reason": "Removed or renamed symbol still has inbound references",
                    "symbol": symbol_by_id[sid].name,
                    "referenced_by": callers[:10],
                }
            )

    for relation in relationships:
        if (
            relation.relationship_type == "imports"
            and relation.target_file_id
            in {file_ids_by_path[path] for path in changed_paths if path in file_ids_by_path}
            and relation.source_file_id not in changed_file_ids
        ):
            source_path = next((row.path for row in files if row.id == relation.source_file_id), None)
            if source_path:
                potential_breaks.append(
                    {
                        "severity": "medium",
                        "reason": "Importing file outside the PR depends on a changed module",
                        "symbol": source_path,
                        "referenced_by": sorted(changed_paths)[:10],
                    }
                )

    endpoints = (
        (await session.execute(select(ApiEndpoint).where(ApiEndpoint.repository_id == repository_id))).scalars().all()
    )
    affected_endpoints = [
        {"method": row.http_method, "path": row.route_path, "handler": row.handler_name}
        for row in endpoints
        if row.file_id in changed_file_ids
    ]

    return {
        "pr_number": diff.number,
        "title": diff.title,
        "base_sha": diff.base_sha,
        "head_sha": diff.head_sha,
        "changed_files": sorted(changed_paths),
        "changed_symbols": {
            "added": sorted(added_symbols),
            "removed": sorted(removed_symbols),
        },
        "affected_symbols": affected_symbols[:40],
        "affected_files": affected_files[:40],
        "affected_endpoints": affected_endpoints[:20],
        "potential_breaks": potential_breaks[:20],
        "method": "PR patch symbol diff + persisted dependency graph (heuristic; verify with tests)",
    }
