"""External-framework subprocess backends (Hermes Agent, OpenClaw)."""

from kim.evals.backends.external.hermes_agent import HermesBackend
from kim.evals.backends.external.openclaw import OpenClawBackend

__all__ = ["HermesBackend", "OpenClawBackend"]
