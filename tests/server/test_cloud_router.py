"""Regression tests for cloud provider detection and model ID normalization."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from ultron.core.types import Message
from ultron.server import cloud_router


@pytest.mark.parametrize(
    "model",
    ["gpt-oss", "gpt-oss:20b", "gpt-oss:120b", "gpt-oss-20b", "gpt-oss-120b"],
)
def test_gpt_oss_is_local(model):
    assert cloud_router.get_provider(model) is None
    assert not cloud_router.is_cloud_model(model)


@pytest.mark.parametrize(
    "model,provider",
    [
        ("gpt-4o", "openai"),
        ("claude-sonnet-4-20250514", "anthropic"),
        ("gemini-2.5-pro", "google"),
        ("openai/gpt-oss-20b", "openrouter"),
        ("openrouter/openai/gpt-oss-120b", "openrouter"),
        ("atlascloud/openai/gpt-oss-120b", "atlascloud"),
    ],
)
def test_cloud_models_keep_their_provider(model, provider):
    assert cloud_router.get_provider(model) == provider
    assert cloud_router.is_cloud_model(model)


def test_get_provider_detects_bare_openrouter_id():
    assert cloud_router.get_provider("anthropic/claude-haiku-4.5") == "openrouter"


def test_get_provider_detects_litellm_prefixed_openrouter_id():
    model = "openrouter/anthropic/claude-haiku-4.5"
    assert cloud_router.get_provider(model) == "openrouter"


@pytest.mark.parametrize(
    "requested_model,expected_forwarded_model",
    [
        ("anthropic/claude-haiku-4.5", "anthropic/claude-haiku-4.5"),
        ("openrouter/anthropic/claude-haiku-4.5", "anthropic/claude-haiku-4.5"),
        ("openrouter/auto", "openrouter/auto"),
    ],
)
@pytest.mark.asyncio
async def test_stream_cloud_normalizes_openrouter_model_before_forwarding(
    monkeypatch, requested_model, expected_forwarded_model
):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    captured: dict[str, str] = {}

    async def fake_stream_openai(model, messages, temperature, max_tokens, **kwargs):
        captured["model"] = model
        yield "ok"

    monkeypatch.setattr(cloud_router, "_stream_openai", fake_stream_openai)

    tokens = [
        token
        async for token in cloud_router.stream_cloud(
            requested_model, [Message(role="user", content="hi")]
        )
    ]

    assert tokens == ["ok"]
    assert captured["model"] == expected_forwarded_model


def test_load_keys_strips_enclosing_quotes(tmp_path, monkeypatch):
    env_file = tmp_path / "cloud-keys.env"
    env_file.write_text(
        'OPENAI_API_KEY="sk-proj-double-quoted"\n'
        "ANTHROPIC_API_KEY='sk-ant-single-quoted'\n"
        "GEMINI_API_KEY=unquoted-key\n"
        'OPENROUTER_API_KEY="sk-or-test"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(cloud_router, "_CLOUD_ENV_FILE", env_file)
    for k in (
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "OPENROUTER_API_KEY",
    ):
        monkeypatch.delenv(k, raising=False)

    keys = cloud_router._load_keys()
    assert keys["OPENAI_API_KEY"] == "sk-proj-double-quoted"
    assert keys["ANTHROPIC_API_KEY"] == "sk-ant-single-quoted"
    assert keys["GEMINI_API_KEY"] == "unquoted-key"
    assert keys["OPENROUTER_API_KEY"] == "sk-or-test"


def test_load_keys_utf8_with_unicode_comments(tmp_path, monkeypatch):
    env_file = tmp_path / "cloud-keys.env"
    env_file.write_text(
        "# Clé API pour OpenAI 🔑\n"
        'OPENAI_API_KEY="sk-proj-unicode-ok"\n'
        "# 日本語コメント\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(cloud_router, "_CLOUD_ENV_FILE", env_file)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    keys = cloud_router._load_keys()
    assert keys["OPENAI_API_KEY"] == "sk-proj-unicode-ok"


def test_load_keys_edge_cases_and_empty_quotes(tmp_path, monkeypatch):
    env_file = tmp_path / "cloud-keys.env"
    env_file.write_text(
        'EMPTY_DOUBLE=""\nEMPTY_SINGLE=\'\'\nJUST_ONE=" \nMISMATCHED="test\'\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(cloud_router, "_CLOUD_ENV_FILE", env_file)

    keys = cloud_router._load_keys()
    assert keys["EMPTY_DOUBLE"] == ""
    assert keys["EMPTY_SINGLE"] == ""
    assert keys["JUST_ONE"] == '"'
    assert keys["MISMATCHED"] == "\"test'"


def test_cloud_key_file_is_utf8_with_windows_default_encoding(tmp_path, monkeypatch):
    """The legacy file reader preserves quoted keys under a cp1252 locale."""
    env_file = tmp_path / "cloud-keys.env"
    env_file.write_bytes(
        (
            "# assistant ❤\n"
            'OPENAI_API_KEY="fake-openai-key"\n'
            "ANTHROPIC_API_KEY='fake-anthropic-key'\n"
        ).encode("utf-8")
    )
    for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(key, "")
        monkeypatch.delenv(key, raising=False)
    original_read = Path.read_text

    def read_with_windows_default(path, encoding=None, errors=None):
        return original_read(path, encoding=encoding or "cp1252", errors=errors)

    monkeypatch.setattr(Path, "read_text", read_with_windows_default)
    monkeypatch.setattr(cloud_router, "_CLOUD_ENV_FILE", env_file)
    keys = cloud_router._load_keys()
    assert keys["OPENAI_API_KEY"] == "fake-openai-key"
    assert keys["ANTHROPIC_API_KEY"] == "fake-anthropic-key"


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"{}",
        b"invalid",
        b'{"keys":{"GEMINI_API_KEY":"fixture-new"}}',
        b'{"keys":{"GEMINI_API_KEY":""}}',
    ],
)
def test_http_reload_is_retired(body, monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from ultron.server import routes

    monkeypatch.setenv("GEMINI_API_KEY", "fixture-original")
    legacy = tmp_path / "cloud-keys.env"
    legacy.write_text('GEMINI_API_KEY="fixture-file"\n', encoding="utf-8")
    monkeypatch.setattr(cloud_router, "_CLOUD_ENV_FILE", legacy)
    app = FastAPI()
    app.include_router(routes.router)
    engine = object()
    app.state.engine = engine
    with TestClient(app) as client:
        response = client.post(
            "/v1/cloud/reload",
            content=body,
            headers={"Content-Type": "application/json"},
        )
    assert response.status_code == 410
    assert "fixture" not in response.text
    assert app.state.engine is engine
    assert os.environ["GEMINI_API_KEY"] == "fixture-original"


@pytest.fixture(autouse=True)
def _online_services_switched_on(monkeypatch):
    """These tests exercise the provider adapters, so the owner switch is on."""
    monkeypatch.setattr("ultron.core.online_services.is_enabled", lambda _: True)
