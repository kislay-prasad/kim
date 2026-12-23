"""Nothing in the product carries the old name, apart from licence credit."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD = re.compile(r"ultron|jarvis", re.I)
# Credit required by the licence, and the code that finds earlier installs' data.
KEEPS_OLD_NAMES = {
    "LICENSE",
    "NOTICE",
    "src/kim/legacy.py",
    "tests/core/test_carry_over.py",
    "tests/server/test_branding.py",
    "frontend/src/lib/carryOver.ts",
    "frontend/src/lib/carryOver.test.ts",
}
# Links, handles and other people's published names are not ours to rename,
# and these lines read data saved by an earlier install.
ALLOWED = re.compile(
    r"(?:https?://|git@)[^\s\"'`)<>\]]+|@UltronAI"
    r"|(?:ghcr\.io/)?openjarvis/pearl-miner[\w:.-]*|pool\.openjarvis\.ai"
    r"|open-jarvis/OpenJarvis|LEGACY_KEY_SERVICE: &str = .*"
    r"|join\(\"\.openjarvis\"\)"
    r"|(?:voiceCommand\('Ultron|parseDeepLink\('openjarvis).*",
    re.I,
)


def test_old_name_is_gone():
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT, text=True)
    found = []
    for name in filter(None, names.split("\0")):
        if name in KEEPS_OLD_NAMES or name.endswith("lock.json"):
            continue
        if OLD.search(name):
            found.append(name)
        path = ROOT / name
        if not path.is_file() or b"\0" in (data := path.read_bytes()):
            continue
        for number, line in enumerate(data.decode("utf-8", "ignore").splitlines(), 1):
            if OLD.search(ALLOWED.sub("", line)):
                found.append(f"{name}:{number}: {line.strip()[:100]}")
    assert not found, "\n".join(found[:40])
