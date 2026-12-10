"""Workspace domain errors."""

from __future__ import annotations

from devknowledge.shared.errors import ConflictError, ForbiddenError, NotFoundError


class WorkspaceSlugTaken(ConflictError):
    code = "WORKSPACE_SLUG_TAKEN"
    default_message = "This workspace slug is already in use."


class WorkspaceNotFound(NotFoundError):
    code = "WORKSPACE_NOT_FOUND"
    default_message = "Workspace does not exist or is not accessible."


class InsufficientRole(ForbiddenError):
    code = "INSUFFICIENT_ROLE"
    default_message = "Your workspace role does not permit this action."
