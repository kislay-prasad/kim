"""Regression tests for P0-4: no auto-approval of confirmation-gated tools.

Before this fix, the managed-agent server paths (live SSE chat, deep research
stream, two channel handlers) and ``ultron ask`` built their ToolExecutor with
``interactive=True, confirm_callback=lambda _: True``. Any tool marked
``requires_confirmation`` (shell_exec, git_*, agent tools) then ran without a
person ever being asked.
"""

from __future__ import annotations

import ast
import io
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from ultron.core.types import ToolCall, ToolResult
from ultron.tools._stubs import BaseTool, ToolExecutor, ToolSpec
from ultron.tools.confirmation_policy import (
    SERVER_TOOL_CONFIRMATION,
    terminal_confirm,
)

SRC = Path(__file__).resolve().parents[2] / "src" / "ultron"


class _Counter:
    calls = 0


class _DangerousTool(BaseTool):
    tool_id = "dangerous"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="dangerous", description="gated", requires_confirmation=True
        )

    def execute(self, **params: Any) -> ToolResult:
        _Counter.calls += 1
        return ToolResult(tool_name="dangerous", content="executed!", success=True)


class _SafeTool(BaseTool):
    tool_id = "safe"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(name="safe", description="ungated")

    def execute(self, **params: Any) -> ToolResult:
        return ToolResult(tool_name="safe", content="ok", success=True)


# ---------------------------------------------------------------------------
# The shared server policy refuses gated tools and still runs ungated ones.
# ---------------------------------------------------------------------------


class TestServerPolicy:
    def test_policy_never_auto_approves(self) -> None:
        assert SERVER_TOOL_CONFIRMATION["interactive"] is False
        assert SERVER_TOOL_CONFIRMATION["confirm_callback"] is None

    def test_gated_tool_refused_and_not_executed(self) -> None:
        _Counter.calls = 0
        ex = ToolExecutor([_DangerousTool()], **SERVER_TOOL_CONFIRMATION)
        result = ex.execute(ToolCall(id="1", name="dangerous", arguments="{}"))
        assert result.success is False
        assert "requires confirmation" in result.content
        assert _Counter.calls == 0

    def test_ungated_tool_still_runs(self) -> None:
        ex = ToolExecutor([_SafeTool()], **SERVER_TOOL_CONFIRMATION)
        result = ex.execute(ToolCall(id="1", name="safe", arguments="{}"))
        assert result.success is True
        assert result.content == "ok"


# ---------------------------------------------------------------------------
# Terminal confirmation used by `ultron ask`.
# ---------------------------------------------------------------------------


class _FakeStdin(io.StringIO):
    def __init__(self, tty: bool) -> None:
        super().__init__("")
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty


class TestTerminalConfirm:
    def test_denies_when_not_a_terminal(self, monkeypatch) -> None:
        import click

        monkeypatch.setattr("sys.stdin", _FakeStdin(tty=False))
        monkeypatch.setattr(click, "confirm", lambda *a, **k: True)
        assert terminal_confirm("run shell?") is False

    def test_denies_when_stdin_missing(self, monkeypatch) -> None:
        monkeypatch.setattr("sys.stdin", None)
        assert terminal_confirm("run shell?") is False

    def test_asks_person_on_terminal(self, monkeypatch) -> None:
        import click

        seen: dict = {}

        def _confirm(prompt, default, err):
            seen.update(prompt=prompt, default=default, err=err)
            return True

        monkeypatch.setattr("sys.stdin", _FakeStdin(tty=True))
        monkeypatch.setattr(click, "confirm", _confirm)
        assert terminal_confirm("run shell?") is True
        assert seen["default"] is False
        assert seen["err"] is True
        assert "run shell?" in seen["prompt"]

    def test_person_says_no(self, monkeypatch) -> None:
        import click

        monkeypatch.setattr("sys.stdin", _FakeStdin(tty=True))
        monkeypatch.setattr(click, "confirm", lambda *a, **k: False)
        assert terminal_confirm("run shell?") is False

    def test_abort_counts_as_no(self, monkeypatch) -> None:
        import click

        def _abort(*a, **k):
            raise click.Abort()

        monkeypatch.setattr("sys.stdin", _FakeStdin(tty=True))
        monkeypatch.setattr(click, "confirm", _abort)
        assert terminal_confirm("run shell?") is False


# ---------------------------------------------------------------------------
# Static scan: no always-True confirmation callback anywhere in src/ultron.
# ---------------------------------------------------------------------------

# The only allowed always-yes callback is the explicit, person-chosen
# ``ultron agents ask --auto-approve`` flag, inside ``if auto_approve:``.
_ALLOWED = {("cli/agent_cmd.py", "ask")}


def _is_always_true_lambda(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Lambda)
        and isinstance(node.body, ast.Constant)
        and node.body.value is True
    )


