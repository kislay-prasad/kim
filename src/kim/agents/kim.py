"""Keep the legacy channel adapter separate from local KIM approvals.

No remote transport or pairing policy is configured. A conversation name,
channel allowlist or claimed identity cannot establish a paired device.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from kim.agents._stubs import AgentContext, AgentResult, BaseAgent
from kim.core.registry import AgentRegistry

logger = logging.getLogger(__name__)


@AgentRegistry.register("kim")
class KimAgent(BaseAgent):
    agent_id = "kim"

    def run(
        self, input: str, context: Optional[AgentContext] = None, **kwargs: Any
    ) -> AgentResult:
        # Do not build a prompt, log the message, or touch any session's drafts.
        try:
            from kim.server.kim_safety import log_action

            log_action("remote", "legacy_channel", {}, "Denied")
        except Exception:
            logger.warning("Remote request denied. Could not write the audit entry.")
        return AgentResult(
            content="KIM remote access is disabled.",
            metadata={"denied": True},
        )


__all__ = ["KimAgent"]
