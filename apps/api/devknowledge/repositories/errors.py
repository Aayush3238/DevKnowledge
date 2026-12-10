"""Repository domain errors."""

from __future__ import annotations

from devknowledge.shared.errors import ConflictError, NotFoundError


class PrivateRepositoryNotSupported(ConflictError):
    code = "PRIVATE_REPO_NOT_SUPPORTED"
    default_message = "Private repositories are not supported in this release."


class RepositoryAlreadyConnected(ConflictError):
    code = "REPOSITORY_ALREADY_CONNECTED"
    default_message = "This repository is already connected to the workspace."


class RepositoryNotFound(NotFoundError):
    code = "REPOSITORY_NOT_FOUND"
    default_message = "Repository does not exist or is not accessible."
