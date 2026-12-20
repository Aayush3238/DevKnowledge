"""Agent errors."""

from __future__ import annotations

from devknowledge.shared.errors import DomainError


class ToolNotAllowed(DomainError):
    status_code = 403
    code = "TOOL_NOT_ALLOWED"
    default_message = "This investigation tool is not permitted."


class BudgetExceeded(DomainError):
    status_code = 422
    code = "AGENT_BUDGET_EXCEEDED"
    default_message = "Investigation budget exhausted."
