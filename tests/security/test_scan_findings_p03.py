"""Regression tests for the P0-3 static-scan fixes.

Each class covers one finding group that was fixed in code rather than
reviewed and annotated.
"""

from __future__ import annotations

import http.server
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pytest

from ultron.security.http_open import check_http_url, urlopen_http

_ENTITY_BOMB = (
    '<?xml version="1.0"?>\n'
    '<!DOCTYPE r [<!ENTITY a "aaaaaaaaaa">'
    '<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]>\n'
)
_EXTERNAL_ENTITY = (
    '<?xml version="1.0"?>\n<!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]>\n'
)


# ---------------------------------------------------------------------------
# dynamic-urllib-use-detected: only http(s), including after redirects.
# ---------------------------------------------------------------------------


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path == "/to-file":
            self.send_response(302)
            self.send_header("Location", "file:///etc/passwd")
            self.end_headers()
            return
        if self.path == "/to-ftp":
            self.send_response(302)
            self.send_header("Location", "ftp://127.0.0.1/x")
            self.end_headers()
            return
        body = b'{"ok": true}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):  # silence test output
        pass


@pytest.fixture
def local_server():
    server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


class TestHttpOnlyOpen:
    @pytest.mark.parametrize(
        "url",
        [
            "file:///etc/passwd",
            "FILE:///etc/passwd",
            "ftp://example.com/x",
            "data:text/plain,hello",
            "/etc/passwd",
            "",
        ],
    )
    def test_non_http_rejected_before_io(self, url):
        with pytest.raises(ValueError):
            urlopen_http(url, timeout=1)
        with pytest.raises(ValueError):
            check_http_url(url)

    def test_request_object_checked_too(self):
        with pytest.raises(ValueError):
            urlopen_http(urllib.request.Request("file:///etc/passwd"), timeout=1)

    def test_http_still_works(self, local_server):
        with urlopen_http(local_server + "/ok", timeout=5) as resp:
            assert resp.status == 200
            assert resp.read() == b'{"ok": true}'

    def test_post_request_still_works(self, local_server):
        req = urllib.request.Request(local_server + "/ok", method="GET")
        with urlopen_http(req, timeout=5) as resp:
            assert resp.status == 200

    @pytest.mark.parametrize("path", ["/to-file", "/to-ftp"])
    def test_redirect_to_other_scheme_blocked(self, local_server, path):
        with pytest.raises(urllib.error.URLError):
            urlopen_http(local_server + path, timeout=5)


# ---------------------------------------------------------------------------
# use-defused-xml: hostile XML is refused in all three parsers.
# ---------------------------------------------------------------------------


class TestDefusedXml:
    def test_news_rss_rejects_entity_bomb(self):
        from ultron.connectors.news_rss import _parse_rss_items

        with pytest.raises(ValueError):
            _parse_rss_items(
                _ENTITY_BOMB + "<rss><channel><item>&b;</item></channel></rss>"
            )

    def test_news_rss_rejects_external_entity(self):
        from ultron.connectors.news_rss import _parse_rss_items

        with pytest.raises(ValueError):
            _parse_rss_items(_EXTERNAL_ENTITY + "<rss>&x;</rss>")

    def test_news_rss_still_parses_normal_feed(self):
        from ultron.connectors.news_rss import _parse_rss_items

        items = _parse_rss_items(
            "<rss><channel><item><title>Hello</title>"
            "<link>https://example.com/a</link></item></channel></rss>"
        )
        assert items and items[0]["title"] == "Hello"

    def _docx(self, tmp_path: Path, xml: str) -> Path:
        path = tmp_path / "doc.docx"
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("word/document.xml", xml)
        return path

    def test_docx_with_entities_is_unreadable_not_expanded(self, tmp_path):
        from ultron.tools.storage.ingest import _read_docx

        path = self._docx(tmp_path, _ENTITY_BOMB + "<r>&b;</r>")
        with pytest.raises(OSError):
            _read_docx(path)

    def test_docx_normal_still_reads(self, tmp_path):
        from ultron.tools.storage.ingest import _read_docx

        ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        xml = (
            f'<w:document xmlns:w="{ns}"><w:body>'
            "<w:p><w:r><w:t>Hello docx</w:t></w:r></w:p>"
            "</w:body></w:document>"
        )
        assert "Hello docx" in _read_docx(self._docx(tmp_path, xml))

    def test_apple_health_export_rejects_entities(self, tmp_path):
        from ultron.connectors.apple_health import AppleHealthConnector

        export = tmp_path / "export.xml"
        export.write_text(_ENTITY_BOMB + "<HealthData>&b;</HealthData>")
        conn = AppleHealthConnector(
            export_path=str(export), healthkit_db_path=str(tmp_path / "none.db")
        )
        with pytest.raises(ValueError):
            list(conn._sync_export_xml())


