"""Authentication-specific domain errors."""

from __future__ import annotations

from devknowledge.shared.errors import ConflictError, DomainError, UnauthorizedError


class EmailAlreadyUsed(ConflictError):
    code = "EMAIL_ALREADY_USED"
    default_message = "An account with this email already exists."


class InvalidCredentials(UnauthorizedError):
    code = "INVALID_CREDENTIALS"
    default_message = "Invalid email or password."


class InvalidSession(UnauthorizedError):
    code = "INVALID_SESSION"
    default_message = "Session is missing, expired or revoked."


class InvalidOAuthState(DomainError):
    status_code = 400
    code = "INVALID_OAUTH_STATE"
    default_message = "OAuth state is invalid or expired."
