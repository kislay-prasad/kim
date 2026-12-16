"""Exercise explicit capture approval through the voice orchestrator."""

import base64
import io
from unittest.mock import MagicMock

import pytest

pytest.importorskip("fastapi")
from ultron.server import assistant_tools, private_screen, ultron_brain, ultron_safety  # noqa: E402


@pytest.fixture
def screen(tmp_path, monkeypatch):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "local.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))
    monkeypatch.setattr(private_screen, "LOCAL_URL", "http://127.0.0.1:11434")
    monkeypatch.setattr(private_screen, "VISION_MODEL", "demo")

    def forbidden(*args):
        pytest.fail("Unexpected model or web call")

    monkeypatch.setattr(ultron_brain, "_chat_stream", forbidden)
    monkeypatch.setattr(ultron_brain, "_prefetch", forbidden)
    monkeypatch.setattr(ultron_brain, "_local", forbidden)
    image = MagicMock(return_value="test-image")
    monkeypatch.setattr(private_screen, "_image", image)
    factory = MagicMock()
    monkeypatch.setattr(private_screen.httpx, "Client", factory)
    post = factory.return_value.__enter__.return_value.post

    def say(text):
        return ultron_brain.reply(
            "screen", [{"role": "user", "content": text}], local_only=False
        )

    return say, image, factory, post


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Hey Kim, what's on my screen?", "describe"),
        ("translate my screen to Tamil", "Tamil"),
        ("translate the text on my screen into English", "English"),
    ],
)
def test_one_local_capture_after_approval(screen, text, expected):
    say, image, factory, post = screen
    assert say(text)[1]
    say("cancel")
    image.assert_not_called()
    factory.assert_not_called()
    assert say(text)[1]
    post.return_value.json.side_effect = [
        {"capabilities": ["vision"]},
        {"message": {"content": "private content"}},
    ]
    assert say("yes") == ("private content", False)
    factory.assert_called_once_with(trust_env=False, follow_redirects=False)
    image.assert_called_once()
    assert post.call_count == 2
    assert post.call_args.args[0] == "http://127.0.0.1:11434/api/chat"
    message = post.call_args.kwargs["json"]["messages"][-1]
    assert expected in message["content"]
    assert message["images"] == ["test-image"]
    assert "private content" not in str(ultron_safety.recent_actions())


@pytest.mark.parametrize(
    "metadata",
    [
        {},
        {"capabilities": ["vision"], "remote_host": "other"},
        {"capabilities": "not-vision"},
    ],
)
def test_unverified_vision_never_captures(screen, metadata):
    say, image, _, post = screen
    assert say("read screen")[1]
    post.return_value.json.return_value = metadata
    assert "No screen was captured" in say("yes")[0]
    image.assert_not_called()


def test_nonlocal_or_changed_target_never_captures(screen, monkeypatch):
    say, image, factory, _ = screen
    assert say("read my screen")[1]
    monkeypatch.setattr(private_screen, "LOCAL_URL", "https://example.invalid")
    assert "changed" in say("yes")[0]
    assert not say("read my screen")[1]
    image.assert_not_called()
    factory.assert_not_called()


def test_synthetic_capture_encoded_in_memory(monkeypatch):
    pytest.importorskip("PIL")
    from PIL import Image, ImageGrab

    monkeypatch.setattr(ImageGrab, "grab", lambda: Image.new("RGB", (1600, 800)))
    with Image.open(io.BytesIO(base64.b64decode(private_screen._image()))) as result:
        assert result.size == (1280, 640)
