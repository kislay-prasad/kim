"""Structural protocols for substituting fakes in place of KimSystem."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, List, Optional, Protocol

if TYPE_CHECKING:
    from kim.core.config import KimConfig
    from kim.core.events import EventBus
    from kim.engine._stubs import InferenceEngine
    from kim.security.capabilities import CapabilityPolicy
    from kim.sessions.session import SessionStore
    from kim.tools._stubs import BaseTool
    from kim.tools.storage._stubs import MemoryBackend
    from kim.traces.collector import TraceCollector
    from kim.traces.store import TraceStore


class OrchestratorDeps(Protocol):
    """Minimum surface of KimSystem that QueryOrchestrator depends on.

    Tests can satisfy this with a lightweight class — no need to construct
    the full KimSystem dataclass or materialize every subsystem.
    """

    config: KimConfig
    bus: EventBus
    engine: InferenceEngine
    engine_key: str
    model: str
    agent_name: str
    tools: List[BaseTool]
    memory_backend: Optional[MemoryBackend]
    capability_policy: Optional[CapabilityPolicy]
    rate_limiter: Optional[Any]
    session_store: Optional[SessionStore]
    trace_store: Optional[TraceStore]
    trace_collector: Optional[TraceCollector]  # written by _run_agent

    # Optional attribute (getattr with default) — declared for type clarity.
    _skill_few_shot_examples: Any
