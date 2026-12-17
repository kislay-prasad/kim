"""Run this script using the relocated interpreter, outside the checkout."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    if not sys.flags.isolated or not sys.flags.dont_write_bytecode:
        raise SystemExit("Run the packaged interpreter with -I -B")

    root = Path(sys.executable).resolve().parent
    if root != Path(sys.prefix).resolve() or root != Path(sys.base_prefix).resolve():
        raise SystemExit("Interpreter still depends on the build environment")
    if any(not Path(item).resolve().is_relative_to(root) for item in sys.path):
        raise SystemExit("Unexpected external Python import path")

    import openjarvis_rust

    from ultron.security import signing
    from ultron.server import ultron_brain

    for module in (openjarvis_rust, ultron_brain, signing):
        if not Path(module.__file__).resolve().is_relative_to(root):
            raise SystemExit(f"{module.__name__} is outside the bundle")
    pair = signing.generate_keypair()
    if not signing.verify(
        b"fixture", signing.sign(b"fixture", pair.private_key), pair.public_key
    ):
        raise SystemExit("Ed25519 self-check failed")
    text, pending = ultron_brain.reply(
        "runtime-probe",
        [{"role": "user", "content": "What mode am I in?"}],
        local_only=True,
    )
    if pending or not text.startswith("Standard mode"):
        raise SystemExit("Local voice routing failed")
    print("Verified relocated Python, native extension, signing and local routing")


if __name__ == "__main__":
    main()
