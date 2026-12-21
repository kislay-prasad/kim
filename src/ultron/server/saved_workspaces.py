"""Remember named two-app layouts without storing window titles or shell commands."""

from __future__ import annotations

import re
import threading
from typing import Any

from ultron.server import app_tracker, pc_control, window_layout, windows_apps
from ultron.server.ultron_safety import _lock, db, looks_secret

TOOLS: list[dict[str, Any]] = []
NAMES = {"saved_workspace"}
_NAME = r"([\w][\w -]{0,39})"
_SAVE = re.compile(
    r"save (?:my )?" + _NAME + r" setup with ([\w .+-]{1,60}?) on (?:the )?left "
    r"and ([\w .+-]{1,60}?) on (?:the )?right",
    re.I,
)
_ACTION = re.compile(r"(restore|show|delete) (?:my )?" + _NAME + r" setup", re.I)
_LIST = re.compile(r"list (?:my )?(?:saved )?setups", re.I)
_GUARD = re.compile(r"(?:save|restore|show|delete) .{1,60} setup\b", re.I)
_HELP = "Try save my Atlas setup with VS Code on the left and Edge on the right."
Target = window_layout.Window | windows_apps.App


def requested(text: str) -> bool:
    return bool(_GUARD.match(text) or _LIST.fullmatch(text))


def _get(name: str) -> tuple[int, str, str, str] | None:
    with _lock, db() as con:
        return con.execute(
            "SELECT id,name,lhs,rhs FROM workspaces WHERE name=?", (name,)
        ).fetchone()


def _targets(names: tuple[str, str]) -> tuple[Target, ...] | None:
    items = window_layout.inventory()
    targets: list[Target] = []
    for name in names:
        exe = window_layout.executable(name)
        if not exe:
            return None
        hits = [item for item in items if item.exe == exe]
        if len(hits) > 1:
            return None
        if hits:
            targets.append(hits[0])
        else:
            app = windows_apps.resolve(name.casefold(), pc_control._ALIASES)
            if not isinstance(app, windows_apps.App):
                return None
            targets.append(app)
    return tuple(targets)


def run(name: str, args: dict[str, Any], said: str) -> str | dict[str, Any]:
    if _LIST.fullmatch(said):
        with _lock, db() as con:
            rows = con.execute("SELECT name FROM workspaces ORDER BY name").fetchall()
        return (
            "Saved setups: " + ", ".join(r[0] for r in rows)
            if rows
            else "No saved setups."
        )
    if looks_secret(said):
        return "Use a non-sensitive setup name."
    if match := _SAVE.fullmatch(said):
        label, left, right = match.groups()
        if _get(label):
            return "That name is in use. Choose another setup name."
        if window_layout.executable(left) == window_layout.executable(right):
            return "Choose two different supported apps."
        if not window_layout.executable(left) or not window_layout.executable(right):
            return "Use two known Windows app names."
        prompt = f"Save {label} locally, {left} left and {right} right?"
        plan = {"save": (label, left, right)}
    elif match := _ACTION.fullmatch(said):
        row = _get(match[2])
        if not row:
            return "No matching saved setup."
        _, label, left, right = row
        mode = match[1].casefold()
        if mode == "show":
            return f"{label} setup. Left: {left}. Right: {right}."
        plan = {"row": row}
        if mode == "delete":
            prompt = f"Delete {label} setup for {left} and {right}? Apps stay open."
        else:
            targets = _targets((left, right))
            if not targets:
                return "An app is unavailable or has multiple windows. Nothing changed."
            details = []
            for app in targets:
                if isinstance(app, windows_apps.App):
                    details.append(f"Launch {app.label} from {app.source}.")
            prompt = " ".join(
                [
                    *details,
                    f"Arrange {left} left and {right} right on the primary display?",
                ]
            )
            plan.update(targets=targets, boxes=window_layout.halves())
    else:
        return _HELP
    return {
        "confirm": prompt + " Say yes or cancel.",
        "action": "saved_workspace",
        "args": plan,
    }


def execute(action: str, args: dict[str, Any]) -> str:
    stop: threading.Event = args["stop"]

    def allowed() -> bool:
        return not stop.is_set() and args["allowed"]() and app_tracker.desktop_active()

    if action != "saved_workspace" or not allowed():
        return "Stopped."
    if "save" in args:
        with _lock, db() as con:
            result = con.execute(
                "INSERT OR IGNORE INTO workspaces(name,lhs,rhs) VALUES(?,?,?)",
                args["save"],
            )
        return "Setup saved." if result.rowcount else "Name in use. Nothing replaced."
    row = args["row"]
    if "targets" not in args:
        with _lock, db() as con:
            result = con.execute(
                "DELETE FROM workspaces WHERE id=? AND name=? AND lhs=? AND rhs=?", row
            )
        return "Setup deleted." if result.rowcount else "Setup changed. Review again."
    _, label, left, right = row
    names = (left, right)
    targets = args["targets"]
    if (
        _get(label) != row
        or window_layout.halves() != args["boxes"]
        or _targets(names) != targets
    ):
        return "Setup, apps or display changed. Review again."
    for name, target in zip(names, targets, strict=True):
        if not allowed():
            return "Stopped. Already opened apps may remain."
        if isinstance(target, windows_apps.App):
            message = windows_apps.launch(
                {"name": name.casefold(), "app": target}, pc_control._ALIASES
            )
            if not message.startswith("Asked Windows"):
                return message + " Other requested apps may already be open."
    for _ in range(21):
        if not allowed():
            return "Stopped. Already opened apps may remain."
        windows = window_layout.resolve(names)
        if windows:
            break
        stop.wait(0.25)
    if not windows or any(
        isinstance(old, window_layout.Window) and old != new
        for old, new in zip(targets, windows, strict=True)
    ):
        return "Could not verify both windows. Check opened apps before retrying."
    return window_layout.execute(
        "window_layout",
        {
            "stop": stop,
            "allowed": allowed,
            "windows": windows,
            "boxes": args["boxes"],
            "names": names,
        },
    )
