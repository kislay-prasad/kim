"""KIM data-leak guard and action log.

redact() runs on every tool result before it reaches the cloud model, and on
everything written to the action log. It hides API keys, tokens, private keys,
card numbers, OTP / verification codes and "password: ..." style values, plus
the exact values of this PC's own secret environment variables (OWASP LLM02
sensitive information disclosure). ponytail: pattern-based, so an unusual
secret format can slip through; the fixed value list covers our own keys.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from typing import Any

from kim.core.paths import get_config_dir
from kim.legacy import data_file

HIDDEN = "[hidden]"

_PATTERNS = [
    re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)",
        re.S,
    ),
    re.compile(
        r"\b(?:sk|rk|pk)-[A-Za-z0-9_-]{16,}"
    ),  # OpenAI / OpenRouter / Stripe style
    re.compile(r"\bnvapi-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\brm-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}"),  # Telegram bot token
    re.compile(
        r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    ),  # JWT
]
# "password: hunter2", "PIN is 4821", "api key = abc..."
_LABELLED = re.compile(
    r"(?i)\b(password|passcode|passwd|pwd|pin|cvv|cvc|secret|api[ _-]?key|access[ _-]?token|auth[ _-]?token)"
    r"(\s*(?:is|:|=|-)\s*)(\S+)"
)
# "Your OTP is 482913", "verification code: 5521"
_OTP = re.compile(
    r"(?i)\b(otp|one[- ]time|verification|security|login|sign[- ]?in|auth\w*|confirmation)\b"
    r"([^.\n\d]{0,40}?)\b(\d{4,8})\b"
)
_CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total, alt = total + d, not alt
    return total % 10 == 0


def _env_secrets() -> list[str]:
    words = (
        "KEY",
        "TOKEN",
        "PASSWORD",
        "SECRET",
        "_ICS",
    )  # _ICS: the private calendar address
    return sorted(
        {
            v
            for k, v in os.environ.items()
            if any(w in k.upper() for w in words) and len(v.strip()) >= 8
        },
        key=len,
        reverse=True,
    )


def redact(text: str) -> str:
    if not text:
        return text
    for value in _env_secrets():
        text = text.replace(value, HIDDEN)
    for pat in _PATTERNS:
        text = pat.sub(HIDDEN, text)
    text = _LABELLED.sub(lambda m: f"{m.group(1)}{m.group(2)}{HIDDEN}", text)
    text = _OTP.sub(lambda m: f"{m.group(1)}{m.group(2)}{HIDDEN}", text)

    def card(m: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        return HIDDEN if 13 <= len(digits) <= 19 and _luhn(digits) else m.group(0)

    return _CARD.sub(card, text)


def looks_secret(text: str) -> bool:
    return redact(text) != text


# -- action log ----------------------------------------------------------------

DB_PATH = data_file(get_config_dir(), "kim.db")
_lock = threading.Lock()


def db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS actions (ts REAL, channel TEXT, tool TEXT, args TEXT, result TEXT);
        CREATE TABLE IF NOT EXISTS memory (id INTEGER PRIMARY KEY, fact TEXT UNIQUE, ts REAL);
        CREATE TABLE IF NOT EXISTS memory_source (
            memory_id INTEGER PRIMARY KEY, created_at REAL, updated_at REAL NOT NULL,
            source TEXT NOT NULL CHECK(source IN ('approved_save','approved_edit'))
        );
        CREATE TRIGGER IF NOT EXISTS clear_memory_source AFTER DELETE ON memory
        BEGIN
            DELETE FROM memory_source WHERE memory_id=OLD.id;
        END;
        CREATE TRIGGER IF NOT EXISTS invalidate_memory_source AFTER UPDATE OF fact ON memory
        WHEN NEW.ts IS OLD.ts AND NEW.fact IS NOT OLD.fact
        BEGIN
            DELETE FROM memory_source WHERE memory_id=OLD.id;
        END;
        CREATE TABLE IF NOT EXISTS reminders (id INTEGER PRIMARY KEY, due REAL, text TEXT, done INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS reminder_schedule (
            reminder INTEGER PRIMARY KEY, pattern TEXT NOT NULL, hour INTEGER, minute INTEGER
        );
        CREATE TABLE IF NOT EXISTS reminder_notices (
            id INTEGER PRIMARY KEY, reminder INTEGER NOT NULL, ts REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reminder_receipts (
            notice INTEGER PRIMARY KEY, receipt TEXT NOT NULL UNIQUE, expires REAL NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS clear_reminder_receipt AFTER DELETE ON reminder_notices
        BEGIN
            DELETE FROM reminder_receipts WHERE notice=OLD.id;
        END;
        CREATE TABLE IF NOT EXISTS voice_workflows (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
            revision INTEGER DEFAULT 0, commands TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS workspaces (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
            lhs TEXT NOT NULL, rhs TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS folder_backups (
            id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL,
            version TEXT NOT NULL UNIQUE, manifest TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
            start REAL NOT NULL, finish REAL NOT NULL CHECK(finish>start)
        );
        CREATE TABLE IF NOT EXISTS conversion_skills (
            name TEXT PRIMARY KEY, publisher TEXT NOT NULL,
            version INTEGER NOT NULL, package BLOB NOT NULL
        );
        CREATE TABLE IF NOT EXISTS social_drafts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL,
            due REAL, revision INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS break_budget (
            id INTEGER PRIMARY KEY CHECK(id=1), day TEXT, count INTEGER, last REAL
        );
        CREATE TABLE IF NOT EXISTS activity_totals (
            day TEXT, app TEXT, seconds INTEGER, PRIMARY KEY(day, app)
        );
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
            details TEXT NOT NULL DEFAULT '{}', revision INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
            progress INTEGER DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
            milestone TEXT DEFAULT '', next_step TEXT DEFAULT '', revision INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS goal_due (goal_id INTEGER PRIMARY KEY, due TEXT NOT NULL);
        CREATE TRIGGER IF NOT EXISTS clear_goal_due AFTER DELETE ON goals
        BEGIN
            DELETE FROM goal_due WHERE goal_id=OLD.id;
        END;
        CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
        """
    )
    return con


