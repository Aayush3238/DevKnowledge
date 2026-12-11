"""Language detection and safe file filtering."""

from __future__ import annotations

import fnmatch
import posixpath

from devknowledge.config import Settings

EXTENSIONS: dict[str, str] = {
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".py": "python",
    ".pyi": "python",
    ".java": "java",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".h": "cpp",
    ".hpp": "cpp",
    ".go": "go",
    ".json": "json",
    ".md": "markdown",
    ".markdown": "markdown",
    ".yml": "yaml",
    ".yaml": "yaml",
}

SKIP_DIRS = {
    "node_modules",
    ".git",
    ".github",
    "dist",
    "build",
    "out",
    "vendor",
    "target",
    "__pycache__",
    ".venv",
    "venv",
    "site-packages",
    "coverage",
    ".next",
    ".idea",
}
SKIP_PATTERNS = (
    "*.lock",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "*.min.js",
    "*.min.css",
    "*.map",
    "*.svg",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.pdf",
    "*.woff",
    "*.woff2",
    "*.ico",
    "*.zip",
    "*.tar",
    "*.gz",
    "*.pyc",
    "*.class",
    "*.o",
    "*.so",
    "*.bin",
)


def detect_language(path: str) -> str | None:
    return EXTENSIONS.get(posixpath.splitext(path)[1].lower())


def is_indexable(path: str, settings: Settings) -> tuple[bool, str | None]:
    """Return (indexable, skip_reason). Paths arrive normalized from the archive."""
    if not path or path.startswith("/") or ".." in path.split("/"):
        return False, "unsafe_path"
    parts = path.split("/")
    if any(part in SKIP_DIRS for part in parts[:-1]):
        return False, "excluded_directory"
    if any(fnmatch.fnmatch(parts[-1], pattern) for pattern in SKIP_PATTERNS):
        return False, "excluded_file_pattern"
    if detect_language(path) is None:
        return False, "unsupported_extension"
    return True, None
