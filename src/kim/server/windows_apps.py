"""Resolve app names locally. Only discovered targets can reach the Windows shell."""

from __future__ import annotations

import hashlib
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)
_PACKAGE = re.compile(r"[A-Za-z0-9.-]+_[A-Za-z0-9]+![A-Za-z0-9.-]+")
_COMMAND = re.compile(
    r"(?:(?:hey |hi )?(?:kim|kim)[, ]+)?(?:please |can you |could you )?"
    r"(?:open|launch|start) ([\w][\w .+&'-]{0,79})[?!]?",
    re.I,
)


@dataclass(frozen=True)
class App:
    label: str
    source: str
    target: str
    version: str = ""


def requested(said: str) -> str | None:
    said = re.sub(r",? (?:for me|please)[?.!]*$", "", said.strip(), flags=re.I)
    match = _COMMAND.fullmatch(said)
    if not match:
        return None
    target = match[1].rstrip(". ").casefold().removeprefix("the ")
    target = re.sub(
        r"^(?:my |the )?(downloads|documents|pictures|music|videos)(?: folder)?$",
        r"\1",
        target,
    )
    if re.search(
        r"\b(?:and then|and (?:open|press|send|click)|in your browser)\b", target
    ):
        return None
    return target


def installed_packages() -> list[App]:
    """Read Windows AppsFolder on this thread, releasing COM objects before exit."""
    import comtypes
    import comtypes.client

    def inventory() -> list[App]:
        shell = comtypes.client.CreateObject("Shell.Application", dynamic=True)
        folder = shell.NameSpace("shell:AppsFolder")
        items = folder.Items()
        apps = []
        for i in range(items.Count):
            item = items.Item(i)
            if item is None:
                continue
            app_id = str(item.Path)
            if _PACKAGE.fullmatch(app_id):
                apps.append(App(str(item.Name), "Windows app", app_id))
        return apps

    comtypes.CoInitialize()
    try:
        return inventory()
    finally:
        comtypes.CoUninitialize()


def _packages() -> list[App]:
    if os.name != "nt":
        return []
    try:
        return installed_packages()
    except Exception as exc:
        logger.warning("Windows app list unavailable (%s)", type(exc).__name__)
        return []


def _shortcuts() -> list[App]:
    apps = []
    for location in ("ProgramData", "APPDATA"):
        root = os.environ.get(location)
        if not root or not Path(root).is_absolute():
            continue
        folder = Path(root) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        for path in folder.rglob("*.lnk"):
            try:
                if path.is_symlink() or not path.resolve().is_relative_to(
                    folder.resolve()
                ):
                    continue
                with path.open("rb") as file:
                    digest = hashlib.file_digest(file, "sha256").hexdigest()
                apps.append(App(path.stem, "Start menu", str(path), digest))
            except OSError:
                continue
    return apps


def resolve(name: str, aliases: dict[str, str]) -> App | str:
    if name in aliases:
        return App(name, "built-in shortcut", aliases[name])
    apps = _packages() + _shortcuts()
    exact = [app for app in apps if app.label.casefold() == name]
    if not exact and name == "claude desktop":
        exact = [app for app in apps if app.label.casefold() == "claude"]
    if len(exact) == 1:
        return exact[0]
    if exact:
        return "Multiple entries match. Choose one in the Windows Start menu."
    choices = sorted(
        {app.label for app in apps if app.label.casefold().startswith(name)}
    )
    if choices:
        return "Please say the full app name. I found " + ", ".join(choices[:4]) + "."
    return "I couldn't find that app. Check its name in the Windows Start menu."


def preview(said: str, name: str, aliases: dict[str, str]) -> str | dict[str, Any]:
    target = requested(said)
    if not target or target != name.strip().casefold():
        return "Please say open followed by the exact app name."
    app = resolve(target, aliases)
    if isinstance(app, str):
        return app
    return {
        "confirm": f"Launch {app.label} from {app.source}? Say yes or cancel.",
        "action": "open_app",
        "args": {"name": target, "app": app},
    }


def launch(args: dict[str, Any], aliases: dict[str, str]) -> str:
    app = resolve(args["name"], aliases)
    if not isinstance(app, App) or app != args["app"]:
        return "The app entry changed. Please request it again."
    destination = (
        "shell:AppsFolder\\" + app.target if app.source == "Windows app" else app.target
    )
    try:
        os.startfile(destination)
    except OSError:
        return "Windows could not start that app."
    return f"Asked Windows to launch {app.label}."
