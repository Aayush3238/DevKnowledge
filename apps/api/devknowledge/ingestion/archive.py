"""Safe in-memory tarball extraction. Repository content is never written to disk or executed."""

from __future__ import annotations

import hashlib
import io
import posixpath
import tarfile

from devknowledge.config import Settings
from devknowledge.ingestion.languages import detect_language, is_indexable
from devknowledge.ingestion.types import SourceFile


def extract_tarball(
    data: bytes,
    settings: Settings,
    path_filter: set[str] | None = None,
) -> tuple[list[SourceFile], list[dict[str, object]]]:
    """Return (indexable files, skipped file records).

    path_filter limits extraction to changed paths for incremental indexing; the
    full tarball is still downloaded in one request, but only those files are parsed
    and embedded.
    """

    files: list[SourceFile] = []
    skipped: list[dict[str, object]] = []

    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive:
            if not member.isfile() or member.issym() or member.islnk():
                continue
            path = posixpath.normpath(member.name)
            if path.startswith("/"):
                skipped.append({"path": path, "reason": "absolute_path", "size_bytes": member.size})
                continue
            path = path.lstrip("/")
            if path_filter is not None and path not in path_filter:
                continue
            indexable, reason = is_indexable(path, settings)
            if not indexable:
                skipped.append({"path": path, "reason": reason or "unknown", "size_bytes": member.size})
                continue
            if member.size > settings.max_file_bytes:
                skipped.append({"path": path, "reason": "too_large", "size_bytes": member.size})
                continue
            if len(files) >= settings.max_files_per_repo:
                skipped.append({"path": path, "reason": "file_limit", "size_bytes": member.size})
                continue
            handle = archive.extractfile(member)
            if handle is None:
                continue
            content = handle.read()
            if b"\x00" in content:
                skipped.append({"path": path, "reason": "binary", "size_bytes": member.size})
                continue
            try:
                content.decode("utf-8")
            except UnicodeDecodeError:
                skipped.append({"path": path, "reason": "non_utf8", "size_bytes": member.size})
                continue
            files.append(
                SourceFile(
                    path=path,
                    content=content,
                    language=detect_language(path),
                    size_bytes=len(content),
                    content_hash=hashlib.sha256(content).hexdigest(),
                )
            )
    return files, skipped
