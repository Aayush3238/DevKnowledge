"""Value objects passed between ingestion stages."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SourceFile:
    path: str
    content: bytes
    language: str | None
    size_bytes: int
    content_hash: str


@dataclass(frozen=True)
class SymbolInfo:
    name: str
    qualified_name: str
    kind: str
    start_line: int
    end_line: int
    signature: str
    parent_name: str | None = None


@dataclass(frozen=True)
class ImportInfo:
    raw: str
    module: str


@dataclass
class ParsedFile:
    file: SourceFile
    symbols: list[SymbolInfo] = field(default_factory=list)
    imports: list[ImportInfo] = field(default_factory=list)
    parse_errors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CodeChunk:
    file_path: str
    chunk_type: str
    symbol_name: str | None
    symbol_type: str | None
    start_line: int
    end_line: int
    content: str
    token_count: int
    imports: list[str]
    content_hash: str
