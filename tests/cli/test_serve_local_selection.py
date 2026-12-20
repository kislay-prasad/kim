"""Exercise desktop CLI startup through model selection without opening a server."""

import importlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import Mock

import pytest
from click.testing import CliRunner

from ultron.core.config import UltronConfig
from ultron.engine.ollama import OllamaEngine

pytest.importorskip("fastapi")
pytest.importorskip("uvicorn")
serve = importlib.import_module("ultron.cli.serve")


@pytest.fixture
def startup(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENJARVIS_HOME", str(tmp_path))
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:11434")
    monkeypatch.setenv("GEMINI_API_KEY", "private-fixture")
    cfg = UltronConfig()
    cfg.security.audit_log_path = str(tmp_path / "audit.db")
    cfg.telemetry.enabled = False
    monkeypatch.setattr(serve, "load_config", lambda: cfg)
    monkeypatch.setattr(serve, "inject_credentials", lambda: None)
    engine = Mock()
    engine.list_models.return_value = ["local:4b"]
    select = Mock(return_value=("ollama", engine))
    monkeypatch.setattr(serve, "get_engine", select)
    monkeypatch.setattr(
        serve, "discover_engines", lambda *_: pytest.fail("unrelated discovery")
    )
    monkeypatch.setattr(
        "ultron.engine.cloud.CloudEngine", lambda: pytest.fail("cloud initialization")
    )
    seen = []

    def capture(model, **kwargs):
        seen.append((model, kwargs["engine_name"], kwargs["all_models"]))
        raise SystemExit(0)

    monkeypatch.setattr(serve, "_resolve_server_model", capture)

    def run(model="local:4b", explicit=True):
        args = ["--engine", "ollama"] if explicit else []
        if model is not None:
            args.extend(["--model", model])
        return CliRunner().invoke(
            serve.serve,
            [*args, "--agent", "orchestrator"],
            catch_exceptions=False,
            obj={"quiet": True},
        )

    return cfg, select, seen, run


def test_desktop_engine_stays_pinned_with_cloud_keys(startup):
    cfg, select, seen, run = startup
    assert run().exit_code == 0
    select.assert_called_once_with(cfg, "ollama", model="local:4b")
    assert seen == [("local:4b", "ollama", {"ollama": ["local:4b"]})]


@pytest.mark.parametrize("source", ["environment", "config", "model"])
def test_reject_nonlocal_selection_before_health_check(startup, source, monkeypatch):
    cfg, select, seen, run = startup
    address = "https://private-fixture.invalid"
    if source == "environment":
        monkeypatch.setenv("OLLAMA_HOST", address)
    elif source == "config":
        cfg.engine.ollama.host = address
    result = run("private-fixture:cloud" if source == "model" else "local:4b")
    assert result.exit_code != 0 and "local" in result.output.lower()
    assert "private-fixture" not in result.output
    select.assert_not_called()
    assert not seen


@pytest.mark.asyncio
async def test_loopback_clients_ignore_proxy_environment(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "")
    engine = OllamaEngine(host="http://localhost:11434")
    try:
        async with engine._make_async_client() as client:
            assert not engine._client.trust_env
            assert not client.trust_env
    finally:
        engine.close()


def test_no_substitute_when_the_selected_model_is_missing(startup):
    _, select, seen, run = startup
    select.return_value[1].list_models.return_value = ["another:4b"]
    result = run()
    assert result.exit_code != 0 and "installed local" in result.output
    assert not seen


def test_untagged_selection_matches_local_latest(startup):
    _, select, seen, run = startup
    select.return_value[1].list_models.return_value = ["local:latest"]
    assert run("local").exit_code == 0
    assert seen == [("local", "ollama", {"ollama": ["local:latest"]})]


def test_catalog_excludes_remote_models(monkeypatch):
    engine = OllamaEngine(host="http://localhost:11434")
    reply = Mock()
    reply.json.return_value = {
        "models": [
            {"name": "local:4b"},
            {"name": "external", "remote_host": "private-fixture"},
            {"name": "alias", "remote_model": "private-fixture"},
            {"name": "unknown", "remote_model": None},
            {"name": "demo:CLOUD"},
            {},
        ]
    }
    monkeypatch.setattr(engine._client, "get", Mock(return_value=reply))
    try:
        assert engine.list_models() == ["local:4b"]
    finally:
        engine.close()


@pytest.mark.parametrize("explicit", [True, False])
def test_configured_model_cannot_be_substituted(startup, explicit):
    cfg, select, seen, run = startup
    cfg.server.model = "missing"
    cfg.intelligence.fallback_model = "local:4b"
    result = run(None, explicit)
    select.assert_called_once_with(cfg, "ollama", model="missing")
    assert result.exit_code != 0 and "installed local" in result.output
    assert not seen


def test_configured_ollama_unavailable_does_not_discover_other_engines(startup):
    cfg, select, seen, run = startup
    select.return_value = None
    assert run(explicit=False).exit_code != 0
    select.assert_called_once_with(cfg, "ollama", model="local:4b")
    assert not seen


def test_real_loopback_catalog_with_ambient_proxy(startup, monkeypatch):
    from ultron.core.registry import EngineRegistry
    from ultron.engine import get_engine

    _, _, seen, run = startup
    requests = []

    class Catalog(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(
                b'{"models":[{"name":"local:4b"},{"name":"alias","remote_model":"x"}]}'
            )

    if not EngineRegistry.contains("ollama"):
        EngineRegistry.register("ollama")(OllamaEngine)
    monkeypatch.setattr(serve, "get_engine", get_engine)
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "")
    with ThreadingHTTPServer(("127.0.0.1", 0), Catalog) as server:
        monkeypatch.setenv("OLLAMA_HOST", f"http://127.0.0.1:{server.server_port}")
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            result = run()
            assert result.exit_code == 0, result.output
            assert seen == [("local:4b", "ollama", {"ollama": ["local:4b"]})]
            assert requests and set(requests) == {"/api/tags"}
        finally:
            server.shutdown()
            worker.join()


@pytest.mark.parametrize(
    "configured",
    [
        "http://127.0.0.1:11435",
        "https://127.0.0.1:11434",
        "http://[::1]:11434",
        "http://localhost:11434",
    ],
)
@pytest.mark.parametrize("explicit", [True, False])
def test_different_loopback_endpoints_fail_before_any_probe(
    startup, configured, explicit
):
    cfg, select, seen, run = startup
    cfg.engine.ollama.host = configured
    result = run(explicit=explicit)
    assert result.exit_code != 0 and "same" in result.output.lower()
    assert configured not in result.output
    select.assert_not_called()
    assert not seen


def test_equivalent_local_endpoints_preserve_the_desktop_selection(startup):
    cfg, select, seen, run = startup
    cfg.engine.ollama.host = "http://127.0.0.1:11434/"
    assert run().exit_code == 0
    select.assert_called_once_with(cfg, "ollama", model="local:4b")
    assert seen == [("local:4b", "ollama", {"ollama": ["local:4b"]})]


def test_explicit_empty_voice_endpoint_never_probes_the_engine(startup, monkeypatch):
    _, select, seen, run = startup
    monkeypatch.setenv("OLLAMA_HOST", "")
    assert run().exit_code != 0
    select.assert_not_called()
    assert not seen
