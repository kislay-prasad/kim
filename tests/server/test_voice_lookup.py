"""Exercise live lookup consent without any remote calls."""

import json
from unittest.mock import MagicMock, Mock

import pytest

from ultron.server import ultron_brain as brain
from ultron.server import ultron_safety, voice_lookup, voice_modes


@pytest.fixture
def online(tmp_path, monkeypatch):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "actions.db")
    monkeypatch.setattr(brain, "_DRAFTS", {})
    monkeypatch.setattr(brain, "_STOPPED", {})
    monkeypatch.setattr(voice_modes, "_sessions", {})
    monkeypatch.setattr(brain, "_chat_stream", lambda *_: pytest.fail("Gemini called"))
    monkeypatch.setattr(brain, "_local", lambda *_: pytest.fail("Ollama called"))
    network = Mock()
    transport = MagicMock()
    transport.return_value.__enter__.return_value.handle_request = network
    monkeypatch.setattr(voice_lookup.httpx, "HTTPTransport", transport)
    response = network.return_value
    response.status_code = 200
    response.iter_raw.side_effect = lambda: [response.read()]
    response.read.return_value = (
        b"<rss><channel><item><title>Fixture headline</title>"
        b"<link>https://example.org/story</link></item></channel></rss>"
    )

    def say(text, local=False, session="online"):
        return brain.reply(
            session, [{"role": "user", "content": text}], local_only=local
        )

    return say, network, response


def test_live_search_only_sends_reviewed_query_once(online):
    say, network, _ = online
    prompt, pending = say("latest cricket results")
    assert pending and "Bing" in prompt and "latest cricket results" in prompt
    network.assert_not_called()
    reply, pending = say("confirm")
    assert not pending and "example.org" in reply and "Fixture headline" in reply
    network.assert_called_once()
    voice_lookup.httpx.HTTPTransport.assert_called_once_with(
        verify=True, trust_env=False, retries=0
    )
    request = network.call_args.args[0]
    assert request.method == "GET"
    assert (
        str(request.url)
        == "https://www.bing.com/search?format=rss&q=latest+cricket+results"
    )
    assert request.extensions["timeout"]["read"] == 8
    network.return_value.close.assert_called_once()
    assert "online" not in brain._DRAFTS
    assert "cricket" not in str(ultron_safety.recent_actions())
    assert "headline" not in str(ultron_safety.recent_actions())


@pytest.mark.parametrize(
    "reason", ["cancel", "yes", "offline", "mode", "expired", "stop"]
)
def test_weather_denial(online, reason):
    say, network, _ = online
    prompt, pending = say("Weather in Delhi")
    assert pending and "Open-Meteo" in prompt and "Delhi" in prompt
    if reason == "expired":
        brain._DRAFTS["online"]["expires"] = 0
    if reason == "mode":
        voice_modes.command("online", "developer mode")
    if reason == "stop":
        brain.stop_session("online")
    _, pending = say(
        reason if reason in ("cancel", "yes") else "confirm", local=reason == "offline"
    )
    assert not pending
    network.assert_not_called()


def test_model_query_is_previewed_and_does_not_continue(online, monkeypatch):
    say, network, _ = online

    def chat(*args):
        yield from ()
        return {
            "tool_calls": [
                {
                    "function": {
                        "name": "web_search",
                        "arguments": json.dumps({"query": "cricket"}),
                    }
                }
            ]
        }

    monkeypatch.setattr(brain, "_chat_stream", chat)
    prompt, pending = say("Please look up cricket")
    assert pending and "cricket" in prompt and "Bing" in prompt
    network.assert_not_called()
    assert "headline" in say("confirm")[0]


@pytest.mark.parametrize(
    "query", ["from previous message", "otp 123456", "a\nb", "x" * 201]
)
def test_hidden_or_sensitive_arguments_never_become_a_preview(online, query):
    _, network, _ = online
    said = "help" if query.startswith("from") else query
    brain._run_tool("online", "web_search", {"query": query}, said)
    assert "online" not in brain._DRAFTS
    network.assert_not_called()


@pytest.mark.parametrize("status", [302, 429, 500, 200])
def test_no_redirect_or_fallback_and_new_review_after_failure(online, status):
    say, network, response = online
    response.status_code = status
    response.read.return_value = b"not a feed"
    assert say("latest cricket news")[1]
    assert "Could not verify" in say("confirm")[0]
    network.assert_called_once()
    assert say("latest cricket news")[1]
    network.assert_called_once()


@pytest.mark.parametrize("revoke", [True, False])
def test_weather_rechecks_between_geocoding_and_forecast(online, revoke):
    say, network, response = online

    def read():
        if network.call_count == 1:
            if revoke:
                voice_modes.command("online", "companion mode")
            return b'{"results":[{"name":"Delhi","latitude":28,"longitude":77}]}'
        return json.dumps(
            {
                "current": {
                    "temperature_2m": 24,
                    "apparent_temperature": 25,
                    "relative_humidity_2m": 60,
                    "wind_speed_10m": 4,
                    "weather_code": 0,
                },
                "daily": {
                    "temperature_2m_max": [28, 29],
                    "temperature_2m_min": [17, 18],
                    "precipitation_probability_max": [5, 0],
                },
            }
        ).encode()

    response.read.side_effect = read
    assert say("Weather in Delhi")[1]
    network.assert_not_called()
    reply = say("confirm")[0]
    assert network.call_count == (1 if revoke else 2)
    assert ("24 Celsius" in reply) is not revoke
    assert "Delhi" not in str(ultron_safety.recent_actions())


def test_changed_query_needs_new_review(online):
    say, network, _ = online
    assert say("latest cricket news")[1]
    brain._DRAFTS["online"]["args"]["query"] = "other text"
    assert "changed" in say("confirm")[0]
    network.assert_not_called()


def test_stop_after_geocoding_never_dispatches_forecast(online):
    say, network, response = online

    def stop():
        brain.stop_session("online")
        return b'{"results":[{"name":"Delhi","latitude":28,"longitude":77}]}'

    response.read.side_effect = stop
    assert say("weather in Delhi")[1]
    say("confirm")
    assert network.call_count == 1
    assert network.call_args.args[0].url.host == "geocoding-api.open-meteo.com"


def test_live_approval_requires_matching_receipt(online):
    _, network, _ = online

    def turn(text):
        return list(
            brain.reply_events(
                "online",
                [{"role": "user", "content": text}],
                local_only=False,
                bind_preview=True,
            )
        )

    assert turn("latest cricket news")[-1]["type"] == "approval_preview"
    assert "did not match" in turn("confirm")[0]
    network.assert_not_called()


def test_body_limit_is_cumulative_and_closes_response(online):
    say, network, response = online
    response.iter_raw.side_effect = lambda: [b"x" * 200000, b"y" * 60000]
    assert say("latest cricket news")[1]
    assert "Could not verify" in say("confirm")[0]
    network.assert_called_once()
    response.close.assert_called_once()


def test_unknown_endpoint_never_reaches_transport(online):
    _, network, _ = online
    with pytest.raises(ValueError):
        voice_lookup._read("example.org", "/search", {}, lambda: True)
    network.assert_not_called()
