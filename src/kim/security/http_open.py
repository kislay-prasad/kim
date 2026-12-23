"""``urlopen`` that only speaks HTTP(S).

``urllib.request.urlopen`` also opens ``file://``, ``ftp://`` and ``data:``
URLs, so a URL taken from config, an environment variable or a server
response could read local files. :func:`urlopen_http` checks the scheme
before any I/O and uses an opener that has no file, FTP or data handlers,
so a redirect cannot reach those schemes either. Proxy settings from the
environment and default TLS verification are kept.
"""

from __future__ import annotations

import urllib.parse
import urllib.request
from typing import Any, Optional, Union

ALLOWED_SCHEMES = frozenset({"http", "https"})

_HANDLERS = (
    urllib.request.ProxyHandler,
    urllib.request.UnknownHandler,
    urllib.request.HTTPHandler,
    urllib.request.HTTPSHandler,
    urllib.request.HTTPDefaultErrorHandler,
    urllib.request.HTTPRedirectHandler,
    urllib.request.HTTPErrorProcessor,
)


def check_http_url(url: str) -> str:
    """Return *url* unchanged, or raise ``ValueError`` if it is not HTTP(S)."""
    scheme = urllib.parse.urlsplit(url).scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise ValueError(f"Only http and https URLs are allowed, got {scheme!r}")
    return url


def _build_opener() -> urllib.request.OpenerDirector:
    opener = urllib.request.OpenerDirector()
    for handler in _HANDLERS:
        opener.add_handler(handler())
    return opener


def urlopen_http(
    url: Union[str, urllib.request.Request],
    data: Optional[bytes] = None,
    *,
    timeout: float,
) -> Any:
    """Open an HTTP(S) URL or :class:`urllib.request.Request`.

    Raises ``ValueError`` before any network or file access when the URL is
    not ``http`` or ``https``.
    """
    target = url.full_url if isinstance(url, urllib.request.Request) else url
    check_http_url(target)
    return _build_opener().open(url, data, timeout=timeout)


__all__ = ["ALLOWED_SCHEMES", "check_http_url", "urlopen_http"]