def log_action(channel: str, tool: str, args: Any, result: str) -> None:
    row = (
        time.time(),
        channel,
        tool,
        redact(json.dumps(args, ensure_ascii=False))[:500],
        redact(str(result))[:500],
    )
    with _lock, db() as con:
        con.execute("INSERT INTO actions VALUES (?,?,?,?,?)", row)
        # ponytail: keep the last 5000 rows; older ones are dropped.
        con.execute(
            "DELETE FROM actions WHERE rowid <= (SELECT MAX(rowid) - 5000 FROM actions)"
        )


def recent_actions(limit: int = 100) -> list[dict[str, Any]]:
    with _lock, db() as con:
        rows = con.execute(
            "SELECT ts, channel, tool, args, result FROM actions ORDER BY rowid DESC LIMIT ?",
            (max(1, min(limit, 500)),),
        ).fetchall()
    return [dict(zip(("ts", "channel", "tool", "args", "result"), r)) for r in rows]


if __name__ == "__main__":
    os.environ["DEMO_API_KEY"] = "zzzz-my-own-key-value-123"
    cases = {
        "key sk-or-v1-abcdefghijklmnopqrstuvwx end": "sk-or",
        "nvapi-AbCdEfGhIjKlMnOpQrStUvWx12": "nvapi",
        "bot 1234567890:AAHabcdefghijklmnopqrstuvwxyz0123456": "AAH",
        "Your OTP is 482913, valid 10 minutes": "482913",
        "verification code: 5521": "5521",
        "my password: hunter2!": "hunter2",
        "card 4111 1111 1111 1111 exp": "4111",
        "env zzzz-my-own-key-value-123 here": "zzzz",
    }
    for raw, gone in cases.items():
        out = redact(raw)
        assert gone not in out and HIDDEN in out, (raw, out)
    for safe in (
        "Meeting at 10:30 on 12 March 2026",
        "Order 1234567812345678 shipped",
        "It's 24 degrees in Pune",
    ):
        assert redact(safe) == safe, (safe, redact(safe))
    print("redaction ok")


def desktop_control_disabled() -> bool:
    """Honor the desktop kill switch even for tools in always-loaded modules."""
    value = os.environ.get("KIM_DISABLE_DESKTOP_CONTROL", "")
    return value.strip().lower() in ("1", "true", "yes", "on")
