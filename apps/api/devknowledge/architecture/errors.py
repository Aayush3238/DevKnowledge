"""Architecture domain errors."""

from __future__ import annotations

from devknowledge.shared.errors import NotFoundError


class SymbolNotFound(NotFoundError):
    code = "SYMBOL_NOT_FOUND"
    default_message = "Symbol does not exist in this repository."
