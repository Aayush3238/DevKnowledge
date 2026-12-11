"""Structure-aware chunking: symbols first, line windows for oversized bodies, sections for docs/config."""

from __future__ import annotations

import hashlib
import re

from devknowledge.config import Settings
from devknowledge.ingestion.types import CodeChunk, ParsedFile

MAX_CHARS = 6_000  # ~1500 tokens at 4 chars/token; below Gemini's 2048 input limit
OVERLAP_LINES = 2
_KEY_RE = re.compile(r'^\s*"?([A-Za-z_][\w-]*)"?\s*[:=]')


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _hash(content: str, metadata: str) -> str:
    return hashlib.sha256(f"{metadata}\n{content}".encode()).hexdigest()


def _lines(file: ParsedFile) -> list[str]:
    return file.file.content.decode("utf-8", errors="replace").splitlines()


def _make_chunk(
    file: ParsedFile,
    content: str,
    chunk_type: str,
    start_line: int,
    end_line: int,
    symbol_name: str | None = None,
    symbol_type: str | None = None,
) -> CodeChunk:
    imports = [entry.raw for entry in file.imports]
    return CodeChunk(
        file_path=file.file.path,
        chunk_type=chunk_type,
        symbol_name=symbol_name,
        symbol_type=symbol_type,
        start_line=start_line,
        end_line=end_line,
        content=content,
        token_count=estimate_tokens(content),
        imports=imports,
        content_hash=_hash(content, f"{file.file.path}:{start_line}:{end_line}:{symbol_name or ''}"),
    )


def _window_chunks(
    file: ParsedFile,
    lines: list[str],
    start: int,
    end: int,
    symbol_name: str | None,
    symbol_type: str | None,
) -> list[CodeChunk]:
    chunks: list[CodeChunk] = []
    cursor = start
    while cursor <= end:
        stop = cursor
        length = 0
        while stop <= end and length < MAX_CHARS:
            length += len(lines[stop - 1]) + 1
            stop += 1
        stop = min(stop - 1, end)
        content = "\n".join(lines[cursor - 1 : stop])
        chunks.append(_make_chunk(file, content, "block", cursor, stop, symbol_name, symbol_type))
        if stop >= end:
            break
        cursor = max(stop - OVERLAP_LINES + 1, cursor + 1)
    return chunks


def _doc_or_config_chunks(file: ParsedFile, lines: list[str], settings: Settings) -> list[CodeChunk]:
    language = file.file.language
    chunks: list[CodeChunk] = []
    if language == "markdown":
        section_start = 1
        section_title = file.file.path
        for index, line in enumerate(lines, start=1):
            if line.startswith("#") and index != section_start:
                content = "\n".join(lines[section_start - 1 : index - 1]).strip()
                if content:
                    chunks.append(_make_chunk(file, content, "doc", section_start, index - 1, section_title, None))
                section_start = index
                section_title = line.lstrip("# ").strip() or file.file.path
        content = "\n".join(lines[section_start - 1 :]).strip()
        if content:
            chunks.append(_make_chunk(file, content, "doc", section_start, len(lines), section_title, None))
        return chunks

    # JSON / YAML: group by top-level-looking keys, with line windows as fallback.
    bucket_start = 1
    bucket_key = file.file.path
    for index, line in enumerate(lines, start=1):
        match = _KEY_RE.match(line)
        key = match.group(1) if match and not line.startswith((" ", "\t")) else None
        if key and index != bucket_start:
            content = "\n".join(lines[bucket_start - 1 : index - 1]).strip()
            if content:
                chunks.append(_make_chunk(file, content, "config_section", bucket_start, index - 1, bucket_key, None))
            bucket_start = index
            bucket_key = key
    return chunks + _window_chunks(file, lines, bucket_start, len(lines), bucket_key, None)


def chunk_file(file: ParsedFile, settings: Settings) -> list[CodeChunk]:
    lines = _lines(file)
    if not lines or not any(line.strip() for line in lines):
        return []

    if file.file.language in {"json", "markdown", "yaml"}:
        return _doc_or_config_chunks(file, lines, settings)

    chunks: list[CodeChunk] = []
    covered: set[int] = set()
    for symbol in file.symbols:
        start, end = symbol.start_line, min(symbol.end_line, len(lines))
        if start < 1 or end < start:
            continue
        covered.update(range(start, end + 1))
        body = "\n".join(lines[start - 1 : end])
        chunks.extend(
            _window_chunks(file, lines, start, end, symbol.name, symbol.kind)
            if len(body) > MAX_CHARS
            else [_make_chunk(file, body, "symbol", start, end, symbol.name, symbol.kind)]
        )

    if file.symbols:
        header = "\n".join(lines[: min(30, len(lines))])
        summary = (
            header
            + "\n\nSymbols:\n"
            + "\n".join(
                f"- {symbol.qualified_name} ({symbol.kind}) lines {symbol.start_line}-{symbol.end_line}"
                for symbol in file.symbols
            )
        )
        chunks.append(_make_chunk(file, summary[:MAX_CHARS], "file_summary", 1, min(30, len(lines)), None, None))
        return chunks

    # Source file with no recognised symbols: keep lines in bounded windows.
    return _window_chunks(file, lines, 1, len(lines), None, None)
