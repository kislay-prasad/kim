"""Reviewed, single-destination live data for the voice orchestrator."""

from __future__ import annotations

import json
import math
import re
from typing import Any, Callable
from urllib.parse import urlsplit

import httpx

from ultron.server.ultron_safety import looks_secret, redact

TOOLS: list[dict] = []  # Declarations live in ultron_brain.TOOLS.
NAMES = {"get_weather", "web_search"}

_WMO = {
    0: "clear",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "fog",
    48: "fog",
    51: "light drizzle",
    53: "drizzle",
    55: "heavy drizzle",
    61: "light rain",
    63: "rain",
    65: "heavy rain",
    71: "light snow",
    73: "snow",
    75: "heavy snow",
    80: "rain showers",
    81: "rain showers",
    82: "violent rain showers",
    95: "thunderstorm",
    96: "thunderstorm with hail",
    99: "thunderstorm with hail",
}


def _safe(value: Any, limit: int) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= limit
        and value.isprintable()
        and bool(re.fullmatch(r"[\w ,.'?!-]+", value))
        and not looks_secret(value)
        and not re.search(r"\b(password|secret|token|passcode|otp|pin)\b", value, re.I)
    )


def run(name: str, args: dict, said: str) -> str | dict:
    weather = name == "get_weather"
    key = "location" if weather else "query"
    query = args.get(key) if isinstance(args, dict) else None
    if (
        name not in NAMES
        or not _safe(query, 100 if weather else 200)
        or not query.strip()
        or query.casefold() not in said.casefold()
        or looks_secret(said)
    ):
        return "Use a short non-sensitive question or place in this request."
    return {
        "confirm": preview(name, query),
        "action": name,
        "args": {"query": query},
    }


def preview(name: str, query: str) -> str:
    destination = (
        "Open-Meteo for geocoding and forecast"
        if name == "get_weather"
        else "Bing search"
    )
    return (
        f"Send this to {destination}? Query begins. {query}. "
        "End of query. Say confirm to send or cancel."
    )


def _read(host: str, path: str, params: dict, allowed: Callable[[], bool]) -> bytes:
    # Fixed HTTPS endpoints, no redirects, proxies, URL logging or retries.
    if (host, path) not in {
        ("www.bing.com", "/search"),
        ("geocoding-api.open-meteo.com", "/v1/search"),
        ("api.open-meteo.com", "/v1/forecast"),
    }:
        raise ValueError
    request = httpx.Request(
        "GET",
        f"https://{host}{path}",
        params=params,
        headers={"Accept-Encoding": "identity", "User-Agent": "KIM/1.0"},
        extensions={"timeout": httpx.Timeout(8).as_dict()},
    )
    # The transport does not follow redirects or log the full request URL.
    with httpx.HTTPTransport(verify=True, trust_env=False, retries=0) as transport:
        if not allowed():
            raise PermissionError
        response = transport.handle_request(request)
        try:
            if response.status_code != 200:
                raise ValueError
            data = bytearray()
            for chunk in response.iter_raw():
                if len(data) + len(chunk) > 256000 or not allowed():
                    raise ValueError
                data.extend(chunk)
            return bytes(data)
        finally:
            response.close()


def _number(value: Any, low: float, high: float) -> float:
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or not low <= value <= high
    ):
        raise ValueError
    return value


def _weather(query: str, allowed: Callable[[], bool]) -> str:
    geo = json.loads(
        _read(
            "geocoding-api.open-meteo.com",
            "/v1/search",
            {"name": query, "count": 1, "language": "en"},
            allowed,
        )
    )
    place = geo["results"][0]
    city = place["name"]
    if not _safe(city, 100):
        raise ValueError
    forecast = json.loads(
        _read(
            "api.open-meteo.com",
            "/v1/forecast",
            {
                "latitude": _number(place["latitude"], -90, 90),
                "longitude": _number(place["longitude"], -180, 180),
                "current": "temperature_2m,apparent_temperature,"
                "relative_humidity_2m,weather_code,wind_speed_10m",
                "daily": "temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max,weather_code",
                "timezone": "auto",
                "forecast_days": 2,
            },
            allowed,
        )
    )
    now, daily = forecast["current"], forecast["daily"]
    sky = _WMO.get(now["weather_code"], "conditions unknown")
    temperature = _number(now["temperature_2m"], -100, 70)
    parts = [
        f"Open-Meteo for {city}. {sky}, {temperature} Celsius.",
        f"Feels like {_number(now['apparent_temperature'], -140, 100)}.",
        f"Humidity {_number(now['relative_humidity_2m'], 0, 100)} percent.",
        f"Wind {_number(now['wind_speed_10m'], 0, 600)} kilometres per hour.",
    ]
    for i, label in enumerate(("Today", "Tomorrow")):
        high = _number(daily["temperature_2m_max"][i], -100, 70)
        low = _number(daily["temperature_2m_min"][i], -100, 70)
        rain = _number(daily["precipitation_probability_max"][i], 0, 100)
        parts.append(
            f"{label}, low {low}, high {high}, precipitation chance {rain} percent."
        )
    return " ".join(parts)


def _search(query: str, allowed: Callable[[], bool]) -> str:
    from defusedxml import ElementTree

    raw = _read("www.bing.com", "/search", {"format": "rss", "q": query}, allowed)
    results = []
    for item in ElementTree.fromstring(raw).findall("./channel/item")[:5]:
        link = urlsplit(item.findtext("link") or "")
        title = (item.findtext("title") or "").strip()
        if (
            link.scheme != "https"
            or not link.hostname
            or not re.fullmatch(r"[a-z0-9.-]+", link.hostname)
            or not title
            or not title.isprintable()
        ):
            continue
        description = (item.findtext("description") or "").strip()
        snippet = (
            redact(description)[:160]
            if description.isprintable() and "<" not in description
            else ""
        )
        results.append(f"{link.hostname}. {redact(title)[:140]}. {snippet}")
    if not results:
        return "Bing returned no usable headlines."
    return "Unverified Bing search headlines. " + ". ".join(results)


def execute(name: str, args: dict) -> str:
    allowed = args["allowed"]
    query = args["query"]
    if name not in NAMES or not _safe(query, 100 if name == "get_weather" else 200):
        return "Invalid lookup. Nothing sent."
    try:
        if not allowed():
            return "Lookup stopped."
        result = (_weather if name == "get_weather" else _search)(query, allowed)
        return result if allowed() else "Lookup stopped."
    except Exception:
        return "Could not verify the live result. No alternative service was tried."
