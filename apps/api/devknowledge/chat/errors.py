"""Conversation errors."""

from __future__ import annotations

from devknowledge.shared.errors import NotFoundError


class ConversationNotFound(NotFoundError):
    code = "CONVERSATION_NOT_FOUND"
    default_message = "Conversation does not exist or is not accessible."