def _find_auto_approvals(root: Path = SRC) -> list[tuple[str, str, int]]:
    hits: list[tuple[str, str, int]] = []
    for path in root.rglob("*.py"):
        rel = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        func_stack: list[str] = []

        class V(ast.NodeVisitor):
            def visit_FunctionDef(self, node):  # noqa: N802
                func_stack.append(node.name)
                self.generic_visit(node)
                func_stack.pop()

            visit_AsyncFunctionDef = visit_FunctionDef

            def _hit(self, node):
                fn = func_stack[-1] if func_stack else "<module>"
                if (rel, fn) not in _ALLOWED:
                    hits.append((rel, fn, node.lineno))

            def visit_keyword(self, node):  # noqa: N802
                if node.arg == "confirm_callback" and _is_always_true_lambda(
                    node.value
                ):
                    self._hit(node.value)
                self.generic_visit(node)

            def visit_Assign(self, node):  # noqa: N802
                if _is_always_true_lambda(node.value):
                    for t in node.targets:
                        text = ast.unparse(t)
                        if "confirm_callback" in text:
                            self._hit(node)
                self.generic_visit(node)

        V().visit(tree)
    return hits


def test_no_always_true_confirmation_callbacks() -> None:
    hits = _find_auto_approvals()
    assert hits == [], f"auto-approving confirmation callbacks found: {hits}"


def test_scanner_detects_planted_bypass(tmp_path) -> None:
    """The scan must catch the exact patterns that were removed."""
    (tmp_path / "planted.py").write_text(
        "def f(ToolExecutor):\n"
        "    return ToolExecutor([], interactive=True,"
        " confirm_callback=lambda _prompt: True)\n"
        "def g(kw):\n"
        "    kw['confirm_callback'] = lambda prompt: True\n",
        encoding="utf-8",
    )
    hits = _find_auto_approvals(tmp_path)
    assert {(h[0], h[1]) for h in hits} == {("planted.py", "f"), ("planted.py", "g")}


def test_agent_manager_routes_use_server_policy() -> None:
    """Every ToolExecutor/agent built in the managed-agent routes refuses."""
    text = (SRC / "server" / "agent_manager_routes.py").read_text(encoding="utf-8")
    tree = ast.parse(text)
    unpacked = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.keyword):
            continue
        assert node.arg not in ("interactive", "confirm_callback"), (
            f"line {node.value.lineno}: {node.arg}={ast.unparse(node.value)}"
        )
        if node.arg is None and ast.unparse(node.value) == "SERVER_TOOL_CONFIRMATION":
            unpacked += 1
    # live SSE chat, deep research stream, two channel handlers
    assert unpacked == 4


# ---------------------------------------------------------------------------
# Behaviour: the live managed-agent SSE chat path builds a refusing executor.
# ---------------------------------------------------------------------------

try:
    from fastapi.testclient import TestClient

    HAS_FASTAPI = True
except ImportError:  # pragma: no cover
    HAS_FASTAPI = False


@pytest.mark.skipif(not HAS_FASTAPI, reason="fastapi not installed")
def test_live_stream_path_executor_refuses_gated_tools(tmp_path, monkeypatch):
    from fastapi import FastAPI

    from ultron.agents.manager import AgentManager
    from ultron.engine._stubs import StreamChunk
    from ultron.server.agent_manager_routes import create_agent_manager_router
    from ultron.tools import _stubs as tool_stubs

    built: list[dict] = []
    real_init = tool_stubs.ToolExecutor.__init__

    def _recording_init(self, *args, **kwargs):
        built.append(dict(kwargs))
        real_init(self, *args, **kwargs)

    monkeypatch.setattr(tool_stubs.ToolExecutor, "__init__", _recording_init)

    engine = MagicMock()
    engine.engine_id = "mock"
    engine._model = "test-model"
    engine.health.return_value = True

    async def _stream_full(messages, *, model, **kwargs):
        yield StreamChunk(content="hi")
        yield StreamChunk(finish_reason="stop")

    engine.stream_full = _stream_full

    mgr = AgentManager(db_path=str(tmp_path / "agents.db"))
    try:
        app = FastAPI()
        app.state.engine = engine
        app.state.bus = None
        for r in create_agent_manager_router(mgr):
            app.include_router(r)
        agent = mgr.create_agent(name="streamer", agent_type="simple")
        resp = TestClient(app).post(
            f"/v1/managed-agents/{agent['id']}/messages",
            json={"content": "hello", "stream": True},
        )
        assert resp.status_code == 200
    finally:
        mgr.close()

    assert built, "streaming path did not build a ToolExecutor"
    for kw in built:
        assert kw.get("interactive", False) is False
        assert kw.get("confirm_callback") is None
