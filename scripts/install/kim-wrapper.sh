#!/usr/bin/env bash
# kim-wrapper.sh — symlinked to ~/.local/bin/kim.
# Activates the managed venv and execs the real kim CLI.

KIM_HOME="${KIM_HOME:-$HOME/.kim}"
VENV="$KIM_HOME/.venv"

if [[ ! -d "$VENV" ]]; then
    echo "kim: venv not found at $VENV" >&2
    echo "Re-run the installer: curl -fsSL https://raw.githubusercontent.com/kislay-prasad/kim/main/scripts/install/install.sh | bash" >&2
    exit 1
fi

exec "$VENV/bin/kim" "$@"
