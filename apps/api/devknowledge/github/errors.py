"""GitHub client errors mapped to the public error envelope."""

from __future__ import annotations

from devknowledge.shared.errors import DomainError


class GitHubError(DomainError):
    code = "GITHUB_ERROR"
    default_message = "GitHub request failed."


class GitHubAuthError(GitHubError):
    status_code = 401
    code = "GITHUB_AUTH_FAILED"
    default_message = "GitHub credentials could not be verified."


class GitHubRateLimited(GitHubError):
    status_code = 429
    code = "GITHUB_RATE_LIMITED"
    default_message = "GitHub API rate limit reached."

    def __init__(self, retry_after: int) -> None:
        super().__init__(details={"retry_after": retry_after})


class GitHubNotConnected(GitHubAuthError):
    status_code = 401
    code = "GITHUB_NOT_CONNECTED"
    default_message = "Connect your GitHub account first."


class GitHubRepositoryNotFound(GitHubError):
    status_code = 404
    code = "GITHUB_REPOSITORY_NOT_FOUND"
    default_message = "Repository not found on GitHub."
