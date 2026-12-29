"""CLI: python -m devknowledge.eval --output docs/eval-report.json [--live --repository-id UUID]"""

from __future__ import annotations

import argparse
import asyncio
import json
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from devknowledge.ai.embeddings import DeterministicEmbeddingProvider, build_embedding_provider
from devknowledge.ai.llm import build_llm_provider
from devknowledge.config import Settings
from devknowledge.db.base import Base
from devknowledge.eval.dataset import EVAL_CASES, EVAL_CASES_BY_REPO, STRATEGIES
from devknowledge.eval.runner import run_eval
from devknowledge.ingestion.pipeline import index_repository
from devknowledge.ingestion.types import SourceFile
from devknowledge.models import chat, code, identity  # noqa: F401

FIXTURE_SOURCE = b'''"""Evaluation fixture repository."""
import os
from collections import defaultdict


class Service:
    def run(self, value):
        return value + 1


def top_level(a, b):
    return a + b


def helper():
    return Service().run(2)
'''


def _file() -> SourceFile:
    import hashlib

    return SourceFile(
        path="src/app.py",
        content=FIXTURE_SOURCE,
        language="python",
        size_bytes=len(FIXTURE_SOURCE),
        content_hash=hashlib.sha256(FIXTURE_SOURCE).hexdigest(),
    )


async def _run(strategy_names: list[str] | None) -> dict[str, Any]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    settings = Settings(environment="test")
    provider = DeterministicEmbeddingProvider(64)
    strategies = tuple(strategy for strategy in STRATEGIES if not strategy_names or strategy["name"] in strategy_names)
    try:
        async with factory() as session:
            user_id = uuid.uuid4()
            workspace = identity.Workspace(name="Eval", slug=f"eval-{user_id.hex[:8]}", owner_user_id=user_id)
            session.add(workspace)
            await session.flush()
            repository = identity.Repository(
                workspace_id=workspace.id,
                github_repo_id=123456,
                owner_login="eval",
                name="fixture",
                full_name="eval/fixture",
                default_branch="main",
                html_url="https://github.com/eval/fixture",
                created_by=user_id,
            )
            session.add(repository)
            await session.commit()
            await index_repository(
                session,
                repository_id=repository.id,
                commit_sha="eval-fixture-v1",
                files=[_file()],
                settings=settings,
                provider=provider,
            )
            return await run_eval(
                session,
                repository_id=repository.id,
                settings=settings,
                provider=provider,
                strategies=strategies,
            )
    finally:
        await engine.dispose()


async def _run_live(repository_id: str, strategy_names: list[str] | None) -> dict[str, Any]:
    settings = Settings()
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    strategies = tuple(strategy for strategy in STRATEGIES if not strategy_names or strategy["name"] in strategy_names)
    try:
        async with factory() as session:
            repository = await session.get(identity.Repository, uuid.UUID(repository_id))
            if repository is None:
                raise ValueError(f"Repository {repository_id} not found")
            cases = EVAL_CASES_BY_REPO.get(repository.name.lower(), EVAL_CASES)
            return await run_eval(
                session,
                repository_id=repository.id,
                settings=settings,
                provider=build_embedding_provider(settings),
                llm=build_llm_provider(settings),
                cases=cases,
                strategies=strategies,
            )
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the reproducible retrieval/RAG evaluation")
    parser.add_argument("--output", default="docs/eval-report.json")
    parser.add_argument("--strategy", action="append", dest="strategies")
    parser.add_argument("--live", action="store_true", help="Evaluate an indexed repo in DATABASE_URL")
    parser.add_argument("--repository-id", help="Repository UUID for --live")
    args = parser.parse_args()

    if args.live:
        if not args.repository_id:
            parser.error("--repository-id is required with --live")
        report = asyncio.run(_run_live(args.repository_id, args.strategies))
    else:
        report = asyncio.run(_run(args.strategies))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Evaluation written to {output}")
    for name, payload in report["strategies"].items():
        print(f"  {name}: {payload['aggregate']}")


if __name__ == "__main__":
    main()
