"""Confirmation policy for tool executors that run without a person present.

Server-side agent paths (managed agents, channel handlers, deep research
streams) have no human to ask before a tool marked ``requires_confirmation``
runs. They must never auto-approve such tools. With ``interactive=False`` the
:class:`~ultron.tools._stubs.ToolExecutor` refuses them and returns an error
result to the agent, which is the safe default until those paths are wired to
the approval store (see ``ultron.tools.approval_store``).
"""

from __future__ import annotations

import sys
from typing import Any, Dict

# Keyword arguments for ToolExecutor on any path with no human to confirm.
SERVER_TOOL_CONFIRMATION: Dict[str, Any] = {
    "interactive": False,
    "confirm_callback": None,
}


def terminal_confirm(prompt: str) -> bool:
    """Ask the person at the terminal before a gated tool runs.

    Returns False (deny) when stdin is not an interactive terminal, so piped
    or scripted runs never auto-approve. The prompt goes to stderr so that
    machine-readable stdout (for example ``--json``) stays clean.
    """
    stdin = sys.stdin
    try:
        is_tty = bool(stdin is not None and stdin.isatty())
    except (AttributeError, ValueError):
        is_tty = False
    if not is_tty:
        return False
    import click

    try:
        return bool(click.confirm(f"\n{prompt}", default=False, err=True))
    except (click.Abort, EOFError):
        return False


__all__ = ["SERVER_TOOL_CONFIRMATION", "terminal_confirm"]