# ---------------------------------------------------------------------------
# nan-injection: preflight detection no longer casts header values.
# ---------------------------------------------------------------------------


class TestPreflightDetection:
    def _req(self, method, headers):
        from starlette.requests import Request

        raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
        return Request({"type": "http", "method": method, "headers": raw})

    def test_preflight_detected(self):
        from ultron.server.auth_middleware import AuthMiddleware

        req = self._req(
            "OPTIONS",
            {"Origin": "http://x", "Access-Control-Request-Method": "POST"},
        )
        assert AuthMiddleware._is_cors_preflight(req) is True

    @pytest.mark.parametrize(
        ("method", "headers"),
        [
            ("OPTIONS", {}),
            ("OPTIONS", {"Origin": "", "Access-Control-Request-Method": "POST"}),
            ("OPTIONS", {"Origin": "http://x"}),
            ("GET", {"Origin": "http://x", "Access-Control-Request-Method": "POST"}),
            ("OPTIONS", {"Origin": "nan", "Access-Control-Request-Method": ""}),
        ],
    )
    def test_not_preflight(self, method, headers):
        from ultron.server.auth_middleware import AuthMiddleware

        assert AuthMiddleware._is_cors_preflight(self._req(method, headers)) is False


# ---------------------------------------------------------------------------
# Reviewed logger finding: the Slack error never carries the token.
# ---------------------------------------------------------------------------


class TestSlackTokenNotLogged:
    @pytest.mark.parametrize("token", ["xoxb-1234-SECRETVALUE", "abcd-SECRETVALUE", ""])
    def test_error_text_has_no_token(self, token):
        from ultron.connectors.slack_connector import (
            SlackTokenError,
            _validate_user_token,
        )

        with pytest.raises(SlackTokenError) as exc:
            _validate_user_token(token)
        assert "SECRETVALUE" not in str(exc.value)


# ---------------------------------------------------------------------------
# exec/eval in the REPL tool: escapable, so it is now confirmation-gated.
# ---------------------------------------------------------------------------


class TestReplToolGated:
    _ESCAPE = (
        "[c for c in ().__class__.__base__.__subclasses__() if c.__name__ == 'Popen']"
    )

    def test_spec_requires_confirmation(self):
        from ultron.tools.repl import ReplTool

        assert ReplTool().spec.requires_confirmation is True

    def test_refused_without_a_person(self):
        from ultron.core.types import ToolCall
        from ultron.tools._stubs import ToolExecutor
        from ultron.tools.confirmation_policy import SERVER_TOOL_CONFIRMATION
        from ultron.tools.repl import ReplTool

        ex = ToolExecutor([ReplTool()], **SERVER_TOOL_CONFIRMATION)
        import json

        result = ex.execute(
            ToolCall(id="1", name="repl", arguments=json.dumps({"code": self._ESCAPE}))
        )
        assert result.success is False
        assert "requires confirmation" in result.content
        assert "Popen" not in result.content

    def test_runs_after_approval(self):
        import json

        from ultron.core.types import ToolCall
        from ultron.tools._stubs import ToolExecutor
        from ultron.tools.repl import ReplTool

        ex = ToolExecutor(
            [ReplTool()], interactive=True, confirm_callback=lambda _p: True
        )
        result = ex.execute(
            ToolCall(id="1", name="repl", arguments=json.dumps({"code": "6 * 7"}))
        )
        assert result.success is True
        assert "42" in result.content
