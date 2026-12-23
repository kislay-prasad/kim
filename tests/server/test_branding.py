"""Nothing the owner can see carries the old product name."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEEN = (
    "frontend/src",
    "frontend/index.html",
    "frontend/vite.config.ts",
    "frontend/public/sentinel/index.html",
    "frontend/src-tauri/tauri.conf.json",
    "frontend/src-tauri/src/lib.rs",
)
OLD = re.compile(r"\bUltron\b|Open ?Ultron\b|\bULTRON\b")
# Saved data and the update feed keep their names, or existing installs lose them.
INTERNAL = ("SECURE_KEY_SERVICE", 'join("OpenUltron")', "Users\\\\me", "latest.json")


def test_old_name_is_not_visible():
    files = subprocess.check_output(["git", "ls-files", *SEEN], cwd=ROOT, text=True)
    found = [
        f"{name}:{number}: {line.strip()[:100]}"
        for name in files.split()
        if ".test." not in name and not name.endswith((".png", ".ico"))
        for number, line in enumerate(
            (ROOT / name).read_text(encoding="utf-8").splitlines(), 1
        )
        if OLD.search(line)
        and not line.lstrip().startswith(("//", "*", "/*", "{/*"))
        and not any(part in line for part in INTERNAL)
    ]
    assert not found, "\n".join(found)
